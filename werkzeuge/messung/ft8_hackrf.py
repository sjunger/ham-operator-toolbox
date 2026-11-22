#!/usr/bin/env python3
"""FT8-/FT4-Aussendung über den HackRF zum nächsten Slot (Testgenerator, Phase 0).

NUR ÜBER KABEL MIT DÄMPFUNG oder im Rahmen der eigenen Genehmigung mit Rufzeichen in der Nachricht.

Erzeugt das GFSK-Signal direkt im komplexen Basisband (Encoder aus FTx-Decoder), legt es um --offset
neben die Abstimmfrequenz des HackRF (dessen Gleichanteil bleibt außerhalb) und startet `hackrf_transfer`
so, dass die Aussendung zum Slotbeginn + 0,5 s beginnt (Startverzug des HackRF wird gemessen und gemeldet).

    python ft8_hackrf.py "CQ DO6SJR JO31" --dial 2320065000 --audio 1500 --vga 20 --ppm 0.39
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

FTX_PFAD = os.path.expanduser("~/Projekte/FTx-Decoder")
BAENDER_HZ = ((2_320_000_000, 2_450_000_000), (5_650_000_000, 5_850_000_000))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nachricht")
    ap.add_argument("--modus", default="FT8", choices=("FT8", "FT4"))
    ap.add_argument("--dial", type=int, required=True, help="Dial-Frequenz (USB) in Hz")
    ap.add_argument("--audio", type=float, default=1500.0, help="Audiofrequenz von Ton 0, Hz")
    ap.add_argument("--offset", type=float, default=100e3, help="Abstand Signal ↔ HackRF-LO, Hz")
    ap.add_argument("--rate", type=int, default=2_000_000)
    ap.add_argument("--vga", type=int, default=20, help="HackRF TX-VGA 0…47 (Vorverstärker bleibt aus)")
    ap.add_argument("--ppm", type=float, default=0.0, help="Fehler des HackRF (+ = LO zu hoch), wird ausgeglichen")
    ap.add_argument("--pegel", type=float, default=100.0, help="Amplitude in int8-Zählwerten")
    ap.add_argument("--vorlauf", type=float, default=1.5, help="Stille vor dem Signal, s")
    a = ap.parse_args()

    sys.path.insert(0, FTX_PFAD)
    from ftx import encoder, protocol  # noqa: E402  (GPLv3, eigenes Nachbarprojekt)

    mode = protocol.FT8 if a.modus == "FT8" else protocol.FT4
    periode = 15.0 if a.modus == "FT8" else 7.5
    tones = encoder.message_to_tones(a.nachricht, mode)
    signal_hz = a.dial + a.audio
    belegt = (signal_hz, signal_hz + 8 * mode.tone_spacing)
    if not all(any(lo <= f <= hi for lo, hi in BAENDER_HZ) for f in belegt) or not 0 <= a.vga <= 47:
        print("Abgelehnt: außerhalb 2320–2450/5650–5850 MHz oder unzulässige Verstärkung")
        return 2

    # HackRF-LO so wählen, dass das Signal bei +offset liegt; eigenen Fehler ausgleichen
    f_lo = signal_hz - a.offset
    f_lo_gesetzt = int(round(f_lo * (1 - a.ppm * 1e-6)))
    ph = encoder.gfsk_phase(tones, mode, base_freq=a.offset, sample_rate=a.rate)
    z = np.exp(1j * ph)
    rampe = int(0.02 * a.rate)
    fenster = (1 - np.cos(np.pi * np.arange(rampe) / rampe)) / 2
    z[:rampe] *= fenster
    z[-rampe:] *= fenster[::-1]
    stille = np.zeros(int(a.vorlauf * a.rate), complex)
    z = np.concatenate([stille, z, np.zeros(int(0.2 * a.rate), complex)])
    v = np.empty(2 * len(z), np.int8)
    v[0::2] = np.round(a.pegel * z.real)
    v[1::2] = np.round(a.pegel * z.imag)
    datei = os.path.join(tempfile.gettempdir(), f"hamtoolbox_{a.modus.lower()}_tx.cs8")
    v.tofile(datei)

    # nächster Slot; hackrf_transfer so starten, dass Signalbeginn = Slot + 0,5 s
    jetzt = time.time()
    slot = (jetzt // periode + 1) * periode
    if slot - jetzt < a.vorlauf + 1.0:
        slot += periode
    start = slot + 0.5 - a.vorlauf
    time.sleep(max(0.0, start - time.time()))
    t_start = time.time()
    print(f"SENDET (HackRF): {a.modus} \"{a.nachricht}\" Dial {a.dial / 1e6:.6f} MHz + {a.audio:.0f} Hz "
          f"= {signal_hz / 1e6:.6f} MHz, TX-VGA {a.vga}, Vorverstärker aus, Slot "
          f"{time.strftime('%H:%M:%S', time.gmtime(slot))} UTC", flush=True)
    r = subprocess.run(["hackrf_transfer", "-t", datei, "-f", str(f_lo_gesetzt), "-s", str(a.rate),
                        "-x", str(a.vga), "-a", "0"], capture_output=True, text=True)
    print(f"hackrf_transfer beendet nach {time.time() - t_start:.2f} s (Rückgabe {r.returncode}); "
          f"Slot {slot:.1f}", flush=True)
    os.remove(datei)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
