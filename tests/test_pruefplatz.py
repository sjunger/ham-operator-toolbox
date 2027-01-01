"""Prüfplatz und Freigabe je Gerät und Band: Grenzwerte, Bewertung, Sendesperre, Messung im Nachbau."""

import threading
import time

import numpy as np
import pytest

from hamtoolbox.geraete import freigabe, sicherheit


def test_grenzwerte_deutschland():
    # Vfg. 33/2007: das höhere von dBc- und Absolutwert
    assert freigabe.grenze_dbm(144e6, 144e6, 37.0, "DL") == pytest.approx(-23.0)            # 5 W: 60 dB
    assert freigabe.grenze_dbm(144e6, 144e6, 10.0, "DL") == pytest.approx(-36.02, abs=0.01)  # 10 mW: 0,25 µW
    assert freigabe.grenze_dbm(1296e6, 1296e6, 10.0, "DL") == pytest.approx(-30.0)           # über 1 GHz: 1 µW
    assert freigabe.grenze_dbm(14e6, 14e6, 50.0, "DL") == pytest.approx(10.0)                # KW: 40 dB
    assert freigabe.grenze_dbm(50e6, 50e6, 50.0, "DL") == pytest.approx(-10.0, abs=0.1)      # 35…50 MHz stetig
    # Oberwelle von 2 m auf 432 MHz: Tabelle nach der Frequenz des Anteils
    assert freigabe.grenze_dbm(432e6, 144e6, 37.0, "DL") == pytest.approx(-23.0)


def test_grenzwerte_itu_und_usa():
    assert freigabe.grenze_dbm(144e6, 144e6, 10.0, "ITU") == pytest.approx(-13.0)
    assert freigabe.grenze_dbm(144e6, 144e6, 60.0, "ITU") == pytest.approx(-10.0)            # 1 kW: 70 dBc
    assert freigabe.grenze_dbm(14e6, 14e6, 60.0, "ITU") == pytest.approx(10.0)               # KW: 50 dB
    assert freigabe.grenze_dbm(14e6, 14e6, 50.0, "US") == pytest.approx(7.0)                 # 43 dB
    assert freigabe.grenze_dbm(144e6, 144e6, 10.0, "US") == pytest.approx(-20.0, abs=0.01)   # nicht unter 10 µW
    assert freigabe.grenze_dbm(144e6, 144e6, 50.0, "US") == pytest.approx(-10.0)             # > 25 W: 60 dB
    assert freigabe.grenze_dbm(432e6, 432e6, 10.0, "US") is None                             # keine Zahl
    assert freigabe.regelwerk("DL") == "DL" and freigabe.regelwerk("K") == "US"
    assert freigabe.regelwerk("KH6") == "US" and freigabe.regelwerk("OE") == "ITU"


def test_grenzwerte_weitere_laender():
    laender = {"G": "UK", "GM": "UK", "VE": "CA", "VK": "AU", "JA": "JA"}
    assert {land: freigabe.regelwerk(land) for land in laender} == laender
    assert set(laender.values()) | {"DL", "US", "ITU"} == set(freigabe.REGELWERK_NAME)
    for werk in ("UK", "CA", "AU"):                                                          # Zahlen wie ITU
        for f in (14e6, 144e6, 1296e6):
            for pep in (0.0, 10.0, 37.0, 60.0):
                assert freigabe.grenze_dbm(2 * f, f, pep, werk) == freigabe.grenze_dbm(2 * f, f, pep, "ITU")


@pytest.mark.parametrize("mhz,watt,soll", [
    (14, 0.5, -13.01), (14, 5, -13.01), (14, 50, -3.01), (14, 1000, 10.0), (14, 10_000, 16.99),      # Nr. 41
    (144, 1, -13.01), (144, 10, -20.0), (144, 50, -13.01), (144, 100, -13.01), (144, 1000, -10.0),   # Nr. 2 (1)
    (430, 1, -13.01), (430, 10, -20.0), (430, 500, -13.01),                                          # Nr. 10
    (1296, 1, -13.01), (1296, 10, -13.01), (1296, 1000, -10.0)])                                     # Nr. 2 (1)
