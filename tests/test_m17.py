"""M17: Kanalkodierung über libm17, 4FSK-Modem, Sendequelle über den Geräteweg, Bandplan, Arbeitsplatz."""

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import m17

pytestmark = pytest.mark.skipif(not m17.verfuegbar(), reason="libm17c oder libcodec2 fehlt")


def _sprache(sekunden=2.0):
    t = np.arange(int(8000 * sekunden)) / 8000
    return (0.3 * np.sin(2 * np.pi * 300 * t) * (1 + np.sin(2 * np.pi * 3 * t)) * 16000).astype(np.int16)


@pytest.mark.parametrize("ablage, snr", [(0, 30), (300, 10), (-600, 8)])
def test_rahmen_bitgenau_mit_rauschen_und_ablage(ablage, snr):
    rng0 = np.random.default_rng(5)
    rahmen = [bytes(rng0.integers(0, 256, 16, dtype=np.uint8)) for _ in range(25)]
    ph = m17.fm_phase(m17.basisband(m17.symbole_aussendung("DO6SJR", "@ALL", rahmen)))
    rng = np.random.default_rng(1)
    n = 10 ** (-snr / 20)
    x = np.exp(1j * (ph + 0.4)) * np.exp(2j * np.pi * ablage * np.arange(len(ph)) / m17.RATE)
    x = x + n * (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) / np.sqrt(2)
    rausch = n * (rng.standard_normal(20000) + 1j * rng.standard_normal(20000)) / np.sqrt(2)
    x = np.concatenate([rausch, x, rausch]).astype(np.complex64)
    lib = m17._lib()
    echt = lib.decode_str_frame
    empfangen = []

    def mitlesen(d, l, fn, c, p):
        r = echt(d, l, fn, c, p)
        empfangen.append(bytes(d))
        return r
    lib.decode_str_frame = mitlesen
    try:
        staende = []
        e = m17.M17Empfaenger(lambda s: staende.append((s.quelle, s.ziel, s.ende)))
        for i in range(0, len(x), 4800):
            e.zufuehren(x[i:i + 4800])
    finally:
        lib.decode_str_frame = echt
    assert empfangen == rahmen                                   # alle Rahmen, keiner zu viel, bitgenau
    assert staende[0][:2] == ("DO6SJR", "@ALL") and staende[-1][2]


def test_sendequelle_ueber_den_geraeteweg():
    from hamtoolbox.dsp.kanal import Kanal
    from hamtoolbox.geraete.basis import IqBlock
    rate, mitte, dial = 2e6, 145.2e6, 145.375e6
    q = m17.M17Quelle("DO6SJR", "DL1ABC", rate, dial - mitte, datei_sprache=_sprache())
    kanal = Kanal(dial, 48_000, 12_000)
    staende = []
    e = m17.M17Empfaenger(lambda s: staende.append((s.quelle, s.ziel, s.rahmen, s.ende)))
    k, ton = 0, 0
    while (y := q(262_144)) is not None:
        kanal.verarbeite(IqBlock(y, k, rate, mitte, None))
        k += len(y)
        for _t, z in kanal.abholen_mit_zeit():
            e.zufuehren(z)
        ton += len(e.ton_holen_48k())
    assert staende[0][:2] == ("DO6SJR", "DL1ABC") and staende[-1][3] and staende[-1][2] == q.rahmen == 51
    assert ton == q.rahmen * 320 * 6                             # 40 ms Sprache je Rahmen, auf 48 kHz


def test_bandplan_und_eigenschaften():
    from hamtoolbox.dienste.baender import Band
    from hamtoolbox.modi import sender
    assert ba.art("M17") == "fmdv" and ba.feste_audio("M17") and ba.belegt("M17") == (-4500.0, 4500.0)
    assert sender.sendebewertung(Band("2 m", "M17", 145_375_000), "E") == (True, "")
    assert sender.sendebewertung(Band("70 cm", "M17", 433_450_000), "N") == (True, "")
    assert not sender.sendebewertung(Band("2 m", "M17", 145_650_000), "A")[0]      # Relaisausgaben
    assert not sender.sendebewertung(Band("2 m", "M17", 145_000_000), "A")[0]      # Relaiseingaben
    assert sender.sendebewertung(Band("2 m", "M17", 144_650_000), "A") == (True, "")   # alle Betriebsarten


def test_arbeitsplatz(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    e.sitzung.band = "2 m|M17"
    f = Hauptfenster(e, ntp_pruefen=False)
    try:
        assert f.kopf.aktuelles_band.modus == "M17" and f._ap_name == "m17"
        f._dekodierung_einrichten()
        assert isinstance(f._breit_empf, m17.M17Empfaenger) and f._breit.verarbeite in f.empfang.beobachter
        st = m17.M17Stand(True, "DL1ABC", "@ALL", 3, 0.1, False)
        f.m17a.zeige_stand(st)
        assert "DL1ABC → @ALL" in f.m17a.gegen.text() and f.m17a.liste.item(0, 1).text() == "DL1ABC"
        f.m17a.zeige_stand(m17.M17Stand(False, "DL1ABC", "@ALL", 3, 0.1, True))
        assert "Ende" in f.m17a.stand.text() and f.m17a.liste.item(0, 3).text().endswith("s")
        f.kopf.modus.setCurrentText("FT8")
        f._dekodierung_einrichten()
        assert f._breit is None and not f.empfang.beobachter
    finally:
        f.close()
