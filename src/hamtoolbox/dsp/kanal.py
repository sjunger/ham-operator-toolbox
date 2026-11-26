"""Schmalbandkanal: legt die Dial-Frequenz eines I/Q-Stroms auf 0 Hz und dezimiert auf 12 kS/s.

Ergebnis ist komplexes Basisband (Dial = 0 Hz, USB-Signale bei +200 … +3000 Hz). Der Realteil ist das
USB-Audio, wie es FT8/FT4-Decoder erwarten. Mischer und Dezimierer arbeiten über Blockgrenzen
hinweg stetig (Oszillatorphase aus dem globalen Sample-Index, Filterverlauf bleibt erhalten): Das
Ergebnis hängt nicht davon ab, wie der Strom in Blöcke geteilt ist. Bei Lücke oder neuer Abstimmung
beginnt der Kanal neu.
"""

from __future__ import annotations

import threading
from fractions import Fraction

import numpy as np
from scipy import signal

from hamtoolbox.geraete.basis import IqBlock

AUSGANG = 12_000


class Umtaster:
    """Stetige rationale Abtastratenwandlung (Faktor up/down) mit FIR-Tiefpass."""

    def __init__(self, rate_ein: float, rate_aus: float = AUSGANG, durchlass_hz: float = 5_000):
        fr = Fraction(int(round(rate_aus)), int(round(rate_ein))).limit_denominator(4000)
        self.up, self.down = fr.numerator, fr.denominator
        n = 32 * max(self.up, self.down) + 1
        self.taps = (signal.firwin(n, durchlass_hz, fs=rate_ein * self.up) * self.up).astype(np.float32)
        self._hist = np.zeros(0, np.complex64)
        self._hist_start = 0   # globaler Index des ersten Samples in _hist (Vielfaches von down)
        self._eingang = 0      # Gesamtzahl der Eingangssamples
        self._naechster = 0    # nächster globaler Ausgangsindex

    def __call__(self, x: np.ndarray) -> np.ndarray:
        self._hist = np.concatenate([self._hist, x.astype(np.complex64)])
        self._eingang += len(x)
        up, down, L = self.up, self.down, len(self.taps)
        y = signal.upfirdn(self.taps, self._hist, up, down)
        basis = self._hist_start * up // down           # globaler Index von y[0]
        # gültig: alle Taps liegen in vorhandenen Eingangssamples
        letzter = ((self._eingang - 1) * up) // down
        erster = max(self._naechster, -(-(self._hist_start * up + L - 1) // down))
        if letzter < erster:
            return np.zeros(0, np.complex64)
        aus = y[erster - basis:letzter - basis + 1]
        self._naechster = letzter + 1
        # Verlauf kürzen: für den nächsten Ausgang werden Eingänge ab (m·down − L + 1)/up gebraucht
        braucht = max(0, (self._naechster * down - L + 1) // up)
        neu_start = (braucht // down) * down
        if neu_start > self._hist_start:
            self._hist = self._hist[neu_start - self._hist_start:]
            self._hist_start = neu_start
        return aus.astype(np.complex64)


class Kanal:
    def __init__(self, dial_hz: float, ausgang: int = AUSGANG, durchlass_hz: float = 5_000):
        """`ausgang`/`durchlass_hz`: Standard 12 kS/s mit 5 kHz; Breitkanal (Packet 9600 Bd) 48 kS/s mit 12 kHz."""
        self.dial_hz = dial_hz
        self.ausgang, self.durchlass_hz = ausgang, durchlass_hz
        self._lock = threading.Lock()
        self._umtaster: Umtaster | None = None
        self._rate = 0.0
        self._mitte = 0.0
        self._index0 = 0
        self._phase = 0.0          # Mischerphase in Umdrehungen am Eingangsindex _naechster
        self._naechster = 0
        self._neu: list[tuple[float | None, np.ndarray]] = []
        self.t_utc: float | None = None  # UTC von Eingangsindex _index0 (Beginn des laufenden Abschnitts)

    def setze_dial(self, dial_hz: float) -> None:
        with self._lock:
            self.dial_hz = dial_hz
            self._umtaster = None

    def setze_dial_weich(self, dial_hz: float) -> None:
        """Dial-Frequenz ändern, ohne den Umtaster neu anzulegen (laufende Nachführung, z. B. Bake)."""
        with self._lock:
            self.dial_hz = dial_hz

    def verarbeite(self, b: IqBlock) -> None:
        with self._lock:
            if self._umtaster is None or b.rate != self._rate or b.mitte_hz != self._mitte or b.luecke:
                self._umtaster = Umtaster(b.rate, self.ausgang, self.durchlass_hz)
                self._rate, self._mitte, self._index0 = b.rate, b.mitte_hz, b.index
                self._phase, self._naechster = 0.0, b.index
                self.t_utc = b.t_utc
            versatz = self.dial_hz - b.mitte_hz
            if abs(versatz) > b.rate / 2 - max(6_000, self.ausgang / 2):
                return  # Dial liegt nicht im empfangenen Ausschnitt
            # phasenstetig: die Phase läuft mit der jeweils gültigen Frequenz weiter. Aus Frequenz × Abtastzahl seit
            # Beginn gerechnet sprang sie bei jeder weichen Nachführung (EME-Doppler, Bake) – Q65 verlor das Signal.
            schritt = versatz / b.rate
            start = self._phase + schritt * (b.index - self._naechster)
            k = np.arange(len(b.samples), dtype=np.float64)
            dreh = np.exp(-2j * np.pi * ((start + schritt * k) % 1.0)).astype(np.complex64)
            self._phase = (start + schritt * len(b.samples)) % 1.0
            self._naechster = b.index + len(b.samples)
            if self.t_utc is None and b.t_utc is not None:
                self.t_utc = b.t_utc - (b.index - self._index0) / b.rate
            u = self._umtaster
            y = u(b.samples * dreh)
            if len(y):
                m0 = u._naechster - len(y)
                # Ausgang m entspricht (Filtermitte) Eingang (m·down − (L−1)/2)/up
                t = None if self.t_utc is None else \
                    self.t_utc + (m0 * u.down - (len(u.taps) - 1) / 2) / u.up / self._rate
                self._neu.append((t, y))

    def abholen_mit_zeit(self) -> list[tuple[float | None, np.ndarray]]:
        """Seit dem letzten Aufruf neu entstandene Stücke (UTC des ersten Samples, Basisband 12 kS/s)."""
        with self._lock:
            neu, self._neu = self._neu, []
        return neu

    def abholen(self) -> np.ndarray:
        """Seit dem letzten Aufruf neu entstandenes Basisband (12 kS/s, komplex), ohne Zeit."""
        neu = self.abholen_mit_zeit()
        return np.concatenate([y for _, y in neu]) if neu else np.zeros(0, np.complex64)



class UsbDemodulator:
    """Stetige USB-Demodulation des komplexen 12-kS/s-Basisbands: nur 0 … 3 kHz (komplexer Bandpass mit
    erhaltenem Filterzustand), Realteil × 2 = Audio. Kein Einfalten des unteren Seitenbands."""

    def __init__(self, bis_hz: float = 3000.0, taps: int = 257):
        mitte = bis_hz / 2
        h = signal.firwin(taps, mitte, fs=AUSGANG)
        self.h = (h * np.exp(2j * np.pi * mitte / AUSGANG * np.arange(taps))).astype(np.complex64)
        self._zi = np.zeros(taps - 1, np.complex64)

    def __call__(self, z: np.ndarray) -> np.ndarray:
        if not len(z):
            return np.zeros(0)
        y, self._zi = signal.lfilter(self.h, 1.0, z, zi=self._zi)
        return 2.0 * np.real(y)
