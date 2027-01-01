"""Transverter am CAT-Transceiver: Umrechnung HF ↔ ZF, mehrere je Gerät, Schutz der Steuerleistung."""
import threading
import time

import pytest
from test_cat import RigctldNachbau, SoundkarteNachbau, _geraet, _senden

from hamtoolbox.dienste import konfiguration
from hamtoolbox.geraete import cat
from hamtoolbox.geraete import transverter as tv
from hamtoolbox.geraete.basis import GeraeteFehler

ZWEI = "144/146/28/0/0.1;432/434/28/-350/0.05"


@pytest.fixture
def rig():
    r = RigctldNachbau()
    yield r
    r.schliessen()


def _warten(bedingung, s=3.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    assert bedingung()


def test_text_hin_und_zurueck():
    liste = tv.lesen(ZWEI)
    assert [t.name for t in liste] == ["2 m", "70 cm"]
    assert liste[0].zf(144_174_000.0) == 28_174_000.0
    assert liste[1].zf(432_174_000.0) == 28_174_350.0          # LO 350 Hz zu tief → ZF höher
    assert tv.lesen(tv.schreiben(liste)) == liste
    assert tv.lesen("") == [] and tv.lesen(None) == []


@pytest.mark.parametrize("text, teil", [
    ("144/146", "not readable"), ("144/x/28/0/", "not readable"), ("146/144/28/0/", "must be higher"),
    ("144/146/150/0/", "must be lower"), ("144/146/27/0/", "outside the amateur bands"),
    ("144/146/28/0/;145/146/28/0/", "overlap"), ("200/202/28/0/", "outside the amateur bands")])
def test_fehlerhafte_eintraege(text, teil):
    with pytest.raises(ValueError, match=teil):
        tv.lesen(text)
    with pytest.raises(GeraeteFehler):                         # nie still ohne Umrechnung arbeiten
        cat.CatTransceiver("cat:x", 0.0, {"transverter": text})


def test_abstimmen_waehlt_den_transverter(rig, monkeypatch):
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch, transverter=ZWEI)
    d.setze_frequenz(144_174_000.0)
    assert rig.f == 28_174_000 and d._dial == 144_174_000.0 and d.tv.name == "2 m"
    d.setze_frequenz(432_174_000.0)
    assert rig.f == 28_174_350 and d.tv.name == "70 cm"
    d.setze_frequenz(14_074_000.0)
    assert rig.f == 14_074_000 and d.tv is None
    with pytest.raises(GeraeteFehler, match="outside"):        # ZF 29,9 MHz
        d.setze_frequenz(145_900_000.0)
    assert rig.f == 14_074_000


def test_drehknopf_meldet_die_hf(rig, monkeypatch):
    monkeypatch.setattr(cat, "FOLGEN_S", 0.02)
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch, transverter=ZWEI)
    gemeldet = []
    d.bei_frequenz = gemeldet.append
    d.starte_empfang(144_174_000.0, cat.RATE, lambda b: None)
    time.sleep(0.15)
    assert gemeldet == []
    rig.f = 28_200_000
    _warten(lambda: gemeldet)
    assert gemeldet == [144_200_000.0] and d._dial == 144_200_000.0
    rig.f = 7_074_000                                          # aus dem ZF-Bereich heraus: direkt
    _warten(lambda: len(gemeldet) == 2)
    d.stoppe_empfang()
    assert gemeldet[1] == 7_074_000.0 and d.tv is None


def test_bandwechsel_meldet_die_zf_nie_als_gedrehte_frequenz(rig, monkeypatch):
    monkeypatch.setattr(cat, "FOLGEN_S", 0.0005)
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch, transverter=ZWEI)
    gemeldet = []
    d.bei_frequenz = gemeldet.append
    d.starte_empfang(14_074_000.0, cat.RATE, lambda b: None)
    for _ in range(150):
        d.setze_frequenz(144_174_000.0)
        d.setze_frequenz(14_074_000.0)
        d.setze_frequenz(432_174_000.0)
    d.stoppe_empfang()
    assert gemeldet == []


def test_senden_ueber_transverter(rig, monkeypatch):
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch, transverter=ZWEI, leistung=1.0)
    d.dial_vorschlagen(144_174_000.0)
    _senden(d, 144_175_400.0, 144_175_450.0, 144_175_550.0, 100.0)
    assert rig.f == 28_174_000 and rig.leistung == pytest.approx(0.1)      # nicht die 100 % des Geräts
    assert [p for _, p in rig.ptt_verlauf] == [1, 0]
    d.dial_vorschlagen(14_074_000.0)
    _senden(d, 14_075_400.0, 14_075_450.0, 14_075_550.0, 100.0)
    assert rig.f == 14_074_000 and rig.leistung == pytest.approx(1.0)


def test_kein_senden_ohne_steuerleistung_oder_ausserhalb(rig, monkeypatch):
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch, transverter="144/146/28/0/", leistung=1.0)
    d.dial_vorschlagen(144_174_000.0)
    with pytest.raises(GeraeteFehler, match="drive power"):
        _senden(d, 144_175_400.0, 144_175_450.0, 144_175_550.0, 100.0)
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch, transverter="144/144.175/28/0/")
    d.dial_vorschlagen(144_174_000.0)
    with pytest.raises(GeraeteFehler, match="leave the range"):
        _senden(d, 144_175_400.0, 144_175_450.0, 144_175_550.0, 100.0)
    assert rig.ptt_verlauf == []


