"""Airplane Scatter: Geometrie, Sichtbarkeit, Doppler, Vorhersage, ADS-B-Quellen, Reiter."""

import time

import pytest

from hamtoolbox.himmel import flugscatter as fs

A = fs.Station(51.229, 6.771)        # Düsseldorf
B = fs.Station(48.146, 11.583)       # München


def test_geometrie():
    d = fs.entfernung_m(A.lat, A.lon, B.lat, B.lon)
    assert 485_000 < d < 492_000
    lat, lon = fs.vorwaerts(A.lat, A.lon, fs.richtung(A.lat, A.lon, B.lat, B.lon), d)
    assert abs(lat - B.lat) < 0.01 and abs(lon - B.lon) < 0.01
    m = fs.mittelpunkt(A, B)
    q, l = fs.quer_laengs(A, B, *m)
    assert q < 50 and l == pytest.approx(0.5, abs=0.01)
    seitlich = fs.vorwaerts(*m, (fs.richtung(A.lat, A.lon, B.lat, B.lon) + 90) % 360, 10_000)
    assert fs.quer_laengs(A, B, *seitlich)[0] == pytest.approx(10_000, rel=0.02)


def test_funkhorizont_fuer_10_km_hoehe():
    # 4/3-Erdradius: Horizont für 10 km Höhe ≈ √(2·k·R·h) ≈ 412 km
    nah = fs.vorwaerts(A.lat, A.lon, 90, 350_000)
    fern = fs.vorwaerts(A.lat, A.lon, 90, 450_000)
    assert fs.hoehenwinkel(A, *nah, 10_000) > 0 > fs.hoehenwinkel(A, *fern, 10_000)


def _flug(lat, lon, kurs, t0, geschw=240.0, kat="A5"):
    return fs.Flugzeug("abc123", "TEST1", lat, lon, 11_000, geschw, kurs, t0, "B789", kat)


def test_doppler_vorzeichen():
    t0 = 1_800_000_000.0
    r = fs.richtung(A.lat, A.lon, B.lat, B.lon)
    m = fs.mittelpunkt(A, B)
    # quer über den Pfad in der Mitte: Summe der Wege ändert sich kaum
    quer = _flug(*m, (r + 90) % 360, t0)
    assert abs(fs.doppler_hz(quer, A, B, t0, 1296e6)) < 20
    # vom Pfad weg (seitlich versetzt, weiter wegfliegend): Wege werden länger → negativer Doppler
    p = fs.vorwaerts(*m, (r + 90) % 360, 30_000)
    weg = _flug(*p, (r + 90) % 360, t0)
    assert fs.doppler_hz(weg, A, B, t0, 1296e6) < -50


def test_durchgang_quer_ueber_die_mitte():
    t0 = 1_800_000_000.0
    r = fs.richtung(A.lat, A.lon, B.lat, B.lon)
    m = fs.mittelpunkt(A, B)
    start = fs.vorwaerts(*m, (r - 90) % 360, 60_000)               # 60 km neben dem Pfad, fliegt darauf zu
    f = _flug(*start, (r + 90) % 360, t0)
    dg = fs.durchgaenge([f], A, B, 1296e6, jetzt=t0, horizont_s=900, schritt_s=5, max_quer_km=25)
    assert len(dg) == 1
    d = dg[0]
    assert d.beginn - t0 == pytest.approx((60_000 - 25_000) / 240, abs=10)
    assert d.dauer == pytest.approx(50_000 / 240, abs=15) and d.quer_km < 1.5
    assert d.laengs == pytest.approx(0.5, abs=0.03) and d.guete > 0.8
    assert abs(d.bester - (t0 + 60_000 / 240)) < 10
    # kleines Flugzeug, niedriger (6 km; in 3 km stünde es über der Mitte schon unter dem Horizont): schlechtere Güte
    k = fs.Flugzeug("def456", "D-ABCD", *start, 6_000, 60, (r + 90) % 360, t0, "C172", "A1")
    dk = fs.durchgaenge([k], A, B, 1296e6, jetzt=t0, horizont_s=1500, schritt_s=5)
    assert dk and dk[0].guete < 0.1


def test_adsb_lol_und_sbs():
    daten = {"now": 1_800_000_000_000, "ac": [
        {"hex": "4d00da", "flight": "LGL4601 ", "lat": 49.73, "lon": 6.26, "alt_baro": 8075, "gs": 237.3,
         "track": 311.4, "seen_pos": 1.5, "t": "DH8D", "category": "A2"},
        {"hex": "3c0001", "lat": 50.0, "lon": 8.5, "alt_baro": "ground", "gs": 5},
        {"hex": "3c0002", "alt_baro": 30000}]}
    fl = fs.aus_adsb_lol(daten)
    assert len(fl) == 1 and fl[0].ruf == "LGL4601" and fl[0].kategorie == "A2"
    assert fl[0].hoehe_m == pytest.approx(8075 * 0.3048) and fl[0].geschw_ms == pytest.approx(237.3 * 0.514444)
    assert fl[0].zeit == pytest.approx(1_800_000_000 - 1.5)
    q = fs.SbsQuelle()
    jetzt = time.time()
    q.zeile("MSG,1,1,1,4CA123,1,2026/11/25,12:00:00.000,2026/11/25,12:00:00.000,RYR1AB,,,,,,,,,,,", jetzt)
    q.zeile("MSG,3,1,1,4CA123,1,2026/11/25,12:00:00.000,2026/11/25,12:00:00.000,,36000,,,50.1,8.6,,,0,0,0,0", jetzt)
    q.zeile("MSG,4,1,1,4CA123,1,2026/11/25,12:00:00.000,2026/11/25,12:00:00.000,,,450,90,,,0,,,,,", jetzt)
    liste = q.liste(jetzt=jetzt)
    assert len(liste) == 1 and liste[0].ruf == "RYR1AB" and liste[0].hoehe_m == pytest.approx(36000 * 0.3048)
    assert liste[0].kurs == 90 and liste[0].geschw_ms == pytest.approx(450 * 0.514444)


def test_reiter_im_hauptfenster():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "23 cm|Q65-30A"
    e.flugscatter.gegen_locator = "JN58td"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    sichtbar = lambda: f.reiter.isTabVisible(f.reiter.indexOf(f.flug))
    assert sichtbar() and f.flug.f_hz == pytest.approx(1296.1665e6, abs=1e3)
    jetzt = time.time()
    a, b = f.flug.stationen()
    r = fs.richtung(a.lat, a.lon, b.lat, b.lon)
    start = fs.vorwaerts(*fs.mittelpunkt(a, b), (r - 90) % 360, 40_000)
    f.flug.flugzeuge = [fs.Flugzeug("abc123", "TEST1", *start, 11_000, 240, (r + 90) % 360, jetzt, "B789", "A5")]
    f.flug.rechnen()
    assert f.flug.tabelle.rowCount() == 1 and f.flug.tabelle.item(0, 3).text() == "TEST1"
    f.flug.tabelle.selectRow(0)
    assert f.flug.gewaehlt == "abc123" and "TEST1" in f.flug.richtungen.text()
    f.kopf.modus.setCurrentText("PSK31")
    assert not sichtbar()
    f.close()
