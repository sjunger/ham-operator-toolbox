"""QSO-Bereich der Klartext-Arbeitsplätze: bereits gearbeitet, Vorschlag aus dem Log, Loggen aus PSK und HELL."""

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


LOG = [{"CALL": "PA3XYZ", "QSO_DATE": "20261120", "TIME_ON": "101500", "BAND": "40m", "MODE": "PSK",
        "SUBMODE": "PSK31", "RST_SENT": "599", "RST_RCVD": "579", "NAME": "Jan", "QTH": "Utrecht",
        "GRIDSQUARE": "JO22NC"},
       {"CALL": "PA3XYZ", "QSO_DATE": "20260301", "TIME_ON": "0900", "BAND": "20m", "MODE": "RTTY"},
       {"CALL": "DL1AAA", "QSO_DATE": "20261101", "TIME_ON": "1200", "BAND": "80m", "MODE": "RTTY"}]


def test_bereits_gearbeitet_und_vorschlag(app):
    from hamtoolbox.ui.qso_bereich import QsoBereich
    b = QsoBereich()
    b.logbuch_fn = lambda: LOG
    b.gegen.setText("pa3xyz")
    assert b.frueher.rowCount() == 2 and b.frueher.item(0, 0).text() == "2026-11-20"
    assert b.frueher.item(0, 3).text() == "PSK31" and b.frueher.item(0, 1).text() == "10:15"
    assert "2× gearbeitet" in b.frueher_text.text()
    assert (b.name.text(), b.qth.text(), b.loc.text()) == ("Jan", "Utrecht", "JO22NC")
    assert b.beginn > 0 and "Beginn" in b.beginn_text.text()
    b.empfangen.setText("569")
    q = b.daten(7.040e6)
    assert (q.dx, q.dx_locator, q.rst_gesendet, q.rst_empfangen, q.freq_hz) == ("PA3XYZ", "JO22NC", "599", "569",
                                                                                 7.040e6)
    b.neu()
    assert not b.gegen.text() and not b.name.text() and b.beginn == 0 and not b.frueher.isVisibleTo(b)
    b.gegen.setText("DK9ZZZ")
    assert "noch nicht gearbeitet" in b.frueher_text.text()


@pytest.mark.parametrize("ansicht", ["klartext", "hell"])
def test_loggen_aus_dem_arbeitsplatz(app, tmp_path, monkeypatch, ansicht):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from hamtoolbox.dienste import adif, konfiguration, logbuch
    from hamtoolbox.ui import hauptfenster as hf
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    e.sitzung.band = "40 m|PSK31"
    f = hf.Hauptfenster(e, ntp_pruefen=False)
    try:
        logbuch.Logbuch(adif.datei()).hinzufuegen(LOG[0])
        a = getattr(f, ansicht)
        a.gegen.setText("PA3XYZ")
        assert a.qso.name.text() == "Jan"                        # aus dem Log vorgeschlagen
        gesehen = []
        monkeypatch.setattr(hf.LogDialog, "exec", lambda self: gesehen.append(self) or 1)
        a.qso.loggen.emit()
        d = gesehen[0]
        assert (d.ruf.text(), d.name.text(), d.qth.text(), d.loc.text()) == ("PA3XYZ", "Jan", "Utrecht", "JO22NC")
        saetze = logbuch.Logbuch(adif.datei()).lesen()
        assert len(saetze) == 2 and saetze[-1]["NAME"] == "Jan"
        assert not a.gegen.text()                                # bereit für das nächste QSO
        a.gegen.setText("PA3XYZ")
        assert "2× gearbeitet" in a.qso.frueher_text.text()      # neuer Eintrag sofort berücksichtigt
    finally:
        f.close()
