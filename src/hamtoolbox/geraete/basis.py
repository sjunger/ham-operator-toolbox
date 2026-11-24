"""Geräteschicht: gemeinsame Schnittstellen für Empfänger (I/Q), Sender (I/Q) und ihre Daten.

Alle I/Q-Daten sind complex64 mit Vollaussteuerung 1,0. Jeder Block trägt den fortlaufenden
Sample-Index seit Streambeginn; Lücken sind am Index sichtbar (und zusätzlich markiert). Die UTC-Zeit
der ersten Probe wird aus dem Index und einem Zeitbezug berechnet, nicht je Block aus der Host-Uhr.

Rückrufe (`beim_block`, Sendequelle) laufen im Gerätethread, nie im GUI-Thread.
"""

from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


class GeraeteFehler(RuntimeError):
    """Fehler eines Geräts mit verständlicher Meldung für die Oberfläche."""


@dataclass
class IqBlock:
    samples: np.ndarray     # complex64, |x| ≤ 1
    index: int              # Sample-Index der ersten Probe seit Streambeginn
    rate: float             # Abtastrate in S/s
    mitte_hz: float         # Mittenfrequenz (nach ppm-Korrektur: die wahre Frequenz)
    t_utc: float | None     # Unix-Zeit der ersten Probe (None = unbekannt)
    luecke: bool = False    # vor diesem Block fehlen Samples

    def __len__(self) -> int:
        return len(self.samples)


@dataclass(frozen=True)
class Faehigkeiten:
    empfang: bool
    senden: bool
    f_min_hz: float
    f_max_hz: float
    raten: tuple[float, ...]
    vollduplex: bool = False
    hinweis: str = ""


class Zeitbezug:
    """Ordnet Sample-Indizes der UTC zu: erster Block legt den Bezug fest, danach linear über die Rate.

    Spätere Ankunftszeiten verfeinern den Bezug: Der Block kann nicht vor seiner Ankunft aufgenommen
    worden sein, also wird der früheste mögliche Bezug genommen (kleinster Verzug).
    """

    def __init__(self, rate: float):
        self.rate = rate
        self.t0: float | None = None  # UTC von Index 0

    def melde(self, index_ende: int, ankunft: float) -> None:
        kandidat = ankunft - index_ende / self.rate
        if self.t0 is None or kandidat < self.t0:
            self.t0 = kandidat

    def utc(self, index: int) -> float | None:
        return None if self.t0 is None else self.t0 + index / self.rate


class Geraet(ABC):
    """Gemeinsamer Teil aller Geräte."""

    kennung: str = ""
    name: str = ""

    def __init__(self, ppm: float = 0.0):
        self.ppm = ppm
        self._lock = threading.Lock()

    @property
    @abstractmethod
    def faehigkeiten(self) -> Faehigkeiten: ...

    def korrigiert(self, f_hz: float) -> int:
        """Abstimmfrequenz am Gerät, damit die wahre Frequenz f_hz getroffen wird (ppm > 0: LO zu hoch)."""
        return int(round(f_hz / (1.0 + self.ppm * 1e-6)))

    def oeffnen(self) -> None:  # noqa: B027 – optional
        pass

    def schliessen(self) -> None:  # noqa: B027
        pass


class RxQuelle(Geraet):
    """Empfänger, der einen lückenlosen (oder als lückenhaft markierten) I/Q-Strom liefert."""

    @abstractmethod
    def starte_empfang(self, mitte_hz: float, rate: float, beim_block: Callable[[IqBlock], None]) -> None: ...

    @abstractmethod
    def stoppe_empfang(self) -> None: ...

    @abstractmethod
    def setze_frequenz(self, mitte_hz: float) -> None: ...

    def setze_verstaerkung(self, werte: dict) -> None:  # noqa: B027
        pass

    @property
    def empfaengt(self) -> bool:
        return False


#: Liefert die nächsten n Samples (complex64, |x| ≤ 1) oder None am Ende der Aussendung.
SendeQuelle = Callable[[int], "np.ndarray | None"]


class TxSenke(Geraet):
    """Sender: zieht I/Q-Samples aus einer Quelle, bis diese None liefert oder gestoppt wird."""

    @abstractmethod
    def starte_senden(self, mitte_hz: float, rate: float, quelle: SendeQuelle,
                      beim_ende: Callable[[], None] | None = None,
                      belegt_hz: tuple[float, float] | None = None, kabeltest: bool = False) -> None:
        """`belegt_hz`: tatsächlich belegter Bereich (absolut) für die Sendefreigabe. `kabeltest`: Aussendung
        nur über Kabel (Messskripte, Labor-Modus), siehe `sicherheit.pruefe`."""

    @abstractmethod
    def stoppe_senden(self) -> None: ...

    @property
    def sendet(self) -> bool:
        return False


def warte_bis(bedingung: Callable[[], bool], timeout: float, schritt: float = 0.01) -> bool:
    ende = time.monotonic() + timeout
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(schritt)
    return bedingung()
