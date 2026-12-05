"""HackRF angesteckt, aber ohne Zugriff (Windows: kein WinUSB-Treiber, Linux: keine udev-Regel)."""

import ctypes

import pytest

from hamtoolbox import geraete
from hamtoolbox.geraete import hackrf


class _FalscheLib:
    """libhackrf-Ersatz: Geräteliste mit Seriennummern; None = angesteckt, aber nicht zu öffnen."""

    def __init__(self, seriennummern):
        self.feld = (ctypes.c_char_p * len(seriennummern))(*[s and s.encode() for s in seriennummern])
        self.liste = hackrf._Liste(ctypes.cast(self.feld, ctypes.POINTER(ctypes.c_char_p)), None, None,
                                   len(seriennummern), None, len(seriennummern))
        self.freigegeben = False

    def hackrf_device_list(self):
        return ctypes.pointer(self.liste)

    def hackrf_device_list_free(self, _liste):
        self.freigegeben = True


@pytest.fixture
def lib(monkeypatch):
    def setzen(seriennummern):
        f = _FalscheLib(seriennummern)
        monkeypatch.setattr(hackrf, "bibliothek", lambda: f)
        return f
    return setzen


def test_liste_zaehlt_geraete_ohne_zugriff(lib):
    f = lib(["0000000000000000a06063c8234e925f", None])
    assert hackrf.seriennummern() == ["0000000000000000a06063c8234e925f"]
    assert hackrf.ohne_zugriff() == 1 and f.freigegeben


def test_hinweis_je_system():
    w = hackrf.zugriff_hinweis("win32")
    assert "WinUSB" in w and "2017.02.1" in w and "Zadig" in w
    assert "udev" in hackrf.zugriff_hinweis("linux")
    assert "another program" in hackrf.zugriff_hinweis("darwin")


def test_suche_hinweise(lib):
    lib([None])
    h = geraete.suche_hinweise()
    assert len(h) == 1 and h[0].startswith("1 HackRF connected") and hackrf.zugriff_hinweis() in h[0]
    lib(["abc"])
    assert geraete.suche_hinweise() == []


def test_einstellungen_melden_nur_beim_knopf(lib, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste.konfiguration import Einstellungen
    from hamtoolbox.ui import einstellungen_dialog
    lib([None])
    gemeldet = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: gemeldet.append(a[2]))
    monkeypatch.setattr(geraete, "suche", lambda: [])
    d = einstellungen_dialog.EinstellungenDialog(Einstellungen())     # sucht beim Öffnen ohne Geräte: kein Fenster
    assert gemeldet == []
    d._suchen(melden=True)
    assert len(gemeldet) == 1 and "cannot open it" in gemeldet[0]
