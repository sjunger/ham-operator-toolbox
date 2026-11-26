"""Phase 3: Sendesignal, Zeitplan, QSO-Ablauf, Logeintrag."""

import threading
import time

import numpy as np
import pytest

from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.datei import DateiSenke, lade_iq
from hamtoolbox.modi import sender
from hamtoolbox.modi.ftx import RATE, Dekodierung, FtxDecoder
from hamtoolbox.modi.qso import QsoAblauf


def dek(text, snr=-10, f=1200.0):
    w = text.split()
    return Dekodierung(snr, 0.3, f, "BP", 0, 10.0, w[1] if len(w) > 1 else "", w[0], "", "Standard", text)


def test_wellenform_dekodierbar():
    a = sender.Auftrag("CQ DO6SJR JO31", "FT8", 2_320_065_000, 1500.0, 0.0, versatz_hz=0.0)
    wf = sender.Wellenform(a, 48_000.0, 0.0)
    y = wf.abschnitt(-24_000, int(15 * 48_000))  # 0,5 s Vorlauf
    from scipy import signal
    z = signal.resample_poly(y, 1, 4)   # 48 k → 12 k
    t = np.arange(len(z)) / RATE
    audio = np.real(z * np.exp(2j * np.pi * 1500 * t))
    res = FtxDecoder().dekodiere(audio, "FT8")
    assert [d.text for d in res] == ["CQ DO6SJR JO31"]
    assert abs(res[0].dt) < 0.2 and abs(res[0].freq_hz - 1500) < 3


def test_wellenform_testgenerator_drift_und_snr():
    a = sender.Auftrag("CQ DO6SJR JO31", "FT8", 2_320_065_000, 1000.0, 0.0, drift_hz_s=2.0, snr_db=-15)
    y = sender.Wellenform(a, 12_000.0, 1000.0).abschnitt(0, 12_000 * 13)
    assert np.max(np.abs(y)) <= 1.0001


def test_zeitplan():
    assert sender.naechster_sendeslot(1_800_000_001.0, "FT8", True) == 1_800_000_030.0
    assert sender.naechster_sendeslot(1_800_000_001.0, "FT8", False) == 1_800_000_015.0
    assert sender.naechster_sendeslot(1_800_000_014.5, "FT8", False) == 1_800_000_045.0  # zu knapp
    assert sender.spaetester_einstieg(1_800_000_001.5, "FT8", True) == 1_800_000_000.0
    assert sender.spaetester_einstieg(1_800_000_003.0, "FT8", True) is None


