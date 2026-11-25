"""Wasserfall: Rufzeichen-Beschriftung, Doppelklick wählt Station, kombinierter Reiter."""

import numpy as np


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_beschriftung_wandert_und_doppelklick():
    _app()
    from hamtoolbox.ui.wasserfall import Ansicht
    a = Ansicht("Hz", 50)
    x = np.linspace(0, 5000, 100)
    a.zeige(x, np.full(100, -100.0, np.float32))
    a.beschriften(1234.0, "CQ DL1ABC", "cq", daten="dekodierung")
    gewaehlt = []
    a.station_gewaehlt.connect(gewaehlt.append)
    for _ in range(10):
        a.zeige(x, np.full(100, -100.0, np.float32))
    item, _x, _z, _d = a.beschriftungen[0]
    assert item.pos().y() == 10
    a.doppelklick(1250.0, 12.0)                  # nahe genug (3 % von 5000 Hz = 150 Hz)
    assert gewaehlt == ["dekodierung"]
    a.doppelklick(3000.0, 12.0)                  # weit daneben: nichts
    assert gewaehlt == ["dekodierung"]
    for _ in range(45):
        a.zeige(x, np.full(100, -100.0, np.float32))
    assert a.beschriftungen == []                # aus dem Bild gelaufen


def test_hauptfenster_kombi_reiter_und_station(tmp_path):
    app = _app()
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.modi.ablauf import SlotErgebnis
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    f = Hauptfenster(e, ntp_pruefen=False)
    kombi = f.reiter.indexOf(f._kombi)
    assert [f.reiter.tabText(i) for i in range(5)] == ["Band Activity", "Band Activity + Wasserfall", "Wasserfall",
                                                       "Karte", "Meteor-Scatter"]
    f.reiter.setCurrentIndex(kombi)
    app.processEvents()
    assert f.wasserfall.parent() is f._kombi and f.activity.parent() is f._kombi
    f.reiter.setCurrentIndex(f.reiter.indexOf(f._seite_wf))
    assert f.wasserfall.parent() is f._seite_wf
    f.reiter.setCurrentIndex(f.reiter.indexOf(f._seite_ba))
    assert f.activity.parent() is f._seite_ba
    # Dekodierung → Beschriftung im Wasserfall; Doppelklick übernimmt die Station
    import time

    from hamtoolbox.modi.ftx import Dekodierung
    jetzt = float(int(time.time() // 15 * 15))
    d = Dekodierung(snr_db=-5, dt=0.1, freq_hz=1500.0, methode="", korrigiert=0, sync=10.0, sender="DL1ABC",
                    gerufen="CQ", locator="JO62", art="cq", text="CQ DL1ABC JO62", slot_beginn=jetzt)
    f._ergebnis(SlotErgebnis(modus="FT8", beginn=jetzt, dekodierungen=[d], rechenzeit_s=0.1, drift_hz_s=0.0,
                             fuellung=1.0))
    b = f.wasserfall.schmal.beschriftungen
    assert b and b[-1][0].toPlainText() == "CQ DL1ABC"
    f.wasserfall.schmal.station_gewaehlt.emit(b[-1][3])
    assert f.bedienung.dx_ruf.text() == "DL1ABC" and f.bedienung.rx_hz.value() == 1500
    f.close()


def test_kombi_beim_start_beide_sichtbar(tmp_path):
    """Startet die App im kombinierten Reiter, hat Band Activity trotzdem Höhe."""
    import time

    app = _app()
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.sitzung.reiter = 1
    f = Hauptfenster(e, ntp_pruefen=False)
    f.resize(1400, 860)
    f.show()
    ende = time.time() + 2
    while time.time() < ende:
        app.processEvents()
    assert f.reiter.currentWidget() is f._kombi
    groessen = f._kombi.sizes()
    assert min(groessen) >= 120 and f.activity.isVisible() and f.wasserfall.isVisible(), groessen
    f.close()