def test_dialog_und_geraetezeile(rig, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui import einstellungen_dialog as ed
    from hamtoolbox.ui.cat_dialog import CatDialog
    from hamtoolbox.ui.transverter_dialog import TransverterDialog
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    t = TransverterDialog([])
    t._dazu()
    t.vorlage.setCurrentIndex(1)
    t._dazu()
    assert [(x.name, x.leistung) for x in t.liste()] == [("2 m", None), ("70 cm", None)]
    t.tabelle.cellWidget(1, 4).setValue(5)
    t.tabelle.cellWidget(0, 1).setValue(140)
    t._ok()
    assert "must be higher" in t.meldung.text() and t.result() == 0
    t.tabelle.cellWidget(0, 1).setValue(146)
    t._ok()
    assert t.result() == 1
    text = tv.schreiben(t.liste())
    d = CatDialog("X6200", {"port": "x", "transverter": text})
    assert d.transverter_text.text() == "2 m, 70 cm"
    # Weg durch die Geräteliste (Text) und die Konfigurationsdatei
    v = ed.verstaerkung_aus(ed.verstaerkung_text(d.werte()))
    assert v["transverter"] == text
    e = konfiguration.Einstellungen()
    e.geraete = [konfiguration.Geraet("cat:X6200", "empfang+senden", "X6200", 0.0, v)]
    konfiguration.speichere(e)
    gelesen = konfiguration.lade().geraet("cat:X6200").verstaerkung["transverter"]
    assert tv.lesen(gelesen) == t.liste()
    for w in (t, d):
        w.close()
        w.deleteLater()
    app.processEvents()


def test_app_empfang_ueber_transverter(rig, monkeypatch):
    """Ganzer Weg in der App: Band 2 m wählen → Gerät auf 28 MHz, Anzeige bleibt auf 144 MHz."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    monkeypatch.setattr(cat, "_sd", lambda: SoundkarteNachbau())
    monkeypatch.setattr(cat, "FOLGEN_S", 0.02)
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.geraete = [konfiguration.Geraet("cat:X6200", "empfang+senden", "X6200", 0.0, {
        "rigctld": f"127.0.0.1:{rig.port}", "starten": 0, "ton_ein": "X6200", "ton_aus": "X6200",
        "transverter": ZWEI})]
    e.sitzung.empfaenger, e.sitzung.band = "cat:X6200", "2 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    f.kopf.start.setChecked(True)
    assert f.empfang.laeuft and rig.f == 28_174_000
    assert f.kopf.aktuelles_band.name == "2 m" and f.kopf.dial.value() == pytest.approx(144.174)
    assert "via 2 m transverter, radio on 28.174000 MHz" in f.statusBar().currentMessage()
    rig.f = 28_176_000
    ende = time.monotonic() + 20                                # langsame CI: schon ein processEvents kann Sekunden dauern
    while abs(f.kopf.dial.value() - 144.176) > 1e-7 and time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.01)
    assert f.kopf.aktuelles_band.name == "2 m" and f.kopf.dial.value() == pytest.approx(144.176)
    f.kopf.start.setChecked(False)
    f.close()
    _warten(lambda: not any(t.name == "cat-frequenz" for t in threading.enumerate()))


def test_kehrlage(rig, monkeypatch):
    """Oszillator über der HF: ZF fällt mit steigender HF, Seitenband am Gerät vertauscht, auch beim Umschalten."""
    text = "144/145.7/29.7/100//k;432/434/28/-350/"
    (k, normal) = tv.lesen(text)
    assert k.kehrlage and not normal.kehrlage and tv.schreiben([k, normal]) == text
    assert k.zf(144_000_000.0) == 29_700_100.0 and k.zf(144_174_000.0) == 29_526_100.0
    assert k.hf(k.zf(144_174_000.0)) == 144_174_000.0
    with pytest.raises(ValueError, match="not readable"):
        tv.lesen("144/145.7/29.7/0//x")
    monkeypatch.setattr(cat, "FOLGEN_S", 0.02)
    d = _geraet(rig, SoundkarteNachbau(), monkeypatch, transverter=text)
    gemeldet = []
    d.bei_frequenz = gemeldet.append
    d.starte_empfang(144_174_000.0, cat.RATE, lambda b: None)
    assert rig.f == 29_526_100 and rig.modus == "PKTLSB"
    d.setze_empfangsmodus("LSB", 2400)
    assert rig.modus == "USB"
    d.setze_empfangsmodus(None)
    d.setze_frequenz(432_174_000.0)
    assert rig.modus == "PKTUSB"
    d.setze_frequenz(144_174_000.0)
    assert rig.modus == "PKTLSB"
    rig.f = 29_526_100 - 2_000                                 # Knopf nach unten = HF nach oben
    _warten(lambda: gemeldet)
    assert gemeldet == [144_176_000.0]
    rig.f = 7_074_000                                          # Gerät arbeitet wieder direkt
    _warten(lambda: len(gemeldet) == 2)
    assert rig.modus == "PKTUSB" and d.tv is None
    d.stoppe_empfang()
    d.dial_vorschlagen(144_174_000.0)
    _senden(d, 144_175_400.0, 144_175_450.0, 144_175_550.0, 100.0)
    assert rig.f == 29_526_100 and rig.modus == "PKTLSB"


def test_dialog_kehrlage():
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui.transverter_dialog import TransverterDialog
    liste = tv.lesen("144/145.7/29.7/0//k;432/434/28/0/0.05")
    d = TransverterDialog(liste)
    assert d.liste() == liste
    d.close()
