"""Bakennachführung (QO-100): Lage einer Bake im Empfangsband messen und daraus die Frequenzablage des
LNB (bzw. jedes Konverters) bestimmen.

Die mittlere Bake des Schmalband-Transponders sendet BPSK (400 Bit/s) ohne Träger. Wird das Signal
quadriert, entsteht eine saubere Linie bei der doppelten Frequenz – das funktioniert auch für eine
CW-Bake (Träger). Ablauf je Messung:

1. Ausschnitt um die erwartete Bakenfrequenz mischen, auf 100 kS/s umtasten (±25 kHz Suchbereich; z² braucht ±50 kHz,
   genug für die anfängliche LNB-Ablage von einigen 10 kHz; größere Ablagen grob über das Spektrum).
2. Nach `dauer_s` Sekunden: z² → FFT → Spitze → Ablage = Spitze/2 (Parabelinterpolation, < 1 Hz).
3. Einrasten, wenn S/N ≥ 22 dB und zwei Messungen nacheinander übereinstimmen (±50 Hz); danach geglättet
   nachführen, Ausreißer (Sprung > 2 kHz) werden verworfen.

Vorzeichen: ablage_hz > 0 heißt, die Bake erscheint zu hoch (LNB-Oszillator zu tief); alle Signale sind
um diesen Betrag verschoben, die Korrektur ist also +ablage_hz auf die Dial-Frequenz.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from hamtoolbox.dsp.kanal import Umtaster
from hamtoolbox.geraete.basis import IqBlock

RATE_BAKE = 100_000.0


@dataclass
class BakenMessung:
    ablage_hz: float      # gemessen (roh)
    geglaettet_hz: float  # nachgeführt
    snr_db: float
    eingerastet: bool


class BakenNachfuehrung:
    def __init__(self, bake_hz: float, melden: Callable[[BakenMessung], None] | None = None,
                 dauer_s: float = 2.0, mindest_snr_db: float = 22.0):
        """`bake_hz`: Frequenz der Bake am Empfänger (bei Konvertern: Bake − LO)."""
        self.bake_hz = bake_hz
        self.melden = melden
        self.dauer_s = dauer_s
        self.mindest_snr_db = mindest_snr_db
        self._lock = threading.Lock()
        self._umtaster: Umtaster | None = None
        self._mitte = self._rate = 0.0
        self._index0 = 0
        self._puffer: list[np.ndarray] = []
        self._n = 0
        self.ablage_hz: float | None = None
        self._ausreisser = 0
        self._kandidat: float | None = None   # erste Messung: erst nach Bestätigung einrasten

    def setze_bake(self, bake_hz: float) -> None:
        with self._lock:
            self.bake_hz = bake_hz
            self._umtaster = None
            self._puffer, self._n = [], 0
            self.ablage_hz = None

    def verarbeite(self, b: IqBlock) -> None:
        with self._lock:
            if self._umtaster is None or b.rate != self._rate or b.mitte_hz != self._mitte or b.luecke:
                self._umtaster = Umtaster(b.rate, RATE_BAKE, durchlass_hz=26_000)
                self._rate, self._mitte, self._index0 = b.rate, b.mitte_hz, b.index
                self._puffer, self._n = [], 0
            versatz = self.bake_hz - b.mitte_hz
            if abs(versatz) > b.rate / 2 - 30_000:
                return
            k = np.arange(b.index - self._index0, b.index - self._index0 + len(b.samples), dtype=np.float64)
            dreh = np.exp(-2j * np.pi * ((versatz / b.rate * k) % 1.0)).astype(np.complex64)
            y = self._umtaster(b.samples * dreh)
            if len(y):
                self._puffer.append(y)
                self._n += len(y)
            if self._n < self.dauer_s * RATE_BAKE:
                return
            z = np.concatenate(self._puffer)
            self._puffer, self._n = [], 0
        messung = self._auswerten(z)
        if messung and self.melden:
            self.melden(messung)

    def _auswerten(self, z: np.ndarray) -> BakenMessung | None:
        n = 1 << int(np.ceil(np.log2(len(z))))
        q = (z - z.mean()) ** 2                     # Quadrieren: BPSK → Linie bei 2·f
        s = np.abs(np.fft.fft(q * np.hanning(len(q)), n)) ** 2
        f = np.fft.fftfreq(n, 1 / RATE_BAKE)
        nah = np.abs(f) < 2 * 26_000
        i = int(np.flatnonzero(nah)[np.argmax(s[nah])])
        if 0 < i < n - 1:
            a, b, c = np.log(s[i - 1] + 1e-30), np.log(s[i] + 1e-30), np.log(s[i + 1] + 1e-30)
            d = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
        else:
            d = 0.0
        ablage = (f[i] + d * RATE_BAKE / n) / 2
        snr = float(10 * np.log10(s[i] / (np.median(s[nah]) + 1e-30)))
        with self._lock:
            if snr < self.mindest_snr_db:
                return BakenMessung(ablage, self.ablage_hz or 0.0, snr, False)
            if self.ablage_hz is None:
                # Einrasten erst, wenn zwei Messungen nacheinander übereinstimmen (Rauschspitzen springen)
                if self._kandidat is None or abs(ablage - self._kandidat) > 50:
                    self._kandidat = ablage
                    return BakenMessung(ablage, 0.0, snr, False)
                self.ablage_hz = ablage
            elif abs(ablage - self.ablage_hz) > 2_000 and self._ausreisser < 3:
                self._ausreisser += 1           # einzelner Sprung: eher Störer als Drift
                return BakenMessung(ablage, self.ablage_hz, snr, True)
            else:
                self._ausreisser = 0
                self.ablage_hz = 0.6 * self.ablage_hz + 0.4 * ablage
            return BakenMessung(ablage, self.ablage_hz, snr, True)


def bpsk_bake(sekunden: float, rate: float, ablage_hz: float = 0.0, baud: float = 400.0,
              seed: int = 1) -> np.ndarray:
    """Testsignal: BPSK-Bake (Zufallsbits, Kosinus-Flanken) bei `ablage_hz` im komplexen Basisband."""
    rng = np.random.default_rng(seed)
    n = int(sekunden * rate)
    sps = rate / baud
    bits = rng.integers(0, 2, int(n / sps) + 2) * 2 - 1
    t = np.arange(n)
    idx = (t / sps).astype(int)
    frac = (t / sps) % 1.0
    weich = np.where(frac < 0.2, bits[idx - 1] + (bits[idx] - bits[idx - 1]) * (0.5 - 0.5 * np.cos(np.pi * frac / 0.2)),
                     bits[idx])
    return (weich * np.exp(2j * np.pi * ablage_hz * t / rate)).astype(np.complex64)
