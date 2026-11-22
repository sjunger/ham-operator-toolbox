#!/usr/bin/env python3
"""Eine Aussendung des ESP32-C5 mit dem HackRF auf einer frei wählbaren Messfrequenz vermessen
(Grundwelle, Oberwellen, Nebenlinien). Pegel in dBFS des HackRF, unkalibriert.

NUR ÜBER KABEL MIT DÄMPFUNG. Der C5 sendet über `c5_tx.py` (Bandsperre, sicheres Abschalten).

    python c5_tx_messen.py --c5-port /dev/cu.usbmodem1101 --lo 2320065000 --ton 30000 \
        --mess 4640190000 --lna 24 --vga 24 --amp 20 --name H2_2320
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

import numpy as np
from scipy import signal

HIER = os.path.dirname(os.path.abspath(__file__))
DATEN = os.path.join(HIER, "..", "..", "messdaten", "phase0")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--c5-port", required=True)
    ap.add_argument("--lo", type=int, required=True)
    ap.add_argument("--ton", type=float, default=30000)
    ap.add_argument("--amp", type=int, default=20)
    ap.add_argument("--txgain", type=int, default=0)
    ap.add_argument("--sekunden", type=float, default=6.0)
    ap.add_argument("--mess", type=int, required=True, help="erwartete Linie (Hz), HackRF stimmt 100 kHz darunter ab")
    ap.add_argument("--lna", type=int, default=24)
    ap.add_argument("--vga", type=int, default=24)
    ap.add_argument("--fenster", type=float, default=50e3, help="Suchbreite ± um die erwartete Linie")
    ap.add_argument("--ohne-senden", action="store_true", help="nur Rauschboden/Fremdlinien messen")
    ap.add_argument("--name", required=True)
    a = ap.parse_args()

    fs = 2_000_000
    f_hack = a.mess - 100_000
    datei = os.path.join(DATEN, f"{a.name}.cs8")
    dauer = a.sekunden + 4
    hk = subprocess.Popen(["hackrf_transfer", "-r", datei, "-f", str(f_hack), "-s", str(fs),
                           "-n", str(int(dauer * fs)), "-l", str(a.lna), "-g", str(a.vga), "-a", "0"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    if not a.ohne_senden:
        r = subprocess.run([sys.executable, "-I", os.path.join(HIER, "c5_tx.py"), a.c5_port, "--freq", str(a.lo),
                            "--ton", str(a.ton), "--amp", str(a.amp), "--txgain", str(a.txgain),
                            "--sekunden", str(a.sekunden)], capture_output=True, text=True, timeout=a.sekunden + 30)
        print("\n".join(r.stdout.strip().splitlines()))
    hk.wait(timeout=dauer + 20)

    roh = np.fromfile(datei, np.int8).astype(np.float32)
    x = (roh[0::2] + 1j * roh[1::2]) / 128
    x = x[int(2.5 * fs):int((2.5 + a.sekunden - 1) * fs)]
    x -= x.mean()
    f, p = signal.welch(x, fs, nperseg=1 << 14, return_onesided=False, scaling="spectrum")
    f, p = np.fft.fftshift(f), 10 * np.log10(np.fft.fftshift(p) + 1e-20)
    boden = np.median(p)
    m = (f > 100e3 - a.fenster) & (f < 100e3 + a.fenster)
    i = np.flatnonzero(m)[np.argmax(p[m])]
    print(f"{a.name}: HackRF {f_hack / 1e6:.3f} MHz, LNA {a.lna}, VGA {a.vga}: Linie bei "
          f"{(f_hack + f[i]) / 1e6:.6f} MHz, {p[i]:.1f} dBFS, {p[i] - boden:.1f} dB über Rauschen "
          f"(Boden {boden:.1f} dBFS je {fs / (1 << 14):.0f}-Hz-Bin)")
    os.remove(datei)  # Rohdaten sind groß; das Ergebnis steht in der Ausgabe
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
