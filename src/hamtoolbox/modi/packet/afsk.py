"""AFSK 1200 Bd (Bell 202: Mark 1200 Hz, Space 2200 Hz) bei 12 kS/s (10 Samples je Bit) und FM, sowie
AFSK 300 Bd über SSB für APRS auf Kurzwelle (Töne 1600/1800 Hz, 200 Hz Hub; wegen NRZI ist die Lage von Mark und
Space gleichgültig, USB und LSB empfangen dasselbe).

Senden: Pegel je Bit → phasenstetiger Ton → FM-Phase (Hub ±3 kHz). Empfang: FM-Diskriminator → Ton-Korrelatoren
(Mark/Space, über ein Bit gemittelt) → mehrere Entscheider mit verschiedener Gewichtung von Mark und Space
(gleichen Preemphase/Deemphase der Gegenstation aus, wie bei Direwolf) → digitale PLL für den Bittakt →
NRZI/HDLC (`ax25.Deframer`). Doppelt empfangene Rahmen werden zusammengefasst.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from hamtoolbox.modi.packet import ax25

RATE = 12_000
BAUD = 1_200
SPB = RATE // BAUD                 # Samples je Bit
MARK, SPACE = 1_200.0, 2_200.0
HUB_HZ = 3_000.0


@dataclass(frozen=True)
class Parameter:
    baud: int
    mark: float
    space: float

    @property
    def spb(self) -> int:
        return RATE // self.baud


P1200 = Parameter(1_200, MARK, SPACE)
P300 = Parameter(300, 1_600.0, 1_800.0)


def ton_phase(pegel: np.ndarray, phase0: float = 0.0, p: Parameter = P1200) -> np.ndarray:
    """Pegel je Bit (1 = Mark) → Phase des phasenstetigen AFSK-Tons bei 12 kS/s (für SSB direkt die Aussendung)."""
    f = np.repeat(np.where(pegel == 1, p.mark, p.space), p.spb)
    return phase0 + 2 * np.pi * np.cumsum(f) / RATE


def audio(pegel: np.ndarray, phase0: float = 0.0, p: Parameter = P1200) -> np.ndarray:
    """Pegel je Bit (1 = Mark) → phasenstetiges AFSK-Audio (±1) bei 12 kS/s."""
    return np.sin(ton_phase(pegel, phase0, p))


def fm_phase(a: np.ndarray, hub_hz: float = HUB_HZ) -> np.ndarray:
    """Audio (±1) → Phase der FM-Aussendung (Träger bei 0 Hz)."""
    return 2 * np.pi * hub_hz * np.cumsum(a) / RATE


def rahmen_audio(rahmen: list[bytes], vorlauf_flags: int = 45, p: Parameter = P1200) -> np.ndarray:
    return audio(ax25.nrzi(ax25.hdlc_bits(rahmen, vorlauf_flags)), p=p)


def rahmen_phase(rahmen: list[bytes], vorlauf_flags: int, p: Parameter) -> np.ndarray:
    return ton_phase(ax25.nrzi(ax25.hdlc_bits(rahmen, vorlauf_flags)), p=p)


class _Entscheider:
    """Ein Entscheider mit fester Gewichtung von Space gegenüber Mark und eigener Takt-PLL."""

    def __init__(self, gewicht_space: float, melden, spb: int = SPB):
        self.g = gewicht_space
        self.spb = spb
        self.deframer = ax25.Deframer(melden)
        self._phase = 0.0
        self._vorher = 0.0

    def verarbeiten(self, m: np.ndarray, s: np.ndarray) -> None:
        d = m - self.g * s
        ph, vorher = self._phase, self._vorher
        df = self.deframer
        schritt = 1.0 / self.spb
        for x in d:
            if (x > 0) != (vorher > 0):
                # Übergang: liegt ideal bei Phase 0,5 (Abtastung bei 1,0 = Bitmitte)
                ph += 0.3 * (0.5 - ph)
            vorher = x
            ph += schritt
            if ph >= 1.0:
                ph -= 1.0
                df.pegel(1 if x > 0 else 0)
        self._phase, self._vorher = ph, vorher


class AfskEmpfaenger:
    """Komplexes FM-Basisband (12 kS/s, Träger bei 0 Hz) oder Audio → `melden(Rahmen)`."""

    def __init__(self, melden, fm: bool = True, gewichte: tuple[float, ...] = (0.5, 1.0, 2.0), p: Parameter = P1200):
        self.melden = melden
        self.fm = fm
        self.p = p
        self._entscheider = [_Entscheider(g, self._gefunden, p.spb) for g in gewichte]
        self._vorher = np.complex64(1)
        self._k = 0
        self._rest = np.zeros(0)
        self._zuletzt: dict[bytes, float] = {}
        self.rahmen = 0
        self.pegel = 0.0

    def _gefunden(self, r: ax25.Rahmen) -> None:
        schluessel = r.kodieren()
        jetzt = time.monotonic()
        if jetzt - self._zuletzt.get(schluessel, -99.0) < 2.0:     # derselbe Rahmen aus mehreren Entscheidern
            return
        self._zuletzt = {k: t for k, t in self._zuletzt.items() if jetzt - t < 10.0}
        self._zuletzt[schluessel] = jetzt
        self.rahmen += 1
        self.melden(r)

    def zufuehren(self, x: np.ndarray) -> None:
        if self.fm:
            y = np.concatenate([[self._vorher], np.asarray(x, np.complex64)])
            self._vorher = y[-1]
            a = np.angle(y[1:] * np.conj(y[:-1])) * (RATE / (2 * np.pi * HUB_HZ))
        else:
            a = np.asarray(x, np.float64)
        if not len(a):
            return
        self.pegel = float(np.sqrt(np.mean(a ** 2)))
        # Ton-Korrelatoren, über ein Bit gemittelt (gleitend, mit Rest aus dem vorigen Block)
        voll = np.concatenate([self._rest, a])
        k = self._k - len(self._rest) + np.arange(len(voll))
        t = k / RATE
        spb = self.p.spb
        m = voll * np.exp(-2j * np.pi * self.p.mark * t)
        s = voll * np.exp(-2j * np.pi * self.p.space * t)
        kern = np.ones(spb) / spb
        mb = np.abs(np.convolve(m, kern, mode="valid"))
        sb = np.abs(np.convolve(s, kern, mode="valid"))
        self._rest = voll[-(spb - 1):]
        self._k += len(a)
        for e in self._entscheider:
            e.verarbeiten(mb, sb)
