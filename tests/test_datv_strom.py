"""DATV-Empfang fortlaufend: C-Kern (Viterbi, PLL, RS) gegen die Python-Fassungen, Bausteine, DVB-S-Strom."""

import numpy as np
import pytest
from scipy import signal

from hamtoolbox.modi.datv import dvbs, empfang, nativ
from hamtoolbox.modi.datv.dvbs_strom import DvbsStrom, Entschachteler, Umtaster

pytestmark = pytest.mark.skipif(not nativ.verfuegbar(), reason="libdatvc fehlt (native/bauen.sh)")


def _pakete(n, seed=1):
    rng = np.random.default_rng(seed)
    return [bytes([0x47, int(rng.integers(0, 0x80))]) + bytes(rng.integers(0, 256, 186, dtype=np.uint8))
            for _ in range(n)]


@pytest.mark.parametrize("rate", ["1/2", "2/3", "3/4", "5/6", "7/8"])
def test_viterbi_c_bitgleich_mit_python(rate):
    rng = np.random.default_rng(3)
    s = dvbs.DvbsModulator(dvbs.DvbsParameter(333_000, rate)).symbole(_pakete(16))
    i, q = (s.real < 0).astype(np.uint8), (s.imag < 0).astype(np.uint8)
    i[rng.random(len(i)) < 0.03] ^= 1
    x, y = dvbs._entpunktieren(i, q, rate)
    ref = dvbs._viterbi_python(x, y)
    wx, wy = dvbs.weich(x), dvbs.weich(y)
    assert (nativ.viterbi_block(wx, wy, dvbs.ausgabetabelle()) == ref).all()
    v = nativ.ViterbiStrom(dvbs.ausgabetabelle(), 256)
    strom = np.concatenate([v(wx[k:k + 777], wy[k:k + 777]) for k in range(0, len(x), 777)])
    assert len(strom) == len(x) - 256 and (strom == ref[:len(strom)]).all()


def test_pll_wie_python():
    rng = np.random.default_rng(4)
    s = (np.sign(rng.standard_normal(3000)) + 1j * np.sign(rng.standard_normal(3000))) / np.sqrt(2)
    s = s * np.exp(1j * (0.3 + 0.001 * np.arange(3000)))
    z = [0.0, 0.0]
    c = nativ.qpsk_pll(s, z)
    phase, freq = 0.0, 0.0
    for k, v in enumerate(s):
        w = v * np.exp(-1j * phase)
        assert abs(c[k] - w) < 1e-9
        d = (np.sign(w.real) + 1j * np.sign(w.imag)) / np.sqrt(2)
        e = np.angle(w * np.conj(d))
        freq += 1e-4 * e
        phase += freq + 0.02 * e
    assert z == pytest.approx([phase, freq])


def test_rs_korrigiert_bis_acht_bytes():
    rng = np.random.default_rng(5)
    for n in range(120):
        p = _pakete(1, seed=n)[0]
        w = bytearray(dvbs.rs_kodieren(p))
        k = n % 11
        for j in rng.choice(204, k, replace=False):
            w[j] ^= int(rng.integers(1, 256))
        r, c = nativ.rs_dekodieren(bytes(w))
        if k <= 8:
            assert r[:188] == p and c == k and dvbs.rs_dekodieren(bytes(w)) == p
        else:
            assert r is None or r[:188] != p


def test_umtaster_und_entschachteler_stetig():
    rng = np.random.default_rng(6)
    x = rng.standard_normal(50_000) + 1j * rng.standard_normal(50_000)
    u = Umtaster(4, 7)
    stueck = np.concatenate([u(x[k:k + n]) for k, n in zip(range(0, 50_000, 3001), [3001] * 20)])
    ganz = Umtaster(4, 7)(x)
    assert len(stueck) > 28_000 and np.allclose(stueck, ganz[:len(stueck)])
    daten = rng.integers(0, 256, 30_000, dtype=np.uint8)
    ref = np.frombuffer(dvbs.Verschachteler(entschachteln=True)(daten.tobytes()), np.uint8)
    e = Entschachteler()
    assert (np.concatenate([e(daten[k:k + 997]) for k in range(0, 30_000, 997)]) == ref).all()


