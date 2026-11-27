"""LoRa-Sender für Tests: Präambel, Sync-Wort, 2¼ Down-Chirps, Datensymbole – komplexes Basisband.

Durchgehende Zeitachse: jede Probe bekommt die Momentanfrequenz ihrer exakten Chip-Position
(Mitte des Abtastintervalls), auch bei nicht ganzzahligem Verhältnis Rate/Bandbreite.
Bei fs = B entspricht das [T20] Gl. (1): Phasenschritt 2π((n + ½ + s)/N − ½), phasenstetig.
"""

from __future__ import annotations

import numpy as np

from hamtoolbox.modi.lora import conventions as conv
from hamtoolbox.modi.lora.phy import LoraParams, encode


def _segments(p: LoraParams, data: list[int]) -> list[tuple[int, bool, float]]:
    """(Symbol, Down-Chirp?, Länge in Chips) für den ganzen Rahmen."""
    n = p.n
    sync = [((p.sync_word >> 4) & 0xF) * conv.SYNC_NIBBLE_FACTOR, (p.sync_word & 0xF) * conv.SYNC_NIBBLE_FACTOR]
    seg = [(0, False, float(n))] * p.preamble
    seg += [(s, False, float(n)) for s in sync]
    seg += [(0, True, float(n))] * 2 + [(0, True, n / 4.0)]
    seg += [(s, False, float(n)) for s in data]
    return seg


GEN_OS = 8  # ganzzahlige Überabtastung beim Erzeugen (Faltungssprünge fallen auf Abtastgrenzen)


def frame_iq(payload: bytes, p: LoraParams, rate: float | None = None, symbols: list[int] | None = None) -> np.ndarray:
    """Rahmen mit Rate ``rate``; bei nicht ganzzahligem Verhältnis zu B: erst GEN_OS·B, dann umgetastet."""
    rate = float(rate or p.bandwidth)
    os = rate / p.bandwidth
    if abs(os - round(os)) > 1e-9:
        from fractions import Fraction

        from scipy import signal

        hi = frame_iq(payload, p, GEN_OS * p.bandwidth, symbols)
        ratio = Fraction(rate / (GEN_OS * p.bandwidth)).limit_denominator(10_000)
        return signal.resample_poly(hi, ratio.numerator, ratio.denominator).astype(np.complex64)
    data = encode(payload, p) if symbols is None else symbols
    seg = _segments(p, data)
    lengths = np.array([s[2] for s in seg])
    starts = np.concatenate(([0.0], np.cumsum(lengths)))
    total_chips = starts[-1]
    count = int(np.floor(total_chips * rate / p.bandwidth))
    u = (np.arange(count) + 0.5) * p.bandwidth / rate  # Chip-Position in Intervallmitte
    idx = np.minimum(np.searchsorted(starts, u, side="right") - 1, len(seg) - 1)
    sym = np.array([s[0] for s in seg])[idx]
    down = np.array([s[1] for s in seg])[idx]
    local = u - starts[idx]
    f = (((sym + local) % p.n) / p.n - 0.5) * p.bandwidth
    f = np.where(down, -f, f)
    return np.exp(2j * np.pi * np.cumsum(f) / rate).astype(np.complex64)


def chirp(symbol: int, n: int, bandwidth: float, rate: float, down: bool = False) -> np.ndarray:
    """Einzelner Chirp (für Tests der Demodulation)."""
    k = np.arange(int(round(n * rate / bandwidth)))
    u = (k + 0.5) * bandwidth / rate
    f = (((symbol + u) % n) / n - 0.5) * bandwidth
    return np.exp(2j * np.pi * np.cumsum(-f if down else f) / rate)
