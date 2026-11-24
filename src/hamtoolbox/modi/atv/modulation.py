"""AM-ATV (PAL B/G, Negativmodulation, Restseitenband, FM-Ton 5,5 MHz) und FM-ATV (FBAS mit
Ton-Unterträger 6,5 MHz) – Modulatoren und Demodulatoren im komplexen Basisband.

AM-ATV bei 10 MS/s: Bildträger 2,175 MHz unter der Gerätemitte; belegt Träger −1,25 … +5,6 MHz
(6,85 MHz, AFuV 70 cm: AM-TV bis 7 MHz). Pegel nach B/G: Synchronboden 100 %, Austastwert 75 %, Weiß ≈ 17 % (linear).
FM-ATV bei 20 MS/s: Träger in der Gerätemitte, Hub ±2,0 MHz für 1 V FBAS (Sync … Weiß), Ton-Unterträger
6,5 MHz mit ±0,4 MHz Hub; nach Carson belegt ±8,95 MHz (17,9 MHz; AFuV 23 cm FM-TV bis 18 MHz).
FM-ATV mit Preemphase nach CCIR-Empfehlung 405-1 (625 Zeilen, abschaltbar): relative Hub (dB) =
10·log[(1 + C f²)/(1 + B f²)] − A mit A = 11 dB, B = 0,4083, C = 10,2 (f in MHz), Übergang 1,51 MHz; der Hub
gilt beim Übergang. Der Empfänger macht die passende Deemphase.

Ton: FM mit ±50 kHz Spitzenhub bei Vollaussteuerung, Preemphase 50 µs; Quelle 1-kHz-Ton oder Audio (48 kHz) je
Vollbild (1920 Samples). Die Tonmodulation wird auf einem 16-fach gröberen Raster berechnet und linear
interpoliert (Phasenschritt dort höchstens 0,25 rad).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal as sp

from hamtoolbox.modi.atv import pal

AM, FM = "AM-ATV", "FM-ATV"


AUDIO_RATE = 48_000
TON_HUB_HZ = 50_000.0
CCIR405_A_DB, CCIR405_B, CCIR405_C = 11.0, 0.4083, 10.2


def ccir405(rate: float, invers: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Digitales Filter (bilinear) der Preemphase nach CCIR 405-1, 625 Zeilen; `invers` = Deemphase."""
    g = 10 ** (-CCIR405_A_DB / 20)
    wz = 2 * np.pi * 1e6 / np.sqrt(CCIR405_C)               # Nullstelle ≈ 0,31 MHz
    wp = 2 * np.pi * 1e6 / np.sqrt(CCIR405_B)               # Pol ≈ 1,57 MHz
    zaehler, nenner = [g / wz, g], [1 / wp, 1.0]            # H(s) = g (1 + s/wz) / (1 + s/wp)
    if invers:
        zaehler, nenner = nenner, zaehler
    b, a = sp.bilinear(zaehler, nenner, fs=rate)
    return b, a


