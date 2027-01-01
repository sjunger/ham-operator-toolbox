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
    assert frei("JA:3rd Class", 7.01, "cw") and not frei("JA:4th Class", 7.01, "cw") and not frei("JA:1st Class", 7.01)
    eigen("G", 1)
    assert not frei("G:Foundation", 5.363)
    assert frei("G:Intermediate", 1296.174) and not frei("G:Foundation", 1296.174)
    assert frei("G:Foundation", 14.074)


def test_uk_nach_ofcom_heft():
    """OFW611 vom 21.02.2024, Anhang 1: volle Tabelle C bis 10,5 GHz, Abweichungen in A und B."""
    c = [(135.7, 137.8), (472, 479), (1810, 2000), (3500, 3800), (5258.5, 5264), (5276, 5284), (5288.5, 5292), (5298, 5307),
         (5313, 5323), (5333, 5338), (5354, 5358), (5362, 5374.5), (5378, 5382), (5395, 5401.5), (5403.5, 5406.5), (7000, 7200),
         (10100, 10150), (14000, 14350), (18068, 18168), (21000, 21450), (24890, 24990), (28000, 29700), (50000, 52000),
         (70000, 70500), (144000, 146000), (430000, 440000), (1240000, 1325000), (2310000, 2350000), (2390000, 2450000),
         (3400000, 3410000), (5650000, 5680000), (5755000, 5765000), (5820000, 5850000), (10000000, 10125000),
         (10225000, 10475000)]
    assert [(a / 1e3, b / 1e3) for a, b in _vereint(lk.finde("G:Full").zeilen) if b < 11e9] == c
    eigen("G", 1)
    for mhz, grund, mittel in ((5_760, True, True), (5_651, True, True), (5_825, True, True), (5_840, False, True),
                               (5_700, False, False), (3_405, False, True), (0.474, False, False), (2_395, False, True),
                               (24_100, False, False), (24_010, False, True), (10_480, False, False), (10_368, True, True)):
        assert (frei("G:Foundation", mhz), frei("G:Intermediate", mhz)) == (grund, mittel), mhz


def _vereint(zeilen):
    aus = []
    for z in sorted(zeilen, key=lambda z: z.von):
        if aus and z.von <= aus[-1][1]:
            aus[-1][1] = max(aus[-1][1], z.bis)
        else:
            aus.append([z.von, z.bis])
    return [tuple(x) for x in aus]


def test_japan_baender_wie_laenderliste():
    """Ränder der Abschnitte zusammen: dieselben Bereiche wie in der CEPT-Länderliste (bis 10,5 GHz)."""
    from hamtoolbox.geraete import gastland
    assert _vereint(lk._JA) == [(a, b) for a, b in gastland.baender("JA", "A") if b <= 10_500_000_000]


@pytest.mark.parametrize("mhz,art,bw,geht", [
    (14.074, "digital", 50, True), (14.060, "digital", 50, False), (14.060, "cw", 100, True),
    (14.200, "sprache", 2_700, True), (14.200, "digital", 6_000, False),
    (10.136, "digital", 50, True), (10.130, "sprache", 2_700, False), (10.110, "digital", 50, False),
    (0.1365, "digital", 50, True), (0.1365, "digital", 500, False), (1.84, "digital", 50, True), (1.82, "digital", 50, False),
    (1.9085, "sprache", 2_700, False), (50.313, "digital", 50, True), (50.05, "sprache", 2_700, False),
    (52.0, "sprache", 16_000, True), (144.46, "digital", 50, True), (144.3, "sprache", 16_000, False),
    (144.64, "digital", 16_000, True), (145.0, "sprache", 16_000, True), (145.0, "digital", 16_000, False),
    (145.0, "sprache", 2_700, False), (433.0, "fmdv", 9_000, True), (430.05, "digital", 50, False), (1295.0, "sprache", 16_000, True)])
def test_japan_je_abschnitt(mhz, art, bw, geht):
    """Bekanntmachung 80/2023 in der Fassung von Juli 2025."""
    eigen("JA", 3)
    assert frei("JA:1st Class", mhz, art, bw, max(bw, 100)) is geht


def test_japan_schmale_aussendung_im_breitbandigen_abschnitt():
    eigen("JA", 3)
    assert "wider than 3 kHz" in bp.genehmigung("JA:1st Class", 145.0e6, 145.0027e6, 2_700, "sprache")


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
    assert "USA: Technician" in f._profil_anzeige.toolTip()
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


def test_japan_eigene_frequenzen_senden():
    eigen("JA", 3)
    ja = [b for b in baender.lade_text(baender.vorlage_text()) if b.laender == ("JA",)]
    assert {(b.basis, b.modus) for b in ja} >= {(x, m) for x in ("2 m", "70 cm", "23 cm") for m in ("FT8", "FT4")}
    for b in ja:
        for klasse in ("JA:1st Class", "JA:4th Class"):
            assert sender.sendebewertung(b, klasse, False) == (True, ""), (b.schluessel, klasse)


@pytest.mark.parametrize("locator,geht", [
    ("IO91wm", False), ("IO91", False), ("JO01", False), ("JO02", False),       # London; Felder, die in den Kreis reichen
    ("IO91hm", False), ("IO91dm", True), ("IO81xo", True), ("IO83", True), ("IO93", True), ("", False), ("JO02af", False)])
def test_uk_london(locator, geht):
    for heimisch, klasse in ((True, "G:Full"), (False, "A")):                     # auch Gäste
        bp.ORT.land, bp.ORT.region, bp.ORT.eigen, bp.ORT.locator = "G", 1, heimisch, locator
        assert frei(klasse, 431.5) is geht and frei(klasse, 430.9) and frei(klasse, 432.174)
        assert frei(klasse, 430.999) is geht                                       # reicht in den Abschnitt
    bp.ORT.land, bp.ORT.locator = "GM", ""
    assert lk.oertliche_sperre("GM", "", 431.5e6, 431.6e6) is None and lk.oertliche_sperre("DL", "", 431.5e6, 431.6e6) is None
