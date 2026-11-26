"""Profile wie die Konfigurationen von WSJT-X.

* Stationsprofil: Rufzeichen samt Standort, Klasse, Region, DOK, eigener Logdatei, Logserver-Zugängen,
  PSK-Reporter-Schalter und Contest-Zähler. Jedes Rufzeichen hat damit sein eigenes Log.
* Ausrüstungsprofil: Anlage (MY_RIG), Antenne (MY_ANTENNA), Leistung (TX_PWR) und Sendegerät.

Das aktive Profil liegt wie bisher in `Einstellungen.station`, `.logserver`, `.contest` und `.dienste.pskreporter`
(alle übrigen Teile des Programms lesen nur diese). Beim Wechsel wird das aktive Profil gesichert und das neue
geladen; die Logdatei folgt über `adif.LOGDATEI`.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from hamtoolbox.dienste import adif
from hamtoolbox.dienste.logserver import Zugaenge

STANDARD = "Standard"


@dataclass
class Stationsprofil:
    name: str
    station: dict = field(default_factory=dict)        # Felder von konfiguration.Station
    logserver: dict = field(default_factory=dict)      # Felder von logserver.Zugaenge
    contest: dict = field(default_factory=dict)        # Felder von konfiguration.ContestEinstellung
    pskreporter: bool = False
    logdatei: str = ""                                 # Dateiname im Konfigurationsordner; "" = hamtoolbox_log.adi


@dataclass
class Ausruestungsprofil:
    name: str
    anlage: str = ""
    antenne: str = ""
    leistung_w: float = 0.0
    sender: str = ""                                   # Kennung des Sendegeräts ("" = unverändert)


def logdatei_fuer(name: str) -> str:
    """Dateiname der Logdatei eines neuen Profils (nur Buchstaben, Ziffern, - und _)."""
    sauber = re.sub(r"[^A-Za-z0-9_-]+", "_", name.strip()).strip("_") or "profil"
    return f"hamtoolbox_log_{sauber}.adi"


def _als_dict(obj) -> dict:
    from dataclasses import asdict
    return copy.deepcopy(asdict(obj))


def einrichten(e) -> None:
    """Beim Start: Profile anlegen, falls es noch keine gibt (Standard aus den bisherigen Einstellungen), und die
    Logdatei des aktiven Stationsprofils setzen."""
    if not e.stationsprofile:
        e.stationsprofile = [Stationsprofil(STANDARD)]
        e.station_aktiv = STANDARD
        sichern(e)
    if not e.ausruestungsprofile:
        e.ausruestungsprofile = [Ausruestungsprofil(STANDARD, e.station.anlage, e.station.antenne)]
        e.ausruestung_aktiv = STANDARD
    if station_profil(e) is None:
        e.station_aktiv = e.stationsprofile[0].name
    if ausruestung_profil(e) is None:
        e.ausruestung_aktiv = e.ausruestungsprofile[0].name
    _logdatei_setzen(e)


def station_profil(e, name: str | None = None) -> Stationsprofil | None:
    name = e.station_aktiv if name is None else name
    return next((p for p in e.stationsprofile if p.name == name), None)


def ausruestung_profil(e, name: str | None = None) -> Ausruestungsprofil | None:
    name = e.ausruestung_aktiv if name is None else name
    return next((p for p in e.ausruestungsprofile if p.name == name), None)


def sichern(e) -> None:
    """Aktive Einstellungen ins aktive Stationsprofil schreiben."""
    p = station_profil(e)
    if p is None:
        return
    p.station, p.logserver, p.contest = _als_dict(e.station), _als_dict(e.logserver), _als_dict(e.contest)
    p.pskreporter = bool(e.dienste.pskreporter)


def _logdatei_setzen(e) -> None:
    p = station_profil(e)
    adif.LOGDATEI = p.logdatei if p and p.logdatei else ""


def station_wechseln(e, name: str) -> None:
    from hamtoolbox.dienste import konfiguration as k
    ziel = station_profil(e, name)
    if ziel is None:
        raise KeyError(name)
    sichern(e)
    anlage, antenne = e.station.anlage, e.station.antenne          # gehören zur Ausrüstung
    e.station = k._fuellen(k.Station, ziel.station) if ziel.station else k.Station()
    e.station.anlage, e.station.antenne = anlage, antenne
    e.logserver = k._fuellen(Zugaenge, ziel.logserver) if ziel.logserver else Zugaenge()
    e.contest = k._fuellen(k.ContestEinstellung, ziel.contest) if ziel.contest else k.ContestEinstellung()
    e.dienste.pskreporter = ziel.pskreporter
    e.station_aktiv = name
    _logdatei_setzen(e)


def station_neu(e, name: str, kopie_von: str | None = None) -> Stationsprofil:
    """Neues Stationsprofil (Kopie eines bestehenden oder leer) mit eigener Logdatei."""
    if station_profil(e, name) is not None:
        raise ValueError(f"Profil „{name}“ gibt es schon")
    sichern(e)
    quelle = station_profil(e, kopie_von) if kopie_von else None
    p = Stationsprofil(name, logdatei=logdatei_fuer(name))
    if quelle is not None:
        p.station, p.logserver, p.contest = (copy.deepcopy(quelle.station), copy.deepcopy(quelle.logserver),
                                             copy.deepcopy(quelle.contest))
        p.pskreporter = quelle.pskreporter
        p.contest["naechste_nr"] = 1
    e.stationsprofile.append(p)
    return p


def station_loeschen(e, name: str) -> None:
    if len(e.stationsprofile) <= 1:
        raise ValueError("Das letzte Stationsprofil bleibt")
    if name == e.station_aktiv:
        raise ValueError("Das aktive Profil kann nicht gelöscht werden – erst ein anderes wählen")
    e.stationsprofile = [p for p in e.stationsprofile if p.name != name]


def umbenennen(liste, alt: str, neu: str) -> None:
    if any(p.name == neu for p in liste):
        raise ValueError(f"Profil „{neu}“ gibt es schon")
    for p in liste:
        if p.name == alt:
            p.name = neu


def ausruestung_wechseln(e, name: str, mitnehmen: bool = True) -> Ausruestungsprofil:
    """Ausrüstung wechseln. `mitnehmen`: Anlage/Antenne aus den Einstellungen ins bisherige Profil übernehmen."""
    p = ausruestung_profil(e, name)
    if p is None:
        raise KeyError(name)
    alt = ausruestung_profil(e)
    if alt is not None and mitnehmen:
        alt.anlage, alt.antenne = e.station.anlage, e.station.antenne
    e.station.anlage, e.station.antenne = p.anlage, p.antenne
    if p.sender:
        e.sitzung.sender = p.sender
    e.ausruestung_aktiv = name
    return p


def ausruestung_loeschen(e, name: str) -> None:
    if len(e.ausruestungsprofile) <= 1:
        raise ValueError("Das letzte Ausrüstungsprofil bleibt")
    if name == e.ausruestung_aktiv:
        raise ValueError("Das aktive Profil kann nicht gelöscht werden – erst ein anderes wählen")
    e.ausruestungsprofile = [p for p in e.ausruestungsprofile if p.name != name]
