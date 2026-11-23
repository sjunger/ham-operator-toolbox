"""Olivia: Kodierung wie fldigi, Tonlage, Rundlauf im Rauschen, Frequenzablage, Rauschsperre, Einbindung."""

import time

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import olivia as o

TEXT = "CQ CQ de DO6SJR DO6SJR JO31jf pse k"


def _rauschen(a, snr_db, seed=1):
    rng = np.random.default_rng(seed)
    x = np.concatenate([np.zeros(24_000), a, np.zeros(24_000)])
    return x + rng.standard_normal(len(x)) * np.sqrt(np.mean(a ** 2) * 10 ** (-snr_db / 10) * 12_000 / 2 / 2500)


def test_parameter_wie_fldigi():
    m = o.modus_aus_name("OLIVIA-32-1000")
    assert (m.toene, m.bits, m.n_ref, m.tonabstand, m.baud) == (32, 5, 512, 31.25, 31.25)
    assert m.erster_bin() == 65 and m.ton_hz(0) == pytest.approx(1015.625) and m.ton_hz(31) == pytest.approx(1984.375)
    m = o.modus_aus_name("OLIVIA-8-250")
    assert (m.n_ref, m.tonabstand) == (512, 31.25)
    with pytest.raises(ValueError):
        o.modus_aus_name("OLIVIA-7-250")


def test_fht_paar_und_walsh_kodierung():
    for c in (0, 1, 63):
        d = np.zeros(64)
        d[c] = 1
        y = o._H @ o._ifht(d)
        assert np.argmax(np.abs(y)) == c and y[c] == 64
    # Zeichen ≥ 64 → negative Walsh-Funktion; jedes Symbol trägt je ein Bit jedes Zeichens
    m = o.modus_aus_name("OLIVIA-8-250")
    blk = o.block_kodieren([ord("A"), ord("z"), 0], m)
    assert blk.shape == (64,) and blk.max() < 8


@pytest.mark.parametrize("name, snr", [("OLIVIA-8-250", -13), ("OLIVIA-16-500", -12), ("OLIVIA-32-1000", -11)])
def test_rundlauf_im_rauschen(name, snr):
    m = o.modus_aus_name(name)
    assert o.dekodiere(_rauschen(o.audio(TEXT, m), snr), m) == TEXT


@pytest.mark.parametrize("ablage", [25.0, -60.0])
def test_frequenzablage(ablage):
    m = o.modus_aus_name("OLIVIA-8-250")
    aus: list[str] = []
    e = o.OliviaEmpfaenger(aus.append, m, 1500.0)
    x = _rauschen(o.audio(TEXT, m, 1500.0 + ablage), -6)
    for i in range(0, len(x), 1200):
        e.zufuehren(x[i:i + 1200])
    assert "".join(aus) == TEXT and abs(e.zustand.freq_hz - 1500.0 - ablage) < m.tonabstand / 2


def test_rauschsperre_schweigt():
    m = o.modus_aus_name("OLIVIA-8-250")
    assert o.dekodiere(np.random.default_rng(5).standard_normal(12_000 * 60), m) == ""


def test_betriebsarten_und_adif():
    from hamtoolbox.dienste import adif
    assert ba.ist_olivia("OLIVIA-8-250") and ba.ist_klartext("OLIVIA-32-1000")
    assert ba.belegt("OLIVIA-16-500") == (-250.0, 250.0) and ba.startversatz("OLIVIA-8-250") == 0.0
    ph, hu = ba.phase12("e", "OLIVIA-8-250"), ba.huellkurve12("e", "OLIVIA-8-250")
    assert len(ph) == len(hu) > 0
    assert adif._adif_modus("OLIVIA-8-250") == ("OLIVIA", "OLIVIA 8/250")


def test_sendesignal_ueber_phase_und_huelle_dekodierbar():
    """So, wie der Sender es aus Phase und Hüllkurve zusammensetzt (Mitte bei 0 Hz → 1500 Hz)."""
    m = o.modus_aus_name("OLIVIA-16-500")
    ph, hu = o.phase_und_huelle(TEXT, m)
    a = hu * np.cos(ph + 2 * np.pi * 1500 * np.arange(len(ph)) / 12_000)
    assert o.dekodiere(np.concatenate([np.zeros(12_000), a, np.zeros(24_000)]), m) == TEXT


def test_olivia_senden_ueber_datei_senke(tmp_path):
    from PySide6.QtWidgets import QApplication
    from scipy import signal as sp

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'ol'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|OLIVIA-16-500"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|OLIVIA-16-500")
    f.bedienung.tx_hz.setValue(1500)
    f.klartext.gegen.setText("DL1ABC")
    f.klartext._makro("%H de %M k")
    ende = time.time() + 60
    while time.time() < ende and not f.klartext.zustand.text().startswith("Gesendet"):
        app.processEvents()
        time.sleep(0.05)
    assert f.klartext.zustand.text() == "Gesendet"
    y, rate, mitte = lade_iq(tmp_path / "ol.sigmf-meta")
    z = sp.resample_poly(y, 1, 4)
    a = np.real(z * np.exp(2j * np.pi * 1500 * np.arange(len(z)) / 12_000))
    assert "DL1ABC de DO6SJR k" in o.dekodiere(np.concatenate([a, np.zeros(24_000)]), o.modus_aus_name("OLIVIA-16-500"))
    f.close()
