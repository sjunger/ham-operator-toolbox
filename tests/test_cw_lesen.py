"""CW lesen (Kern aus KV4P-HT) im Basisband der App: Tempo, Ton fest oder automatisch, Arbeitsplatz."""

import numpy as np
import pytest

from hamtoolbox.modi import cw
from hamtoolbox.modi.cw_lesen import CwLeser, zeichen_aus

TEXT = "CQ CQ DE DO6SJR DO6SJR PSE K"


def basisband(text, wpm, ton=720.0, snr_db=None, seed=1):
    """Getasteter Träger ton Hz über dem Dial, 12 kS/s komplex; S/N bezogen auf 2,5 kHz."""
    h = np.concatenate([np.zeros(12_000), cw.huellkurve(text, cw.CwModus(wpm, 0)), np.zeros(36_000)])
    z = 1e-3 * h * np.exp(2j * np.pi * ton * np.arange(len(h)) / 12_000)
    if snr_db is not None:
        rng = np.random.default_rng(seed)
        p = 10 ** (-snr_db / 10) * 1e-6 * 12_000 / 2_500
        z = z + np.sqrt(p / 2) * (rng.normal(size=len(h)) + 1j * rng.normal(size=len(h)))
    return z.astype(np.complex64)


def lesen(z, ton):
    leser = CwLeser(ton)
    return "".join(leser.zufuehren(z[i:i + 1200]) for i in range(0, len(z), 1200)).strip(), leser.kern


@pytest.mark.parametrize("wpm", [8, 12, 20, 30, 40])
@pytest.mark.parametrize("ton", [720.0, None])
def test_tempo_und_ton(wpm, ton):
    text, k = lesen(basisband(TEXT, wpm, snr_db=6), ton)
    assert text == TEXT
    assert k.wpm == pytest.approx(wpm, rel=0.12)
    assert k.ton_hz == pytest.approx(720, abs=2)


def test_zweite_station_daneben_stoert_nicht():
    a, b = basisband(TEXT, 20, ton=720.0, snr_db=10), basisband("TEST TEST", 25, ton=1200.0)
    z = a + 0.7 * np.concatenate([b, np.zeros(len(a) - len(b), np.complex64)])[:len(a)]
    assert lesen(z, 720.0)[0] == TEXT


@pytest.mark.parametrize("wpm", [12, 25, 40])
def test_bake_mit_dauertraeger(wpm):
    """Kennung mit 3 s Träger wie die CW-Bake: kein „T“ am Ende, Tempo bleibt richtig."""
    h = np.concatenate([np.zeros(12_000), cw.huellkurve("VVV DE DO6SJR JO31JF", cw.CwModus(wpm, 3)),
                        np.zeros(36_000)])
    z = (1e-3 * h * np.exp(2j * np.pi * 800 * np.arange(len(h)) / 12_000)).astype(np.complex64)
    text, k = lesen(z, 800.0)
    assert text == "VVV DE DO6SJR JO31JF" and k.wpm == pytest.approx(wpm, rel=0.12)


def test_betriebszeichen():
    assert zeichen_aus("...-.-") == "<SK>" and zeichen_aus("........") == "<HH>" and zeichen_aus("-.-.-.-") == "*"


def test_arbeitsplatz(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        f.kopf.modus.setCurrentText("CW")
        assert f._ap_name == "cw"
        f._dekodierung_einrichten()
        leser = f._cw_leser.kern
        assert leser.fester_ton == f.bedienung.rx_hz.value()
        f.bedienung.rx_hz.setValue(650)
        assert leser.fester_ton == 650.0
        f.cwa.ton_auto.setChecked(True)
        assert f._cw_leser.kern.fester_ton is None
        f.cwa.zeige_lesen("CQ DE DO6SJR", 700.0, 21.6, True)
        assert "CQ DE DO6SJR" in f.cwa.lesen_text.toPlainText() and "22 WpM" in f.cwa.lesen_info.text()
        f.kopf.modus.setCurrentText("FT8")
        f._dekodierung_einrichten()
        assert f._cw_leser is None
    finally:
        f.close()
