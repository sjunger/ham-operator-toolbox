"""Übernahme der Ordner und Logdateien vom früheren Namen HAM Operator Toolbox (bis 0.18)."""

import sys
from pathlib import Path

import pytest

from hamtoolbox import ALTER_NAME, APP_KENNUNG, APP_NAME
from hamtoolbox.dienste import pfade


@pytest.fixture
def eigenes_heim(tmp_path, monkeypatch):
    monkeypatch.delenv(pfade.UMGEBUNG, raising=False)
    for v in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


def _alt_anlegen(alt_config: Path) -> None:
    alt_config.mkdir(parents=True)
    (alt_config / "hamtoolbox_log.adi").write_text("<EOR>", encoding="utf-8")
    (alt_config / "hamtoolbox_log_Club.adi").write_text("<EOR>", encoding="utf-8")
    (alt_config / "einstellungen.toml").write_text('logdatei = "hamtoolbox_log_Club.adi"\n', encoding="utf-8")


@pytest.mark.parametrize("plattform", ["darwin", "linux", "win32"])
def test_alte_ordner_werden_uebernommen(eigenes_heim, monkeypatch, plattform):
    monkeypatch.setattr(sys, "platform", plattform)
    if plattform == "win32":
        monkeypatch.setenv("APPDATA", str(eigenes_heim / "Roaming"))
        monkeypatch.setenv("LOCALAPPDATA", str(eigenes_heim / "Local"))
    alt = pfade._wurzeln(ALTER_NAME, ALTER_NAME.lower())
    _alt_anlegen(alt[0])
    (alt[-1] / "Aufnahmen").mkdir(parents=True)           # Dokumente/HAM Operator Toolbox
    umzuege = pfade.alte_ordner_uebernehmen()
    assert len(umzuege) == 2 and not alt[0].exists()
    neu = pfade.config_dir()
    assert neu == pfade._wurzeln(APP_NAME, "ham-operator-toolbox")[0]
    assert sorted(p.name for p in neu.glob("*.adi")) == ["hamtoolbox_log.adi", "hamtoolbox_log_Club.adi"]
    assert "hamtoolbox_log_Club.adi" in (neu / "einstellungen.toml").read_text(encoding="utf-8")
    assert (eigenes_heim / "Documents" / APP_NAME / "Aufnahmen").is_dir()
    assert pfade.alte_ordner_uebernehmen() == []           # zweiter Start: nichts mehr zu tun


def test_vorhandener_neuer_ordner_bleibt(eigenes_heim, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    alt = pfade._wurzeln(ALTER_NAME, ALTER_NAME.lower())[0]
    _alt_anlegen(alt)
    neu = pfade.config_dir()                                # neuer Ordner gibt es schon
    assert pfade.alte_ordner_uebernehmen() == []
    assert alt.exists() and not any(neu.iterdir())


def test_eigenes_basisverzeichnis_ohne_uebernahme(tmp_path, monkeypatch):
    monkeypatch.setenv(pfade.UMGEBUNG, str(tmp_path / "home"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    _alt_anlegen(pfade._wurzeln(ALTER_NAME, ALTER_NAME.lower())[0])
    assert pfade.alte_ordner_uebernehmen() == []


def test_freedata_alte_lesebestaetigung():
    import json

    from hamtoolbox.modi.freedata.station import Nachricht
    alt = json.dumps({"id": "a", "origin": "DO6SJR-0", "destination": "DL0TST-0", "body": "x",
                      "hamtoolbox": 1}).encode()
    assert Nachricht.aus_payload(alt).hamtoolbox
    assert json.loads(Nachricht.neu("DO6SJR", "DL0TST", "x").payload())["hamtoolbox"] == 1


def test_kennung_ohne_leerzeichen():
    assert " " not in APP_KENNUNG
