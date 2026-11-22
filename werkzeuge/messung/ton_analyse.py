#!/usr/bin/env python3
"""Einen Ton in einer I/Q-Aufnahme (.npy, complex) vermessen: Frequenz, Pegel über Rauschen,
Spiegel, Gleichanteil, Drift in Zeitfenstern.

    python ton_analyse.py aufnahme.npy --rate 250000 --erwartet 35905 [--fenster 2]
"""

from __future__ import annotations

import argparse

import numpy as np
from scipy import signal


def spektrum(x: np.ndarray, fs: float, n: int = 1 << 18):
    f, p = signal.welch(x, fs, window="hann", nperseg=min(n, len(x)), return_onesided=False)
    f, p = np.fft.fftshift(f), np.fft.fftshift(p)
    return f, 10 * np.log10(p + 1e-30)


def spitze(f, p, mitte, breite):
    m = (f > mitte - breite) & (f < mitte + breite)
    i = np.flatnonzero(m)[np.argmax(p[m])]
    return f[i], p[i]


def ton_frequenz(x: np.ndarray, fs: float, f0: float) -> tuple[float, float]:
    """Feine Frequenz über die Phasensteigung nach Mischen und Tiefpass (Bandbreite ±50 Hz)."""
    n = np.arange(len(x))
    y = x * np.exp(-2j * np.pi * f0 * n / fs)
    q = int(fs // 500)
    y = signal.resample_poly(y, 1, q)  # → ca. 500 S/s
    fs2 = fs / q
    ph = np.unwrap(np.angle(y))
    t = np.arange(len(ph)) / fs2
    a, b = np.polyfit(t, ph, 1)
    rest = ph - (a * t + b)
    return f0 + a / (2 * np.pi), float(np.std(rest))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("datei")
    ap.add_argument("--rate", type=float, default=250000)
    ap.add_argument("--erwartet", type=float, required=True, help="erwartete Tonlage im Basisband, Hz")
    ap.add_argument("--suchbreite", type=float, default=5000)
    ap.add_argument("--fenster", type=float, default=2.0, help="Fensterlänge für den Driftverlauf, s")
    ap.add_argument("--skip", type=float, default=1.0, help="Anfang verwerfen, s")
    a = ap.parse_args()

    x = np.load(a.datei).astype(np.complex64)[int(a.skip * a.rate):]
    x = x - np.mean(x)
    f, p = spektrum(x, a.rate)
    boden = np.median(p)
    ft, pt = spitze(f, p, a.erwartet, a.suchbreite)
    fs_, ps = spitze(f, p, -ft, 200)
    print(f"Ton grob {ft:+.1f} Hz, {pt - boden:.1f} dB über Rauschboden (je Bin {a.rate / (1 << 18):.2f} Hz)")
    print(f"Spiegel bei {fs_:+.1f} Hz: {ps - pt:+.1f} dB relativ zum Ton")
    fein, rest = ton_frequenz(x, a.rate, ft)
    print(f"Ton fein {fein:+.2f} Hz, Phasenrest {rest:.3f} rad rms, Ablage zur Erwartung {fein - a.erwartet:+.2f} Hz")
    w = int(a.fenster * a.rate)
    verlauf = [ton_frequenz(x[k:k + w], a.rate, fein)[0] for k in range(0, len(x) - w + 1, w)]
    print("Frequenz je Fenster:", " ".join(f"{v:+.2f}" for v in verlauf))
    if len(verlauf) > 1:
        print(f"Drift: {(verlauf[-1] - verlauf[0]) / ((len(verlauf) - 1) * a.fenster):+.3f} Hz/s, "
              f"Spannweite {max(verlauf) - min(verlauf):.2f} Hz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
