"""DX-Cluster: Spot-Zeilen, Anmeldung über einen lokalen Testknoten, Bewertung, Fenster, Abstimmen."""

import socket
import threading
import time

import pytest

from hamtoolbox.dienste import dxcluster as dc


def test_spot_zeilen():
    s = dc.auswerten("DX de DL1ABC:     14074.0  JA1XYZ       FT8 -12 dB from PM95       1234Z JO31")
    assert (s.spotter, s.freq_hz, s.dx, s.zeit, s.locator, s.betriebsart) == ("DL1ABC", 14_074_000.0, "JA1XYZ",
                                                                              "1234Z", "JO31", "FT8")
    s = dc.auswerten("DX de W3LPL-#:   7025.0  VK0EK        CW 23 dB 28 WPM CQ               2359Z")
    assert (s.spotter, s.dx, s.betriebsart, s.locator) == ("W3LPL", "VK0EK", "CW", "")
    assert dc.auswerten("DX de G4ABC:   144300.0  OZ1ABC       tnx qso 59 MS   1200Z IO91").betriebsart == ""
    assert dc.auswerten("To ALL de DL1ABC: hello") is None
    assert dc.adresse("dxc.ve7cc.net:23") == ("dxc.ve7cc.net", 23) and dc.adresse("db0abc.de") == ("db0abc.de", 23)
    with pytest.raises(ValueError):
        dc.adresse("")


def test_anmeldung_und_spots_ueber_lokalen_knoten(monkeypatch):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    erhalten = {}

    def knoten():
        c, _ = srv.accept()
        c.sendall(b"Welcome to the test node\r\nPlease enter your call: ")
        erhalten["login"] = c.recv(100)
        c.sendall(b"DX de DL1ABC:     14074.0  JA1XYZ       FT8 -12 dB       1234Z JO31\r\n"
                  b"DX de W3LPL:      7025.0  VK0EK        CW 599           2359Z\r\n")
        time.sleep(0.5)
        c.close()
    threading.Thread(target=knoten, daemon=True).start()
    monkeypatch.setattr(dc, "_verbinden", socket.create_connection)          # nur zum lokalen Testknoten
    spots, zustaende = [], []
    v = dc.ClusterVerbindung(f"127.0.0.1:{port}", "do6sjr", spots.append, zustaende.append)
    v.starten()
    ende = time.time() + 5
    while len(spots) < 2 and time.time() < ende:
        time.sleep(0.05)
    v.stoppen()
    srv.close()
    assert erhalten["login"] == b"DO6SJR\r\n"
    assert [s.dx for s in spots] == ["JA1XYZ", "VK0EK"] and any("Verbunden" in z for z in zustaende)


def test_fenster_und_abstimmen(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    e.filter.wunschliste = ["JA1*"]
    e.filter.blacklist = ["XX1BAD"]
    e.sitzung.band = "40 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f._cluster is None                                  # standardmäßig aus
        for z in ("DX de DL1ABC:     14075.4  JA1XYZ       FT8 -12 dB       1234Z JO31",
                  "DX de W3LPL:      7025.0  VK0EK        CW 599           2359Z",
                  "DX de G4ABC:      7074.0  XX1BAD       FT8              1200Z"):
            f._cluster_neu(dc.auswerten(z))
        fe = f._cluster_fenster
        fe.show()
        assert fe.tabelle.rowCount() == 2 and fe.tabelle.item(1, 2).text() == "JA1XYZ"       # Blacklist fehlt
        assert fe.tabelle.item(1, 2).foreground().color().name() == "#2e7d32"               # Wish-List grün
        assert "Wish-List" in f.statusBar().currentMessage()
        fe.nur_band.setChecked(True)
        fe.aktuelles_band = "20m"
        fe._fuellen()
        assert fe.tabelle.rowCount() == 1
        fe.tabelle.cellDoubleClicked.emit(0, 0)                    # JA1XYZ: FT8 20 m, Audio 1400 Hz
        b = f.kopf.aktuelles_band
        assert (b.name, b.modus) == ("20 m", "FT8") and f.bedienung.rx_hz.value() == 1400
        assert f.bedienung.dx_ruf.text() == "JA1XYZ"
        f._cluster_abstimmen(dc.auswerten("DX de G4ABC:   144300.0  OZ1ABC       tnx qso   1200Z IO91"))
        assert "unbekannt" in f.statusBar().currentMessage()
        e.dienste.dxcluster = True
        f._cluster_einrichten()                                    # Verbindung im Test gesperrt: neuer Versuch
        assert f._cluster is not None and (f._cluster.host, f._cluster.port) == ("dxc.ve7cc.net", 23)
        e.dienste.dxcluster = False
        f._cluster_einrichten()
        assert f._cluster is None
    finally:
        f.close()
