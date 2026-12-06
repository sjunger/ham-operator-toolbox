"""Sendeschalter überleben den Neustart, Periodenbalken rot beim Senden, Bandwechsel nimmt den CAT-Transceiver mit."""
import pytest


@pytest.fixture
def fenster(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui import hauptfenster as hf
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "20 m|FT8"
    e.sitzung.hold_tx, e.sitzung.tx_gerade, e.sitzung.auto_seq = True, False, False
    f = hf.Hauptfenster(e, ntp_pruefen=False)
    yield hf, f, e
    f.close()


def test_sendeschalter_aus_der_sitzung(fenster, tmp_path):
    from hamtoolbox.dienste import konfiguration
    _hf, f, e = fenster
    b = f.bedienung
    assert b.hold.isChecked() and b.ungerade.isChecked() and not b.auto_seq.isChecked()
    b.hold.setChecked(False)
    b.gerade.setChecked(True)
    b.auto_seq.setChecked(True)
    f.close()
    assert (e.sitzung.hold_tx, e.sitzung.tx_gerade, e.sitzung.auto_seq) == (False, True, True)
    pfad = tmp_path / "einstellungen.json"
    e.sitzung.hold_tx = True
    konfiguration.speichere(e, pfad)
    neu = konfiguration.lade(pfad)
    assert (neu.sitzung.hold_tx, neu.sitzung.tx_gerade, neu.sitzung.auto_seq) == (True, True, True)


def test_periodenbalken_rot_beim_senden(fenster):
    _hf, f, _e = fenster
    f.kopf.takt(15.0, True)
    assert "#d32f2f" in f.kopf.periode.styleSheet()
    f.kopf.takt(15.0, False)
    assert f.kopf.periode.styleSheet() == ""


@pytest.mark.parametrize("kennung, startet", [("cat:Yaesu FTX-1", True), ("hackrf:0", False)])
def test_bandwechsel_startet_cat_empfang(fenster, monkeypatch, kennung, startet):
    from PySide6.QtWidgets import QApplication
    _hf, f, _e = fenster
    gesehen = []
    f.kopf.empfang_umschalten.disconnect()
    f.kopf.empfang_umschalten.connect(gesehen.append)
    monkeypatch.setattr(f.kopf.empfaenger, "currentData", lambda *a: kennung)
    monkeypatch.setattr(f, "isVisible", lambda: True)              # nur im sichtbaren Fenster
    f._band(f.kopf.aktuelles_band)
    QApplication.processEvents()
    assert gesehen == ([True] if startet else [])


def test_vorlieben_der_arbeitsplaetze_ueberleben_neustart(fenster):
    hf, f, e = fenster
    f.cwa.wpm.setValue(22)
    f.hoera.agc.setChecked(False)
    f.sstv.modus.setCurrentIndex(f.sstv.modus.count() - 1)
    modus = f.sstv.modus.currentText()
    f.wasserfall.breit_knopf.setChecked(True)
    f.close()
    f2 = hf.Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f2.cwa.wpm.value() == 22 and not f2.hoera.agc.isChecked()
        assert f2.sstv.modus.currentText() == modus and f2.wasserfall.breit_knopf.isChecked()
        assert "packet_auto_ack" not in e.sitzung.bedienelemente      # sendet von selbst: nicht merken
    finally:
        f2.close()


def test_menue_oeffnet_log_ordner(fenster, monkeypatch, tmp_path):
    from PySide6.QtGui import QDesktopServices
    _hf, f, _e = fenster
    geoeffnet = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: geoeffnet.append(url.toLocalFile()) or True)
    aktion = next(a for a in f.menuBar().actions()[0].menu().actions() if a.text() == "Open log directory")
    aktion.trigger()
    from pathlib import Path
    assert geoeffnet and Path(geoeffnet[0]).resolve().is_relative_to(tmp_path.resolve())   # Windows: C:/… statt C:\…
