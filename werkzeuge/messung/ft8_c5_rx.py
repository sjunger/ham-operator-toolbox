#!/usr/bin/env python3
"""Einen FT8-/FT4-Slot mit dem ESP32-C5 aufnehmen und dekodieren (Phase 0).

Ablauf: Aufnahme ab Slotbeginn − 1 s, I/Q 250 kS/s. Die Frequenzablage des C5 (Quarzfehler, Drift) wird
automatisch gesucht: Das stärkste ~50 Hz breite Signal im Suchbereich wird auf --audio Hz gelegt (AFC).
Danach USB-Demodulation auf 12 kS/s und Dekodierung mit FTx-Decoder.

    python ft8_c5_rx.py /dev/cu.usbmodem1101 --dial 2320065000 --lo 2320040000 --gain 40 --dgain 30
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import wave

import numpy as np
from scipy import signal

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from c5_rx import STANDARD_TOOLS  # noqa: E402

FTX_PFAD = os.path.expanduser("~/Projekte/FTx-Decoder")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port")
    ap.add_argument("--modus", default="FT8", choices=("FT8", "FT4"))
    ap.add_argument("--dial", type=int, required=True)
    ap.add_argument("--lo", type=int, required=True, help="LO des C5 (neben der Dial-Frequenz)")
    ap.add_argument("--rate", type=int, default=250000)
    ap.add_argument("--gain", type=int, default=40)
    ap.add_argument("--dgain", type=int, default=30)
    ap.add_argument("--audio", type=float, default=1500.0, help="Ziel-Audiofrequenz des Signals nach AFC")
    ap.add_argument("--such", type=float, default=40e3, help="Suchbereich ± um die Sollage, Hz")
    ap.add_argument("--ohne-afc", action="store_true")
    ap.add_argument("--ohne-drift", action="store_true", help="Driftnachführung abschalten")
    ap.add_argument("--wav", help="Audio des Slots speichern")
    ap.add_argument("--iq", help="I/Q des Slots speichern (.npy)")
    a = ap.parse_args()

    sys.path.insert(0, os.environ.get("ESDR_TOOLS", STANDARD_TOOLS))
    import esdr_serial as es  # noqa: E402
    sys.path.insert(0, FTX_PFAD)
    from ftx import decoder, protocol  # noqa: E402

    mode = protocol.FT8 if a.modus == "FT8" else protocol.FT4
    periode = 15.0 if a.modus == "FT8" else 7.5
    jetzt = time.time()
    slot = (jetzt // periode + 1) * periode
    if slot - jetzt < 2.0:
        slot += periode
    d = es.Esdr(a.port, None)
    d.request("SET_DIGITAL_GAIN", value=a.dgain)
    time.sleep(max(0.0, slot - 1.0 - time.time()))
    t_auf = time.time()
    x, flags, jumps, dt = es.capture(d, a.rate, periode + 1.5, 8, a.lo, a.gain)
    d.close()
    # Zeitbezug: erstes Sample ≈ Aufnahmestart (Verzug der Firmware hier vernachlässigt, siehe DT)
    beginn = int(round((slot - t_auf) * a.rate))
    x = x[max(0, beginn):max(0, beginn) + int(periode * a.rate)].astype(np.complex64)
    x -= x.mean()
    soll = a.dial + a.audio - a.lo  # Sollage des Signals (Ton 0) im Basisband
    print(f"Slot {time.strftime('%H:%M:%S', time.gmtime(slot))} UTC, {len(x)} Samples, Indexsprünge {len(jumps)}")

    if a.ohne_afc:
        verschiebung = a.dial - a.lo
    else:
        f, p = signal.welch(x, a.rate, nperseg=1 << 15, return_onesided=False)
        f, p = np.fft.fftshift(f), np.fft.fftshift(p)
        breit = np.convolve(p, np.ones(7), "same")  # ~50 Hz Bandbreite bei 7,6 Hz/Bin
        m = (f > soll - a.such) & (f < soll + a.such)
        i = np.flatnonzero(m)[np.argmax(breit[m])]
        mitte = f[i]  # Mitte der Signalenergie ≈ Ton 0 + 3,5 Tonabstände
        # Drift: Schwerpunkt des Signals je 0,5 s, quadratisch angepasst (Phase 0: ein starkes Signal)
        ts, cs = [], []
        halb = a.rate // 2
        for k in range(0, len(x) - halb, halb):
            fk, pk = signal.welch(x[k:k + halb], a.rate, nperseg=1 << 14, return_onesided=False)
            fk, pk = np.fft.fftshift(fk), np.fft.fftshift(pk)
            mk = (fk > mitte - 400) & (fk < mitte + 400)
            boden = np.median(pk)
            gew = np.clip(pk[mk] - 3 * boden, 0, None)
            # nur Abschnitte, in denen das Signal sicher da ist (Spitze ≥ 20 dB über dem Rauschen)
            if gew.sum() > 0 and pk[mk].max() > 100 * boden:
                ts.append((k + halb / 2) / a.rate)
                cs.append(float((fk[mk] * gew).sum() / gew.sum()))
        t_mitte = periode / 2
        if len(ts) >= 6 and not a.ohne_drift:
            c = np.polyfit(ts, cs, 2)
            mitte = float(np.polyval(c, t_mitte))
            t = np.arange(len(x)) / a.rate
            fverl = np.polyval(c, t) - mitte
            x = x * np.exp(-2j * np.pi * np.cumsum(fverl) / a.rate)
            print(f"Drift im Slot: {np.polyval(np.polyder(c), t_mitte):+.2f} Hz/s in der Mitte, "
                  f"Spannweite {np.ptp(np.polyval(c, np.array(ts))):.0f} Hz – herausgerechnet")
        ablage = mitte - (soll + 3.5 * mode.tone_spacing)
        verschiebung = a.dial - a.lo + ablage
        print(f"AFC: Signal bei {mitte:+.1f} Hz im Basisband, Ablage zur Sollage {ablage:+.1f} Hz "
              f"({ablage / a.lo * 1e6:+.2f} ppm; positiv = C5-LO zu tief)")
    n = np.arange(len(x))
    y = x * np.exp(-2j * np.pi * verschiebung / a.rate * n)  # Dial-Frequenz → 0 Hz
    # nur 0…4 kHz behalten (USB), dann auf 12 kS/s
    h = signal.firwin(255, 2000, fs=a.rate) * np.exp(2j * np.pi * 2000 / a.rate * np.arange(255))
    y = signal.lfilter(h, 1, y)
    y = signal.resample_poly(y, 6, 125)  # 250 k → 12 k
    audio = np.real(y)
    audio = audio / (np.max(np.abs(audio)) + 1e-12) * 0.5
    if a.wav:
        with wave.open(a.wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(12000)
            w.writeframes((audio * 32767).astype(np.int16).tobytes())
    if a.iq:
        np.save(a.iq, x)
    ergebnisse = decoder.decode_samples(audio, mode, sample_rate=12000)
    if not ergebnisse:
        print("Keine Dekodierung.")
        return 1
    for e in ergebnisse:
        print("DEKODIERT:", e.format() if hasattr(e, "format") else e)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
