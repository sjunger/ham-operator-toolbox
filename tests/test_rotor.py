"""Rotorfenster gegen einen nachgebauten rotctld: Ist-Richtung, Drehen per Rose, Gegenstation, Stopp, Parken."""

import socket
import threading
import time

import pytest


class FalscherRotctld:
    """Versteht P, p, S; K nur, wenn `kann_parken`."""

    def __init__(self, kann_parken=True):
        self.az, self.el = 10.0, 0.0
        self.befehle: list[str] = []
        self.kann_parken = kann_parken
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        self._halt = False
        threading.Thread(target=self._lauf, daemon=True).start()

    def _lauf(self):
        while not self._halt:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            with c:
                t = c.recv(100).decode().strip()
                self.befehle.append(t)
                if t == "p":
                    c.sendall(f"{self.az:.6f}\n{self.el:.6f}\n".encode())
                elif t.startswith("P "):
                    _, a, e = t.split()
                    self.az, self.el = float(a), float(e)
                    c.sendall(b"RPRT 0\n")
                elif t == "S":
                    c.sendall(b"RPRT 0\n")
                elif t == "K":
                    c.sendall(b"RPRT 0\n" if self.kann_parken else b"RPRT -4\n")

    def stoppen(self):
        self._halt = True
        self.srv.close()


def warten(app, bedingung, s=5.0):
    ende = time.time() + s
    while not bedingung() and time.time() < ende:
        app.processEvents()
        time.sleep(0.02)
    return bedingung()


def test_peilung():
    from hamtoolbox.ui.rotor_ansicht import peilung
    kurz, lang, km = peilung("JO31JF", "PM95")              # Japan: Nordosten
    assert 20 < kurz < 50 and lang == pytest.approx((kurz + 180) % 360) and 8_000 < km < 10_000
    assert peilung("JO31JF", "XX") is None


@pytest.mark.parametrize("kann_parken", [True, False])
def test_fenster(kann_parken, monkeypatch):
    import hamtoolbox.ui.rotor_dienst as rd
    from PySide6.QtWidgets import QApplication
    from hamtoolbox.dienste.konfiguration import RotorEinstellung
    from hamtoolbox.ui.rotor_ansicht import RotorFenster
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(rd, "ABFRAGE_S", 0.1)
    r = FalscherRotctld(kann_parken)
    d = rd.RotorDienst()
    f = RotorFenster(RotorEinstellung(port=r.port, park_az=180.0), d)
    meldungen = []                    # „parking“ steht nur einen Abfragezyklus lang da: mitschreiben statt abpassen
    d.stand.connect(lambda _az, _el, text: meldungen.append(text))
    try:
        assert not f.drehen.isEnabled() and "Settings → Devices" in f.zustand.text()
        d.verbinden("127.0.0.1", r.port)
        f.aktualisieren()
        assert f.drehen.isEnabled()
        assert warten(app, lambda: f.rose.ist == 10.0) and "Az 10°" in f.anzeige.text()
        f._rose_gewaehlt(90.0)                                     # Klick auf die Rose
        assert warten(app, lambda: f.rose.ist == 90.0) and "P 90.0 0.0" in r.befehle
        f.setze_gegenstation("JO31JF", "JA1XYZ", "PM95")
        assert f.kurz.isEnabled() and "JA1XYZ PM95" in f.gegen_text.text()
        f.lang.click()
        assert warten(app, lambda: f.rose.ist is not None and 200 < f.rose.ist < 230)
        f.stopp.click()
        assert warten(app, lambda: "S" in r.befehle)
        f.parken.click()
        assert warten(app, lambda: "K" in r.befehle and "parking" in meldungen)
        if not kann_parken:                                         # ohne „K“: Parkrichtung anfahren
            assert warten(app, lambda: f.rose.ist == 180.0)
        d.setze(45.0, 0.0)                                          # wie EME, Airplane Scatter, Meteor/Es
        assert warten(app, lambda: f.rose.ist == 45.0)
        d.trennen()
        f.aktualisieren()
        assert not f.drehen.isEnabled() and not d.fahren(10.0)
    finally:
        d.trennen()
        r.stoppen()


def test_rose_zeichnen():
    from PySide6.QtWidgets import QApplication
    from hamtoolbox.ui.rotor_ansicht import Kompassrose
    QApplication.instance() or QApplication([])
    r = Kompassrose()
    r.resize(300, 300)
    r.ist, r.ziel, r.dx = 95.0, 32.0, 32.0
    assert not r.grab().isNull()                                # zeichnet ohne Fehler


def test_nicht_erreichbar(monkeypatch):
    import hamtoolbox.ui.rotor_dienst as rd
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(rd, "ABFRAGE_S", 0.1)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    frei = s.getsockname()[1]
    s.close()
    d = rd.RotorDienst()
    try:
        d.verbinden("127.0.0.1", frei)
        assert warten(app, lambda: "not reachable" in d.text)
    finally:
        d.trennen()