def test_grenzwerte_japan(mhz, watt, soll):
    import math
    pep = round(10 * math.log10(watt * 1e3), 6)
    assert freigabe.grenze_dbm(2e6 * mhz, 1e6 * mhz, pep, "JA") == pytest.approx(soll, abs=0.02)


def test_bewertung():
    p = {"pep_dbm": 10.0, "f_hz": 144_175_500,
         "anteile": [{"name": "LO leakage", "f_hz": 144_275_500, "dbc": -43.0},
                     {"name": "Image", "f_hz": 144_375_500, "dbc": -63.0, "messgrenze": True}]}
    b = freigabe.bewerte(p, "2 m", "DL")
    assert not b[0].eingehalten and b[0].reserve_db == pytest.approx(-3.02, abs=0.01)       # −33 dBm > −36 dBm
    assert b[1].eingehalten and b[1].messgrenze
    assert not freigabe.eingehalten(p, "2 m", "DL")
    assert freigabe.eingehalten(p, "2 m", "ITU")                                              # −13 dBm
    assert not freigabe.eingehalten({"pep_dbm": 0.0, "anteile": []}, "2 m", "DL")             # ohne Messwerte nie


class _Geraet:
    def __init__(self, kennung, freigabe_=None):
        self.kennung, self.freigabe = kennung, freigabe_ or {}


def test_sendesperre_je_geraet_und_band(monkeypatch):
    monkeypatch.setattr(freigabe, "FREIGABEN", None)
    freigabe.pruefe("hackrf:1", "HackRF", 144.2e6, {"txvga": 30})          # ohne Verwaltung (Skripte): keine Sperre
    freigabe.setze([_Geraet("hackrf:1", {"2 m": {"freigegeben": True, "einstellung": {"txvga": 20}}}),
                    _Geraet("cat:port=x")])
    freigabe.pruefe("cat:port=x", "X6200", 14.074e6, {})                    # CAT: ohne Freigabe
    freigabe.pruefe("hackrf:1", "HackRF", 144.2e6, {"txvga": 20})
    with pytest.raises(sicherheit.SendeSperre, match="not released for transmitting on 70 cm"):
        freigabe.pruefe("hackrf:1", "HackRF", 432.2e6, {"txvga": 20})
    with pytest.raises(sicherheit.SendeSperre, match="txvga 30 is higher"):
        freigabe.pruefe("hackrf:1", "HackRF", 144.2e6, {"txvga": 30})
    freigabe.pruefe("hackrf:1", "HackRF", 432.2e6, {"txvga": 20}, kabeltest=True)   # Kabeltest/Labor: erlaubt
    monkeypatch.setattr(sicherheit.FREIGABE, "labor", True)
    freigabe.pruefe("hackrf:1", "HackRF", 432.2e6, {"txvga": 47})
    monkeypatch.setattr(sicherheit.FREIGABE, "labor", False)
    with pytest.raises(sicherheit.SendeSperre):
        freigabe.pruefe("espdr-c5:/dev/x", "ESP32-C5", 2.4e9, {"txpower_db": -6})


def test_hackrf_treiber_prueft_freigabe(monkeypatch):
    from hamtoolbox.geraete.hackrf import HackRF
    monkeypatch.setattr(freigabe, "FREIGABEN", {"hackrf:1": {}})
    h = HackRF("hackrf:1", txvga=20)
    with pytest.raises(sicherheit.SendeSperre, match="not released"):
        h.starte_senden(144.9e6, 2e6, lambda n: None, belegt_hz=(144.1755e6, 144.1756e6))


# --- Nachbau von Prüfling und Messempfänger ---------------------------------------------------------
class _Fakes:
    """Prüfling mit LO-Übersprechen c, Spiegelfaktor b und 3. Oberwelle; Messempfänger mit 250 kS/s und Rauschen."""

    def __init__(self):
        self.c, self.b = 0.006 - 0.004j, -0.011 - 0.010j           # −44 dBc LO, −37 dBc Spiegel (Amplitude 0,9)
        self.oberwelle_db = -50.0
        self.sendet = None
        self.rx_mitte = None
        self.rx_mitten = []


