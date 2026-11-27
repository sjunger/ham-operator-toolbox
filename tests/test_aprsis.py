"""APRS-IS: Passcode, Empfangs-iGate, JS8 @APRSIS, Anmeldung und Senden über einen lokalen Testserver."""

import socket
import threading
import time

from hamtoolbox.dienste import aprsis


def test_passcode():
    assert aprsis.passcode("N0CALL") == 13023                 # bekannter Prüfwert
    assert aprsis.passcode("do6sjr-10") == aprsis.passcode("DO6SJR")


def test_igate_regeln():
    z = aprsis.igate_zeile("DL1ABC-9>APRS,WIDE1-1,WIDE2-1:!5130.00N/00700.00E>Test", "DO6SJR")
    assert z == "DL1ABC-9>APRS,WIDE1-1,WIDE2-1,qAR,DO6SJR:!5130.00N/00700.00E>Test"
    assert aprsis.igate_zeile("DL1ABC>APRS,DB0XYZ*,WIDE2-1:>Status", "DO6SJR").startswith("DL1ABC>APRS,DB0XYZ*,")
    for nein in ("DL1ABC>APRS,NOGATE:!x", "DL1ABC>APRS,RFONLY:!x", "DL1ABC>APRS,TCPIP*:!x",
                 "DL1ABC>APRS:}DL2XX>APRS,TCPIP:!x", "DL1ABC>APRS:?APRS?", "DL1ABC>APRS:", "kein Rahmen"):
        assert aprsis.igate_zeile(nein, "DO6SJR") is None, nein
    assert aprsis.igate_zeile("DL1ABC>APRS:!x", "") is None


def test_js8_grid_und_cmd():
    g = aprsis.js8_zeile("DL1ABC/P", " GRID", "JO31JF ♢", "DO6SJR")
    assert g.startswith("DL1ABC>APJ8CL,qAS,DO6SJR:=5") and "/" in g and g.split(":", 1)[1][19] == "G"
    assert g.endswith("#JS8 JO31JF")
    c = aprsis.js8_zeile("DL1ABC", " CMD", ":EMAIL-2  :ich@example.org Hallo", "DO6SJR")
    assert c == "DL1ABC>APJ8CL,qAS,DO6SJR::EMAIL-2  :ich@example.org Hallo"
    assert aprsis.js8_zeile("DL1ABC", " CMD", "ohne Format", "DO6SJR") is None
    assert aprsis.js8_zeile("DL1ABC", " GRID", "XX99", "DO6SJR") is None
    assert aprsis.js8_zeile("DL1ABC", " SNR?", "", "DO6SJR") is None


def test_anmeldung_und_senden(monkeypatch):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    erhalten = []

    def server():
        c, _ = srv.accept()
        c.sendall(b"# aprsc 2.1 test\r\n")
        puffer = b""
        c.settimeout(3)
        try:
            while b"Test" not in puffer:
                d = c.recv(1000)
                if not d:
                    break
                puffer += d
                if puffer.startswith(b"user") and b"logresp" not in b"".join(erhalten):
                    c.sendall(b"# logresp DO6SJR verified, server T2TEST\r\n")
                    erhalten.append(b"logresp")
        except OSError:
            pass
        erhalten.append(puffer)
        c.close()
    threading.Thread(target=server, daemon=True).start()
    monkeypatch.setattr(aprsis, "_verbinden", socket.create_connection)          # nur zum lokalen Testserver
    zustaende = []
    v = aprsis.AprsIs(f"127.0.0.1:{port}", "do6sjr", zustaende.append, "0.14.0")
    v.starten()
    zeile = aprsis.igate_zeile("DL1ABC>APRS:>Test", "DO6SJR")
    assert v.senden(zeile) and not v.senden(zeile)                              # Wiederholung verworfen
    ende = time.time() + 5
    while v.gesendet < 1 and time.time() < ende:
        time.sleep(0.05)
    time.sleep(0.2)
    v.stoppen()
    srv.close()
    alles = erhalten[-1].decode()
    assert alles.startswith(f"user DO6SJR pass {aprsis.passcode('DO6SJR')} vers HAM Operator Toolbox 0.14.0\r\n")
    assert "DL1ABC>APRS,qAR,DO6SJR:>Test\r\n" in alles
    assert any("Verbunden mit 127.0.0.1 als DO6SJR" == z for z in zustaende)


def test_hauptfenster_gibt_weiter(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.modi.js8.protokoll import Befehl, Ereignis
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f._aprsis is None                                      # standardmäßig aus
        e.dienste.aprsis = True
        f._aprsis_einrichten()
        assert f._aprsis is not None and f._aprsis.host == "rotate.aprs2.net"
        gesendet = []
        monkeypatch.setattr(f._aprsis, "senden", lambda z: gesendet.append(z) or True)
        monkeypatch.setattr(f.empfang, "art", "hackrf", raising=False)
        b = Befehl("DL1ABC", "@APRSIS", " GRID", "JO31JF")
        f._js8_ereignisse([Ereignis("gerichtet", "DL1ABC: @APRSIS GRID JO31JF", befehl=b)])
        assert gesendet and gesendet[0].startswith("DL1ABC>APJ8CL,qAS,DO6SJR:=")
        e.dienste.aprsis_js8 = False
        f._js8_ereignisse([Ereignis("gerichtet", "x", befehl=b)])
        assert len(gesendet) == 1
        e.dienste.aprsis = False
        f._aprsis_einrichten()
        assert f._aprsis is None
    finally:
        f.close()
