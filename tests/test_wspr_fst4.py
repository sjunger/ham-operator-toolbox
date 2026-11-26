"""WSPR, FST4W und FST4 über die WSJT-X-Quellen: Kodierung, Dekodierung mit Rauschen, Slot-Dekodierer,
wsprnet-Meldung, Bakenbetrieb in der Bedienung."""

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import fst4, wspr

pytestmark = pytest.mark.skipif(not (wspr.verfuegbar() and fst4.verfuegbar()), reason="libwsprc/libfst4c fehlt")


def _periode(modus, text, snr_db, audio=1500.0, seed=1):
    ph = ba.phase12(text, modus)
    per = ba.periode(modus)
    x = np.zeros(int(per * 12000))
    i = int(ba.startversatz(modus) * 12000)
    sig = np.sin(ph + 2 * np.pi * audio * np.arange(len(ph)) / 12000)
    x[i:i + len(sig)] = sig[:len(x) - i]
    n0 = 0.5 * 10 ** (-snr_db / 10) / 2500
    return x + np.random.default_rng(seed).normal(0, np.sqrt(n0 * 6000), len(x))


def test_eigenschaften():
    assert (ba.periode("WSPR"), ba.startversatz("WSPR")) == (120.0, 1.0)
    assert ba.dauer("WSPR") == pytest.approx(110.6, abs=0.1) and ba.bandbreite("WSPR") == pytest.approx(5.86, abs=0.01)
    assert ba.periode("FST4W-1800") == 1800 and ba.ist_bake("FST4W-300") and not ba.ist_bake("FST4-60")
    assert ba.startversatz("FST4-15") == 0.5 and ba.bandbreite("FST4-15") == pytest.approx(66.7, abs=0.1)
    assert not ba.bekannt("FST4W-60") and ba.bekannt("FST4-60")         # FST4W ab 2 min
    assert wspr.dbm_aus_watt(0.01) == 10 and wspr.dbm_aus_watt(5) == 37


def test_wspr_bei_minus_20_db():
    e = wspr.dekodiere(_periode("WSPR", "DO6SJR JO31 30", -20), 14.0956e6)
    assert [(x.text, x.rufzeichen, x.locator, x.dbm) for x in e] == [("DO6SJR JO31 30", "DO6SJR", "JO31", 30)]
    assert abs(e[0].freq_hz - (14.0956e6 + 1500 + 1.5 * wspr.TONABSTAND)) < 2 and abs(e[0].snr_db + 20) <= 2


@pytest.mark.parametrize("modus, text, snr", [("FST4W-120", "DO6SJR JO31 30", -25), ("FST4-60", "CQ DO6SJR JO31", -24),
                                              ("FST4-15", "DL1ABC DO6SJR -12", -14)])
def test_fst4_ueber_den_slot_dekodierer(modus, text, snr):
    from hamtoolbox.modi.ablauf import Dekodierer, Slot
    x = _periode(modus, text, snr).astype(np.complex64)
    erg = []
    d = Dekodierer(erg.append)
    d.f_min, d.f_max = 200, 3000
    s = Slot(modus, 0.0, x)
    s.gefuellt = s.soll = len(x)
    d._dekodiere(s)
    dek = erg[0].dekodierungen
    assert [x.text for x in dek] == [text] and dek[0].sender == "DO6SJR"
    assert abs(dek[0].freq_hz - 1500) < 1 and abs(dek[0].snr_db - snr) <= 3


def test_wsprnet_felder():
    from hamtoolbox.dienste import wsprnet
    from hamtoolbox.modi.ftx import Dekodierung
    d = Dekodierung(-21, 0.3, 1502.2, "WSPR", 0, 0.0, "DL1ABC", "", "JN58", "WSPR", "DL1ABC JN58 37", drift_hz_s=-1 / 60)
    f = wsprnet.spot_daten(d, 1795716000.0, 14.0956e6, "WSPR", "do6sjr", "JO31jf")
    assert (f["function"], f["tcall"], f["tgrid"], f["dbm"], f["sig"], f["drift"]) == ("wspr", "DL1ABC", "JN58", "37",
                                                                                          "-21", "-1")
    assert (f["tqrg"], f["rqrg"], f["rcall"], f["mode"]) == ("14.097102", "14.097100", "DO6SJR", "2")
    assert wsprnet.modus_kennung("FST4W-120") == "3" and wsprnet.modus_kennung("FST4W-900") == "15"


def test_bedienung_bake_und_periode(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "ON/DO6SJR", "JO31JF"
    e.sitzung.band = "20 m|WSPR"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f.kopf.aktuelles_band.modus == "WSPR" and f.bedienung.bake
        assert f.bedienung.tx_text[5].text() == "DO6SJR JO31 10" and f.bedienung.tx_index == 5
        assert f.bedienung.anteil.isVisibleTo(f) and not f.bedienung.gerade.isVisibleTo(f)
        f.kopf.modus.setCurrentText("FST4W")
        assert f.kopf.fst4_tr.isVisibleTo(f) and f.kopf.aktuelles_band.modus == "FST4W-120"
        i = f.kopf.fst4_tr.findData(300)
        f.kopf.fst4_tr.setCurrentIndex(i)
        f.kopf.fst4_tr.activated.emit(i)
        assert f.kopf.aktuelles_band.modus == "FST4W-300" and e.sitzung.fst4w_periode == 300
        # Tx-Anteil 0 %: die Periode wird ausgelost und nicht gesendet
        f.bedienung.anteil.setValue(0)
        f._bake_planen("WSPR", (int(1e9 // 120) + 1) * 120 - 0.2)
        assert f.aussendung is None and "Empfang" in f.bedienung.sendezustand.text()
        # wsprnet nur eingeschaltet und mit echtem Empfänger
        from hamtoolbox.dienste import wsprnet
        from hamtoolbox.modi.ablauf import SlotErgebnis
        from hamtoolbox.modi.ftx import Dekodierung
        gesendet = []
        monkeypatch.setattr(wsprnet, "melden", lambda spots, fertig=None: gesendet.extend(spots))
        d = Dekodierung(-21, 0.3, 1502.2, "WSPR", 0, 0.0, "DL1ABC", "", "JN58", "WSPR", "DL1ABC JN58 37")
        erg = SlotErgebnis("WSPR", 0.0, [d], 1.0, 0.0, 1.0, 1)
        f._wsprnet_melden(erg, 14.0956e6)
        assert not gesendet                                       # Schalter aus
        e.dienste.wsprnet = True
        f.empfang.art = "hackrf"
        f._wsprnet_melden(erg, 14.0956e6)
        assert gesendet and gesendet[0]["tcall"] == "DL1ABC"
        f.empfang.art = ""
        f.kopf.modus.setCurrentText("FT8")
        assert not f.bedienung.bake and f.bedienung.gerade.isVisibleTo(f)
    finally:
        f.close()
