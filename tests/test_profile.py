"""Profile: Benutzer, Stationen (eigenes Log, Zugänge), Ausrüstungen, Konfigurationen; Übernahme alter Stände,
Clubstation mit OPERATOR, Menü, Fußleiste, Editor und Einstellungen."""

import pytest

from hamtoolbox.dienste import adif, konfiguration, profile as pm


@pytest.fixture(autouse=True)
def heim(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    yield tmp_path
    adif.LOGDATEI = ""


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _einstellungen():
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.station.klasse = "DO6SJR", "JO31JF", "E"
    e.station.anlage, e.station.antenne = "HackRF + PA", "Dipol"
    e.logserver.qrz_schluessel, e.logserver.qrz_auto = "geheim1", True
    pm.einrichten(e)
    return e


def _club(e):
    """Clubstation DL0ABC (Klasse A) mit Operator DO6SJR (Klasse E) und eigener Ausrüstung."""
    st = pm.neue_station(e, "Club", pm.station(e))
    st.rufzeichen, st.klasse, st.locator, st.dok, st.logserver = "DL0ABC", "A", "JO30AA", "R01", {}
    e.ausruestungsprofile.append(pm.Ausruestungsprofil("Club-Anlage", "IC-9700", "Yagi", 50.0))
    e.konfigurationen.append(pm.Konfiguration("Club", pm.benutzer(e).name, "Club", "Club-Anlage"))


def test_einrichten_aus_station():
    e = _einstellungen()
    assert [k.name for k in e.konfigurationen] == ["Standard"] and e.konfig_aktiv == "Standard"
    b, st, a = pm.benutzer(e), pm.station(e), pm.ausruestung_profil(e)
    assert (b.rufzeichen, b.klasse, st.rufzeichen, st.locator) == ("DO6SJR", "E", "DO6SJR", "JO31JF")
    assert (a.anlage, a.antenne) == ("HackRF + PA", "Dipol") and adif.datei().name == "hamtoolbox_log.adi"
    assert e.station.operator == "DO6SJR" and e.logserver.qrz_schluessel == "geheim1"


def test_uebernahme_alter_stationsprofile():
    e = konfiguration.Einstellungen()
    e.stationsprofile = [
        {"name": "Standard", "station": {"rufzeichen": "DO6SJR", "locator": "JO31JF", "klasse": "E"},
         "logserver": {"qrz_schluessel": "a"}, "contest": {}, "pskreporter": True, "logdatei": ""},
        {"name": "ON/DO6SJR", "station": {"rufzeichen": "ON/DO6SJR", "klasse": "E"}, "logserver": {},
         "contest": {"naechste_nr": 7}, "pskreporter": False, "logdatei": "hamtoolbox_log_ON_DO6SJR.adi"}]
    e.station_aktiv = "ON/DO6SJR"
    pm.einrichten(e)
    assert [s.name for s in e.stationen] == ["Standard", "ON/DO6SJR"] and not e.stationsprofile
    assert e.konfig_aktiv == "ON/DO6SJR" and e.station.rufzeichen == "ON/DO6SJR" and e.contest.naechste_nr == 7
    assert adif.datei().name == "hamtoolbox_log_ON_DO6SJR.adi"
    pm.wechseln(e, "Standard")
    assert e.logserver.qrz_schluessel == "a" and e.dienste.pskreporter and adif.datei().name == "hamtoolbox_log.adi"


def test_clubstation_engere_klasse_und_operator():
    e = _einstellungen()
    _club(e)
    pm.wechseln(e, "Club")
    s = e.station
    assert (s.rufzeichen, s.operator, s.klasse, s.locator, s.dok) == ("DL0ABC", "DO6SJR", "E", "JO30AA", "R01")
    assert (s.anlage, s.antenne) == ("IC-9700", "Yagi") and adif.datei().name == "hamtoolbox_log_Club.adi"
    assert e.logserver.qrz_schluessel == ""                      # Zugänge gehören zur Station
    q = adif.Qso("PA3XYZ", "FT8", 14.074e6, 0, 60, eigen_rufzeichen="DL0ABC", operator="DO6SJR")
    r = adif.lesen_text(adif.kopf() + adif.datensatz(q))[0]
    assert (r["STATION_CALLSIGN"], r["OPERATOR"]) == ("DL0ABC", "DO6SJR")
    q.operator = "DL0ABC"
    assert "OPERATOR" not in adif.lesen_text(adif.kopf() + adif.datensatz(q))[0]
    # Benutzer mit Klasse A an derselben Station: Klasse der Station gilt
    e.benutzer.append(pm.Benutzer("Gast", "DL1AAA", "", "A"))
    e.konfigurationen.append(pm.Konfiguration("Club Gast", "Gast", "Club", "Club-Anlage"))
    pm.wechseln(e, "Club Gast")
    assert (e.station.klasse, e.station.operator) == ("A", "DL1AAA")
    pm.station(e).klasse = "E"
    pm.anwenden(e)
    assert e.station.klasse == "E"


def test_wechsel_behaelt_zaehler_und_zugaenge():
    e = _einstellungen()
    _club(e)
    pm.wechseln(e, "Club")
    e.logserver.qrz_schluessel, e.contest.naechste_nr = "club", 99
    pm.wechseln(e, "Standard")
    assert (e.logserver.qrz_schluessel, e.contest.naechste_nr, e.station.rufzeichen) == ("geheim1", 1, "DO6SJR")
    pm.wechseln(e, "Club")
    assert (e.logserver.qrz_schluessel, e.contest.naechste_nr) == ("club", 99)


def test_loeschen_und_umbenennen():
    e = _einstellungen()
    _club(e)
    with pytest.raises(ValueError):
        pm.loeschen(e, "konfiguration", "Standard")               # aktiv
    with pytest.raises(ValueError):
        pm.loeschen(e, "station", "Club")                         # benutzt
    with pytest.raises(ValueError):
        pm.loeschen(e, "benutzer", pm.benutzer(e).name)           # letzter
    pm.umbenennen(e, "station", "Club", "DL0ABC")
    assert pm.konfiguration(e, "Club").station == "DL0ABC"
    pm.umbenennen(e, "konfiguration", "Standard", "Zuhause")
    assert e.konfig_aktiv == "Zuhause"
    pm.loeschen(e, "konfiguration", "Club")
    pm.loeschen(e, "station", "DL0ABC")
    assert [s.name for s in e.stationen] == ["Standard"]


def test_speichern_und_laden():
    e = _einstellungen()
    _club(e)
    pm.wechseln(e, "Club")
    e.logserver.qrz_schluessel = "club"
    konfiguration.speichere(e)
    g = konfiguration.lade()
    pm.einrichten(g)
    assert g.konfig_aktiv == "Club" and [k.name for k in g.konfigurationen] == ["Standard", "Club"]
    assert (g.station.rufzeichen, g.station.operator, g.logserver.qrz_schluessel) == ("DL0ABC", "DO6SJR", "club")
    assert adif.datei().name == "hamtoolbox_log_Club.adi"


def test_menue_und_fussleiste():
    _app()
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = _einstellungen()
    _club(e)
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    text = f._profil_anzeige.text()
    assert "Standard: DO6SJR" in text and "Klasse E" in text and "hamtoolbox_log.adi" in text
    f._profil_menue_fuellen()
    namen = [a.text() for a in f.profil_menue.actions()]
    assert any(t.startswith("Club  (DL0ABC, OP DO6SJR)") for t in namen) and "Profile bearbeiten …" in namen
    f._konfig_menue(f._fuss_menue)
    assert any(a.text().startswith("Club") for a in f._fuss_menue.actions())
    f._konfig_wechseln("Club")
    text = f._profil_anzeige.text()
    assert "DL0ABC (OP DO6SJR)" in text and "Klasse E" in text and "hamtoolbox_log_Club.adi" in text
    assert f._log_vorgaben("FT8").operator == "DO6SJR"
    f.close()


def _tippen(feld, text):
    from PySide6.QtTest import QTest
    feld.selectAll()
    QTest.keyClicks(feld, text)


def _waehlen(combo, text=None, daten=None):
    i = combo.findData(text if text is not None else daten)
    combo.setCurrentIndex(i)
    combo.activated.emit(i)


def test_editor_speichern_und_abbrechen(monkeypatch):
    """Bearbeitet wird eine Kopie: „Speichern“ übernimmt (Dialog bleibt offen), „Abbrechen“ verwirft den Rest."""
    _app()
    from PySide6.QtWidgets import QMessageBox

    from hamtoolbox.ui.profil_dialog import ProfilDialog
    e = _einstellungen()
    _club(e)
    gespeichert = []
    d = ProfilDialog(e, [("hackrf:1", "HackRF")], speichern=gespeichert.append)
    konf, benutzer, stationen, ausr = d.seiten
    assert d.abbrechen.text() == "Schließen" and not d.speichern_knopf.isEnabled()
    assert [konf.liste.item(i).text() for i in range(2)] == ["Standard", "Club"] and konf.liste.item(0).font().bold()
    d.reiter.setCurrentWidget(benutzer)
    _tippen(benutzer.person, "Stefan Junger")
    _waehlen(benutzer.klasse, daten="A")
    assert d.abbrechen.text() == "Abbrechen" and d.speichern_knopf.isEnabled() and "nicht gespeichert" in d.windowTitle()
    assert pm.benutzer(e).person == ""                           # Original unberührt bis „Speichern“
    d.reiter.setCurrentWidget(stationen)
    stationen.liste.setCurrentRow(1)
    assert stationen.ruf.text() == "DL0ABC" and stationen.log.text() == "hamtoolbox_log_Club.adi"
    _tippen(stationen.standort, "JO40AB")
    d.reiter.setCurrentWidget(konf)
    assert konf.station.itemText(1) == "Club"
    konf.liste.setCurrentRow(1)
    _waehlen(konf.ausruestung, "Standard")
    konf.liste.itemDoubleClicked.emit(konf.liste.item(1))
    assert konf.liste.item(1).font().bold() and e.konfig_aktiv == "Standard"
    d.speichern_knopf.click()
    neu = gespeichert[-1]
    assert (pm.benutzer(neu).person, pm.benutzer(neu).klasse, neu.konfig_aktiv) == ("Stefan Junger", "A", "Club")
    assert pm.station(neu, "Club").locator == "JO40ab" and pm.konfiguration(neu, "Club").ausruestung == "Standard"
    assert d.abbrechen.text() == "Schließen" and not d.speichern_knopf.isEnabled()
    # weitere Änderung, dann Abbrechen: verworfen
    d.reiter.setCurrentWidget(benutzer)
    _tippen(benutzer.person, "Falsch")
    d.abbrechen.click()
    assert len(gespeichert) == 1 and pm.benutzer(gespeichert[0]).person == "Stefan Junger"
    # Schließfeld mit offenen Änderungen fragt nach
    d2 = ProfilDialog(e, [], speichern=gespeichert.append)
    d2.reiter.setCurrentWidget(d2.seiten[1])
    _tippen(d2.seiten[1].person, "Neu")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Save))
    d2.close()
    assert pm.benutzer(gespeichert[-1]).person == "Neu"


