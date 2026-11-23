"""PSK31/63/125 und RTTY: Kodierung, Rundlauf im Rauschen, Frequenzablage, Einbindung."""

import time

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import psk, rtty

TEXT = "CQ CQ de DO6SJR DO6SJR JO31jf pse k"


def _rauschen(a: np.ndarray, snr_db: float, seed: int = 1) -> np.ndarray:
    """S/N bezogen auf 2500 Hz wie bei WSJT-X."""
    rng = np.random.default_rng(seed)
    p = np.mean(a ** 2) * 10 ** (-snr_db / 10) * 12_000 / 2 / 2500
    return a + rng.standard_normal(len(a)) * np.sqrt(p)


def test_varicode_eindeutig_und_ohne_doppelnull():
    assert len(psk.VARICODE) == 128 and len(set(psk.VARICODE)) == 128
    for c in psk.VARICODE:
        assert c[0] == "1" and c[-1] == "1" and "00" not in c
    assert psk.VARICODE[ord(" ")] == "1" and psk.VARICODE[ord("e")] == "11"


@pytest.mark.parametrize("name, snr", [("PSK31", -8), ("PSK63", -5), ("PSK125", -2)])
def test_psk_rundlauf_im_rauschen(name, snr):
    m = psk.modus_aus_name(name)
    a = psk.audio(TEXT, m, 1000.0)
    assert TEXT in psk.dekodiere(_rauschen(a, snr), m, 1000.0)


@pytest.mark.parametrize("ablage", [12.0, -20.0, 15.6])
def test_psk_afc_faengt_ablage(ablage):
    """Auch bei ±Baud/2 (Fehlrastpunkt der Phasennachführung) richtig einrasten."""
    m = psk.modus_aus_name("PSK31")
    a = psk.audio(TEXT + " " + TEXT, m, 1000.0 + ablage)
    aus: list[str] = []
    e = psk.PskEmpfaenger(aus.append, m, 1000.0)
    for i in range(0, len(a), 1200):
        e.zufuehren(a[i:i + 1200])
    assert TEXT in "".join(aus) and abs(e.f0 - 1000.0 - ablage) < 1.0


def test_psk_rauschsperre_schweigt_im_rauschen():
    m = psk.modus_aus_name("PSK31")
    a = np.random.default_rng(3).standard_normal(12_000 * 10)
    assert psk.dekodiere(a, m, 1000.0, sperre=0.4) == ""


def test_psk_spektrum_schmal():
    a = psk.audio("e" * 200, psk.modus_aus_name("PSK31"), 1000.0)
    s = np.abs(np.fft.rfft(a * np.hanning(len(a)))) ** 2
    f = np.fft.rfftfreq(len(a), 1 / 12_000)
    assert s[np.abs(f - 1000) > 80].sum() / s.sum() < 0.01


def test_rtty_baudot_umschaltung():
    c = rtty.codes("AB 12 C")
    assert c[:4] == [rtty.LTRS] * 4 and rtty.FIGS in c
    assert rtty.normalisieren("de do6sjr ä!") == "DE DO6SJR !"
    m = rtty.modus_aus_name("RTTY")
    assert (m.baud, m.shift) == (45.45, 170.0)
    assert rtty.modus_aus_name("RTTY-75-425").shift == 425.0
    with pytest.raises(ValueError):
        rtty.modus_aus_name("RTTY-5")


@pytest.mark.parametrize("name, snr", [("RTTY", -3), ("RTTY-50", -2), ("RTTY-75", -1)])
def test_rtty_rundlauf_im_rauschen(name, snr):
    m = rtty.modus_aus_name(name)
    t = TEXT.upper() + " 599 001 73"
    a = rtty.audio(t, m, 1500.0)
    from difflib import SequenceMatcher
    assert SequenceMatcher(None, t, rtty.dekodiere(_rauschen(a, snr), m, 1515.0)).ratio() > 0.95


@pytest.mark.parametrize("ablage", [45.0, -71.0])
def test_rtty_afc(ablage):
    m = rtty.modus_aus_name("RTTY")
    t = TEXT.upper() + " 599 001 73"
    a = rtty.audio(t + " " + t, m, 1500.0 + ablage)
    aus: list[str] = []
    e = rtty.RttyEmpfaenger(aus.append, m, 1500.0)
    for i in range(0, len(a), 1200):
        e.zufuehren(a[i:i + 1200])
    assert t in "".join(aus) and abs(e.f0 - 1500.0 - ablage) < 2.0


