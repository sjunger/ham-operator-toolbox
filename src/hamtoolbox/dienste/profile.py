"""Profile wie die Konfigurationen von WSJT-X – drei Bausteine, frei kombinierbar:

* Benutzer (Operator): eigenes Rufzeichen, Name, Klasse, DOK → ADIF OPERATOR.
* Station: Stationsrufzeichen (eigenes oder Club, z. B. DL0ABC), Standort/Locator, Region, Klasse der Station,
  DOK, eigene Logdatei, Logserver-Zugänge, PSK-Reporter-Schalter, Contest-Zähler → ADIF STATION_CALLSIGN.
* Ausrüstung: Anlage (MY_RIG), Antenne (MY_ANTENNA), Leistung (TX_PWR), Sendegerät.

Eine Konfiguration ist eine benannte Kombination Benutzer + Station + Ausrüstung. Die aktive Konfiguration wird in
`Einstellungen.station`, `.logserver`, `.contest` und `.dienste.pskreporter` abgebildet (alle übrigen Teile des
Programms lesen nur diese). Für die Sendeprüfung gilt die engere Klasse von Benutzer und Station (N < E < A).
"""

from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass, field

from hamtoolbox.dienste import adif

STANDARD = "Standard"
_RANG = {"N": 0, "E": 1, "A": 2}


@dataclass
class Benutzer:
    name: str                       # Anzeigename des Profils
    rufzeichen: str = ""
    person: str = ""                # Vor- und Nachname
    klasse: str = "A"
    dok: str = ""


@dataclass
class Station:
    name: str
    rufzeichen: str = ""            # Stationsrufzeichen (eigenes oder Club)
    standort_text: str = ""
    locator: str = ""
    region: int = 0                 # 0 = aus dem Rufzeichen
    klasse: str = "A"               # Klasse der Station (Clubstation: Klasse der Genehmigung)
    dok: str = ""
    logdatei: str = ""              # "" = hamtoolbox_log.adi
    logserver: dict = field(default_factory=dict)
    contest: dict = field(default_factory=dict)
    pskreporter: bool = False


@dataclass
class Ausruestungsprofil:
    name: str
    anlage: str = ""
    antenne: str = ""
    leistung_w: float = 0.0
    sender: str = ""


@dataclass
class Konfiguration:
    name: str
    benutzer: str
    station: str
    ausruestung: str


def engere_klasse(a: str, b: str) -> str:
    """Strengere von Benutzer- (a) und Stationsklasse (b). Nationale Klassen („K:General“) desselben Lands nach ihrer
    Reihenfolge; gegen A/E/N zählt ein volles A als „keine Einschränkung“."""
    from hamtoolbox.geraete import landesklassen as lk
    if ":" in a or ":" in b:
        if ":" in a and ":" in b:
            if a.partition(":")[0] == b.partition(":")[0]:
                folge = [k for k, _ in lk.auswahl(a.partition(":")[0])]
                return max(a, b, key=lambda k: folge.index(k) if k in folge else len(folge))
            return a if lk.im_ausland(a) != "A" else b
        national, cept = (a, b) if ":" in a else (b, a)
        return national if _RANG.get(cept, 2) == 2 else cept
    return a if _RANG.get(a, 2) <= _RANG.get(b, 2) else b


def grundrufzeichen(ruf: str) -> str:
    """Rufzeichen ohne Gastland-Präfix und Zusatz: ON/DO6SJR, DO6SJR/P, PA/DO6SJR/MM → DO6SJR."""
    teile = [t for t in ruf.strip().upper().split("/") if t]
    return max(teile, key=len) if teile else ""


def logdatei_fuer(name: str) -> str:
    sauber = re.sub(r"[^A-Za-z0-9_-]+", "_", name.strip()).strip("_") or "profil"
    return f"hamtoolbox_log_{sauber}.adi"


def _finde(liste, name):
    return next((p for p in liste if p.name == name), None)


def benutzer(e, name: str | None = None) -> Benutzer | None:
    k = konfiguration(e)
    return _finde(e.benutzer, name if name is not None else (k.benutzer if k else ""))


