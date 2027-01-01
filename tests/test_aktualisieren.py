"""Update aus der App: Versionsvergleich, Prüfung des Downloads, Entpacken, Austausch mit Rückweg – ohne Netz."""

import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import threading
import zipfile

import pytest

from hamtoolbox.dienste import aktualisieren as a

OS = ("linux", "x86_64")


@pytest.fixture(autouse=True)
def _ohne_schluessel(monkeypatch):
    """Diese Tests laufen ohne Projektschlüssel; die Unterschrift prüft test_signatur.py."""
    monkeypatch.setattr(a.signatur, "projektschluessel", lambda: [])


def _release(tag, text="### Added\n- x", os_arch=OS, **extra):
    v = tag.removeprefix("v")
    name = f"HAM-Operator-Toolbox-{v}-{os_arch[0]}-{os_arch[1]}.zip"
    return {"tag_name": tag, "draft": False, "body": "**Download:** …\n\n" + text,
            "assets": [{"name": name, "size": 5, "digest": "sha256:" + "a" * 64,
                        "browser_download_url": f"{a.DOWNLOAD_PRAEFIX}{tag}/{name}"}]} | extra


def test_reihenfolge_der_versionen():
    folge = ["0.18.0", "0.19.0-alpha.2", "v0.19.0-beta.4", "0.19.0-beta.10", "0.19.0-rc.1", "0.19.0", "0.19.1", "1.0.0"]
    schluessel = [a.version_schluessel(v) for v in folge]
    assert schluessel == sorted(schluessel) and len(set(schluessel)) == len(folge)
    assert a.version_schluessel("nightly") is None


def test_neueste_version_mit_allen_aenderungen():
    rel = [_release("v0.19.0-beta.5", "### Fixed\n- fuenf"), _release("v0.19.0-beta.10", "### Added\n- zehn"),
           _release("v0.19.0-beta.4", "### Added\n- vier"), _release("v0.20.0", draft=True), _release("quatsch")]
    neu = a.auswerten(rel, "0.19.0-beta.4", OS)
    assert neu.version == "0.19.0-beta.10" and neu.datei.sha256 == "a" * 64
    assert neu.aenderungen.index("zehn") < neu.aenderungen.index("fuenf")
    assert "vier" not in neu.aenderungen and "Download" not in neu.aenderungen
    assert a.auswerten(rel, "0.19.0-beta.10", OS) is None


def test_fertige_version_bekommt_keine_vorabversion():
    assert a.auswerten([_release("v0.20.0-beta.1")], "0.19.0", OS) is None
    assert a.auswerten([_release("v0.20.0")], "0.19.0", OS).version == "0.20.0"


@pytest.mark.parametrize("aenderung", [{"digest": None}, {"digest": "md5:1"}, {"name": "anders.zip"},
                                       {"browser_download_url": "https://example.org/x.zip"}])
def test_ohne_pruefsumme_oder_mit_fremder_adresse_kein_download(aenderung):
    r = _release("v0.20.0")
    r["assets"][0] |= aenderung
    assert a.auswerten([r], "0.19.0", OS).datei is None


def _antwort(monkeypatch, inhalt):
    monkeypatch.setattr(a, "_oeffnen", lambda url: io.BytesIO(inhalt))


def test_download_wird_geprueft(tmp_path, monkeypatch):
    inhalt = os.urandom(600_000)
    d = a.Datei("x.zip", "u", len(inhalt), hashlib.sha256(inhalt).hexdigest())
    _antwort(monkeypatch, inhalt)
    anteile = []
    a.laden(d, tmp_path / "x", anteile.append, threading.Event())
    assert (tmp_path / "x").read_bytes() == inhalt and anteile[-1] == 1.0
    for falsch in (inhalt[:-1], inhalt + b"x", b"y" + inhalt[1:]):
        _antwort(monkeypatch, falsch)
        with pytest.raises(a.UpdateFehler):
            a.laden(d, tmp_path / "x", anteile.append, threading.Event())
        assert not (tmp_path / "x").exists()
    halt = threading.Event()
    halt.set()
    with pytest.raises(a.Abgebrochen):
        a.laden(d, tmp_path / "x", anteile.append, halt)


@pytest.mark.parametrize("name", ["../boese", "/boese", "P/../../boese", "C:/boese", "P\\..\\boese"])
def test_zip_darf_nicht_ausbrechen(tmp_path, name):
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr(name, "x")
    with pytest.raises(a.UpdateFehler):
        a.entpacken(tmp_path / "x.zip", tmp_path / "ziel")


def _link(name, ziel):
    i = zipfile.ZipInfo(name)
    i.create_system = 3
    i.external_attr = (stat.S_IFLNK | 0o777) << 16
    return i, ziel