def test_editor_im_hauptfenster(monkeypatch):
    _app()
    from hamtoolbox.ui import profil_dialog
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = _einstellungen()
    _club(e)
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)

    def ausfuehren(self):
        self.reiter.setCurrentWidget(self.seiten[2])
        self.seiten[2].liste.setCurrentRow(1)
        _tippen(self.seiten[2].ruf, "DL0XYZ")
        self.aktivieren("Club")
        assert "DL0XYZ" not in f._profil_anzeige.text()          # erst mit „Speichern“
        self.speichern_knopf.click()
        assert "DL0XYZ" in f._profil_anzeige.text()              # Dialog noch offen
        return 0
    monkeypatch.setattr(profil_dialog.ProfilDialog, "exec", ausfuehren)
    f._profile_verwalten()
    assert e.konfig_aktiv == "Club" and e.station.rufzeichen == "DL0XYZ"
    assert konfiguration.lade().konfig_aktiv == "Club"           # dauerhaft gespeichert
    f.close()


def test_einstellungen_mit_profilansicht():
    """Einstellungen → Station zeigt die Profilansicht; OK übernimmt, Abbrechen verwirft."""
    _app()
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
    e = _einstellungen()
    _club(e)
    e.geraete.append(konfiguration.Geraet("senke:/tmp/x", "senden", "Senke"))
    d = EinstellungenDialog(e)
    assert [d.reiter.tabText(i) for i in range(d.reiter.count())] == ["Station", "Geräte", "Dienste"]
    p = d.profile
    assert [p.reiter.tabText(i) for i in range(4)] == ["Konfigurationen", "Benutzer", "Stationen", "Ausrüstung"]
    assert p.reiter.currentIndex() == 0 and p.seiten[0].liste.currentItem().text() == "Standard"
    assert d.live["qrz_auto"].isChecked() and not d.live["lotw_auto"].isChecked()
    p.reiter.setCurrentWidget(p.seiten[1])
    _tippen(p.seiten[1].person, "Stefan Junger")
    d.reject()
    assert pm.benutzer(e).person == ""                           # Abbrechen verwirft
    d = EinstellungenDialog(e)
    p = d.profile
    p.reiter.setCurrentWidget(p.seiten[1])
    _tippen(p.seiten[1].person, "Stefan Junger")
    d.live["udp_adif"].setChecked(True)
    d.psk.setChecked(True)
    p.reiter.setCurrentWidget(p.seiten[0])
    p.seiten[0].liste.itemDoubleClicked.emit(p.seiten[0].liste.item(1))     # Club aktivieren
    d._ok()
    assert pm.benutzer(e).person == "Stefan Junger" and e.konfig_aktiv == "Club" and e.station.rufzeichen == "DL0ABC"
    st = pm.station(e, "Standard")                               # Dienste gehören zur beim Öffnen aktiven Station
    assert st.pskreporter and st.logserver["udp_adif"] and st.logserver["qrz_schluessel"] == "geheim1"
    assert not e.dienste.pskreporter and not e.logserver.udp_adif  # Club: eigene Einstellungen


