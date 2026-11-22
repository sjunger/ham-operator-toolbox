#!/usr/bin/env python3
"""Durchgehender Empfang mit dem ESP32-C5 über mehrere FT8-Slots, danach Dekodierung jedes Slots
mit Driftsuche (lineare Drift + Krümmung, bewertet über die Costas-Synchronisation von FTx-Decoder).

    python ft8_c5_dauer.py /dev/cu.usbmodem1101 --dial 2320065000 --lo 2320040000 --slots 7 --iq lauf.npy
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import numpy as np
from scipy import signal

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from c5_rx import STANDARD_TOOLS  # noqa: E402

FTX_PFAD = os.path.expanduser("~/Projekte/FTx-Decoder")


def slot_audio(x, fs, soll, such, tonabstand):
    """Komplexes 12-kS/s-Signal mit Ton 0 bei 1500 Hz (AFC auf das stärkste ~50-Hz-Signal)."""
    f, p = signal.welch(x, fs, nperseg=1 << 15, return_onesided=False)
    f, p = np.fft.fftshift(f), np.fft.fftshift(p)
    br = np.convolve(p, np.ones(7), "same")
    m = (f > soll - such) & (f < soll + such)
    i = np.flatnonzero(m)[np.argmax(br[m])]
    mitte = f[i]
    t = np.arange(len(x)) / fs
    z = x * np.exp(-2j * np.pi * (mitte - (1500 + 3.5 * tonabstand)) * t)
    from fractions import Fraction
    fr = Fraction(12000, int(fs))
    return signal.resample_poly(z, fr.numerator, fr.denominator), mitte, 10 * np.log10(br[i] / np.median(br))


def entzerren(z, rate, kruemmung, mitte_s):
    tc = np.arange(len(z)) / 12000 - mitte_s
    a = np.real(z * np.exp(-2j * np.pi * np.cumsum(rate * tc + kruemmung * tc ** 2) / 12000))
    return a / (np.abs(a).max() + 1e-12) / 2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port")
    ap.add_argument("--dial", type=int, required=True)
    ap.add_argument("--lo", type=int, required=True)
    ap.add_argument("--slots", type=int, default=7)
    ap.add_argument("--gain", type=int, default=40)
    ap.add_argument("--dgain", type=int, default=30)
    ap.add_argument("--such", type=float, default=40e3)
    ap.add_argument("--iq", help="ganze Aufnahme speichern (.npy)")
    ap.add_argument("--datei", help="statt Aufnahme: gespeicherte .npy auswerten (Slotbeginn bei Sample 0)")
    a = ap.parse_args()

    sys.path.insert(0, FTX_PFAD)
    from ftx import decoder, demod, protocol  # noqa: E402
    mode, periode, fs = protocol.FT8, 15.0, 250000

    if a.datei:
        x = np.load(a.datei)
        slot0 = None
    else:
        sys.path.insert(0, os.environ.get("ESDR_TOOLS", STANDARD_TOOLS))
        import esdr_serial as es  # noqa: E402
        d = es.Esdr(a.port, None)
        d.request("SET_DIGITAL_GAIN", value=a.dgain)
        jetzt = time.time()
        slot0 = (jetzt // periode + 1) * periode
        if slot0 - jetzt < 2.0:
            slot0 += periode
        time.sleep(max(0.0, slot0 - 1.0 - time.time()))
        t_auf = time.time()
        x, flags, jumps, dt = es.capture(d, fs, a.slots * periode + 1.5, 8, a.lo, a.gain)
        d.close()
        beginn = int(round((slot0 - t_auf) * fs))
        x = x[beginn:]
        print(f"Aufnahme ab {time.strftime('%H:%M:%S', time.gmtime(slot0))} UTC, Indexsprünge {len(jumps)}")
        if a.iq:
            np.save(a.iq, x.astype(np.complex64))

    soll = a.dial + 1500 + 3.5 * mode.tone_spacing - a.lo
    n = int(periode * fs)
    for s in range(len(x) // n):
        xs = x[s * n:(s + 1) * n].astype(np.complex128)
        xs -= xs.mean()
        z, mitte, pegel = slot_audio(xs, fs, soll, a.such, mode.tone_spacing)
        if pegel < 12:
            print(f"Slot {s}: kein Signal (Spitze {pegel:.0f} dB)")
            continue
        beste = None
        for k in np.arange(-3, 3.1, 0.5):
            for r in np.arange(-20, 21, 2.0):
                c = demod.find_candidates(demod.waterfall(entzerren(z, r, k, 7.0), mode, 12000), mode,
                                          max_candidates=3)
                sc = max((cc.score for cc in c), default=-9)
                if beste is None or sc > beste[0]:
                    beste = (sc, r, k)
        res = decoder.decode_samples(entzerren(z, beste[1], beste[2], 7.0), mode, sample_rate=12000)
        ablage = mitte - soll
        print(f"Slot {s}: Signal {pegel:.0f} dB, Ablage {ablage:+.0f} Hz, Drift {beste[1]:+.0f} Hz/s, "
              f"Krümmung {beste[2]:+.1f} Hz/s² →", "; ".join(e.format() for e in res) or "keine Dekodierung",
              flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
