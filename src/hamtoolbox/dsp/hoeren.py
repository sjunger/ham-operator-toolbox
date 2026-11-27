"""Hörbetrieb (nur Empfang): Demodulation USB, LSB, AM und FM aus dem komplexen Basisband (Dial bei 0 Hz) mit
Filterbreite, automatischer Lautstärkeregelung (AGC) und Rauschsperre; Ausgabe 48 kHz für die Tonausgabe.

* USB/LSB: komplexer Bandpass 200 Hz … Breite über bzw. unter dem Dial, Realteil.
* AM: Tiefpass ±Breite/2 um den Dial, Hüllkurve, Gleichanteil weg.
* FM (Schmalband): Tiefpass ±Breite/2, Diskriminator, Deemphase 750 µs, Hochpass 300 Hz (Subton weg).

Alle Filter halten ihren Zustand über Blockgrenzen. Eingang: 12 kS/s (SSB, AM) bzw. 48 kS/s (FM, Breitkanal).
"""

from __future__ import annotations

import numpy as np
from scipy import signal

ARTEN = ("USB", "LSB", "AM", "FM")
BREITEN = {"USB": (1800, 2400, 2700, 3000), "LSB": (1800, 2400, 2700, 3000), "AM": (4000, 6000, 9000),
           "FM": (8000, 11000, 12000)}
STANDARD_BREITE = {"USB": 2700, "LSB": 2700, "AM": 6000, "FM": 11000}
AUSGANG = 48_000


def belegung(art: str, breite_hz: float) -> tuple[float, float]:
    """Vom Filter belegter Bereich relativ zum Dial (Hz): USB darüber, LSB darunter, AM/FM symmetrisch."""
    if art == "USB":
        return 0.0, float(breite_hz)
    if art == "LSB":
        return -float(breite_hz), 0.0
    return -breite_hz / 2, breite_hz / 2


def dial_grenzen(art: str, breite_hz: float, band_von: float, band_bis: float) -> tuple[float, float]:
    """Dial-Bereich (Hz), in dem das Empfangsfilter ganz im Amateurband bleibt."""
    unten, oben = belegung(art, breite_hz)
    return band_von - unten, band_bis - oben


def eingangsrate(art: str) -> int:
    return 48_000 if art == "FM" else 12_000


class Demodulator:
    def __init__(self, art: str = "USB", breite_hz: float | None = None):
        if art not in ARTEN:
            raise ValueError(f"Unbekannte Demodulation: {art}")
        self.art = art
        self.breite = float(breite_hz or STANDARD_BREITE[art])
        self.rate = eingangsrate(art)
        n = 255
        if art in ("USB", "LSB"):
            mitte = (200.0 + self.breite) / 2
            h = signal.firwin(n, (self.breite - 200.0) / 2, fs=self.rate)
            vorz = 1 if art == "USB" else -1
            self.h = (h * np.exp(vorz * 2j * np.pi * mitte / self.rate * np.arange(n))).astype(np.complex64)
        else:
            self.h = signal.firwin(n, self.breite / 2, fs=self.rate).astype(np.complex64)
        self._zi = np.zeros(n - 1, np.complex64)
        self._vorher = np.complex64(1)
        self._hp_b, self._hp_a = signal.butter(2, 300.0 if art == "FM" else 100.0, "highpass", fs=self.rate)
        self._hp_zi = np.zeros(2)
        if art == "FM":
            tau = 750e-6                                   # Deemphase (Schmalband-FM)
            a = np.exp(-1.0 / (self.rate * tau))
            self._de_b, self._de_a = [1 - a], [1, -a]
            self._de_zi = np.zeros(1)
        self._agc = 1e-3
        self.agc = True                                    # aus: Verstärkung bleibt, wie sie zuletzt war
        self.pegel_db = -150.0                             # Leistung im Filter (dBFS)
        hoch = AUSGANG // self.rate
        self._hoch = hoch
        self._ip = signal.firwin(8 * hoch + 1, 0.45 / hoch) * hoch if hoch > 1 else None
        self._ip_zi = np.zeros(8 * hoch) if hoch > 1 else None

    def __call__(self, z: np.ndarray, sperre_db: float | None = None) -> np.ndarray:
        """Basisband → Audio 48 kHz (float, etwa ±0,3); bei geschlossener Rauschsperre Stille."""
        z = np.asarray(z, np.complex64)
        if not len(z):
            return np.zeros(0, np.float32)
        y, self._zi = signal.lfilter(self.h, 1.0, z, zi=self._zi)
        leistung = float(np.mean(np.abs(y) ** 2)) + 1e-20
        self.pegel_db = 10 * np.log10(leistung)
        if self.art in ("USB", "LSB"):
            a = np.real(y)
        elif self.art == "AM":
            a = np.abs(y)
        else:
            v = np.concatenate([[self._vorher], y])
            self._vorher = v[-1]
            a = np.angle(v[1:] * np.conj(v[:-1]))
            a, self._de_zi = signal.lfilter(self._de_b, self._de_a, a, zi=self._de_zi)
        a, self._hp_zi = signal.lfilter(self._hp_b, self._hp_a, a, zi=self._hp_zi)
        # AGC: schneller Angriff, langsames Abklingen
        spitze = float(np.max(np.abs(a))) if len(a) else 0.0
        if self.agc:
            self._agc = spitze if spitze > self._agc else 0.995 ** (len(a) / 100) * self._agc + 1e-12
        a = a * (0.3 / max(self._agc, 1e-9))
        if sperre_db is not None and self.pegel_db < sperre_db:
            a = np.zeros_like(a)
        if self._ip is not None:
            u = np.zeros(len(a) * self._hoch)
            u[::self._hoch] = a
            a, self._ip_zi = signal.lfilter(self._ip, 1.0, u, zi=self._ip_zi)
        return np.clip(a, -1.0, 1.0).astype(np.float32)
