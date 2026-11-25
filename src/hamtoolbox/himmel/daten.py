"""Himmelsdaten (Meteorströme, Länderumrisse mit DXCC-Präfix, Sternbilder) von der Microsite laden und
zwischenspeichern.

Quelle ist der Seitenquelltext von meteor-scatter.j-lab.io (Tabellen SHOWERS, WORLD, CONSTELLATIONS). Der
Zwischenspeicher liegt im Konfigurationsordner (`himmelsdaten.json`) und wird nach 30 Tagen erneuert; ohne Netz
gilt der Zwischenspeicher, ohne beides die eingebaute Stromliste (ohne Länder und Sternbilder).
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from hamtoolbox.dienste import pfade
from hamtoolbox.himmel.meteor import Strom

log = logging.getLogger(__name__)

QUELLE = "https://meteor-scatter.j-lab.io/"
DATEI = "himmelsdaten.json"
GUELTIG_S = 30 * 86400

#: eingebaute Stromliste (Stand der Microsite, IMO-Kalender genähert)
EINGEBAUT = [
    {"code": "QUA", "name": "Quadrantiden", "peak": [1, 3.6], "ra": 230, "dec": 49, "dra": 0.8, "ddec": -0.3,
     "zhr": 110, "rise": 1.0, "fall": 1.0, "col": "#b48cff"},
    {"code": "LYR", "name": "Lyriden", "peak": [4, 22.5], "ra": 271, "dec": 34, "dra": 1.1, "ddec": 0, "zhr": 18,
     "rise": 2, "fall": 2, "col": "#7df0c8"},
    {"code": "ETA", "name": "η-Aquariiden", "peak": [5, 5.5], "ra": 338, "dec": -1, "dra": 0.9, "ddec": 0.4,
     "zhr": 50, "rise": 5, "fall": 6, "col": "#59c9f2"},
    {"code": "ARI", "name": "Arietiden (Tagstrom)", "peak": [6, 7.0], "ra": 44, "dec": 24, "dra": 0.7, "ddec": 0.3,
     "zhr": 30, "rise": 8, "fall": 8, "col": "#ffd98a", "day": True},
    {"code": "CAP", "name": "α-Capricorniden", "peak": [7, 30.0], "ra": 307, "dec": -10, "dra": 0.9, "ddec": 0.3,
     "zhr": 5, "rise": 9, "fall": 9, "col": "#f2a2d0"},
    {"code": "SDA", "name": "S-δ-Aquariiden", "peak": [7, 30.0], "ra": 340, "dec": -16, "dra": 0.95, "ddec": 0.4,
     "zhr": 25, "rise": 8, "fall": 10, "col": "#8fd3ff"},
    {"code": "PER", "name": "Perseiden", "peak": [8, 12.8], "ra": 48, "dec": 58, "dra": 1.35, "ddec": 0.12,
     "zhr": 100, "rise": 6, "fall": 3, "col": "#6ee7ff"},
    {"code": "ORI", "name": "Orioniden", "peak": [10, 21.5], "ra": 95, "dec": 16, "dra": 0.7, "ddec": 0.1, "zhr": 20,
     "rise": 6, "fall": 6, "col": "#ffb27a"},
    {"code": "TAU", "name": "Tauriden (N+S)", "peak": [11, 8.0], "ra": 55, "dec": 16, "dra": 0.8, "ddec": 0.2,
     "zhr": 7, "rise": 14, "fall": 14, "col": "#e8c07a"},
    {"code": "LEO", "name": "Leoniden", "peak": [11, 17.5], "ra": 152, "dec": 22, "dra": 0.7, "ddec": -0.4,
     "zhr": 15, "rise": 2.5, "fall": 2.5, "col": "#a2f27f"},
    {"code": "GEM", "name": "Geminiden", "peak": [12, 14.2], "ra": 112, "dec": 33, "dra": 1.0, "ddec": -0.1,
     "zhr": 150, "rise": 4, "fall": 1.6, "col": "#ffd166"},
    {"code": "URS", "name": "Ursiden", "peak": [12, 22.7], "ra": 217, "dec": 76, "dra": 0, "ddec": 0, "zhr": 10,
     "rise": 1.5, "fall": 1.5, "col": "#c9b8ff"},
]


@dataclass
class Himmelsdaten:
    stroeme: list[Strom]
    welt: list = field(default_factory=list)            # [Name, Präfix, Ringe[[ [lon, lat], … ]]]
    sternbilder: list = field(default_factory=list)     # {n, s: [[ra, dec, mag]], l: [[i, j]]}
    stand: float = 0.0                                  # Unix-Zeit des Ladens
    herkunft: str = "eingebaut"                         # "netz", "zwischenspeicher", "eingebaut"


def _js_zu_json(literal: str) -> object:
    """JavaScript-Literal (Arrays/Objekte mit unquotierten Schlüsseln, true/false) → Python."""
    t = re.sub(r"([{,]\s*)([A-Za-z_]\w*)\s*:", r'\1"\2":', literal)
    t = re.sub(r",\s*([\]}])", r"\1", t)                 # Komma vor schließender Klammer
    return json.loads(t)


def _tabelle(quelltext: str, name: str) -> object:
    m = re.search(r"const\s+%s\s*=\s*" % name, quelltext)
    if not m:
        raise ValueError(f"Tabelle {name} nicht gefunden")
    i = m.end()
    oeffnen = quelltext[i]
    schliessen = {"[": "]", "{": "}"}[oeffnen]
    tiefe, j, in_text = 0, i, False
    while j < len(quelltext):
        c = quelltext[j]
        if c == '"' and quelltext[j - 1] != "\\":
            in_text = not in_text
        elif not in_text:
            if c == oeffnen:
                tiefe += 1
            elif c == schliessen:
                tiefe -= 1
                if tiefe == 0:
                    return _js_zu_json(quelltext[i:j + 1])
        j += 1
    raise ValueError(f"Tabelle {name} nicht abgeschlossen")


def aus_quelltext(html: str) -> dict:
    return {"stroeme": _tabelle(html, "SHOWERS"), "welt": _tabelle(html, "WORLD"),
            "sternbilder": _tabelle(html, "CONSTELLATIONS")}


def _datei() -> Path:
    return pfade.config_dir() / DATEI


def _baue(roh: dict, stand: float, herkunft: str) -> Himmelsdaten:
    return Himmelsdaten([Strom.aus_dict(d) for d in roh["stroeme"]], roh.get("welt", []), roh.get("sternbilder", []),
                        stand, herkunft)


def laden(netz: bool = True, quelle: str = QUELLE, zeitlimit_s: float = 10.0) -> Himmelsdaten:
    """Zwischenspeicher, wenn jünger als 30 Tage; sonst aus dem Netz (und speichern); sonst Zwischenspeicher
    beliebigen Alters; sonst eingebaut."""
    datei = _datei()
    alt: Himmelsdaten | None = None
    if datei.exists():
        try:
            j = json.loads(datei.read_text(encoding="utf-8"))
            alt = _baue(j, float(j.get("stand", 0)), "zwischenspeicher")
            if time.time() - alt.stand < GUELTIG_S:
                return alt
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("Himmelsdaten: Zwischenspeicher unlesbar")
    if netz:
        try:
            anfrage = urllib.request.Request(quelle, headers={"User-Agent": "HAM Operator Toolbox"})
            with urllib.request.urlopen(anfrage, timeout=zeitlimit_s) as antwort:
                html = antwort.read().decode("utf-8", "replace")
            roh = aus_quelltext(html)
            roh["stand"] = time.time()
            roh["quelle"] = quelle
            datei.write_text(json.dumps(roh, ensure_ascii=False), encoding="utf-8")
            return _baue(roh, roh["stand"], "netz")
        except Exception as exc:  # Netz, Format: Zwischenspeicher oder eingebaut
            log.warning("Himmelsdaten: Laden von %s fehlgeschlagen: %s", quelle, exc)
    if alt is not None:
        return alt
    return _baue({"stroeme": EINGEBAUT}, 0.0, "eingebaut")
