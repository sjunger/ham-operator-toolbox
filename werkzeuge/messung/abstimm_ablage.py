#!/usr/bin/env python3
"""Frequenzablage zweier HackRF in Abhängigkeit von der Abstimmung messen.

Ein HackRF sendet einen unmodulierten Träger auf fester Sollfrequenz, die Lage im Basisband ergibt sich
aus der Sendemitte. Der zweite empfängt und misst die Trägerfrequenz auf etwa 0,1 Hz genau (FFT über
2 s, Parabelinterpolation). Variiert werden Empfangsmitte (Reihe A) und Sendemitte (Reihe B).

NUR ÜBER KABEL MIT DÄMPFUNG. Sende- und Empfangsmitte sowie der Sendefilter liegen im Band.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.hackrf import TX_FILTER_HZ

RATE = 2_000_000.0


def traeger(x: np.ndarray, mitte: float, erwartet: float) -> tuple[float, float]:
    n = len(x)
    s = np.abs(np.fft.fft(x * np.hanning(n))) ** 2
    f = np.fft.fftfreq(n, 1 / RATE)
    m = np.abs(f - (erwartet - mitte)) < 5_000
    i = np.flatnonzero(m)[np.argmax(s[m])]
    a, b, c = np.log(s[i - 1]), np.log(s[i]), np.log(s[i + 1])
    d = 0.5 * (a - c) / (a - 2 * b + c)
    rausch = np.median(s[m])
    return mitte + (f[i] + d * RATE / n), 10 * np.log10(s[i] / rausch)


def messe(tx, rx, f_soll: float, tx_mitte: float, rx_mitte: float) -> tuple[float, float]:
    sicherheit.pruefe(tx_mitte, f_soll - 10, f_soll + 10, TX_FILTER_HZ)
    ablage = f_soll - tx_mitte
    k = [0]

    def quelle(n):
        t = (np.arange(k[0], k[0] + n)) / RATE
        k[0] += n
        return (0.9 * np.exp(2j * np.pi * ablage * t)).astype(np.complex64)

    bloecke: list[np.ndarray] = []
    an = threading.Event()
    rx.starte_empfang(rx_mitte, RATE, lambda b: an.is_set() and bloecke.append(b.samples.copy()))
    tx.starte_senden(tx_mitte, RATE, quelle, belegt_hz=(f_soll - 10, f_soll + 10))
    time.sleep(0.8)
    an.set()
    time.sleep(2.3)
    an.clear()
    tx.stoppe_senden()
    rx.stoppe_empfang()
    x = np.concatenate(bloecke)[: int(2 * RATE)]
    return traeger(x, rx_mitte, f_soll)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--soll", type=float, default=2_320_500_000)
    ap.add_argument("--tx-mitte", type=float, default=2_321_000_000)
    ap.add_argument("--rx-mitte", type=float, default=2_320_400_000)
    ap.add_argument("--rx-reihe", default="2320.30,2320.40,2320.45,2320.55,2320.60,2320.70")
    ap.add_argument("--tx-reihe", default="2320.90,2320.95,2321.00,2321.05,2321.10,2321.20")
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--json")
    a = ap.parse_args()

    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": 0})
    rx.oeffnen()
    tx.oeffnen()
    erg = []
    try:
        for reihe, werte in (("A", a.rx_reihe), ("B", a.tx_reihe)):
            for w in werte.split(","):
                f = float(w) * 1e6
                txm, rxm = (a.tx_mitte, f) if reihe == "A" else (f, a.rx_mitte)
                gemessen, snr = messe(tx, rx, a.soll, txm, rxm)
                fehler = gemessen - a.soll
                erg.append({"reihe": reihe, "tx_mitte": txm, "rx_mitte": rxm, "fehler_hz": fehler, "snr_db": snr})
                print(f"{reihe}  TX {txm / 1e6:.4f}  RX {rxm / 1e6:.4f}  Ablage {fehler:+8.1f} Hz  "
                      f"({snr:.0f} dB)", flush=True)
                time.sleep(0.5)
    finally:
        tx.stoppe_senden()
        rx.stoppe_empfang()
        tx.schliessen()
        rx.schliessen()
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(erg, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
