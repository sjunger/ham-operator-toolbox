"""ARDOP: Modem (ardopcf) als Hilfsprogramm, Verbindung zweier Stationen, Schnittstelle für andere Programme, Arbeitsplatz."""
import socket
import struct
import threading
import time

import numpy as np
import pytest
from ardop_kanal import Kanal

from hamtoolbox.modi.ardop import modem, station

pytestmark = pytest.mark.skipif(not modem.verfuegbar()[0], reason="ARDOP-Modem fehlt (native/bauen.sh)")


def _warte(bedingung, s=10.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.02)
    return False


@pytest.mark.parametrize("verzug_ms, breite", [(0, 2000), (300, 500), (100, 200)])
def test_verbindung_beide_richtungen(verzug_ms, breite):
    k = Kanal(verzug_ms=verzug_ms)
    try:
        for s in (k.a, k.b):
            s.modem.befehl(f"ARQBW {breite}MAX")
            s.modem.befehl("AUTOBREAK TRUE")
        k.lauf(0.5)
        k.a.modem.befehl("ARQCALL DL1ABC 5")
        assert k.lauf(40, lambda: any(c.startswith("CONNECTED DL1ABC") for c in k.a.befehle))
        hin, rueck = bytes(range(256)) * 2, "Grüße zurück\r".encode() * 10
        k.a.modem.daten(hin)
        assert k.lauf(200, lambda: k.b.text() == hin)
        k.b.modem.daten(rueck)
        assert k.lauf(200, lambda: k.a.text() == rueck)
        k.a.modem.befehl("DISCONNECT")
        assert k.lauf(40, lambda: "DISCONNECTED" in k.a.befehle and "DISCONNECTED" in k.b.befehle)
    finally:
        k.schliessen()


@pytest.mark.parametrize("art", modem.FEC_MODI)
def test_rundruf_und_belegte_bandbreite(art):
    """FEC ohne Verbindung; 99,5 % der Leistung liegen in dem Bereich, der dem Sender als belegt genannt wird."""
    k = Kanal()
    try:
        for c in ("PROTOCOLMODE FEC", f"FECMODE {art}", "FECREPEATS 0"):
            k.a.modem.befehl(c)
        k.b.modem.befehl("MONITOR TRUE")
        k.a.modem.daten(b"CQ CQ de DO6SJR\r")
        k.a.modem.befehl("FECSEND TRUE")
        assert k.lauf(30, lambda: b"CQ CQ de DO6SJR" in k.b.text("FEC"))
        rahmen = next(t for t in k.a.tx if t.startswith(art))
        u, o = station.belegt(rahmen)
        x = max(k.a.sendungen, key=len).astype(float)
        p = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        f = np.fft.rfftfreq(len(x), 1 / modem.RATE)
        assert p[(f >= u) & (f <= o)].sum() / p.sum() > 0.995
    finally:
        k.schliessen()


class _Paar:
    """Zwei Stationen der App; was eine sendet, hört die andere. Zeit verkürzt, die Uhr läuft nach dem Ton."""

    def __init__(self):
        self.meldungen = {"a": [], "b": []}
        self.frei = {"a": True, "b": True}
        self.rng = np.random.default_rng(1)
        self.st = {}
        for n, ruf in (("a", "DO6SJR"), ("b", "DL1ABC")):
            self.st[n] = station.Station(ruf, "JN48", lambda p, r, n=n: self._senden(n, p),
                                         lambda art, d, n=n: self.meldungen[n].append((art, d)),
                                         lambda n=n: self.frei[n], 2000)
        self.stopp = threading.Event()
        self.lock = threading.Lock()
        threading.Thread(target=self._stille, daemon=True).start()

    def _rauschen(self, n):
        return self.rng.normal(0, 30, n)

    def _stille(self):
        while not self.stopp.is_set():
            with self.lock:
                for s in self.st.values():
                    s.zufuehren(self._rauschen(1200))
            time.sleep(0.01)

    def _senden(self, n, pcm):
        anderer = self.st["b" if n == "a" else "a"]
        with self.lock:
            x = np.concatenate([pcm * 0.2, np.zeros(1200)])
            anderer.zufuehren(x + self._rauschen(len(x)))

    def art(self, n, art):
        return [d for a, d in self.meldungen[n] if a == art]

    def ende(self):
        self.stopp.set()
        for s in self.st.values():
            s.beenden()


def test_stationen_text_und_freigabe():
    p = _Paar()
    try:
        p.st["a"].anrufen("DL1ABC")
        assert _warte(lambda: p.art("a", "verbunden") and p.art("b", "verbunden"))
        p.st["a"].text("Hallo, Grüße aus München")
        assert _warte(lambda: p.art("b", "text"))
        assert p.art("b", "text")[0] == {"text": "Hallo, Grüße aus München", "art": "ARQ", "ruf": "DO6SJR"}
        p.st["a"].trennen()
        assert _warte(lambda: p.art("a", "getrennt") and p.art("b", "getrennt"))
    finally:
        p.ende()


