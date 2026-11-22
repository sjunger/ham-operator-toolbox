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


def test_dekodierung_ende_zu_ende(app, tmp_path):
    """FT8 in einer I/Q-Datei mit Slotbezug → Empfangskette → Band Activity, RX Frequency, Karte, ALL.TXT."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from test_ftx import signal

    from hamtoolbox.dienste import alltxt
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    rate, dial = 250_000.0, 2_320_065_000.0
    t0 = (time.time() // 15 - 4) * 15          # ein vergangener Slotbeginn
    z12 = signal("CQ DL1ABC JO62", ton0=1200.0, snr_db=-5)   # Basisband 12 kS/s, Dial = 0
    from scipy import signal as sp
    z = sp.resample_poly(z12, 125, 6)[: int(15.5 * rate)]
    z = (z * np.exp(2j * np.pi * 25_000 / rate * np.arange(len(z)))).astype(np.complex64)  # Dial bei +25 kHz
    z = np.concatenate([z, np.zeros(int(1.0 * rate), np.complex64)])
    np.save(tmp_path / "ft8.npy", z)
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    kennung = f"datei:{tmp_path / 'ft8.npy'}?rate=250000&f={dial - 25_000:.0f}&t0={t0}&echtzeit=0&schleife=0"
    e.geraete.append(konfiguration.Geraet(kennung, "empfang", "FT8-Datei"))
    e.sitzung.empfaenger = kennung
    f = Hauptfenster(e, ntp_pruefen=False)
    f.bedienung.rx_hz.setValue(1200)
    f.kopf.start.setChecked(True)
    ende = time.time() + 20
    while time.time() < ende and f.activity.liste.rowCount() < 2:
        app.processEvents()
        time.sleep(0.02)
    texte = [f.activity.liste.item(r, 4).text() for r in range(f.activity.liste.rowCount())
             if f.activity.liste.item(r, 4)]
    assert "CQ DL1ABC JO62" in texte
    assert f.bedienung.rx_liste.rowCount() == 1           # liegt auf der RX-Frequenz
    assert "DL1ABC" in f.karte.gehoert
    assert "CQ DL1ABC JO62" in alltxt.datei().read_text()
    # Doppelklick übernimmt die Gegenstation
    zeile = next(r for r in range(f.activity.liste.rowCount())
                 if f.activity.liste.item(r, 4) and f.activity.liste.item(r, 4).text() == "CQ DL1ABC JO62")
    f.activity.liste._doppel(zeile, 0)
    assert f.bedienung.dx_ruf.text() == "DL1ABC" and f.bedienung.dx_loc.text() == "JO62"
    assert f.bedienung.tx_text[0].text() == "DL1ABC DO6SJR JO31"
    f.close()
