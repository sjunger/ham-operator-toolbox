"""Logbuch (ADIF lesen/schreiben, Doppel, Status, Export/Import, gearbeitet) und Logserver (QRZ, Club Log, eQSL,
LoTW über TQSL, WSJT-X-UDP, ADIF-UDP) – ohne echte Server."""

import socket
import stat
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from hamtoolbox.dienste import adif, logbuch, logserver


def _qso(ruf="DL1ABC", t=None, modus="FT8", freq=14.0755e6):
    t = t or time.time()
    return logbuch.aus_qso(adif.Qso(ruf, modus, freq, t - 60, t, "-10", "-12", "JO62", "DO6SJR", "JO31jf"))


def test_logbuch_grundfunktionen(tmp_path):
    lb = logbuch.Logbuch(tmp_path / "log.adi")
    t = 1_795_000_000.0
    lb.hinzufuegen(_qso("DL1ABC", t))
    lb.hinzufuegen(_qso("PA3XYZ", t + 120, "FT4", 7.0475e6))
    s = lb.lesen()
    assert [r["CALL"] for r in s] == ["DL1ABC", "PA3XYZ"] and s[1]["MODE"] == "MFSK" and s[1]["SUBMODE"] == "FT4"
    tag = s[0]["QSO_DATE"]
    assert lb.gearbeitet(tag=tag) == {"DL1ABC", "PA3XYZ"}
    assert lb.gearbeitet(band="20m") == {"DL1ABC"} and lb.gearbeitet(modus="FT4") == {"PA3XYZ"}
    assert lb.offen("qrz") == [0, 1]
    lb.status_setzen([0], "qrz")
    assert lb.offen("qrz") == [1] and lb.lesen()[0]["QRZCOM_QSO_UPLOAD_STATUS"] == "Y"
    # Export/Import ohne Doppel
    n = lb.exportieren(tmp_path / "x.adi", [1])
    assert n == 1
    zweit = logbuch.Logbuch(tmp_path / "b.adi")
    zweit.hinzufuegen(_qso("PA3XYZ", t + 120, "FT4", 7.0475e6))
    zweit.hinzufuegen(_qso("G4ABC", t - 3600))
    assert lb.importieren(tmp_path / "b.adi") == (1, 1)
    assert [r["CALL"] for r in lb.lesen()] == ["G4ABC", "DL1ABC", "PA3XYZ"]       # nach Zeit sortiert
    assert lb.loeschen([0]) == 1 and len(lb.lesen()) == 2


class _Server(BaseHTTPRequestHandler):
    antworten: dict = {}
    anfragen: list = []

    def do_POST(self):  # noqa: N802
        laenge = int(self.headers.get("Content-Length", 0))
        koerper = self.rfile.read(laenge)
        type(self).anfragen.append((self.path, self.headers.get("Content-Type", ""), koerper))
        code, text = type(self).antworten[self.path]
        self.send_response(code)
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), _Server)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _Server.anfragen = []
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_qrz(server):
    _Server.antworten = {"/api": (200, "RESULT=OK&LOGID=123456&COUNT=1")}
    e = logserver.qrz("SCHLUESSEL", _qso(), server + "/api")
    assert e.ok and "123456" in e.meldung
    koerper = _Server.anfragen[0][2].decode()
    assert "KEY=SCHLUESSEL" in koerper and "ACTION=INSERT" in koerper and "CALL%3A6%3EDL1ABC" in koerper
    _Server.antworten = {"/api": (200, "RESULT=AUTH&REASON=invalid api key")}
    e = logserver.qrz("x", _qso(), server + "/api")
    assert not e.ok and e.abschalten


def test_clublog(server):
    _Server.antworten = {"/rt": (200, "OK")}
    assert logserver.clublog("a@b.de", "pw", "DO6SJR", "APIKEY", _qso(), server + "/rt").ok
    k = _Server.anfragen[0][2].decode()
    assert "email=a%40b.de" in k and "callsign=DO6SJR" in k and "api=APIKEY" in k and "adif=" in k
    _Server.antworten = {"/rt": (403, "Login rejected")}
    e = logserver.clublog("a@b.de", "falsch", "DO6SJR", "APIKEY", _qso(), server + "/rt")
    assert not e.ok and e.abschalten


def test_eqsl_ohne_zugang_in_der_url(server):
    _Server.antworten = {"/imp": (200, "<!-- Reply form eQSL.cc ADIF Real-time Interface -->\nResult: 1 out of 1 "
                                       "records added<BR>")}
    e = logserver.eqsl("DO6SJR", "geheim", _qso(), "Ratingen", server + "/imp")
    assert e.ok
    pfad, art, koerper = _Server.anfragen[0]
    assert pfad == "/imp" and art.startswith("multipart/form-data") and b"geheim" in koerper
    assert b'name="Filename"' in koerper and b"APP_EQSL_QTH_NICKNAME:8>Ratingen" in koerper
    _Server.antworten = {"/imp": (200, "Error: No match on eQSL_User/eQSL_Pswd")}
    assert logserver.eqsl("DO6SJR", "x", _qso(), url=server + "/imp").abschalten


