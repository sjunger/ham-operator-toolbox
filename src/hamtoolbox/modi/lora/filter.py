"""Filter für LoRa (aus SatSDR, satsdr/core/dsp/filters.py): Kaiser-Tiefpass, FIR-Dezimierer, Polyphasen-Umtaster."""

from __future__ import annotations

import math

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy import signal

DEFAULT_ATTENUATION_DB = 70.0


def lowpass_taps(sample_rate: float, passband: float, stopband: float,
                 attenuation_db: float = DEFAULT_ATTENUATION_DB) -> np.ndarray:
    """Tiefpass nach Kaiser-Fenster; Grenzfrequenz in der Mitte des Übergangs."""
    nyq = sample_rate / 2.0
    width = (stopband - passband) / nyq
    if width <= 0:
        raise ValueError("Sperrbereich muss oberhalb des Durchlassbereichs liegen")
    numtaps, beta = signal.kaiserord(attenuation_db, width)
    numtaps |= 1  # ungerade Länge → ganzzahlige Gruppenlaufzeit
    cutoff = (passband + stopband) / 2.0 / nyq
    return signal.firwin(numtaps, cutoff, window=("kaiser", beta)).astype(np.float64)


class FirDecimator:
    """FIR-Filter mit Dezimation um ``factor`` (1 = nur filtern), zustandsbehaftet.

    Ergebnis ist unabhängig davon, wie der Eingangsstrom in Blöcke geteilt wird.
    """

    def __init__(self, taps: np.ndarray, factor: int = 1):
        self.taps = np.asarray(taps)
        self.factor = int(factor)
        self._rev = self.taps[::-1].copy()
        self._hist: np.ndarray | None = None

    def reset(self) -> None:
        self._hist = None

    def process(self, x: np.ndarray) -> np.ndarray:
        ntaps = len(self.taps)
        if self._hist is None:
            self._hist = np.zeros(ntaps - 1, dtype=x.dtype if np.iscomplexobj(x) else np.float64)
        buf = np.concatenate((self._hist, x))
        n_windows = len(buf) - ntaps + 1
        if n_windows <= 0:
            self._hist = buf
            return np.zeros(0, dtype=np.result_type(buf, self.taps))
        windows = sliding_window_view(buf, ntaps)[:: self.factor]
        y = windows @ self._rev
        next_start = len(windows) * self.factor
        self._hist = buf[next_start:]
        return y


class PolyphaseResampler:
    """Rationaler Abtastratenwandler ``up/down`` (Polyphasen-FIR), zustandsbehaftet, auch komplex.

    Rechenaufwand je Ausgangswert = Taps je Phase (kein Nullenstopfen).
    """

    def __init__(self, up: int, down: int, taps_per_phase: int = 24, attenuation_db: float = 60.0):
        g = math.gcd(int(up), int(down))
        self.up, self.down = int(up) // g, int(down) // g
        n = taps_per_phase * self.up
        cutoff = 0.9 / max(self.up, self.down)  # relativ zur Nyquist-Frequenz der Zwischenrate
        beta = signal.kaiser_beta(attenuation_db)
        proto = signal.firwin(n, cutoff, window=("kaiser", beta)) * self.up
        self.k = taps_per_phase
        # Phase p: Taps h[p + m·up], m = 0…k−1 (für x[base − m])
        self._phases = np.stack([proto[p::self.up][: self.k] for p in range(self.up)])
        self._hist: np.ndarray | None = None
        self._t = 0  # nächster Ausgang in Einheiten der Zwischenrate (Eingangsindex·up + Phase)

    def process(self, x: np.ndarray) -> np.ndarray:
        if self._hist is None:
            self._hist = np.zeros(self.k - 1, dtype=np.result_type(x, np.complex64)
                                  if np.iscomplexobj(x) else np.float64)
        buf = np.concatenate((self._hist, x))
        n_in = len(buf)
        # Ausgang n nutzt base = t // up (Index in buf, inkl. Vorlauf k−1), Phase t % up
        last_t = (n_in - self.k) * self.up + (self.up - 1)
        if self._t > last_t:
            self._hist = buf[-(self.k - 1):] if self.k > 1 else buf[:0]
            self._t -= (n_in - (self.k - 1)) * self.up
            return np.zeros(0, dtype=buf.dtype)
        ts = np.arange(self._t, last_t + 1, self.down)
        base = ts // self.up + (self.k - 1)
        phase = ts % self.up
        win = sliding_window_view(buf, self.k)[base - (self.k - 1)][:, ::-1]
        y = np.einsum("ij,ij->i", win, self._phases[phase])
        next_t = int(ts[-1]) + self.down
        consumed = n_in - (self.k - 1)
        self._t = next_t - consumed * self.up
        self._hist = buf[consumed:]
        return y


def factorize_decimation(ratio: int, max_stage: int = 10) -> list[int]:
    """Zerlegt ein Dezimationsverhältnis in Stufen ≤ ``max_stage`` (größte zuerst)."""
    factors = []
    remaining = ratio
    while remaining > 1:
        for f in range(min(max_stage, remaining), 1, -1):
            if remaining % f == 0:
                factors.append(f)
                remaining //= f
                break
        else:
            raise ValueError(f"Verhältnis {ratio} hat einen Primfaktor > {max_stage}")
    return factors


def plan_decimation(sample_rate: float, min_rate: float) -> tuple[list[int], float]:
    """Größter ganzzahliger Teiler (in Stufen ≤ 10 zerlegbar), der mindestens ``min_rate`` lässt."""
    for d in range(max(1, int(sample_rate // max(min_rate, 1.0))), 0, -1):
        try:
            factors = factorize_decimation(d)
        except ValueError:
            continue
        return factors, sample_rate / d
    return [], sample_rate
