"""Filter: Länderdatei (cty.dat), Blacklist, Wish-List, neues DXCC, heute/Band gearbeitet, nur CQ, Mindest-SNR;
Anwendung in Band Activity."""

import time

import pytest

from hamtoolbox.dienste import filter as fl
from hamtoolbox.dienste.laender import Laender

CTY = """Fiji:                     32:  56:  OC:  -17.78:  -177.92:   -12.0:  3D2:
    3D2;
Conway Reef:              32:  56:  OC:  -22.00:  -175.00:   -12.0:  3D2/c:
    =3D2CCC;
Fed. Rep. of Germany:     14:  28:  EU:   51.00:   -10.00:    -1.0:  DL:
    DA,DB,DC,DD,DE,DF,DG,DH,DI,DJ,DK,DL,DM,DN,DO,DP,DQ,DR;
Netherlands:              14:  27:  EU:   52.28:    -5.47:    -1.0:  PA:
    PA,PB,PC,PD,PE,PF,PG,PH,PI;
Heard Island:             39:  68:  AF:  -53.08:   -73.50:    -5.0:  VK0H:
    =VK0EK;
"""


@pytest.fixture
def laender():
    return Laender(CTY)


def test_laender(laender):
    assert laender.gebiet("DO6SJR").praefix == "DL" and laender.gebiet("3D2AG").name == "Fiji"
    assert laender.gebiet("3D2CCC").name == "Conway Reef" and laender.gebiet("VK0EK").praefix == "VK0H"
    assert laender.gebiet("DL/PA3XYZ").praefix == "DL" and laender.gebiet("PA3XYZ/P").praefix == "PA"
    assert laender.gebiet("") is None


def _g(laender, tag="20261125"):
    saetze = [{"CALL": "DL1ABC", "QSO_DATE": tag, "BAND": "20m", "MODE": "FT8"},
              {"CALL": "PA3XYZ/P", "QSO_DATE": "20261120", "BAND": "40m", "MODE": "MFSK", "SUBMODE": "FT4"}]
    return fl.gearbeitet_aus_log(saetze, tag, laender)


def test_bewertung(laender):
    r = fl.Filterregeln(blacklist=["LZ*"], wunschliste=["dxcc:3D2", "loc:IO91"])
    g = _g(laender)
    b = lambda ruf, text, snr=-5, band="20m", modus="FT8", loc="": fl.bewerten(ruf, text, snr, band, modus, "DO6SJR",
                                                                             loc, r, g, laender)
    assert not b("LZ1AB", "CQ LZ1AB KN22").zeigen                                   # Blacklist
    assert b("LZ1AB", "DO6SJR LZ1AB -10").zeigen                                    # an mich: nie ausblenden
    assert b("3D2AG", "CQ 3D2AG RG78").art == "wunsch"                              # Wish-List DXCC
    assert b("G4ABC", "CQ G4ABC IO91", loc="IO91").wunsch                           # Wish-List Locator
    assert b("DL1ABC", "CQ DL1ABC JO62").art == "gearbeitet"                        # heute gearbeitet
    assert b("PA3XYZ", "CQ PA3XYZ JO22", band="40m", modus="FT4").art == "gearbeitet"   # Band/Betriebsart
    assert b("PA3XYZ", "CQ PA3XYZ JO22", band="20m").art == "cq"                    # anderes Band
    assert b("VK0EK", "CQ VK0EK").art == "neu"                                      # neues DXCC
    r.tag_ausblenden = True
    assert not b("DL1ABC", "CQ DL1ABC JO62").zeigen
    r.nur_cq, r.min_snr = True, -15
    assert not b("G4ABC", "DL2XX G4ABC -12").zeigen and not b("G4ABC", "CQ G4ABC", snr=-20).zeigen


