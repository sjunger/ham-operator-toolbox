"""KG-STV: Protokoll (gegen Werte aus einer Originalaufnahme), Kacheln, Modem, Sitzung, Einbindung."""

import time

import numpy as np
import pytest

import hamtoolbox.modi.kgstv as kg
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.kgstv import kachel, modem
from hamtoolbox.modi.kgstv import protokoll as p


def _testbild() -> np.ndarray:
    y, x = np.mgrid[0:240, 0:320]
    bild = np.zeros((240, 320, 3), np.uint8)
    bild[..., 0] = (x * 255 // 319).astype(np.uint8)
    bild[..., 1] = (y * 255 // 239).astype(np.uint8)
    bild[..., 2] = (((x // 40) + (y // 40)) % 2 * 200).astype(np.uint8)
    return bild


def test_crc_und_kopf_wie_originalaufnahme():
    # Werte aus der Originalaufnahme „KG-STV_MSK_text“ (Text „TEST3>The Quick …“, sc = 10, 480 Bit)
    kopf = p.Kopf(com=p.TEXT, sc=10, size=480)
    assert "".join(map(str, kopf.bits())) == "000000000000000000000010100001111000000110011100000010"
    assert p.crc16(p.bytes_bits(b"TEST3>The Quick Brown Fox Jumps Over The Lazy Dog 0123456789")) == 0xA2D1
    k, ok, _ = p.kopf_lesen(2.0 * p.kopf_kanal(kopf) - 1)
    assert ok and (k.com, k.sc, k.size) == (p.TEXT, 10, 480)


@pytest.mark.parametrize("faltung", [False, True])
def test_daten_mit_und_ohne_faltungscode(faltung):
    rng = np.random.default_rng(1)
    d = rng.integers(0, 2, 333).astype(np.uint8)
    k = p.Kopf(com=p.BILD, c=int(faltung), size=len(d))
    w = 2.0 * p.daten_kanal(d, faltung) - 1 + rng.normal(0, 0.6 if faltung else 0.0, k.kanalbits)
    daten, ok = p.daten_lesen(w, k)
    assert ok and (daten == d).all()


def test_kachel_rundlauf_und_skala():
    bild = _testbild()
    t = bild[48:64, 96:112]
    fein, grob = kachel.kachel_kodieren(t, 3), kachel.kachel_kodieren(t, 15)
    assert len(fein) > len(grob)
    assert np.abs(kachel.kachel_dekodieren(fein, 3).astype(int) - t).mean() < 4
    assert kachel.kachel_dekodieren(fein[:20], 3) is None


@pytest.mark.parametrize("fsk4, faltung, snr", [(False, False, 14), (False, True, 8), (True, False, 20), (True, True, 14)])
def test_sitzung_rundlauf(fsk4, faltung, snr):
    bild = _testbild()
    rahmen = kg.rahmen_bild(bild, "DO6SJR", 10, fsk4, faltung, wiederholung=2)[:42]
    a = np.cos(modem.sitzung(rahmen))
    a = np.concatenate([np.zeros(3000), a, np.zeros(3000)])
    a = a + np.random.default_rng(2).standard_normal(len(a)) * np.sqrt(0.5 * 10 ** (-snr / 10) * 12_000 / 2 / 2500)
    fertig = []
    s = kg.Sitzungsempfang(bei_ende=fertig.append)
    for r in modem.empfangen(a):
        s.rahmen(r)
    assert fertig and fertig[0].rufzeichen == "DO6SJR" and fertig[0].kacheln == 40
    assert fertig[0].modulation == ("4-FSK" if fsk4 else "MSK") + (" CONV" if faltung else "")
    erhalten = fertig[0].bild[:32]
    assert np.abs(erhalten.astype(int) - bild[:32]).mean() < 6


def test_text_und_ablage():
    rahmen = kg.rahmen_text("DO6SJR", "Hallo KG-STV 73")
    ph = modem.sitzung(rahmen)
    t = np.arange(len(ph)) / 12_000
    a = np.cos(ph + 2 * np.pi * 25.0 * t)              # 25 Hz Ablage
    texte = []
    s = kg.Sitzungsempfang(bei_text=texte.append)
    for r in modem.empfangen(np.concatenate([np.zeros(2000), a, np.zeros(2000)])):
        s.rahmen(r)
    assert texte == ["DO6SJR>Hallo KG-STV 73"]


def test_betriebsarten_und_dauer():
    from hamtoolbox.dienste import adif
    assert ba.ist_kgstv("KG-STV") and not ba.bekannt("KG-STV") and ba.startversatz("KG-STV") == 0.0
    assert ba.belegt("KG-STV") == (800.0, 2200.0)
    assert adif._adif_modus("KG-STV") == ("SSTV", "")
    r = kg.rahmen_text("DO6SJR", "x")
    assert len(kg.phase12(kg.vorbereiten(r))) / 12_000 == pytest.approx(kg.dauer_s(r), abs=0.01)


def test_kgstv_senden_ueber_datei_senke(tmp_path):
    from PIL import Image
    from PySide6.QtWidgets import QApplication
    from scipy import signal as sp

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'kg'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "13 cm|KG-STV"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._experimentell_bestaetigt.add("13 cm|KG-STV")
    f.kgstv.eigen = "DO6SJR"
    f.kgstv.setze_quelle(Image.fromarray(_testbild()))
    f.kgstv.skala.setCurrentIndex(15)                 # grob: kurze Aussendung
    f.kgstv.modulation.setCurrentIndex(1)             # 4-FSK
    f.kgstv._senden()
    ende = time.time() + 120
    while time.time() < ende and not f.kgstv.zustand.text().startswith("Gesendet"):
        app.processEvents()
        time.sleep(0.05)
    assert f.kgstv.zustand.text() == "Gesendet"
    y, rate, mitte = lade_iq(tmp_path / "kg.sigmf-meta")
    z = sp.resample_poly(y, 1, 4)
    fertig = []
    s = kg.Sitzungsempfang(bei_ende=fertig.append)
    for r in modem.empfangen(np.real(z)):
        s.rahmen(r)
    assert fertig and fertig[0].rufzeichen == "DO6SJR" and fertig[0].kacheln == 300
    f.close()