@pytest.mark.skipif(os.name != "posix", reason="Links und Rechte")
def test_entpacken_wie_unter_linux(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    (tmp_path / "prog").write_text("#!/bin/sh\n")
    (tmp_path / "prog").chmod(0o755)
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.write(tmp_path / "prog", "P/HAM Operator Toolbox")
        z.writestr("P/_internal/lib.so.1", "lib")
        z.writestr(*_link("P/_internal/lib.so", "lib.so.1"))
    a.entpacken(tmp_path / "x.zip", tmp_path / "ziel")
    assert os.access(tmp_path / "ziel" / "HAM Operator Toolbox", os.X_OK)
    assert os.readlink(tmp_path / "ziel" / "_internal" / "lib.so") == "lib.so.1"
    with zipfile.ZipFile(tmp_path / "y.zip", "w") as z:
        z.writestr(*_link("P/raus", "../../geheim"))
    with pytest.raises(a.UpdateFehler):
        a.entpacken(tmp_path / "y.zip", tmp_path / "ziel2")


def _alt_und_neu(tmp_path):
    ordner = tmp_path / "Programm"
    arbeit = ordner / a.ARBEITSORDNER
    for wurzel, stand in ((ordner, "alt"), (arbeit / "new", "neu")):
        (wurzel / "_internal").mkdir(parents=True)
        (wurzel / "_internal" / "teil").write_text(stand)
        (wurzel / "README.txt").write_text(f"HAM Operator Toolbox {stand}")
    (ordner / "_internal" / "nur-alt").write_text("x")
    (arbeit / "new" / "Zusatz.txt").write_text("neu")
    (ordner / "meine Notizen.txt").write_text("bleibt")
    return ordner, arbeit, {n: n for n in ("README.txt", "Zusatz.txt", "_internal")}


def test_austausch_laesst_fremde_dateien_in_ruhe(tmp_path):
    ordner, arbeit, namen = _alt_und_neu(tmp_path)
    a.tauschen(ordner, arbeit, namen, 0)
    assert (ordner / "_internal" / "teil").read_text() == "neu"
    assert not (ordner / "_internal" / "nur-alt").exists()
    assert (ordner / "meine Notizen.txt").read_text() == "bleibt" and (ordner / "Zusatz.txt").exists()


@pytest.mark.parametrize("scheitert_bei", range(1, 6))
def test_fehler_beim_austausch_stellt_alles_wieder_her(tmp_path, monkeypatch, scheitert_bei):
    ordner, arbeit, namen = _alt_und_neu(tmp_path)
    echt, n = a._verschieben, [0]

    def verschieben(von, nach, geduld):
        n[0] += 1
        if n[0] == scheitert_bei:
            raise PermissionError("gesperrt")
        echt(von, nach, geduld)
    monkeypatch.setattr(a, "_verschieben", verschieben)
    with pytest.raises(PermissionError):
        a.tauschen(ordner, arbeit, namen, 0)
    assert sorted(p.name for p in ordner.iterdir()) == ["README.txt", "_internal", a.ARBEITSORDNER, "meine Notizen.txt"]
    assert (ordner / "_internal" / "teil").read_text() == "alt" and (ordner / "_internal" / "nur-alt").exists()
    assert not any((arbeit / "old").iterdir())


@pytest.mark.parametrize("klappt", [True, False])
def test_einsetzen_meldet_ergebnis_und_startet_neu(tmp_path, monkeypatch, klappt):
    ordner, arbeit, _n = _alt_und_neu(tmp_path)
    if sys.platform == "darwin":                     # dort wird sonst nur das .app-Bündel getauscht; Windows bleibt echt
        monkeypatch.setattr(sys, "platform", "linux")
    gestartet = []
    monkeypatch.setattr(a, "_loesen", gestartet.append)
    if not klappt:
        monkeypatch.setattr(a, "tauschen", lambda *x: (_ for _ in ()).throw(PermissionError("gesperrt")))
    fertig = subprocess.Popen([sys.executable, "-c", ""])
    fertig.wait()
    plan = arbeit / "plan.json"
    plan.write_text(json.dumps({"pid": fertig.pid, "ordner": str(ordner), "programm": str(ordner / "P"),
                                "arbeit": str(arbeit), "version": "2.0.0", "vorher": "1.0.0"}))
    assert a.einsetzen(str(plan), 0, 5) == (0 if klappt else 1)
    assert gestartet == [[str(ordner / "P")]]
    erg = a.ergebnis()
    assert erg["ok"] is klappt and erg["version"] == "2.0.0" and a.ergebnis() is None
    a.aufraeumen(a.Ort(ordner, ordner / "P", arbeit), 1)
    assert not arbeit.exists()


@pytest.mark.parametrize("paketordner", [True, False])
def test_mac_tauscht_handbuch_und_readme_nur_im_paketordner(tmp_path, monkeypatch, paketordner):
    monkeypatch.setattr(sys, "platform", "darwin")
    neu, ordner = tmp_path / "new", tmp_path / "da"
    for w in (neu, ordner):
        (w / "licences").mkdir(parents=True)
        for n in ("README.txt", "Change.txt", "LICENCE.txt", "Manual.pdf"):
            (w / n).write_text("HAM Operator Toolbox")
    (neu / "HAM Operator Toolbox.app").mkdir()
    if not paketordner:                              # z. B. „Programme“ oder ein Ordner mit fremder README.txt
        (ordner / "README.txt").write_text("Etwas anderes")
    namen = a._namen(ordner, ordner / "Meine Toolbox.app", neu)
    assert namen.pop("HAM Operator Toolbox.app") == "Meine Toolbox.app"
    assert sorted(namen) == (["Change.txt", "LICENCE.txt", "Manual.pdf", "README.txt", "licences"] if paketordner else [])


def test_laufendes_programm_wird_nicht_ausgetauscht(tmp_path, monkeypatch):
    ordner, arbeit, _n = _alt_und_neu(tmp_path)
    monkeypatch.setattr(a, "_loesen", lambda b: None)
    plan = arbeit / "plan.json"
    plan.write_text(json.dumps({"pid": os.getpid(), "ordner": str(ordner), "programm": str(ordner / "P"),
                                "arbeit": str(arbeit), "version": "2.0.0", "vorher": "1.0.0"}))
    assert a.einsetzen(str(plan), 0, 0.3) == 1
    assert (ordner / "_internal" / "teil").read_text() == "alt"


def test_aufraeumen_behaelt_alte_dateien_nach_misslungenem_rueckweg(tmp_path):
    ordner, arbeit, _n = _alt_und_neu(tmp_path)
    (arbeit / "old").mkdir()
    (arbeit / "old" / "_internal").mkdir()
    a.aufraeumen(a.Ort(ordner, ordner / "P", arbeit), 1)
    assert (arbeit / "old" / "_internal").exists()


def test_quelltext_und_fremde_ordner_werden_nicht_angefasst(tmp_path, monkeypatch):
    assert a.ort() is None and "git" in a.hindernis(None)
    monkeypatch.setattr(sys, "platform", "linux")
    o = a.ort(str(tmp_path / "HAM Operator Toolbox"))
    assert "unpacked ZIP" in a.hindernis(o)
    (tmp_path / "_internal").mkdir()
    (tmp_path / "README.txt").write_text("HAM Operator Toolbox 1.0.0\n")
    assert a.hindernis(o) is None


def test_probelauf_verlangt_die_erwartete_version(tmp_path, monkeypatch):
    def lauf(text):
        def run(befehl, **k):
            open(befehl[2], "w", encoding="utf-8").write(text)
        monkeypatch.setattr(a.subprocess, "run", run)
    lauf("HAM Operator Toolbox 2.0.0 – check\n  OK    libftxc                    x\n")
    a.probelauf(tmp_path / "new", "2.0.0")
    with pytest.raises(a.UpdateFehler, match="expected version"):
        a.probelauf(tmp_path / "new", "2.0.1")
    from hamtoolbox import pruefung
    monkeypatch.setattr(pruefung, "bericht", lambda: [("ffmpeg", False, "")])
    lauf("HAM Operator Toolbox 2.0.0 – check\n  FAIL  gibtsnicht                 x\n")
    with pytest.raises(a.UpdateFehler, match="gibtsnicht"):
        a.probelauf(tmp_path / "new", "2.0.0")


def test_fenster_und_knopf(monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.dienste.konfiguration import Einstellungen
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    from hamtoolbox.ui.update_dialog import UpdateDialog
    w = Hauptfenster(Einstellungen(), ntp_pruefen=False)
    neu = a.auswerten([_release("v99.0.0")], "0.19.0", OS)
    w._update_gesucht("suche", OSError("weg"))
    assert w._update_knopf.isHidden() and w.e.dienste.update_geprueft == 0
    w._update_gesucht("suche", neu)
    assert not w._update_knopf.isHidden() and "99.0.0" in w._update_knopf.text()

    geholt = []
    monkeypatch.setattr(w._update_holer, "starten", lambda art, fn: geholt.append(art))
    w._update_suchen()                                       # eben erst gesucht
    w.e.dienste.update_geprueft = 0
    w.e.dienste.updates = False
    w._update_suchen()                                       # abgeschaltet
    assert geholt == []
    w.e.dienste.updates = True
    w._update_suchen()
    assert geholt == ["suche"]

    d = UpdateDialog(lambda p: "läuft", neu)
    assert d.los.isHidden() and "source code" in d.hinweis.text()
    monkeypatch.setattr(a, "hindernis", lambda o: None)
    d = UpdateDialog(lambda p: "A transmission is running.", neu)
    assert not d.los.isHidden()
    d._fertig("laden", a.UpdateFehler("kaputt"))
    assert d.hinweis.text() == "kaputt" and d._plan is None
    d._fertig("laden", "plan")
    assert d.los.text() == "Install and restart"
    d._weiter()
    assert "transmission" in d.hinweis.text()
    w.close()
    app.processEvents()
