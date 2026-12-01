"""Sendefreigabe nach Genehmigungsklasse (AFuV) und IARU-Bandplan, Labor-Modus."""

import pytest

from hamtoolbox.dienste import baender
from hamtoolbox.geraete import bandplan as bp
from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.datei import DateiSenke
from hamtoolbox.modi import sender


@pytest.fixture(autouse=True)
def _freigabe_zuruecksetzen():
    yield
    sicherheit.FREIGABE.klasse, sicherheit.FREIGABE.labor, sicherheit.FREIGABE.contest = "A", False, False


@pytest.mark.parametrize("klasse, f_mhz, ok", [
    ("A", 7.074, True), ("E", 7.074, False), ("N", 7.074, False),
    ("E", 3.573, True), ("E", 21.074, True), ("N", 21.074, False),
    ("N", 28.074, True), ("N", 144.174, True), ("N", 432.174, True), ("N", 1296.174, False),
    ("E", 1296.174, True), ("E", 10368.2, True), ("A", 5.357, True), ("E", 5.357, False),
])
def test_klassen(klasse, f_mhz, ok):
    f = f_mhz * 1e6 + 1_000
    assert (bp.genehmigung(klasse, f, f + 50, 50, "digital") is None) == ok


def test_afuv_bandbreiten():
    assert bp.genehmigung("A", 10.140e6, 10.1414e6, 1_400, "bild")           # 30 m: höchstens 800 Hz
    assert bp.genehmigung("A", 145.0e6, 145.5e6, 450_000, "tv")              # 2 m: 40 kHz
    assert bp.genehmigung("A", 437.0e6, 437.5e6, 450_000, "tv") is None      # 70 cm: 2 MHz
    assert bp.genehmigung("E", 2350e6, 2352e6, 2_000_000, "tv") is None


def test_bandplan_segmente():
    assert bp.bandplan(14.0742e6, 14.0743e6, 50, "digital") is None          # FT8
    assert "CW" in bp.bandplan(14.0620e6, 14.0624e6, 350, "digital")        # Hell im CW-Segment
    assert "200 Hz" in bp.bandplan(3.5775e6, 3.5779e6, 350, "digital")      # 80 m: Digimodes bis 200 Hz
    assert "beacons" in bp.bandplan(14.0995e6, 14.1e6, 50, "digital")
    assert bp.bandplan(144.5011e6, 144.5023e6, 1_400, "bild") is None        # 2 m Bildmitte
    assert bp.bandplan(144.1745e6, 144.1755e6, 1_400, "bild")                # SSB/MGM-Segment: kein Bild
    assert bp.bandplan(2349.775e6, 2350.225e6, 450_000, "tv") is None        # 13 cm ATV
    assert bp.bandplan(432.2e6, 432.65e6, 450_000, "tv")
    assert bp.bandplan(3570.0e3 - 100, 3570.0e3 + 100, 50, "digital")        # über Segmentgrenze in CW


def test_freie_audio():
    # 160 m: 1838–1840 Schmalband, darüber alle Betriebsarten → FT8 überall
    assert bp.freie_audio("A", 1.840e6, 0, 50, 50, "digital") == [(200.0, 2950.0)]
    # 80 m RTTY bei 3,598 MHz: oberhalb 3600 kHz alle Betriebsarten → ganzer Bereich
    assert bp.freie_audio("A", 3.598e6, -130, 130, 261, "digital")
    assert bp.freie_audio("E", 7.074e6, 0, 50, 50, "digital") == []


