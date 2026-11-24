"""Kopfleiste: Betriebsart und Band getrennt, Reiter je Betriebsart, große Frequenzanzeige."""

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent


def _fenster():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "20 m|FT8"
    return app, Hauptfenster(e, ntp_pruefen=False)


def test_familie():
    from hamtoolbox.ui.kopfleiste import familie
    assert [familie(m) for m in ("Q65-60D", "JT65C", "OLIVIA-8-250", "MSK144-30", "FREEDV", "PACKET", "FT8")] == \
        ["Q65", "JT65", "Olivia", "MSK144", "FreeDV", "Packet", "FT8"]


def test_betriebsart_filtert_baender_und_reiter():
    _app, f = _fenster()
    k = f.kopf
    assert k.modus.currentText() == "FT8" and k.aktuelles_band.schluessel == "20 m|FT8"
    allgemein = (f._seite_ba, f._kombi, f._seite_wf, f.karte)
    assert f.reiter.currentWidget() in allgemein          # FT8: ein allgemeiner Reiter bleibt stehen
    assert not f.reiter.isTabVisible(f.reiter.indexOf(f.jtty))
    # Wechsel auf PSK31: gleiches Band bevorzugt, Reiter PSK/RTTY/Olivia
    k.modus.setCurrentText("PSK31")
    assert k.aktuelles_band.modus == "PSK31" and k.aktuelles_band.name == "20 m"
    assert f.reiter.currentWidget() is f.klartext and f.reiter.isTabVisible(f.reiter.indexOf(f.klartext))
    assert not f.reiter.isTabVisible(f.reiter.indexOf(f.hell))
    assert k._sichtbar and all(b.modus == "PSK31" for b in k._sichtbar)
    # Varianten erscheinen in der Bandauswahl (Q65)
    k.modus.setCurrentText("Q65")
    assert any("Q65-" in k.band.itemText(i) for i in range(k.band.count()))
    # DATV: kein Band, eigener Reiter
    k.modus.setCurrentText("DATV")
    assert not k.band.isEnabled() and f.reiter.currentWidget() is f.datv
    k.modus.setCurrentText("FT8")                          # aus einem Betriebsart-Reiter: Band Activity + Wasserfall
    assert f.reiter.currentWidget() is f._kombi and f.reiter.isTabVisible(f.reiter.indexOf(f.karte))
    assert not f.reiter.isTabVisible(f.reiter.indexOf(f.datv))
    f.close()


def test_frequenzanzeige():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.ui.frequenz import FrequenzAnzeige
    QApplication.instance() or QApplication([])
    w = FrequenzAnzeige()
    w.setValue(14.074)
    werte = []
    w.valueChanged.connect(werte.append)
    w.resize(w.sizeHint())
    w.grab()                                          # zeichnen: Felder der Ziffern entstehen
    r = next(r for r, s in w._felder if s == 3)       # 1-kHz-Stelle
    pos = QPointF(r.center())
    w.wheelEvent(QWheelEvent(pos, pos, QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                             Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert abs(w.value() - 14.075) < 1e-9 and werte
    w._wahl = 0
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    w.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier))
    assert abs(w.value() - 14.074999) < 1e-9
    w.eingabe_oeffnen()
    w._eingabe.setText("2320,065")
    w._eingabe_fertig()
    assert abs(w.value() - 2320.065) < 1e-9
