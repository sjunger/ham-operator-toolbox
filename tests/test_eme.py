"""EME: Modell gleich dem JavaScript des EME Explorers (Referenz mit Node erzeugt), Doppler, Betriebsarten,
Mondfenster, Reiter und Doppler-Nachführung im Hauptfenster."""

import json
import time
from pathlib import Path

import pytest

from hamtoolbox.himmel import eme

REFERENZ = json.loads((Path(__file__).parent / "daten" / "eme_referenz.json").read_text())


def _station(f) -> eme.EmeStation:
    return eme.EmeStation(band=f["band"], modus=f["mode"], ant_typ="dish" if f["antType"] == "dish" else "yagi",
                          elemente=f.get("nEl", 17), stapel=f.get("stack", 1), spiegel_d=f.get("dishD", 3),
                          spiegel_typ=f.get("dishType", "pf"), leistung_w=f["pwr"], gegen=f["dx"],
                          nf=eme.BANDS[f["band"]].nf, pol=eme.BANDS[f["band"]].pol, wolken=bool(f.get("clouds")))


@pytest.mark.parametrize("r", REFERENZ, ids=lambda r: f"band{r['fall']['band']}-{r['fall']['dx']}")
def test_gleich_dem_javascript(r):
    f = r["fall"]
    z = eme.zustand(f["t"] / 1000, f["lat"], f["lon"], _station(f))
    werte = {"az": z.mond.az, "alt": z.mond.alt, "dist": z.mond.dist, "doppler": z.doppler, "delay": z.delay,
             "lib": z.lib_rad, "spread": z.spread, "path": z.bilanz.path_db, "sky": z.bilanz.sky,
             "tsys": z.bilanz.t_sys, "tsysdx": z.bilanz.t_sys_dx, "snr": z.bilanz.snr, "degr": z.bilanz.degr,
             "margin": z.bewertung.margin, "fade": z.bewertung.fade.db, "sun_alt": z.sonne["alt"],
             "gal_l": z.gal[0], "illum": z.mond.beleuchtet,
             "dx_elev": eme.elev_at(40.7, -74.0, eme.sub_lunar(z.jd))}
    for k, v in werte.items():
        assert v == pytest.approx(r[k], rel=1e-7, abs=1e-6), k
    assert z.modus_id == r["mode"]
    assert (z.bewertung.p_seq is None) == (r["p"] is None)
    if r["p"] is not None:
        assert z.bewertung.p_seq == pytest.approx(r["p"], abs=1e-9)


def test_bekannte_groessen():
    # Streckendämpfung bei mittlerer Entfernung: ≈ 252 dB auf 2 m, 262 dB auf 70 cm, 271 dB auf 23 cm
    mo = eme.Mond(0, 45, 0, 0, 384400, 384400, 0.5, True, 0, 0)
    for band, soll in ((1, 252), (2, 262), (3, 271)):
        assert abs(eme.link_budget(mo, eme.EmeStation(band=band)).path_db - soll) < 1.5
    # Laufzeit 2,4–2,7 s, Echo-Doppler auf 2 m höchstens einige hundert Hz
    t = time.mktime((2026, 11, 25, 20, 0, 0, 0, 0, 0))
    z = eme.zustand(t, 51.2, 6.8, eme.EmeStation())
    assert 2.35 < z.delay < 2.75 and abs(z.doppler) < 500


def test_doppler_und_betriebsarten():
    t = time.mktime((2026, 11, 25, 20, 0, 0, 0, 0, 0))
    echo = eme.doppler_hz(t, 51.2, 6.8, 144.14e6)
    assert echo == pytest.approx(eme.zustand(t, 51.2, 6.8, eme.EmeStation()).doppler, rel=1e-9)
    # zur Gegenstation: Summe beider Wege; mit sich selbst gleich dem Echo
    assert eme.doppler_hz(t, 51.2, 6.8, 144.14e6, (51.2, 6.8)) == pytest.approx(echo)
    hin = eme.doppler_hz(t, 51.2, 6.8, 144.14e6, (40.7, -74.0))
    zurueck = eme.doppler_hz(t, 40.7, -74.0, 144.14e6, (51.2, 6.8))
    assert hin == pytest.approx(zurueck)
    assert [eme.modus_id_aus_name(n) for n in ("Q65-60A", "Q65-120E", "JT65B", "JT4F", "FT8", "Q65-45A")] == \
        ["60A", "120E", "JT65B", "JT4F", "auto", "auto"]
    assert eme.mode_info("60C").sp == pytest.approx(1.667 * 4) and eme.mode_info("JT4G").thr == -17


