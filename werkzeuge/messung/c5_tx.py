#!/usr/bin/env python3
"""Testaussendung mit dem ESP32-C5 (osmosdr_serial, CPU-getaktetes Senden): ein Ton bei LO + --ton.

NUR ÜBER KABEL MIT DÄMPFUNG. Das Werkzeug sendet ausschließlich, wenn die belegten Frequenzen
(LO, Ton und Spiegel) in 2320–2450 oder 5650–5850 MHz liegen, und schaltet das Senden in jedem Fall
(auch bei Abbruch) wieder ab.

    python c5_tx.py /dev/cu.usbmodem1101 --freq 2320065000 --ton 30000 --amp 20 --txgain 0 --sekunden 8
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from c5_rx import STANDARD_TOOLS  # noqa: E402

BAENDER_HZ = ((2_320_000_000, 2_450_000_000), (5_650_000_000, 5_850_000_000))


def im_band(f: float) -> bool:
    return any(a <= f <= b for a, b in BAENDER_HZ)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port")
    ap.add_argument("--freq", type=int, required=True, help="LO in Hz")
    ap.add_argument("--ton", type=float, default=30000, help="Tonlage relativ zum LO, Hz")
    ap.add_argument("--rate", type=int, default=125000)
    ap.add_argument("--amp", type=int, default=20, help="Amplitude in int8-Zählwerten (1…127)")
    ap.add_argument("--txgain", type=int, default=0, help="TX-Stufe der Firmware 0…15")
    ap.add_argument("--sekunden", type=float, default=8.0)
    ap.add_argument("--lang", action="store_true", help="Dauer bis 900 s zulassen (sonst höchstens 60 s)")
    a = ap.parse_args()

    grenze = 900 if a.lang else 60
    belegt = (a.freq, a.freq + a.ton, a.freq - a.ton)
    if not all(im_band(f) for f in belegt) or not (1 <= a.amp <= 127) or a.sekunden > grenze:
        print("Abgelehnt: Frequenz außerhalb 2320–2450/5650–5850 MHz, Amplitude oder Dauer unzulässig")
        return 2

    sys.path.insert(0, os.environ.get("ESDR_TOOLS", STANDARD_TOOLS))
    import esdr_serial as es  # noqa: E402

    # Ton in Blöcken zu 1 s erzeugen (phasenstetig), damit lange Aussendungen wenig Speicher brauchen
    n = int(a.rate * a.sekunden)
    block = a.rate

    def bloecke():
        for k in range(0, n, block):
            m = min(block, n - k)
            ph = math.tau * a.ton / a.rate * np.arange(k, k + m)
            v = np.empty(2 * m, np.int8)
            v[0::2] = np.round(a.amp * np.cos(ph))
            v[1::2] = np.round(a.amp * np.sin(ph))
            yield v.tobytes()

    if a.freq < 2_300_000_000 or a.freq > 5_900_000_000:
        print("Hinweis: Die Firmware sendet am C5 nur 2300–5900 MHz (tx_range in esp_sdr_paced.c, "
              "mit Patch firmware/esp32c5/patches/0001; ohne Patch erst ab 2400 MHz).")
        return 2

    d = es.Esdr(a.port, None)
    vorher = d.stats().get("tx_samples", 0)
    print(f"SENDET: LO {a.freq / 1e6:.6f} MHz, Ton {(a.freq + a.ton) / 1e6:.6f} MHz, Amplitude {a.amp}/127, "
          f"TX-Stufe {a.txgain}, {a.sekunden:.1f} s", flush=True)
    t0 = time.time()
    try:
        d.set_freq(a.freq)
        d.set_u32("SET_SAMPLE_RATE", a.rate)
        d.request("SET_FORMAT", value=8)
        d.request("SET_TX_GAIN", value=a.txgain)
        d.request("SET_MODE", value=es.MODE_TX)
        for daten in bloecke():
            d.send_tx(daten)
    finally:
        d.request("SET_MODE", value=es.MODE_OFF, timeout=10.0)
        gesendet = d.stats().get("tx_samples", 0) - vorher
        print(f"Senden aus nach {time.time() - t0:.1f} s; laut Firmware {gesendet} Samples "
              f"({gesendet / a.rate:.2f} s) gesendet", flush=True)
        d.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
