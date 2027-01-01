"""FreeDATA über das SDR: Empfang aus dem USB-Audio der App (12 kS/s → 8 kS/s, Pegelregelung → Demodulator) und
Senden eines fertigen 8-kHz-Bursts als USB-Signal (analytisches Signal, Amplitude bleibt erhalten – OFDM braucht
sie) mit der Geräterate, wie die FreeDV-Quelle. Halbduplex: während der eigenen Aussendung wird nicht dekodiert."""

from __future__ import annotations

import threading

import numpy as np
import scipy.signal as sp

from hamtoolbox.modi.freedata import modem
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE

RATE = modem.RATE
#: belegte Audiobandbreite je Modus (Mitte 1500 Hz)
BREITE_HZ = {FREEDV_MODE.signalling: 500, FREEDV_MODE.signalling_ack: 500, FREEDV_MODE.datac4: 250,
             FREEDV_MODE.data_ofdm_500: 500, FREEDV_MODE.datac1: 1700, FREEDV_MODE.data_ofdm_2438: 2438}


def belegt(mode: FREEDV_MODE) -> tuple[float, float]:
    """Belegter Bereich relativ zum Dial (Hz)."""
    b = BREITE_HZ.get(mode, 2438)
    return 1500.0 - b / 2 - 50, 1500.0 + b / 2 + 50


class Empfaenger:
    """`zufuehren(audio12k)` aus der App; gefundene Rahmen gehen an `ziel(Empfangen)`."""

    def __init__(self, ziel, modi: list[FREEDV_MODE] | None = None):
        from hamtoolbox.dsp.kanal import Umtaster
        self.dem = modem.Demodulator(modi)
        self.ziel = ziel
        self.sendet = threading.Event()
        self._runter = Umtaster(12_000, RATE, durchlass_hz=3_600)
        self._pegel = 0.0
        self._lock = threading.Lock()
        self.snr = 0

    def setze_modi(self, modi) -> None:
        with self._lock:
            self.dem.setze_modi(list(modi))

    def zufuehren(self, audio12k: np.ndarray) -> None:
        if not len(audio12k):
            return
        x8 = self._runter(np.asarray(audio12k, np.complex64)).real.astype(np.float64)
        if not len(x8):
            return
        if self.sendet.is_set():
            return
        rms = float(np.sqrt(np.mean(x8 ** 2))) + 1e-9
        self._pegel = rms if self._pegel == 0.0 else 0.95 * self._pegel + 0.05 * rms
        a = np.clip(x8 * (3_000.0 / self._pegel), -32767, 32767).astype(np.int16)
        with self._lock:
            gefunden = self.dem.zufuehren(a)
        for e in gefunden:
            self.snr = e.snr
            self.ziel(e)

    def beenden(self) -> None:
        with self._lock:
            self.dem.schliessen()


class BurstQuelle:
    """Sendequelle für `geraet.starte_senden`: Burst (int16, 8 kHz oder `rate_ein`) → USB bei `ablage_hz` mit der Geräterate."""

    def __init__(self, audio8k: np.ndarray, rate: float, ablage_hz: float, rate_ein: int = RATE):
        from hamtoolbox.dsp.kanal import Umtaster
        x = np.asarray(audio8k, np.float32) / 32768.0
        n = 129
        h = sp.firwin(n, 1_400.0, fs=rate_ein)
        hil = (h * np.exp(2j * np.pi * 1_500.0 / rate_ein * (np.arange(n) - n // 2))).astype(np.complex64)
        a = sp.oaconvolve(np.concatenate([x, np.zeros(n)]).astype(np.complex64), hil, mode="full")
        y = Umtaster(rate_ein, rate, durchlass_hz=3_000)(a.astype(np.complex64))
        k = np.arange(len(y))
        y = y * np.exp(2j * np.pi * ((ablage_hz / rate * k) % 1.0))
        spitze = float(np.max(np.abs(y))) or 1.0
        self._y = (0.9 * y / spitze).astype(np.complex64)
        self._pos = 0
        self.fertig = threading.Event()
        self.dauer_s = len(audio8k) / rate_ein

    def __call__(self, n: int) -> np.ndarray | None:
        if self._pos >= len(self._y):
            self.fertig.set()
            return None
        y = self._y[self._pos:self._pos + n]
        self._pos += n
        if len(y) < n:
            y = np.concatenate([y, np.zeros(n - len(y), np.complex64)])
        return y

    def beenden(self) -> None:
        self._pos = len(self._y)
        self.fertig.set()
