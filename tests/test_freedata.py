"""FreeDATA: Rahmen gleich dem Original (Referenz mit dem Python-Code von FreeDATA 0.18 erzeugt), Modem-Rundlauf."""

import json
from pathlib import Path

import numpy as np
import pytest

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
