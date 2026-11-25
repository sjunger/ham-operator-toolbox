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
    sende_versatz_hz: int = 0     # Senden auf dial − Versatz (QO-100: Uplink = Downlink − 8089,5 MHz)
    bake_hz: int = 0              # Bake zur Nachführung der Konverterablage (QO-100: 10489,750 MHz)
    #: etablierte Nutzung, die der Bandplan nicht ganz abdeckt (APRS 432,500 an der Segmentgrenze):
    #: trotzdem anbieten („nur Empfang“; Senden, soweit der Contest-Modus es zulässt)
    bandplan_ausnahme: str = ""

    @property
    def schluessel(self) -> str:
        """Eindeutiger Schlüssel für gespeicherte Einstellungen."""
        return f"{self.name}|{self.modus}"

    @property
    def abstimm_hz(self) -> int:
        """Frequenz am Gerät (bei Konvertern dial − lo)."""
        return self.dial_hz - self.lo_hz

    def sende_dial_hz(self, dial_hz: float) -> float:
        """Dial-Frequenz am Sendegerät zur angezeigten Dial-Frequenz (Duplex über Versatz, sonst wie Empfang)."""
        return dial_hz - self.sende_versatz_hz if self.sende_versatz_hz else dial_hz - self.lo_hz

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
    versatz = float(eintrag.get("sende_versatz_mhz", 0.0))
    bake = float(eintrag.get("bake_mhz", 0.0))
    return Band(name, modus, int(round(dial * 1e6)), bool(eintrag.get("experimentell", False)),
                int(round(lo * 1e6)), str(eintrag.get("hinweis", "")), int(round(versatz * 1e6)),
                int(round(bake * 1e6)), str(eintrag.get("bandplan_ausnahme", "")))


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


def _version(text: str) -> int:
    try:
        return int(tomllib.loads(text).get("version", 1))
    except (tomllib.TOMLDecodeError, TypeError, ValueError):
        return 1


def _bloecke(text: str) -> list[str]:
    """Die [[band]]-Abschnitte einer Vorlage als Text (für das Ergänzen)."""
    teile = text.split("[[band]]")[1:]
    return ["[[band]]" + "\n".join(z for z in b.rstrip().splitlines() if not z.startswith("# ---")) + "\n"
            for b in teile]


def ergaenzen(benutzer: str, vorlage: str) -> str:
    """Neue Einträge einer neueren Vorlage an die Benutzertabelle anhängen; vorhandene (auch geänderte)
    Einträge bleiben, die Version wird angehoben. Gelöschte Einträge kommen nur mit einer neuen Version zurück."""
    v_alt, v_neu = _version(benutzer), _version(vorlage)
    if v_alt >= v_neu:
        return benutzer
    vorhanden = {b.schluessel for b in lade_text(benutzer)}
    neu = []
    for block in _bloecke(vorlage):
        b = lade_text(block)[0]
        if b.schluessel not in vorhanden:
            neu.append(block)
    zeilen = benutzer.splitlines()
    if any(z.startswith("version") for z in zeilen):
        zeilen = [f"version = {v_neu}" if z.startswith("version") else z for z in zeilen]
        text = "\n".join(zeilen) + "\n"
    else:
        # Version vor dem ersten Abschnitt einfügen (TOML: Schlüssel der obersten Ebene zuerst)
        i = benutzer.find("[[band]]")
        text = benutzer[:i] + f"version = {v_neu}\n\n" + benutzer[i:]
    if neu:
        text += f"\n# --- ergänzt aus Vorlage Version {v_neu} " + "-" * 50 + "\n" + "\n".join(neu)
    return text


def lade() -> list[Band]:
    """Bandtabelle aus dem Konfigurationsordner; beim ersten Mal wird die Vorlage dorthin kopiert,
    bei einer neueren Vorlage werden neue Einträge ergänzt."""
    ziel = benutzer_datei()
    if not ziel.exists():
        with resources.as_file(resources.files("hamtoolbox.data").joinpath(DATEINAME)) as quelle:
            shutil.copyfile(quelle, ziel)
    text = ziel.read_text(encoding="utf-8")
    neu = ergaenzen(text, vorlage_text())
    if neu != text:
        ziel.write_text(neu, encoding="utf-8")
    return lade_text(neu)
