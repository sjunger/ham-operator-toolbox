"""Höchste erlaubte Leistung je Band und Klasse (geraete/leistungsgrenzen.py) und ihre Anzeige in der Kopfzeile."""

import pytest

from hamtoolbox.geraete import bandplan, landesklassen, sicherheit
from hamtoolbox.geraete import leistungsgrenzen as lg


@pytest.mark.parametrize("mhz, klasse, text", [
    (1.84, "A", "750 W PEP"), (1.86, "A", "75 W PEP"), (1.95, "E", "10 W PEP"), (5.357, "A", "9.14 W ERP"),
    (10.136, "A", "150 W PEP"), (28.074, "N", "10 W ERP"), (50.313, "A", "750 W PEP"), (50.5, "A", "25 W PEP"),
    (144.174, "E", "75 W PEP"), (432.174, "N", "6.1 W ERP"), (1250.0, "A", "3.05 W ERP"), (1296.174, "E", "75 W PEP"),
    (2320.174, "E", "5 W PEP"), (10368.174, "A", "75 W PEP"), (14.074, "E", None), (70.154, "A", None)])
def test_deutschland(mhz, klasse, text):
    g = lg.grenze(mhz * 1e6, klasse)
    assert (g.text if g else None) == text


def test_deutschland_wochenende_und_gaeste():
    assert lg.grenze(1.86e6, "A", wochenende=True).watt == 750 and lg.grenze(1.95e6, "E", wochenende=True).watt == 100
    assert lg.grenze(1.84e6, "E", wochenende=True).watt == 100
    assert lg.grenze(144.1e6, "K:General").watt == 75                      # CEPT-Novize als Gast
    assert lg.grenze(144.1e6, "K:Technician") is None


@pytest.mark.parametrize("land, klasse, mhz, text, mehr", [
    ("ON", "A", 14.074, "1500 W PEP", 0), ("ON", "E", 14.074, "100 W PEP", 0), ("G", "A", 144.174, "1000 W PEP", 0),
    ("G", "E", 144.174, None, 0), ("K", "A", 7.06, "1500 W PEP", 0), ("K", "E", 144.174, "1500 W PEP", 0),
    ("VK", "A", 144.174, "120 W PEP", 400), ("VE", "A", 14.074, "750 W PEP", 2250), ("VE", "E", 14.074, None, 0),
    ("HA", "E", 14.2, "200 W PEP", 0), ("OK", "A", 1296.174, None, 0), ("JA", "A", 14.074, None, 0), ("QQ", "A", 14.074, None, 0)])
def test_gaeste_nach_der_darc_liste(land, klasse, mhz, text, mehr):
    """Gast mit CEPT-Klasse: Leistung aus der CEPT-Länderliste des DARC; ohne Gastrecht oder Angabe nichts."""
    g = lg.grenze(mhz * 1e6, klasse, land)
    assert (g.text if g else None) == text and (g.mit_bewilligung if g else 0) == mehr
    if mehr:
        assert lg.bewerten(g, mehr) == "pruefen" and lg.bewerten(g, mehr * 1.1) == "hoch" and "Up to" in g.hinweis


def test_darc_liste_ist_vollstaendig_gelesen():
    from hamtoolbox.geraete import gastland
    for name, d in gastland._liste()["laender"].items():
        for k in ("voll", "novice"):
            assert len(d[k]) == len(d["watt_" + k]) == len({tuple(b) for b in d[k]}), name
            assert all(a < b for a, b in d[k]), name
            assert all(w is None or (w[0] > 0 and w[1] in (lg.PEP, lg.ERP, lg.EIRP) and (not w[2] or w[2] > w[0]))
                       for w in d["watt_" + k]), name


