#!/usr/bin/env python3
"""Spiegel und LO-Rest des HackRF-Senders auf 2 m … 6 cm: ein zweiter HackRF empfängt über Kabel.

Der zweite HackRF hat keine AGC (feste Verstärkung --lna/--vga), die Pegel sind also vergleichbar. Je Band sendet der
erste HackRF einen Dauerton (Sendeprüfung wie in der App, ohne Labormodus und ohne Bandfilter-Haken). Der Empfänger
stimmt nacheinander auf Signal, LO-Rest und Spiegel ab, jeweils so, dass der gemessene Anteil abseits der Mitte liegt
und weder der Gleichanteil noch die eigenen Spiegel des Empfängers darauf fallen (das prüft das Skript vor jeder
Messung). Die Quarze beider HackRF weichen ab: der Ton wird im Bereich ±--suche-ppm gesucht, LO und Spiegel werden um
denselben Versatz verschoben erwartet.

Ausgabe je Band: LO-Rest und Spiegel relativ zum Signal, ohne I/Q-Korrektur und mit --k; mit --einmessen zusätzlich
k fürs Band (wie iq_kalibrieren.py). Übersteuert der Empfänger, meldet das Skript es (dann --lna/--vga kleiner).
NUR ÜBER KABEL MIT DÄMPFUNG – Dämpfungsglieder und Kabel müssen bis 6 GHz taugen.

    python spiegel_zwei_hackrf.py --tx hackrf:SENDER --rx hackrf:EMPFAENGER --k=-0.0108,-0.0104
    python spiegel_zwei_hackrf.py --tx … --rx … --baender 144.174 432.174 --einmessen
"""

from __future__ import annotations

import argparse
import collections
import sys
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import sender as sendemodul

from iq_kalibrieren import k_schaetzen  # noqa: E402

RATE_RX = 2_000_000.0
ABSTAENDE = (-300_000.0, 300_000.0, -400_000.0, 400_000.0, -250_000.0, 250_000.0, -500_000.0, 500_000.0)
SCHUTZ_HZ = 10_000.0      # so weit müssen andere Anteile und ihre Empfängerspiegel vom gemessenen Anteil entfernt sein
GLEICH_HZ = 50_000.0      # Abstand zum Gleichanteil des Empfängers
NFFT = 1 << 19            # 0,26 s bei 2 MS/s, 3,8 Hz je Linie
SETZEN_S = 0.6            # Umstimmen des Empfängers bzw. neue Vorverzerrung im Sendepuffer
UEBERSTEUERT = 0.95
VORGABE_BAENDER = (144.174, 432.174, 1296.174, 2320.174, 5760.174)   # MHz, Ton jeweils 1500 Hz darüber


def empfaengermitte(ziel: float, andere: list[float]) -> float:
    """Mitte des Empfängers für die Messung bei `ziel`: im selben Amateurband, Ziel nicht am Gleichanteil, kein anderer
    Anteil (und kein Spiegel eines anderen Anteils im Empfänger) näher als SCHUTZ_HZ am Ziel."""
    band = sicherheit.amateurband(ziel)
    for abstand in ABSTAENDE:
        mitte = ziel - abstand
        if band is not None and sicherheit.amateurband(mitte) != band:
            continue
        o = ziel - mitte
        if abs(o) < GLEICH_HZ:
            continue
        if all(abs((x - mitte) - o) >= SCHUTZ_HZ and abs(-(x - mitte) - o) >= SCHUTZ_HZ for x in andere):
            return mitte
    raise SystemExit(f"Keine freie Empfängermitte für {ziel / 1e6:.6f} MHz gefunden")