def test_vorlage_angebot():
    """Nach Bandplan unzulässige Einträge der Vorlage fallen heraus; Klasse N sieht HF-Einträge als nur Empfang."""
    vorlage = baender.lade_text(baender.vorlage_text())
    bewertung = {b.schluessel: sender.sendebewertung(b, "A") for b in vorlage}
    assert bewertung["20 m|FT8"] == (True, "")
    assert bewertung["20 m|HELL"][0] is False                  # 14,0615: CW-Segment
    assert bewertung["80 m|HELL"] == (True, "")               # DARC-Hell-Contest 3,580–3,600 MHz
    assert bewertung["40 m|HELL"] == (True, "")               # 7,040–7,050 MHz
    assert bewertung["2 m|SSTV"] == (True, "")                # 144,500: Bildmitte
    assert bewertung["QO-100|FT8"] == (True, "")              # Uplink 2400 MHz
    n = {b.schluessel: sender.sendebewertung(b, "N") for b in vorlage}
    assert n["20 m|FT8"] == (True, "Class N may not transmit here")
    assert n["2 m|FT8"] == (True, "")


def _auftrag(dial_hz, modus="FT8", audio=1_500.0):
    import time
    return sender.Auftrag("CQ DO6SJR JO31", modus, dial_hz, audio, time.time() + 10, 0.5)


def test_aussendung_klasse_und_labor(tmp_path):
    senke = DateiSenke(f"datei:{tmp_path / 'x'}")
    sicherheit.FREIGABE.klasse = "E"
    with pytest.raises(sicherheit.SendeSperre, match="Class E"):
        sender.Aussendung(senke, "hackrf", _auftrag(7.074e6))
    sender.Aussendung(senke, "senke", _auftrag(3.573e6))               # 80 m: erlaubt
    with pytest.raises(sicherheit.SendeSperre, match="CW"):
        sender.Aussendung(senke, "hackrf", _auftrag(3.555e6))          # CW-Segment
    sicherheit.FREIGABE.labor = True                                     # Labor: Klasse und Bandplan entfallen
    a = sender.Aussendung(senke, "hackrf", _auftrag(7.074e6))
    assert a.kabeltest
    sender.Aussendung(senke, "hackrf", _auftrag(3.555e6))
    with pytest.raises(sicherheit.SendeSperre):                          # Bandgrenzen bleiben
        sender.Aussendung(senke, "hackrf", _auftrag(7.1999e6, audio=2_500.0))


def test_hauptfenster_bandliste_und_labor(monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.klasse = "DO6SJR", "N"
    f = Hauptfenster(e, ntp_pruefen=False)
    texte = f.kopf.alle_eintraege()
    assert "20 m FT8 – RX only" in texte and "2 m FT8" in texte
    assert not any(t.startswith("20 m HELL") for t in texte)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Yes)
    f.labor_aktion.setChecked(True)
    assert sicherheit.FREIGABE.labor and "LAB MODE" in f.windowTitle()
    texte = f.kopf.alle_eintraege()
    assert "20 m HELL" in texte and "20 m FT8" in texte
    f.labor_aktion.setChecked(False)
    assert not sicherheit.FREIGABE.labor
    f.close()


def test_contest_modus():
    """Contest: Segmente nur Empfehlung (Feld-Hell 14,063 MHz), Baken und AFuV-Grenzen gelten weiter."""
    assert bp.pruefen("A", 14.0628e6, 14.0632e6, 350, "digital")
    assert bp.pruefen("A", 14.0628e6, 14.0632e6, 350, "digital", contest=True) is None
    assert bp.pruefen("A", 50.2858e6, 50.2862e6, 350, "digital", contest=True) is None
    assert "blocked" in bp.pruefen("A", 14.0998e6, 14.1002e6, 350, "digital", contest=True)
    assert bp.pruefen("A", 10.140e6, 10.1414e6, 1_400, "bild", contest=True)     # 30 m: AFuV 800 Hz
    assert bp.pruefen("E", 14.0628e6, 14.0632e6, 350, "digital", contest=True)    # Klasse E: kein 20 m
    vorlage = {b.schluessel: b for b in baender.lade_text(baender.vorlage_text())}
    assert sender.sendebewertung(vorlage["20 m|HELL"], "A", contest=True) == (True, "")
    assert sender.sendebewertung(vorlage["6 m|HELL"], "A", contest=True) == (True, "")
    assert sender.sendebewertung(vorlage["6 m|HELL"], "A")[0] is False