@pytest.mark.skipif(sys.platform == "win32", reason="TQSL-Ersatz ist ein Shell-Skript")
def test_lotw_ueber_tqsl(tmp_path):
    tqsl = tmp_path / "tqsl"
    tqsl.write_text("#!/bin/sh\necho \"$@\" > \"$(dirname \"$0\")/aufruf.txt\"\necho 'Final Status: Success (0)' >&2\n"
                    "exit 0\n")
    tqsl.chmod(tqsl.stat().st_mode | stat.S_IEXEC)
    e = logserver.lotw(str(tqsl), "Ratingen", [_qso(), _qso("PA3XYZ")])
    aufruf = (tmp_path / "aufruf.txt").read_text()
    assert e.ok and "-d -u -a compliant -x -l Ratingen" in aufruf and aufruf.strip().endswith(".adi")
    assert not logserver.lotw(str(tmp_path / "fehlt"), "Ratingen", [_qso()]).ok


def _empfaenger():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(2)
    return s, f"127.0.0.1:{s.getsockname()[1]}"


def test_wsjtx_udp():
    s, ziel = _empfaenger()
    q = _qso(t=1_795_000_000.0)
    assert logserver.udp_wsjtx(ziel, q).ok
    pakete = [s.recv(65535) for _ in range(3)]
    s.close()
    typen = [struct.unpack(">III", p[:12]) for p in pakete]
    assert all(m == 0xADBCCBDA and v == 2 for m, v, _ in typen) and [t for _, _, t in typen] == [0, 5, 12]
    qso = pakete[1]
    n = struct.unpack(">I", qso[12:16])[0]
    assert qso[16:16 + n] == b"HAM-Operator-Toolbox"
    pos = 16 + n + 13                                  # QDateTime: 8 + 4 + 1
    lc = struct.unpack(">I", qso[pos:pos + 4])[0]
    assert qso[pos + 4:pos + 4 + lc] == b"DL1ABC"
    assert b"<CALL:6>DL1ABC" in pakete[2]


def test_adif_udp():
    s, ziel = _empfaenger()
    assert logserver.udp_adif(ziel, _qso()).ok
    assert s.recv(65535).decode().startswith("<CALL:6>DL1ABC")
    s.close()


def test_automatisch_und_gesperrt():
    z = logserver.Zugaenge(qrz_schluessel="k", qrz_auto=True, eqsl_auto=True, udp_adif=True)
    assert logserver.automatisch(z) == ["qrz", "udp_adif"]          # eQSL ohne Zugang nicht
    z.gesperrt.append("qrz")
    assert logserver.automatisch(z) == ["udp_adif"]


def test_fenster_eintragen_auto_upload_und_export(tmp_path, monkeypatch):
    """Hauptfenster: QSO eintragen → Logbuch; automatisch per ADIF-UDP; Logbuch-Fenster zeigt, exportiert, sucht."""
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    monkeypatch.setattr(adif, "datei", lambda: tmp_path / "log.adi")
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    s, ziel = _empfaenger()
    e.logserver.udp_adif, e.logserver.udp_adif_ziel = True, ziel
    f = Hauptfenster(e, ntp_pruefen=False)
    f._qso_eintragen(adif.Qso("DL1ABC", "FT8", 14.0755e6, time.time() - 60, time.time(), "-10", "-12", "JO62",
                              "DO6SJR", "JO31jf"))
    assert s.recv(65535).decode().startswith("<CALL:6>DL1ABC")
    s.close()
    f.logbuch_zeigen()
    lf = f._log_fenster
    assert lf.tabelle.rowCount() == 1 and lf.tabelle.item(0, 2).text() == "DL1ABC"
    lf.suche.setText("pa3")
    assert lf.anzahl.text().startswith("0 of 1")
    lf.suche.setText("")
    n = lf.buch.exportieren(tmp_path / "x.adi", lf._auswahl())
    assert n == 1 and "<CALL:6>DL1ABC" in (tmp_path / "x.adi").read_text()
    lf.close()
    f.close()
    app.processEvents()


def test_einstellungsdatei_nur_fuer_besitzer(tmp_path):
    from hamtoolbox.dienste import konfiguration
    e = konfiguration.Einstellungen()
    e.logserver.qrz_schluessel = "geheim"
    konfiguration.speichere(e, tmp_path / "e.toml")
    if sys.platform != "win32":                 # Windows: %APPDATA% ist über die Zugriffsrechte nur für den Nutzer
        assert (tmp_path / "e.toml").stat().st_mode & 0o077 == 0
    assert konfiguration.lade(tmp_path / "e.toml").logserver.qrz_schluessel == "geheim"
