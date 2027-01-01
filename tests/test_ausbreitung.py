"""Ausbreitungskarten: Formeln, Raster aus den Antworten der Dienste, Ansicht und Ladeverhalten (ohne Netz)."""
import json
import math
import time

import numpy as np
import pytest

from hamtoolbox.dienste import ausbreitung as ab


def _aurora_daten():
    return {"Observation Time": "2027-01-01T01:53:00Z", "Forecast Time": "2027-01-01T02:34:00Z",
            "coordinates": [[x, b, 40 if (x, b) == (350, 65) else 0] for x in range(360) for b in range(-90, 91)]}


def _glotec_daten():
    return {"time_tag": "2027-01-01T01:25:00Z", "features": [
        {"geometry": {"coordinates": [-177.5 + 5 * i, -88.75 + 2.5 * j]},
         "properties": {"NmF2": 1.24e12 if i < 36 else 1.24e10, "hmF2": 320.67}} for i in range(72) for j in range(72)]}


def _ort(grad_c_je_hpa=0.0, grund=0.0, n=ab.STUNDEN):
    """Ort mit Normalatmosphäre (6,5 K/km, 60 %) und wahlweise warmer, trockener Schicht ab 950 hPa."""
    t0 = 1_798_768_800
    def h(p):
        return 44330.8 * (1 - (p / 1013.25) ** 0.190263)
    s = {"time": [t0 + 3600 * i for i in range(n)], "surface_pressure": [1013.25] * n,
         "temperature_2m": [15.0] * n, "relative_humidity_2m": [60.0] * n}
    for p in ab.FLAECHEN:
        inv = grad_c_je_hpa and p <= 950
        s[f"geopotential_height_{p}hPa"] = [h(p)] * n
        s[f"temperature_{p}hPa"] = [15.0 - 6.5e-3 * h(p) + (8.0 if inv else 0.0)] * n
        s[f"relative_humidity_{p}hPa"] = [10.0 if inv else 60.0] * n
    return {"elevation": grund, "hourly": s}


def test_brechwert_und_gradient():
    # ITU-R P.453: 15 °C, 1013,25 hPa, 60 % → e ≈ 10,2 hPa, N ≈ 319
    assert float(ab.brechwert(15.0, 60.0, 1013.25)) == pytest.approx(319, abs=2)
    normal = ab.gradient_ort(_ort())
    assert normal.shape == (ab.STUNDEN,) and 30 < normal[0] < 60 and ab.tropo_stufe(normal[0]) == "normal"
    inversion = ab.gradient_ort(_ort(1.0))
    assert inversion[0] > 157 and ab.tropo_stufe(inversion[0]) == "ducting"
    assert np.isnan(ab.gradient_ort(_ort(grund=3000.0))).all()              # Hochgebirge: alle Flächen im Boden


def test_fehlende_werte_werden_nan():
    o = _ort()
    for p in ab.FLAECHEN:
        o["hourly"][f"temperature_{p}hPa"][3] = None
    g = ab.gradient_ort(o)
    assert math.isnan(g[3]) and math.isfinite(g[4])


def test_aurora_raster_und_kp(monkeypatch):
    kp = [{"time_tag": "2026-12-31T18:00:00", "Kp": 5.33}, {"time_tag": "2026-12-31T21:00:00", "Kp": None}]
    monkeypatch.setattr(ab, "_holen", lambda url: json.dumps(kp if url == ab.KP_URL else _aurora_daten()).encode())
    r = ab.aurora()
    assert r.werte.shape == (1, 181, 360) and r.laengen[0] == -180
    assert r.wert(65.0, -10.0) == 40.0 and r.wert(65.0, 10.0) == 0.0         # 350° Ost = 10° West
    assert r.zusatz["kp"][0] == 5.33
    assert r.zeiten == [1_798_770_840.0]