@dataclass(frozen=True)
class AtvParameter:
    art: str = AM
    ton: bool = True          # Tonträger (1-kHz-Ton oder Audio der Quelle)
    preemphase: bool = True   # FM-ATV: CCIR 405-1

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
            if par.preemphase:
                self._pe_b, self._pe_a = ccir405(self.rate)
                self._pe_z = np.zeros(1)
        # Ton: Preemphase 50 µs (mit Begrenzung oberhalb ≈ 16 kHz), Integral der Tonfrequenz läuft weiter
        self._ton_b, self._ton_a = sp.bilinear([50e-6, 1.0], [1 / (2 * np.pi * 16e3), 1.0], fs=AUDIO_RATE)
        self._ton_z = np.zeros(1)
        self._ton_integral = 0.0
        self._ton_k = 0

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
                fest["ton"] = (0.2 * np.exp(2j * np.pi * (((5.5e6 + fc) * t) % 1.0))).astype(np.complex64)
            else:
                fest["unter"] = np.exp(2j * np.pi * ((6.5e6 * t) % 1.0)).astype(np.complex64)
            self._fest, self._fest_n = fest, n
        return self._fest

    def _ton_zeiger(self, audio: np.ndarray | None, n: int) -> np.ndarray:
        """Komplexer Zeiger der Tonmodulation exp(j·2π·Hub·∫a) für n Samples (ein Vollbild)."""
        m = int(round(AUDIO_RATE / pal.BILDRATE))               # 1920 Audio-Samples je Vollbild
        if audio is None:                                       # 1-kHz-Ton, 60 % Aussteuerung
            k = self._ton_k + np.arange(m)
            audio = 0.6 * np.sin(2 * np.pi * 1000.0 * k / AUDIO_RATE)
            self._ton_k += m
        a = np.zeros(m) if len(audio) == 0 else np.resize(np.asarray(audio, np.float64), m)
        a, self._ton_z = sp.lfilter(self._ton_b, self._ton_a, np.clip(a, -1, 1), zi=self._ton_z)
        integ = self._ton_integral + np.concatenate([[0.0], np.cumsum(a)]) / AUDIO_RATE    # m + 1 Stützstellen
        self._ton_integral = float(integ[-1] % (1.0 / TON_HUB_HZ))
        grob = 16
        stellen = np.linspace(0.0, m, n // grob + 1)
        zeiger = np.exp(2j * np.pi * TON_HUB_HZ * np.interp(stellen, np.arange(m + 1), integ))
        anteil = (np.arange(grob) / grob)[None, :]
        fein = zeiger[:-1, None] * (1 - anteil) + zeiger[1:, None] * anteil
        return fein.ravel()[:n].astype(np.complex64)

    def vollbild(self, rgb: np.ndarray, audio: np.ndarray | None = None) -> np.ndarray:
        """Ein Vollbild (40 ms) modulieren; `audio`: 1920 Samples (48 kHz, ±1) oder None für den 1-kHz-Ton."""
        v = self.fbas.vollbild(rgb)
        if self._dezimation > 1:
            v = self._dezi(v).real[::self._dezimation].astype(np.float32)
        fest = self._je_vollbild(len(v))
        if self.par.art == AM:
            a = np.clip(0.75 - v * np.float32(0.25 / 0.3), 0.02, 1.0)   # linear: Sync 100 %, Schwarz 75 %, Weiß ≈ 17 %
            y = self._vsb(a).astype(np.complex64) * fest["traeger"]
            if self.par.ton:
                y += fest["ton"] * self._ton_zeiger(audio, len(v))
            return (np.float32(0.75) * y).astype(np.complex64)
        # FM: FBAS −0,3 … 0,7 V → −2 … +2 MHz (beim Übergang der Preemphase), Ton-Unterträger 6,5 MHz
        x = self._tief(v).real
        mitte = 0.2
        if self.par.preemphase:
            x, self._pe_z = sp.lfilter(self._pe_b, self._pe_a, x, zi=self._pe_z)
            mitte *= 10 ** (-CCIR405_A_DB / 20)
        f = (4.0e6 * (x - mitte)).astype(np.float32)
        if self.par.ton:
            f += (0.4e6 * (fest["unter"] * self._ton_zeiger(audio, len(v))).real).astype(np.float32)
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
            if par.preemphase:
                self._de_b, self._de_a = ccir405(self.rate, invers=True)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        x = x - x.mean()                       # Gleichanteil/LO-Übersprechen des Empfängers
        if self.par.art == AM:
            return -np.abs(self._bp(x)).astype(np.float32)
        y = np.concatenate([[self._vorher], x])
        self._vorher = x[-1]
        d = np.angle(y[1:] * np.conj(y[:-1])).astype(np.float32)
        v = self._tief(d).real
        if self.par.preemphase:
            # Deemphase je Abschnitt (Fenster überlappen; das Filter schwingt in < 2 µs ein)
            v = sp.lfilter(self._de_b, self._de_a, v, zi=sp.lfilter_zi(self._de_b, self._de_a) * v[0])[0]
        return v.astype(np.float32)
