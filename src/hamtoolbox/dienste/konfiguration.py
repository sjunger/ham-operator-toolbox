"""Einstellungen: TOML im Konfigurationsordner, Standardwerte werden ergänzt.

Gespeichert wird alles, was beim nächsten Start wiederhergestellt werden soll: Rufzeichen, Standort,
Geräte mit Rollen und Kalibrierung, zuletzt gewähltes Band, Frequenzen und die Fenstergeometrie.
"""

from __future__ import annotations

import logging
import tomllib
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import tomli_w

from hamtoolbox.dienste.filter import Filterregeln
from hamtoolbox.dienste.cabrillo import CabrilloVorgabe
from hamtoolbox.himmel.eme import EmeStation
from hamtoolbox.himmel.flugscatter import FlugscatterEinstellung
from hamtoolbox.modi.js8.protokoll import Js8Einstellung
from hamtoolbox.dienste.logserver import Zugaenge
from hamtoolbox.dienste import pfade

log = logging.getLogger(__name__)
DATEINAME = "einstellungen.toml"


@dataclass
class Station:
    rufzeichen: str = ""
    locator: str = ""
    standort_text: str = ""   # freie Eingabe (Locator, Koordinaten oder Stadt)
    klasse: str = "A"         # Genehmigungsklasse A, E oder N (Sendefreigabe je Band, AFuV Anlage 1)
    region: int = 0           # IARU-Region 1, 2, 3; 0 = automatisch aus dem Land des Rufzeichens
    dok: str = ""             # eigener DOK (DARC, ADIF MY_DARC_DOK)
    anlage: str = ""          # eigenes Gerät (ADIF MY_RIG), z. B. „HackRF One + PA 10 W“
    antenne: str = ""         # eigene Antenne (ADIF MY_ANTENNA)
    operator: str = ""        # Rufzeichen des Benutzers (ADIF OPERATOR), z. B. an einer Clubstation
    operator_name: str = ""


@dataclass
class ContestEinstellung:
    """Contest-Betrieb: Art der Nachrichten (FT8/FT4/FT2) und laufende Nummer."""
    art: str = ""             # "" aus, "eu_vhf" (Rapport + Nr. + Locator 6), "ww_digi" (Locator), "frei"
    contest_id: str = ""      # ADIF CONTEST_ID, z. B. "EU-VHF", "WW-DIGI", "DARC-WAG"
    naechste_nr: int = 1      # nächste eigene laufende Nummer (STX)


@dataclass
class Geraet:
    """Ein konfiguriertes Gerät. `kennung` z. B. "hackrf:SERIENNUMMER", "esp32c5:/dev/cu…", "datei:/pfad"."""
    kennung: str
    rolle: str = "empfang"     # "empfang", "senden", "empfang+senden"
    name: str = ""
    ppm: float = 0.0           # Frequenzfehler (+ = LO zu hoch), wird beim Abstimmen ausgeglichen
    verstaerkung: dict = field(default_factory=dict)  # gerätespezifisch, z. B. {"lna": 24, "vga": 20}
    freigabe: dict = field(default_factory=dict)      # je Band Messprotokoll und Freigabe (geraete/freigabe.py)


@dataclass
class Anzeige:
    spektrum_fft: int = 4096
    wasserfall_min_db: float = -110.0
    wasserfall_max_db: float = -40.0
    wasserfall_zeilen: int = 400