def test_muf(monkeypatch):
    # foF2 = 10 MHz, hmF2 = 320,67 km → M(3000) = 3,0 → 30 MHz
    assert float(ab.muf3000(np.array(1.24e12), np.array(320.67))) == pytest.approx(30.0, abs=0.01)
    liste = [{"url": ab.GLOTEC_PFAD + "alt.geojson"}, {"url": ab.GLOTEC_PFAD + "neu.geojson"}]
    geholt = []

    def holen(url):
        geholt.append(url)
        return json.dumps(liste if url == ab.GLOTEC_LISTE_URL else _glotec_daten()).encode()
    monkeypatch.setattr(ab, "_holen", holen)
    r = ab.muf()
    assert geholt[1].endswith("/neu.geojson")
    assert r.wert(51.0, -60.0) == pytest.approx(30.0, abs=0.01) and r.wert(51.0, 60.0) == pytest.approx(3.0, abs=0.01)
    assert ab.hoechstes_band(30.0) == "10 m" and ab.hoechstes_band(8.4) == "40 m" and ab.hoechstes_band(1.0) is None
    liste[-1]["url"] = "@example.org/x"                                     # fremde Adresse aus der Liste: nicht folgen
    with pytest.raises(ValueError):
        ab.muf()
    liste.clear()                                                           # NOAA schreibt die Liste gerade neu
    with pytest.raises(OSError, match="again in a minute"):
        ab.muf()


def test_tropo_anfrage_und_raster():
    b, x = ab.tropo_orte(51.4567, 6.8123)
    url = ab.tropo_url(b, x)
    assert "51.4" not in url and "6.81" not in url                         # genauer Standort geht nicht hinaus
    daten = [_ort(1.0 if i == 0 else 0.0) for i in range(len(b) * len(x))]
    r = ab.tropo_raster(daten, b, x)
    assert r.werte.shape == (ab.STUNDEN, 13, 13)
    assert r.wert(b[0], x[0]) > 157 and r.wert(51.0, 7.0) < 60
    assert r.wert(20.0, 7.0) is None                                        # außerhalb
    assert r.index(r.zeiten[0] + 3 * 3600 + 60) == 3
    with pytest.raises(ValueError):
        ab.tropo_raster(daten[:-1], b, x)
    b, x = ab.tropo_orte(-41.3, 178.0)                                      # Datumsgrenze: Abfrage in −180 … 180
    laengen = ab.tropo_url(b, x).split("longitude=")[1].split("&")[0].split(",")
    assert all(-180 <= float(v) < 180 for v in laengen)
    assert ab.tropo_raster(daten, b, x).wert(-41.0, -179.0) is not None


