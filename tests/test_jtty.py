"""JTTY (Original-Fortran aus WSJT-X 3.2.0-rc1): Kodierung, Dauerempfang, USB-Demodulation, Oberfläche."""

import time

import numpy as np
import pytest

from hamtoolbox.modi import jtty

pytestmark = pytest.mark.skipif(not jtty.verfuegbar(), reason="libjttyc nicht gebaut (gfortran)")


def mit_rauschen(a, snr_db, laenge_s=8.0, beginn_s=2.0, seed=3):
    rng = np.random.default_rng(seed)
    x = np.zeros(int(laenge_s * 12_000))
    i0 = int(beginn_s * 12_000)
    x[i0:i0 + len(a)] += a * np.sqrt(2) / np.sqrt(np.mean(a ** 2))
    return x + rng.standard_normal(len(x)) * np.sqrt(10 ** (-snr_db / 10) * (6000 / 2500))


def empfangen(x, f0=1500.0):
    erg = []
    e = jtty.JttyEmpfaenger(erg.append, f0=f0)
    for i in range(0, len(x), 1200):
        e.zufuehren(x[i:i + 1200], 1_800_000_000 + i / 12_000)
        time.sleep(0.003)
    ende = time.time() + 5
    while time.time() < ende and not any(m.fertig for m in erg):
        time.sleep(0.1)
    e.beenden()
    return erg


def test_kodieren_normalisiert_und_rahmen():
    t, norm = jtty.kodieren("cq do6sjr cq")
    assert norm == "CQ DO6SJR CQ" and len(t) == 59 and set(t) <= {0, 1, 2, 3}
    t, norm = jtty.kodieren("599 JO31 TU 73 HELLO")
    assert len(t) % 59 == 0 and len(t) > 59
    t, norm = jtty.kodieren("X" * 200)          # auf 80 Zeichen gekürzt → 16 TEXT5-Rahmen
    assert len(norm) == 80 and len(t) == 16 * 59
    assert not np.isnan(jtty.audio(t)).any()
    with pytest.raises(ValueError):
        jtty.kodieren("   ")


@pytest.mark.parametrize("snr", [-5, -12])
def test_dauerempfang(snr):
    a = jtty.audio(jtty.kodieren("CQ DO6SJR CQ")[0], 1200.0)
    erg = empfangen(mit_rauschen(a, snr), f0=1200.0)
    fertig = [m for m in erg if m.fertig]
    assert fertig and fertig[-1].text == "CQ DO6SJR CQ" and abs(fertig[-1].freq_hz - 1200) < 5


def test_mehrere_rahmen():
    t, norm = jtty.kodieren("DL1ABC 599 JO31 TU")
    erg = empfangen(mit_rauschen(jtty.audio(t, 1000.0), -5, laenge_s=14.0), f0=1000.0)
    assert any(m.fertig and m.text == norm for m in erg)
    # Fortschreibung: Zwischenstände tragen dieselbe Kennung
    assert len({m.kennung for m in erg}) == 1


def test_phase12_ergibt_dekodierbares_signal():
    ph = jtty.phase12("CQ DO6SJR CQ")
    t = np.arange(len(ph)) / 12_000
    a = np.cos(ph + 2 * np.pi * 1500 * t)
    assert any(m.fertig and m.text == "CQ DO6SJR CQ" for m in empfangen(mit_rauschen(a, -5), f0=1500.0))


def test_usb_demodulator_trennt_seitenbaender():
    from hamtoolbox.dsp.kanal import UsbDemodulator
    n = np.arange(24_000)
    oben = np.exp(2j * np.pi * 1000 * n / 12_000)
    unten = np.exp(-2j * np.pi * 1000 * n / 12_000)
    d = UsbDemodulator()
    a = np.concatenate([d(oben[i:i + 1000]) for i in range(0, len(n), 1000)])
    b = UsbDemodulator()(unten)
    assert np.std(a[2000:]) > 0.6 and np.std(b[2000:]) < 0.02


def test_vorlagen():
    assert jtty.vorlage_fuellen("%H TU CQ %M CQ", "do6sjr", "dl1abc", "599 001") == "DL1ABC TU CQ DO6SJR CQ"
    assert jtty.vorlage_fuellen("TU NOW %Q %E", "DO6SJR", "DL1ABC", "599 002", "DK2XYZ") == "TU NOW DK2XYZ 599 002"