@pytest.mark.parametrize("land, klasse, mhz, traeger, text", [
    ("K", "Amateur Extra", 14.074, False, "1500 W PEP"), ("K", "General", 10.12, True, "200 W PEP"),
    ("K", "Technician", 28.1, False, "200 W PEP"), ("K", "Technician", 50.313, False, "1500 W PEP"),
    ("K", "Technician", 14.074, False, None), ("K", "Novice", 1280.0, False, "5 W PEP"), ("K", "Novice", 223.0, False, "25 W PEP"),
    ("K", "General", 5.357, False, "9.15 W ERP"), ("K", "General", 5.332, False, "100 W ERP"),
    ("K", "General", 0.4742, False, "5 W EIRP"),
    ("VE", "Advanced", 14.074, False, "2250 W PEP"), ("VE", "Basic", 144.39, True, "190 W carrier"),
    ("VE", "Basic", 144.174, False, "560 W PEP"), ("VK", "Foundation", 7.074, False, "10 W PEP"),
    ("VK", "Standard", 14.074, False, "30 W mean"), ("VK", "Advanced", 10.136, False, "120 W mean"),
    ("G", "Full", 1.95, False, "32 W PEP"), ("G", "Full", 50.313, False, "1000 W PEP"), ("G", "Full", 51.5, False, "100 W PEP"),
    ("G", "Foundation", 144.174, False, "25 W PEP"), ("G", "Intermediate", 430.5, False, "40 W ERP"),
    ("G", "Foundation", 10368.174, False, "1 W PEP"), ("G", "Foundation", 1296.174, False, None),
    ("JA", "4th Class", 7.041, False, "10 W PEP"), ("JA", "4th Class", 430.51, False, "20 W PEP"),
    ("JA", "3rd Class", 50.313, False, "50 W PEP"), ("JA", "1st Class", 14.074, False, None)])
def test_andere_laender(land, klasse, mhz, traeger, text):
    g = lg.grenze(mhz * 1e6, f"{land}:{klasse}", land, True, traeger=traeger)
    assert (g.text if g else None) == text


@pytest.mark.parametrize("land", ["K", "VE", "VK", "G", "JA"])
def test_jede_erlaubte_frequenz_hat_eine_grenze(land):
    """Kein Loch zwischen Bandtabelle und Leistungstabelle (Japan, 1. Klasse: keine Grenze im Erlass)."""
    for k in landesklassen.land(land).klassen:
        for z in k.zeilen:
            g = lg.grenze((z.von + z.bis) / 2, f"{land}:{k.name}", land, True)
            assert (g is None) == (land == "JA" and k.name == "1st Class"), (k.name, z)
    for b in bandplan.AFUV:
        for klasse in b.klassen:
            assert (lg.grenze((b.von + b.bis) / 2, klasse) is None) == (b.von == 70_150_000), (b, klasse)


@pytest.mark.parametrize("land, klasse, mhz, text", [
    ("OE", "A", 0.137, "1 W ERP"), ("OE", "A", 14.074, "200 W PEP"), ("OE", "A", 1.9, "100 W PEP"), ("OE", "E", 3.573, "100 W PEP"),
    ("OE", "E", 14.074, None), ("OE", "A", 439.5, None), ("OE", "A", 1296.174, "10 W PEP"), ("OE", "A", 10368.174, "10000 W EIRP"),
    ("OE", "A", 2320.174, "200 W PEP"), ("HB", "A", 14.074, "1000 W PEP"), ("HB", "A", 0.4742, "5 W EIRP"),
    ("HB", "A", 50.313, "100 W PEP"), ("HB", "A", 70.154, "25 W ERP"), ("HB", "E", 144.174, "50 W PEP"), ("HB", "E", 21.074, "100 W PEP"),
    ("HB", "E", 7.074, None), ("HB", "A", 24048.2, "10 W PEP"), ("F", "A", 14.074, "500 W PEP"), ("F", "A", 28.074, "250 W PEP"),
    ("F", "A", 144.174, "120 W PEP"), ("F", "A", 5.357, "15 W EIRP"), ("F", "E", 144.174, None), ("PA", "A", 14.074, "400 W PEP"),
    ("PA", "A", 0.4742, "100 W PEP"), ("PA", "A", 50.313, "30 W PEP"), ("PA", "A", 51.5, "30 W PEP"), ("PA", "E", 7.074, "100 W PEP"),
    ("PA", "E", 432.174, "25 W PEP"), ("PA", "A", 1296.174, "120 W PEP"), ("PA", "N", 144.174, None)])
def test_cept_laender(land, klasse, mhz, text):
    """Gilt für Einheimische und Gäste (das Recht des Gastlands)."""
    for eigen in (False, True):
        g = lg.grenze(mhz * 1e6, klasse, land, eigen)
        assert (g.text if g else None) == text


@pytest.mark.parametrize("land", ["OE", "HB", "F", "PA"])
def test_cept_laender_ohne_loch(land):
    from hamtoolbox.geraete import gastland
    for klasse in "AE":
        for a, b in gastland.baender(land, klasse) or ():
            for hz in (a, (a + b) / 2, b - 1e6 if b > 439e6 and b < 441e6 else b):
                assert lg.grenze(hz, klasse, land), (klasse, hz)


