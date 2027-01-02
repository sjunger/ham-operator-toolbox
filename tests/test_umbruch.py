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
def test_meteor_und_sporadic_e(app, echte_schrift, es):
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


def test_zwei_spalten_mit_fester_mindestbreite(app):
    """Der Kompass hat eine feste Mindestbreite: zu schmal für beide nebeneinander heißt untereinander, nicht abschneiden."""
    from hamtoolbox.ui.umbruch import ZweiSpalten
    from PySide6.QtWidgets import QWidget
    links, rechts = QWidget(), QWidget()
    links.setMinimumSize(260, 100)
    rechts.setFixedHeight(100)
    w = ZweiSpalten(links, rechts)
    w.show()
    for breite in (300, 500, 700, 300):
        w.resize(breite, 400)
        for _ in range(4):
            app.processEvents()
        assert all(t.mapTo(w, t.rect().topRight()).x() <= w.viewport().width() for t in (links, rechts)), breite
        assert (links.x() != rechts.x()) == (breite == 700)
    w.close()


def test_rain_scatter(app, echte_schrift, monkeypatch):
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


def test_reiterleiste_zeigt_immer_alle_reiter(app):
    """Passen die Reiter nicht nebeneinander, brechen sie um; keiner verschwindet hinter Rollpfeilen."""
    from PySide6.QtWidgets import QWidget

    from hamtoolbox.ui.umbruch import UmbruchReiter
    r = UmbruchReiter()
    namen = ["Band Activity", "Band Activity + Waterfall", "Waterfall", "Map", "EME", "Airplane Scatter", "Propagation"]
    for n in namen:
        r.addTab(QWidget(), n)
    r.setTabVisible(3, False)
    r.show()
    leiste = r.tabBar()
    for breite, um in ((1400, False), (420, True), (1400, False), (420, True)):
        r.resize(breite, 500)
        for _ in range(4):
            app.processEvents()
        assert r.width() == breite and leiste.umgebrochen() == um and leiste._reihe.isVisible() == um
    knoepfe = [k for k in leiste._knoepfe if k.isVisible()]
    assert [k.text() for k in knoepfe] == [n for i, n in enumerate(namen) if i != 3]
    assert all(leiste.rect().contains(k.geometry()) and k.width() >= k.sizeHint().width() for k in knoepfe)
    assert r.currentWidget().mapTo(r, r.currentWidget().rect().topLeft()).y() >= leiste.height() - 2
    for k in knoepfe:
        k.click()
        assert r.tabText(r.currentIndex()) == k.text() and [x for x in knoepfe if x.isChecked()] == [k]
    r.setCurrentIndex(0)
    assert knoepfe[0].isChecked()
    r.setTabVisible(3, True)
    for _ in range(4):
        app.processEvents()
    assert leiste._knoepfe[3].isVisible()


def test_hoehe_gesichert_trotz_umbrechender_texte(app):
    from PySide6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget

    from hamtoolbox.ui.umbruch import hoehe_sichern
    w = QWidget()
    lay = QVBoxLayout(w)
    feld = QLineEdit()
    text = QLabel("long explanation " * 30)
    text.setWordWrap(True)
    lay.addWidget(feld)
    lay.addWidget(text)
    hoehe_sichern(w)
    w.show()
    w.resize(300, 50)
    for _ in range(4):
        app.processEvents()
    assert feld.height() >= feld.minimumSizeHint().height() and text.height() >= text.heightForWidth(text.width())


def test_flacher_wasserfall_ohne_ueberlagerte_texte(app):
    from hamtoolbox.ui.wasserfall import Ansicht
    a = Ansicht("Hz", 50)
    a.show()
    a.setze_marker("rx", 1500, "#5fd38d", "RX")
    for hoehe, sichtbar in ((400, True), (110, False), (400, True)):
        a.resize(800, hoehe)
        app.processEvents()
        assert a.marker["rx"].label.isVisible() == sichtbar
        assert a.wf.getAxis("bottom").label.isVisible() == sichtbar
