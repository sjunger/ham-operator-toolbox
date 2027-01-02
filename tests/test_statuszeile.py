"""Fußzeile: lange Meldungen umbrechen statt abschneiden."""


def test_lange_meldung_wird_umgebrochen():
    from PySide6.QtWidgets import QApplication, QLabel, QMainWindow
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui.statuszeile import Statuszeile
    f = QMainWindow()
    f.setStatusBar(Statuszeile(f))
    sb = f.statusBar()
    sb.addPermanentWidget(QLabel("Standard: DO6SJR"))
    f.resize(500, 300)
    f.show()

    def zeigen(text, ms=0):
        sb.showMessage(text, ms)
        for _ in range(4):
            app.processEvents()
        m = sb._meldung
        assert m.height() >= m.heightForWidth(m.width()) - 1
        assert sb.height() >= m.height()
        return m
    hoch = zeigen("kurz").height()
    text = "3 cm CW (experimental): Dial 10368.050000 MHz – CW beacon, brief, outside the beacon segment"
    m = zeigen(text)
    assert m.height() > hoch and m.text() == text == sb.currentMessage() and m.toolTip() == ""
    m = zeigen("wort " * 200)
    assert m.text().endswith("…") and m.toolTip() == "wort " * 200
    assert zeigen("kurz", 30).height() == hoch
    from PySide6.QtTest import QTest
    for _ in range(300):        # im Gesamtlauf kann ein Durchlauf wegen übrig gebliebener Testfenster lange dauern
        QTest.qWait(50)
        if not sb.currentMessage():
            break
    assert sb.currentMessage() == ""
    f.close()
