"""Profile: Stationsprofile mit eigenem Log und Logserver-Zugängen, Ausrüstungsprofile, Speichern und Laden."""

import pytest

from hamtoolbox.dienste import adif, konfiguration, profile as pm


@pytest.fixture(autouse=True)
def heim(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    yield tmp_path
    adif.LOGDATEI = ""


def _einstellungen():
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.station.klasse = "DO6SJR", "JO31JF", "E"
    e.station.anlage, e.station.antenne = "HackRF + PA", "Dipol"
    e.logserver.qrz_schluessel, e.logserver.qrz_auto = "geheim1", True
    pm.einrichten(e)
    return e


def test_einrichten_und_wechsel_mit_eigenem_log():
    e = _einstellungen()
    assert [p.name for p in e.stationsprofile] == ["Standard"] and adif.datei().name == "hamtoolbox_log.adi"
    pm.station_neu(e, "ON/DO6SJR", kopie_von="Standard")
    pm.station_wechseln(e, "ON/DO6SJR")
    assert adif.datei().name == "hamtoolbox_log_ON_DO6SJR.adi"
    assert e.station.rufzeichen == "DO6SJR" and e.logserver.qrz_schluessel == "geheim1"   # Kopie
    e.station.rufzeichen = "ON/DO6SJR"
    e.logserver.qrz_schluessel, e.logserver.qrz_auto = "geheim2", False
    e.contest.naechste_nr = 99
    pm.station_wechseln(e, "Standard")
    assert (e.station.rufzeichen, e.logserver.qrz_schluessel, e.logserver.qrz_auto) == ("DO6SJR", "geheim1", True)
    assert e.contest.naechste_nr == 1 and adif.datei().name == "hamtoolbox_log.adi"
    assert e.station.anlage == "HackRF + PA"                     # Anlage gehört zur Ausrüstung, bleibt
    pm.station_wechseln(e, "ON/DO6SJR")
    assert (e.station.rufzeichen, e.logserver.qrz_schluessel, e.contest.naechste_nr) == ("ON/DO6SJR", "geheim2", 99)
    with pytest.raises(ValueError):
        pm.station_loeschen(e, "ON/DO6SJR")                       # aktiv
    pm.station_loeschen(e, "Standard")
    with pytest.raises(ValueError):
        pm.station_loeschen(e, "ON/DO6SJR")                       # letztes


def test_ausruestung():
    e = _einstellungen()
    e.ausruestungsprofile.append(pm.Ausruestungsprofil("Portabel", "HackRF", "Vertikal", 5.0, "hackrf:abc"))
    pm.ausruestung_wechseln(e, "Portabel")
    assert (e.station.anlage, e.station.antenne, e.sitzung.sender) == ("HackRF", "Vertikal", "hackrf:abc")
    e.station.antenne = "Vertikal 2"                             # in den Einstellungen geändert
    pm.ausruestung_wechseln(e, "Standard")
    assert e.station.antenne == "Dipol" and pm.ausruestung_profil(e, "Portabel").antenne == "Vertikal 2"


def test_speichern_und_laden(heim):
    e = _einstellungen()
    pm.station_neu(e, "DL0ABC")
    pm.station_wechseln(e, "DL0ABC")
    e.station.rufzeichen = "DL0ABC"
    konfiguration.speichere(e)
    g = konfiguration.lade()
    pm.einrichten(g)
    assert g.station_aktiv == "DL0ABC" and [p.name for p in g.stationsprofile] == ["Standard", "DL0ABC"]
    assert pm.station_profil(g, "DL0ABC").station["rufzeichen"] == "DL0ABC"
    assert adif.datei().name == "hamtoolbox_log_DL0ABC.adi"


def test_menue_und_fussleiste(heim, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.ui.hauptfenster import Hauptfenster
    QApplication.instance() or QApplication([])
    e = _einstellungen()
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    text = f._profil_anzeige.text()
    assert "Station: Standard – DO6SJR" in text and "Klasse E" in text and "hamtoolbox_log.adi" in text
    pm.station_neu(e, "PA/DO6SJR", kopie_von="Standard")
    f._station_profil("PA/DO6SJR")
    e.station.rufzeichen = "PA/DO6SJR"
    f._profil_uebernehmen()
    text = f._profil_anzeige.text()
    assert "PA/DO6SJR" in text and "Gastland PA" in text and "hamtoolbox_log_PA_DO6SJR.adi" in text
    f._profil_menue_fuellen()
    namen = [a.text() for a in f.profil_menue.actions()]
    assert any(t.startswith("PA/DO6SJR") for t in namen) and "Profile verwalten …" in namen
    f.close()


def test_einstellungen_dienste_reiter():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
    QApplication.instance() or QApplication([])
    e = _einstellungen()
    e.geraete.append(konfiguration.Geraet("senke:/tmp/x", "senden", "Senke"))
    d = EinstellungenDialog(e)
    assert [d.reiter.tabText(i) for i in range(d.reiter.count())] == ["Station", "Geräte", "Dienste"]
    assert d.live["qrz_auto"].isChecked() and not d.live["lotw_auto"].isChecked()
    d.live["udp_adif"].setChecked(True)
    d.psk.setChecked(True)
    d._ok()
    assert e.logserver.udp_adif and e.dienste.pskreporter