def test_hauptfenster_contest(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    f = Hauptfenster(e, ntp_pruefen=False)
    texte = f.kopf.alle_eintraege
    assert "20 m HELL" not in texte()
    f.contest_aktion.setChecked(True)
    assert sicherheit.FREIGABE.contest and e.sitzung.contest and "contest" in f.windowTitle()
    assert "20 m HELL" in texte() and "6 m HELL" in texte()
    f.contest_aktion.setChecked(False)
    assert "20 m HELL" not in texte() and not sicherheit.FREIGABE.contest
    f.close()


def test_meldung_wenn_senderfilter_nicht_ins_band_passt():
    """HackRF auf 15 m (450 kHz breit, Filter 1,75 MHz): verständliche Meldung mit Band und Ausweg, nicht die
    Frequenz der Filterkante."""
    import pytest

    from hamtoolbox.geraete import sicherheit
    with pytest.raises(sicherheit.SendeSperre, match=r"cannot transmit on 15 m.*1\.75 MHz.*CAT.*Lab mode"):
        sicherheit.sendemitte(21_075_500, 21_075_600, 21_175_500, 1_750_000)
    with pytest.raises(sicherheit.SendeSperre, match="cannot transmit on 15 m"):
        sicherheit.pruefe(21_175_500, 21_075_500, 21_075_600, 1_750_000)


@pytest.mark.parametrize("name, von, bis, wunsch", [
    ("160 m", 1_840_450, 1_840_550, 1_940_500), ("60 m", 5_357_450, 5_357_550, 5_457_500),
    ("40 m", 7_075_450, 7_075_550, 7_175_500), ("30 m", 10_137_450, 10_137_550, 10_237_500),
    ("15 m", 21_075_450, 21_075_550, 21_175_500), ("4 m", 70_154_450, 70_154_550, 70_254_500)])
def test_hackrf_mit_bandfilter_auf_schmalen_baendern(name, von, bis, wunsch):
    """Haken „Band filter“: Mitte (LO) und Spiegel im Band, mindestens 2 kHz neben dem Signal; ohne Haken gesperrt."""
    m = sicherheit.sendemitte(von, bis, wunsch, 1_750_000, bandfilter=True)
    sicherheit.pruefe(m, von, bis, 1_750_000, bandfilter=True)
    band = sicherheit.amateurband(von)
    assert band[0] <= m <= band[1] and band[0] <= 2 * m - bis and 2 * m - von <= band[1]
    assert not von - 2_000 < m < bis + 2_000
    with pytest.raises(sicherheit.SendeSperre, match="band filter"):
        sicherheit.sendemitte(von, bis, wunsch, 1_750_000)


def test_aussendung_hackrf_mit_bandfilter(tmp_path):
    class HackrfMitFilter:
        bandfilter = True
    a = sender.Aussendung(HackrfMitFilter(), "hackrf", _auftrag(7.074e6))           # 40 m FT8
    assert sicherheit.amateurband(a.mitte_hz)[2] == "40 m"
    with pytest.raises(sicherheit.SendeSperre, match="cannot transmit on 40 m"):
        sender.Aussendung(object(), "hackrf", _auftrag(7.074e6))


def test_bandfilter_in_den_einstellungen():
    from PySide6.QtWidgets import QApplication, QCheckBox
    QApplication.instance() or QApplication([])
    from hamtoolbox import geraete
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
    assert geraete.erzeuge("hackrf:0000abcd", 0.0, {"bandfilter": 1}).bandfilter
    assert not geraete.erzeuge("hackrf:0000abcd", 0.0, {}).bandfilter
    e = konfiguration.Einstellungen()
    e.geraete = [konfiguration.Geraet("hackrf:0000abcd", "empfang+senden", "HackRF", 0.0, {"lna": 8, "txvga": 0})]
    d = EinstellungenDialog(e)
    filt = d.tabelle.cellWidget(0, 5)
    assert isinstance(filt, QCheckBox) and not filt.isChecked()
    filt.setChecked(True)
    d._ok()
    assert e.geraete[0].verstaerkung == {"lna": 8, "txvga": 0, "bandfilter": 1}
    d.close()
