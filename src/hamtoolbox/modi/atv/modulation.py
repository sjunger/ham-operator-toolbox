"""AM-ATV (PAL B/G, Negativmodulation, Restseitenband, FM-Ton 5,5 MHz) und FM-ATV (FBAS mit
Ton-Unterträger 6,5 MHz) – Modulatoren und Demodulatoren im komplexen Basisband.

AM-ATV bei 10 MS/s: Bildträger 2,175 MHz unter der Gerätemitte; belegt Träger −1,25 … +5,6 MHz
(6,85 MHz, AFuV 70 cm: AM-TV bis 7 MHz). Pegel nach B/G: Synchronboden 100 %, Austastwert 75 %, Weiß ≈ 17 % (linear).
FM-ATV bei 20 MS/s: Träger in der Gerätemitte, Hub ±2,0 MHz für 1 V FBAS (Sync … Weiß), Ton-Unterträger
6,5 MHz mit ±0,4 MHz Hub; nach Carson belegt ±8,95 MHz (17,9 MHz; AFuV 23 cm FM-TV bis 18 MHz).
Ohne Preemphase (CCIR 405) – Empfänger mit Deemphase zeigen das Bild etwas weicher.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal as sp

from hamtoolbox.modi.atv import pal

AM, FM = "AM-ATV", "FM-ATV"


@dataclass(frozen=True)
class AtvParameter:
    art: str = AM
    ton: bool = True          # Tonträger mit 1-kHz-Ton

    @property
    def rate(self) -> float:
        return 10e6 if self.art == AM else 20e6

    @property
    def traeger_ablage(self) -> float:
        """Bildträger (AM) bzw. Träger (FM) relativ zur Gerätemitte."""
        return -2.175e6 if self.art == AM else 0.0

    def belegt(self, f_traeger: float) -> tuple[float, float]:
        if self.art == AM:
            return f_traeger - 1.25e6, f_traeger + (5.6e6 if self.ton else 5.0e6)
        return f_traeger - 8.95e6, f_traeger + 8.95e6

    @property
    def bandbreite(self) -> float:
        von, bis = self.belegt(0.0)
        return bis - von

    def mitte(self, f_traeger: float) -> float:
        return f_traeger - self.traeger_ablage


def _komplexer_bandpass(rate: float, von: float, bis: float, uebergang: float) -> np.ndarray:
    """FIR, der (komplex) von … bis Hz durchlässt: verschobener Tiefpass."""
    mitte, halb = (von + bis) / 2, (bis - von) / 2
    n = int(4 * rate / uebergang) | 1
    h = sp.firwin(n, halb + uebergang / 2, fs=rate)
    return (h * np.exp(2j * np.pi * mitte / rate * (np.arange(n) - n // 2))).astype(np.complex64)


class _Fir:
    """Fortlaufende FIR-Filterung blockweise (Zustand über Blockgrenzen)."""

    def __init__(self, h: np.ndarray):
        self.h = h
        self._rest = np.zeros(len(h) - 1, np.result_type(h, np.complex64))

    def __call__(self, x: np.ndarray) -> np.ndarray:
        voll = np.concatenate([self._rest, x.astype(self._rest.dtype)])
        self._rest = voll[-(len(self.h) - 1):]
        return sp.oaconvolve(voll, self.h, mode="valid")


class Modulator:
    """FBAS-Vollbilder → komplexe Samples bei `par.rate` (Spitzenamplitude ≤ 0,9)."""

    def __init__(self, par: AtvParameter, farbe: bool = True):
        self.par = par
        self.rate = par.rate
        # FBAS mindestens mit 20 MS/s erzeugen: Das obere Farbseitenband (bis 5,7 MHz) läge bei 10 MS/s über
        # der Nyquistgrenze. Für AM-ATV danach auf 5 MHz begrenzen und auf 10 MS/s dezimieren.
        self._dezimation = max(1, int(round(20e6 / self.rate)))
        self.fbas = pal.FbasErzeuger(self.rate * self._dezimation, farbe)
        if self._dezimation > 1:
            self._dezi = _Fir(sp.firwin(81, 4.9e6, fs=self.rate * self._dezimation).astype(np.float32))
        self._k = 0
        if par.art == AM:
            self._vsb = _Fir(_komplexer_bandpass(self.rate, -0.75e6, 4.6e6, 0.4e6))
        else:
            self._tief = _Fir(sp.firwin(61, 5.0e6, fs=self.rate).astype(np.float32))
            self._phase = 0.0

    @property
    def breite(self) -> int:
        return self.fbas.breite

    def _je_vollbild(self, n: int) -> dict:
        """Bildträger, Tonträger und Ton-Unterträger: Ganzzahlige Schwingungen je Vollbild (40 ms), daher
        einmal berechnet und je Vollbild wiederverwendet."""
        if getattr(self, "_fest_n", None) != n:
            t = np.arange(n) / self.rate
            fest = {}
            if self.par.art == AM:
                fc = self.par.traeger_ablage
                fest["traeger"] = np.exp(2j * np.pi * ((fc * t) % 1.0)).astype(np.complex64)
                if self.par.ton:
                    fest["ton"] = (0.2 * np.exp(2j * np.pi * (((5.5e6 + fc) * t) % 1.0)
                                                + 1j * 30.0 * np.sin(2 * np.pi * 1000.0 * t))).astype(np.complex64)
            elif self.par.ton:
                fest["unter"] = (0.4e6 * np.cos(2 * np.pi * ((6.5e6 * t) % 1.0)
                                                + 50.0 * np.sin(2 * np.pi * 1000.0 * t))).astype(np.float32)
            self._fest, self._fest_n = fest, n
        return self._fest

    def vollbild(self, rgb: np.ndarray) -> np.ndarray:
        v = self.fbas.vollbild(rgb)
        if self._dezimation > 1:
            v = self._dezi(v).real[::self._dezimation].astype(np.float32)
        fest = self._je_vollbild(len(v))
        if self.par.art == AM:
            a = np.clip(0.75 - v * np.float32(0.25 / 0.3), 0.02, 1.0)   # linear: Sync 100 %, Schwarz 75 %, Weiß ≈ 17 %
            y = self._vsb(a).astype(np.complex64) * fest["traeger"]
            if self.par.ton:
                y += fest["ton"]
            return (np.float32(0.75) * y).astype(np.complex64)
        # FM: FBAS −0,3 … 0,7 V → −2 … +2 MHz, Ton-Unterträger 6,5 MHz
        f = (4.0e6 * (self._tief(v).real - 0.2)).astype(np.float32)
        if self.par.ton:
            f += fest["unter"]
        ph = np.cumsum(f, dtype=np.float64)
        ph *= 2 * np.pi / self.rate
        ph += self._phase
        self._phase = float(ph[-1] % (2 * np.pi))
        ph32 = (ph % (2 * np.pi)).astype(np.float32)
        y = np.empty(len(ph32), np.complex64)
        y.real, y.imag = np.cos(ph32), np.sin(ph32)
        y *= np.float32(0.9)
        return y


class Demodulator:
    """Komplexe Samples (Gerätemitte wie beim Senden) → FBAS (Synchronimpulse unten, beliebige Skala)."""

    def __init__(self, par: AtvParameter):
        self.par = par
        self.rate = par.rate
        if par.art == AM:
            fc = par.traeger_ablage
            self._bp = _Fir(_komplexer_bandpass(self.rate, fc - 1.25e6, fc + 4.9e6, 0.3e6))
        else:
            self._tief = _Fir(sp.firwin(81, 5.0e6, fs=self.rate).astype(np.float32))
            self._vorher = np.complex64(0)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        x = x - x.mean()                       # Gleichanteil/LO-Übersprechen des Empfängers
        if self.par.art == AM:
            return -np.abs(self._bp(x)).astype(np.float32)
        y = np.concatenate([[self._vorher], x])
        self._vorher = x[-1]
        d = np.angle(y[1:] * np.conj(y[:-1])).astype(np.float32)
        return self._tief(d).real.astype(np.float32)
