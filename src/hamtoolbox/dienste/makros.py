"""Makros (Textbausteine) je Reiter: Vorgaben im Programm, eigene Fassung in <Konfigurationsordner>/makros.toml.

Platzhalter: %M eigenes Rufzeichen, %H Gegenstation, %R Rapport, %G Locator; JTTY zusätzlich %E Austausch und
%Q Warteschlange. Gespeichert wird nur, was der Nutzer im Makro-Dialog ändert.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from hamtoolbox.dienste import pfade

DATEINAME = "makros.toml"
ANZAHL = 8

VORGABEN: dict[str, list[tuple[str, str]]] = {
    "klartext": [
        ("CQ", "CQ CQ CQ de %M %M %M\nCQ CQ CQ de %M %M %M pse k\n"),
        ("Antwort", "%H %H de %M %M %M pse k\n"),
        ("Rapport", "%H de %M\nur %R %R\nbtu %H de %M k\n"),
        ("Locator", "%H de %M\nLoc %G %G\nbtu %H de %M k\n"),
        ("Danke", "%H de %M\nTNX fer QSO, 73\n%H de %M sk\n"),
        ("AGN?", "%H de %M AGN? AGN? k\n"),
        ("TU", "%H TU 73 de %M sk\n"),
        ("Ruf", "%M"),
    ],
    "hell": [
        ("CQ", "CQ CQ CQ DE %M %M %M PSE K"),
        ("Antwort", "%H DE %M %M K"),
        ("Rapport", "%H DE %M UR %R %R BTU %H DE %M K"),
        ("Locator", "%H DE %M LOC %G %G BTU K"),
        ("73", "%H TU 73 DE %M SK"),
        ("AGN?", "%H DE %M AGN? K"),
        ("Contest", "CQ HELL TEST DE %M %M"),
        ("Ruf", "%M"),
    ],
    "jtty": [(v, v) for v in ("CQ %M CQ", "%H %E", "%H TU CQ %M CQ", "%M", "%H", "TU NOW %Q %E", "%H AGN?", "%E")],
}

PLATZHALTER = {
    "klartext": "%M eigenes Rufzeichen · %H Gegenstation · %R Rapport · %G Locator",
    "hell": "%M eigenes Rufzeichen · %H Gegenstation · %R Rapport · %G Locator",
    "jtty": "%M eigenes Rufzeichen · %H Gegenstation · %E Austausch · %Q Warteschlange · %G Locator (4)",
}


def datei() -> Path:
    return pfade.config_dir() / DATEINAME


def _toml_text(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def lade(gruppe: str, pfad: Path | None = None) -> list[tuple[str, str]]:
    """Makros einer Gruppe (immer ANZAHL Einträge; fehlende aus den Vorgaben)."""
    vorgabe = list(VORGABEN[gruppe])
    p = pfad or datei()
    try:
        daten = tomllib.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, tomllib.TOMLDecodeError):
        daten = {}
    eigene = daten.get(gruppe, [])
    ergebnis = []
    for i in range(ANZAHL):
        e = eigene[i] if i < len(eigene) and isinstance(eigene[i], dict) else None
        if e and isinstance(e.get("text"), str):
            ergebnis.append((str(e.get("name", "")) or f"F{i + 1}", e["text"]))
        else:
            ergebnis.append(vorgabe[i] if i < len(vorgabe) else (f"F{i + 1}", ""))
    return ergebnis


def speichere(gruppe: str, makros: list[tuple[str, str]], pfad: Path | None = None) -> None:
    """Eine Gruppe speichern; andere Gruppen in der Datei bleiben erhalten."""
    p = pfad or datei()
    try:
        daten = tomllib.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, tomllib.TOMLDecodeError):
        daten = {}
    daten[gruppe] = [{"name": n, "text": t} for n, t in makros]
    zeilen = ["# Makros von HAM Operator Toolbox (Makro-Dialog in den Reitern). Platzhalter siehe Dialog.", ""]
    for g, liste in daten.items():
        for m in liste:
            zeilen += [f"[[{g}]]", f"name = {_toml_text(str(m.get('name', '')))}",
                       f"text = {_toml_text(str(m.get('text', '')))}", ""]
    p.write_text("\n".join(zeilen), encoding="utf-8")
