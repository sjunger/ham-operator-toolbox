"""DATV / DVB-S (EN 300 421): RS gegen reedsolo, Rundlauf aller Coderaten, Energieverwischung, Spektrum."""

import numpy as np
import pytest

from hamtoolbox.modi.datv import dvbs


def _pakete(n, seed=1):
    rng = np.random.default_rng(seed)
    return [bytes([0x47]) + bytes(rng.integers(0, 256, 187, dtype=np.uint8)) for _ in range(n)]


def test_reed_solomon_wie_reedsolo():
    reedsolo = pytest.importorskip("reedsolo")
    rs = reedsolo.RSCodec(16, nsize=255, fcr=0, prim=0x11D, generator=2, c_exp=8)
    for p in _pakete(5):
        w = dvbs.rs_kodieren(p)
        assert w == bytes(rs.encode(p)) and dvbs.rs_syndrom_null(w)
        assert not dvbs.rs_syndrom_null(w[:100] + bytes([w[100] ^ 0x10]) + w[101:])


def test_energieverwischung():
    p = _pakete(8)
    v = dvbs.verwuerfeln(p)
    assert v[0][0] == 0xB8 and all(x[0] == 0x47 for x in v[1:])     # invertierter Sync nur am Gruppenanfang
    assert v[0][1:] != p[0][1:]
    assert dvbs.entwuerfeln(v) == p
    # PRBS-Anfang (EN 300 421, Bild 2): erste Bytes nach dem Startwert 100101010000000
    assert dvbs._PRBS[:2].tolist() == [0x03, 0xF6]


@pytest.mark.parametrize("rate", ["1/2", "2/3", "3/4", "5/6", "7/8"])
def test_rundlauf(rate):
    p = _pakete(32, seed=2)
    m = dvbs.DvbsModulator(dvbs.DvbsParameter(333_000, rate))
    s = np.concatenate([m.symbole(p[:13]), m.symbole(p[13:])])   # Aufrufgrenzen beliebig
    r = dvbs.zurueck(s, rate)
    assert len(r) >= 16 and r == p[:len(r)]


def test_basisband_bandbreite():
    par = dvbs.DvbsParameter(333_000, "1/2")
    y = dvbs.DvbsModulator(par, sps=6).basisband(_pakete(64))
    rate = 6 * par.symbolrate
    s = np.abs(np.fft.fftshift(np.fft.fft(y[: 2 ** 16]))) ** 2
    f = np.fft.fftshift(np.fft.fftfreq(2 ** 16, 1 / rate))
    innen = s[np.abs(f) < par.bandbreite / 2].sum() / s.sum()
    assert innen > 0.99                                   # RRC α = 0,35: belegt SR · 1,35
    assert abs(par.nutzrate - 306_882.35) < 1


@pytest.mark.parametrize("rate", ["1/2", "3/4"])
def test_empfang_mit_kanalstoerungen(rate):
    """Sender → Trägerablage, Phase, Taktunterschied (2,331 → 2 MS/s), Rauschen → Empfänger: Pakete fehlerfrei."""
    from scipy import signal

    from hamtoolbox.modi.datv import empfang
    from hamtoolbox.modi.datv.sender import DatvQuelle
    par = dvbs.DvbsParameter(333_000, rate)
    p = _pakete(400, seed=4)
    q = DatvQuelle(par, -500_000, pakete=p)
    teile = []
    while (b := q(65_536)) is not None:
        teile.append(b)
    x = np.concatenate(teile)
    t = np.arange(len(x)) / q.rate
    x = x * np.exp(1j * (2 * np.pi * 1234 * t + 0.7))
    x = signal.resample(x, int(len(x) * 2e6 / q.rate))
    x = x + (np.random.default_rng(5).standard_normal(len(x)) * (1 + 1j)) * 0.03
    r = empfang.empfangen(x, 2e6, par.symbolrate, -500_000, rate, max_symbole=60_000)
    assert r is not None and len(r.pakete) >= 16
    assert all(pk in set(p) for pk in r.pakete) and abs(r.traeger_hz - 1234) < 5 and r.mer_db > 20


def test_datv_reiter_sendet_ueber_datei_senke(tmp_path):
    """Reiter DATV: Testbild über ffmpeg → DVB-S → Datei-Senke; Stopp beendet die Sendung."""
    import shutil
    import time

    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg fehlt")
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'datv'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|FT8")
    f._datv_starten(dvbs.DvbsParameter(333_000, "1/2"), None, 2_350_000_000.0)
    assert f._datv is not None
    ende = time.time() + 6
    while time.time() < ende:
        app.processEvents()
        time.sleep(0.05)
    f.halt_tx()
    assert f._datv is None
    y, rate, mitte = lade_iq(tmp_path / "datv.sigmf-meta")
    assert mitte == pytest.approx(2_350_500_000) and len(y) > rate
    f.close()


@pytest.mark.parametrize("mod,rate,schutz", [("QPSK", "1/2", "1/4"), ("16QAM", "2/3", "1/8"),
                                             ("64QAM", "3/4", "1/32")])
def test_dvbt_rundlauf(mod, rate, schutz):
    from hamtoolbox.modi.datv import dvbt
    par = dvbt.DvbtParameter(2e6, mod, rate, schutz)
    p = _pakete(240, seed=6)
    y = dvbt.DvbtModulator(par).basisband(p)
    r = dvbt.zurueck(y, par)
    assert len(r) >= 200 and r == p[:len(r)]


def test_dvbt_konstanten():
    from hamtoolbox.modi.datv import dvbt
    h = dvbt.symbol_permutation()
    assert len(h) == 1512 and len(set(h)) == 1512
    assert abs(np.mean(np.abs(dvbt.konstellation("64QAM")) ** 2) - 1) < 1e-9
    par = dvbt.DvbtParameter(2e6, "QPSK", "1/2", "1/4")
    assert abs(par.nutzrate - 4_976_470.6 / 4) < 1                # 8-MHz-Wert / 4
    tps = dvbt._tps_bits(par, 0)
    assert tps[1:17].tolist() == [int(c) for c in "0011010111101110"]   # Synchronwort Rahmen 1


def test_tx_filter_nach_belegung():
    from hamtoolbox.geraete.hackrf import tx_filter_hz
    assert tx_filter_hz(2_320_900_000, (2_320_066_450, 2_320_066_600)) == 1_750_000   # FT8 an der Bandkante
    assert tx_filter_hz(2_350_000_000, (2_349_050_000, 2_350_950_000)) == 2_500_000   # DVB-T 2 MHz


def test_dvbt_empfang_mit_kanalstoerungen():
    from scipy import signal

    from hamtoolbox.modi.datv import dvbt, dvbt_empfang
    par = dvbt.DvbtParameter(2e6, "QPSK", "1/2", "1/4")
    p = _pakete(500, seed=11)
    y = dvbt.DvbtModulator(par).basisband(p)
    x = signal.resample_poly(y, 7, 2)                  # 2,2857 → 8 MS/s
    x = np.concatenate([np.zeros(12_345), x])
    rng = np.random.default_rng(12)
    x = x * np.exp(2j * np.pi * (-1.5e6 + 37) * np.arange(len(x)) / 8e6 + 0.4j)
    x = x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * 0.01
    r = dvbt_empfang.empfangen(x, 8e6, -1.5e6, par)
    assert r is not None and len(r.pakete) >= 400 and all(pk in set(p) for pk in r.pakete)
    assert abs(r.traeger_hz - 37) < 3 and r.mer_db > 12
