#!/usr/bin/env python3
"""Testaussendungen des ESP32-C5 im FT8-Takt: je Periode (15 s) ab Sekunde 0,5 einen Ton für 12,64 s.

NUR ÜBER KABEL MIT DÄMPFUNG. Ruft für jede Periode `c5_tx.py` auf (Bandsperre, sicheres Abschalten)
und protokolliert Startzeit und Chiptemperatur als CSV.

    python c5_tx_takt.py /dev/cu.usbmodem1101 --freq 2420000000 --perioden 8 --csv takt.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import subprocess
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from c5_rx import STANDARD_TOOLS  # noqa: E402


def temperatur(port: str) -> float:
    sys.path.insert(0, os.environ.get("ESDR_TOOLS", STANDARD_TOOLS))
    import esdr_serial as es  # noqa: E402
    d = es.Esdr(port, None)
    try:
        h = es.CAL_HDR.unpack_from(d.request("GET_CAL", in_len=es.CAL_SIZE))
        return h[2] / 10 if h[2] != es.TEMP_UNKNOWN else float("nan")
    finally:
        d.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port")
    ap.add_argument("--freq", type=int, required=True)
    ap.add_argument("--ton", type=float, default=30000)
    ap.add_argument("--amp", type=int, default=20)
    ap.add_argument("--txgain", type=int, default=0)
    ap.add_argument("--periode", type=float, default=15.0)
    ap.add_argument("--versatz", type=float, default=0.5)
    ap.add_argument("--dauer", type=float, default=12.64)
    ap.add_argument("--perioden", type=int, default=8)
    ap.add_argument("--csv", required=True)
    a = ap.parse_args()

    with open(a.csv, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["periode", "start_utc", "start_unix", "temp_c"])
        for i in range(a.perioden):
            jetzt = time.time()
            start = (jetzt // a.periode + 1) * a.periode + a.versatz
            temp = temperatur(a.port)  # vor dem Warten, kostet ~0,2 s
            time.sleep(max(0.0, start - time.time() - 0.25))  # Aufbau der Verbindung vorhalten
            t = time.time()
            w.writerow([i, time.strftime("%H:%M:%S", time.gmtime(t)), round(t, 3), temp])
            fh.flush()
            print(f"Periode {i}: Start {time.strftime('%H:%M:%S', time.gmtime(t))}, {temp:.1f} °C", flush=True)
            r = subprocess.run([sys.executable, "-I", os.path.join(HIER, "c5_tx.py"), a.port,
                                "--freq", str(a.freq), "--ton", str(a.ton), "--amp", str(a.amp),
                                "--txgain", str(a.txgain), "--sekunden", str(a.dauer)],
                               capture_output=True, text=True, timeout=a.dauer + 30)
            print("   ", (r.stdout.strip().splitlines() or ["?"])[-1], flush=True)
            if r.returncode != 0:
                print("Abbruch:", r.stdout, r.stderr)
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