def test_rtty_unshift_on_space_schalter():
    """Sender ohne neues FIGS nach Leerzeichen (wie SDRangel): mit Unshift on Space werden Ziffern zu
    Buchstaben, ohne bleiben sie Ziffern."""
    m = rtty.modus_aus_name("RTTY")
    codes = [rtty.LTRS] * 4 + [rtty._AUS_BUCHSTABE[c] for c in "K"] + [rtty._AUS_BUCHSTABE[" "], rtty.FIGS]
    codes += [rtty._AUS_ZIFFER["5"], rtty._AUS_ZIFFER["9"], rtty._AUS_BUCHSTABE[" "]]
    codes += [rtty._AUS_ZIFFER["0"], rtty._AUS_ZIFFER["0"], rtty._AUS_ZIFFER["1"], rtty.LTRS]
    for usos, soll in ((True, "K 59 PPQ"), (False, "K 59 001")):
        aus: list[str] = []
        e = rtty.RttyEmpfaenger(aus.append, m, sperre=0.0, afc=False, unshift_on_space=usos)
        for c in codes:
            e._zeichen(c)
        assert "".join(aus) == soll


def test_rtty_mark_oben_und_umkehren():
    m = rtty.modus_aus_name("RTTY")
    ph = rtty.phase("RYRY", m)
    f = np.diff(ph) * 12_000 / (2 * np.pi)
    assert abs(f[: int(0.4 * 12_000)].mean() - 85) < 1          # Vorspann = Mark = oberer Ton
    a = rtty.audio("RYRYRY TEST", m, 1500.0)
    aus: list[str] = []
    e = rtty.RttyEmpfaenger(aus.append, m, 1500.0, umgekehrt=True, sperre=0.0, afc=False)
    e.zufuehren(a)
    assert "TEST" not in "".join(aus)


def test_betriebsarten_und_adif():
    from hamtoolbox.dienste import adif
    assert ba.ist_klartext("PSK31") and ba.ist_klartext("RTTY-50") and not ba.ist_klartext("FT8")
    assert ba.startversatz("PSK63") == 0.0
    assert ba.belegt("PSK31") == (-31.25, 31.25)
    unten, oben = ba.belegt("RTTY")
    assert unten < -85 and oben > 85
    assert ba.huellkurve12("e", "PSK31") is not None and len(ba.phase12("e", "PSK31")) > 0
    assert adif._adif_modus("PSK31") == ("PSK", "PSK31") and adif._adif_modus("RTTY") == ("RTTY", "")


@pytest.mark.parametrize("modus", ["PSK31", "RTTY"])
def test_klartext_senden_ueber_datei_senke(modus, tmp_path):
    """Reiter PSK/RTTY: Makro senden → Datei-Senke enthält ein Signal, das der Empfänger dekodiert."""
    from PySide6.QtWidgets import QApplication
    from scipy import signal as sp

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'kt'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, f"13 cm|{modus}"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add(f"13 cm|{modus}")
    f.bedienung.tx_hz.setValue(1500)
    f.klartext.gegen.setText("DL1ABC")
    f.klartext._makro("%H de %M k")
    ende = time.time() + 30
    while time.time() < ende and not f.klartext.zustand.text().startswith("Gesendet"):
        app.processEvents()
        time.sleep(0.05)
    assert f.klartext.zustand.text() == "Gesendet"
    assert "DL1ABC DE DO6SJR K" in f.klartext.empfang.toPlainText().upper()
    y, rate, mitte = lade_iq(tmp_path / "kt.sigmf-meta")
    z = sp.resample_poly(y, 1, 4)
    a = np.real(z * np.exp(2j * np.pi * 1500 * np.arange(len(z)) / 12_000))
    if modus == "PSK31":
        text = psk.dekodiere(a, psk.modus_aus_name(modus), 1500.0)
    else:
        text = rtty.dekodiere(a, rtty.modus_aus_name(modus), 1500.0)
    assert "DL1ABC DE DO6SJR K" in text.upper()
    f.close()
