"""QO-100: Bakennachführung (BPSK-Bake, Quadrieren), Uplink-Versatz der Bandtabelle, weiche Kanalnachführung."""

import numpy as np
import pytest

from hamtoolbox.dienste import baender
from hamtoolbox.dsp.bake import BakenNachfuehrung, bpsk_bake
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.geraete.basis import IqBlock

RATE = 2_000_000.0
MITTE = 739_840_000.0
BAKE = 739_750_000.0


def _messen(ablage, snr_rausch=0.05, pegel=0.02, sekunden=2.2, stoerer=None):
    m = []
    bn = BakenNachfuehrung(BAKE, m.append, dauer_s=1.0)
    x = bpsk_bake(sekunden, RATE, BAKE - MITTE + ablage) * pegel
    rng = np.random.default_rng(3)
    x = x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * snr_rausch
    if stoerer is not None:
        t = np.arange(len(x)) / RATE
        x = x + 0.01 * np.exp(2j * np.pi * (BAKE - MITTE + stoerer) * t)
    x = x.astype(np.complex64)
    for i in range(0, len(x), 262_144):
        bn.verarbeite(IqBlock(x[i:i + 262_144], i, RATE, MITTE, None))
    return m


@pytest.mark.parametrize("ablage", [0.0, 12_345.6, -18_000.0, 24_000.0, -3.3])
def test_bake_ablage_auf_hertz(ablage):
    m = _messen(ablage, sekunden=3.2)
    assert len(m) == 3 and not m[0].eingerastet and m[1].eingerastet and m[2].eingerastet
    assert abs(m[-1].ablage_hz - ablage) < 1.0 and abs(m[-1].geglaettet_hz - ablage) < 1.0


def test_bake_zu_schwach_nicht_eingerastet():
    for pegel in (0.0005, 0.0):
        m = _messen(5_000.0, pegel=pegel, sekunden=4.2)
        assert m and not any(x.eingerastet for x in m)


def test_bandtabelle_qo100():
    b = {x.schluessel: x for x in baender.lade_text(baender.vorlage_text())}["QO-100|FT8"]
    assert b.abstimm_hz == 739_540_000                       # ZF hinter dem LNB
    assert b.sende_dial_hz(b.dial_hz) == 2_400_040_000       # Uplink
    assert b.bake_hz == 10_489_750_000
    n = baender.lade_text('[[band]]\nname="20 m"\nmodus="FT8"\ndial_mhz=14.074\n')[0]
    assert n.sende_dial_hz(n.dial_hz) == 14_074_000          # ohne Versatz wie Empfang


def test_kanal_weich_nachfuehren():
    """setze_dial_weich verschiebt den Kanal, ohne den Umtaster neu anzulegen (keine Lücke im Audio)."""
    k = Kanal(739_540_000.0)
    t = np.arange(200_000) / RATE
    ton = (np.exp(2j * np.pi * (739_540_000.0 + 7_000 + 1_500 - MITTE) * t)).astype(np.complex64)
    k.verarbeite(IqBlock(ton, 0, RATE, MITTE, 0.0))
    umtaster = k._umtaster
    k.setze_dial_weich(739_540_000.0 + 7_000)                 # LNB-Ablage +7 kHz ausgleichen
    k.verarbeite(IqBlock(ton, 200_000, RATE, MITTE, 0.1))
    assert k._umtaster is umtaster
    y = k.abholen()[-6000:]
    f = np.angle(np.sum(y[1:] * np.conj(y[:-1]))) * 12_000 / (2 * np.pi)
    assert abs(f - 1_500) < 5
