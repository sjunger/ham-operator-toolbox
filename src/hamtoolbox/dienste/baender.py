"""Bandtabelle: Vorlage im Paket, bearbeitbare Kopie im Konfigurationsordner."""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from hamtoolbox.dienste import pfade

DATEINAME = "baender.toml"


@dataclass(frozen=True)
class Band:
    name: str
    modus: str
    dial_hz: int
    experimentell: bool = False
    lo_hz: int = 0
    hinweis: str = ""

    @property
    def schluessel(self) -> str:
        """Eindeutiger Schlüssel für gespeicherte Einstellungen."""
        return f"{self.name}|{self.modus}"

    @property
    def abstimm_hz(self) -> int:
        """Frequenz am Gerät (bei Konvertern dial − lo)."""
        return self.dial_hz - self.lo_hz

    @property
    def anzeige(self) -> str:
        return f"{self.name} {self.modus}" + (" (experimentell)" if self.experimentell else "")


class BandFehler(ValueError):
    pass


def _band_aus(eintrag: dict, nr: int) -> Band:
    try:
        name = str(eintrag["name"]).strip()
        modus = str(eintrag["modus"]).strip().upper()
        if modus.startswith("Q65") and not modus.startswith("Q65-"):
            modus = "Q65-" + modus[3:]
        dial = float(eintrag["dial_mhz"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BandFehler(f"Eintrag {nr}: name, modus und dial_mhz sind Pflicht ({exc})") from exc
    if not name or not modus or dial <= 0:
        raise BandFehler(f"Eintrag {nr}: ungültige Angaben")
    lo = float(eintrag.get("lo_mhz", 0.0))
    if lo < 0 or lo >= dial:
        raise BandFehler(f"Eintrag {nr}: lo_mhz muss kleiner als dial_mhz sein")
    return Band(name, modus, int(round(dial * 1e6)), bool(eintrag.get("experimentell", False)),
                int(round(lo * 1e6)), str(eintrag.get("hinweis", "")))


def lade_text(text: str) -> list[Band]:
    daten = tomllib.loads(text)
    baender = [_band_aus(e, i + 1) for i, e in enumerate(daten.get("band", []))]
    if not baender:
        raise BandFehler("Die Bandtabelle enthält keinen Eintrag [[band]]")
    schluessel = [b.schluessel for b in baender]
    doppelt = {s for s in schluessel if schluessel.count(s) > 1}
    if doppelt:
        raise BandFehler(f"Doppelte Einträge: {', '.join(sorted(doppelt))}")
    return baender


def vorlage_text() -> str:
    return resources.files("hamtoolbox.data").joinpath(DATEINAME).read_text(encoding="utf-8")


def benutzer_datei() -> Path:
    return pfade.config_dir() / DATEINAME


def lade() -> list[Band]:
    """Bandtabelle aus dem Konfigurationsordner; beim ersten Mal wird die Vorlage dorthin kopiert."""
    ziel = benutzer_datei()
    if not ziel.exists():
        with resources.as_file(resources.files("hamtoolbox.data").joinpath(DATEINAME)) as quelle:
            shutil.copyfile(quelle, ziel)
    return lade_text(ziel.read_text(encoding="utf-8"))
