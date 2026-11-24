#!/usr/bin/env python3
"""DATV-Rechenleistung ohne Hardware messen: Echtzeitfaktor von Empfang und Senden je Norm.

Erzeugt Testsignale (Modulator der App, Rauschen, Takt- und Trägerablage), lässt sie durch die
fortlaufenden Empfänger laufen und misst die Rechenzeit. Faktor > 1 heißt schneller als Echtzeit; für den
Betrieb (ffmpeg, Oberfläche) sollte er bei mindestens 1,5 liegen. Gedacht für den Vergleich von Rechnern,
z. B. Raspberry Pi 4 und Pi 5:

    .venv/bin/python werkzeuge/messung/datv_leistung.py [--sekunden 2] [--nur empfang|senden]
"""

from __future__ import annotations

import argparse
import platform
import sys
import time

import numpy as np
from scipy import signal

from hamtoolbox.modi.datv import dvbs, dvbt, nativ
from hamtoolbox.modi.datv import dvbs2 as s2
from hamtoolbox.modi.datv.empfaenger import abstimmung, empfaenger
from hamtoolbox.modi.datv.sender import DatvQuelle

FAELLE = [
    ("DVB-S 250 kS/s 1/2", dvbs.DvbsParameter(250_000, "1/2")),
    ("DVB-S 333 kS/s 1/2", dvbs.DvbsParameter(333_000, "1/2")),
    ("DVB-S 1 MS/s 2/3", dvbs.DvbsParameter(1_000_000, "2/3")),
    ("DVB-S 2 MS/s 3/4", dvbs.DvbsParameter(2_000_000, "3/4")),
    ("DVB-S2 QPSK 333 kS/s 1/2 kurz", s2.Dvbs2Parameter(333_000, "QPSK", "1/2", True, True)),
    ("DVB-S2 8PSK 1 MS/s 2/3 normal", s2.Dvbs2Parameter(1_000_000, "8PSK", "2/3", False, True)),
    ("DVB-T 2 MHz QPSK 1/2", dvbt.DvbtParameter(2_000_000.0, "QPSK", "1/2", "1/4")),
    ("DVB-T 2 MHz 16QAM 2/3", dvbt.DvbtParameter(2_000_000.0, "16QAM", "2/3", "1/8")),
]


def _pakete(n: int, rng) -> list[bytes]:
    return [bytes([0x47, int(rng.integers(0, 0x20)), 0x00]) + bytes(rng.integers(0, 256, 185, dtype=np.uint8))
            for _ in range(n)]


def _quelle_lesen(q: DatvQuelle, sekunden: float) -> np.ndarray:
    teile, n = [], 0
    while n < q.rate * sekunden:
        b = q(65536)
        if b is None or len(b) == 0:
            break
        teile.append(b)
        n += len(b)
    return np.concatenate(teile)[:int(q.rate * sekunden)]


def empfang(name: str, par, sekunden: float, rng) -> None:
    a = abstimmung(par, 0.0)
    q = DatvQuelle(par, 0.0, pakete=_pakete(int(par.nutzrate * sekunden / 1504) + 64, rng))
    x = _quelle_lesen(q, sekunden)
    # auf die Empfangsrate (Taktablage 0,3 ppm), neben die Mitte schieben, Rauschen dazu
    y = signal.resample(x, int(len(x) * a.rate / (q.rate * (1 + 0.3e-6))))
    y = y * np.exp(2j * np.pi * (a.ablage_hz + 500.0) * np.arange(len(y)) / a.rate)
    y = (y + (rng.standard_normal(len(y)) + 1j * rng.standard_normal(len(y))) * np.std(y) * 0.15).astype(np.complex64)
    e = empfaenger(par, a)
    t = time.perf_counter()
    for k in range(0, len(y), 262_144):              # Blockgröße wie beim HackRF
        e(y[k:k + 262_144])
    d = time.perf_counter() - t
    st = e.stand
    print(f"  {name:32s} {a.rate / 1e6:5.2f} MS/s  {len(y) / a.rate / d:6.2f}× Echtzeit  "
          f"(Pakete {st.pakete}, Sync {'ja' if st.sync else 'nein'})", flush=True)


def senden(name: str, par, sekunden: float, rng) -> None:
    mod = (dvbt.DvbtModulator(par) if isinstance(par, dvbt.DvbtParameter)
           else s2.Dvbs2Modulator(par) if isinstance(par, s2.Dvbs2Parameter) else dvbs.DvbsModulator(par))
    pakete = _pakete(int(par.nutzrate * sekunden / 1504) // 8 * 8 + 8, rng)
    t = time.perf_counter()
    y = mod.basisband(pakete)
    d = time.perf_counter() - t
    rate = par.rate if isinstance(par, dvbt.DvbtParameter) else 4 * par.symbolrate
    print(f"  {name:32s} {len(y) / rate / d:6.2f}× Echtzeit (Modulator)", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sekunden", type=float, default=2.0)
    ap.add_argument("--nur", choices=("empfang", "senden"))
    a = ap.parse_args()
    print(f"Rechner: {platform.machine()}, {platform.platform()}, Python {platform.python_version()}, "
          f"C-Kern {'ja' if nativ.verfuegbar() else 'NEIN (native/bauen.sh)'}")
    rng = np.random.default_rng(1)
    if a.nur != "senden":
        print("Empfang:")
        for name, par in FAELLE:
            empfang(name, par, a.sekunden, rng)
    if a.nur != "empfang":
        print("Senden:")
        for name, par in FAELLE:
            senden(name, par, a.sekunden, rng)
    return 0


if __name__ == "__main__":
    sys.exit(main())