def test_fenster_und_bestes():
    t = time.mktime((2026, 11, 25, 12, 0, 0, 0, 0, 0))
    st = eme.EmeStation()
    proben = eme.fenster(t, 51.2, 6.8, st)
    assert len(proben) == 97 and any(p.sichtbar for p in proben) and any(not p.sichtbar for p in proben)
    b = eme.bestes(proben)
    assert b is not None and b.sichtbar and b.margin >= max(p.margin for p in proben if p.sichtbar) - 0.3
    # gemeinsames Fenster mit der Gegenstation ist nie größer als das eigene
    mit_dx = eme.fenster(t, 51.2, 6.8, st, (35.7, 139.7))
    assert sum(p.sichtbar for p in mit_dx) <= sum(p.sichtbar for p in proben)
    welt = [("Japan", "JA", [[(139.7, 35.7), (140.0, 36.0)]]), ("Deutschland", "DL", [[(6.8, 51.2)]])]
    reich = eme.gemeinsam_erreichbar(t, welt)
    assert all(e > 0 for _p, _n, e in reich)


def test_reiter_und_doppler_nachfuehrung():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "2 m|Q65-60A"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    sichtbar = lambda: f.reiter.isTabVisible(f.reiter.indexOf(f.eme))
    assert sichtbar() and f.eme.st.band == 1 and f.eme.st.modus == "60A"
    dial = f.kopf.dial.value() * 1e6
    assert f._tx_dial_hz() == pytest.approx(dial)
    f.eme.doppler.setCurrentIndex(f.eme.doppler.findData("echo"))
    assert f.e.eme.doppler == "echo"
    rx, tx = f.eme.doppler_versatz(dial)
    assert f._eme_rx == pytest.approx(rx, abs=0.6) and tx == 0
    assert f.empfang.kanal.dial_hz == pytest.approx(dial + f.wasserfall.korrektur.value() + f._eme_rx)
    f.eme.g_loc.setText("FN20")
    f.eme.doppler.setCurrentIndex(f.eme.doppler.findData("dx"))
    assert f._eme_tx == pytest.approx(-f._eme_rx) and f._tx_dial_hz() == pytest.approx(dial + f._eme_tx)
    # Senden: Vorkorrektur zur Mitte der Aussendung plus Rampe (Änderung des Dopplers)
    t = time.time() + 40
    tx, rampe = f._eme_tx_fuer(t)
    assert tx == pytest.approx(f.eme.doppler_versatz(dial, t)[1])
    assert rampe == pytest.approx((f.eme.doppler_versatz(dial, t + 30)[1] - f.eme.doppler_versatz(dial, t)[1]) / 30,
                                  abs=0.002)
    f.kopf.modus.setCurrentText("FT8")
    f._eme_doppler()
    assert not sichtbar() and f._eme_rx == 0 and f._eme_tx == 0
    f.eme_aktion.setChecked(False)
    f.kopf.modus.setCurrentText("Q65")
    assert not sichtbar()
    f.close()


def test_eme_reiter_passt_in_ein_schmales_fenster(echte_schrift):
    """Kein Text abgeschnitten, von der Mindestbreite bis zum breiten Fenster; Umordnen in beide Richtungen."""
    from PySide6.QtWidgets import QApplication, QLabel
    app = QApplication.instance() or QApplication([])
    from hamtoolbox.ui.eme_ansicht import EmeAnsicht
    a = EmeAnsicht()
    try:
        a._takt.stop()
        a.g_loc.setText("FN20")
        a.show()
        app.processEvents()
        assert a.minimumSizeHint().width() <= 560
        a._echo_ereignis("zustand", "Cycle 1")
        a.w_echo["Offset (vs. tone + Doppler)"].setText("-12.3 Hz (last cycle -12.3 Hz)")
        a.w_echo["Echo S/N (2500 Hz) single / averaged"].setText("-22.2 dB / -22.2 dB")
        for breite in (a.minimumSizeHint().width(), 750, 1100, 600):
            a.resize(breite, 760)
            for i in range(a.unter.count()):
                a.unter.setCurrentIndex(i)
                for _ in range(4):
                    app.processEvents()
                for w in a.unter.widget(i).findChildren(QLabel):
                    if w.isVisible() and w.text() and not w.wordWrap():
                        assert w.width() >= w.sizeHint().width() - 1, (breite, a.unter.tabText(i), w.text())
    finally:
        a.close()
