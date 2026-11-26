"""Rain Scatter 3 cm (experimentell): Geometrie zur Regenzelle und Pegelabschätzung."""

import math

import pytest

from hamtoolbox.dienste.standort import maidenhead_to_latlon as loc
from hamtoolbox.modi import regenscatter as rs


def test_geometrie():
    a, b = loc("JO31JF"), loc("JN49EK")
    z = rs.mitte(a, b)
    e = rs.berechnen(a, b, z, hoehe_km=3.0)
    assert e.a.entfernung_km == pytest.approx(e.b.entfernung_km, rel=1e-6)            # Mitte: symmetrisch
    assert abs(((e.a.azimut - e.b.azimut) % 360) - 180) < 2                            # gegenüber
    d = e.grosskreis_km / 2                                                            # 4/3-Erde: Absenkung d²/2kR
    soll = math.degrees(math.atan((3.0 - d ** 2 / (2 * rs.ERDRADIUS_KM * rs.K_FAKTOR)) / d))
    assert e.a.erhebung == pytest.approx(soll, abs=0.05) and e.sichtbar
    assert e.streuwinkel < 10                                                         # nahezu Vorwärtsstreuung
    senkrecht = rs.blick(*a, *a, 3.0)
    assert senkrecht.erhebung == pytest.approx(90.0) and senkrecht.entfernung_km == pytest.approx(3.0)


def test_pegel_und_horizont():
    a, b = loc("JO31JF"), loc("JN49EK")
    z = rs.mitte(a, b)
    e45, e35 = rs.berechnen(a, b, z, dbz=45), rs.berechnen(a, b, z, dbz=35)
    assert e45.pegel_dbm - e35.pegel_dbm == pytest.approx(10.0)                      # Z linear im Pegel
    assert rs.berechnen(a, b, z, leistung_w=100).pegel_dbm - e45.pegel_dbm == pytest.approx(10.0)
    assert e45.rauschen_dbm == pytest.approx(-174 + 10 * math.log10(2500) + 2)
    assert e45.volumen_km3 <= math.pi / 4 * 10 ** 2 * 6 + 1e-6                        # höchstens die Zelle
    fern = rs.berechnen(loc("JO31JF"), loc("JN58TD"), loc("JN49EK"), hoehe_km=0.5)    # Zelle tief und weit weg
    assert not fern.sichtbar


def test_ansicht():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.ui.regenscatter_ansicht import RegenscatterAnsicht
    d = RegenscatterAnsicht("JO31JF")
    d.gegen.setText("JN49EK")
    d._mitte()
    assert d.zelle.text() and "Azimut" in d.ergebnis.text() and "S/N" in d.ergebnis.text()
    d.zelle.setText("Unsinnort XYZ")
    assert "eingeben" in d.ergebnis.text()


@pytest.mark.parametrize("band, modus, reiter, cw", [("3 cm|Q65-30C", "Q65-30C", True, False),
                                                    ("3 cm|CW", "CW", False, True),
                                                    ("2 m|Q65-60A", "Q65-60A", False, False)])
def test_reiter_im_arbeitsplatz(tmp_path, monkeypatch, band, modus, reiter, cw):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.dienste.baender import Band
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        name = band.split("|")[0]
        f._reiter_fuer(modus, name)
        i = f.reiter.indexOf(f._regen_seite)
        assert f.reiter.isTabVisible(i) is reiter and f.reiter.tabText(i) == "Rain Scatter"
        assert f._regen_platz_cw.isVisibleTo(f._ap["cw"]) is cw
        assert f.regen.parent() is (f._regen_platz_cw if cw else f._regen_seite)
        assert f.regen.eigen.text() == "JO31JF"
        f.bedienung.dx_loc.setText("JN49EK")
        assert f.regen.gegen.text() == "JN49EK"
        if reiter or cw:
            if reiter:
                f.reiter.setCurrentWidget(f._regen_seite)
            monkeypatch.setattr(type(f.kopf), "aktuelles_band",
                                property(lambda self: Band(name, modus, 10_368_200_000)))
            assert f._log_vorgaben(modus).prop_mode == "RS"
        f.rs_aktion.setChecked(False)                          # abschaltbar
        assert not f.reiter.isTabVisible(i) and not f._regen_platz_cw.isVisibleTo(f._ap["cw"])
    finally:
        f.close()