class _Tx:
    def __init__(self, f):
        self.f, self.iq_k, self.lo_d, self.iq_baender, self.lo_baender, self.txvga = f, 0j, 0j, {}, {}, 20

    def starte_senden(self, mitte, rate, quelle, belegt_hz=None, kabeltest=False, beim_ende=None):
        assert kabeltest
        self.f.sendet = (mitte, (belegt_hz[0] + belegt_hz[1]) / 2)

    def stoppe_senden(self):
        self.f.sendet = None


class _Faehig:
    raten = (250_000.0,)
    f_min_hz, f_max_hz = 1e6, 600e6          # 5. Oberwelle von 2 m (721 MHz) liegt außerhalb


class _Rx:
    def __init__(self, f):
        self.f, self.empfaengt, self._halt = f, False, threading.Event()

    @property
    def faehigkeiten(self):
        return _Faehig()

    def starte_empfang(self, mitte, rate, cb):
        self.f.rx_mitte, self.rate, self.empfaengt = mitte, rate, True
        self.f.rx_mitten.append(mitte)
        threading.Thread(target=self._lauf, args=(cb,), daemon=True).start()

    def setze_frequenz(self, mitte):
        self.f.rx_mitte = mitte
        self.f.rx_mitten.append(mitte)

    def stoppe_empfang(self):
        self._halt.set()
        self.empfaengt = False

    def _lauf(self, cb):
        rng = np.random.default_rng(1)
        n = 1 << 16
        while not self._halt.is_set():
            t = np.arange(n) / self.rate
            z = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 1e-5
            s = self.f.sendet
            tx = self.f.tx
            if s:
                lo, sig = s
                a = 0.9 / (1 + abs(tx.iq_k)) / (1 + abs(tx.lo_d))
                ton = {sig: a, 2 * lo - sig: a * abs(self.f.b - tx.iq_k), lo: abs(self.f.c + tx.lo_d) * 0.9,
                       3 * sig: a * 10 ** (self.f.oberwelle_db / 20), 2 * sig: a * 10 ** (-45 / 20),
                       4 * sig: a * 10 ** (-70 / 20)}
                for fa, amp in ton.items():
                    o = fa - self.f.rx_mitte
                    if abs(o) < self.rate / 2:
                        z = z + amp * np.exp(2j * np.pi * o * t)
            cb(type("B", (), {"samples": z.astype(np.complex64)}))
            time.sleep(0.005)


