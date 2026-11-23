"""CW-Bake: Kennung in Morse (A1A, getasteter Träger) und anschließend ein Dauerträger, z. B. zum
Ausrichten von Antennen oder als Testsignal. Empfangsseitig zeigt die App dazu den Pegel an der
RX-Frequenz an (`pegel_db`).

Betriebsartname: „CW“ (12 WpM, 20 s Träger) oder „CW-<WpM>-<Trägersekunden>“, z. B. „CW-18-30“.
Die Tastung hat weiche Flanken (5 ms, Kosinus), damit keine Tastklicks entstehen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

RATE = 12_000
#: Tune (wie Minimal-FTx): Dauerträger knapp unter der Dial-Frequenz, also außerhalb des Bereichs der
#: Digimodes (Dial … Dial + 3 kHz), höchstens TUNE_S Sekunden.
TUNE_S = 20.0
TUNE_UNTER_HZ = 500.0
FLANKE_S = 0.005
BANDBREITE = 50.0
PERIODE_S = 60.0

MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..",
    "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....",
    "7": "--...", "8": "---..", "9": "----.", "/": "-..-.", "?": "..--..", "=": "-...-", ".": ".-.-.-",
    ",": "--..--", "+": ".-.-.", "-": "-....-",
}


@dataclass(frozen=True)
class CwModus:
    wpm: int = 12
    traeger_s: float = 20.0

    @property
    def punkt_s(self) -> float:
        return 1.2 / self.wpm        # PARIS-Norm


_NAME = re.compile(r"^CW(?:-(\d+)(?:-(\d+(?:\.\d+)?))?)?$")


def ist_cw(modus: str) -> bool:
    return bool(_NAME.match(modus.upper()))


def modus_aus_name(name: str) -> CwModus:
    m = _NAME.match(name.upper())
    if not m:
        raise ValueError(f"Unbekannte Betriebsart {name!r} (CW, CW-<WpM>-<Trägersekunden>)")
    wpm = int(m.group(1) or 12)
    traeger = float(m.group(2) or 20.0)
    if not 5 <= wpm <= 40 or not 0 <= traeger <= 600:
        raise ValueError("CW: 5 … 40 WpM, Träger 0 … 600 s")
    return CwModus(wpm, traeger)


def tastung(text: str, modus: CwModus) -> list[tuple[bool, float]]:
    """Folge (Träger an?, Dauer s): Punkt 1, Strich 3, Pause im Zeichen 1, zwischen Zeichen 3, Wörtern 7."""
    p = modus.punkt_s
    folge: list[tuple[bool, float]] = []
    woerter = [w for w in text.upper().split() if w]
    for wi, wort in enumerate(woerter):
        for zi, z in enumerate(wort):
            code = MORSE.get(z)
            if code is None:
                raise ValueError(f"CW: Zeichen {z!r} nicht darstellbar")
            for ei, e in enumerate(code):
                folge.append((True, p if e == "." else 3 * p))
                if ei < len(code) - 1:
                    folge.append((False, p))
            if zi < len(wort) - 1:
                folge.append((False, 3 * p))
        if wi < len(woerter) - 1:
            folge.append((False, 7 * p))
    if modus.traeger_s > 0:
        folge.append((False, 7 * p))
        folge.append((True, modus.traeger_s))
    return folge


def huellkurve(text: str, modus: CwModus, rate: float = RATE) -> np.ndarray:
    """Amplitude 0 … 1 bei `rate` mit weichen Flanken."""
    teile = []
    for an, d in tastung(text, modus):
        n = int(round(d * rate))
        teile.append(np.full(n, 1.0 if an else 0.0))
    h = np.concatenate(teile) if teile else np.zeros(0)
    nf = max(1, int(FLANKE_S * rate))
    fenster = 0.5 - 0.5 * np.cos(np.pi * np.arange(1, nf + 1) / (nf + 1))
    kern = np.diff(np.concatenate([[0.0], fenster, [1.0]]))
    return np.clip(np.convolve(h, kern, mode="full")[:len(h)], 0.0, 1.0)


def dauer(text: str, modus: CwModus) -> float:
    return sum(d for _, d in tastung(text, modus))


def pegel_db(z: np.ndarray, f_hz: float, rate: float = RATE, breite_hz: float = 50.0) -> tuple[float, float]:
    """Pegel (dB, relativ) und S/N (dB in `breite_hz`) eines Trägers bei f_hz im komplexen Basisband z."""
    n = len(z)
    if n < 256:
        return float("nan"), float("nan")
    spek = np.abs(np.fft.fft(z * np.hanning(n))) ** 2 / n
    f = np.fft.fftfreq(n, 1 / rate)
    nahe = np.abs(f - f_hz) <= breite_hz / 2
    rausch_bereich = (f > 200) & (f < 2800) & (np.abs(f - f_hz) > 100)
    p_sig = float(spek[nahe].sum()) if nahe.any() else 0.0
    bins = max(1, int(nahe.sum()))
    p_rausch = float(np.median(spek[rausch_bereich])) * bins if rausch_bereich.any() else 1e-20
    return 10 * np.log10(p_sig + 1e-20), 10 * np.log10(max(p_sig - p_rausch, 1e-20) / max(p_rausch, 1e-20))
