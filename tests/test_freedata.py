"""FreeDATA: Rahmen gleich dem Original (Referenz mit dem Python-Code von FreeDATA 0.18 erzeugt), Modem-Rundlauf."""

import json
from pathlib import Path

import numpy as np
import pytest
import sys
sys.path.insert(0, str(Path(__file__).parent))

from hamtoolbox.modi.freedata import modem, rahmen
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE as M

REF = json.loads((Path(__file__).parent / "daten" / "freedata_referenz.json").read_text())
pytestmark = pytest.mark.skipif(not modem.verfuegbar()[0], reason="libcodec2 für FreeDATA fehlt")


def _fabrik():
    f = rahmen.Fabrik("DO6SJR-7", "JO31JF")
    return f


def test_kodierung_wie_freedata():
    assert rahmen.crc24("DL1ABC-0").hex() == REF["crc24"]
    assert rahmen.crc32(b"Hallo Welt").hex() == REF["crc32"]
    assert rahmen.ruf_zu_bytes("DO6SJR-7").hex() == REF["call"]
    assert rahmen.bytes_zu_ruf(bytes.fromhex(REF["call"])) == REF["call_rueck"]
    assert rahmen.encode_grid("JO31JF").hex() == REF["grid"] and rahmen.decode_grid(bytes.fromhex(REF["grid"])) == \
        REF["grid_rueck"]
    assert rahmen.voll("DO6SJR") == "DO6SJR-0"


def test_rahmen_wie_freedata():
    f = _fabrik()
    gebaut = {
        "ping": f.ping("DL1ABC-0"), "ping_ack": f.ping_ack("DL1ABC-0", 5.3), "cq": f.cq(), "qrv": f.qrv(-7.2),
        "beacon": f.beacon(True), "arq_open": f.arq_open("DL1ABC-0", 42, 2438),
        "arq_open_ack": f.arq_open_ack(42, "DL1ABC-0"),
        "arq_info": f.arq_info(42, 12345, rahmen.crc32(b"Hallo Welt"), 20),
        "arq_info_ack": f.arq_info_ack(42, 512, 2, 1),
        "arq_burst": f.arq_burst(M.datac4, 42, 100, b"Testdaten fuer FreeDATA", 0),
        "arq_burst_ack": f.arq_burst_ack(42, 1, final=True, pruefsumme=True),
        "arq_stop": f.arq_stop(42),
    }
    for k, v in gebaut.items():
        assert v.hex() == REF[k], k


def test_zerlegen_wie_freedata():
    for k in ("arq_open", "arq_info_ack", "beacon", "ping_ack"):
        z = rahmen.zerlegen(bytes.fromhex(REF[k]) + b"\x00\x00")
        for feld, soll in REF["zerlegt_" + k].items():
            ist = z[feld]
            assert (ist.hex() if isinstance(ist, bytes) else ist) == soll, (k, feld)
    z = rahmen.zerlegen(bytes.fromhex(REF["arq_burst_ack"]) + b"\x00\x00", M.signalling_ack)
    assert z == REF["zerlegt_burst_ack"]


@pytest.mark.parametrize("mode", [M.signalling, M.signalling_ack, M.datac4, M.data_ofdm_500, M.datac1,
                                  M.data_ofdm_2438], ids=lambda m: m.name)
def test_modem_rundlauf(mode):
    bpf = modem.bytes_je_rahmen(mode)
    r = bytes((i * 7 + 3) % 256 for i in range(bpf - 2))
    a = modem.Modulator().burst(mode, [r])
    x = a.astype(np.float32) + np.random.default_rng(1).normal(0, 200, len(a))
    x = np.concatenate([np.zeros(4000), x, np.zeros(16000)])
    dem = modem.Demodulator([mode])
    got = []
    for i in range(0, len(x), 1600):
        got += dem.zufuehren(np.clip(x[i:i + 1600], -32768, 32767).astype(np.int16))
    assert any(g.daten[:bpf - 2] == r and g.mode == mode for g in got)