def test_vorstufe_c_wie_python_kette():
    """C-Vorstufe = Gleichanteil-Sperre → Oszillator → Umtaster → RRC in Python (bis auf Laufzeit, float32)."""
    from hamtoolbox.modi.datv.dvbs_strom import Gleichanteil, Oszillator, c_vorstufe
    rng = np.random.default_rng(9)
    for rate, ziel, mit_rrc in ((2_664_000, 1_332_000, True), (6_000_000, 2_000_000 * 8 / 7, False)):
        x = (rng.standard_normal(200_000) + 1j * rng.standard_normal(200_000)).astype(np.complex64) + 0.3
        from fractions import Fraction
        fr = Fraction(ziel / rate).limit_denominator(1000)
        u, g, o = Umtaster(fr.numerator, fr.denominator), Gleichanteil(rate), Oszillator(-500_000.0, rate)
        h = dvbs.rrc(0.35, 4) if mit_rrc else None
        zi = np.zeros(len(h) - 1, complex) if mit_rrc else None
        ref = []
        for k in range(0, len(x), 30_001):
            z = u(g(x[k:k + 30_001]) * o(len(x[k:k + 30_001])))
            if mit_rrc:
                z, zi = signal.lfilter(h, 1.0, z, zi=zi)
            ref.append(z)
        ref = np.concatenate(ref)
        v = c_vorstufe(rate, ziel, -500_000.0, h)
        c = np.concatenate([v(x[k:k + 17_777]) for k in range(0, len(x), 17_777)])
        lag = int(np.argmax([abs(np.vdot(c[5000 + s:15000 + s], ref[5000:15000])) for s in range(-100, 100)])) - 100
        a, b = c[5000 + lag:60_000 + lag], ref[5000:5000 + 55_000]
        assert np.linalg.norm(a - b) / np.linalg.norm(b) < 1e-5


def test_ldpc_bch_crc_c_wie_python():
    from hamtoolbox.modi.datv import dvbs2 as s2
    from hamtoolbox.modi.datv import dvbs2_empfang as e2
    rng = np.random.default_rng(10)
    for rate, kurz in (("1/2", True), ("2/3", False)):
        n = 16200 if kurz else 64800
        for sigma in (0.6, 0.85):
            llr = 2 * (1 + rng.standard_normal(n) * sigma) / sigma ** 2          # Nullwort
            hc, okc = e2.ldpc_dekodieren(llr, rate, kurz)
            hp, okp = e2._ldpc_python(llr, rate, kurz)
            assert okc == okp and (not okc or (hc == hp).all())
        kbch, _, t = (s2.KURZ if kurz else s2.NORMAL)[rate]
        m = rng.integers(0, 2, kbch).astype(np.uint8)
        assert (s2.bch_kodieren(m, kurz, t) == s2._bch_python(m, s2.bch_generator(kurz, t))).all()
    for _ in range(50):
        d = rng.integers(0, 256, int(rng.integers(1, 200)), dtype=np.uint8)
        assert s2._crc8(d) == s2._crc8_python(d)