def leistung_db(z: np.ndarray, erwartet_hz: float, fenster_hz: float) -> tuple[float, float]:
    """Stärkste Linie im Bereich erwartet ± fenster (Offset zur Empfängermitte): (Pegel in dB, ihr Offset)."""
    z = z[-NFFT:]
    n = len(z)
    s = np.abs(np.fft.fft(z * np.hanning(n))) ** 2
    f = np.fft.fftfreq(n, 1 / RATE_RX)
    m = np.flatnonzero((np.abs(f - erwartet_hz) <= fenster_hz) & (np.abs(f) >= GLEICH_HZ / 2))
    if not len(m):
        return -300.0, erwartet_hz
    i = m[np.argmax(s[m])]
    teil = s[max(0, i - 3): i + 4].sum()
    return 10 * np.log10(teil + 1e-30), float(f[i])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True, help="sendender HackRF (hackrf:SERIENNUMMER)")
    ap.add_argument("--rx", required=True, help="empfangender HackRF (hackrf:SERIENNUMMER)")
    ap.add_argument("--baender", type=float, nargs="+", default=list(VORGABE_BAENDER), metavar="MHZ",
                    help="Dial-Frequenzen in MHz (Ton 1500 Hz darüber); Vorgabe 2 m, 70 cm, 23 cm, 13 cm, 6 cm")
    ap.add_argument("--txvga", type=int, default=20)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=16)
    ap.add_argument("--k", default="", metavar="RE,IM", help="I/Q-Korrektur des Senders zusätzlich messen")
    ap.add_argument("--einmessen", action="store_true", help="k fürs Band einmessen (etwa 10 s mehr Ton je Band)")
    ap.add_argument("--suche-ppm", type=float, default=40.0, help="Suchbereich für den Ton (Quarzfehler beider Geräte)")
    ap.add_argument("--dauer", type=float, default=30.0, help="Höchstdauer der Aussendung je Band in s")
    a = ap.parse_args()

    k_fest = complex(*(float(v) for v in a.k.split(","))) if a.k else None
    tx = geraete.erzeuge(a.tx, 0.0, {"txvga": a.txvga})
    rx = geraete.erzeuge(a.rx, 0.0, {"lna": a.lna, "vga": a.vga})
    bloecke: collections.deque = collections.deque(maxlen=40)
    rate_tx = sendemodul.RATE_SENDEN["hackrf"]
    gesamt = []
    try:
        for dial_mhz in a.baender:
            signal = dial_mhz * 1e6 + 1_500.0
            von, bis = signal - 50, signal + 50
            lo = sicherheit.sendemitte(von, bis, signal - sendemodul.ABLAGE_HZ["hackrf"], sendemodul.DURCHLASS_HZ["hackrf"])
            spiegel = 2 * lo - signal
            band = sicherheit.amateurband(signal)
            print(f"\n== {band[2] if band else '?'}: Ton {signal / 1e6:.6f} MHz, LO {lo / 1e6:.6f} MHz, "
                  f"Spiegel {spiegel / 1e6:.6f} MHz", flush=True)
            ablage, stand = signal - lo, {"n": 0, "stop": False}
            t_ende = time.time() + a.dauer

            def quelle(n, ablage=ablage, stand=stand, t_ende=t_ende):
                if stand["stop"] or time.time() > t_ende:
                    return None
                k = stand["n"] + np.arange(n)
                stand["n"] += n
                return (0.9 * np.exp(2j * np.pi * ablage / rate_tx * k)).astype(np.complex64)

            versatz = {"hz": 0.0}
            spitzen: list[float] = []

            def messen(ziel: float, fenster_hz: float) -> float:
                mitte = empfaengermitte(ziel + versatz["hz"],
                                        [x + versatz["hz"] for x in (signal, lo, spiegel) if x != ziel])
                if rx.empfaengt:
                    rx.setze_frequenz(mitte)
                else:
                    rx.starte_empfang(mitte, RATE_RX, lambda b: bloecke.append((time.time(), b.samples)))
                time.sleep(SETZEN_S)
                t0 = time.time()
                while sum(len(x) for t, x in bloecke if t >= t0) < NFFT:
                    if time.time() - t0 > 3.0:
                        raise SystemExit("Empfänger liefert keine Daten")
                    time.sleep(0.02)
                z = np.concatenate([x for t, x in bloecke if t >= t0])
                spitzen.append(float(np.max(np.abs(z))))
                p, gefunden = leistung_db(z, ziel + versatz["hz"] - mitte, fenster_hz)
                if ziel == signal and fenster_hz > 5_000:
                    versatz["hz"] += gefunden - (ziel + versatz["hz"] - mitte)
                return p

            def mit_k(k: complex) -> float:
                tx.iq_k = k
                return messen(spiegel, 2_000.0)

            tx.iq_k = 0j
            try:
                tx.starte_senden(lo, rate_tx, quelle, belegt_hz=(von, bis))
                time.sleep(0.5)
                messen(signal, max(5_000.0, signal * a.suche_ppm * 1e-6))    # Versatz der Quarze bestimmen
                print(f"Frequenzversatz Sender/Empfänger: {versatz['hz']:+.0f} Hz "
                      f"({versatz['hz'] / signal * 1e6:+.2f} ppm)", flush=True)
                zeilen = []
                for name, k in [("ohne Korrektur", 0j)] + ([("mit --k", k_fest)] if k_fest is not None else []):
                    tx.iq_k = k
                    p_sig = messen(signal, 2_000.0)
                    p_lo = messen(lo, 2_000.0)
                    p_sp = messen(spiegel, 2_000.0)
                    zeilen.append((name, p_lo - p_sig, p_sp - p_sig))
                    print(f"{name:15s}: LO-Rest {p_lo - p_sig:+6.1f} dB, Spiegel {p_sp - p_sig:+6.1f} dB "
                          f"(Signal {p_sig:.1f} dB)", flush=True)
                if a.einmessen:
                    k_band = k_schaetzen(mit_k, k_fest or 0j, (0.05, None, None) if k_fest is None else
                                         (max(0.005, abs(k_fest) / 3), None))
                    tx.iq_k = k_band
                    p_sig = messen(signal, 2_000.0)
                    p_sp = messen(spiegel, 2_000.0)
                    zeilen.append((f"k fürs Band {k_band.real:+.4f}{k_band.imag:+.4f}j", None, p_sp - p_sig))
                    print(f"k fürs Band {k_band.real:+.4f}{k_band.imag:+.4f}j: Spiegel {p_sp - p_sig:+6.1f} dB",
                          flush=True)
            finally:
                stand["stop"] = True
                tx.stoppe_senden()
                tx.iq_k = 0j
            spitze = max(spitzen, default=0.0)
            if spitze >= UEBERSTEUERT:
                print(f"WARNUNG: Empfänger übersteuert (Spitze {spitze:.2f}) – Pegel zu klein gemessen, "
                      "--lna/--vga oder --txvga verringern", flush=True)
            gesamt.append((band[2] if band else f"{dial_mhz} MHz", zeilen, spitze))
            time.sleep(1.0)
    finally:
        if rx.empfaengt:
            rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()

    print("\nZusammenfassung (relativ zum Signal):")
    for band, zeilen, spitze in gesamt:
        for name, lo_db, sp_db in zeilen:
            lo_text = f"LO-Rest {lo_db:+6.1f} dB, " if lo_db is not None else " " * 20
            print(f"  {band:6s} {name:36s} {lo_text}Spiegel {sp_db:+6.1f} dB"
                  + ("  (übersteuert)" if spitze >= UEBERSTEUERT else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
