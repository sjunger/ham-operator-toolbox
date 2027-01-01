"""FM-Handfunkgerät am Tonadapter: Sendetaste, Ton ↔ FM, Sperren – ohne Hardware."""

import sys
import time

import numpy as np
import pytest

from hamtoolbox.geraete import cat, handfunk
from hamtoolbox.geraete.basis import GeraeteFehler
from hamtoolbox.geraete.sicherheit import SendeSperre
from hamtoolbox.modi import sender
from hamtoolbox.modi.packet import ax25
from test_cat import SoundkarteNachbau


class Leitung:
    """Ersatz für serial.Serial: merkt sich jede Änderung von RTS und DTR."""

    def __init__(self):
        self.verlauf, self.offen, self._w = [], False, {"rts": True, "dtr": True}

    rts = property(lambda s: s._w["rts"], lambda s, w: s._setze("rts", w))
    dtr = property(lambda s: s._w["dtr"], lambda s, w: s._setze("dtr", w))

    def _setze(self, n, w):
        self._w[n] = w
        self.verlauf.append((n, w, self.offen))

    def open(self):
        self.verlauf.append(("open", self.rts, self.dtr))
        self.offen = True

    def close(self):
        self.offen = False


@pytest.fixture
def leitung(monkeypatch):
    le = Leitung()
    monkeypatch.setattr(handfunk, "_seriell", lambda: le)
    monkeypatch.setattr(handfunk, "serielle_ports", lambda art: ["COM7"])
    return le


def _geraet(monkeypatch, sk, **e):
    monkeypatch.setattr(cat, "_sd", lambda: sk)
    return handfunk.Handfunk("ht:Test", 0.0, {"ton_ein": "X6200", "ton_aus": "X6200", "pegel": 0.5, **e})


def test_serielle_sendetaste(leitung):
    t = handfunk.Sendetaste("rts")
    t.verbinden()
    assert ("open", False, False) in leitung.verlauf and leitung.port == "COM7"     # beim Öffnen nicht senden
    t.ptt(True)
    assert leitung.rts and not leitung.dtr and t.ptt_an()
    t.trennen()
    assert not leitung.rts and not leitung.offen
    a = handfunk.Sendetaste("dtr", "COM9")
    a.ptt(True)
    assert leitung.dtr and not leitung.rts and leitung.port == "COM9"
    a.ptt(False)
    assert not leitung.dtr
    a.trennen()


def test_sendetaste_faellt_spaetestens_nach_der_hoechstdauer(leitung, monkeypatch):
    monkeypatch.setattr(handfunk, "HOECHSTENS_S", 0.05)
    t = handfunk.Sendetaste("rts")
    t.ptt(True)
    time.sleep(0.3)
    assert not leitung.rts and not t.ptt_an()
    t.trennen()


def test_cm108(monkeypatch, tmp_path):
    assert handfunk.cm108_bericht(True) == bytes((0, 0, 4, 4, 0))
    assert handfunk.cm108_bericht(False) == bytes((0, 0, 0, 4, 0))
    geschrieben = []

    class Hid:
        def __init__(self, pfad):
            geschrieben.append(pfad)

        def schreiben(self, b):
            geschrieben.append(b)
            return len(b)

        def close(self):
            geschrieben.append("zu")
    monkeypatch.setattr(handfunk, "_Hid", Hid)
    monkeypatch.setattr(handfunk, "hid_geraete", lambda: ["/dev/hidraw3"])
    t = handfunk.Sendetaste("cm108")
    t.ptt(True)
    t.trennen()
    assert geschrieben == ["/dev/hidraw3", handfunk.cm108_bericht(False), handfunk.cm108_bericht(True),
                           handfunk.cm108_bericht(False), "zu"]


