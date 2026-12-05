"""Vorverzerrung des HackRF gegen den Spiegel (ohne Hardware)."""

import numpy as np

from hamtoolbox.geraete.hackrf import vorverzerren


def _spiegel_db(y, f_sig, rate):
    s = np.abs(np.fft.fft(y * np.hanning(len(y)))) ** 2
    f = np.fft.fftfreq(len(y), 1 / rate)
    p = lambda f0: s[np.abs(f - f0) < 50].sum()              # noqa: E731
    return 10 * np.log10(p(-f_sig) / p(f_sig))


def test_vorverzerrung_hebt_den_spiegel_auf():
    rate, f_sig = 2_000_000, -100_000.0
    t = np.arange(200_000) / rate
    x = (0.9 * np.exp(2j * np.pi * f_sig * t)).astype(np.complex64)
    e = 0.75 * np.exp(1j * 0.6)                                  # Fehler des Senders: Spiegel −2,5 dB
    sender = lambda z: z + e * np.conj(z)                        # noqa: E731
    assert _spiegel_db(sender(x), f_sig, rate) > -3
    y = sender(vorverzerren(x, e))
    assert _spiegel_db(y, f_sig, rate) < -60                     # aufgehoben
    assert np.max(np.abs(vorverzerren(x, e))) <= 1.0
    assert np.allclose(y, x * (1 - abs(e)), atol=1e-5)          # Nutzsignal um (1 − |k|) schwächer


def test_iq_korrektur_in_den_einstellungen():
    """Spalte „I/Q correction“: Werte aus dem Eintrag anzeigen, ändern, leeren; nicht doppelt unter „Gain“."""
    from PySide6.QtWidgets import QApplication, QLineEdit
    QApplication.instance() or QApplication([])
    from hamtoolbox import geraete
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.app import zahlenformat
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog, iq_aus
    zahlenformat()                      # wie beim Start der App
    assert iq_aus("-0.0108, -0.0104") == {"iq_re": -0.0108, "iq_im": -0.0104}
    assert iq_aus("") == {} and iq_aus("0, 0") == {} and iq_aus("0.7, 0") == {} and iq_aus("x") == {}
    e = konfiguration.Einstellungen()
    e.geraete = [konfiguration.Geraet("hackrf:0000abcd", "empfang+senden", "HackRF", 0.0,
                                      {"txvga": 30, "iq_re": -0.0107, "iq_im": -0.0094}),
                 konfiguration.Geraet("hackrf:0000ef01", "empfang", "HackRF 2", 0.0, {"lna": 8})]
    d = EinstellungenDialog(e)
    try:
        iq = d.tabelle.cellWidget(0, 6).feld
        assert isinstance(iq, QLineEdit) and iq.text() == "-0.0107, -0.0094"
        assert "iq_" not in d.tabelle.item(0, 4).text()
        assert d.tabelle.cellWidget(1, 6).feld.text() == ""
        assert d.tabelle.cellWidget(0, 3).text() == "0.000"           # Error [ppm] mit Dezimalpunkt
        iq.setText("-0.0108, -0.0104")
        d.tabelle.cellWidget(1, 6).feld.setText("0.01, 0.02")
        d._ok()
        assert e.geraete[0].verstaerkung == {"txvga": 30, "iq_re": -0.0108, "iq_im": -0.0104}
        assert e.geraete[1].verstaerkung == {"lna": 8, "iq_re": 0.01, "iq_im": 0.02}
        assert geraete.erzeuge("hackrf:0000abcd", 0.0, e.geraete[0].verstaerkung).iq_k == complex(-0.0108, -0.0104)
        iq.setText("")
        d._ok()
        assert e.geraete[0].verstaerkung == {"txvga": 30}
    finally:
        d.close()
        d.deleteLater()


def test_iq_korrektur_je_band():
    """k je Band: Dialog, Speichern im Geräteeintrag, Auswahl nach Band im Treiber (sonst allgemeiner Wert)."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox import geraete
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog, IqBaenderDialog
    e = konfiguration.Einstellungen()
    e.geraete = [konfiguration.Geraet("hackrf:0000abcd", "empfang+senden", "HackRF", 0.0,
                                      {"txvga": 20, "iq_re": -0.0108, "iq_im": -0.0104,
                                       "iq_baender": {"2 m": [-0.0078, -0.0123]}})]
    d = EinstellungenDialog(e)
    try:
        zelle = d.tabelle.cellWidget(0, 6)
        assert zelle.knopf.text() == "Bands (1)" and "iq_" not in d.tabelle.item(0, 4).text()
        b = IqBaenderDialog(zelle.baender)
        namen = [b.tabelle.item(r, 0).text() for r in range(b.tabelle.rowCount())]
        assert b.tabelle.cellWidget(namen.index("2 m"), 1).text() == "-0.0078, -0.0123"
        b.tabelle.cellWidget(namen.index("13 cm"), 1).setText("-0.0020, 0.0068")
        b.tabelle.cellWidget(namen.index("2 m"), 1).setText("")
        zelle.baender = b.werte()
        b.close()
        d._ok()
        v = e.geraete[0].verstaerkung
        assert v["iq_baender"] == {"13 cm": [-0.002, 0.0068]} and v["iq_re"] == -0.0108
        hrf = geraete.erzeuge("hackrf:0000abcd", 0.0, v)
        assert hrf.iq_k_fuer("13 cm") == complex(-0.002, 0.0068)
        assert hrf.iq_k_fuer("2 m") == complex(-0.0108, -0.0104)
        assert hrf.iq_k_fuer(None) == complex(-0.0108, -0.0104)
        zelle.baender = {}
        d._ok()
        assert "iq_baender" not in e.geraete[0].verstaerkung
    finally:
        d.close()


def test_iq_baender_werden_gespeichert(tmp_path):
    """Die Werte je Band überstehen Speichern und Laden der Einstellungen."""
    from hamtoolbox.dienste import konfiguration
    pfad = tmp_path / "einstellungen.json"
    e = konfiguration.Einstellungen()
    e.geraete = [konfiguration.Geraet("hackrf:0000abcd", verstaerkung={"iq_baender": {"23 cm": [-0.0054, -0.0091]}})]
    konfiguration.speichere(e, pfad)
    g = konfiguration.lade(pfad).geraete[0]
    assert g.verstaerkung["iq_baender"] == {"23 cm": [-0.0054, -0.0091]}
