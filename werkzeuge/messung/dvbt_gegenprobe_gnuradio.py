#!/usr/bin/env python3
"""DVB-T-Gegenprobe mit GNU Radio (gr-dtv): eine IQ-Aufnahme von `datv_live.py --iq` durch die
DVB-T-Empfangskette von gr-dtv schicken und den Transportstrom schreiben (unabhängige Umsetzung).

    .venv/bin/python dvbt_gegenprobe_gnuradio.py vorbereiten aufnahme.npy      # → aufnahme.npy.cf32 (venv)
    <gnuradio-python> dvbt_gegenprobe_gnuradio.py empfangen aufnahme.npy ausgabe.ts

Schritt 1 (Mischen, auf 8/7 · Kanal umtasten) braucht scipy und läuft im venv von HAM Operator Toolbox, Schritt 2 mit
dem Python von GNU Radio (Homebrew: /opt/homebrew/opt/gnuradio/libexec/venv/bin/python).
"""

from __future__ import annotations

import json
import sys
from fractions import Fraction

import numpy as np


def vorbereiten(quelle: str) -> None:
    from scipy import signal
    info = json.load(open(quelle + ".json"))
    p = info["parameter"]
    x = np.load(quelle)
    rate = info["rate"]
    fs = p["kanal_hz"] * 8 / 7
    ablage = info["signal_hz"] - info["mitte_hz"]
    x = x * np.exp(-2j * np.pi * ablage * np.arange(len(x)) / rate)
    fr = Fraction(fs / rate).limit_denominator(1000)
    y = signal.resample_poly(x, fr.numerator, fr.denominator).astype(np.complex64)
    y = y / (np.sqrt(np.mean(np.abs(y) ** 2)) + 1e-12)
    y.tofile(quelle + ".cf32")


def empfangen(quelle: str, ziel: str) -> None:
    from gnuradio import blocks, dtv, fft, gr
    from gnuradio.fft import window
    p = json.load(open(quelle + ".json"))["parameter"]
    roh = quelle + ".cf32"
    mod = {"QPSK": dtv.MOD_QPSK, "16QAM": dtv.MOD_16QAM, "64QAM": dtv.MOD_64QAM}[p["modulation"]]
    rate_c = {"1/2": dtv.C1_2, "2/3": dtv.C2_3, "3/4": dtv.C3_4, "5/6": dtv.C5_6, "7/8": dtv.C7_8}[p["coderate"]]
    schutz = {"1/32": dtv.GI_1_32, "1/16": dtv.GI_1_16, "1/8": dtv.GI_1_8, "1/4": dtv.GI_1_4}[p["schutz"]]
    cp = {"1/32": 64, "1/16": 128, "1/8": 256, "1/4": 512}[p["schutz"]]

    tb = gr.top_block()
    src = blocks.file_source(gr.sizeof_gr_complex, roh, False)
    acq = dtv.dvbt_ofdm_sym_acquisition(1, 2048, 1705, cp, 30)
    ft = fft.fft_vcc(2048, True, window.rectangular(2048), True, 1)
    ref = dtv.dvbt_demod_reference_signals(gr.sizeof_gr_complex, 2048, 1512, mod, dtv.NH, rate_c, rate_c,
                                           schutz, dtv.T2k, False, 0)
    sym = dtv.dvbt_symbol_inner_interleaver(1512, dtv.T2k, 0)
    demap = dtv.dvbt_demap(1512, mod, dtv.NH, dtv.T2k, 1.0)
    bit = dtv.dvbt_bit_inner_deinterleaver(1512, mod, dtv.NH, dtv.T2k)
    vit = dtv.dvbt_viterbi_decoder(mod, dtv.NH, rate_c, 768)
    conv = dtv.dvbt_convolutional_deinterleaver(136, 12, 17)
    rs = dtv.dvbt_reed_solomon_dec(2, 8, 0x11d, 255, 239, 8, 51, 8)
    ent = dtv.dvbt_energy_descramble(8)
    snk = blocks.file_sink(gr.sizeof_char, ziel, False)
    snk.set_unbuffered(False)
    v2s = blocks.vector_to_stream(gr.sizeof_char, 1512)
    tb.connect(src, acq, ft, ref, demap, sym, bit, v2s, vit, conv, rs, ent, snk)
    tb.run()


def main() -> int:
    if sys.argv[1] == "vorbereiten":
        vorbereiten(sys.argv[2])
    else:
        empfangen(sys.argv[2], sys.argv[3])
    return 0


if __name__ == "__main__":
    sys.exit(main())