def test_pruefplatz_im_nachbau(monkeypatch):
    from hamtoolbox import pruefplatz
    monkeypatch.setattr(pruefplatz, "SETZEN_S", 0.02)
    f = _Fakes()
    f.tx = _Tx(f)
    rx = _Rx(f)
    meldungen = []
    p = pruefplatz.Pruefplatz(f.tx, rx, "hackrf:1", "hackrf:2", melde=meldungen.append)
    erg = p.alle(pruefplatz.Einstellung(["2 m"], pep_dbm=10.0, filter="none"))[0]
    assert not erg.fehler, erg.fehler
    pr = erg.protokoll
    werte = {a["name"]: a for a in pr["anteile"]}
    # Korrekturen eingemessen: Spiegel und LO deutlich unter den Werten ohne Korrektur
    assert erg.korrektur["iq"] == pytest.approx([f.b.real, f.b.imag], abs=0.002)
    assert erg.korrektur["lo"] == pytest.approx([-f.c.real, -f.c.imag], abs=0.002)
    assert werte["Image"]["dbc"] < -55 and werte["LO leakage"]["dbc"] < -55
    assert werte["Harmonic 3f"]["dbc"] == pytest.approx(-50.0, abs=1.0)      # 432,5 MHz liegt im 70-cm-Band
    assert werte["Harmonic 2f"]["dbc"] == pytest.approx(-45.0, abs=1.0)      # 288 MHz: außerhalb, nur am Prüfplatz
    assert werte["Harmonic 4f"]["dbc"] == pytest.approx(-70.0, abs=1.5) and not werte["Harmonic 4f"]["messgrenze"]
    assert pr["nicht_gemessen"] == ["Harmonic 5f"]                            # jenseits des Messempfängers
    # Warnhinweis, sobald der Empfänger außerhalb abstimmt, und Entwarnung danach
    assert any(m.startswith(pruefplatz.WARNUNG_AUSSERHALB) for m in meldungen)
    assert meldungen.index(pruefplatz.WIEDER_IM_BAND) > [i for i, m in enumerate(meldungen)
                                                         if m.startswith(pruefplatz.WARNUNG_AUSSERHALB)][0]
    assert pr["einstellung"] == {"txvga": 20} and pr["pep_dbm"] == 10.0 and not pr["freigegeben"]
    # Empfänger nie außerhalb eines Amateurbands abgestimmt (Nutzerregel)
    # Empfänger außerhalb der Bänder nur für Oberwellen (Nutzer 05.12.2026), sonst immer im Band
    draussen = [m for m in f.rx_mitten if sicherheit.amateurband(m) is None]
    assert len(f.rx_mitten) > 20 and draussen
    assert all(any(abs(m - n * 144_175_500) < 200_000 for n in (2, 4)) for m in draussen)


# --- Oberfläche -------------------------------------------------------------------------------------
_PROT = {"datum": "2026-12-05", "pep_dbm": 10.0, "f_hz": 144_175_500, "einstellung": {"txvga": 20},
         "quelle": "test bench", "freigegeben": False,
         "anteile": [{"name": "LO leakage", "f_hz": 144_275_500, "dbc": -58.0},
                     {"name": "Harmonic 3f", "f_hz": 432_526_500, "dbc": -41.0}]}


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_freigabe_dialog_fragt_bei_ueberschreitung(monkeypatch):
    _app()
    from PySide6.QtWidgets import QMessageBox
    from hamtoolbox.ui.freigabe_dialog import FreigabeDialog
    d = FreigabeDialog("HackRF", {"2 m": dict(_PROT)})
    haken = d.tabelle.cellWidget(0, 3)
    assert d.tabelle.item(0, 2).text() == "EXCEEDED"                   # 3f: −31 dBm > −36 dBm
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.No)
    haken.setChecked(True)
    assert not haken.isChecked() and not d.freigaben["2 m"]["freigegeben"]
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Yes)
    haken.setChecked(True)
    assert d.freigaben["2 m"]["freigegeben"] and d.freigaben["2 m"]["freigegeben_am"]
    d.close()


def test_protokoll_von_hand():
    _app()
    from hamtoolbox.ui.freigabe_dialog import ProtokollDialog
    d = ProtokollDialog("23 cm", {"quelle": "manual", "anteile": []})
    d._zeile({"name": "Harmonic 2f", "f_hz": 2_592_000_000, "dbc": -55.0})
    d.einstellung.setText("txgain=10")
    d.pep.setValue(20.0)
    p = d.protokoll()
    assert p["anteile"] == [{"name": "Harmonic 2f", "f_hz": 2_592_000_000, "dbc": -55.0, "messgrenze": False}]
    assert p["einstellung"] == {"txgain": 10} and p["quelle"] == "manual"
    assert freigabe.eingehalten(p, "23 cm", "DL")                       # −35 dBm ≤ −30 dBm
    assert d.tabelle.item(0, 6).text() == "OK"
    d.close()


