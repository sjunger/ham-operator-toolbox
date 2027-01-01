"""Benutzerverzeichnisse für Konfiguration, Cache und Logs je Betriebssystem (nach SatSDR)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from hamtoolbox import APP_KURZ, APP_NAME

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


def cache_dir() -> Path:
    return _anlegen(_basis("cache"))


def log_dir() -> Path:
    return _anlegen(_basis("logs"))


def aufnahmen_dir() -> Path:
    """Sichtbarer Ordner für I/Q-Aufnahmen."""
    override = os.environ.get(UMGEBUNG)
    if override:
        return _anlegen(Path(override) / "aufnahmen")
    return _anlegen(Path.home() / "Documents" / APP_NAME / "Aufnahmen")

