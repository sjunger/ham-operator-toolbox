"""Nationale Klassen im eigenen Land (USA, Kanada, Australien, Japan, UK) und Abgrenzung zum Gastbetrieb."""

import pytest

from hamtoolbox.dienste import baender, profile as pm
from hamtoolbox.dienste.baender import Band
from hamtoolbox.geraete import bandplan as bp, landesklassen as lk
from hamtoolbox.modi import sender


@pytest.fixture(autouse=True)
def ort():
    yield
    bp.ORT.land, bp.ORT.region, bp.ORT.eigen = "DL", 1, False


def eigen(land, region):
    bp.ORT.land, bp.ORT.region, bp.ORT.eigen = land, region, True


def frei(klasse, mhz, art="digital", bw=50, breite=3_000):
    return bp.genehmigung(klasse, mhz * 1e6, mhz * 1e6 + breite, bw, art) is None


@pytest.mark.parametrize("ruf,land,heimisch", [
    ("G0ABC", "G", True), ("2E0ABC", "G", True), ("W1AW", "K", True), ("VE3ABC", "VE", True), ("VK2ABC", "VK", True),
    ("JA1ABC", "JA", True), ("DO6SJR/P", "DL", True), ("G/DO6SJR", "G", False), ("W1AW/VE3", "VE", False)])
def test_eigenes_land_oder_gast(ruf, land, heimisch):
    p, _, e = baender.orte(ruf)
    assert (p, e) == (land, heimisch)


def test_usa():
    eigen("K", 2)
    assert frei("K:Amateur Extra", 14.010, "cw") and not frei("K:General", 14.010, "cw")
    assert frei("K:General", 14.074) and not frei("K:Technician", 14.074)
    assert frei("K:Technician", 28.074) and not frei("K:Technician", 28.6, "sprache", 2_700)
    assert frei("K:Technician", 28.4, "sprache", 2_700) and not frei("K:Technician", 28.4)     # 97.307(f)(10)
    assert frei("K:Technician", 7.030, "cw") and not frei("K:Technician", 7.074)               # 97.307(f)(9)
    assert frei("K:Advanced", 14.180, "sprache", 2_700) and not frei("K:General", 14.180, "sprache", 2_700)
    assert not frei("K:Amateur Extra", 14.100, "sprache", 2_700)                               # Sprache erst ab 14,150
    assert not frei("K:Amateur Extra", 14.200)                                                 # Daten nur bis 14,150
    assert not frei("K:Novice", 144.174) and frei("K:Novice", 223.5, "sprache", 11_000, 11_000)
    assert not frei("K:Amateur Extra", 144.050) and frei("K:Amateur Extra", 144.050, "cw")


def test_kanada_australien_japan_uk():
    eigen("VE", 2)
    assert not frei("VE:Basic", 14.074) and frei("VE:Basic", 50.313) and frei("VE:Basic with Honours or Morse", 14.074)
    assert not frei("VE:Advanced", 10.136, bw=2_700)                                           # 30 m höchstens 1 kHz
    eigen("VK", 3)
    assert frei("VK:Foundation", 7.074) and not frei("VK:Foundation", 14.074) and not frei("VK:Foundation", 50.313)
    assert frei("VK:Standard", 14.074) and not frei("VK:Standard", 10.136) and frei("VK:Advanced", 10.136)
    eigen("JA", 3)
    assert frei("JA:1st Class", 14.074) and not frei("JA:3rd Class", 14.074) and not frei("JA:4th Class", 10.136)
    assert frei("JA:3rd Class", 18.1) and not frei("JA:4th Class", 18.1)
    assert frei("JA:3rd Class", 7.01, "cw") and not frei("JA:4th Class", 7.01, "cw")
    eigen("G", 1)
    assert not frei("G:Foundation", 5.363)
    assert frei("G:Intermediate", 1296.174) and not frei("G:Foundation", 1296.174)
    assert frei("G:Foundation", 14.074) and not frei("G:Foundation", 5_760)


def test_klassen_stimmen_mit_laenderliste():
    """Japan: dieselben Bereiche wie in der CEPT-Länderliste (bis 10,5 GHz)."""
    from hamtoolbox.geraete import gastland
    liste = [(a, b) for a, b in gastland.baender("JA", "A") if b <= 10_500_000_000]
    assert [(z.von, z.bis) for z in lk._JA] == liste


def test_alte_einstellung_und_fremde_klasse():
    eigen("K", 2)
    assert frei("A", 14.010, "cw") and not frei("E", 14.074)          # A → höchste, E → niedrigste Klasse
    assert "choose your licence class for USA" in bp.genehmigung("VK:Standard", 14.074e6, 14.077e6, 50, "digital")
    assert lk.passend("DL", "K:General") == "N" and lk.passend("DL", "K:Amateur Extra") == "A"


def test_gast_mit_nationaler_klasse():
    bp.ORT.land, bp.ORT.region, bp.ORT.eigen = "OE", 1, False
    assert frei("K:Amateur Extra", 14.074) and frei("G:Full", 14.074)
    assert frei("K:General", 3.573) and not frei("K:General", 7.074)          # CEPT-Novize (05)06
    assert "no guest privileges on record" in bp.genehmigung("K:Technician", 14.074e6, 14.077e6, 50, "digital")


def test_eigenes_land_ohne_tabelle():
    eigen("F", 1)
    assert frei("A", 14.074) and not frei("A", 14.5)
    assert "not on record" in bp.genehmigung("E", 14.074e6, 14.077e6, 50, "digital")
    eigen("HB", 1)
    assert sender.sendebewertung(Band("20 m", "FT8", 14_074_000), "A") == (True, "")


def test_engere_klasse():
    assert pm.engere_klasse("K:General", "K:Amateur Extra") == "K:General"
    assert pm.engere_klasse("A", "K:Technician") == "K:Technician" and pm.engere_klasse("K:General", "E") == "E"
    assert pm.engere_klasse("A", "E") == "E"


def test_hauptfenster_und_profildialog(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    from hamtoolbox.ui import profil_dialog as pd
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    QApplication.instance() or QApplication([])
    assert pd.heimat("W1AW") == "K" and pd.heimat("G/DO6SJR") == "DL" and pd.heimat("") == "DL"
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.station.klasse = "W1AW", "FN31", "K:Technician"
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    assert (bp.ORT.land, bp.ORT.region, bp.ORT.eigen) == ("K", 2, True)
    assert "USA: Technician" in f._ort_text and "guest" not in f._ort_text
    d = pd.ProfilDialog(e, [])
    seite = next(s for s in d.findChildren(pd._Stationen))
    assert seite.klasse.currentText() == "Technician" and seite.klasse.count() == 5
    for text in ("", "D", "DO6SJR"):
        seite.ruf.setText(text)
        seite._klassen()
    assert seite.klasse.currentText() == "Class N"
    seite.ruf.setText("W1AW")
    seite._klassen()
    assert seite.klasse.currentText() == "Technician"                 # beim Tippen nicht verloren
    f.close()
