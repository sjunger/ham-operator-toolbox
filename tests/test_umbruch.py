"""Bedienzeilen brechen bei schmalem Fenster um, ohne Texte abzuschneiden."""

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _pruefen(app, w, breiten):
    from PySide6.QtWidgets import QAbstractButton, QAbstractSpinBox, QComboBox, QLabel, QWidget
    hoehen = []
    w.show()
    for breite in breiten:
        w.resize(breite, 800)
        for _ in range(4):
            app.processEvents()
        assert w.width() == breite                              # nichts erzwingt mehr Breite
        for t in w.findChildren(QWidget):
            if not isinstance(t, (QLabel, QAbstractButton, QComboBox, QAbstractSpinBox)) or not t.isVisible():
                continue
            if isinstance(t, QLabel) and not t.text():
                continue
            if t.maximumWidth() == 60:                          # Zeitknöpfe „−1 d“ … „+1 d“: bewusst schmal
                assert t.fontMetrics().horizontalAdvance(t.text()) <= t.width() - 16
                continue
            if isinstance(t, QLabel) and t.wordWrap():
                assert t.height() >= t.heightForWidth(t.width()) - 1, (breite, t.text())
            else:
                assert t.width() >= t.sizeHint().width() - 1, (breite, t)
            rechts = t.mapTo(w, t.rect().topRight()).x()
            assert rechts <= w.width(), (breite, t)
        hoehen.append(w.layout().itemAt(0).geometry().height())
    return hoehen


def test_wasserfall(app):
    from hamtoolbox.ui.wasserfall import Wasserfall
    w = Wasserfall(zeilen=20)
    w.info.setText("Beacon: +1234 Hz (smoothed +1234 Hz), S/N 23 dB")
    w.drift.setText("Drift: +12.3 Hz/s")
    schmal, breit, wieder = _pruefen(app, w, (360, 1200, 360))
    assert schmal > breit and wieder == schmal
    w.close()


def test_flugscatter(app, monkeypatch):
    from PySide6.QtWidgets import QBoxLayout
    from hamtoolbox.ui.flugscatter_ansicht import FlugscatterAnsicht
    monkeypatch.setattr(FlugscatterAnsicht, "holen", lambda self: None)
    w = FlugscatterAnsicht()
    w._takt.stop()
    w._hol.stop()
    w.setze_rotor(None)
    w.quelle.setCurrentIndex(2)                                 # mit Feldern für den eigenen Empfänger
    w.stand.setText("21:43:31 UTC · Network source not reachable (ConnectTimeout) · own receiver: 12")
    w.richtungen.setText("Midpoint: Az 153° El 3.1° (10 km altitude)   ·   DLH1234: Az 153° El 12.1°")
    schmal, breit = _pruefen(app, w, (420, 1700))
    assert schmal > breit
    assert w._mitte.direction() == QBoxLayout.Direction.LeftToRight
    w.close()


@pytest.mark.parametrize("es", [False, True])
def test_meteor_und_sporadic_e(app, es):
    from hamtoolbox.ui.meteor_ansicht import MeteorAnsicht
    w = MeteorAnsicht(es=es)
    w._takt.stop()
    w.setze_rotor(None)
    w.zeit.setText("2027-01-13 21:49 UTC  (shifted +288 h)")
    w.quelle.setText("Data: meteor-scatter.j-lab.io (2027-01-01)")
    w.gegen_loc.setText("IO91wm")
    assert w.minimumSizeHint().width() <= 480
    for i in range(w.unter.count()):
        w.unter.setCurrentIndex(i)
        schmal, breit = _pruefen(app, w, (480, 1300))
        assert schmal > breit
    w.close()


def test_rain_scatter(app, monkeypatch):
    from PySide6.QtCore import Qt
    from hamtoolbox.ui.regenscatter_ansicht import RegenscatterAnsicht
    monkeypatch.setattr(RegenscatterAnsicht, "radar_laden", lambda self: None)
    w = RegenscatterAnsicht("JO31")
    w.gegen.setText("JN58td")
    w.zelle.setText("JO40aa")
    w.radar_text.setText("Cell selected – RainViewer provides no dBZ values, reflectivity by hand")
    for breite, richtung in ((450, Qt.Orientation.Vertical), (1200, Qt.Orientation.Horizontal),
                             (450, Qt.Orientation.Vertical)):
        _pruefen(app, w, (breite,))
        assert w.teiler.orientation() == richtung
        legende = w._rechts.layout().itemAt(2).geometry()
        assert legende.top() >= w.karte.geometry().bottom()     # Legende nicht über der Karte
        assert legende.bottom() <= w._rechts.height()           # und nicht unten abgeschnitten
    w.setze_ausrichtung(True)                                   # im CW-Arbeitsplatz immer untereinander
    _pruefen(app, w, (1200,))
    assert w.teiler.orientation() == Qt.Orientation.Vertical
    w.close()


def test_js8_passt_in_schmales_fenster(app):
    from hamtoolbox.modi.js8 import protokoll
    from hamtoolbox.ui.js8_ansicht import Js8Ansicht
    w = Js8Ansicht(protokoll.Js8Einstellung())
    assert w.minimumSizeHint().width() <= 900


def test_eingabehinweise_ganz_lesbar(app):
    """Platzhaltertexte in schmalen Zeilen: das Feld ist mindestens so breit wie der Text."""
    from hamtoolbox.ui.dxcluster_ansicht import DXClusterFenster
    from hamtoolbox.ui.dxped_ansicht import DXpeditionFenster
    for w in (DXClusterFenster(), DXpeditionFenster()):
        assert w.suche.minimumWidth() > w.suche.fontMetrics().horizontalAdvance(w.suche.placeholderText())
