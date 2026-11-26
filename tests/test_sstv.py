"""SSTV: Kodierung (PySSTV) und Dekodierung (aus KV4P Desk) bei 12 kS/s, Senden über die App."""

import time

import numpy as np
import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication

from hamtoolbox.dienste import konfiguration
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.sstv import dekoder, modi, sender


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _testbild():
    b = Image.radial_gradient("L").convert("RGB").resize((320, 256))
    return b


def _empfangen(a: np.ndarray):
    d = dekoder.SstvDekoder(12_000)
    fertig = []
    d.bei_fertig = fertig.append
    for i in range(0, len(a), 4096):
        d.verarbeiten(a[i:i + 4096])
    d.abbrechen()
    return fertig


@pytest.mark.parametrize("name", ["Robot36", "Martin M1", "Scottie S1", "PD120"])
def test_rundlauf_mit_rauschen(name):
    m = modi.NACH_NAME[name]
    b = sender.bild_vorbereiten(_testbild(), m, "DO6SJR", "Test")
    a = sender.audio(b, m)
    rng = np.random.default_rng(1)
    x = np.concatenate([np.zeros(6000), a, np.zeros(12_000)])
    x = x + rng.standard_normal(len(x)) * 0.05
    fertig = _empfangen(x)
    assert len(fertig) == 1 and fertig[0].modus.name == name and fertig[0].vollstaendig
    ist = np.asarray(fertig[0].als_rgb(), float)
    soll = np.asarray(b.resize((m.breite, m.hoehe)), float)
    assert np.mean(np.abs(ist - soll)) < 20


@pytest.mark.parametrize("ablage", [-180.0, 95.0])
def test_frequenzablage_wird_ausgeglichen(ablage):
    """SSB-Verstimmung bis ±250 Hz: am VIS-Vorspann gemessen und abgezogen (Live-Test: +84 Hz)."""
    m = modi.NACH_NAME["Robot36"]
    b = sender.bild_vorbereiten(_testbild(), m, "DO6SJR")
    f = sender.frequenzverlauf(b, m) + ablage
    a = 0.5 * np.sin(2 * np.pi * np.cumsum(f) / 12_000)
    x = np.concatenate([np.zeros(6000), a, np.zeros(12_000)])
    x = x + np.random.default_rng(2).standard_normal(len(x)) * 0.05
    fertig = _empfangen(x)
    assert len(fertig) == 1 and fertig[0].vollstaendig
    assert np.mean(np.abs(np.asarray(fertig[0].als_rgb(), float) - np.asarray(b, float))) < 20


def test_sendephase_und_betriebsart():
    m = modi.NACH_NAME["Robot36"]
    text = sender.vorbereiten(sender.bild_vorbereiten(_testbild(), m, "DO6SJR"), "Robot36")
    ph = ba.phase12(text, "SSTV")
    f = np.diff(ph) * 12_000 / (2 * np.pi)
    assert 1090 < f.min() and f.max() < 2310          # nur SSTV-Töne (Sync 1200 … Weiß 2300)
    assert abs(len(ph) / 12_000 - sender.dauer_s("Robot36")) < 1.0
    assert ba.startversatz("SSTV") == 0 and ba.bandbreite("SSTV") == 2400


def test_senden_ueber_datei_senke_und_empfangen(app, tmp_path):
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'sstv'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|SSTV"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|SSTV")
    f.sstv.bild_setzen(_testbild())
    f.sstv.modus.setCurrentText("Robot36")
    f._sstv_senden(f.sstv._vorbereitet, "Robot36")
    assert f.aussendung is not None
    ende = time.time() + 30
    while time.time() < ende and f.sstv.zustand.text() != "Gesendet":
        app.processEvents()
        time.sleep(0.05)
    assert f.sstv.zustand.text() == "Gesendet"
    y, rate, mitte = lade_iq(tmp_path / "sstv.sigmf-meta")
    from scipy import signal as sp
    z = sp.resample_poly(y, 1, 4)                          # 48 k → 12 k, Dial bei (mitte − Ablage)
    t = np.arange(len(z)) / 12_000
    a = np.real(z * np.exp(2j * np.pi * (mitte - 2_320_500_000) * t))
    fertig = _empfangen(a)
    assert len(fertig) == 1 and fertig[0].modus.name == "Robot36" and fertig[0].vollstaendig
    f.close()


@pytest.mark.parametrize("versatz_ms", [0.0, 0.25, 0.5, 0.75])
def test_vis_bei_beliebiger_lage_der_flanke(versatz_ms):
    """Die VIS-Flanke darf zwischen zwei Millisekunden-Fenster fallen (früher wackelte der Senketest daran)."""
    m = modi.NACH_NAME["Robot36"]
    a = sender.audio(sender.bild_vorbereiten(_testbild(), m, "DO6SJR", "Test"), m)
    x = np.concatenate([np.zeros(6000 + int(round(versatz_ms * 12))), a, np.zeros(4000)])
    fertig = _empfangen(x)
    assert len(fertig) == 1 and fertig[0].vollstaendig