def test_rundruf_der_app_danach_wieder_anrufbar():
    p = _Paar()
    try:
        befehle, echt = [], p.st["a"].modem.befehl
        p.st["a"].modem.befehl = lambda t: (befehle.append(t), echt(t))
        p.st["a"]._befehl("NEWSTATE DISC ")                          # Ruhezustand ohne Rundruf: nichts senden
        assert not befehle
        p.st["a"].rundruf("CQ CQ", "4FSK.500.100")
        assert _warte(lambda: p.art("b", "text"), 30) and p.art("b", "text")[0]["art"] == "FEC"
        assert _warte(lambda: "PROTOCOLMODE ARQ" in befehle, 30)
        p.st["b"].anrufen("DO6SJR")
        assert _warte(lambda: p.art("a", "verbunden") and p.art("b", "verbunden"), 30)
    finally:
        p.ende()


def test_ohne_freigabe_keine_aussendung():
    gesendet, meldungen = [], []
    s = station.Station("DO6SJR", "JN48", lambda p, r: gesendet.append(r), lambda a, d: meldungen.append((a, d)),
                        lambda: False)
    try:
        s.anrufen("DL1ABC")
        assert _warte(lambda: s.zufuehren(np.random.default_rng(0).normal(0, 9, 1200))
                      or any(a == "fehler" and "not enabled" in d["text"] for a, d in meldungen))
        assert not gesendet
    finally:
        s.beenden()


def _port_paar() -> int:
    """Port, dessen Nachfolger auch frei ist (die Schnittstelle braucht beide)."""
    while True:
        with socket.socket() as x, socket.socket() as y:
            x.bind(("127.0.0.1", 0))
            try:
                y.bind(("127.0.0.1", x.getsockname()[1] + 1))
            except (OSError, OverflowError):
                continue
            return x.getsockname()[1]


def test_schnittstelle_fuer_andere_programme():
    p = _Paar()
    try:
        port = _port_paar()
        p.st["a"].bruecke_oeffnen(port)
        assert all(s.getsockname()[0] == "127.0.0.1" for s in p.st["a"].bruecke._s)     # nicht im Netz erreichbar
        c = socket.create_connection(("127.0.0.1", port), 5)
        d = socket.create_connection(("127.0.0.1", port + 1), 5)
        c.settimeout(10)
        d.settimeout(10)
        c.sendall(b"VERSION\rCLOSE\rARQBW 1000MAX\rARQCALL DL1ABC 5\r")
        gelesen = b""
        while b"CONNECTED DL1ABC 1000\r" not in gelesen:
            gelesen += c.recv(4096)
        assert b"VERSION ardopcf" in gelesen
        d.sendall(struct.pack(">H", 6) + b"Hallo\r")
        assert _warte(lambda: p.art("b", "text"))
        p.st["b"].text("zurück")
        erwartet = "ARQzurück\r".encode()
        roh = b""
        while len(roh) < 2 + len(erwartet):
            roh += d.recv(4096)
        assert struct.unpack(">H", roh[:2])[0] == len(erwartet) and roh[2:] == erwartet
        st, befehle = p.st["a"], []
        echt = st.modem.befehl
        st.modem.befehl = lambda t: (befehle.append((t, st.modemzustand)), echt(t))
        c.close()                                                   # Programm weg: Verbindung wird getrennt
        assert _warte(lambda: p.art("b", "getrennt"), 30)
        assert _warte(lambda: any(t.startswith("PROTOCOLMODE") for t, _z in befehle), 30)
        assert befehle[0][0] == "DISCONNECT"                        # eigene Einstellungen erst nach dem Trennen, sonst
        assert all(z == "DISC" for t, z in befehle[2:])             # wartet die Gegenstation bis zum Zeitlimit
        d.close()
    finally:
        p.ende()


def test_arbeitsplatz_im_hauptfenster():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "80 m|ARDOP"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    app.processEvents()
    assert f._ap_name == "ardop" and f._ardop is not None and f._ardop.ruf == "DO6SJR"
    st = f._ardop

    class Geraet:
        def starte_senden(self, mitte, rate, quelle, beim_ende=None, belegt_hz=None, kabeltest=False):
            self.belegt = belegt_hz
            while quelle(4096) is not None:
                pass

        def stoppe_senden(self):
            self.gestoppt = True
    g = Geraet()
    f._ardop_tx = (g, "cat")
    f._ardop_senden(np.zeros(1200, np.int16) + 100, "4PSK.2000.100.E")
    dial = f._tx_dial_hz()
    assert g.belegt == (dial + 450, dial + 2550) and g.gestoppt
    f._ardop_tx = None
    f.ardop.ziel.setText("DL1ABC")
    f.ardop.verbinden.click()
    assert "Enable TX" in f.ardop.zustand.text()
    f.kopf.modus.setCurrentText("FT8")
    assert f._ardop is None and f._ap_name == "slot" and st.modem._p.poll() is not None
    f.close()
