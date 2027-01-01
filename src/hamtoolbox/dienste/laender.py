"""DXCC-Gebiete zu Rufzeichen über die Länderdatei cty.dat (country-files.com, AD1C), aus dem Netz geladen und
30 Tage zwischengespeichert (Konfigurationsordner `cty.dat`). Ohne Netz oder wenn der Server ablehnt, gilt die
mitgelieferte Fassung (`data/cty.dat`, MIT, aus WSJT-X).

Aufbau je Gebiet: „Name: CQ: ITU: Kontinent: Breite: Länge: UTC-Versatz: Hauptpräfix:“, danach die Präfixe und
ganze Rufzeichen (=RUF), durch Komma getrennt, mit „;“ am Ende; Zusätze in (), [], <>, {}, ~~ werden entfernt.
Zuordnung: genaues Rufzeichen vor dem längsten passenden Präfix; bei Portabel-Kennungen (DL/PA3XYZ) zählt der
Präfix vor bzw. hinter dem Schrägstrich, nicht /P, /M, /QRP …
"""

from __future__ import annotations

import logging
import re
import time
import urllib.request
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from hamtoolbox import __version__
from hamtoolbox.dienste import pfade

log = logging.getLogger(__name__)

QUELLE = "https://www.country-files.com/cty/cty.dat"
DATEI = "cty.dat"
KENNUNG = f"hamtoolbox/{__version__}"       # „HAM-Operator-Toolbox“ lehnt der Server mit 403 ab (01.01.2027)
GUELTIG_S = 30 * 86400
_STAND = re.compile(r"VER(\d{8})")
_ZUSATZ = re.compile(r"\(.*?\)|\[.*?\]|<.*?>|\{.*?\}|~.*?~")
_PORTABEL = {"P", "M", "MM", "AM", "QRP", "A", "R", "B", "LH", "J"}


@dataclass(frozen=True)
class Gebiet:
    name: str
    praefix: str              # Hauptpräfix (z. B. DL, 3D2); mit „*“ für WAE-Gebiete
    kontinent: str
    cq: int
    itu: int
    breite: float = 0.0       # Mitte des Gebiets (cty.dat), Nord positiv
    laenge: float = 0.0       # Ost positiv (cty.dat führt West positiv)


class Laender:
    def __init__(self, text: str = ""):
        self.praefixe: dict[str, Gebiet] = {}
        self.rufzeichen: dict[str, Gebiet] = {}
        self.gebiete: list[Gebiet] = []
        if text:
            self._lesen(text)

    def _lesen(self, text: str) -> None:
        for block in text.split(";"):
            if ":" not in block:
                continue
            teile = block.split(":")
            if len(teile) < 9:
                continue
            try:
                lage = float(teile[4]), -float(teile[5])
            except ValueError:
                lage = 0.0, 0.0
            g = Gebiet(teile[0].strip(), teile[7].strip(), teile[3].strip(), int(teile[1]), int(teile[2]), *lage)
            self.gebiete.append(g)
            for eintrag in ":".join(teile[8:]).replace("\n", "").split(","):
                e = _ZUSATZ.sub("", eintrag).strip().upper()
                if not e:
                    continue
                if e.startswith("="):
                    self.rufzeichen[e[1:]] = g
                else:
                    self.praefixe[e] = g

    def gebiet(self, ruf: str) -> Gebiet | None:
        r = ruf.strip().upper().strip("<>")
        if not r:
            return None
        if r in self.rufzeichen:
            return self.rufzeichen[r]
        teile = [t for t in r.split("/") if t]
        if len(teile) > 1:
            teile = [t for t in teile if t not in _PORTABEL and not t.isdigit()] or teile
            # kürzerer Teil ist meist der Präfix (DL/PA3XYZ, PA3XYZ/DL)
            r = min(teile, key=len) if len(teile) > 1 and len(min(teile, key=len)) <= 4 else teile[0]
            if r in self.rufzeichen:
                return self.rufzeichen[r]
        for n in range(len(r), 0, -1):
            g = self.praefixe.get(r[:n])
            if g:
                return g
        return None


def stand(text: str) -> str:
    """Ausgabedatum der Länderdatei (Eintrag VERjjjjmmtt), ohne Angabe leer."""
    m = _STAND.search(text)
    return m.group(1) if m else ""


def mitgeliefert() -> str:
    try:
        return resources.files("hamtoolbox.data").joinpath(DATEI).read_text(encoding="latin-1")
    except (OSError, ModuleNotFoundError) as exc:
        log.warning("Bundled country file missing: %s", exc)
        return ""


def laden(netz: bool = True, quelle: str = QUELLE, zeitlimit_s: float = 15.0) -> Laender:
    datei: Path = pfade.config_dir() / DATEI
    text = ""
    if datei.exists():
        text = datei.read_text(encoding="latin-1")
        if time.time() - datei.stat().st_mtime < GUELTIG_S:
            return Laender(text)
    if netz:
        try:
            anfrage = urllib.request.Request(quelle, headers={"User-Agent": KENNUNG})
            with urllib.request.urlopen(anfrage, timeout=zeitlimit_s) as a:
                neu = a.read().decode("latin-1")
            if neu.count(";") > 300:
                datei.write_text(neu, encoding="latin-1")
                return Laender(neu)
        except Exception as exc:  # Netz: Zwischenspeicher oder mitgelieferte Fassung
            log.warning("Country file could not be loaded: %s", exc)
    vorlage = mitgeliefert()
    return Laender(text if text and stand(text) >= stand(vorlage) else vorlage)
