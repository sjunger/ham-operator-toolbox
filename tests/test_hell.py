"""Feld-Hell: Zeichensatz, Takt, Rundlauf im Rauschen, Einbindung; dazu der SSTV-Empfangsweg im Hauptfenster."""

import time
from types import SimpleNamespace

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import hell

TEXT = "CQ CQ DE DO6SJR DO6SJR JO31JF PSE K 599 0123456789"


def _rauschen(a, snr_db, seed=1):
    rng = np.random.default_rng(seed)
    x = np.concatenate([np.zeros(6000), a, np.zeros(6000)])
    return x + rng.standard_normal(len(x)) * np.sqrt(np.mean(a ** 2) * 10 ** (-snr_db / 10) * 12_000 / 2 / 2500)


def test_zeichensatz_und_takt():
    m = hell.modus_aus_name("HELL")
    assert m.element_s == pytest.approx(1 / 245)
    a = hell.ZEICHENSATZ["A"]
    assert a.shape == (7, 14) and a[5:].sum() == 0          # 5 Spalten Zeichen, 2 Leerspalten
    # wie fldigi: Zeichen auf Elementen 2 … 12, darunter und darüber frei
    assert all(b[:, [0, 1, 13]].sum() == 0 for b in hell.ZEICHENSATZ.values())
    assert a[0, 2] == 1 and hell.ZEICHENSATZ["T"][:5, 12].sum() == 5    # „A“ unten links, „T“ oben ganz
    assert hell.normalisieren("de do6sjr ä") == "DE DO6SJR "
    # 2,5 Zeichen/s
    assert len(hell.huellkurve("ABCDE", m)) / 12_000 == pytest.approx(7 / 2.5, rel=0.01)


@pytest.mark.parametrize("snr, ablage", [(0, 0.0), (-8, 25.0), (-10, -40.0)])
def test_rundlauf_im_rauschen(snr, ablage):
    m = hell.modus_aus_name("HELL")
    a = hell.audio(TEXT, m, 1000.0 + ablage)
    assert TEXT in hell.lesen(hell.empfangen(_rauschen(a, snr), m, 1000.0))


def test_betriebsarten_und_adif():
    from hamtoolbox.dienste import adif
    assert ba.ist_hell("HELL") and ba.ist_klartext("HELL") and not ba.bekannt("HELL")
    assert ba.belegt("HELL") == (-175.0, 175.0) and ba.startversatz("HELL") == 0.0
    assert len(ba.huellkurve12("K", "HELL")) == len(ba.phase12("K", "HELL"))
    assert adif._adif_modus("HELL") == ("HELL", "")


def test_hell_senden_ueber_datei_senke(tmp_path):
    from PySide6.QtWidgets import QApplication
    from scipy import signal as sp

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'he'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|HELL"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|HELL")
    f.bedienung.tx_hz.setValue(1500)
    f.hell._makro("CQ CQ CQ DE %M %M %M PSE K")
    ende = time.time() + 30
    while time.time() < ende and not f.hell.zustand.text().startswith("Gesendet"):
        app.processEvents()
        time.sleep(0.05)
    assert f.hell.zustand.text() == "Gesendet"
    y, rate, mitte = lade_iq(tmp_path / "he.sigmf-meta")
    z = sp.resample_poly(y, 1, 4)
    a = np.real(z * np.exp(2j * np.pi * 1500 * np.arange(len(z)) / 12_000))
    assert "CQ CQ CQ DE DO6SJR DO6SJR DO6SJR PSE K" in hell.lesen(hell.empfangen(a, hell.modus_aus_name("HELL"), 1500.0))
    # Empfangsbild: Spalten kommen im Reiter an
    for s in hell.empfangen(a, hell.modus_aus_name("HELL"), 1500.0)[:50]:
        f.hell.spalte(s, zeigen=False)
    assert f.hell._x == 50
    f.close()


def test_sstv_empfang_laeuft_ohne_klartext_empfaenger():
    """Regression: Der SSTV-Decoder bekommt Audio auch dann, wenn kein PSK/RTTY/Olivia/Hell-Empfänger läuft."""
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    QApplication.instance() or QApplication([])
    f = Hauptfenster(konfiguration.Einstellungen(), ntp_pruefen=False)
    erhalten = []
    f.sstv_dek = SimpleNamespace(verarbeiten=lambda a: erhalten.append(len(a)))
    f.klartext_empf = None
    f.jtty_empf = None
    f.sammler = None
    stueck = np.zeros(1200, np.complex64)
    echt = f.empfang
    f.empfang = SimpleNamespace(laeuft=True, spektrum=SimpleNamespace(abholen=lambda: [], fft=1024),
                                kanal=SimpleNamespace(abholen_mit_zeit=lambda: [(0.0, stueck)]))
    f._anzeigen()
    f.empfang, f.sstv_dek = echt, None
    assert erhalten == [1200]
    f.close()
