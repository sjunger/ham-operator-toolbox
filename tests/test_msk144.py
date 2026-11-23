"""MSK144: Original-WSJT-X-Code (libmskc) – Kodierung, Dauersignal, kurzer Ping, Kette der App."""

import threading

import numpy as np
import pytest

from hamtoolbox.modi import ablauf
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import msk144

pytestmark = pytest.mark.skipif(not msk144.verfuegbar(), reason="libmskc nicht gebaut")


def test_eigenschaften():
    assert ba.bekannt("MSK144") and ba.bekannt("MSK144-30")
    assert ba.periode("MSK144") == 15 and ba.periode("MSK144-30") == 30
    assert ba.dauer("MSK144") == pytest.approx(13.968) and ba.startversatz("MSK144") == 0.5


def test_kodierung_und_kurznachricht():
    t, norm = msk144.kodieren("cq do6sjr jo31")
    assert norm == "CQ DO6SJR JO31" and len(t) == 144 and set(np.unique(t)) == {0, 1}
    t, norm = msk144.kodieren("<DL1ABC DO6SJR> RRR")
    assert len(t) == 40 and norm.startswith("<DL1ABC DO6SJR>")


def test_crc13_wie_boost():
    """Referenzwerte aus boost::augmented_crc<13, 0x15D7> (Bitweise nachgerechnet)."""
    def ref(daten: bytes) -> int:
        reg = 0
        for byte in daten:
            for b in range(7, -1, -1):
                oben = reg >> 12 & 1
                reg = ((reg << 1) | (byte >> b & 1)) & 0x1FFF
                if oben:
                    reg ^= 0x15D7
        return reg
    lib = msk144.bibliothek()
    for daten in (b"\x00\x00", b"\x12\x34\x56\x78\x9a\x00\x00", bytes(range(12))):
        assert lib.crc13(daten, len(daten)) & 0x1FFF == ref(daten)


def _periode(text, snr_db, seed=1):
    rng = np.random.default_rng(seed)
    a = np.zeros(15 * 12_000)
    s = msk144.audio(text, msk144.dauer("MSK144"), 1000.0)
    a[6000:6000 + len(s)] = s
    return a + rng.standard_normal(len(a)) * np.sqrt(0.5 / 10 ** (snr_db / 10) * 6000 / 2500)


def test_dauersignal():
    r = msk144.dekodiere(_periode("CQ DO6SJR JO31", -5), 1000.0, 100, "DO6SJR")
    assert [d.text for d in r] == ["CQ DO6SJR JO31"] and abs(r[0].freq_hz - 1000) < 10


def test_ping_und_kein_falschtreffer():
    rng = np.random.default_rng(2)
    a = rng.standard_normal(15 * 12_000) * 0.3
    assert msk144.dekodiere(a, 1000.0, 100, "DO6SJR") == []
    s = msk144.audio("DL1ABC DO6SJR JO31", 0.15, 1000.0)      # 150 ms Meteor-Ping
    a[60_000:60_000 + len(s)] += 3 * s
    r = msk144.dekodiere(a, 1000.0, 100, "DO6SJR")
    assert [d.text for d in r] == ["DL1ABC DO6SJR JO31"] and 4.5 < r[0].dt < 5.6


def test_ablauf_kette():
    rng = np.random.default_rng(3)
    z = np.zeros(15 * 12_000, np.complex128)
    ph = msk144.phase(msk144.toene("CQ DO6SJR JO31"), msk144.dauer("MSK144"), 1000.0)
    z[6000:6000 + len(ph)] = np.exp(1j * ph)
    z += (rng.standard_normal(len(z)) + 1j * rng.standard_normal(len(z))) * np.sqrt(10 ** 0.3 * 6000 / 2500 / 2)
    erg, fertig = [], threading.Event()
    dek = ablauf.Dekodierer(lambda e: (erg.append(e), fertig.set()), eigen="DO6SJR")
    dek.f_rx = 1000.0
    s = ablauf.SlotSammler("MSK144", dek.slot_fertig)
    z = z.astype(np.complex64)
    for i in range(0, len(z), 3000):
        s.fuettern(1_800_000_000.0 + i / 12_000, z[i:i + 3000])
    s.fuettern(1_800_000_015.0, np.zeros(10, np.complex64))     # Slot abschließen
    assert fertig.wait(30)
    assert [d.text for d in erg[0].dekodierungen] == ["CQ DO6SJR JO31"]