def test_soundchip_unter_linux_finden(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    for n, kennung in (("hidraw0", "0003:0000046D:0000C52B"), ("hidraw1", "0003:00000D8C:0000013C"),
                       ("hidraw2", "0003:00001209:00007388"), ("hidraw3", "0003:00000D8C:00009999")):
        (tmp_path / n / "device").mkdir(parents=True)
        (tmp_path / n / "device" / "uevent").write_text(f"DRIVER=hid\nHID_ID={kennung}\nHID_NAME=x\n")
    assert handfunk.hid_geraete(str(tmp_path)) == ["/dev/hidraw1", "/dev/hidraw2"]


def test_ohne_adapter_verstaendliche_meldung(monkeypatch):
    monkeypatch.setattr(handfunk, "serielle_ports", lambda art: [])
    with pytest.raises(GeraeteFehler, match="not found"):
        handfunk.Sendetaste("rts").verbinden()


def _rahmen():
    return [ax25.ui_rahmen("DO6SJR", "APRS", "WIDE1-1", ">Test of the handheld adapter")]


def _packet_modus():
    return next(b for b in ("PACKET", "PACKET1200") if handfunk.weg(b) == "fm")


def _sende_packet(monkeypatch):
    from hamtoolbox.modi import packet
    sk = SoundkarteNachbau()
    g = _geraet(monkeypatch, sk, vorlauf_ms=0)
    m = _packet_modus()
    a = sender.Auftrag(packet.vorbereiten(_rahmen(), m), m, 144.8e6, 0.0, time.time() + 1.1)
    s = sender.Aussendung(g, "ht", a)
    s.starte()
    s._faden.join(15)
    assert s.fehler == ""
    g.schliessen()
    return np.concatenate(sk.abgespielt)


def _dekodiere(monkeypatch, ton):
    """Ton → Empfang des Handfunkgeräts → Kanal → Packet-Empfänger der App."""
    from hamtoolbox.dsp.kanal import Kanal
    from hamtoolbox.modi.packet.afsk import AfskEmpfaenger
    sk = SoundkarteNachbau(np.concatenate([np.zeros(4800), ton, np.zeros(9600)]).astype(np.float32))
    g = _geraet(monkeypatch, sk)
    g.setze_betriebsart(_packet_modus())
    bloecke, rahmen = [], []
    g.starte_empfang(144.8e6, 48_000, bloecke.append)
    ende = time.time() + 10
    while len(bloecke) < len(sk.eingang) // 2400 and time.time() < ende:
        time.sleep(0.02)
    g.schliessen()
    k = Kanal(144.8e6)
    for b in bloecke:
        k.verarbeite(b)
    e = AfskEmpfaenger(rahmen.append)
    for _t, y in k.abholen_mit_zeit():
        e.zufuehren(y)
    return rahmen


def test_packet_hin_und_zurueck(monkeypatch, leitung):
    ton = _sende_packet(monkeypatch)
    assert ("rts", True, True) in leitung.verlauf and not leitung.rts
    assert 0.3 < np.max(np.abs(ton)) <= 0.62                    # Pegel 0,5; der Tiefpass schwingt etwas über
    for faktor in (1.0, 0.1):                                   # laut und leise
        assert len(_dekodiere(monkeypatch, ton * faktor)) == 1


def test_ton_folgt_dem_signal():
    """Nur die Töne 1200 und 2200 Hz, keine Gleichspannung."""
    from hamtoolbox.modi.packet import afsk
    a = np.sin(2 * np.pi * 1200 * np.arange(12_000) / 12_000)
    ph = np.interp(np.arange(48_000) / 48_000, np.arange(12_000) / 12_000, afsk.fm_phase(a))
    y = handfunk.TonAusFm()(0.9 * np.exp(1j * ph))[2000:-2000]
    sp = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    assert abs(np.argmax(sp) * 48_000 / len(y) - 1200) < 2 and abs(y.mean()) < 0.01 and 0.9 < y.max() < 1.05


@pytest.mark.parametrize("modus", ["FT8", "PSK31", "M17", "CW", "TUNE"])
def test_andere_betriebsarten_gesperrt(monkeypatch, leitung, modus):
    g = _geraet(monkeypatch, SoundkarteNachbau())
    with pytest.raises(SendeSperre, match="FM only"):
        sender.Aussendung(g, "ht", sender.Auftrag("CQ DO6SJR JO40", modus, 144.8e6, 1500.0, time.time() + 2))
    with pytest.raises(GeraeteFehler, match="FM only"):         # auch am Treiber vorbei an der Aussendung
        g.starte_senden(144.8e6, 48_000, lambda n: None, belegt_hz=(144.795e6, 144.805e6))
    assert not any(w for n, w, offen in leitung.verlauf if n == "rts" and offen)


def test_sstv_belegt_einen_fm_kanal(monkeypatch, leitung):
    """SSTV am Handfunkgerät ist FM: im schmalen SSTV-Segment (2,7 kHz) nicht erlaubt."""
    g = _geraet(monkeypatch, SoundkarteNachbau())
    a = sender.Auftrag("x", "SSTV", 144.5e6, 0.0, time.time() + 2)
    monkeypatch.setattr(sender, "Wellenform", lambda *x: None)
    sender.Aussendung(g, "cat", a)
    with pytest.raises(SendeSperre):
        sender.Aussendung(g, "ht", a)


def test_dialog_und_einstellungen(monkeypatch, leitung):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])  # noqa: F841
    from hamtoolbox.dienste.konfiguration import Einstellungen, Geraet
    from hamtoolbox.ui import cat_dialog, handfunk_dialog
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    d = handfunk_dialog.HandfunkDialog("UV-5R", {"ptt": "dtr", "port": "COM4", "pegel": 0.2, "vorlauf_ms": 600})
    w = d.werte()
    assert (w["ptt"], w["port"], w["pegel"], w["vorlauf_ms"]) == ("dtr", "COM4", 0.2, 600)
    assert d.kennung() == "ht:UV-5R" and w["ton_ein"] == "X6200 USB Audio"
    d.adapter.setCurrentIndex(0)
    assert d.werte()["port"] == ""
    d._testen(False)
    assert d.ergebnis.text().startswith("✓") and not leitung.offen
    assert not any(wert for _n, wert, offen in leitung.verlauf if offen)
    e = Einstellungen()
    e.geraete = [Geraet("ht:UV-5R", "empfang+senden", "UV-5R", 0.0, w)]
    s = EinstellungenDialog(e)
    s._ok()
    assert e.geraete[0].verstaerkung["ptt"] == "dtr" and e.geraete[0].verstaerkung["port"] == "COM4"
    assert cat_dialog  # Import bleibt gültig


def test_transverter_regel():
    """ESP32-C5: keine Bandeinträge mit Oszillator; der QO-100-Uplink (eigener Versatz) bleibt möglich."""
    from types import SimpleNamespace as N
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    h = Hauptfenster._lo_hindernis
    lnb, qo = N(lo_hz=116e6, sende_versatz_hz=0, anzeige="x"), N(lo_hz=9.75e9, sende_versatz_hz=8.0895e9, anzeige="x")
    for esp in ("esp32c5:/dev/x", "espdr-c5:/dev/x"):
        assert h(esp, lnb) and h(esp, lnb, senden=True) and h(esp, qo) and not h(esp, qo, senden=True)
        assert not h(esp, N(lo_hz=0, sende_versatz_hz=0, anzeige="x"))
    assert not h("hackrf:1", lnb) and not h("cat:x", lnb, senden=True)