def test_regenradar_adressen():
    from hamtoolbox.dienste import regenradar as rr
    a = rr.ausschnitt_um([(51.2, 6.8), (49.4, 8.7)])
    assert a.lat_min < 49.4 and a.lat_max > 51.2 and a.lon_min < 6.8 and a.lon_max > 8.7
    u = rr.karten_url(a, 900, 700)
    assert "request=GetMap" in u and "crs=EPSG%3A4326" in u and "Radar_wn-product" in u
    assert f"bbox={a.lat_min:.4f}%2C{a.lon_min:.4f}" in u                     # WMS 1.3.0: Breite zuerst
    assert "GetFeatureInfo" in rr.wert_url(50.0, 7.0)


def test_karte_klick_und_bild(monkeypatch):
    """Radarbild (ohne Netz: Ersatzbild) anzeigen, Klick wählt die Zelle und übernimmt die dBZ."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import regenradar as rr
    from hamtoolbox.ui import regenscatter_ansicht as ra
    bild = QImage(90, 70, QImage.Format.Format_RGBA8888)
    bild.fill(QColor("#00c000"))
    puffer = QByteArray()
    io = QBuffer(puffer)
    io.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(io, "PNG")
    monkeypatch.setattr(rr, "karte", lambda a, b, h: bytes(puffer))
    monkeypatch.setattr(rr, "reflektivitaet", lambda lat, lon: (41.6, "16:40"))
    d = ra.RegenscatterAnsicht("JO31JF")
    d.gegen.setText("JN49EK")
    d.radar_laden()
    for _ in range(200):                                       # Hintergrund-Thread abwarten
        app.processEvents()
        if d._radar_stand is not None:
            break
        import time
        time.sleep(0.01)
    assert d._radar_stand is not None and d.karte.bild.image.shape[:2] == (70, 90)
    assert "geladen" in d.radar_text.text()
    d._karte_geklickt(50.3, 7.7)
    for _ in range(200):
        app.processEvents()
        if d.dbz.value() == 42:
            break
        import time
        time.sleep(0.01)
    assert d.dbz.value() == 42 and d.zelle.text() == ra.latlon_to_maidenhead(50.3, 7.7) and "42 dBZ" in d.radar_text.text()
    assert len(d.karte.punkte.data) == 3                       # eigen, Gegenstation, Zelle


def test_karte_ohne_netz():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui.regenscatter_ansicht import RegenscatterAnsicht
    d = RegenscatterAnsicht("JO31JF")
    d.radar_laden()
    for _ in range(200):
        app.processEvents()
        if "nicht erreichbar" in d.radar_text.text():
            break
        import time
        time.sleep(0.01)
    assert "nicht erreichbar" in d.radar_text.text() and "Azimut" not in d.ergebnis.text()


def test_rainviewer_kacheln(monkeypatch):
    """Außerhalb des DWD-Gebiets: RainViewer-Kacheln (ohne Netz: Ersatzkacheln), Klick ohne dBZ-Abfrage."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import regenradar as rr
    from hamtoolbox.ui import regenscatter_ansicht as ra
    assert rr.im_dwd_gebiet([(51.2, 6.8), (49.4, 8.7)]) and not rr.im_dwd_gebiet([(51.2, 6.8), (50.85, 4.35)])
    z, liste = rr.kacheln_fuer(rr.Ausschnitt(50.0, 3.0, 52.0, 7.0))
    assert z == 7 and len(liste) <= 16
    r = rr.kachel_rand(*liste[0], z)
    assert r.lat_min < r.lat_max and r.lon_max - r.lon_min == 360 / 2 ** 7
    bild = QImage(256, 256, QImage.Format.Format_RGBA8888)
    bild.fill(QColor(0, 0, 0, 0))
    puffer = QByteArray()
    io = QBuffer(puffer)
    io.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(io, "PNG")
    monkeypatch.setattr(rr, "rainviewer", lambda a: ([(rr.kachel_rand(64, 42, 7), bytes(puffer))] * 2, "16:50"))
    d = ra.RegenscatterAnsicht("JO31JF")
    d.gegen.setText("JO20ft")                                  # Brüssel: außerhalb des DWD-Gebiets
    d.radar_laden()
    for _ in range(200):
        app.processEvents()
        if d._radar_stand is not None:
            break
        import time
        time.sleep(0.01)
    assert d._radar_quelle == "rainviewer" and len(d.karte._kacheln) == 2 and "RainViewer" in d.radar_text.text()
    d._karte_geklickt(50.9, 5.0)
    assert d.zelle.text() and "von Hand" in d.radar_text.text()