@pytest.fixture
def ansicht(monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui.ausbreitung_ansicht import AusbreitungsAnsicht
    aufrufe = []
    b, x = ab.tropo_orte(51.46, 6.8)
    tropo = ab.tropo_raster([_ort(1.0)] * 169, b, x)
    monkeypatch.setattr(ab, "tropo", lambda *o: aufrufe.append("tropo") or tropo)
    monkeypatch.setattr(ab, "muf", lambda: aufrufe.append("muf") or ab.muf_raster(_glotec_daten()))

    def aurora():
        aufrufe.append("aurora")
        raise OSError("down")
    monkeypatch.setattr(ab, "aurora", aurora)
    a = AusbreitungsAnsicht()
    a.resize(900, 700)

    def warten():
        ende = time.monotonic() + 5
        while a._laeuft and time.monotonic() < ende:
            app.processEvents()
            time.sleep(0.005)
        assert not a._laeuft
    yield a, aufrufe, warten
    a.close()
    a.deleteLater()
    app.processEvents()


def test_ansicht_laedt_nur_sichtbar_und_nach_band(ansicht):
    a, aufrufe, warten = ansicht
    a.setze_standort(51.46, 6.8)
    a.laden()
    assert aufrufe == []                                                    # Reiter nicht sichtbar: kein Netz
    a.show()
    warten()
    assert aufrufe == ["muf"] and a.bild.isVisible() and "10 m" not in a.erklaerung.text()
    assert "MUF" in a.stand.text() and "GloTEC" in a.quelle.text()
    a.setze_frequenz(7_074_000.0)
    a.laden()
    assert aufrufe == ["muf"]                                               # gleiche Karte, noch gültig
    a.setze_frequenz(144_174_000.0)
    warten()
    assert aufrufe == ["muf", "tropo"] and "ducting" in a.stand.text()
    assert "https://open-meteo.com/" in a.quelle.text() and not a.vorschau.isHidden()
    a.neu.click()
    assert aufrufe == ["muf", "tropo"] and "already up to date" in a.stand.text()
    a.setze_frequenz(50_313_000.0)
    warten()
    assert aufrufe[-1] == "aurora" and "could not be loaded: down" in a.stand.text() and not a.bild.isVisible()
    a.laden()
    assert aufrufe.count("aurora") == 1                                     # nach Fehler nicht sofort wieder


def test_einfaerbung_lage(ansicht):
    from hamtoolbox.ui.ausbreitung_ansicht import faerben
    bild, lage = faerben(ab.aurora_raster(_aurora_daten()), 0, 2)
    zeile = int((65.0 - lage.top()) / lage.height() * bild.shape[0])
    spalte = int((-10.0 - lage.left()) / lage.width() * bild.shape[1])
    assert lage.width() == pytest.approx(360.0) and bild[zeile, spalte, 3] > 0
    ys, xs = np.nonzero(bild[:, :, 3])
    assert abs(ys.mean() - zeile) < 2 and abs(xs.mean() - spalte) < 2       # nur dort gefärbt


def test_hochgebirge_ohne_daten_ist_grau():
    from hamtoolbox.ui.ausbreitung_ansicht import OHNE_DATEN, faerben
    b, x = ab.tropo_orte(47.0, 10.0)
    bild, _ = faerben(ab.tropo_raster([_ort(grund=3000.0 if i == 84 else 0.0) for i in range(169)], b, x), 0, 10)
    assert tuple(bild[59, 59]) == OHNE_DATEN and bild[5, 5, 3] == 0         # Mitte grau, Rand normal (ungefärbt)


def test_reiter_im_hauptfenster():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.sitzung.band = "DO6SJR", "JO31jf", "2 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    i = f.reiter.indexOf(f._ab_seite)
    assert f.reiter.isTabVisible(i) and f.ausbreitung.art == "tropo" and f.ausbreitung.ort is not None
    f.ab_aktion.setChecked(False)
    assert not f.reiter.isTabVisible(i) and not e.sitzung.ausbreitung_reiter
    f.close()


def test_karten_als_fenster_in_anderen_betriebsarten():
    """Bei CW gibt es keinen Reiter: Menüpunkt öffnet ein Fenster mit derselben Ansicht; Schließen bringt sie zurück."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.sitzung.band = "DO6SJR", "JO31jf", "2 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    f.show()
    i = f.reiter.indexOf(f._ab_seite)
    f.ausbreitung_zeigen()                                      # FT8: der Reiter
    assert f._ab_fenster is None and f.reiter.currentIndex() == i
    f._reiter_fuer("CW", "2 m")
    app.processEvents()
    assert not f.ausbreitung.isVisible()
    f.ausbreitung_zeigen()
    app.processEvents()
    assert f._ab_fenster.isVisible() and f.ausbreitung.isVisible() and f.ausbreitung.window() is f._ab_fenster
    f._reiter_fuer("FT8", "2 m")                                # zurück zu FT8: kein leerer Reiter
    assert not f.reiter.isTabVisible(i)
    f.ausbreitung_zeigen()                                      # Fenster bleibt, kommt nach vorn
    assert f._ab_fenster.isVisible()
    f._ab_fenster.close()
    assert f.reiter.isTabVisible(i) and f.ausbreitung.window() is f
    f.reiter.setCurrentIndex(i)
    app.processEvents()
    assert f.ausbreitung.isVisible()
    f.ab_aktion.setChecked(False)                               # Reiter abgeschaltet: auch bei FT8 als Fenster
    f.ausbreitung_zeigen()
    assert f._ab_fenster.isVisible()
    f._ab_fenster.close()
    assert not f.reiter.isTabVisible(i)
    f.ausbreitung.setze_frequenz(14e6)
    f._reiter_fuer("DATV", "")                                  # ohne Bandeintrag zählt die Frequenz dort
    assert f.ausbreitung.art == "tropo" and f.datv.frequenz.value() > 140
    f.ausbreitung_zeigen()
    f.close()                                                   # Hauptfenster nimmt das Kartenfenster mit
    assert not f._ab_fenster.isVisible()
