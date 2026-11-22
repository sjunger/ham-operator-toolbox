"""Spektrum und Wasserfall aus einem I/Q-Strom.

Thread-sicher: `verarbeite()` läuft im Gerätethread, `abholen()` im GUI-Takt. Je Wasserfallzeile wird
über mehrere FFTs gemittelt (Leistung), die Zeilen landen in einem Ringpuffer. Pegel in dBFS
(unkalibriert; Vollaussteuerung eines Sinus = 0 dBFS bei Hann-Fenster nach Normierung).
"""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass

import numpy as np

from hamtoolbox.geraete.basis import IqBlock


@dataclass
class Zeile:
    db: np.ndarray          # Leistung je Bin in dBFS, fftshift (negativ → positiv)
    mitte_hz: float
    rate: float
    t_utc: float | None
    luecke: bool


class Spektrum:
    def __init__(self, fft: int = 4096, zeilen_pro_s: float = 10.0, max_zeilen: int = 600):
        self.fft = fft
        self.zeilen_pro_s = zeilen_pro_s
        self._fenster = np.hanning(fft).astype(np.float32)
        self._norm = float(np.sum(self._fenster)) ** 2
        self._lock = threading.Lock()
        self._rest = np.zeros(0, np.complex64)
        self._summe = np.zeros(fft, np.float64)
        self._anzahl = 0
        self._luecke = False
        self._zeilen: deque[Zeile] = deque(maxlen=max_zeilen)
        self._neu: list[Zeile] = []
        self._mitte = 0.0
        self._rate = 0.0
        self._t = None

    def zuruecksetzen(self) -> None:
        with self._lock:
            self._rest = np.zeros(0, np.complex64)
            self._summe[:] = 0
            self._anzahl = 0
            self._zeilen.clear()
            self._neu.clear()

    def verarbeite(self, b: IqBlock) -> None:
        with self._lock:
            if b.mitte_hz != self._mitte or b.rate != self._rate:
                # Neue Abstimmung: angefangene Mittelung verwerfen
                self._rest = np.zeros(0, np.complex64)
                self._summe[:] = 0
                self._anzahl = 0
                self._mitte, self._rate = b.mitte_hz, b.rate
            self._luecke |= b.luecke
            x = np.concatenate([self._rest, b.samples]) if len(self._rest) else b.samples
            ffts_pro_zeile = max(1, int(b.rate / self.zeilen_pro_s / self.fft))
            n = (len(x) // self.fft) * self.fft
            if n:
                bloecke = x[:n].reshape(-1, self.fft) * self._fenster
                p = np.abs(np.fft.fft(bloecke, axis=1)) ** 2 / self._norm
                for zeile in p:
                    if self._anzahl == 0:
                        self._t = b.t_utc
                    self._summe += zeile
                    self._anzahl += 1
                    if self._anzahl >= ffts_pro_zeile:
                        db = 10 * np.log10(np.fft.fftshift(self._summe / self._anzahl) + 1e-20)
                        z = Zeile(db.astype(np.float32), self._mitte, self._rate, self._t, self._luecke)
                        self._zeilen.append(z)
                        self._neu.append(z)
                        self._summe[:] = 0
                        self._anzahl = 0
                        self._luecke = False
            self._rest = x[n:].copy()

    def abholen(self) -> list[Zeile]:
        """Seit dem letzten Aufruf neu entstandene Zeilen."""
        with self._lock:
            neu, self._neu = self._neu, []
            return neu

    def frequenzachse(self, mitte_hz: float, rate: float) -> np.ndarray:
        return mitte_hz + np.fft.fftshift(np.fft.fftfreq(self.fft, 1 / rate))