def test_zwei_stationen_ping_nachricht_bild_lesebestaetigung():
    import time

    from freedata_kanal import Kanal
    from hamtoolbox.modi.freedata import station
    k = Kanal()
    log = []
    a = station.Station("DO6SJR", "JO31jf", k.sender("a"), lambda art, d: log.append(("A", art, d)), k.modi("a"))
    b = station.Station("DL1ABC", "JN58td", k.sender("b"), lambda art, d: log.append(("B", art, d)), k.modi("b"))
    k.anschliessen("a", a)
    k.anschliessen("b", b)

    def warten(bedingung, s=120):
        ende = time.time() + s
        while time.time() < ende and not bedingung():
            time.sleep(0.1)
        return bedingung()
    a.ping("DL1ABC")
    assert warten(lambda: any(x[1] == "ping_ack" for x in log))
    ack = next(x[2] for x in log if x[1] == "ping_ack")
    assert ack["ruf"] == "DL1ABC-0" and ack["locator"] == "JN58TD"
    bild = bytes(np.random.default_rng(5).integers(0, 256, 1500, dtype=np.uint8))
    n = a.nachricht_senden("DL1ABC", "Hallo – mit Bild", [{"name": "bild.webp", "type": "image/webp", "data": bild}])
    assert warten(lambda: n.status in ("transmitted", "failed")) and n.status == "transmitted"
    ein = [m for m in b.nachrichten if m.eingehend]
    assert len(ein) == 1 and ein[0].body == "Hallo – mit Bild" and ein[0].attachments[0]["data"] == bild
    assert ein[0].hamtoolbox and not n.gelesen
    b.gelesen(ein[0])
    assert warten(lambda: n.gelesen)
    assert not [m for m in a.nachrichten if m.eingehend]          # Lesebestätigung erscheint nicht als Nachricht


def test_nachricht_von_original_freedata_ohne_hamtoolbox_feld():
    """Original-FreeDATA schickt kein „hamtoolbox“-Feld: lesen, aber keine Lesebestätigung zurückschicken."""
    import json

    from hamtoolbox.modi.freedata import station
    roh = json.dumps({"id": "DL1ABC-0_DO6SJR-0_2026", "origin": "DL1ABC-0", "destination": "DO6SJR-0",
                      "body": "Hi", "attachments": [{"name": "a.txt", "type": "text/plain",
                                                     "data": "SGFsbG8="}]}).encode()
    gesendet = []
    st = station.Station("DO6SJR", "JO31jf", lambda m, r: gesendet.append(m))
    st.daten_erhalten("DL1ABC-0", station.verpacken(roh, station.TYP_P2PMSG), station.TYP_P2PMSG)
    n = st.nachrichten[0]
    assert n.body == "Hi" and n.attachments[0]["data"] == b"Hallo" and not n.hamtoolbox
    st.gelesen(n)
    assert n.gelesen and not st.iss and not gesendet


def test_lesebestaetigung_wartet_auf_sendefreigabe():
    from hamtoolbox.modi.freedata import station
    frei = [False]
    gesendet = []
    st = station.Station("DO6SJR", "JO31jf", lambda m, r: gesendet.append(m), darf_senden=lambda: frei[0])
    n = station.Nachricht.neu("DL1ABC", "DO6SJR", "Hallo")
    n.eingehend, n.hamtoolbox = True, True
    st.nachrichten.append(n)
    st.gelesen(n)
    assert n.gelesen and not st.iss
    frei[0] = True
    st.nachholen()
    assert n.gelesen and len(st.iss) == 1
    next(iter(st.iss.values())).state = station.ISS.ABORTED      # Wiederholungen im Test beenden


def test_arbeitsplatz_im_hauptfenster():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "80 m|FREEDATA"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    app.processEvents()
    assert f._ap_name == "freedata" and f.wasserfall.parent() is f._wf_platz["freedata"]
    assert f._fd is not None and f._fd[0].fabrik.ruf == "DO6SJR-0"
    meldungen = []
    f.freedata.ereignis_sig.connect(lambda art, d: meldungen.append((art, d)))
    f._fd_senden(M.signalling, [f._fd[0].fabrik.cq()])          # ohne Freigabe: unterdrückt
    app.processEvents()
    assert any(art == "fehler" and "nicht freigegeben" in d["text"] for art, d in meldungen)
    f.kopf.modus.setCurrentText("FT8")
    assert f._fd is None and f._ap_name == "slot"
    f.close()