@dataclass
class Sitzung:
    band: str = "13 cm|FT8"
    empfaenger: str = ""       # Kennung des aktiven Empfangsgeräts
    sender: str = ""           # Kennung des aktiven Sendegeräts
    rx_audio_hz: float = 1500.0
    tx_audio_hz: float = 1500.0
    fenster_geometrie: str = ""  # Base64 von QMainWindow.saveGeometry()
    fenster_zustand: str = ""
    reiter: int = 0
    contest: bool = False        # Contest-Modus: Bandplan-Segmente nur als Empfehlung (Sendeprüfung)
    es_reiter: bool = True       # Reiter Sporadic-E bei FT8/FT4/Q65 auf 10/6/4/2 m
    eme_reiter: bool = True      # Reiter EME bei Q65/JT65/JT4 ab 6 m
    as_reiter: bool = True       # Reiter Airplane Scatter auf 2 m bis 13 cm
    rs_reiter: bool = True       # Reiter Rain Scatter bei Q65/CW auf 3 cm (experimentell)
    ausbreitung_reiter: bool = True   # Reiter Propagation (Karten Tropo, MUF, Aurora)
    msk_periode: int = 30        # MSK144: 15 oder 30 s, gilt auf jedem Band
    fst4_periode: int = 60       # FST4: Periode in s
    fst4w_periode: int = 120     # FST4W: Periode in s
    wspr_anteil: int = 20        # WSPR/FST4W: Anteil der Perioden mit Aussendung (%)
    hold_tx: bool = False        # Hold Tx Freq
    tx_gerade: bool = True       # Tx even/1st (sonst odd/2nd)
    auto_seq: bool = True        # Auto Seq
    bedienelemente: dict = field(default_factory=dict)   # weitere Vorlieben der Arbeitsplätze (ui/zustand.py)
    aufteilung: dict = field(default_factory=dict)   # Arbeitsplatz → Größen der Trennlinien


@dataclass
class Dienste:
    ntp_server: str = "pool.ntp.org"
    ntp_pruefen: bool = True
    pskreporter: bool = False  # optionale Online-Dienste sind standardmäßig aus
    wsprnet: bool = False      # WSPR/FST4W-Spots an wsprnet.org (aus)
    dxcluster: bool = False    # DX-Cluster (Telnet) verbinden (aus)
    dxcluster_adresse: str = "dxc.ve7cc.net:23"
    aprsis: bool = False       # APRS-IS verbinden (aus)
    aprsis_adresse: str = "rotate.aprs2.net:14580"
    aprsis_igate: bool = True  # gehörte APRS-Rahmen weitergeben (Empfangs-iGate)
    aprsis_js8: bool = True    # JS8-Nachrichten an @APRSIS weitergeben
    updates: bool = True       # einmal am Tag auf GitHub nach einer neuen Version sehen
    update_geprueft: float = 0.0   # Zeitpunkt der letzten Suche (Unix)


@dataclass
class RotorEinstellung:
    host: str = "127.0.0.1"      # Hamlib rotctld
    port: int = 4533
    aktiv: bool = False          # Rotor vorhanden: Rotorfunktionen einblenden und verbinden
    folgt_qso: bool = False      # neue Gegenstation mit Locator: Rotor auf den kurzen Weg
    park_az: float = 0.0
    park_el: float = 0.0


@dataclass
class Einstellungen:
    station: Station = field(default_factory=Station)
    geraete: list[Geraet] = field(default_factory=list)
    anzeige: Anzeige = field(default_factory=Anzeige)
    sitzung: Sitzung = field(default_factory=Sitzung)
    dienste: Dienste = field(default_factory=Dienste)
    logserver: Zugaenge = field(default_factory=Zugaenge)   # Zugangsdaten: Datei nur für den Besitzer lesbar
    filter: Filterregeln = field(default_factory=Filterregeln)
    eme: EmeStation = field(default_factory=EmeStation)
    flugscatter: FlugscatterEinstellung = field(default_factory=FlugscatterEinstellung)
    cabrillo: CabrilloVorgabe = field(default_factory=CabrilloVorgabe)
    js8: Js8Einstellung = field(default_factory=Js8Einstellung)
    contest: ContestEinstellung = field(default_factory=ContestEinstellung)
    rotor: RotorEinstellung = field(default_factory=RotorEinstellung)
    benutzer: list = field(default_factory=list)              # profile.Benutzer
    stationen: list = field(default_factory=list)             # profile.Station
    ausruestungsprofile: list = field(default_factory=list)   # profile.Ausruestungsprofil
    konfigurationen: list = field(default_factory=list)       # profile.Konfiguration
    konfig_aktiv: str = ""
    station_aktiv: str = ""                                   # Anzeige; folgt der Konfiguration
    ausruestung_aktiv: str = ""
    stationsprofile: list = field(default_factory=list)       # nur Übernahme aus 0.11/0.12 (wird geleert)

    def geraet(self, kennung: str) -> Geraet | None:
        return next((g for g in self.geraete if g.kennung == kennung), None)


