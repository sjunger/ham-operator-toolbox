"""Benutzerverzeichnisse für Konfiguration, Cache und Logs je Betriebssystem (nach SatSDR)."""

from __future__ import annotations

import logging
import os
import re
import shutil
import sys
from pathlib import Path

from hamtoolbox import ALTER_NAME, APP_KURZ, APP_NAME

log = logging.getLogger(__name__)

#: Erlaubt Tests und Mehrfachinstallationen ein eigenes Basisverzeichnis.
UMGEBUNG = "HAMTOOLBOX_HOME"


def _basis(art: str) -> Path:
    override = os.environ.get(UMGEBUNG)
    if override:
        return Path(override) / art
    home = Path.home()
    if sys.platform == "darwin":
        if art == "cache":
            return home / "Library" / "Caches" / APP_NAME
        if art == "logs":
            return home / "Library" / "Logs" / APP_NAME
        return home / "Library" / "Application Support" / APP_NAME
    if sys.platform == "win32":
        root = os.environ.get("APPDATA" if art == "config" else "LOCALAPPDATA")
        base = Path(root) if root else home / "AppData" / "Roaming"
        return base / APP_NAME / ("" if art == "config" else art)
    xdg = {
        "config": ("XDG_CONFIG_HOME", home / ".config"),
        "cache": ("XDG_CACHE_HOME", home / ".cache"),
        "logs": ("XDG_STATE_HOME", home / ".local" / "state"),
        "data": ("XDG_DATA_HOME", home / ".local" / "share"),
    }[art]
    return Path(os.environ.get(xdg[0], xdg[1])) / APP_KURZ


def _anlegen(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_dir() -> Path:
    return _anlegen(_basis("config"))


def log_dir() -> Path:
    return _anlegen(_basis("logs"))


def aufnahmen_dir() -> Path:
    """Sichtbarer Ordner für I/Q-Aufnahmen."""
    override = os.environ.get(UMGEBUNG)
    if override:
        return _anlegen(Path(override) / "aufnahmen")
    return _anlegen(Path.home() / "Documents" / APP_NAME / "Aufnahmen")


# --- Übernahme vom früheren Namen ----------------------------------------------------------------------------
def _wurzeln(name: str, kurz: str) -> list[Path]:
    """Alle Ordner, die das Programm unter diesem Namen anlegt (je Betriebssystem), in fester Reihenfolge."""
    home = Path.home()
    if sys.platform == "darwin":
        lib = home / "Library"
        return [lib / "Application Support" / name, lib / "Caches" / name, lib / "Logs" / name,
                home / "Documents" / name]
    if sys.platform == "win32":
        roaming = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
        lokal = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Roaming")
        return list(dict.fromkeys([roaming / name, lokal / name, home / "Documents" / name]))
    xdg = [os.environ.get("XDG_CONFIG_HOME") or home / ".config",
           os.environ.get("XDG_CACHE_HOME") or home / ".cache",
           os.environ.get("XDG_STATE_HOME") or home / ".local" / "state",
           os.environ.get("XDG_DATA_HOME") or home / ".local" / "share"]
    return [Path(b) / kurz for b in xdg] + [home / "Documents" / name]


def alte_ordner_uebernehmen() -> list[tuple[Path, Path]]:
    """Beim Start vor allem anderen: Ordner des früheren Namens (HAM Operator Toolbox) auf den neuen Namen umziehen, solange es
    den neuen Ordner noch nicht gibt; danach die Logdateien `hamtoolbox_log*.adi` umbenennen und in den Einstellungen
    nachziehen. Mit eigenem Basisverzeichnis (HAMTOOLBOX_HOME) geschieht nichts. Gibt die Umzüge zurück."""
    if os.environ.get(UMGEBUNG):
        return []
    umzuege = []
    for alt, neu in zip(_wurzeln(ALTER_NAME, ALTER_NAME.lower()), _wurzeln(APP_NAME, APP_KURZ)):
        if not alt.is_dir() or neu.exists():
            continue
        try:
            neu.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(alt), str(neu))
            umzuege.append((alt, neu))
        except OSError as e:
            log.warning("Ordner %s nicht übernommen: %s", alt, e)
    if umzuege:
        _logdateien_umbenennen(_basis("config"))
    return umzuege


def _logdateien_umbenennen(ordner: Path) -> None:
    if not ordner.is_dir():
        return
    for datei in ordner.glob("hamtoolbox_log*.adi"):
        ziel = datei.with_name("hamtoolbox_log" + datei.name[len("hamtoolbox_log"):])
        if not ziel.exists():
            datei.rename(ziel)
    einstellungen = ordner / "einstellungen.toml"
    if einstellungen.is_file():
        text = einstellungen.read_text(encoding="utf-8")
        neu = re.sub(r'"hamtoolbox_log', '"hamtoolbox_log', text)
        if neu != text:
            einstellungen.write_text(neu, encoding="utf-8")
