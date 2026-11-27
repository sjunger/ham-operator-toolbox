"""Rechnerprofil für DATV: was dieser Rechner in Echtzeit schafft (Senden und Empfang getrennt).

Erkannt wird der Raspberry Pi über /proc/device-tree/model; mit HAMTOOLBOX_RECHNER=pi4|pi5|voll lässt sich das
Profil vorgeben (Prüfung, Vergleich). Die Grenzen sind VORLÄUFIG: hochgerechnet aus Messungen auf einem Mac
(werkzeuge/messung/datv_leistung.py; Pi 4 ≈ 8×, Pi 5 ≈ 3× langsamer, mindestens 1,5× Echtzeitreserve für
ffmpeg und Oberfläche). Nach der Messung auf dem Pi hier anpassen.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from hamtoolbox.modi.datv.dvbs import DvbsParameter
from hamtoolbox.modi.datv.dvbs2 import Dvbs2Parameter
from hamtoolbox.modi.datv.dvbt import DvbtParameter

_OHNE = float("inf")


@dataclass(frozen=True)
class Profil:
    name: str                                   # Anzeige, z. B. „Raspberry Pi 4“
    sr_senden: dict = field(default_factory=dict)      # Norm → höchste Symbolrate (S/s)
    sr_empfang: dict = field(default_factory=dict)
    t_senden: tuple = ("QPSK", "16QAM", "64QAM")       # DVB-T-Modulationen
    t_empfang: tuple = ("QPSK", "16QAM", "64QAM")

    @property
    def eingeschraenkt(self) -> bool:
        return self != VOLL

    def _norm(self, par) -> str:
        return "DVB-S2" if isinstance(par, Dvbs2Parameter) else "DVB-S"

    def kann_senden(self, par) -> bool:
        if isinstance(par, DvbtParameter):
            return par.modulation in self.t_senden
        return par.symbolrate <= self.sr_senden.get(self._norm(par), _OHNE)

    def kann_empfangen(self, par) -> bool:
        if isinstance(par, DvbtParameter):
            return par.modulation in self.t_empfang
        return par.symbolrate <= self.sr_empfang.get(self._norm(par), _OHNE)

    def grund(self) -> str:
        return f"cannot be computed in real time on this computer ({self.name})"


VOLL = Profil("without restriction")
PI4 = Profil("Raspberry Pi 4",
             sr_senden={"DVB-S": 1_000_000, "DVB-S2": 500_000},
             sr_empfang={"DVB-S": 333_000, "DVB-S2": 333_000},
             t_senden=(), t_empfang=())
PI5 = Profil("Raspberry Pi 5",
             sr_senden={"DVB-S": 2_000_000, "DVB-S2": 1_000_000},
             sr_empfang={"DVB-S": 1_000_000, "DVB-S2": 1_000_000},
             t_senden=("QPSK", "16QAM"), t_empfang=("QPSK",))
_PROFILE = {"pi4": PI4, "pi5": PI5, "voll": VOLL}


def _modell() -> str:
    try:
        return Path("/proc/device-tree/model").read_text(errors="ignore").strip("\x00 \n")
    except OSError:
        return ""


@lru_cache(maxsize=None)
def profil() -> Profil:
    vorgabe = os.environ.get("HAMTOOLBOX_RECHNER", "").strip().lower()
    if vorgabe in _PROFILE:
        return _PROFILE[vorgabe]
    modell = _modell()
    if "Raspberry Pi 5" in modell:
        return PI5
    if "Raspberry Pi" in modell:                # Pi 4 und ältere
        return PI4
    return VOLL


def beispiel(norm: str, sr: float):
    """Parameter zum Prüfen einer Symbolrate (Coderate egal)."""
    return Dvbs2Parameter(sr) if norm == "DVB-S2" else DvbsParameter(sr)
