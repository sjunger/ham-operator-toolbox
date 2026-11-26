"""Packet 9600 Bd (G3RUH): Verwürfler, Modem mit Rauschen und Ablage, Sendeweg bei 2 MS/s bis zum Breitkanal."""

import numpy as np
import pytest

from hamtoolbox.modi.packet import ax25, g3ruh

RAHMEN = ax25.ui_rahmen("DO6SJR-7", "APZHOT", "WIDE1-1", "!5113.20N/00648.10E-HAM Operator Toolbox 9600 Bd")


def test_verwuerfler_umkehrbar():
    rng = np.random.default_rng(1)
    d = rng.integers(0, 2, 2000).astype(np.uint8)
    s = g3ruh.verwuerfeln(d)
    e = g3ruh.Entwuerfler()
    zurueck = np.array([e(int(b)) for b in s])
    assert (zurueck[17:] == d[17:]).all()                     # nach 17 Bit eingerastet
    assert abs(s.mean() - 0.5) < 0.05


@pytest.mark.parametrize("snr", [30, 12])
def test_modem_mit_rauschen_und_ablage(snr):
    ph = g3ruh.fm_phase(g3ruh.basisband([RAHMEN.kodieren()], 60))
    rng = np.random.default_rng(snr)
    x = np.exp(1j * (ph + 0.7)) * np.exp(2j * np.pi * 600 * np.arange(len(ph)) / g3ruh.RATE)   # 600 Hz daneben
    x = x + 10 ** (-snr / 20) * (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) / np.sqrt(2)
    gefunden = []
    e = g3ruh.G3ruhEmpfaenger(gefunden.append)
    for i in range(0, len(x), 4800):
        e.zufuehren(x[i:i + 4800])
    assert [r.kodieren() for r in gefunden] == [RAHMEN.kodieren()]


def test_sendeweg_bis_breitkanal():
    from hamtoolbox.dsp.kanal import Kanal
    from hamtoolbox.geraete.basis import IqBlock
    from hamtoolbox.modi import betriebsarten as ba, packet
    from hamtoolbox.modi.sender import Auftrag, Wellenform
    text = packet.vorbereiten([RAHMEN], "PACKET-9600")
    assert ba.phase_rate(text, "PACKET-9600") == 48_000 and ba.bandbreite("PACKET-9600") == 16_000
    rate, mitte, dial = 2_000_000.0, 430.5e6, 430.675e6
    w = Wellenform(Auftrag(text, "PACKET-9600", dial, 0.0, 0.0), rate, dial - mitte)
    assert w.dauer == pytest.approx(packet.dauer_s([RAHMEN], "PACKET-9600"), rel=0.01)
    kanal = Kanal(dial, 48_000, 12_000)
    gefunden = []
    e = g3ruh.G3ruhEmpfaenger(gefunden.append)
    n, k0 = 200_000, -100_000
    while k0 < w.n + 100_000:
        y = w.abschnitt(k0, n)
        kanal.verarbeite(IqBlock(y, k0 + 100_000, rate, mitte, None))
        for _t, z in kanal.abholen_mit_zeit():
            e.zufuehren(z)
        k0 += n
    assert [r.kodieren() for r in gefunden] == [RAHMEN.kodieren()]


def test_arbeitsplatz_breitkanal(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    e.sitzung.band = "70 cm|PACKET-9600"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f.kopf.aktuelles_band.modus == "PACKET-9600" and f._ap_name == "packet"
        f._dekodierung_einrichten()
        assert f._breit_empf is not None and f._breit.verarbeite in f.empfang.beobachter
        assert f._breit.ausgang == 48_000 and "9600 Bd" in f.packet.kopf.text()
        f._breit_loesen()
        assert f._breit is None and not f.empfang.beobachter
    finally:
        f.close()
