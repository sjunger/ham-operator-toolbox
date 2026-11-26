"""Packet Radio 9600 Bd nach G3RUH (K9NG): HDLC → NRZI → Verwürfler x¹⁷ + x¹² + 1 → geformtes Basisband → FM.

Bei 48 kS/s (5 Abtastwerte je Bit). Senden: Pegel ±1 je Bit, Tiefpass (Raised Cosine, α = 0,5), FM mit ±3 kHz Hub.
Empfang: FM-Diskriminator → Tiefpass → Gleichanteil weg → Bittakt-PLL → Entwürfler → NRZI/HDLC (`ax25.Deframer`).
Reihenfolge wie bei Direwolf (erst NRZI, dann verwürfeln); die Polarität ist wegen NRZI gleichgültig.
"""

from __future__ import annotations

import time

import numpy as np
from scipy import signal

from hamtoolbox.modi.packet import ax25

RATE = 48_000
BAUD = 9_600
SPB = RATE // BAUD                 # 5 Abtastwerte je Bit
HUB_HZ = 3_000.0
BANDBREITE_HZ = 16_000.0           # Carson: 2 · (3 kHz + 4,8 kHz)
VORLAUF_FLAGS = 360                # 300 ms bei 9600 Bd
_FORM = None


def verwuerfeln(bits: np.ndarray, zustand: int = 0) -> np.ndarray:
    """Selbstsynchronisierender Verwürfler: s[n] = d[n] ⊕ s[n−12] ⊕ s[n−17]."""
    aus = np.empty(len(bits), np.uint8)
    lfsr = zustand
    for i, d in enumerate(bits):
        x = (int(d) ^ (lfsr >> 11) ^ (lfsr >> 16)) & 1
        lfsr = ((lfsr << 1) | x) & 0x1FFFF
        aus[i] = x
    return aus


class Entwuerfler:
    """Gegenstück: d[n] = s[n] ⊕ s[n−12] ⊕ s[n−17] (aus den empfangenen Bits, stellt sich selbst ein)."""

    def __init__(self):
        self.lfsr = 0

    def __call__(self, s: int) -> int:
        d = (s ^ (self.lfsr >> 11) ^ (self.lfsr >> 16)) & 1
        self.lfsr = ((self.lfsr << 1) | s) & 0x1FFFF
        return d


def _form() -> np.ndarray:
    global _FORM
    if _FORM is None:
        n = 8 * SPB + 1
        t = (np.arange(n) - n // 2) / SPB
        a = 0.5
        nenner = 1 - (2 * a * t) ** 2
        null = np.abs(nenner) < 1e-9
        h = np.sinc(t) * np.cos(np.pi * a * t) / np.where(null, 1.0, nenner)
        h[null] = np.pi / 4 * np.sinc(1 / (2 * a))
        _FORM = h / h.sum()
    return _FORM


def basisband(rahmen: list[bytes], vorlauf_flags: int = VORLAUF_FLAGS) -> np.ndarray:
    """Rahmen → geformtes Basisband (±1) bei 48 kS/s."""
    bits = verwuerfeln(ax25.nrzi(ax25.hdlc_bits(rahmen, vorlauf_flags)))
    nrz = np.repeat(bits.astype(np.float64) * 2 - 1, SPB)
    return np.convolve(nrz, _form(), mode="same")


def fm_phase(b: np.ndarray, hub_hz: float = HUB_HZ) -> np.ndarray:
    """Basisband (±1) → Phase der FM-Aussendung (Träger bei 0 Hz) bei 48 kS/s."""
    return 2 * np.pi * hub_hz * np.cumsum(b) / RATE


class G3ruhEmpfaenger:
    """Komplexes FM-Basisband (48 kS/s, Träger bei 0 Hz) → `melden(Rahmen)`."""

    def __init__(self, melden):
        self.melden = melden
        self.deframer = ax25.Deframer(self._gefunden)
        self.entwuerfler = Entwuerfler()
        self._tp = signal.firwin(31, 6_000, fs=RATE)
        self._tp_zustand = np.zeros(len(self._tp) - 1)
        self._vorher = np.complex64(1)
        self._phase = 0.0
        self._letzter = 0.0
        self._mittel = 0.0
        self._zuletzt: dict[bytes, float] = {}
        self.rahmen = 0
        self.pegel = 0.0

    def _gefunden(self, r: ax25.Rahmen) -> None:
        schluessel = r.kodieren()
        jetzt = time.monotonic()
        if jetzt - self._zuletzt.get(schluessel, -99.0) < 2.0:
            return
        self._zuletzt = {k: t for k, t in self._zuletzt.items() if jetzt - t < 10.0}
        self._zuletzt[schluessel] = jetzt
        self.rahmen += 1
        self.melden(r)

    def zufuehren(self, x: np.ndarray) -> None:
        y = np.concatenate([[self._vorher], np.asarray(x, np.complex64)])
        if len(y) < 2:
            return
        self._vorher = y[-1]
        a = np.angle(y[1:] * np.conj(y[:-1])) * (RATE / (2 * np.pi * HUB_HZ))
        a, self._tp_zustand = signal.lfilter(self._tp, 1.0, a, zi=self._tp_zustand)
        self.pegel = float(np.sqrt(np.mean(a ** 2)))
        ph, letzter, mittel = self._phase, self._letzter, self._mittel
        schritt = 1.0 / SPB
        for v in a:
            mittel += 0.0005 * (v - mittel)                     # Frequenzablage (Gleichanteil) nachführen
            v -= mittel
            if (v > 0) != (letzter > 0):                        # Nulldurchgang ideal bei Phase 0,5
                ph += 0.25 * (0.5 - ph)
            letzter = v
            ph += schritt
            if ph >= 1.0:
                ph -= 1.0
                self.deframer.pegel(self.entwuerfler(1 if v > 0 else 0))
        self._phase, self._letzter, self._mittel = ph, letzter, mittel
