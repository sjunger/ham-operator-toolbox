"""FT8/FT4: libftx-Anbindung, Encoder, Slot-Sammler und Driftsuche."""

import threading
import wave
from pathlib import Path

import numpy as np
import pytest

from hamtoolbox.modi import ablauf
from hamtoolbox.modi.ftx import RATE, FtxDecoder, gfsk_phase, toene

DATEN = Path(__file__).resolve().parent.parent / "native" / "libftx" / "tests" / "data"


def signal(text, modus="FT8", ton0=1500.0, drift=0.0, snr_db=None, start=0.5, seed=1):
    """Komplexes Basisband eines Slots (12 kS/s), optional mit linearer Drift und Rauschen (S/N in 2500 Hz)."""
    periode = 15.0 if modus == "FT8" else 7.5
    n = int(periode * RATE)
    ph = gfsk_phase(toene(text, modus), modus, ton0, RATE)
    z = np.zeros(n, np.complex128)
    i0 = int(start * RATE)
    t = np.arange(len(ph)) / RATE
    mitte = len(ph) / RATE / 2
    z[i0:i0 + len(ph)] = np.exp(1j * (ph + np.pi * drift * (t - mitte) ** 2))
    if snr_db is not None:
        rng = np.random.default_rng(seed)
        # Rauschleistung so, dass S/N (2500 Hz) stimmt: Rauschdichte über 6 kHz komplex
        p_rausch = 10 ** (-snr_db / 10) * (RATE / 2500)
        z += np.sqrt(p_rausch / 2) * (rng.standard_normal(n) + 1j * rng.standard_normal(n))
    return z.astype(np.complex64)


def test_referenzaufnahme():
    with wave.open(str(DATEN / "15m_092800.wav")) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768.0
    res = FtxDecoder().dekodiere(x, "FT8", f_max=4000)
    assert any(d.text == "CS8ABF EA4D IN80" for d in res)
    d = res[0]
    assert d.sender == "EA4D" and d.locator == "IN80"


@pytest.mark.parametrize("modus", ["FT8", "FT4"])
def test_encoder_decoder_rundlauf(modus):
    z = signal("CQ DO6SJR JO31", modus, snr_db=-10)
    res = FtxDecoder().dekodiere(np.real(z), modus)
    assert [d.text for d in res] == ["CQ DO6SJR JO31"]
    assert abs(res[0].freq_hz - 1500) < 3


def test_unkodierbare_nachricht():
    with pytest.raises(ValueError):
        toene("DAS IST VIEL ZU LANG FUER FT8 UND KEIN STANDARD")


def _ablauf(z, driftsuche):
    ergebnisse = []
    fertig = threading.Event()
    dek = ablauf.Dekodierer(lambda e: (ergebnisse.append(e), fertig.set()), driftsuche=driftsuche)
    sammler = ablauf.SlotSammler("FT8", dek.slot_fertig)
    t0 = 1_800_000_000.0  # Slotbeginn (durch 15 teilbar)
    for i in range(0, len(z), 1000):  # in Stücken wie aus dem Kanal
        sammler.fuettern(t0 + i / RATE, z[i:i + 1000])
    assert fertig.wait(30)
    return ergebnisse[0]


def test_slotsammler_und_drift():
    z = signal("CQ DO6SJR JO31", drift=6.0, snr_db=-12)
    ohne = _ablauf(z, driftsuche=False)
    mit = _ablauf(z, driftsuche=True)
    assert not ohne.dekodierungen, "6 Hz/s Drift sollte ohne Ausgleich nicht dekodieren"
    assert [d.text for d in mit.dekodierungen] == ["CQ DO6SJR JO31"]
    assert abs(mit.dekodierungen[0].drift_hz_s - 6.0) <= 2.5
    assert mit.fuellung > 0.99


def test_slotsammler_zeitrichtig():
    slots = []
    s = ablauf.SlotSammler("FT8", slots.append)
    t0 = 1_800_000_000.0 + 3.0  # 3 s nach Slotbeginn anfangen
    y = np.ones(int(13 * RATE), np.complex64)
    s.fuettern(t0, y)
    assert len(slots) == 1
    assert slots[0].beginn == 1_800_000_000.0
    assert slots[0].daten[: 3 * RATE].sum() == 0 and slots[0].daten[3 * RATE + 10] == 1
