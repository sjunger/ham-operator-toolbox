#!/usr/bin/env python3
"""Driftlog des ESP32-C5-Empfängers: fortlaufend Abschnitte aufnehmen, je Abschnitt Chiptemperatur
und Frequenz eines Referenztons (z. B. HackRF-Träger) als CSV festhalten.

    python c5_drift.py /dev/cu.usbmodem1101 --minuten 30 --abschnitt 30 --erwartet 36300 --csv drift.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from c5_rx import STANDARD_TOOLS  # noqa: E402
from ton_analyse import spektrum, spitze, ton_frequenz  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port")
    ap.add_argument("--freq", type=int, default=2320065000)
    ap.add_argument("--rate", type=int, default=250000)
    ap.add_argument("--gain", type=int, default=40)
    ap.add_argument("--dgain", type=int, default=30)
    ap.add_argument("--minuten", type=float, default=30)
    ap.add_argument("--abschnitt", type=float, default=30, help="Länge eines Abschnitts, s")
    ap.add_argument("--erwartet", type=float, required=True, help="ungefähre Tonlage im Basisband, Hz")
    ap.add_argument("--suchbreite", type=float, default=5000)
    ap.add_argument("--csv", required=True)
    a = ap.parse_args()

    sys.path.insert(0, os.environ.get("ESDR_TOOLS", STANDARD_TOOLS))
    import esdr_serial as es  # noqa: E402

    d = es.Esdr(a.port, None)
    d.request("SET_DIGITAL_GAIN", value=a.dgain)
    ende = time.time() + a.minuten * 60
    t0 = time.time()
    erwartet = a.erwartet
    with open(a.csv, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["utc", "t_s", "temp_c", "ton_hz", "drift_hz_s", "pegel_db", "sprunge"])
        while time.time() < ende:
            h = es.CAL_HDR.unpack_from(d.request("GET_CAL", in_len=es.CAL_SIZE))
            temp = h[2] / 10 if h[2] != es.TEMP_UNKNOWN else float("nan")
            x, flags, jumps, dt = es.capture(d, a.rate, a.abschnitt, 8, a.freq, a.gain)
            x = x[int(0.2 * a.rate):].astype(np.complex64)
            x -= x.mean()
            f, p = spektrum(x, a.rate, 1 << 16)
            ft, pt = spitze(f, p, erwartet, a.suchbreite)
            erste, _ = ton_frequenz(x[: len(x) // 2], a.rate, ft)
            zweite, _ = ton_frequenz(x[len(x) // 2:], a.rate, ft)
            ton = (erste + zweite) / 2
            drift = (zweite - erste) / (len(x) / 2 / a.rate)
            erwartet = ton  # dem Ton folgen
            w.writerow([time.strftime("%H:%M:%S", time.gmtime()), round(time.time() - t0, 1),
                        temp, round(ton, 2), round(drift, 2), round(pt - np.median(p), 1), len(jumps)])
            fh.flush()
            print(f"{time.time() - t0:7.0f} s  {temp:5.1f} °C  Ton {ton:+10.2f} Hz  {drift:+7.2f} Hz/s", flush=True)
    d.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