def test_einstellungen_behalten_freigabe():
    _app()
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
    e = konfiguration.Einstellungen()
    e.geraete = [konfiguration.Geraet("hackrf:0000abcd", "empfang+senden", "HackRF", 0.0,
                                      {"txvga": 20, "lo_baender": {"2 m": [0.004, -0.002]}},
                                      {"2 m": dict(_PROT, freigegeben=True)}),
                 konfiguration.Geraet("cat:port=x", "empfang+senden", "X6200", 0.0, {})]
    d = EinstellungenDialog(e)
    try:
        assert d.tabelle.cellWidget(0, 7).knopf.text() == "2 m" and d.tabelle.cellWidget(1, 7) is None
        assert "lo_" not in d.tabelle.item(0, 4).text()
        d._ok()
        g = e.geraete[0]
        assert g.freigabe["2 m"]["freigegeben"] and g.verstaerkung["lo_baender"] == {"2 m": [0.004, -0.002]}
        assert e.geraete[1].freigabe == {}
    finally:
        d.close()


def test_pruefplatz_dialog_uebernimmt(monkeypatch):
    _app()
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.pruefplatz import Ergebnis
    from hamtoolbox.ui.pruefplatz_dialog import PruefplatzDialog
    e = konfiguration.Einstellungen()
    e.geraete = [konfiguration.Geraet("hackrf:1", "empfang+senden", "HackRF", 0.0,
                                      {"txvga": 20, "iq_baender": {"2 m": [0.1, 0.1], "70 cm": [0.2, 0.2]}},
                                      {"2 m": dict(_PROT, freigegeben=True)}),
                 konfiguration.Geraet("hackrf:2", "empfang", "HackRF 2", 0.0, {"lna": 16})]
    d = PruefplatzDialog(e)
    assert d.sender.count() == 2 and d.empfaenger.currentData() == "hackrf:2"
    assert "6 cm" in [d.baender.item(i).text() for i in range(d.baender.count())]
    d._tx_kennung = "hackrf:1"
    d.ergebnisse = [Ergebnis("2 m", dict(_PROT), {"iq": [-0.0078, -0.0123], "lo": [0.004, -0.002]})]
    d.uebernehmen()
    g = e.geraet("hackrf:1")
    assert not g.freigabe["2 m"]["freigegeben"]                         # neue Messung: neu freigeben
    assert g.verstaerkung["iq_baender"] == {"2 m": [-0.0078, -0.0123], "70 cm": [0.2, 0.2]}
    assert g.verstaerkung["lo_baender"] == {"2 m": [0.004, -0.002]}
    d.zeige(d.ergebnisse)
    assert d.tabelle.rowCount() >= 2
    d.close()


def test_hauptfenster_pruefplatz_nur_im_labormodus(monkeypatch):
    _app()
    from PySide6.QtWidgets import QMessageBox
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.geraete = [konfiguration.Geraet("hackrf:1", "empfang+senden", "HackRF", 0.0, {}, {"2 m": {"freigegeben": True}})]
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert freigabe.FREIGABEN == {"hackrf:1": {"2 m": {"freigegeben": True}}}   # Sperre gilt in der App
        assert not f.pruefplatz_aktion.isEnabled()
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Yes)
        f.labor_aktion.setChecked(True)
        assert f.pruefplatz_aktion.isEnabled()
        f.labor_aktion.setChecked(False)
        assert not f.pruefplatz_aktion.isEnabled()
    finally:
        f.close()


def test_pruefplatz_dialog_warnt_ausserhalb():
    _app()
    from hamtoolbox import pruefplatz
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.pruefplatz_dialog import PruefplatzDialog, ergebnis_zeilen
    d = PruefplatzDialog(konfiguration.Einstellungen())
    d._melden(f"{pruefplatz.WARNUNG_AUSSERHALB} (288.351 MHz) – receive only, via cable")
    assert d.ausserhalb.isVisibleTo(d) and "outside the amateur bands" in d.ausserhalb.text()
    d._melden(pruefplatz.WIEDER_IM_BAND)
    assert not d.ausserhalb.isVisibleTo(d)
    z = ergebnis_zeilen("2 m", {"pep_dbm": 10.0, "anteile": [{"name": "Harmonic 2f", "f_hz": 288_351_000,
                                                                 "dbc": -60.0}]}, "DL")
    assert z[0][7] == "OK (receiver tuned outside the bands)"
    d.close()
