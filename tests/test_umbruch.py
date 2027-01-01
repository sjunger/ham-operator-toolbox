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