def station(e, name: str | None = None) -> Station | None:
    k = konfiguration(e)
    return _finde(e.stationen, name if name is not None else (k.station if k else ""))


def ausruestung_profil(e, name: str | None = None) -> Ausruestungsprofil | None:
    k = konfiguration(e)
    return _finde(e.ausruestungsprofile, name if name is not None else (k.ausruestung if k else ""))


def konfiguration(e, name: str | None = None) -> Konfiguration | None:
    return _finde(e.konfigurationen, e.konfig_aktiv if name is None else name)


# --- Übernahme alter Stände ----------------------------------------------------------------------------------
def einrichten(e) -> None:
    """Beim Start: aus älteren Einstellungen (Stationsprofile von 0.11/0.12 oder nur `station`) Benutzer, Stationen
    und Konfigurationen anlegen; die aktive Konfiguration anwenden."""
    if not e.ausruestungsprofile:
        e.ausruestungsprofile = [Ausruestungsprofil(STANDARD, e.station.anlage, e.station.antenne)]
    if not e.stationen:
        alte = e.stationsprofile or [{"name": STANDARD, "station": asdict(e.station), "logserver": asdict(e.logserver),
                                      "contest": asdict(e.contest), "pskreporter": e.dienste.pskreporter,
                                      "logdatei": ""}]
        for p in alte:
            p = p if isinstance(p, dict) else asdict(p)
            st = p.get("station") or {}
            name = p.get("name") or STANDARD
            e.stationen.append(Station(name, st.get("rufzeichen", ""), st.get("standort_text", ""),
                                       st.get("locator", ""), int(st.get("region", 0) or 0), st.get("klasse", "A"),
                                       st.get("dok", ""), p.get("logdatei", ""), copy.deepcopy(p.get("logserver") or {}),
                                       copy.deepcopy(p.get("contest") or {}), bool(p.get("pskreporter", False))))
            ruf = grundrufzeichen(st.get("rufzeichen", ""))     # Operator ohne Präfix/Zusatz
            if not _finde(e.benutzer, ruf or name):
                e.benutzer.append(Benutzer(ruf or name, ruf, "", st.get("klasse", "A"), st.get("dok", "")))
            e.konfigurationen.append(Konfiguration(name, ruf or name, name,
                                                   e.ausruestung_aktiv or e.ausruestungsprofile[0].name))
        e.konfig_aktiv = e.station_aktiv if _finde(e.konfigurationen, e.station_aktiv) else e.konfigurationen[0].name
        e.stationsprofile = []
    if not e.benutzer:
        ruf = grundrufzeichen(e.station.rufzeichen)
        e.benutzer = [Benutzer(ruf or STANDARD, ruf, "", e.station.klasse, e.station.dok)]
    if not e.konfigurationen:
        e.konfigurationen = [Konfiguration(STANDARD, e.benutzer[0].name, e.stationen[0].name,
                                           e.ausruestungsprofile[0].name)]
    if konfiguration(e) is None:
        e.konfig_aktiv = e.konfigurationen[0].name
    anwenden(e)


# --- aktive Konfiguration ----------------------------------------------------------------------------------
def anwenden(e) -> None:
    """Aktive Konfiguration in `e.station`, `e.logserver`, `e.contest`, `e.dienste.pskreporter` abbilden."""
    from hamtoolbox.dienste import konfiguration as kf
    from hamtoolbox.dienste.logserver import Zugaenge
    b, st, a = benutzer(e), station(e), ausruestung_profil(e)
    s = e.station
    if st is not None:
        s.rufzeichen, s.standort_text, s.locator, s.region = st.rufzeichen, st.standort_text, st.locator, st.region
        s.dok = st.dok or (b.dok if b else "")
        e.logserver = kf._fuellen(Zugaenge, st.logserver) if st.logserver else Zugaenge()
        e.contest = kf._fuellen(kf.ContestEinstellung, st.contest) if st.contest else kf.ContestEinstellung()
        e.dienste.pskreporter = st.pskreporter
        adif.LOGDATEI = st.logdatei
    s.klasse = engere_klasse(b.klasse if b else "A", st.klasse if st else "A")
    s.operator = b.rufzeichen if b else ""
    s.operator_name = b.person if b else ""
    if a is not None:
        s.anlage, s.antenne = a.anlage, a.antenne
        if a.sender:
            e.sitzung.sender = a.sender
    e.station_aktiv = st.name if st else ""
    e.ausruestung_aktiv = a.name if a else ""


