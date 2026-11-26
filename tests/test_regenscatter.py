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


def test_dialog():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.ui.regenscatter_dialog import RegenscatterDialog
    d = RegenscatterDialog("JO31JF")
    d.gegen.setText("JN49EK")
    d._mitte()
    assert d.zelle.text() and "Azimut" in d.ergebnis.text() and "S/N" in d.ergebnis.text()
    d.zelle.setText("Unsinnort XYZ")
    assert "eingeben" in d.ergebnis.text()