def test_band_activity_filtert(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import adif, konfiguration
    from hamtoolbox.modi.ablauf import SlotErgebnis
    from hamtoolbox.modi.ftx import Dekodierung
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    monkeypatch.setattr(adif, "datei", lambda: tmp_path / "log.adi")
    tag = time.strftime("%Y%m%d", time.gmtime())
    (tmp_path / "log.adi").write_text(adif.kopf() + f"<CALL:6>DL1ABC<QSO_DATE:8>{tag}<BAND:3>20m<MODE:3>FT8<EOR>\n")
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.filter.blacklist = ["LZ1AB"]
    e.filter.wunschliste = ["3D2*"]
    e.filter.wunsch_ton = False
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    jetzt = float(int(time.time() // 15 * 15))

    def dek(ruf, text):
        return Dekodierung(snr_db=-5, dt=0.1, freq_hz=1200.0, methode="", korrigiert=0, sync=10.0, sender=ruf,
                           gerufen="", locator="", art="", text=text, slot_beginn=jetzt)
    f._ergebnis(SlotErgebnis(modus="FT8", beginn=jetzt, dekodierungen=[dek("LZ1AB", "CQ LZ1AB KN22"),
                                                                       dek("3D2AG", "CQ 3D2AG RG78"),
                                                                       dek("DL1ABC", "CQ DL1ABC JO62")],
                             rechenzeit_s=0.1, drift_hz_s=0.0, fuellung=1.0))
    liste = f.activity.liste
    texte = [liste.item(z, 4).text() for z in range(liste.rowCount()) if liste.item(z, 4)]
    assert "CQ LZ1AB KN22" not in texte and "CQ 3D2AG RG78" in texte and "CQ DL1ABC JO62" in texte
    z_wunsch = next(z for z in range(liste.rowCount()) if liste.item(z, 4) and "3D2AG" in liste.item(z, 4).text())
    assert liste.item(z_wunsch, 4).background().color().name() == "#8a6d00"
    assert liste.item(z_wunsch, 4).foreground().color().name() == "#ffffff"        # lesbar auch in der hellen Ansicht
    z_alt = next(z for z in range(liste.rowCount()) if liste.item(z, 4) and "DL1ABC" in liste.item(z, 4).text())
    assert liste.item(z_alt, 4).foreground().color().name() == "#8a8a8a"
    # Einstellung „heute gearbeitet: ausblenden“ über die Filterleiste
    f.activity.tag.setCurrentIndex(1)
    assert e.filter.tag_ausblenden
    f.close()


def test_stationsmenue_setzt_blacklist_und_wishlist(monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.dienste import filter as fm
    from hamtoolbox.ui import bedienung
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    d = SimpleNamespace(sender="DL1ABC/P", text="CQ DL1ABC/P JO62", snr_db=-5, locator="JO62", freq_hz=1200, dt=0.1)
    antwort = ["blacklist"]
    monkeypatch.setattr(bedienung, "stationsmenue", lambda parent, ruf, regeln, pos, zusatz=None: antwort[0])
    f._stationsmenue(d, QPoint(0, 0))
    assert e.filter.blacklist == ["DL1ABC"] and "blacklist" in f.statusBar().currentMessage()
    b = fm.bewerten(d.sender, d.text, -5, "20m", "FT8", "DO6SJR", "JO62", e.filter, fm.Gearbeitet())
    assert not b.zeigen and b.grund == "Blacklist"
    antwort[0] = "wunsch"                                   # Wish-List nimmt sie von der Blacklist
    f._stationsmenue(d, QPoint(0, 0))
    assert e.filter.wunschliste == ["DL1ABC"] and e.filter.blacklist == []
    antwort[0] = "entfernen_wunsch"
    f._stationsmenue(d, QPoint(0, 0))
    assert e.filter.wunschliste == []
    # Rechtsklick in der Tabelle meldet die Dekodierung
    gemeldet = []
    f.activity.liste.rechtsklick.connect(lambda daten, pos: gemeldet.append(daten))
    f.activity.liste.zeile("120000", -5, 0.1, 1200, d.text, daten=d)
    f.activity.liste._kontext(f.activity.liste.visualItemRect(f.activity.liste.item(0, 0)).center())
    assert gemeldet == [d]
    assert f.activity.listen.text() == "Blacklist / Wish List …"
    f.close()