@pytest.mark.parametrize("mod", ["QPSK", "16QAM", "64QAM"])
def test_dvbt_zellen_c_wie_numpy(mod):
    from hamtoolbox.modi.datv import dvbt
    from hamtoolbox.modi.datv.dvbt_empfang import SymbolAuswertung
    rng = np.random.default_rng(11)
    par = dvbt.DvbtParameter(2e6, mod, "1/2", "1/4")
    sa_c, sa_p = SymbolAuswertung(par, weich=True), SymbolAuswertung(par, weich=True)
    sa_p._c = None
    y = dvbt.DvbtModulator(par).basisband(_pakete(64))
    n = dvbt.N_FFT
    for s in range(3):
        a0 = s * (n + n // 4) + n // 4
        nutz = y[a0:a0 + n] + (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * 0.02
        a, b = sa_c(nutz), sa_p(nutz)
        assert (a[0] == b[0]).all() and a[1] == pytest.approx(b[1], rel=1e-5) and a[2] == pytest.approx(b[2])


def test_pulsformer_und_verschachteler_wie_bisher():
    rng = np.random.default_rng(12)
    h = dvbs.rrc(0.35, 4)
    s = rng.standard_normal(3000) + 1j * rng.standard_normal(3000)
    p = dvbs.Pulsformer(h, 4)
    y = np.concatenate([p(s[k:k + 333]) for k in range(0, 3000, 333)])
    hoch = np.zeros(12000, complex)
    hoch[::4] = s
    assert np.allclose(y, np.convolve(np.concatenate([np.zeros(len(h) - 1), hoch]), h, mode="valid"))
    d = rng.integers(0, 256, 12000, dtype=np.uint8).tobytes()
    v, e = dvbs.Verschachteler(), dvbs.Verschachteler(entschachteln=True)
    zurueck = e(b"".join(v(d[k:k + 777]) for k in range(0, 12000, 777)))
    verz = (dvbs.I_VERSCH - 1) * dvbs.M_VERSCH * dvbs.I_VERSCH
    assert zurueck[verz:] == d[:len(d) - verz]


def _signal(par, pakete, rxrate, dauer, ppm, ablage, rausch, rng):
    from hamtoolbox.modi.datv.sender import DatvQuelle
    q = DatvQuelle(par, ablage, pakete=pakete)
    teile = []
    while sum(len(t) for t in teile) < q.rate * dauer:
        b = q(65536)
        if b is None or len(b) == 0:
            break
        teile.append(b)
    x = np.concatenate(teile)[:int(q.rate * dauer)]
    y = signal.resample(x, int(len(x) * rxrate / (q.rate * (1 + ppm * 1e-6))))
    y = y * np.exp(2j * np.pi * 700 * np.arange(len(y)) / rxrate)
    return y + (rng.standard_normal(len(y)) + 1j * rng.standard_normal(len(y))) * np.sqrt(
        np.mean(np.abs(y) ** 2)) * rausch


@pytest.mark.parametrize("rate, rausch", [("1/2", 0.5), ("3/4", 0.3)])
def test_dvbs_strom_mit_stoerungen_und_unterbrechung(rate, rausch):
    rng = np.random.default_rng(7)
    pakete = _pakete(160)
    par = dvbs.DvbsParameter(333_000, rate)
    y = _signal(par, pakete * 6, 2_000_000, 2.5, 0.4, -500_000.0, rausch, rng)
    # Unterbrechung: 0,3 s nur Rauschen → Synchronverlust, danach neue Akquise
    a, b = int(1.2e6), int(1.8e6)
    y[a:b] = (rng.standard_normal(b - a) + 1j * rng.standard_normal(b - a)) * np.std(y[:a]) * 0.7
    e = DvbsStrom(2_000_000, 333_000, -500_000.0, rate)
    aus, k = [], 0
    while k < len(y):
        n = int(rng.integers(5000, 150_000))
        aus += e(y[k:k + n])
        k += n
    ref = set(pakete)
    gut = [p for p in aus if not p[1] & 0x80]
    assert all(p in ref for p in gut)
    assert len(gut) > 250 and e.stand.akquisen == 2 and e.stand.sync
    assert e.stand.ablage_hz == pytest.approx(-500_000 + 700, abs=30)
    assert e.stand.mer_db > 5


def _stueckweise(e, y, rng, groesste=150_000):
    aus, k = [], 0
    while k < len(y):
        n = int(rng.integers(5000, groesste))
        aus += e(y[k:k + n])
        k += n
    return aus


def _luecke(y, rng, von, bis):
    a, b = int(von), int(bis)
    y[a:b] = (rng.standard_normal(b - a) + 1j * rng.standard_normal(b - a)) * np.std(y[:a]) * 0.7


@pytest.mark.parametrize("mod, rate, kurz, piloten, rausch", [("QPSK", "1/2", True, True, 0.3),
                                                               ("8PSK", "2/3", False, True, 0.15),
                                                               ("QPSK", "3/4", True, False, 0.2)])
def test_dvbs2_strom(mod, rate, kurz, piloten, rausch):
    from hamtoolbox.modi.datv import dvbs2 as s2
    from hamtoolbox.modi.datv.dvbs2_strom import Dvbs2Strom
    rng = np.random.default_rng(3)
    pakete = _pakete(200)
    par = s2.Dvbs2Parameter(333_000, mod, rate, kurz, piloten)
    y = _signal(par, pakete * 12, 2_000_000, 2.0, 0.4, -500_000.0, rausch, rng)
    if kurz and piloten:
        _luecke(y, rng, 1.4e6, 1.8e6)                      # Unterbrechung → Neuakquise
    e = Dvbs2Strom(2_000_000, par, -500_000.0)
    aus = _stueckweise(e, y, rng)
    assert len(aus) > 200 and all(p in set(pakete) for p in aus)
    assert e.stand.sync and e.stand.ablage_hz == pytest.approx(-500_000 + 700, abs=5)
    assert e.stand.akquisen == (2 if kurz and piloten else 1)
    assert e.stand.rahmen_ok >= e.stand.rahmen - (12 if kurz and piloten else 0)


@pytest.mark.parametrize("mod, rate, schutz, rausch", [("QPSK", "1/2", "1/4", 0.2), ("16QAM", "2/3", "1/8", 0.1)])
def test_dvbt_strom(mod, rate, schutz, rausch):
    """Auch ganzzahlige Trägerablage (700 Hz > halber Trägerabstand 558 Hz) und Taktablage."""
    from hamtoolbox.modi.datv import dvbt
    from hamtoolbox.modi.datv.dvbt_strom import DvbtStrom
    rng = np.random.default_rng(4)
    pakete = _pakete(200)
    par = dvbt.DvbtParameter(2_000_000.0, mod, rate, schutz)
    y = _signal(par, pakete * 20, 6_000_000, 2.5, 0.4, -1_100_000.0, rausch, rng)
    if mod == "QPSK":
        _luecke(y, rng, 6.0e6, 7.8e6)
    e = DvbtStrom(6_000_000, par, -1_100_000.0)
    aus = _stueckweise(e, y, rng, 300_000)
    gut = [p for p in aus if not p[1] & 0x80]
    assert len(gut) > 1000 and all(p in set(pakete) for p in gut)
    assert e.stand.sync and e.stand.ablage_hz == pytest.approx(-1_100_000 + 700, abs=5)
    if mod == "QPSK":
        assert e.stand.akquisen == 2 and e.stand.fehlerhaft <= 70     # Verlust erst nach 64 Paketen erkannt
    else:
        assert e.stand.fehlerhaft == 0


def test_empfang_offline_nutzt_c_kern():
    rng = np.random.default_rng(8)
    pakete = _pakete(96)
    par = dvbs.DvbsParameter(333_000, "1/2")
    y = _signal(par, pakete * 3, 2_000_000, 1.0, 0.0, -500_000.0, 0.3, rng)
    r = empfang.empfangen(y, 2_000_000, 333_000, -500_000.0, "1/2", max_symbole=10 ** 7)
    assert r is not None and len(r.pakete) > 100 and all(p in set(pakete) for p in r.pakete)


@pytest.mark.parametrize("norm", [0, 1, 3])               # Index im Reiter: DVB-S, DVB-S2 QPSK, DVB-T 2 MHz
def test_datv_reiter_empfaengt_bild_aus_datei(tmp_path, norm):
    """Reiter DATV: DVB-S/S2/T aus einer I/Q-Datei (Dateigerät, Echtzeit) → Sync, Pakete, Bild über ffmpeg."""
    import subprocess
    import time

    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.modi.datv import dvbs2, dvbt
    from hamtoolbox.modi.datv.empfaenger import ffmpeg_pfad
    from hamtoolbox.modi.datv.sender import DatvQuelle
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    ff = ffmpeg_pfad()
    if not ff:
        pytest.skip("ffmpeg fehlt")
    ts = tmp_path / "test.ts"
    subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10", "-t", "3",
                    "-c:v", "libx264", "-g", "5", "-b:v", "120k", "-f", "mpegts", str(ts)], check=True)
    roh = ts.read_bytes()
    par = {0: dvbs.DvbsParameter(333_000, "1/2"), 1: dvbs2.Dvbs2Parameter(333_000, "QPSK", "1/2", True, True),
           3: dvbt.DvbtParameter(2_000_000.0, "QPSK", "1/2", "1/4")}[norm]   # wie die Vorgaben im Reiter
    q = DatvQuelle(par, -500_000.0, pakete=[roh[i:i + 188] for i in range(0, len(roh) - 187, 188)])
    teile = []
    while sum(len(t) for t in teile) < q.rate * 3:
        b = q(65536)
        if b is None or len(b) == 0:
            break
        teile.append(b)
    f_sig = 2_350_000_000.0
    np.save(tmp_path / "datv.npy", np.concatenate(teile).astype(np.complex64))
    # Datei in Schleife: unter Last (ganze Testsuite) verliert der Echtzeit-Empfang Daten; mit nur einem Durchlauf
    # von 3 s blieben dann 0 Bilder (wackelte bis 01.12.2026), so gibt es weitere Durchläufe bis zur Frist
    kennung = f"datei:{tmp_path / 'datv.npy'}?rate={q.rate:.0f}&f={f_sig + 500_000:.0f}&schleife=1"
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.geraete.append(konfiguration.Geraet(kennung, "empfang", "Datei"))
    e.sitzung.empfaenger = kennung
    f = Hauptfenster(e, ntp_pruefen=False)
    f.datv.frequenz.setValue(f_sig / 1e6)
    f.datv.norm.setCurrentIndex(norm)
    f.datv.symbolrate.setCurrentIndex(f.datv.symbolrate.findData(333_000))
    f.datv.fec.setCurrentText("1/2")
    f.datv._empfang_anstossen()
    assert f._datv_rx is not None
    ende = time.time() + 30
    emp = f._datv_rx[1]
    # Bis 5 Bilder da sind und Sync besteht: an der Nahtstelle der Dateischleife bricht der Strom ab, der Empfänger
    # verliert dort kurz den Sync und fängt sich neu (wackelte bis 05.12.2026, wenn die Prüfung genau dort lag)
    while time.time() < ende and not (emp.bild()[0] >= 5 and emp.stand.sync):
        app.processEvents()
        time.sleep(0.05)
    assert emp.stand.sync and emp.stand.pakete > 100 and emp.bild()[0] >= 5
    assert type(f.datv.parameter()) is type(par) and emp.par == par
    ende = time.time() + 3                    # Anzeige folgt im Takt des Reiters (früher wackelte der Test daran)
    while time.time() < ende and "Sync" not in f.datv.rx_werte.text():
        app.processEvents()
        time.sleep(0.05)
    assert "Sync" in f.datv.rx_werte.text() and f.datv.rx_bild.pixmap() is not None
    f._datv_empfang_stoppen()
    assert f._datv_rx is None and f.datv.rx_start.isEnabled()
    f.close()