def test_aussendung_auf_datei_senke_zeitgenau(tmp_path):
    jetzt = time.time()
    slot = sender.naechster_sendeslot(jetzt, "FT4", (int(jetzt // 7.5) + 1) % 2 == 0)
    a = sender.Auftrag("CQ DO6SJR JO31", "FT4", 2_320_075_000, 1000.0, slot)
    fertig = threading.Event()
    aus = sender.Aussendung(DateiSenke(f"datei:{tmp_path / 'tx'}"), "senke", a, beim_ende=lambda _: fertig.set())
    aus.starte()
    assert fertig.wait(25)
    assert not aus.fehler
    y, rate, f = lade_iq(tmp_path / "tx.sigmf-meta")
    assert rate == 48_000 and f == pytest.approx(2_320_076_000)
    # Datei enthält Vorlauf-Nullen bis Sendebeginn, dann das Signal
    beginn = np.argmax(np.abs(y) > 0.1)
    assert 0.5 * 48_000 < beginn < 1.5 * 48_000


def test_aussendung_ausserhalb_gesperrt(tmp_path):
    a = sender.Auftrag("CQ DO6SJR JO31", "FT8", 2_500_000_000, 1500.0, 0.0)
    with pytest.raises(sicherheit.SendeSperre):
        sender.Aussendung(DateiSenke(f"datei:{tmp_path / 'x'}"), "hackrf", a)
    # Direkt an der Bandkante: der Durchlassbereich des HackRF (±875 kHz) passt nicht mehr ins Band
    a = sender.Auftrag("CQ DO6SJR JO31", "FT8", 2_320_000_500, 500.0, 0.0)
    with pytest.raises(sicherheit.SendeSperre):
        sender.Aussendung(DateiSenke(f"datei:{tmp_path / 'y'}"), "hackrf", a)


@pytest.mark.parametrize("modus,dial", [("FT8", 2_320_065_000), ("JTTY", 2_320_090_000), ("FT8", 2_449_900_000),
                                        ("FT8", 5_760_065_000), ("Q65-60D", 5_849_000_000)])
def test_sendemitte_durchlass_im_band(tmp_path, modus, dial):
    """Der ganze Durchlassbereich des HackRF (Filter 1,75 MHz) liegt im Band, das Signal innerhalb."""
    a = sender.Auftrag("CQ DO6SJR JO31", modus, dial, 1500.0, 0.0)
    aus = sender.Aussendung(DateiSenke(f"datei:{tmp_path / 'z'}"), "hackrf", a)
    halb = sender.DURCHLASS_HZ["hackrf"] / 2
    band = next((v, b) for v, b, _ in sicherheit.baender_der_region() if v <= dial <= b)
    assert band[0] <= aus.mitte_hz - halb and aus.mitte_hz + halb <= band[1]
    assert aus.mitte_hz - halb < a.signal_hz < a.signal_hz + a.bandbreite_hz < aus.mitte_hz + halb
    assert abs(aus.mitte_hz - a.signal_hz) <= 875_000
    if dial == 5_760_065_000:   # mitten im Band: bevorzugte Lage 100 kHz über dem Signal
        assert aus.mitte_hz == pytest.approx(a.signal_hz + 100_000)


def test_esp32c5_an_der_bandkante_gesperrt(tmp_path):
    """Die DAC-Abbilder des C5 (±500 kHz) fielen bei 2320,065 MHz unter die Bandkante."""
    a = sender.Auftrag("CQ DO6SJR JO31", "FT8", 2_320_065_000, 1500.0, 0.0)
    with pytest.raises(sicherheit.SendeSperre):
        sender.Aussendung(DateiSenke(f"datei:{tmp_path / 'c'}"), "esp32c5", a)


def test_auto_seq_ich_rufe_cq():
    q = QsoAblauf("DO6SJR", "JO31jf")
    q.cq()
    assert q.aktueller_text == "CQ DO6SJR JO31"
    assert q.auf_dekodierungen([dek("DO6SJR DL1ABC JO62", -14)], 0, 2.32e9)
    assert q.qso.dx == "DL1ABC" and q.tx == 1 and q.aktueller_text == "DL1ABC DO6SJR -14"
    q.nach_aussendung()
    assert q.auf_dekodierungen([dek("DO6SJR DL1ABC R-07")], 30, 2.32e9)
    assert q.tx == 3 and q.aktueller_text == "DL1ABC DO6SJR RR73" and q.qso.rst_empfangen == "-07"
    q.nach_aussendung()
    assert q.fertig and q.qso.dx_locator == "JO62" and q.qso.rst_gesendet == "-14"


def test_auto_seq_ich_antworte():
    q = QsoAblauf("DO6SJR", "JO31jf")
    q.anrufen(dek("CQ DL1ABC JO62", -9), 0, 2.32e9)
    assert q.aktueller_text == "DL1ABC DO6SJR JO31"
    q.nach_aussendung()
    assert not q.auf_dekodierungen([dek("DO6SJR DK2XYZ -05")], 15, 2.32e9)  # Fremder stört nicht
    assert q.auf_dekodierungen([dek("DO6SJR DL1ABC -11")], 15, 2.32e9)
    assert q.tx == 2 and q.aktueller_text == "DL1ABC DO6SJR R-09"
    q.nach_aussendung()
    assert q.auf_dekodierungen([dek("DO6SJR DL1ABC RR73")], 45, 2.32e9)
    assert q.tx == 4 and q.aktueller_text == "DL1ABC DO6SJR 73"
    q.senden_an = True
    q.nach_aussendung()
    assert q.fertig and not q.senden_an and q.qso.rst_empfangen == "-11"


def test_watchdog():
    q = QsoAblauf("DO6SJR", "JO31", watchdog_aussendungen=3)
    q.senden_an = True
    for _ in range(3):
        q.nach_aussendung()
    assert not q.senden_an
