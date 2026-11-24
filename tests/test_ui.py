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


def test_senden_ueber_datei_senke(app, tmp_path):
    """Enable Tx mit Datei-Senke als Sender (FT4 auf 13 cm): Aussendung im richtigen Slot, ALL.TXT, dekodierbar."""
    from hamtoolbox.dienste import alltxt
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.modi.ftx import FtxDecoder
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'tx'}", "senden", "Datei-Senke"))
    e.sitzung.sender = e.geraete[0].kennung
    e.sitzung.band = "13 cm|FT4"
    from PySide6.QtWidgets import QMessageBox
    meldungen = []
    for name in ("information", "warning"):
        setattr(QMessageBox, name, staticmethod(lambda *a, **k: meldungen.append(a[2])))
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|FT4")
    f.bedienung.tx_hz.setValue(1000)
    f.bedienung.setze_tx_index(5)
    f.bedienung.enable_tx.setChecked(True)
    ende = time.time() + 25
    while time.time() < ende and "Tx " not in f.bedienung.sendezustand.text():
        app.processEvents()
        time.sleep(0.05)
    zustand = f.bedienung.sendezustand.text()
    f.bedienung.enable_tx.setChecked(False)
    f.halt_tx()
    assert zustand.startswith("Tx "), (zustand, meldungen)
    assert " Tx FT4" in alltxt.datei().read_text() and "CQ DO6SJR JO31" in alltxt.datei().read_text()
    y, rate, mitte = lade_iq(tmp_path / "tx.sigmf-meta")
    assert mitte == 2_320_076_000  # Dial 2320,075 + 1000 Hz, Senke ohne Ablage
    from scipy import signal as sp
    z = sp.resample_poly(y, 1, 4)
    beginn = int(np.argmax(np.abs(z) > 0.1)) - int(0.5 * 12_000)
    t = np.arange(len(z)) / 12_000
    audio = np.real(z * np.exp(2j * np.pi * 1000 * t))[max(0, beginn):]
    res = FtxDecoder().dekodiere(audio, "FT4")
    assert [d.text for d in res] == ["CQ DO6SJR JO31"]
    f.close()


def test_sendepegel_aus_einstellungen(app):
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.geraete.append(konfiguration.Geraet("senke:/tmp/x", "senden", "S", 0.0, {"txvga": 17}))
    e.sitzung.sender = "senke:/tmp/x"
    f = Hauptfenster(e, ntp_pruefen=False)
    assert f.bedienung.txvga.value() == 17
    f.bedienung.txvga.setValue(12)
    assert e.geraet("senke:/tmp/x").verstaerkung["txvga"] == 12
    f.close()


def test_jtty_senden_ueber_datei_senke(app, tmp_path):
    """Reiter JTTY: Text senden → Datei-Senke enthält ein JTTY-Signal, das der Empfänger dekodiert."""
    from hamtoolbox.modi import jtty
    if not jtty.verfuegbar():
        pytest.skip("libjttyc nicht gebaut")
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'jtty'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|JTTY"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|JTTY")
    f.bedienung.tx_hz.setValue(1500)
    f.jtty._vorlage(jtty.VORLAGEN[0])           # F1: CQ %M CQ
    ende = time.time() + 15
    while time.time() < ende and not f.jtty.zustand.text().startswith("Gesendet"):
        app.processEvents()
        time.sleep(0.05)
    assert f.jtty.zustand.text() == "Gesendet: CQ DO6SJR CQ"
    y, rate, mitte = lade_iq(tmp_path / "jtty.sigmf-meta")
    from scipy import signal as sp
    z = sp.resample_poly(y, 1, 4)
    a = np.real(z * np.exp(2j * np.pi * 1500 * np.arange(len(z)) / 12_000))
    erg = []
    r = jtty.JttyEmpfaenger(erg.append, f0=1500.0)
    r.zufuehren(np.concatenate([np.zeros(12_000), a, np.zeros(24_000)]) + 1e-3, 1_800_000_000.0)
    ende = time.time() + 8
    while time.time() < ende and not any(m.fertig for m in erg):
        time.sleep(0.1)
    r.beenden()
    assert any(m.fertig and m.text == "CQ DO6SJR CQ" for m in erg)
    f.close()


def test_cw_bake_ueber_datei_senke(app, tmp_path):
    """CW-Bake: Kennung in Morse + Träger; die Hüllkurve in der Datei-Senke entspricht der Tastung."""
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.modi import cw
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'bake'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|CW"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|CW")
    f._bake = dict(text="DE DO6SJR", modus="CW-25-1", audio=800.0, rest=1)
    f._bake_senden()
    ende = time.time() + 20
    while time.time() < ende and f.bedienung.sendezustand.text() != "Bake beendet":
        app.processEvents()
        time.sleep(0.05)
    assert f.bedienung.sendezustand.text() == "Bake beendet"
    y, rate, mitte = lade_iq(tmp_path / "bake.sigmf-meta")
    an = (np.abs(y) > 0.45).astype(int)
    soll = (cw.huellkurve("DE DO6SJR", cw.modus_aus_name("CW-25-1"), rate) > 0.5).astype(int)
    # Tastflanken vergleichen (die allgemeine 20-ms-Ein-/Ausblendung verschiebt nur die erste Flanke)
    ist_f, soll_f = np.flatnonzero(np.diff(an)), np.flatnonzero(np.diff(soll))
    assert len(ist_f) == len(soll_f) + 1          # in der Datei endet zusätzlich der Träger
    ist_f = ist_f[:-1]
    assert np.max(np.abs(np.diff(ist_f)[1:] - np.diff(soll_f)[1:])) <= 0.002 * rate
    # Kennung: Tastelemente D=3, E=1, D=3, O=3, 6=5, S=3, J=4, R=3 → 25, dazu der Träger
    assert (len(soll_f) + 1) // 2 == 25 + 1
    f.close()


def test_tune_traeger_unter_dial(app, tmp_path):
    """Tune: Dauerträger 500 Hz unter der Dial-Frequenz, beendet sich selbst bzw. mit Halt Tx."""
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'tune'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|FT8")
    f.bedienung.tune.setChecked(True)
    assert f.aussendung.auftrag.modus == "TUNE" and f.aussendung.auftrag.signal_hz == 2_320_064_500
    ende = time.time() + 4
    while time.time() < ende:
        app.processEvents()
        time.sleep(0.05)
    f.halt_tx()
    ende = time.time() + 5
    while time.time() < ende and f.bedienung.sendezustand.text() != "Tune beendet":
        app.processEvents()
        time.sleep(0.05)
    assert not f.bedienung.tune.isChecked()
    y, rate, mitte = lade_iq(tmp_path / "tune.sigmf-meta")
    z = y[np.abs(y) > 0.45]
    f_ist = np.angle(np.sum(z[1:] * np.conj(z[:-1]))) * rate / (2 * np.pi)
    assert abs(mitte + f_ist - 2_320_064_500) < 2
    f.close()


def test_schliessen_mit_uebergebenen_einstellungen_schreibt_keine_datei(app):
    """Regression (24.11.2026): Ein Fenster mit übergebenen Einstellungen darf beim Schließen nicht die
    Einstellungsdatei des Nutzers überschreiben; beim normalen Start (aus der Datei geladen) schon."""
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    datei = konfiguration.datei()
    assert not datei.exists()
    f = Hauptfenster(konfiguration.Einstellungen(), ntp_pruefen=False)
    f.close()
    assert not datei.exists()
    f = Hauptfenster(ntp_pruefen=False)
    f.close()
    assert datei.exists()
