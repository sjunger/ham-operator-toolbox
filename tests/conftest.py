import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def eigenes_home(tmp_path, monkeypatch):
    """Jeder Test bekommt eigene Konfigurations- und Datenordner."""
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path / "home"))
    yield


@pytest.fixture(autouse=True)
def keine_freigabeverwaltung(monkeypatch):
    """Die Sendefreigabe je Gerät setzt das Hauptfenster global; jeder Test beginnt ohne (wie die Messskripte)."""
    from hamtoolbox.geraete import freigabe
    monkeypatch.setattr(freigabe, "FREIGABEN", None)


@pytest.fixture(autouse=True)
def kein_regenradar(monkeypatch):
    """Tests rufen den DWD-Kartendienst nie ab (Regenradar der Rain-Scatter-Ansicht)."""
    from hamtoolbox.dienste import regenradar

    def _gesperrt(url):
        raise OSError("kein Netz im Test")
    monkeypatch.setattr(regenradar, "_holen", _gesperrt)


@pytest.fixture(autouse=True)
def kein_wsprnet(monkeypatch):
    """Tests melden nie an wsprnet.org."""
    from hamtoolbox.dienste import wsprnet

    def _gesperrt(daten):
        raise OSError("kein Netz im Test")
    monkeypatch.setattr(wsprnet, "_senden", _gesperrt)


@pytest.fixture(autouse=True)
def kein_dxcluster(monkeypatch):
    """Tests verbinden sich nie mit einem DX-Cluster."""
    from hamtoolbox.dienste import dxcluster

    def _gesperrt(*a, **k):
        raise OSError("kein Netz im Test")
    monkeypatch.setattr(dxcluster, "_verbinden", _gesperrt)


@pytest.fixture(autouse=True)
def kein_aprsis(monkeypatch):
    """Tests verbinden sich nie mit APRS-IS."""
    from hamtoolbox.dienste import aprsis

    def _gesperrt(*a, **k):
        raise OSError("kein Netz im Test")
    monkeypatch.setattr(aprsis, "_verbinden", _gesperrt)


@pytest.fixture(autouse=True)
def keine_portsuche(monkeypatch):
    """Tests fragen nie echte serielle Ports ab (CAT-Portsuche über rigctl); ein Test kann sie gezielt ersetzen."""
    from hamtoolbox.geraete import cat
    from hamtoolbox.ui import cat_dialog
    monkeypatch.setattr(cat, "port_suchen", lambda *a, **k: None)
    monkeypatch.setattr(cat_dialog, "port_suchen", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def keine_ausbreitungsdaten(monkeypatch):
    """Tests rufen NOAA und Open-Meteo nie ab (Karten Tropo, MUF, Aurora)."""
    from hamtoolbox.dienste import ausbreitung

    def _gesperrt(url):
        raise OSError("kein Netz im Test")
    monkeypatch.setattr(ausbreitung, "_holen", _gesperrt)


@pytest.fixture(autouse=True)
def keine_updatesuche(monkeypatch):
    """Tests fragen GitHub nie nach Releases."""
    from hamtoolbox.dienste import aktualisieren

    def _gesperrt(url):
        raise OSError("kein Netz im Test")
    monkeypatch.setattr(aktualisieren, "_oeffnen", _gesperrt)


@pytest.fixture(autouse=True)
def keine_rueckfrage_beim_beenden(monkeypatch):
    """Mit echter Oberfläche (QT_QPA_PLATFORM=windows in der CI) fragt das Hauptfenster beim Schließen nach; niemand
    antwortet, der Test hinge. Alle anderen Rückfragen bleiben, wie sie sind."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    from PySide6.QtWidgets import QMessageBox
    frage = QMessageBox.question

    def _frage(eltern, titel, *a, **k):
        return QMessageBox.StandardButton.Yes if titel.startswith("Quit ") else frage(eltern, titel, *a, **k)
    monkeypatch.setattr(QMessageBox, "question", _frage)


@pytest.fixture
def echte_schrift():
    """Für Tests mit festen Pixelgrenzen: Qt ohne Bildschirm misst unter Windows Text gut doppelt so breit wie mit
    echten Schriften (siehe test_kopfleiste); dort auf echtem Windows prüfen."""
    import sys
    if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        pytest.skip("Qt ohne Bildschirm misst Text unter Windows viel zu breit – auf echtem Windows prüfen")


@pytest.fixture(autouse=True)
def _ort_zuruecksetzen():
    """Ort der Aussendung (Land, Region) ist global und wird vom Hauptfenster gesetzt: je Test frisch."""
    from hamtoolbox.geraete import bandplan as bp
    bp.ORT.land, bp.ORT.region, bp.ORT.eigen, bp.ORT.locator = "DL", 1, False, ""
    yield
    bp.ORT.land, bp.ORT.region, bp.ORT.eigen, bp.ORT.locator = "DL", 1, False, ""


def pytest_unconfigure(config):
    """Nach dem letzten Test und dem Bericht ohne Qt-Aufräumen enden: Shiboken stürzt beim Abbau übrig gebliebener
    Testfenster gelegentlich ab (Code 139) und verdeckte damit das Testergebnis."""
    import sys
    if "PySide6.QtWidgets" in sys.modules and hasattr(config, "_hamtoolbox_status"):
        sys.stdout.flush()
        sys.stderr.flush()
        if sys.platform == "win32":          # os._exit entlädt dort noch die DLLs: Absturz mit offenen Testfenstern
            import ctypes
            k = ctypes.windll.kernel32
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.TerminateProcess(ctypes.c_void_p(k.GetCurrentProcess()), config._hamtoolbox_status)
        os._exit(config._hamtoolbox_status)


def pytest_sessionfinish(session, exitstatus):
    session.config._hamtoolbox_status = int(exitstatus)