def test_australien_am_fernsehen():
    assert lg.grenze(434.25e6, "VK:Advanced", "VK", True, am_tv=True).text == "400 W PEP"
    assert lg.grenze(434.25e6, "VK:Advanced", "VK", True).text == "120 W mean"
    assert lg.grenze(434.25e6, "VK:Standard", "VK", True, am_tv=True).text == "30 W mean"


def test_oesterreich_mit_bewilligung():
    """Über 200 W nur mit höherer Leistungsstufe: prüfen statt „zu hoch“, und nur für die volle Klasse."""
    a, e = lg.grenze(3.573e6, "A", "OE"), lg.grenze(3.573e6, "E", "OE")
    assert [lg.bewerten(a, w) for w in (200, 400, 1000, 1500)] == ["ok", "pruefen", "pruefen", "hoch"]
    assert lg.bewerten(e, 200) == "hoch" and not e.hinweis
    assert "15 dBd" in lg.grenze(144.1e6, "A", "OE").hinweis
    assert lg.bewerten(lg.grenze(10.136e6, "A", "OE"), 400) == "hoch"


def test_bewerten():
    pep, erp = lg.Grenze(75, lg.PEP, ""), lg.Grenze(6.1, lg.ERP, "")
    assert [lg.bewerten(pep, w) for w in (0, 50, 75, 75.5, 100)] == ["", "ok", "ok", "ok", "hoch"]
    assert lg.bewerten(erp, 50) == "pruefen" and lg.bewerten(erp, 5) == "ok"


def test_anzeige_in_der_kopfzeile(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.dienste import profile as pm
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.klasse = "DO6SJR", "E"
    e.geraete = [konfiguration.Geraet("cat:port=x", "senden", "X6200", 0.0, {}),
                 konfiguration.Geraet("hackrf:1", "senden", "HackRF", 0.0, {},
                                      {"2 m": {"freigegeben": True, "pep_dbm": 10.0, "anteile": []}})]
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        k = f.kopf

        def waehle(modus, band):
            k.modus.setCurrentText(modus)
            k.band.setCurrentIndex(next(i for i in range(k.band.count()) if (z := k._zeile(i)) and z.name == band))

        def sender(kennung):
            k.sender.setCurrentIndex(k.sender.findData(kennung))
        sender("cat:port=x")
        waehle("FT8", "2 m")
        assert k.leistung_marke.text() == "max 75 W PEP" and "not known" in k.leistung_marke.toolTip()
        pm.ausruestung_profil(e).leistung_w = 100.0
        f._profil_uebernehmen()
        assert k.leistung_marke.text() == "100 W > max 75 W PEP" and "Reduce it" in k.leistung_marke.toolTip()
        waehle("FT8", "10 m")
        assert k.leistung_marke.text() == "max 100 W PEP"
        # HackRF: Leistung aus dem Messprotokoll, nicht aus dem Profil des Funkgeräts
        sender("hackrf:1")
        waehle("FT8", "2 m")
        assert k.leistung_marke.text() == "max 75 W PEP" and "10 mW" in k.leistung_marke.toolTip()
        sender("cat:port=x")
        assert k.leistung_marke.text().startswith("100 W")
        # EME: die dort eingetragene Leistung, nicht die des Profils
        e.eme.band, e.eme.leistung_w = 1, 50.0
        f.eme.setze_station(e.eme)
        f.eme.b_p.setValue(400.0)
        assert f.eme.leistung.text() == "400 W > max 75 W PEP" and "Reduce it" in f.eme.leistung.toolTip()
        f.eme.b_p.setValue(60.0)
        assert f.eme.leistung.text() == "max 75 W PEP"
        # DATV/ATV: die dort eingestellte Frequenz (Klasse E: 13 cm 5 W)
        f.datv.frequenz.setValue(2350.0)
        f.atv.frequenz.setValue(434.25)
        assert f.datv.leistung.text() == "100 W > max 5 W PEP" and f.atv.leistung.text() == "100 W > max 75 W PEP"
        f.datv.frequenz.setValue(2000.0)                                    # außerhalb der Bänder: keine Angabe
        assert not f.datv.leistung.isVisibleTo(f.datv)
        # kein Senden erlaubt oder nur Hören: keine Angabe
        waehle("FT8", "20 m")
        assert not k.leistung_marke.isVisibleTo(f)
        waehle("FT8", "2 m")
        monkeypatch.setattr(sicherheit.FREIGABE, "labor", True)
        f._leistung_zeigen()
        assert not k.leistung_marke.isVisibleTo(f)
    finally:
        monkeypatch.setattr(sicherheit.FREIGABE, "labor", False)
        f.close()
