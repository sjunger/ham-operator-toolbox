"""Hörbetrieb USB/LSB/AM/FM: Demodulation, nur Empfang, Dial bleibt im Band, Arbeitsplatz."""

import numpy as np
import pytest

from hamtoolbox.dsp import hoeren
from hamtoolbox.modi import betriebsarten as ba


def _ton(audio: np.ndarray, rate: int = 48_000) -> float:
    a = audio[len(audio) // 4:]
    s = np.abs(np.fft.rfft(a * np.hanning(len(a))))
    return float(np.argmax(s) * rate / len(a))


def _bloecke(d, z, n=1200):
    return np.concatenate([d(z[i:i + n]) for i in range(0, len(z), n)])


@pytest.mark.parametrize("art, f, erwartet", [("USB", 1000.0, True), ("USB", -1000.0, False),
                                              ("LSB", -1000.0, True), ("LSB", 1000.0, False)])
def test_seitenband(art, f, erwartet):
    t = np.arange(24_000) / 12_000
    z = 0.1 * np.exp(2j * np.pi * f * t)
    d = hoeren.Demodulator(art)
    d.agc = False
    d._agc = 0.1
    a = _bloecke(d, z)
    assert len(a) == 4 * len(z)
    laut = np.sqrt(np.mean(a[len(a) // 2:] ** 2))
    assert (laut > 0.05) == erwartet
    if erwartet:
        assert abs(_ton(a) - 1000) < 5


def test_am_und_fm():
    t = np.arange(24_000) / 12_000
    am = (1 + 0.5 * np.cos(2 * np.pi * 800 * t)) * np.exp(2j * np.pi * 300 * t) * 0.1
    assert abs(_ton(_bloecke(hoeren.Demodulator("AM"), am)) - 800) < 5
    t = np.arange(96_000) / 48_000
    fm = np.exp(1j * 3000 / 1000 * np.sin(2 * np.pi * 1000 * t)) * 0.1
    assert abs(_ton(_bloecke(hoeren.Demodulator("FM"), fm, 4800)) - 1000) < 5


def test_rauschsperre():
    rng = np.random.default_rng(1)
    rauschen = (rng.normal(size=12_000) + 1j * rng.normal(size=12_000)) * 1e-4
    d = hoeren.Demodulator("USB")
    assert not np.any(d(rauschen, sperre_db=-40))
    assert np.any(d(rauschen, sperre_db=None))


def test_nur_empfang_und_dial_grenzen():
    from hamtoolbox.dienste.baender import Band
    from hamtoolbox.modi import sender
    for m in hoeren.ARTEN:
        assert ba.ist_hoeren(m) and ba.gueltig(m) and ba.art(m) == "sprache"
        assert sender.sendebewertung(Band("2 m", m, 145_500_000), "A") == (True, "Hörbetrieb – nur Empfang")
    assert hoeren.dial_grenzen("USB", 2700, 14_000_000, 14_350_000) == (14_000_000, 14_347_300)
    assert hoeren.dial_grenzen("LSB", 2700, 7_000_000, 7_200_000) == (7_002_700, 7_200_000)
    assert hoeren.dial_grenzen("FM", 11000, 144e6, 146e6) == (144_005_500, 145_994_500)


def test_arbeitsplatz(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    e.sitzung.band = "20 m|USB"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f.kopf.aktuelles_band.modus == "USB" and f._ap_name == "hoeren"
        f.kopf.dial.setValue(14.40)                        # außerhalb: bleibt am Bandende minus Filter
        assert f.kopf.dial.value() * 1e6 == pytest.approx(14_347_300)
        f.kopf.dial.setValue(13.9)
        assert f.kopf.dial.value() * 1e6 == pytest.approx(14_000_000)
        f._dekodierung_einrichten()
        assert isinstance(f._hoer, hoeren.Demodulator) and f._hoer.art == "USB" and f._breit is None
        f.kopf.modus.setCurrentText("Hören")
        i = f.kopf.band.findData("2 m|FM")
        f.kopf.band.setCurrentIndex(i)
        f._dekodierung_einrichten()
        assert f._hoer.art == "FM" and f._breit.verarbeite in f.empfang.beobachter
        assert f.hoera.art.currentText() == "FM"
        f.kopf.modus.setCurrentText("FT8")
        f._dekodierung_einrichten()
        assert f._hoer is None and f._breit is None and f.kopf.dial.value() > 0
        f.kopf.dial.setValue(14.40)
        assert f.kopf.dial.value() == pytest.approx(14.40)   # außerhalb des Hörbetriebs frei wie zuvor
    finally:
        f.close()
