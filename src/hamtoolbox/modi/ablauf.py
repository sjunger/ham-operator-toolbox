"""Dekodier-Ablauf FT8/FT4: Slots aus dem Basisband sammeln, mit Driftsuche dekodieren.

- `SlotSammler` legt das komplexe 12-kS/s-Basisband (Dial = 0 Hz) zeitrichtig in Slotpuffer.
  Fehlende Stücke bleiben Null (Lücken werden gezählt).
- `Dekodierer` dekodiert jeden vollständigen Slot in einem eigenen Thread. Für Geräte mit
  Frequenzdrift (ESP32-C5) werden mehrere lineare Driftannahmen ausprobiert („Driftsuche“): Das
  Basisband wird je Annahme entzerrt, dekodiert, und die Ergebnisse werden zusammengeführt. Die
  Annahme mit den besten Dekodierungen wird als Schätzung für den nächsten Slot übernommen
  (Driftnachführung). Messung Phase 0: Ohne Ausgleich dekodiert der C5 FT8 nicht zuverlässig.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import fst4, jt65, lq8, msk144, q65, wspr
from hamtoolbox.modi.ftx import RATE, Dekodierung, FtxDecoder

log = logging.getLogger(__name__)

#: Driftsuche: Der Decoder verträgt etwa ±0,5 Hz/s Restdrift (gemessen), daher ein 1-Hz/s-Raster.
#: Gesucht wird von der aktuellen Schätzung nach außen bis ±DRIFT_MAX; nach dem ersten Treffer nur
#: noch die Nachbarn bis ±2 Hz/s.
DRIFT_RASTER = 1.0
DRIFT_MAX = 20.0
MAX_ANNAHMEN_JE_SEITE = 40


def driftannahmen(schaetzung: float, raster: float = DRIFT_RASTER) -> list[float]:
    """Annahmen im Raster um die Schätzung, nach Abstand sortiert; höchstens ±DRIFT_MAX bzw. 40 je Seite."""
    n = min(int(DRIFT_MAX / raster), MAX_ANNAHMEN_JE_SEITE)
    mitte = round(schaetzung / raster) * raster
    werte = [round(mitte + k * raster, 3) for k in range(-n, n + 1)]
    return sorted(werte, key=lambda w: (abs(w - schaetzung), w))


@dataclass
class Slot:
    modus: str
    beginn: float                      # Unix-Zeit des Slotbeginns
    daten: np.ndarray                  # komplex, Länge periode × 12000
    gefuellt: int = 0                  # Zahl der beschriebenen Samples
    soll: int = 0                      # Samples bis zum Dekodierzeitpunkt


@dataclass
class SlotErgebnis:
    modus: str
    beginn: float
    dekodierungen: list[Dekodierung]
    rechenzeit_s: float
    drift_hz_s: float                  # Schätzung nach diesem Slot
    fuellung: float                    # Anteil vorhandener Samples
    versuche: int = 1
    hinweise: list[str] = field(default_factory=list)


class MehrfachSammler:
    """Mehrere SlotSammler am selben Audiostrom (JS8: alle Geschwindigkeiten mit ihren eigenen Perioden)."""

    def __init__(self, sammler: list["SlotSammler"]):
        self.sammler = sammler

    def fuettern(self, t0: float | None, y: np.ndarray) -> None:
        for s in self.sammler:
            s.fuettern(t0, y)


class SlotSammler:
    def __init__(self, modus: str, fertig: Callable[[Slot], None]):
        self.modus = modus
        self.periode = ba.periode(modus)
        self.n = int(self.periode * RATE)
        self.fertig = fertig
        self._slots: dict[int, Slot] = {}
        # dekodieren, sobald das Ende der Aussendung plus Puffer im Slot liegt
        self.bereit_ab = min(self.n, int((ba.startversatz(modus) + ba.dauer(modus) + 0.8) * RATE))

    def fuettern(self, t0: float | None, y: np.ndarray) -> None:
        if t0 is None or not len(y):
            return
        pos = 0
        while pos < len(y):
            t = t0 + pos / RATE
            nummer = int(t // self.periode)
            beginn = nummer * self.periode
            versatz = int(round((t - beginn) * RATE))
            if versatz >= self.n:  # Rundung an der Slotgrenze
                nummer += 1
                beginn += self.periode
                versatz = 0
            slot = self._slots.get(nummer)
            if slot is None:
                slot = self._slots[nummer] = Slot(self.modus, beginn, np.zeros(self.n, np.complex64))
            m = min(len(y) - pos, self.n - versatz)
            slot.daten[versatz:versatz + m] = y[pos:pos + m]
            slot.gefuellt += m
            pos += m
            if versatz + m >= self.bereit_ab and not getattr(slot, "_gemeldet", False):
                slot._gemeldet = True  # type: ignore[attr-defined]
                slot.soll = self.bereit_ab
                self.fertig(slot)
        # alte Slots entfernen
        aktuell = int((t0 + len(y) / RATE) // self.periode)
        for k in [k for k in self._slots if k < aktuell - 1]:
            del self._slots[k]


def entzerren(z: np.ndarray, drift_hz_s: float, mitte_s: float, f_max: float = 5_800.0) -> np.ndarray:
    """Lineare Drift (Hz/s) um die Slotmitte herausrechnen, USB demodulieren (nur 0 … f_max Hz des
    komplexen Basisbands, kein Einfalten des unteren Seitenbands) und reelles Audio liefern."""
    if drift_hz_s:
        t = np.arange(len(z)) / RATE - mitte_s
        z = z * np.exp(-1j * np.pi * drift_hz_s * t * t).astype(np.complex64)
    spek = np.fft.fft(z)
    f = np.fft.fftfreq(len(z), 1 / RATE)
    spek[(f < 0) | (f > f_max)] = 0
    a = np.real(np.fft.ifft(spek)).astype(np.float64)
    spitze = np.max(np.abs(a))
    return a / spitze * 0.5 if spitze > 0 else a


class Dekodierer:
    """Nimmt fertige Slots an und dekodiert sie im Hintergrund; Ergebnisse über `ergebnis`."""

    def __init__(self, ergebnis: Callable[[SlotErgebnis], None], driftsuche: bool = False,
                 eigen: str = "", gegen: str = ""):
        self.ergebnis = ergebnis
        self.driftsuche = driftsuche
        self.eigen, self.gegen = eigen, gegen
        self.drift_hz_s = 0.0
        self.f_min, self.f_max = 200.0, 3000.0
        self.f_rx = 1500.0          # RX-Frequenz (JT4 sucht dort ± toleranz)
        self.toleranz = 1000
        self.gegen_loc = ""  # bei Driftsuche bis 5,5 kHz (Ablage experimenteller Empfänger)
        self._decoder: FtxDecoder | None = None
        self._lq8: lq8.Lq8Decoder | None = None
        self._lock = threading.Lock()
        self._laeuft = 0

    def slot_fertig(self, slot: Slot) -> None:
        daten = slot.daten.copy()
        threading.Thread(target=self._dekodiere, args=(replace(slot, daten=daten),), name="ftx-dekodieren",
                         daemon=True).start()

    def _dekodiere(self, slot: Slot) -> None:
        with self._lock:  # Slots nacheinander, der Decoder hält Zustand (Rufzeichen-Streuwerte)
            if self._decoder is None:
                self._decoder = FtxDecoder()
            t = time.monotonic()
            mitte = ba.startversatz(slot.modus) + ba.dauer(slot.modus) / 2
            raster = ba.drift_raster(slot.modus)
            annahmen = driftannahmen(self.drift_hz_s, raster) if self.driftsuche else [0.0]
            beste: dict[str, Dekodierung] = {}
            treffer: dict[float, float] = {}
            budget = ba.periode(slot.modus) * 0.5
            nachbarn = 2.0 * max(1.0, raster)
            versuche = 0
            for i, drift in enumerate(annahmen):
                if i and time.monotonic() - t > budget:
                    break
                if treffer and min(abs(drift - h) for h in treffer) > nachbarn:
                    continue  # nach einem Treffer nur noch dessen Nachbarschaft
                versuche += 1
                try:
                    f_max = 5_500.0 if self.driftsuche else self.f_max
                    audio = entzerren(slot.daten, drift, mitte)
                    if ba.ist_msk(slot.modus):
                        res = msk144.dekodiere(audio, self.f_rx, 100, self.eigen, self.gegen,
                                               int(time.strftime("%H%M%S", time.gmtime(slot.beginn))))
                    elif ba.ist_jt(slot.modus):
                        res = jt65.dekodiere(audio, jt65.modus_aus_name(slot.modus), self.f_min, min(f_max, 4800.0),
                                             self.f_rx, self.toleranz, self.eigen, self.gegen, self.gegen_loc)
                    elif ba.ist_wspr(slot.modus):
                        res = wspr.dekodierungen(audio, self.f_min, min(f_max, 4800.0))
                    elif ba.ist_fst4(slot.modus):
                        res = fst4.dekodierungen(audio, slot.modus, self.f_min, min(f_max, 4800.0), self.f_rx,
                                                 self.eigen, self.gegen)
                    elif ba.ist_q65(slot.modus):
                        res = q65.dekodiere(audio, q65.modus_aus_name(slot.modus), self.f_min, min(f_max, 4800.0))
                    elif ba.ist_lq8(slot.modus):
                        if self._lq8 is None:
                            self._lq8 = lq8.Lq8Decoder()
                        res = self._lq8.dekodiere(audio, self.eigen, self.gegen, self.f_min, f_max)
                    else:
                        res = self._decoder.dekodiere(audio, slot.modus, self.eigen, self.gegen,
                                                      f_min=self.f_min, f_max=f_max)
                except RuntimeError:
                    log.exception("Dekodierung fehlgeschlagen")
                    continue
                for d in res:
                    d = replace(d, drift_hz_s=drift, slot_beginn=slot.beginn)
                    alt = beste.get(d.text)
                    if alt is None or d.snr_db > alt.snr_db:
                        beste[d.text] = d
                    treffer[drift] = treffer.get(drift, 0.0) + 10 ** (d.snr_db / 10)
            if self.driftsuche and treffer:
                bester = max(treffer, key=treffer.get)
                # sanft nachführen, damit ein einzelner Ausreißer die Schätzung nicht wegzieht
                self.drift_hz_s = 0.5 * self.drift_hz_s + 0.5 * bester
            erg = SlotErgebnis(slot.modus, slot.beginn, sorted(beste.values(), key=lambda d: d.freq_hz),
                               time.monotonic() - t, self.drift_hz_s, min(1.0, slot.gefuellt / (slot.soll or len(slot.daten))),
                               versuche)
        self.ergebnis(erg)
