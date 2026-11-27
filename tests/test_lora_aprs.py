"""LoRa APRS: Nutzlast, Sendeweg über die Wellenform der App, Empfang im Breitkanal, Arbeitsplatz."""

import numpy as np
import pytest
from scipy import signal

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import packet
from hamtoolbox.modi.packet import ax25, lora

R = ax25.ui_rahmen("DO6SJR-7", "APLRT1", "WIDE1-1", "!5113.00N/00648.00E-HAM Operator Toolbox LoRa Test")


def test_nutzlast():
    n = lora.nutzlast(R)
    assert n == b"<\xff\x01DO6SJR-7>APLRT1,WIDE1-1:!5113.00N/00648.00E-HAM Operator Toolbox LoRa Test"
    assert lora.rahmen_aus(n).text() == R.text()
    assert lora.rahmen_aus(b"ohne Vorspann") is None
    assert lora.rahmen_aus(b"<\xff\x01KEIN RAHMEN") is None


def test_eigenschaften_und_bandplan():
    from hamtoolbox.dienste.baender import Band
    from hamtoolbox.modi import sender
    assert packet.ist_lora("PACKET-LORA") and ba.ist_packet("PACKET-LORA")
    assert ba.bandbreite("PACKET-LORA") == 125_000 and ba.belegt("PACKET-LORA") == (-62_500, 62_500)
    assert sender.sendebewertung(Band("70 cm", "PACKET-LORA", 433_775_000), "E") == (True, "")
    assert not sender.sendebewertung(Band("70 cm", "PACKET-LORA", 433_550_000), "A")[0]     # FM/DV-Simplex


@pytest.mark.parametrize("snr_db", [None, -10.0])
def test_sendeweg_und_empfang(snr_db):
    from hamtoolbox.modi.sender import Auftrag, Wellenform
    text = packet.vorbereiten([R], "PACKET-LORA")
    w = Wellenform(Auftrag(text, "PACKET-LORA", 433_775_000, 0.0, 0.0), 2_000_000, -100_000.0)
    assert w.dauer == pytest.approx(packet.dauer_s([R], "PACKET-LORA"), abs=0.01)
    z = w.abschnitt(-100_000, w.n + 200_000).astype(np.complex128)
    z *= np.exp(2j * np.pi * 100_000 * (np.arange(len(z)) - 100_000) / 2_000_000)      # Kanalmitte auf 0 Hz
    y = signal.resample_poly(z, 1, 8)
    if snr_db is not None:
        rng = np.random.default_rng(2)
        p = np.mean(np.abs(y) ** 2) * 10 ** (-snr_db / 10)
        y = y + np.sqrt(p / 2) * (rng.normal(size=len(y)) + 1j * rng.normal(size=len(y)))
    got = []
    e = lora.LoraAprsEmpfaenger(got.append)
    for i in range(0, len(y), 30_000):
        e.zufuehren(y[i:i + 30_000].astype(np.complex64))
    assert [g.text() for g in got] == [R.text()]


def test_arbeitsplatz(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    from hamtoolbox.ui.kopfleiste import eintraege
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    e.sitzung.band = "70 cm|PACKET-LORA"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f.kopf.aktuelles_band.modus == "PACKET-LORA" and f._ap_name == "packet"
        assert "70 cm  LoRa (exp.)" in eintraege(f.kopf.band)
        f._dekodierung_einrichten()
        assert isinstance(f._breit_empf, lora.LoraAprsEmpfaenger) and f._breit.verarbeite in f.empfang.beobachter
        f._breit_empf._melden(R)                                    # wie ein empfangener Rahmen
        assert f.packet.liste.rowCount() == 1
    finally:
        f.close()