@pytest.mark.parametrize("rechner", ["voll", "pi4", "pi5"])
def test_reiter_graut_aus_was_der_rechner_nicht_schafft(rechner, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.modi.datv import leistung
    from hamtoolbox.ui.datv_ansicht import DatvAnsicht
    monkeypatch.setenv("HAMTOOLBOX_RECHNER", rechner)
    leistung.profil.cache_clear()
    try:
        app = QApplication.instance() or QApplication([])
        w = DatvAnsicht()
        p = leistung.profil()
        an = [w.norm.model().item(i).isEnabled() for i in range(w.norm.count())]
        assert an[3] == bool(p.t_senden) or not p.eingeschraenkt
        w.norm.setCurrentIndex(3)
        if rechner == "pi4":
            assert w.norm.currentIndex() == 0                 # DVB-T gesperrt → zurück auf DVB-S
        w.norm.setCurrentIndex(0)
        w.symbolrate.setCurrentIndex(w.symbolrate.findData(1_000_000))
        assert w.start.isEnabled()
        assert w.rx_start.isEnabled() == (rechner != "pi4")
        w.symbolrate.setCurrentIndex(w.symbolrate.findData(2_000_000))
        assert w.symbolrate.currentData() == (2_000_000 if rechner != "pi4" else 1_000_000)
        w.empfang_gestartet()
        assert not w.rx_start.isEnabled()
        w.empfang_beendet()
        app.processEvents()
    finally:
        leistung.profil.cache_clear()
