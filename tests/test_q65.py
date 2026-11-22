"""Q65: Kodierung, Modulation, Dekodierung, Drift, Senden, Bandtabelle."""

import threading

import numpy as np
import pytest

from hamtoolbox.dienste import baender
from hamtoolbox.modi import ablauf, q65
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.ftx import RATE


def q65_signal(text, name, ton0=1000.0, snr_db=None, drift=0.0, seed=2, komplex=False):
    m = q65.modus_aus_name(name)
    n = int(m.periode * RATE)
    ph = q65.phase(q65.toene(text), m, ton0)
    t = np.arange(len(ph)) / RATE
    ph = ph + np.pi * drift * (t - m.dauer / 2) ** 2
    z = np.zeros(n, np.complex128)
    i0 = int(m.startversatz * RATE)
    z[i0:i0 + len(ph)] = np.exp(1j * ph)
    if snr_db is not None:
        rng = np.random.default_rng(seed)
        p = 10 ** (-snr_db / 10) * (RATE / 2500)
        z += np.sqrt(p / 2) * (rng.standard_normal(n) + 1j * rng.standard_normal(n))
    return z if komplex else np.real(z)


def test_toene_aufbau():
    t = q65.toene("CQ DO6SJR JO31")
    assert len(t) == 85 and t.min() >= 0 and t.max() <= 64
    assert all(t[i - 1] == 0 for i in q65.SYNC)
    assert all(t[i] >= 1 for i in range(85) if i + 1 not in q65.SYNC)


def test_rr73_wie_wsjtx():
    b = q65.bits77("DL1ABC DO6SJR RR73")
    assert "".join(map(str, b[59:74])) == "111111010010011"


@pytest.mark.parametrize("name", ["Q65-15A", "Q65-30B", "Q65-60D"])
def test_rundlauf(name):
    r = q65.dekodiere(q65_signal("DL1ABC DO6SJR -12", name, 1200.0, snr_db=-16), q65.modus_aus_name(name))
    assert [d.text for d in r] == ["DL1ABC DO6SJR -12"]
    m = q65.modus_aus_name(name)
    assert abs(r[0].freq_hz - 1200) <= m.baud and abs(r[0].dt) < 0.1 and abs(r[0].snr_db + 16) <= 3


def test_schwelle_30a():
    """Gemessen ohne Vorwissen: 15A ≈ −18,5 dB, 30A ≈ −21 dB (50 %); WSJT-X mit AP-Listen ≈ 3 dB besser."""
    m = q65.modus_aus_name("Q65-30A")
    treffer = sum(bool(q65.dekodiere(q65_signal("CQ DO6SJR JO31", "Q65-30A", snr_db=-20, seed=s), m))
                  for s in range(4))
    assert treffer >= 3


def test_ablauf_mit_drift():
    z = q65_signal("CQ DO6SJR JO31", "Q65-30C", snr_db=-12, drift=1.5, komplex=True).astype(np.complex64)
    ergebnisse, fertig = [], threading.Event()
    dek = ablauf.Dekodierer(lambda e: (ergebnisse.append(e), fertig.set()), driftsuche=True)
    sammler = ablauf.SlotSammler("Q65-30C", dek.slot_fertig)
    t0 = 1_800_000_000.0  # durch 30 teilbar
    for i in range(0, len(z), 2000):
        sammler.fuettern(t0 + i / RATE, z[i:i + 2000])
    assert fertig.wait(60)
    assert [d.text for d in ergebnisse[0].dekodierungen] == ["CQ DO6SJR JO31"]


def test_betriebsarten_und_bandtabelle():
    assert ba.periode("Q65-60D") == 60 and ba.startversatz("Q65-60D") == 1.0
    assert ba.bekannt("Q65-30B") and not ba.bekannt("Q65-45A") and not ba.bekannt("PSK31")
    b = {x.schluessel: x for x in baender.lade_text(baender.vorlage_text())}
    assert b["6 cm|Q65-60D"].experimentell
    assert baender.lade_text('[[band]]\nname="x"\nmodus="q6530a"\ndial_mhz=1\n')[0].modus == "Q65-30A"


def test_sender_wellenform_q65():
    from hamtoolbox.modi import sender
    a = sender.Auftrag("CQ DO6SJR JO31", "Q65-15A", 2_320_065_000, 1000.0, 0.0)
    wf = sender.Wellenform(a, 12_000.0, 1000.0)
    y = wf.abschnitt(-6_000, 15 * 12_000)
    r = q65.dekodiere(np.real(y), q65.modus_aus_name("Q65-15A"))
    assert [d.text for d in r] == ["CQ DO6SJR JO31"]