def _fuellen(klasse, daten: dict):
    """Dataclass aus einem Wörterbuch; unbekannte Schlüssel werden ignoriert, fehlende ergänzt."""
    namen = {f.name for f in fields(klasse)}
    return klasse(**{k: v for k, v in daten.items() if k in namen})


def aus_dict(daten: dict) -> Einstellungen:
    e = Einstellungen()
    if isinstance(daten.get("station"), dict):
        e.station = _fuellen(Station, daten["station"])
    if isinstance(daten.get("anzeige"), dict):
        e.anzeige = _fuellen(Anzeige, daten["anzeige"])
    if isinstance(daten.get("sitzung"), dict):
        e.sitzung = _fuellen(Sitzung, daten["sitzung"])
    if isinstance(daten.get("dienste"), dict):
        e.dienste = _fuellen(Dienste, daten["dienste"])
    if isinstance(daten.get("logserver"), dict):
        e.logserver = _fuellen(Zugaenge, daten["logserver"])
    if isinstance(daten.get("filter"), dict):
        e.filter = _fuellen(Filterregeln, daten["filter"])
    if isinstance(daten.get("eme"), dict):
        e.eme = _fuellen(EmeStation, daten["eme"])
    if isinstance(daten.get("cabrillo"), dict):
        e.cabrillo = _fuellen(CabrilloVorgabe, daten["cabrillo"])
    from hamtoolbox.dienste import profile as pm
    for feld, klasse in (("benutzer", pm.Benutzer), ("stationen", pm.Station),
                         ("ausruestungsprofile", pm.Ausruestungsprofil), ("konfigurationen", pm.Konfiguration)):
        setattr(e, feld, [_fuellen(klasse, p) for p in daten.get(feld, []) if isinstance(p, dict) and p.get("name")])
    e.stationsprofile = [p for p in daten.get("stationsprofile", []) if isinstance(p, dict) and p.get("name")]
    for k in ("konfig_aktiv", "station_aktiv", "ausruestung_aktiv"):
        setattr(e, k, str(daten.get(k, "")))
    if isinstance(daten.get("contest"), dict):
        e.contest = _fuellen(ContestEinstellung, daten["contest"])
    if isinstance(daten.get("js8"), dict):
        e.js8 = _fuellen(Js8Einstellung, daten["js8"])
    if isinstance(daten.get("rotor"), dict):
        e.rotor = _fuellen(RotorEinstellung, daten["rotor"])
    if isinstance(daten.get("flugscatter"), dict):
        e.flugscatter = _fuellen(FlugscatterEinstellung, daten["flugscatter"])
    e.geraete = [_fuellen(Geraet, g) for g in daten.get("geraete", []) if isinstance(g, dict) and "kennung" in g]
    return e


def datei() -> Path:
    return pfade.config_dir() / DATEINAME


def lade(pfad: Path | None = None) -> Einstellungen:
    pfad = pfad or datei()
    if not pfad.exists():
        return Einstellungen()
    try:
        return aus_dict(tomllib.loads(pfad.read_text(encoding="utf-8")))
    except (tomllib.TOMLDecodeError, TypeError, ValueError) as exc:
        # Defekte Datei nicht überschreiben, sondern beiseitelegen
        sicherung = pfad.with_suffix(".defekt.toml")
        pfad.replace(sicherung)
        log.warning("Settings unreadable (%s), backed up as %s", exc, sicherung)
        return Einstellungen()


def speichere(e: Einstellungen, pfad: Path | None = None) -> None:
    if e.stationen:
        from hamtoolbox.dienste import profile
        profile.sichern(e)                 # Zugänge, Contest-Zähler, PSK Reporter in die aktive Station
    pfad = pfad or datei()
    tmp = pfad.with_suffix(".tmp")
    tmp.write_text(tomli_w.dumps(asdict(e)), encoding="utf-8")
    tmp.chmod(0o600)                       # enthält Zugangsdaten der Logserver
    tmp.replace(pfad)
