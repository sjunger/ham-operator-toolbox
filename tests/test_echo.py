"""EME-Echotest: Zeitplan, Fenster, Auswertung (S/N in 2500 Hz, Ablage, Breite), Ablauf mit nachgebildetem Mond."""

import threading
import time

import numpy as np
import pytest

from hamtoolbox.modi import echo


def test_zeitplan():
    p = echo.plan(100.0, 2.5, umschalten_s=0.6)
    assert p.tx_dauer == pytest.approx(1.9) and p.rx_von == pytest.approx(102.6)
    assert p.rx_bis - p.rx_von == pytest.approx(1.9 - 2 * echo.RAND_S)
    assert echo.plan(0.0, 2.6, umschalten_s=0.05).tx_dauer == pytest.approx(echo.TX_MAX_S)   # getrennte Geräte
    with pytest.raises(ValueError):
        echo.plan(0.0, 2.4, umschalten_s=2.2)
    k = echo.plan(0.0, 0.0, kabel=True)
    assert k.rx_von > k.tx_von and k.rx_bis < k.tx_bis                                     # Fenster im Senden


def test_sammler_schneidet_fenster():
    s = echo.Sammler(10.0, 11.0)
    y = np.arange(24_000, dtype=np.complex64)
    for k in range(0, 24_000, 1_200):                     # 0,1-s-Stücke ab 9,5 s
        s.fuettern(9.5 + k / 12_000, y[k:k + 1_200])
    assert s.fertig and s.daten[0] == 6_000 and s.daten[-1] == 6_000 + 12_000 - 1


@pytest.mark.parametrize("snr", [-10, -20, -26])
def test_auswertung_trifft_snr_und_ablage(snr):
    rng = np.random.default_rng(1)
    a = np.sqrt(10 ** (snr / 10) * 2500 / 12_000)
    aus = echo.Auswertung()
    for _ in range(8):
        n = 24_000
        t = np.arange(n) / 12_000
        x = a * np.exp(2j * np.pi * 1512.3 * t) + (rng.normal(0, 0.7071, n) + 1j * rng.normal(0, 0.7071, n))
        einzel, mittel = aus.zufuegen(x.astype(np.complex64), 1500.0)
    assert mittel.snr_2500_db == pytest.approx(snr, abs=1.0)
    assert mittel.df_hz == pytest.approx(12.3, abs=0.5) and mittel.erkannt


def test_breite_eines_gespreizten_echos():
    rng = np.random.default_rng(2)
    n = 24_000
    t = np.arange(n) / 12_000
    aus = echo.Auswertung()
    for _ in range(20):
        # Echo als Summe vieler Komponenten mit zufälliger Phase, gleichverteilt über ±4 Hz (Libration)
        f = rng.uniform(-4, 4, 60)
        x = sum(np.exp(2j * np.pi * (1500 + fi) * t + 2j * np.pi * rng.random()) for fi in f) / 8
        x = x + (rng.normal(0, 0.3, n) + 1j * rng.normal(0, 0.3, n))
        _, m = aus.zufuegen(x.astype(np.complex64), 1500.0)
    assert 5.0 < m.breite_hz < 11.0 and abs(m.df_hz) < 2.5


def test_ablauf_mit_nachgebildetem_mond():
    laufzeit, doppler, ton = 0.9, 37.5, 1500.0
    rng = np.random.default_rng(3)
    aktuell = [None]
    meldungen = []

    def senden(audio, dauer):
        t_tx = time.time()

        def echo_liefern():
            # das Echo kommt Laufzeit später, um den Doppler verschoben, im Rauschen
            n_ges = int(dauer * 12_000)
            t_an = t_tx + laufzeit
            time.sleep(max(0.0, t_an - time.time()))
            t = np.arange(n_ges) / 12_000
            x = 0.05 * np.exp(2j * np.pi * (ton + doppler) * t)
            x = (x + rng.normal(0, 0.5, n_ges) + 1j * rng.normal(0, 0.5, n_ges)).astype(np.complex64)
            for k in range(0, n_ges, 1_200):
                if aktuell[0] is not None:
                    aktuell[0].fuettern(t_an + k / 12_000, x[k:k + 1_200])
        threading.Thread(target=echo_liefern, daemon=True).start()
        time.sleep(dauer)

    a = echo.Ablauf(senden, lambda s: aktuell.__setitem__(0, s), lambda t: (laufzeit, doppler, 3.0),
                    lambda art, d: meldungen.append((art, d)), ton, umschalten_s=0.2, zyklus_s=2.5,
                    vorlauf_s=0.1)
    stopp = threading.Event()
    assert a.zyklus(stopp)
    ergebnis = [d for art, d in meldungen if art == "ergebnis"]
    assert ergebnis, meldungen
    m = ergebnis[0]["mittel"]
    assert m.erkannt and abs(m.df_hz) < 0.6 and ergebnis[0]["erwartet_breite"] == 3.0
    assert any(art == "zustand" and "Doppler +37.5 Hz" in d for art, d in meldungen)


def test_hauptfenster_prueft_vor_dem_start():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "2 m|Q65-60A"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    meldungen = []
    f.eme.echo_sig.connect(lambda art, d: meldungen.append((art, d)))
    assert [f.eme.unter.tabText(i) for i in range(f.eme.unter.count())][-1] == "Echo"
    f.eme.e_start.setChecked(True)                       # ohne Empfang: abgelehnt, Knopf wieder aus
    app.processEvents()
    assert meldungen and meldungen[-1][0] == "ende" and "receiving" in meldungen[-1][1]
    assert not f.eme.e_start.isChecked() and f._echo_lauf is None
    f.close()
