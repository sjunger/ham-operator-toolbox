"""Cabrillo 3.0: Kopf, QSO-Zeilen je Austausch, Frequenz/Band, Betriebsart, Kategorien, Warnungen, Zeitraum, Dialog."""

import datetime as dt

from hamtoolbox.dienste import cabrillo as c

SAETZE = [
    {"CALL": "DL1ABC", "QSO_DATE": "20261128", "TIME_ON": "120512", "BAND": "20m", "FREQ": "14.074512", "MODE": "FT8",
     "RST_SENT": "-10", "RST_RCVD": "-15", "GRIDSQUARE": "JN58td"},
    {"CALL": "OK1XYZ", "QSO_DATE": "20261128", "TIME_ON": "1210", "BAND": "2m", "FREQ": "144.174", "MODE": "FT8",
     "RST_SENT": "599", "RST_RCVD": "599", "SRX": "17", "GRIDSQUARE": "JO70"},
    {"CALL": "PA3ZZZ", "QSO_DATE": "20261128", "TIME_ON": "1215", "BAND": "23cm", "FREQ": "1296.2", "MODE": "CW",
     "RST_SENT": "579", "RST_RCVD": "559", "SRX": "4", "GRIDSQUARE": "JO22ab"},
]


def _qso_zeilen(text):
    return [z.split() for z in text.split("\r\n") if z.startswith("QSO:")]


def test_kopf_und_rahmen():
    e = c.erzeugen(SAETZE, "DO6SJR", "JO31jf", c.CabrilloVorgabe(contest="test-contest", name="Stefan",
                                                                  adresse="Zeile 1\nZeile 2"))
    z = e.text.split("\r\n")
    assert z[0] == "START-OF-LOG: 3.0" and z[-2] == "END-OF-LOG:" and e.text.endswith("\r\n")
    assert "CALLSIGN: DO6SJR" in z and "GRID-LOCATOR: JO31JF" in z and "CATEGORY-MODE: MIXED" in z
    assert "CATEGORY-BAND: ALL" in z and "ADDRESS: Zeile 1" in z and "ADDRESS: Zeile 2" in z and "NAME: Stefan" in z
    assert e.qsos == 3


def test_frequenz_und_betriebsart():
    q = _qso_zeilen(c.erzeugen(SAETZE, "DO6SJR", "JO31jf", c.CabrilloVorgabe(contest="X")).text)
    assert [x[1] for x in q] == ["14075", "144", "1.2G"] and [x[2] for x in q] == ["DG", "DG", "CW"]
    assert [x[3] for x in q] == ["2026-11-28"] * 3 and [x[4] for x in q] == ["1205", "1210", "1215"]
    assert c.cab_modus("SSB") == "PH" and c.cab_modus("RTTY") == "RY" and c.cab_modus("FM") == "FM"


def test_austausch_rst_nummer_locator():
    e = c.erzeugen(SAETZE, "DO6SJR", "JO31jf", c.CabrilloVorgabe(contest="X", austausch="rst_nr_loc", erste_nummer=5))
    q = _qso_zeilen(e.text)
    # QSO: freq mo datum zeit eigen rst nr loc gegen rst nr loc
    assert q[0][5:9] == ["DO6SJR", "599", "005", "JO31JF"] and q[0][9:12] == ["DL1ABC", "599", "0"]
    assert q[1][7] == "006" and q[1][11] == "17" and q[2][12] == "JO22AB"
    assert any("laufende Nummer fehlt" in w and "DL1ABC" in w for w in e.warnungen)
    assert all(len(x) == 13 for x in q)


def test_austausch_locator_und_frei():
    q = _qso_zeilen(c.erzeugen(SAETZE, "DO6SJR", "JO31jf", c.CabrilloVorgabe(contest="WW-DIGI", austausch="loc")).text)
    assert [x[6] for x in q] == ["JO31"] * 3 and [x[8] for x in q] == ["JN58", "JO70", "JO22"]
    frei = [dict(SAETZE[0], STX_STRING="DOK-R01", SRX_STRING="B36")]
    q = _qso_zeilen(c.erzeugen(frei, "DO6SJR", "JO31jf", c.CabrilloVorgabe(contest="X", austausch="frei")).text)
    assert q[0][6] == "DOK-R01" and q[0][8] == "B36"


def test_einzelband_und_eigene_nummern_aus_stx():
    s = [dict(SAETZE[1], STX="41"), dict(SAETZE[1], TIME_ON="1220", CALL="OK2AAA")]
    e = c.erzeugen(s, "DO6SJR", "JO31jf", c.CabrilloVorgabe(contest="X"))
    assert "CATEGORY-BAND: 2M" in e.text and "CATEGORY-MODE: DIGI" in e.text
    q = _qso_zeilen(e.text)
    assert q[0][7] == "041" and q[1][7] == "042"                       # nach STX weitergezählt


def test_warnungen_ohne_contest_und_rufzeichen():
    e = c.erzeugen(SAETZE[:1], "", "JO31jf", c.CabrilloVorgabe())
    assert e.warnungen[0].startswith("Eigenes Rufzeichen fehlt") and "Contest-Name fehlt" in e.warnungen[1]


def test_zeitraum():
    von = dt.datetime(2026, 11, 28, 12, 6, tzinfo=dt.timezone.utc)
    bis = dt.datetime(2026, 11, 28, 12, 12, tzinfo=dt.timezone.utc)
    assert [s["CALL"] for s in c.zeitraum(SAETZE, von, bis)] == ["OK1XYZ"]


def test_dialog():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.ui.log_ansicht import CabrilloDialog
    app = QApplication.instance() or QApplication([])
    v = c.CabrilloVorgabe(contest="WW-DIGI", austausch="loc")
    d = CabrilloDialog(SAETZE, SAETZE[:2], "DO6SJR", "JO31jf", v)
    assert d.nur_auswahl.isChecked() and d.ergebnis.qsos == 2 and "CONTEST: WW-DIGI" in d.vorschau.toPlainText()
    d.nur_auswahl.setChecked(False)                    # Zeitraum heute: keine QSOs von 2026-11-28
    assert d.ergebnis.qsos in (0, 3)
    d.name.setText("Stefan")
    assert v.name == "Stefan"                          # Vorgabe wird mitgeführt (für die Einstellungen)
    d.close()
