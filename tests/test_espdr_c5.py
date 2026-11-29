"""ESP32-C5 with the espdr firmware (geraete/espdr_c5.py): resampling, I/Q to polar records, the receive packets."""
import numpy as np
import pytest

pytest.importorskip("espdr")
from espdr import txmodes  # noqa: E402

from hamtoolbox.geraete import erzeuge  # noqa: E402
from hamtoolbox.geraete.basis import GeraeteFehler  # noqa: E402
from hamtoolbox.geraete.espdr_c5 import (RECORD_RATE, STREAM_RATE, EspdrC5, Umtaster, _Sammler,  # noqa: E402
                                      iq_zu_records)
from hamtoolbox.geraete.basis import Zeitbezug  # noqa: E402


def ton(n, f, rate, a=0.5):
    return (a * np.exp(2j * np.pi * f / rate * np.arange(n))).astype(np.complex64)


def spitze(x, rate):
    n = len(x)
    p = np.abs(np.fft.fft(x * np.hanning(n)))
    return np.fft.fftfreq(n, 1 / rate)[np.argmax(p)]


def test_umtaster_keeps_frequency_and_is_seamless_across_blocks():
    x = ton(62_500, 1_000, 62_500)
    am_stueck = Umtaster(62_500, RECORD_RATE)(x)
    um = Umtaster(62_500, RECORD_RATE)
    in_teilen = np.concatenate([um(x[i:i + 777]) for i in range(0, len(x), 777)])
    n = min(len(am_stueck), len(in_teilen))
    assert n >= RECORD_RATE * 0.99
    assert np.allclose(am_stueck[:n], in_teilen[:n], atol=1e-5)
    assert spitze(in_teilen[1000:], RECORD_RATE) == pytest.approx(1_000, abs=5)


def test_iq_to_records_frequency_and_envelope():
    z = ton(4000, 1_000, RECORD_RATE, a=0.5)
    rec, letzte = iq_zu_records(z, z[0], txmodes.peak_code(0.0), 0.0, txmodes)
    q4 = (rec & 0xFFFF).astype(np.uint16).view(np.int16)
    codes = (rec >> 16) & 0xFF
    assert np.median(q4) == round(1_000 / txmodes.Q4_HZ)
    assert len(set(codes[1:].tolist())) == 1 and txmodes.GAIN_STRONGEST < codes[1] < txmodes.GAIN_WEAKEST
    assert letzte == pytest.approx(z[-1])
    still, _ = iq_zu_records(np.zeros(100, np.complex64), 0j, txmodes.peak_code(0.0), 0.0, txmodes)
    assert not np.any(still & 0xFFFF) and np.all(((still >> 16) & 0xFF) == txmodes.GAIN_WEAKEST)


def paket(first, x):
    """A cs8 stream packet as the firmware's stream carries it: LO minus RF, so the conjugate of RF minus LO."""
    y = np.conj(x)
    v = np.empty(2 * len(y), np.int8)
    v[0::2] = np.round(y.real * 127)
    v[1::2] = np.round(y.imag * 127)
    return dict(format=1, count=len(x), first=first), v.tobytes()


def test_sammler_blocks_sign_decimation_and_gaps():
    bloecke = []
    s = _Sammler(62_500, 0.0, 2_350e6, Zeitbezug(62_500), bloecke.append, 0)
    x = ton(STREAM_RATE // 5, 10_000, STREAM_RATE, a=0.5)       # RF 10 kHz above the LO
    for i in range(0, len(x) - 90, 90):
        s(*paket(i, x[i:i + 90]))
    s.flush()
    y = np.concatenate([b.samples for b in bloecke])
    assert all(b.rate == 62_500 for b in bloecke)
    assert [b.index for b in bloecke] == list(np.cumsum([0] + [len(b) for b in bloecke[:-1]]))
    assert not any(b.luecke for b in bloecke)
    assert spitze(y[500:], 62_500) == pytest.approx(10_000, abs=20)         # above the centre, as HAM Operator Toolbox expects
    n0 = len(bloecke)
    s(*paket(len(x) + 4 * 900, x[:90]))                                     # 900 decimated samples missing
    s.flush()
    assert bloecke[n0].luecke and bloecke[n0].index >= bloecke[n0 - 1].index + len(bloecke[n0 - 1]) + 899


def test_factory_and_refusals_without_hardware():
    g = erzeuge("espdr-c5:/dev/cu.usbmodemX", 0.0, {"gain": 55})
    assert isinstance(g, EspdrC5) and g.gain == 55 and g.port == "/dev/cu.usbmodemX"
    f = g.faehigkeiten
    assert f.empfang and f.senden and not f.vollduplex and 250e3 in f.raten
    with pytest.raises(GeraeteFehler, match="narrowband"):
        g.starte_senden(2_350_000_000, 62_500, lambda n: None, belegt_hz=(2_349_970_000, 2_350_030_000))
    with pytest.raises(GeraeteFehler, match="rates"):
        g.starte_empfang(2_350_000_000, 100e3, lambda b: None)
    with pytest.raises(GeraeteFehler, match="receives only"):         # the 2 m band: refused at once, not in the thread
        g.starte_empfang(144_199_000, 250e3, lambda b: None)


def test_wache_restarts_on_a_rising_floor_not_on_a_strong_carrier():
    from hamtoolbox.geraete.espdr_c5 import Wache
    rng = np.random.default_rng(3)

    def rauschen(a):
        return (a * (rng.standard_normal(2500) + 1j * rng.standard_normal(2500))).astype(np.complex64)

    w = Wache()
    assert not any(w(rauschen(0.01)) for _ in range(40))                      # baseline
    stark = [w(rauschen(0.01) + ton(2500, 30_000, 250e3, a=0.9)) for _ in range(60)]
    assert not any(stark)                                                     # a clean carrier, 40 dB up: no restart
    ueber = [w(rauschen(0.2)) for _ in range(40)]                             # the floor 26 dB up: the ring wraps
    assert any(ueber) and ueber.index(True) == Wache.HALTE_BLOECKE - 1
