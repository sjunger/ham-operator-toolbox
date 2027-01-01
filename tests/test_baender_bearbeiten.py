"""Bandtabelle in den Einstellungen bearbeiten: Prüfen, Speichern, gelöschte Vorlage-Einträge bleiben weg."""

from dataclasses import replace

import pytest

from hamtoolbox.dienste import baender as bd
from hamtoolbox.dienste.baender import Band


@pytest.fixture
def heim(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    return tmp_path


def test_pruefen():
    assert bd.pruefen(Band("20 m", "FT8", 14_074_000)) == ("ok", "")
    assert bd.pruefen(Band("20 m", "JS8", 14_078_000), "A")[0] == "ok"
    stufe, grund = bd.pruefen(Band("20 m", "FT8", 14_349_000))       # Audio bis 14,352 MHz: über der Bandkante
    assert stufe == "fehler" and "amateur radio band" in grund
    assert bd.pruefen(Band("20 m", "XYZ", 14_074_000))[0] == "fehler"
    assert bd.pruefen(Band("20 m", "OLIVIA-9-999", 14_074_000))[0] == "fehler"
    assert bd.pruefen(Band("20 m", "FT8", 14_000_500))[0] == "aus"     # CW-Segment
    assert bd.pruefen(Band("20 m", "FT8", 14_074_000), "N")[0] == "empfang"
    # Konverter: Dial außerhalb, Gerät auf Dial − LO
    assert bd.pruefen(Band("3 cm", "FT8", 10_489_500_000, lo_hz=10_489_600_000))[0] == "fehler"


def test_speichern_und_laden(heim):
    alle = bd.lade()
    weg = alle[0]
    neu = [b for b in alle if b is not weg] + [Band("20 m", "OLIVIA-16-500", 14_106_000, hinweis='mit "Anführung"')]
    bd.speichern(neu)
    wieder = bd.lade()
    assert weg.schluessel not in {b.schluessel for b in wieder}
    assert wieder[-1].hinweis == 'mit "Anführung"' and len(wieder) == len(alle)
    text = bd.benutzer_datei().read_text("utf-8")
    assert weg.schluessel in bd.entfernte(text)
    # eine neuere Vorlage ergänzt den gelöschten Eintrag nicht wieder, andere neue schon
    vorlage = bd.vorlage_text().replace(f"version = {bd._version(bd.vorlage_text())}", "version = 999") + \
        '\n[[band]]\nname = "20 m Test"\nmodus = "FT4"\ndial_mhz = 14.2\n'
    ergaenzt = bd.lade_text(bd.ergaenzen(text, vorlage))
    schl = {b.schluessel for b in ergaenzt}
    assert weg.schluessel not in schl and "20 m Test|FT4" in schl
    assert (bd.benutzer_datei().parent / "baender.toml.bak").exists()


def test_rundlauf_vorlage():
    alle = bd.lade_text(bd.vorlage_text())
    assert bd.lade_text(bd.als_text(alle, 1)) == alle


def test_dialoge(heim, monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialogButtonBox

    from hamtoolbox.ui.baender_dialog import BaenderDialog, EintragDialog
    QApplication.instance() or QApplication([])
    alle = bd.lade()
    d = EintragDialog(alle[0], ["20 m"], ["FT8"], {alle[0].schluessel}, "A", False)
    ok = d.knoepfe.button(QDialogButtonBox.StandardButton.Ok)
    assert not ok.isEnabled() and "already exists" in d.bewertung.text()
    d.dial.setValue(d.dial.value() + 0.0005)
    d.modus.setCurrentText("JS8")
    assert ok.isEnabled() or "Fehler" in d.bewertung.text()
    dlg = BaenderDialog(alle, "A")
    assert dlg.tabelle.rowCount() == len(alle)
    dlg.filter.setCurrentText("JS8")
    assert dlg.tabelle.rowCount() == sum(b.modus == "JS8" for b in alle)
    dlg.tabelle.selectRow(0)
    erst = dlg.baender[dlg.tabelle.item(0, 0).data(256)]
    dlg._entfernen()
    assert erst not in dlg.baender and dlg.geaendert
    neu = replace(erst, dial_hz=erst.dial_hz + 2000, name=erst.name)
    monkeypatch.setattr(dlg, "_dialog", lambda b, ausser="": neu)
    dlg._hinzufuegen()
    dlg._speichern()
    gespeichert = bd.lade()
    assert any(b.dial_hz == neu.dial_hz and b.modus == "JS8" for b in gespeichert)


def test_laenderspezifische_eintraege():
    alle = bd.lade_text(bd.vorlage_text())
    def aprs(land, kont):
        return {(b.name, b.dial_hz) for b in bd.fuer_land(alle, land, kont) if b.modus.startswith("PACKET")}
    dl, ja, k = aprs("DL", "EU"), aprs("JA", "AS"), aprs("K", "NA")
    assert ("70 cm", 432_500_000) in dl and ("2 m", 144_800_000) in dl
    assert not any(f in (144_390_000, 144_640_000) for _, f in dl)
    assert {("2 m JA", 144_660_000), ("2 m JA", 144_640_000)} <= ja and ("70 cm", 432_500_000) not in ja and ("2 m", 144_800_000) not in ja
    assert ("2 m K", 144_390_000) in k
    for m in (dl, ja, k):                               # international: ISS, Kurzwelle, 10 m
        assert {("2 m ISS", 145_825_000), ("20 m", 14_099_600), ("10 m", 29_250_000)} <= m
    assert all(not b.laender for b in bd.fuer_land(alle, None, None))   # Land unbekannt: nur international
    assert bd.land_ersatz("DO6SJR") == ("DL", "EU") and bd.land_ersatz("JA1ABC")[0] == "JA"
    b = [x for x in alle if x.laender][0]
    assert bd.lade_text(bd.als_text([b], 1))[0].laender == b.laender


def test_japan_aprs_wird_berichtigt():
    """Bis Vorlage 26 stand APRS 1200 Bd in Japan auf dem 9600-Bd-Kanal; eigene Frequenzen bleiben."""
    alt = [b for b in bd.lade_text(bd.vorlage_text()) if b.modus in ("FT8", "PACKET") and not b.laender]
    for eigen, soll in ((144_640_000, 144_660_000), (144_700_000, 144_700_000)):
        ja = bd.Band("2 m JA", "PACKET", eigen, laender=("JA",))
        neu = bd.ergaenzen(bd.als_text([*alt, ja], 26), bd.vorlage_text())
        werte = {b.schluessel: b.dial_hz for b in bd.lade_text(neu)}
        assert werte["2 m JA|PACKET"] == soll and werte["70 cm JA|FT8"] == 430_510_000
        assert bd.ergaenzen(neu, bd.vorlage_text()) == neu


def test_band_ohne_landeskuerzel():
    assert bd.Band("70 cm JA", "FT8", 430_510_000, laender=("JA",)).basis == "70 cm"
    assert bd.Band("2 m ISS", "PACKET", 145_825_000).basis == "2 m ISS" and bd.Band("70 cm", "FT8", 1).basis == "70 cm"