def _knopf(seite, text):
    from PySide6.QtWidgets import QPushButton
    return next(b for b in seite.findChildren(QPushButton) if b.text().startswith(text))


def test_editor_knoepfe_neu_kopieren_umbenennen_loeschen(monkeypatch):
    """Echte Klicks: Neu legt leere Einträge an, ohne bestehende zu ändern; Kopieren, Umbenennen, Löschen."""
    _app()
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from hamtoolbox.ui import profil_dialog
    e = _einstellungen()
    namen = iter(["Club", "Gast", "Portabel", "Club-Konfig", "Club 2", "DL0ABC"])
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (next(namen), True)))
    warnungen = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warnungen.append(a[2])))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    gespeichert = []
    d = profil_dialog.ProfilDialog(e, [], speichern=gespeichert.append)
    konf, benutzer, stationen, ausr = d.seiten
    for seite in (stationen, benutzer, ausr, konf):
        d.reiter.setCurrentWidget(seite)
        _knopf(seite, "Neu").click()
        assert seite.liste.currentItem().text() == seite._aktuell.name and seite.liste.count() == 2
    assert pm.station(d.e, "Standard").rufzeichen == "DO6SJR" and pm.station(d.e, "Club").rufzeichen == ""
    assert pm.station(d.e, "Club").logdatei == "hamtoolbox_log_Club.adi" and not pm.station(d.e, "Club").logserver
    assert pm.benutzer(d.e, "DO6SJR").rufzeichen == "DO6SJR" and pm.benutzer(d.e, "Gast").rufzeichen == ""
    # neue Einträge ausfüllen und zur Konfiguration verbinden
    d.reiter.setCurrentWidget(stationen)
    stationen.liste.setCurrentRow(1)
    _tippen(stationen.ruf, "dl0abc")
    d.reiter.setCurrentWidget(benutzer)
    benutzer.liste.setCurrentRow(1)
    _tippen(benutzer.ruf, "DL1AAA")
    d.reiter.setCurrentWidget(konf)
    konf.liste.setCurrentRow(1)
    _waehlen(konf.station, "Club")
    _waehlen(konf.benutzer, "Gast")
    _waehlen(konf.ausruestung, "Portabel")
    assert "DL0ABC" in konf.info.text() and "DL1AAA" in konf.info.text()
    _knopf(konf, "Diese Konfiguration").click()
    d.reiter.setCurrentWidget(stationen)
    stationen.liste.setCurrentRow(1)
    _knopf(stationen, "Kopieren").click()                     # „Club 2“
    assert stationen.ruf.text() == "DL0ABC" and pm.station(d.e, "Club 2").logdatei == "hamtoolbox_log_Club_2.adi"
    _knopf(stationen, "Löschen").click()
    assert [s.name for s in d.e.stationen] == ["Standard", "Club"]
    stationen.liste.setCurrentRow(1)
    _knopf(stationen, "Löschen").click()                      # benutzt → Warnung, bleibt
    assert warnungen and len(d.e.stationen) == 2
    _knopf(stationen, "Umbenennen").click()                   # → „DL0ABC“
    assert pm.konfiguration(d.e, "Club-Konfig").station == "DL0ABC"
    assert pm.station(d.e, "DL0ABC").logdatei == "hamtoolbox_log_Club.adi"     # Log bleibt beim Umbenennen
    d.speichern_knopf.click()
    neu = gespeichert[-1]
    pm.anwenden(neu)
    assert neu.konfig_aktiv == "Club-Konfig" and pm.station(neu, "Standard").rufzeichen == "DO6SJR"
    assert (neu.station.rufzeichen, neu.station.operator) == ("DL0ABC", "DL1AAA")
    assert [s.name for s in e.stationen] == ["Standard"]           # Original nur über „Speichern“


