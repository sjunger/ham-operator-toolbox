#!/usr/bin/env python3
"""Empfang mit dem ESP32-C5 (Firmware osmosdr_serial von esp-sdr-zephyr) mit HF- und Digitalverstärkung.

Nutzt das Host-Modul `esdr_serial.py` aus esp-sdr-zephyr (Pfad über --esdr-tools oder Umgebung
ESDR_TOOLS). Ergänzt gegenüber dessen `rx`-Befehl: Digitalverstärkung (SET_DIGITAL_GAIN, dB),
Pegelstatistik und Ausgabe als .npy (complex64, Rohzählwerte).

    python c5_rx.py /dev/cu.usbmodem1101 --freq 2320065000 --gain 30 --dgain 48 --seconds 5 --out x.npy
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np

STANDARD_TOOLS = os.path.expanduser(
    "~/zephyr-ws/esp-sdr-ws/esp-sdr-zephyr/apps/osmosdr_serial/tools")


def pegel(x: np.ndarray, bits: int) -> str:
    v = np.concatenate([x.real, x.imag])
    voll = 127 if bits == 8 else 32767
    rms = float(np.sqrt(np.mean(v ** 2)))
    return (f"rms {rms:.2f} ({20 * np.log10(rms / voll + 1e-12):.1f} dBFS), "
            f"Spitze {np.max(np.abs(v)):.0f}/{voll}, an der Grenze {100 * np.mean(np.abs(v) >= voll):.2f} %, "
            f"Stufen {len(np.unique(v))}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port")
    ap.add_argument("--freq", type=int, default=2320065000)
    ap.add_argument("--rate", type=int, default=250000)
    ap.add_argument("--bits", type=int, default=8, choices=(8, 16))
    ap.add_argument("--gain", type=int, default=30, help="HF-Verstärkung (Index der Chip-Tabelle)")
    ap.add_argument("--dgain", type=int, default=None, help="Digitalverstärkung in dB (Vielfache von 6)")
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--out")
    ap.add_argument("--esdr-tools", default=os.environ.get("ESDR_TOOLS", STANDARD_TOOLS))
    a = ap.parse_args()

    sys.path.insert(0, a.esdr_tools)
    import esdr_serial as es  # noqa: E402  (Fremdcode, GPL-3.0, esp-sdr-zephyr)

    d = es.Esdr(a.port, None)
    try:
        if a.dgain is not None:
            d.request("SET_DIGITAL_GAIN", value=a.dgain)
        try:
            h = es.CAL_HDR.unpack_from(d.request("GET_CAL", in_len=es.CAL_SIZE))
            # corr_ppb, lo_residual_hz, temp_dc, …
            print(f"Kalibrierung {h[0]} ppb, LO-Rest {h[1]:+d} Hz, Chiptemperatur {es.temp_str(h[2])} °C")
        except Exception as exc:  # ältere Firmware
            print("GET_CAL nicht verfügbar:", exc)
        x, flags, jumps, dt = es.capture(d, a.rate, a.seconds, a.bits, a.freq, a.gain)
    finally:
        try:
            d.close()
        except Exception:
            pass
    print(f"{len(x)} Samples in {dt:.2f} s = {len(x) / dt / 1e3:.1f} kS/s, Flags {flags:#x}, "
          f"Indexsprünge {len(jumps)}")
    print("Pegel:", pegel(x[len(x) // 10:], a.bits))
    if a.out:
        np.save(a.out, x.astype(np.complex64))
    return 0


if __name__ == "__main__":
    sys.exit(main())
