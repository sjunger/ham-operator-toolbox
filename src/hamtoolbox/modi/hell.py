"""Feld-Hell (Hellschreiber): Zeichen werden als Bild gesendet und als Bild empfangen – gelesen wird mit dem Auge.

Feld-Hell: 2,5 Zeichen/s, je Zeichen 7 Spalten (17,5 Spalten/s), je Spalte 14 Elemente von unten nach oben,
Element 1/245 s. Der Träger wird ein- und ausgetastet (weiche Flanken, ≈ 350 Hz breit). Zeichensatz hier:
5 × 7 Punkte auf 11 der 14 Elemente verteilt (wie fldigi), dazu 2 Leerspalten.

Empfang: Mischen auf die RX-Frequenz, Tiefpass, Hüllkurve, Mittelwert je Element → Spaltenbild. Die Anzeige
zeigt jede Spalte zweimal übereinander („Doppeldruck“), damit Zeichen trotz unbekannter Spaltenlage ganz zu
sehen sind. Für Tests und Live-Messungen liest `lesen()` das Bild gegen den eigenen Zeichensatz zurück.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy import signal

RATE = 12_000
ELEMENTE_JE_SPALTE = 14
SPALTEN_JE_ZEICHEN = 7

# 5 × 7 Punkte, Zeilen von oben nach unten, Bit 4 = linke Spalte
_ZEICHEN = {
    "A": (0x0E, 0x11, 0x11, 0x11, 0x1F, 0x11, 0x11), "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E), "D": (0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F), "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F), "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E), "J": (0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11), "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11), "N": (0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E), "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D), "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E), "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E), "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A), "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x11, 0x0A, 0x04, 0x04, 0x04), "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E), "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F), "3": (0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02), "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E), "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E), "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    " ": (0, 0, 0, 0, 0, 0, 0), ".": (0, 0, 0, 0, 0, 0x0C, 0x0C), ",": (0, 0, 0, 0, 0x0C, 0x04, 0x08),
    "/": (0, 0x01, 0x02, 0x04, 0x08, 0x10, 0), "?": (0x0E, 0x11, 0x01, 0x02, 0x04, 0, 0x04),
    "-": (0, 0, 0, 0x1F, 0, 0, 0), "=": (0, 0, 0x1F, 0, 0x1F, 0, 0), "+": (0, 0x04, 0x04, 0x1F, 0x04, 0x04, 0),
    "'": (0x0C, 0x04, 0x08, 0, 0, 0, 0), "(": (0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02),
    ")": (0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08), ":": (0, 0x0C, 0x0C, 0, 0x0C, 0x0C, 0),
    "!": (0x04, 0x04, 0x04, 0x04, 0, 0, 0x04), "@": (0x0E, 0x11, 0x01, 0x0D, 0x15, 0x15, 0x0E),
    "#": (0x0A, 0x0A, 0x1F, 0x0A, 0x1F, 0x0A, 0x0A), "*": (0, 0x04, 0x15, 0x0E, 0x15, 0x04, 0),
}


ZEICHEN_UNTEN, ZEICHEN_HOEHE = 2, 11      # wie fldigi: Zeichen 11 Elemente hoch, darunter/darüber frei


def _spalten(zeilen: tuple[int, ...]) -> np.ndarray:
    """Zeichen → (7 Spalten, 14 Elemente), Element 0 = unten. Die 7 Punktzeilen werden auf die Elemente
    2 … 12 verteilt; Elemente 0, 1 und 13 bleiben frei (Zeilenabstand, wie bei fldigi – dessen Anzeige
    schneidet sonst die oberste Zeile ab)."""
    bild = np.zeros((SPALTEN_JE_ZEICHEN, ELEMENTE_JE_SPALTE), np.uint8)
    for e in range(ZEICHEN_HOEHE):
        zeile = 6 - (e * 7) // ZEICHEN_HOEHE                 # unten (6) → oben (0)
        for s in range(5):
            if zeilen[zeile] & (0x10 >> s):
                bild[s, ZEICHEN_UNTEN + e] = 1
    return bild


ZEICHENSATZ = {c: _spalten(z) for c, z in _ZEICHEN.items()}


@dataclass(frozen=True)
class HellModus:
    name: str
    spalten_je_s: float = 17.5

    @property
    def element_s(self) -> float:
        return 1.0 / (self.spalten_je_s * ELEMENTE_JE_SPALTE)

    @property
    def bandbreite(self) -> float:
        return 350.0


MODI = {"HELL": HellModus("HELL")}


def ist_hell(modus: str) -> bool:
    return modus.upper() in MODI


def modus_aus_name(name: str) -> HellModus:
    try:
        return MODI[name.upper()]
    except KeyError:
        raise ValueError(f"unbekannter Hell-Modus: {name}") from None


def normalisieren(text: str) -> str:
    return "".join(c for c in text.upper().replace("\n", " ") if c in ZEICHENSATZ)


def elemente(text: str) -> np.ndarray:
    """Text → Elementfolge 0/1 (Spalte für Spalte, je Spalte unten → oben), mit Leerzeichen davor und danach."""
    t = " " + normalisieren(text) + " "
    return np.concatenate([ZEICHENSATZ[c].ravel() for c in t]).astype(float)


def huellkurve(text: str, modus: HellModus) -> np.ndarray:
    """Amplitude bei 12 kS/s: Elemente mit weichen Flanken (Hann über ein Element)."""
    e = elemente(text)
    n = len(e)
    t = np.arange(int(round(n * modus.element_s * RATE)))
    idx = np.minimum((t / RATE / modus.element_s).astype(int), n - 1)
    x = e[idx]
    laenge = max(3, int(round(modus.element_s * RATE)))
    fenster = np.hanning(laenge)
    return np.clip(np.convolve(x, fenster / fenster.sum(), mode="same"), 0.0, 1.0)


def audio(text: str, modus: HellModus, f0: float = 1000.0) -> np.ndarray:
    a = huellkurve(text, modus)
    return a * np.cos(2 * np.pi * f0 * np.arange(len(a)) / RATE)


class HellEmpfaenger:
    """Fortlaufender Feld-Hell-Empfang: liefert Spalten (14 Helligkeitswerte 0 … 1, unten → oben)."""

    def __init__(self, melden: Callable[[np.ndarray], None], modus: HellModus, f0: float = 1000.0):
        self.melden = melden
        self.modus = modus
        self.f0 = float(f0)
        self._h = signal.firwin(161, 180.0, fs=RATE)
        self._zi = np.zeros(len(self._h) - 1, complex)
        self._phase = 0.0
        self._t = 0                       # Abtastwerte seit Beginn
        self._summe = 0.0
        self._anzahl = 0
        self._element = 0
        self._spalte: list[float] = []
        self._pegel = 1e-9
        self._rauschen = 1e-9

    def setze_frequenz(self, f: float) -> None:
        self.f0 = float(f)

    def zufuehren(self, a: np.ndarray) -> None:
        if not len(a):
            return
        n = np.arange(len(a))
        w = 2 * np.pi * self.f0 / RATE
        z = a * np.exp(-1j * (self._phase + w * n))
        self._phase = (self._phase + w * len(a)) % (2 * np.pi)
        y, self._zi = signal.lfilter(self._h, 1.0, z, zi=self._zi)
        betrag = np.abs(y)
        grenzen = ((np.arange(len(a)) + self._t) / RATE / self.modus.element_s).astype(int)
        self._t += len(a)
        for b, g in zip(betrag, grenzen):
            if g != self._element:
                self._element_fertig(self._summe / max(1, self._anzahl))
                self._element = g
                self._summe, self._anzahl = 0.0, 0
            self._summe += b
            self._anzahl += 1

    def _element_fertig(self, wert: float) -> None:
        # Pegel: Spitze mit langsamem Abfall; Grund: gleitendes Mittel der Spaltenminima
        self._pegel = max(wert, 0.999 * self._pegel)
        self._spalte.append(wert)
        if len(self._spalte) == ELEMENTE_JE_SPALTE:
            sp = np.array(self._spalte)
            self._rauschen = sp.min() if self._rauschen <= 1e-9 else 0.98 * self._rauschen + 0.02 * sp.min()
            s = (sp - self._rauschen) / (self._pegel - self._rauschen + 1e-12)
            self.melden(np.clip(s, 0.0, 1.0))
            self._spalte = []


def empfangen(a: np.ndarray, modus: HellModus, f0: float = 1000.0) -> np.ndarray:
    """Ganze Aufnahme → Spalten (Anzahl, 14)."""
    spalten: list[np.ndarray] = []
    e = HellEmpfaenger(spalten.append, modus, f0)
    for i in range(0, len(a), 1200):
        e.zufuehren(a[i:i + 1200])
    return np.array(spalten) if spalten else np.zeros((0, ELEMENTE_JE_SPALTE))


_VORLAGEN = {c: (b[:5].astype(float) * 2 - 1) for c, b in ZEICHENSATZ.items() if c != " "}


def lesen(spalten: np.ndarray) -> str:
    """Spaltenbild gegen den eigenen Zeichensatz zurücklesen (für Tests und Messungen, nicht für den Betrieb).

    Spalten- und Zeilenlage sind unbekannt: Alle 14 Elementlagen und 7 Spaltenlagen werden versucht, die
    Lage mit der besten Gesamtübereinstimmung (je Zeichen auf dessen Helligkeit bezogen) gewinnt. Ein Zeichen
    ist ein Leerzeichen, wenn es deutlich dunkler ist als die beschriebenen Zeichen."""
    if len(spalten) < SPALTEN_JE_ZEICHEN:
        return ""
    strom = spalten.ravel()
    namen = list(_VORLAGEN)
    vorlagen = np.array([_VORLAGEN[c].ravel() for c in namen])          # (Zeichen, 70)
    bestes, beste_wertung = [], -np.inf
    for r in range(ELEMENTE_JE_SPALTE):
        s = strom[r:]
        s = s[:len(s) // ELEMENTE_JE_SPALTE * ELEMENTE_JE_SPALTE].reshape(-1, ELEMENTE_JE_SPALTE)
        for p in range(SPALTEN_JE_ZEICHEN):
            zeichen, wertung = [], 0.0
            for k in range(p, len(s) - 4, SPALTEN_JE_ZEICHEN):
                blk = s[k:k + 5]
                x = (blk - blk.mean()) / (blk.std() + 1e-9)
                w = vorlagen @ x.ravel()
                i = int(np.argmax(w))
                zeichen.append((namen[i], float(blk.mean()), float(w[i]) / 70))
                wertung += float(w[i]) / 70
            if wertung > beste_wertung:
                beste_wertung, bestes = wertung, zeichen
    if not bestes:
        return ""
    hell_ = np.array([m for _, m, _ in bestes])
    passung = np.array([q for _, _, q in bestes])
    # Leerzeichen: deutlich dunkler als beschriebene Zeichen oder kein Zeichen passt (Rauschen)
    leer = (hell_ < 0.35 * np.percentile(hell_, 75)) | (passung < 0.5 * np.percentile(passung, 75))
    text = "".join(" " if l else c for (c, _, _), l in zip(bestes, leer))
    return " ".join(text.split())