def test_uebernahme_benutzer_ohne_praefix():
    assert pm.grundrufzeichen("ON/DO6SJR") == "DO6SJR" and pm.grundrufzeichen("PA/DO6SJR/P") == "DO6SJR"
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "ON/DO6SJR"
    pm.einrichten(e)
    assert pm.benutzer(e).rufzeichen == "DO6SJR" and e.station.rufzeichen == "ON/DO6SJR"


def test_speichern_und_abbrechen_je_reiter():
    """Benutzer, Stationen, Ausrüstung: „Abbrechen“ verwirft Eingaben, „Speichern“ speichert dauerhaft."""
    _app()
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
    e = _einstellungen()
    d = EinstellungenDialog(e)
    p = d.profile
    assert not hasattr(p.seiten[0], "speichern_knopf")          # Konfigurationen ohne
    b = p.seiten[1]
    p.reiter.setCurrentWidget(b)
    _tippen(b.person, "Falsch")
    b.abbrechen_knopf.click()
    assert b.person.text() == "" and pm.benutzer(p.e).person == ""
    _tippen(b.person, "Stefan Junger")
    b.speichern_knopf.click()
    assert pm.benutzer(e).person == "Stefan Junger"              # sofort im echten Profil
    assert pm.benutzer(konfiguration.lade()).person == "Stefan Junger"     # und auf der Platte
    _tippen(b.person, "Noch falscher")
    b.abbrechen_knopf.click()
    assert b.person.text() == "Stefan Junger"
    a = p.seiten[3]
    p.reiter.setCurrentWidget(a)
    a.leistung.setValue(80)
    a.speichern_knopf.click()
    assert pm.ausruestung_profil(e).leistung_w == 80
