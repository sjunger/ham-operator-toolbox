"""DVB-S2 (EN 302 307-1): BCH, LDPC (alle Raten), BB-Rahmen, PL-Rahmen, Nutzrate."""

import numpy as np
import pytest

from hamtoolbox.modi.datv import dvbs2 as s2


def _rest(c, g):
    reg = np.zeros(len(g) - 1, bool)
    gh = g[::-1].astype(bool)
    for b in c.astype(bool):
        top = reg[0]
        reg[:-1] = reg[1:]
        reg[-1] = b
        if top:
            reg ^= gh[1:]
    return reg


@pytest.mark.parametrize("kurz,t,grad", [(True, 12, 168), (False, 12, 192), (False, 10, 160), (False, 8, 128)])
def test_bch(kurz, t, grad):
    g = s2.bch_generator(kurz, t)
    assert len(g) - 1 == grad and g[0] == 1 and g[-1] == 1
    c = s2.bch_kodieren(np.random.default_rng(1).integers(0, 2, 3000).astype(np.uint8), kurz, t)
    assert not _rest(c, g).any()


@pytest.mark.parametrize("rate,kurz", [(r, False) for r in s2.NORMAL] + [(r, True) for r in s2.KURZ])
def test_ldpc_alle_raten(rate, kurz):
    k = (s2.KURZ if kurz else s2.NORMAL)[rate][1]
    w = s2.ldpc_kodieren(np.random.default_rng(2).integers(0, 2, k).astype(np.uint8), rate, kurz)
    assert len(w) == (16200 if kurz else 64800) and s2.ldpc_pruefen(w, rate, kurz)
    w[17] ^= 1
    assert not s2.ldpc_pruefen(w, rate, kurz)


def test_ldpc_tabelle_wie_norm():
    """Erste Zeile Anhang C, Kurzrahmen Rate 1/2 (EN 302 307-1)."""
    assert s2._ldpc_tabellen()["1_2S"][0] == [20, 712, 2386, 6354, 4061, 1062, 5045, 5158]


@pytest.mark.parametrize("mod,rate,kurz,piloten", [("QPSK", "1/2", True, True), ("8PSK", "3/5", True, False),
                                                   ("8PSK", "2/3", False, True), ("QPSK", "9/10", False, False)])
def test_plrahmen(mod, rate, kurz, piloten):
    par = s2.Dvbs2Parameter(333_000, mod, rate, kurz, piloten)
    m = s2.Dvbs2Modulator(par)
    rng = np.random.default_rng(3)
    pk = [bytes([0x47]) + bytes(rng.integers(0, 256, 187, dtype=np.uint8)) for _ in range(120)]
    s = m.symbole(pk)
    n = par.symbole_je_rahmen
    assert len(s) % n == 0 and len(s) // n == 120 * 1504 // (par.kbch - 80)
    # jeder Rahmen beginnt mit demselben PL-Kopf (SOF + PLS), Betrag 1
    kopf = s[:90]
    assert np.allclose(s[n:n + 90], kopf) and np.allclose(np.abs(s), 1)
    # SOF in π/2-BPSK
    sof = np.array([s2.BPSK[i & 1][b] for i, b in enumerate(s2.SOF)])
    assert np.allclose(kopf[:26], sof)


def test_bbheader_und_crc():
    par = s2.Dvbs2Parameter(333_000, "QPSK", "1/2", True, True)
    m = s2.Dvbs2Modulator(par)
    pk = [bytes([0x47]) + bytes(range(187))] * 40
    m._pakete_anfuegen(pk)
    bb = m._bbframe() ^ s2._prbs(par.kbch)
    kopf = np.packbits(bb[:80])
    assert kopf[0] == 0xF0 and (int(kopf[4]) << 8 | int(kopf[5])) == par.kbch - 80 and kopf[6] == 0x47
    assert s2._crc8(kopf[:9]) == kopf[9]
    assert s2._crc8(np.array([0x31, 0x32, 0x33], np.uint8)) == s2._crc8(np.frombuffer(b"123", np.uint8))
    assert abs(par.nutzrate - 276_585) < 2


@pytest.mark.parametrize("mod,rate,kurz", [("QPSK", "1/2", True), ("8PSK", "2/3", False)])
def test_empfang_mit_kanalstoerungen(mod, rate, kurz):
    """Modulator → Trägerablage, Phase, Taktunterschied, Rauschen → Prüfempfänger (LDPC): Pakete fehlerfrei."""
    from scipy import signal

    from hamtoolbox.modi.datv import dvbs2_empfang
    from hamtoolbox.modi.datv.sender import DatvQuelle
    par = s2.Dvbs2Parameter(333_000, mod, rate, kurz, True)
    rng = np.random.default_rng(7)
    pk = [bytes([0x47]) + bytes(rng.integers(0, 256, 187, dtype=np.uint8)) for _ in range(600 if kurz else 1200)]
    q = DatvQuelle(par, -500_000, pakete=pk)
    teile = []
    while (b := q(65_536)) is not None:
        teile.append(b)
    x = np.concatenate(teile)
    x = x * np.exp(1j * (2 * np.pi * 1234 * np.arange(len(x)) / q.rate + 0.7))
    x = signal.resample(x, int(len(x) * 2e6 / q.rate))
    x = x + (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * 0.04
    r = dvbs2_empfang.empfangen(x, 2e6, -500_000, par, max_rahmen=12)
    assert r is not None and r.rahmen_ok == r.rahmen >= 8
    assert r.pakete and all(p in set(pk) for p in r.pakete) and abs(r.traeger_hz - 1234) < 2


def test_ldpc_korrigiert_fehler():
    from hamtoolbox.modi.datv import dvbs2_empfang
    k = s2.KURZ["1/2"][1]
    w = s2.ldpc_kodieren(np.random.default_rng(8).integers(0, 2, k).astype(np.uint8), "1/2", True)
    llr = np.where(w == 0, 4.0, -4.0)
    falsch = np.random.default_rng(9).choice(len(w), 300, replace=False)
    llr[falsch] *= -0.5                                  # 300 falsche, unsichere Bits
    hart, gut = dvbs2_empfang.ldpc_dekodieren(llr, "1/2", True)
    assert gut and np.array_equal(hart, w)