def sichern(e) -> None:
    """Laufend geänderte Teile (Zugänge, Contest-Zähler, PSK Reporter) in die aktive Station zurückschreiben."""
    st = station(e)
    if st is None:
        return
    st.logserver, st.contest = copy.deepcopy(asdict(e.logserver)), copy.deepcopy(asdict(e.contest))
    st.pskreporter = bool(e.dienste.pskreporter)


def wechseln(e, name: str) -> None:
    if konfiguration(e, name) is None:
        raise KeyError(name)
    sichern(e)
    e.konfig_aktiv = name
    anwenden(e)


def uebernehmen(e, neu) -> None:
    """Bearbeitete Profile (Kopie aus dem Editor) übernehmen und die aktive Konfiguration anwenden."""
    e.benutzer, e.stationen = neu.benutzer, neu.stationen
    e.ausruestungsprofile, e.konfigurationen = neu.ausruestungsprofile, neu.konfigurationen
    e.konfig_aktiv = neu.konfig_aktiv
    if konfiguration(e) is None:
        e.konfig_aktiv = e.konfigurationen[0].name
    anwenden(e)


def neue_station(e, name: str, vorlage: Station | None = None) -> Station:
    if _finde(e.stationen, name):
        raise ValueError(f"Station “{name}” already exists")
    st = copy.deepcopy(vorlage) if vorlage else Station(name)
    st.name, st.logdatei = name, logdatei_fuer(name)
    st.contest = {}
    e.stationen.append(st)
    return st


def loeschen(e, art: str, name: str) -> None:
    """art: "benutzer", "station", "ausruestung", "konfiguration". Benutzte Bausteine bleiben."""
    liste = {"benutzer": e.benutzer, "station": e.stationen, "ausruestung": e.ausruestungsprofile,
             "konfiguration": e.konfigurationen}[art]
    if len(liste) <= 1:
        raise ValueError("The last entry remains")
    if art == "konfiguration":
        if name == e.konfig_aktiv:
            raise ValueError("The active configuration cannot be deleted – choose another one first")
    else:
        feld = {"benutzer": "benutzer", "station": "station", "ausruestung": "ausruestung"}[art]
        nutzer = [k.name for k in e.konfigurationen if getattr(k, feld) == name]
        if nutzer:
            raise ValueError(f"“{name}” is still used in the configurations {', '.join(nutzer)}")
    liste[:] = [p for p in liste if p.name != name]


def umbenennen(e, art: str, alt: str, neu: str) -> None:
    liste = {"benutzer": e.benutzer, "station": e.stationen, "ausruestung": e.ausruestungsprofile,
             "konfiguration": e.konfigurationen}[art]
    if _finde(liste, neu):
        raise ValueError(f"“{neu}” already exists")
    _finde(liste, alt).name = neu
    for k in e.konfigurationen:
        if art == "benutzer" and k.benutzer == alt:
            k.benutzer = neu
        if art == "station" and k.station == alt:
            k.station = neu
        if art == "ausruestung" and k.ausruestung == alt:
            k.ausruestung = neu
    if art == "konfiguration" and e.konfig_aktiv == alt:
        e.konfig_aktiv = neu


def beschreibung(e) -> str:
    """Kurzbeschreibung der aktiven Konfiguration (Fußleiste)."""
    k, b, st, a = konfiguration(e), benutzer(e), station(e), ausruestung_profil(e)
    ruf = st.rufzeichen if st else ""
    op = b.rufzeichen if b else ""
    teile = [f"{k.name if k else '–'}: {ruf or 'without callsign'}" + (f" (OP {op})" if op and op != ruf else "")]
    return " · ".join(teile)
