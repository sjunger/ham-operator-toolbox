"""Sporadic-E: Sprunggeometrie, foEs-Abschätzung, Öffnung aus Empfangsberichten, Reiter bei FT8/FT4/Q65."""

import calendar
import math
import time

import pytest

from hamtoolbox.himmel import es


def test_sprunggeometrie():
    # größter Sprung bei flacher Abstrahlung: ≈ 2350 km (h = 110 km)
    assert 2300 < es.EIN_SPRUNG_MAX_KM < 2400
    beta, phi = es.winkel(es.EIN_SPRUNG_MAX_KM)
    assert abs(beta) < 0.5 and abs(phi - math.degrees(math.asin(es.R_KM / (es.R_KM + es.H_KM)))) < 0.5
    # kürzer → steiler, kleinerer Sekantenfaktor
    assert es.winkel(1000)[0] > es.winkel(2000)[0]
    assert es.sprung_faktor(1000) < es.sprung_faktor(2000) < es.sprung_faktor(2300)
    # Faustregeln: 6 m über einen ganzen Sprung braucht foEs ≈ 9–10 MHz, 2 m ≈ 26–28 MHz
    assert 8.5 < es.foes_fuer(50.3) < 10 and 25 < es.foes_fuer(144.2) < 28.5
    assert es.muf(es.foes_fuer(50.3)) == pytest.approx(50.3)
    assert [es.sprungart(d) for d in (500, 1500, 3000, 6000)] == ["kurz", "1 Sprung", "2 Sprünge", "mehrfach"]


def test_klimatologie():
    sommer = calendar.timegm((2026, 6, 25, 8, 30, 0))       # 10:30 MESZ-nah (Ortszeit nach Länge 10° O)
    winter = calendar.timegm((2026, 3, 1, 2, 0, 0))
    assert es.saison(sommer) > 0.9 and es.saison(winter) < 0.1
    assert es.tageszeit(sommer, 10) > 0.8 and es.tageszeit(winter, 10) < 0.3
    assert es.aussicht(sommer).startswith("good") and es.aussicht(winter).startswith("hardly")
    # Südhalbkugel um ein halbes Jahr versetzt
    assert es.saison(sommer, breite=-35) < 0.3


def test_oeffnung_aus_berichten():
    jetzt = time.time()
    def b(km, richtung, t=60, f=50.313):
        return es.Bericht(jetzt - t, f"X{km}", "JN00", -5, f, km, richtung, 0, 0)
    berichte = [b(1200, 200), b(1800, 210), b(400, 90), b(1500, 190, t=3000)]
    o = es.auswerten(berichte, jetzt)
    assert o.anzahl == 2 and o.bereich == (1200, 1800)
    assert 195 < o.richtung < 215
    assert o.foes == pytest.approx(es.foes_mindestens(50.313, 1200))
    assert "6 m" in o.offen and "2 m" not in o.offen
    assert es.auswerten([b(400, 90)], jetzt).anzahl == 0
    assert b(400, 90).foes == 0.0                              # zu nah: keine Aussage
    assert b(3000, 90).foes == pytest.approx(es.foes_mindestens(50.313, 1500))   # zwei Sprünge


def test_es_reiter_bei_ft8_auf_6m():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "6 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    sichtbar = lambda: f.reiter.isTabVisible(f.reiter.indexOf(f.es))
    assert sichtbar() and f.es.f_mhz == pytest.approx(50.313, abs=0.01)
    f.es.bericht(time.time() - 30, -8, "EA7XX", "IM87", 50.313)
    assert f.es.oeffnung.anzahl == 1 and "6 m" in f.es.oeffnung.offen
    assert [f.es.unter.tabText(i) for i in range(f.es.unter.count())] == ["Operation", "Antenna", "Sked"]
    f.kopf.band.setCurrentIndex(f.kopf.band.findData(next(b.schluessel for b in f.kopf._sichtbar if b.name == "20 m")))
    assert not sichtbar()
    f.kopf.band.setCurrentIndex(f.kopf.band.findData(next(b.schluessel for b in f.kopf._sichtbar if b.name == "2 m")))
    assert sichtbar()
    f.es_aktion.setChecked(False)
    assert not sichtbar() and not f.e.sitzung.es_reiter
    f.es_aktion.setChecked(True)
    f.kopf.modus.setCurrentText("PSK31")
    assert not sichtbar()
    f.close()
