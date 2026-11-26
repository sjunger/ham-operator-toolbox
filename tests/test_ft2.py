"""FT2 (Decodium): FT4-Tonfolge mit halber Symboldauer, Dekodierung über den FT4-Decoder (gedehntes Audio)."""

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import ftx


def test_eckdaten():
    assert (ba.periode("FT2"), ba.dauer("FT2"), round(ba.bandbreite("FT2")), ba.startversatz("FT2")) == \
        (3.75, 2.52, 167, 0.3)
    t2, t4 = ftx.toene("CQ DO6SJR JO31", "FT2"), ftx.toene("CQ DO6SJR JO31", "FT4")
    assert len(t2) == 105 and list(t2) == list(t4)          # gleiche Tonfolge wie FT4 (Decodium map_ft2_ft4_tones)
    ph = ftx.gfsk_phase(t2, "FT2", 1500.0, 12_000)
    assert len(ph) == 105 * 288                             # 288 Abtastwerte je Symbol (FT4: 576)
    # Tonabstand 41,67 Hz: mittlere Frequenz eines Symbols mit Ton 3 gegen Ton 0
    f = np.diff(ph) * 12_000 / (2 * np.pi)
    sym = [f[i * 288 + 100:i * 288 + 188].mean() for i in range(1, 104)]
    assert abs(max(sym) - min(sym) - 3 * 41.667) < 3


@pytest.mark.parametrize("snr", [0, -10])
def test_rundlauf_mit_rauschen(snr):
    rng = np.random.default_rng(5)
    x = np.sin(ftx.gfsk_phase(ftx.toene("DL1ABC DO6SJR -10", "FT2"), "FT2", 1234.0, 12_000))
    per = np.zeros(int(3.75 * 12_000))
    k0 = int(0.3 * 12_000)
    per[k0:k0 + len(x)] = x[:len(per) - k0]
    n0 = 0.5 / 10 ** (snr / 10) / 2500
    e = ftx.FtxDecoder().dekodiere(per + rng.normal(0, np.sqrt(n0 * 6000), len(per)), "FT2")
    assert [d.text for d in e] == ["DL1ABC DO6SJR -10"]
    assert abs(e[0].freq_hz - 1234) < 3 and abs(e[0].dt) < 0.05 and abs(e[0].snr_db - snr) <= 2


def test_sendeweg_bis_decoder():
    from hamtoolbox.modi import sender
    from hamtoolbox.modi.ablauf import entzerren
    a = sender.Auftrag("CQ DO6SJR JO31", "FT2", 0.0, 1500.0, 0.0, snr_db=-5)
    w = sender.Wellenform(a, 12_000, 1500.0)
    slot = np.zeros(int(3.75 * 12_000), np.complex64)
    k0 = int(0.3 * 12_000)
    slot[k0:k0 + w.n] = w.abschnitt(0, w.n)
    e = ftx.FtxDecoder().dekodiere(entzerren(slot, 0.0, 0.0), "FT2")
    assert [d.text for d in e] == ["CQ DO6SJR JO31"] and abs(e[0].dt) < 0.05


def test_adif_baender_und_auswahl():
    from hamtoolbox.dienste import adif, baender
    assert adif._adif_modus("FT2") == ("MFSK", "FT2")
    ft2 = {b.name: b.dial_hz for b in baender.lade_text(baender.vorlage_text()) if b.modus == "FT2"}
    assert ft2["20 m"] == 14_084_000 and ft2["40 m"] == 7_062_000 and ft2["2 m"] == 144_177_000
    from hamtoolbox.ui.kopfleiste import REIHENFOLGE, familie
    assert familie("FT2") == "FT2" and REIHENFOLGE[:3] == ("FT8", "FT4", "FT2")
