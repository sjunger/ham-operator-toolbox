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
    import hamtoolbox.ui.rotor_ansicht as ra
    from PySide6.QtWidgets import QApplication
    from hamtoolbox.dienste.konfiguration import RotorEinstellung
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(ra, "ABFRAGE_S", 0.1)
    r = FalscherRotctld(kann_parken)
    f = ra.RotorFenster(RotorEinstellung(port=r.port, park_az=180.0))
    try:
        assert not f.drehen.isEnabled()
        f.verbinden.setChecked(True)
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
        assert warten(app, lambda: "K" in r.befehle and "parkt" in f.zustand.text())
        if not kann_parken:                                         # ohne „K“: Parkrichtung anfahren
            assert warten(app, lambda: f.rose.ist == 180.0)
        f.verbinden.setChecked(False)
        assert not f.drehen.isEnabled() and f.zustand.text() == "nicht verbunden"
    finally:
        f.trennen()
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
    import hamtoolbox.ui.rotor_ansicht as ra
    from PySide6.QtWidgets import QApplication
    from hamtoolbox.dienste.konfiguration import RotorEinstellung
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(ra, "ABFRAGE_S", 0.1)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    frei = s.getsockname()[1]
    s.close()
    f = ra.RotorFenster(RotorEinstellung(port=frei))
    try:
        f.verbinden.setChecked(True)
        assert warten(app, lambda: "nicht erreichbar" in f.zustand.text())
    finally:
        f.trennen()


def test_hauptfenster(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        f.bedienung.dx_ruf.setText("JA1XYZ")
        f.bedienung.dx_loc.setText("PM95")
        f.rotor_zeigen()
        assert f._rotor_fenster.isVisible() and "JA1XYZ PM95" in f._rotor_fenster.gegen_text.text()
        f.bedienung.dx_loc.setText("FN42")
        assert "FN42" in f._rotor_fenster.gegen_text.text()
    finally:
        f.close()
    # Einstellung wird gespeichert und geladen
    e.rotor.host, e.rotor.port = "10.0.0.5", 4600
    konfiguration.speichere(e, tmp_path / "e.toml")
    assert konfiguration.lade(tmp_path / "e.toml").rotor.port == 4600
