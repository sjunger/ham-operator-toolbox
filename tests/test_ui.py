"""Oberfläche ohne Bildschirm (QT_QPA_PLATFORM=offscreen) mit Datei-Quelle als Empfänger."""

import time

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from hamtoolbox.dienste import konfiguration
from hamtoolbox.empfang import stoerlinien


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_stoerlinien():
    assert 2_320_000_000.0 in stoerlinien("hackrf", 2_319_000_000, 2_321_000_000)
    assert 5_760_000_000.0 in stoerlinien("esp32c5", 5_759_000_000, 5_761_000_000)


def test_hauptfenster_mit_datei(app, tmp_path):
    rate = 250_000.0
    dial = 2_320_065_000.0
    n = int(rate * 2)
    x = (0.3 * np.exp(2j * np.pi * (25_000 + 1500) / rate * np.arange(n))).astype(np.complex64)
    np.save(tmp_path / "ton.npy", x)
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    kennung = f"datei:{tmp_path / 'ton.npy'}?rate=250000&f={dial - 25_000:.0f}"
    e.geraete.append(konfiguration.Geraet(kennung, "empfang", "Testdatei"))
    e.sitzung.empfaenger = kennung
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    f = Hauptfenster(e, ntp_pruefen=False)
    assert f.kopf.aktuelles_band.schluessel == "13 cm|FT8"
    assert f.kopf.experimentell.isVisibleTo(f)
    assert f.bedienung.tx_text[5].text() == "CQ DO6SJR JO31"
    f.kopf.start.setChecked(True)
    assert f.empfang.laeuft
    ende = time.time() + 3
    while time.time() < ende:
        app.processEvents()
        time.sleep(0.02)
    assert f.wasserfall.schmal._x is not None, "Schmalband-Wasserfall hat keine Zeile bekommen"
    spitze = f.wasserfall.schmal._x[np.argmax(f.wasserfall.schmal.kurve.yData)]
    assert abs(spitze - 1500) < 15
    f.close()
    assert not f.empfang.laeuft
    gespeichert = konfiguration.lade()
    assert gespeichert.sitzung.band == "13 cm|FT8"
