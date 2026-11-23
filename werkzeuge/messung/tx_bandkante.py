#!/usr/bin/env python3
"""Aussendung des HackRF an der unteren Bandkante messen: Ein HackRF sendet eine JTTY-Nachricht über die
App-Kette (Mitte bandgerecht gewählt), der zweite nimmt breitbandig auf. Ausgewertet wird die
Leistungsdichte unterhalb der Bandkante, im Durchlassbereich und am Signal.

NUR ÜBER KABEL MIT DÄMPFUNG.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.modi.sender import Auftrag, Aussendung


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--dial", type=float, default=2_320_090_000)
    ap.add_argument("--text", default="DO6SJR TEST JTTY UEBER KABEL 40 DB")
    ap.add_argument("--rx-mitte", type=float, default=2_320_400_000)
    ap.add_argument("--rx-rate", type=float, default=8_000_000)
    a = ap.parse_args()

    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": 16, "vga": 20})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": 0})
    bloecke: list[np.ndarray] = []
    aufnehmen = threading.Event()

    def block(b):
        if aufnehmen.is_set():
            bloecke.append(b.samples.copy())

    def spektrum() -> tuple[np.ndarray, np.ndarray]:
        x = np.concatenate(bloecke)
        bloecke.clear()
        n = 8192
        k = len(x) // n
        p = np.mean(np.abs(np.fft.fftshift(np.fft.fft(x[:k * n].reshape(k, n) * np.hanning(n), axis=1),
                                           axes=1)) ** 2, axis=0)
        f = a.rx_mitte + np.fft.fftshift(np.fft.fftfreq(n, 1 / a.rx_rate))
        return f, 10 * np.log10(p + 1e-20)

    rx.oeffnen()
    rx.starte_empfang(a.rx_mitte, a.rx_rate, block)
    time.sleep(1)
    aufnehmen.set()
    time.sleep(4)
    aufnehmen.clear()
    f, ruhe = spektrum()

    fertig = threading.Event()
    s = Aussendung(tx, "hackrf", Auftrag(a.text, "JTTY", a.dial, 1500.0, time.time() + 1.3, 0.9),
                   beim_ende=lambda _s: fertig.set())
    print(f"TX-Mitte {s.mitte_hz / 1e6:.6f} MHz, Signal {s.auftrag.signal_hz / 1e6:.6f} MHz "
          f"({(s.auftrag.signal_hz - s.mitte_hz) / 1e3:.1f} kHz)", flush=True)
    s.starte()
    time.sleep(3.5)
    aufnehmen.set()
    time.sleep(8)
    aufnehmen.clear()
    fertig.wait(30)
    tx.schliessen()
    f, sendend = spektrum()
    rx.stoppe_empfang()
    rx.schliessen()

    def mittel(von, bis, p):
        m = (f >= von) & (f < bis)
        return 10 * np.log10(np.mean(10 ** (p[m] / 10)))

    sig = s.auftrag.signal_hz
    zeilen = [
        ("2317,0–2319,0 MHz (unter Band)", 2317.0e6, 2319.0e6),
        ("2319,5–2319,98 MHz (unter Band)", 2319.5e6, 2319.98e6),
        ("2320,02–2320,08 MHz (Band, Filterkante)", 2320.02e6, 2320.08e6),
        ("2320,3–2320,6 MHz (Durchlass)", 2320.3e6, 2320.6e6),
        ("2321,9–2323,5 MHz (über Filter)", 2321.9e6, 2323.5e6),
    ]
    print("Bereich                                  ruhend   sendend   Δ (dB je Bin)")
    for name, v, b in zeilen:
        r, t = mittel(v, b, ruhe), mittel(v, b, sendend)
        print(f"{name:40s} {r:7.1f}  {t:7.1f}  {t - r:+6.1f}")
    m = (f > sig - 2000) & (f < sig + 2000)
    print(f"Signal (Spitze):                         {ruhe[m].max():7.1f}  {sendend[m].max():7.1f}  "
          f"{sendend[m].max() - ruhe[m].max():+6.1f}")
    m = (f > s.mitte_hz - 2000) & (f < s.mitte_hz + 2000)
    print(f"LO-Durchgriff {s.mitte_hz / 1e6:.4f} MHz:            {ruhe[m].max():7.1f}  {sendend[m].max():7.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