def test_richtung_aus_locator_oder_landesmitte():
    from hamtoolbox.dienste.laender import Gebiet
    from hamtoolbox.ui.rotor_ansicht import richtung_zu
    japan = Gebiet("Japan", "JA", "AS", 25, 45, 36.4, 138.38)
    loc = richtung_zu("JO31JF", "PM95", japan)
    land = richtung_zu("JO31JF", "", japan)
    assert loc[3] == "Locator" and land[3] == "center of Japan" and abs(loc[0] - land[0]) < 10
    assert richtung_zu("JO31JF", "", None) is None


def test_hauptfenster(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    import hamtoolbox.ui.rotor_dienst as rd
    from PySide6.QtWidgets import QApplication, QMenu
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(rd, "ABFRAGE_S", 0.1)
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.dienste.laender import Laender
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    r = FalscherRotctld()
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        # ohne Rotor: nichts zu sehen
        assert not f.rotor_aktion.isVisible() and not f.bedienung.rotor_knopf.isVisibleTo(f)
        assert f.meteor.rotor_gruppe.isHidden() and f.eme.rotor is None
        m = QMenu()
        f.rotor_menue(m, "JA1XYZ", "PM95")
        assert m.isEmpty()
        f.rotor_zeigen()
        assert not f._rotor_fenster.isVisible()
        # Rotor einrichten (Einstellungen → Geräte)
        e.rotor.aktiv, e.rotor.port = True, r.port
        f._rotor_einrichten()
        assert f.rotor_aktion.isVisible() and f.bedienung.rotor_knopf.isVisibleTo(f) and f.eme.rotor is f.rotor_dienst
        assert not f.meteor.rotor_gruppe.isHidden() and f.flug.rotor is f.rotor_dienst
        assert all(a.menue_zusatz is not None for a in (f.js8, f.packet, f.karte, f._cluster_fenster))
        # Rechtsklick: Locator angegeben
        m = QMenu()
        f.rotor_menue(m, "JA1XYZ", "PM95")
        texte = [a.text() for a in m.actions() if a.text()]
        assert texte[0].startswith("Turn antenna: short path 3") and "km" in texte[0] and "long path" in texte[1]
        m.actions()[-1].trigger()                                   # langer Weg
        assert warten(app, lambda: any(b.startswith("P 21") for b in r.befehle))
        # gehört (Karte) und Landesmitte (cty.dat)
        f.karte.melde_station("W1AW", "FN31")
        assert f.locator_fuer("W1AW") == "FN31"
        f._laender = Laender("Japan: 25: 45: AS: 36.40: -138.38: -9.0: JA:\n    JA,JE;\n")
        m = QMenu()
        f.rotor_menue(m, "JE1ABC")
        assert "approx., center of Japan" in m.actions()[1].text()
        # Knopf an DX Call und „Rotor folgt dem QSO“
        f.bedienung.dx_ruf.setText("W1AW")
        f.bedienung.dx_loc.setText("FN31")
        f.bedienung.rotor_knopf.click()
        assert warten(app, lambda: any(b.startswith("P 29") for b in r.befehle))      # USA Ostküste ≈ 290°
        anzahl = len(r.befehle)
        e.rotor.folgt_qso = True
        f.bedienung.dx_ruf.setText("JA1XYZ")
        f.bedienung.dx_loc.setText("PM95")
        f._rotor_folgt_qso()
        assert warten(app, lambda: any(b.startswith("P 3") for b in r.befehle[anzahl:]))
        # Karte: Station unter dem Mauszeiger
        f.karte.resize(600, 400)
        from PySide6.QtCore import QPointF
        vb = f.karte.getPlotItem().getViewBox()
        p = f.karte.mapFromScene(vb.mapViewToScene(QPointF(*reversed(f.karte.gehoert["W1AW"][1:3]))))
        assert f.karte.station_bei(QPointF(p)) == ("W1AW", "FN31")
        # Rotor wieder aus
        e.rotor.aktiv = False
        f._rotor_einrichten()
        assert not f.rotor_aktion.isVisible() and f.eme.rotor is None and not f.rotor_dienst.verbunden
    finally:
        f.close()
        r.stoppen()
    # Einstellung wird gespeichert und geladen
    e.rotor.host, e.rotor.port = "10.0.0.5", 4600
    konfiguration.speichere(e, tmp_path / "e.toml")
    geladen = konfiguration.lade(tmp_path / "e.toml").rotor
    assert geladen.port == 4600 and geladen.folgt_qso


def test_beispielport_je_system():
    from hamtoolbox.geraete import rotor
    assert rotor.beispielport("darwin") == "/dev/cu.usbserial-…"
    assert rotor.beispielport("win32") == "COM3"
    assert rotor.beispielport("linux") == "/dev/ttyUSB0"
