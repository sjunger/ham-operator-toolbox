"""ATV-Ton: FM-Tonträger (AM-ATV: Bildträger + 5,5 MHz) bzw. Ton-Unterträger (FM-ATV: 6,5 MHz im FBAS)
herausschneiden, FM-demodulieren, Deemphase 50 µs, auf 48 kHz umtasten.

Die Kanalwahl arbeitet mit Overlap-Save im Frequenzbereich: Je FFT-Block (65536 Samples) werden die Bins um
den Tonträger genommen (Dezimation 64 → 156,25 bzw. 312,5 kS/s); die Phase wird über den absoluten
Sample-Index fortgeführt, damit der Ton ohne Sprünge bleibt.
"""

from __future__ import annotations

import numpy as np
from scipy import signal as sp

from hamtoolbox.modi.atv.modulation import AM, AtvParameter

AUDIO_RATE = 48_000
HUB_HZ = 50_000.0          # Spitzenhub des Tons (entspricht Vollaussteuerung)


class Kanalwahl:
    """Komplexen (oder reellen) Strom bei `rate` → schmaler Kanal um `f_mitte` bei rate / dezimation."""

    def __init__(self, rate: float, f_mitte: float, dezimation: int = 64, laenge: int = 1 << 16):
        self.rate, self.L, self.D = rate, laenge, dezimation
        self.K = laenge // dezimation
        self.P = laenge // 4                                   # Überlappung (verworfen)
        self.H = laenge - self.P
        self.k0 = int(round(f_mitte / rate * laenge))
        k = np.arange(-self.K // 2, self.K // 2)
        self._bins = (self.k0 + k) % laenge
        rand = np.abs(k) / (self.K / 2)
        self._fenster = np.clip((1.0 - rand) / 0.15, 0.0, 1.0).astype(np.float32)   # weiche Kanten
        self._puffer = np.zeros(self.P, np.complex64)
        self._n = -self.P                                        # absoluter Index des Pufferanfangs
        self.ausgangsrate = rate / dezimation

    def __call__(self, x: np.ndarray) -> np.ndarray:
        self._puffer = np.concatenate([self._puffer, x.astype(np.complex64)])
        teile = []
        while len(self._puffer) >= self.L:
            seg = self._puffer[:self.L]
            spektrum = np.fft.fft(seg)[self._bins] * self._fenster
            y = np.fft.ifft(np.fft.ifftshift(spektrum)) * (self.K / self.L)
            y *= np.exp(-2j * np.pi * ((self.k0 * self._n / self.L) % 1.0))
            teile.append(y[self.P // self.D:].astype(np.complex64))
            self._puffer = self._puffer[self.H:]
            self._n += self.H
        return np.concatenate(teile) if teile else np.zeros(0, np.complex64)


class TonDemodulator:
    """IQ-Blöcke wie beim Bildempfang → Audio (float32, 48 kHz, ±1 bei Vollhub)."""

    def __init__(self, par: AtvParameter):
        self.par = par
        rate = par.rate
        if par.art == AM:
            self.kanal = Kanalwahl(rate, par.traeger_ablage + 5.5e6)
        else:
            self.kanal = Kanalwahl(rate, 6.5e6)
            self._vorher = np.complex64(0)
        r = self.kanal.ausgangsrate
        self._fm_vorher = np.complex64(0)
        a = np.exp(-1.0 / (r * 50e-6))                          # Deemphase 50 µs (Einpol)
        self._de_b, self._de_a = [1 - a], [1, -a]
        self._de_z = np.zeros(1)
        self._hp_b, self._hp_a = sp.butter(1, 30.0, "highpass", fs=r)     # Gleichanteil aus Frequenzablage
        self._hp_z = sp.lfilter_zi(self._hp_b, self._hp_a) * 0
        self._tp_b = sp.firwin(127, 15_000.0, fs=r)
        self._tp_z = np.zeros(len(self._tp_b) - 1)
        self._schritt = r / AUDIO_RATE                           # Eingangssamples je Audiosample
        self._t = 0.0
        self._rest = np.zeros(0, np.float32)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if self.par.art != AM:
            # FM-ATV: erst das ganze Signal demodulieren, der Ton liegt als Unterträger im FBAS
            y = np.concatenate([[self._vorher], x])
            self._vorher = x[-1] if len(x) else self._vorher
            x = np.angle(y[1:] * np.conj(y[:-1])).astype(np.float32)
        k = self.kanal(x)
        if not len(k):
            return np.zeros(0, np.float32)
        y = np.concatenate([[self._fm_vorher], k])
        self._fm_vorher = k[-1]
        f = np.angle(y[1:] * np.conj(y[:-1])) * (self.kanal.ausgangsrate / (2 * np.pi)) / HUB_HZ
        f, self._hp_z = sp.lfilter(self._hp_b, self._hp_a, f, zi=self._hp_z)
        f, self._de_z = sp.lfilter(self._de_b, self._de_a, f, zi=self._de_z)
        f, self._tp_z = sp.lfilter(self._tp_b, [1.0], f, zi=self._tp_z)
        # lineare Umtastung auf 48 kHz, Zeitzeiger läuft über die Blöcke weiter
        s = np.concatenate([self._rest, f.astype(np.float32)])
        n = int(np.floor((len(s) - 1 - self._t) / self._schritt)) + 1 if len(s) > 1 else 0
        if n <= 0:
            self._rest = s
            return np.zeros(0, np.float32)
        pos = self._t + np.arange(n) * self._schritt
        audio = np.interp(pos, np.arange(len(s)), s).astype(np.float32)
        weiter = self._t + n * self._schritt
        ganz = int(np.floor(weiter))
        self._rest = s[ganz:]
        self._t = weiter - ganz
        return audio
