"""JT65 und JT4: Original-WSJT-X-Code (libjtc) – Kodierung, Dekodierschwelle, keine Falschdekodierungen."""

import numpy as np
import pytest

from hamtoolbox.dienste import adif
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import jt65

pytestmark = pytest.mark.skipif(not jt65.verfuegbar(), reason="libjtc nicht gebaut")


def _minute(text, modus, f0, snr_db, seed=1):
    rng = np.random.default_rng(seed)
    a = np.zeros(60 * 12_000)
    s = jt65.audio(text, modus, f0)
    a[12_000:12_000 + len(s)] = s                        # Beginn 1 s nach der Minute
    rausch = np.sqrt(0.5 / 10 ** (snr_db / 10) * 6000 / 2500)
    return a + rng.standard_normal(len(a)) * rausch


def test_namen_und_eigenschaften():
    m = jt65.modus_aus_name("jt65b")
    assert m.name == "JT65B" and m.symbole == 126 and m.tonabstand == pytest.approx(2 * 11025 / 4096)
    assert jt65.modus_aus_name("JT4-G").faktor == 72
    with pytest.raises(ValueError):
        jt65.modus_aus_name("JT65D")
    assert ba.bekannt("JT4F") and ba.periode("JT65C") == 60 and ba.startversatz("JT4A") == 1.0
    assert 46 < ba.dauer("JT65A") < 47 and 47 < ba.dauer("JT4A") < 47.2


def test_kodierung():
    t, norm = jt65.kodieren("cq do6sjr jo31", jt65.modus_aus_name("JT65A"))
    assert norm == "CQ DO6SJR JO31" and len(t) == 126 and (t == 0).sum() == 63 and t.max() <= 65
    t, _ = jt65.kodieren("CQ DO6SJR JO31", jt65.modus_aus_name("JT4F"))
    assert len(t) == 206 and set(np.unique(t)) <= {0, 1, 2, 3}


@pytest.mark.parametrize("name,snr", [("JT65A", -24), ("JT65B", -24), ("JT65C", -22), ("JT4A", -22), ("JT4F", -20)])
def test_dekodierschwelle(name, snr):
    m = jt65.modus_aus_name(name)
    res = jt65.dekodiere(_minute("DL1ABC DO6SJR JO31", m, 1200.0, snr), m, f_rx=1200, toleranz=200)
    assert [d.text for d in res] == ["DL1ABC DO6SJR JO31"]
    d = res[0]
    assert abs(d.dt) < 0.2 and abs(d.freq_hz - 1200) <= 3 * m.tonabstand
    assert d.sender == "DO6SJR" and d.gerufen == "DL1ABC" and d.locator == "JO31"


@pytest.mark.parametrize("name", ["JT65B", "JT4F"])
def test_kein_falschtreffer_im_rauschen(name):
    m = jt65.modus_aus_name(name)
    rng = np.random.default_rng(3)
    for _ in range(3):
        assert jt65.dekodiere(rng.standard_normal(60 * 12_000), m, f_rx=1200, toleranz=500,
                              eigen="DO6SJR", gegen="DL1ABC", gegen_loc="JO62") == []


def test_sendephase_entspricht_audio():
    m = jt65.modus_aus_name("JT4F")
    ph = ba.phase12("CQ DO6SJR JO31", "JT4F")
    assert len(ph) == int(round(m.dauer * 12_000))
    f = np.diff(ph) * 12_000 / (2 * np.pi)
    assert set(np.round(np.unique(f) / m.tonabstand).astype(int)) <= {0, 1, 2, 3}


def test_adif_modus():
    assert adif._adif_modus("JT65B") == ("JT65", "JT65B")
    assert adif._adif_modus("JT4F") == ("JT4", "JT4F")
    assert adif._adif_modus("Q65-30B") == ("MFSK", "Q65")
    assert adif._adif_modus("FT8") == ("FT8", "")


@pytest.mark.parametrize("name", ["JT4F", "JT65C"])
def test_ablauf_ueber_sammler_und_dekodierer(name):
    """Komplexes Basisband (Dial bei 0 Hz) durch die Kette der App: SlotSammler → Dekodierer."""
    import threading

    from hamtoolbox.modi import ablauf
    m = jt65.modus_aus_name(name)
    rng = np.random.default_rng(5)
    z = np.zeros(60 * 12_000, np.complex128)
    ph = jt65.phase(jt65.toene("CQ DO6SJR JO31", m), m, 1500.0)
    z[12_000:12_000 + len(ph)] = np.exp(1j * ph)
    z += (rng.standard_normal(len(z)) + 1j * rng.standard_normal(len(z))) * np.sqrt(10 ** 1.5 * 6000 / 2500 / 2)
    ergebnisse, fertig = [], threading.Event()
    dek = ablauf.Dekodierer(lambda e: (ergebnisse.append(e), fertig.set()))
    dek.f_rx = 1500.0
    sammler = ablauf.SlotSammler(name, dek.slot_fertig)
    t0 = 1_800_000_000.0   # volle Minute
    z = z.astype(np.complex64)
    for i in range(0, len(z), 4000):
        sammler.fuettern(t0 + i / 12_000, z[i:i + 4000])
    assert fertig.wait(60)
    d = ergebnisse[0].dekodierungen
    assert [x.text for x in d] == ["CQ DO6SJR JO31"] and abs(d[0].freq_hz - 1500) <= 3 * m.tonabstand


def test_frequenz_stabil_ueber_mehrere_minuten():
    """Regression (Live-Test 23.11.): der VHF-Pfad des Decoders meldet auch Kandidaten ohne Dekodierung
    (ft = 0) mit dem Text eines früheren Kandidaten – die gemeldete Frequenz wanderte von Minute zu Minute."""
    m = jt65.modus_aus_name("JT65B")
    for k in range(4):
        r = jt65.dekodiere(_minute("CQ DO6SJR JO31", m, 1500.0, -15, seed=10 + k), m, f_rx=1500, toleranz=1000)
        assert [(d.text, abs(d.freq_hz - 1500) <= 3 * m.tonabstand) for d in r] == [("CQ DO6SJR JO31", True)]


def test_starkes_signal_mit_luecke_am_ende():
    """Regression (Live-Test 23.11.): starkes Signal, kaum Rauschen, die letzten 11 s ohne Daten (früh
    dekodiert) – ohne Auffüllen fand der WSJT-X-Code nichts."""
    from hamtoolbox.modi import ablauf
    m = jt65.modus_aus_name("JT65B")
    rng = np.random.default_rng(1)
    z = np.zeros(60 * 12_000, np.complex128)
    ph = jt65.phase(jt65.toene("CQ DO6SJR JO31", m), m, 1476.0)
    z[12_000:12_000 + len(ph)] = 0.02 * np.exp(1j * ph)
    z[:int(48.6 * 12_000)] += (rng.standard_normal(int(48.6 * 12_000)) * (1 + 1j)) * 0.0002
    a = ablauf.entzerren(z.astype(np.complex64), 0.0, 24.0)
    r = jt65.dekodiere(a, m, 200, 3000, 1500, 1000)
    assert [d.text for d in r] == ["CQ DO6SJR JO31"] and abs(r[0].freq_hz - 1476) <= 6
