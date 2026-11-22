#!/usr/bin/env python3
"""Frequenzfehler eines Empfängers (z. B. HackRF) aus einer LTE-Downlink-Aufnahme bestimmen.

LTE-Basisstationen halten ihre Trägerfrequenz auf etwa ±0,05 ppm, die Mittenfrequenz liegt auf
dem 100-kHz-Raster. Aus der Ablage, mit der der Träger in der Aufnahme erscheint, folgt der
Fehler des Empfängers.

Verfahren je gefundenem Träger:
1. Träger im Spektrum suchen (belegte Bereiche ≥ 3 MHz), Mitte grob schätzen.
2. Für Mitten auf dem 100-kHz-Raster um die Schätzung: mischen, auf 1,92 MS/s dezimieren
   (FFT-Größe 128, die mittleren 72 Unterträger mit PSS/SSS).
3. Grobe Ablage aus dem zyklischen Präfix (eindeutig in ±7,5 kHz), ganzzahlige Unterträger-
   Mehrdeutigkeit über die PSS-Korrelation (drei Wurzelfolgen) auflösen.
4. Feine Ablage aus der Phasendrehung zwischen aufeinanderfolgenden PSS (Abstand 5 ms).

Vorzeichen: ppm > 0 heißt, der Empfänger-LO läuft zu hoch (ein Signal erscheint zu tief).

Aufruf:
    hackrf_transfer -r lte.cs8 -f 806000000 -s 20000000 -n 8000000 -l 24 -g 16 -a 0
    python lte_kalibrierung.py lte.cs8 --mitte 806e6 --rate 20e6
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
from scipy import signal

FS_LTE = 1.92e6
NFFT = 128
SUBTRAEGER = 15e3
PSS_WURZELN = (25, 29, 34)  # N_ID_2 = 0, 1, 2
PSS_ABSTAND = 9600          # 5 ms bei 1,92 MS/s


def pss_zeitbereich(u: int) -> np.ndarray:
    """PSS als 128-Punkte-Zeitsignal (ohne zyklisches Präfix), Energie 1."""
    n = np.arange(62)
    d = np.where(n < 31, np.exp(-1j * np.pi * u * n * (n + 1) / 63),
                 np.exp(-1j * np.pi * u * (n + 1) * (n + 2) / 63))
    spek = np.zeros(NFFT, complex)
    k = np.concatenate([np.arange(-31, 0), np.arange(1, 32)])
    spek[k % NFFT] = d
    z = np.fft.ifft(spek)
    return z / np.linalg.norm(z)


PSS = [pss_zeitbereich(u) for u in PSS_WURZELN]


def lade_cs8(pfad: str) -> np.ndarray:
    roh = np.fromfile(pfad, dtype=np.int8).astype(np.float32)
    return (roh[0::2] + 1j * roh[1::2]) / 128.0


def traeger_finden(x: np.ndarray, fs: float, mitte: float) -> list[tuple[float, float]]:
    """Belegte Bereiche (Start, Ende) in Hz absolut, mindestens 3 MHz breit."""
    f, p = signal.welch(x, fs, nperseg=4096, return_onesided=False, scaling="density")
    f, p = np.fft.fftshift(f), 10 * np.log10(np.fft.fftshift(p) + 1e-20)
    # über ca. 100 kHz glätten; Schwelle mitten zwischen Lücken (5 %) und belegtem Bereich (60 %)
    p = np.convolve(p, np.ones(21) / 21, "same")
    schwelle = (np.percentile(p, 5) + np.percentile(p, 60)) / 2
    belegt = p > schwelle
    bereiche, start = [], None
    for i, b in enumerate(belegt):
        if b and start is None:
            start = i
        if (not b or i == len(belegt) - 1) and start is not None:
            ende = i
            if f[ende] - f[start] >= 3e6:
                bereiche.append((mitte + f[start], mitte + f[ende]))
            start = None
    return bereiche


def auf_lte_rate(x: np.ndarray, fs: float, versatz: float) -> np.ndarray:
    n = np.arange(len(x))
    y = x * np.exp(-2j * np.pi * versatz / fs * n)
    # fs → 1,92 MS/s als rationales Verhältnis
    from fractions import Fraction
    fr = Fraction(FS_LTE / fs).limit_denominator(1000)
    return signal.resample_poly(y, fr.numerator, fr.denominator)


def cp_ablage(y: np.ndarray) -> float:
    """Ablage aus dem zyklischen Präfix, eindeutig in ±7,5 kHz."""
    p = np.sum(y[:-NFFT] * np.conj(y[NFFT:]))
    return -np.angle(p) * FS_LTE / (2 * np.pi * NFFT)


def pss_korrelation(y: np.ndarray, ablage: float) -> tuple[float, int, np.ndarray]:
    """(Güte, N_ID_2, Betragsverlauf der besten Korrelation) nach Abzug von `ablage`."""
    n = np.arange(len(y))
    z = y * np.exp(-2j * np.pi * ablage / FS_LTE * n)
    leistung = np.convolve(np.abs(z) ** 2, np.ones(NFFT), "valid")
    beste = (0.0, -1, None, None)
    for nid, p in enumerate(PSS):
        c = signal.fftconvolve(z, np.conj(p[::-1]), "valid")
        guete = np.abs(c) ** 2 / (leistung + 1e-12)
        if guete.max() > beste[0]:
            beste = (float(guete.max()), nid, c, guete)
    return beste[0], beste[1], beste[2], beste[3]


def feine_ablage(c: np.ndarray, guete: np.ndarray) -> tuple[float, int]:
    """Phasendrehung zwischen PSS-Spitzen im Abstand von 5 ms → Restablage (±100 Hz)."""
    start = int(np.argmax(guete[:PSS_ABSTAND]))
    # Spitzen im 5-ms-Raster, jeweils lokal ±2 Samples nachsuchen
    spitzen = []
    i = start
    while i + 2 < len(c):
        lo, hi = max(0, i - 2), min(len(c), i + 3)
        j = lo + int(np.argmax(guete[lo:hi]))
        spitzen.append(j)
        i = j + PSS_ABSTAND
    werte = c[spitzen]
    if len(werte) < 3:
        return 0.0, len(werte)
    dreh = np.sum(werte[1:] * np.conj(werte[:-1]))
    return float(np.angle(dreh) * FS_LTE / (2 * np.pi * PSS_ABSTAND)), len(werte)


def messe_traeger(x, fs, mitte, schaetzung):
    beste = None
    raster = np.round(schaetzung / 1e5) * 1e5
    for kandidat in raster + np.arange(-3, 4) * 1e5:
        y = auf_lte_rate(x, fs, kandidat - mitte)
        f_cp = cp_ablage(y)
        for m in range(-3, 4):
            grob = f_cp + m * SUBTRAEGER
            g, nid, c, guete = pss_korrelation(y, grob)
            if beste is None or g > beste["guete"]:
                beste = dict(guete=g, nid2=nid, mitte=kandidat, grob=grob, y=y)
    y = beste.pop("y")
    _, _, c, guete = pss_korrelation(y, beste["grob"])
    fein, n_pss = feine_ablage(c, guete)
    ablage = beste["grob"] + fein
    beste.update(fein=fein, ablage_hz=ablage, pss_anzahl=n_pss,
                 ppm=-ablage / beste["mitte"] * 1e6)
    return beste


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("datei")
    ap.add_argument("--mitte", type=float, required=True, help="Abstimmfrequenz der Aufnahme in Hz")
    ap.add_argument("--rate", type=float, required=True, help="Abtastrate in S/s")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    x = lade_cs8(a.datei)
    x = x - np.mean(x)  # Gleichanteil des Empfängers
    ergebnisse = []
    for start, ende in traeger_finden(x, a.rate, a.mitte):
        r = messe_traeger(x, a.rate, a.mitte, (start + ende) / 2)
        r["bereich_mhz"] = (round(start / 1e6, 2), round(ende / 1e6, 2))
        ergebnisse.append(r)
    if a.json:
        print(json.dumps(ergebnisse, indent=1))
    else:
        for r in ergebnisse:
            if r["guete"] < 0.4:
                print(f"Träger um {r['mitte'] / 1e6:.1f} MHz verworfen (PSS-Güte {r['guete']:.2f}, "
                      "vermutlich nur teilweise in der Aufnahme)")
                continue
            print(f"Träger {r['mitte'] / 1e6:.1f} MHz (belegt {r['bereich_mhz'][0]}–{r['bereich_mhz'][1]} MHz): "
                  f"N_ID_2 {r['nid2']}, PSS-Güte {r['guete']:.2f}, {r['pss_anzahl']} PSS, "
                  f"Ablage {r['ablage_hz']:+.1f} Hz (fein {r['fein']:+.1f}) → Empfänger {r['ppm']:+.3f} ppm")
    return 0 if ergebnisse else 1


if __name__ == "__main__":
    sys.exit(main())
