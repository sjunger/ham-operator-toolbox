"""KG-STV (digitale Standbildübertragung nach JJ0OBZ): Bild in 300 JPEG-Kacheln, MSK oder 4-FSK, 1200 Baud.

- `protokoll`: Rahmen, Kopf, CRC, Verwürfelung, Faltungscode
- `kachel`: JPEG-Kacheln 16 × 16
- `modem`: Senden (phasenstetige FSK) und Empfangen
- dieses Modul: Sitzungen senden (Rufzeichen, Bild, Text) und empfangen (Bild zusammensetzen)
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from hamtoolbox.modi.kgstv import kachel, modem
from hamtoolbox.modi.kgstv import protokoll as p

MODUS = "KG-STV"
RUFZEICHEN_WIEDERHOLUNG = 5          # wie das Original (Vorgabe 5)

_cache: dict[str, np.ndarray] = {}
_lock = threading.Lock()


def ist_kgstv(modus: str) -> bool:
    return modus.upper() == MODUS


def _text_bits(text: str) -> np.ndarray:
    return p.bytes_bits(text.encode("cp932", errors="replace"))


def rahmen_bild(bild: np.ndarray, rufzeichen: str, sc: int = 10, fsk4: bool = False, faltung: bool = False,
                wiederholung: int = RUFZEICHEN_WIEDERHOLUNG) -> list[tuple[p.Kopf, np.ndarray]]:
    """320 × 240 RGB → Rahmen: Rufzeichen (mehrfach), 300 Kacheln zeilenweise."""
    c, m = int(faltung), int(fsk4)
    aus = []
    ruf = _text_bits(rufzeichen.upper())
    for _ in range(wiederholung):
        aus.append((p.Kopf(com=p.RUFZEICHEN, c=c, m=m, sc=sc, size=len(ruf)), ruf))
    for y in range(kachel.ZEILEN):
        for x in range(kachel.SPALTEN):
            bits = kachel.kachel_kodieren(bild[y * 16:y * 16 + 16, x * 16:x * 16 + 16], sc)
            aus.append((p.Kopf(com=p.BILD, c=c, m=m, x=x, y=y, sc=sc, size=len(bits)), bits))
    return aus


def rahmen_text(rufzeichen: str, text: str, fsk4: bool = False, faltung: bool = False
                ) -> list[tuple[p.Kopf, np.ndarray]]:
    """Kurznachricht „RUFZEICHEN>Text“ (höchstens 510 Zeichen, wie im Original)."""
    bits = _text_bits(f"{rufzeichen.upper()}>{text}"[:510])
    return [(p.Kopf(com=p.TEXT, c=int(faltung), m=int(fsk4), sc=10, size=len(bits)), bits)]


def vorbereiten(rahmen: list[tuple[p.Kopf, np.ndarray]]) -> str:
    """Aussendung berechnen und ablegen; liefert den Auftragstext „KGSTV:<Schlüssel>“ für `phase12`."""
    ph = modem.sitzung(rahmen)
    schluessel = hashlib.sha1(ph[::97].tobytes()).hexdigest()[:12]
    with _lock:
        _cache.clear()
        _cache[schluessel] = ph
    return f"KGSTV:{schluessel}"


def phase12(text: str) -> np.ndarray:
    """Phasenverlauf bei 12 kS/s (absolute Audiofrequenz 1200 … 1800 Hz; Auftrag mit Audio 0 Hz)."""
    with _lock:
        ph = _cache.get(text.removeprefix("KGSTV:"))
    if ph is None:
        raise ValueError("KG-STV: Aussendung nicht vorbereitet")
    return ph


def dauer_s(rahmen: list[tuple[p.Kopf, np.ndarray]]) -> float:
    symbole = len(p.VORSPANN) + 3 * (63 + 108)
    for kopf, _ in rahmen:
        n = kopf.kanalbits
        symbole += 63 + 108 + ((n + 1) // 2 if kopf.m else n)
    return symbole / modem.BAUD


@dataclass
class Empfangsbild:
    """Zusammensetzen einer empfangenen Sitzung."""
    rufzeichen: str = ""
    bild: np.ndarray = field(default_factory=lambda: np.full((kachel.HOEHE, kachel.BREITE, 3), 40, np.uint8))
    vorhanden: np.ndarray = field(default_factory=lambda: np.zeros((kachel.ZEILEN, kachel.SPALTEN), bool))
    fehlerhaft: int = 0
    modulation: str = ""
    sc: int = 10

    @property
    def kacheln(self) -> int:
        return int(self.vorhanden.sum())


class Sitzungsempfang:
    """Rahmen des Modems → Rufzeichen, Texte, Bild (Kachel für Kachel). Rückmeldungen über die Funktionen."""

    def __init__(self, bei_kachel: Callable[[Empfangsbild], None] | None = None,
                 bei_text: Callable[[str], None] | None = None,
                 bei_ende: Callable[[Empfangsbild], None] | None = None):
        self.bei_kachel, self.bei_text, self.bei_ende = bei_kachel, bei_text, bei_ende
        self.aktuell = Empfangsbild()
        self._ende_gemeldet = True

    def rahmen(self, r: modem.Rahmen) -> None:
        k = r.kopf
        if k.com == p.RUFZEICHEN and r.daten is not None:
            ruf = p.bits_bytes(r.daten).decode("cp932", errors="replace").strip()
            if ruf != self.aktuell.rufzeichen or self._ende_gemeldet:
                self.aktuell = Empfangsbild(rufzeichen=ruf)
                self._ende_gemeldet = False
        elif k.com in (p.BILD, p.BSR_ANTWORT):
            if self._ende_gemeldet:
                self.aktuell = Empfangsbild()
                self._ende_gemeldet = False
            self.aktuell.modulation = ("4-FSK" if k.m else "MSK") + (" CONV" if k.c else "")
            self.aktuell.sc = k.sc
            if r.daten is None or k.x >= kachel.SPALTEN or k.y >= kachel.ZEILEN:
                self.aktuell.fehlerhaft += 1
                return
            t = kachel.kachel_dekodieren(r.daten, k.sc)
            if t is None:
                self.aktuell.fehlerhaft += 1
                return
            self.aktuell.bild[k.y * 16:k.y * 16 + 16, k.x * 16:k.x * 16 + 16] = t
            self.aktuell.vorhanden[k.y, k.x] = True
            if self.bei_kachel:
                self.bei_kachel(self.aktuell)
        elif k.com == p.TEXT and r.daten is not None:
            if self.bei_text:
                self.bei_text(p.bits_bytes(r.daten).decode("cp932", errors="replace"))
        elif k.com in (p.ENDE, p.ABBRUCH) and not self._ende_gemeldet:
            self._ende_gemeldet = True
            if self.bei_ende and self.aktuell.kacheln:
                self.bei_ende(self.aktuell)
