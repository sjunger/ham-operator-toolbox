"""FreeDV über libcodec2: Rundlauf 700D/700E/1600 über die Kanalkette der App, Bitfehler mit Testrahmen,
Textkanal, Bandplan (Sprechfunk), Senden im Reiter über die Datei-Senke."""

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import freedv as fd

pytestmark = pytest.mark.skipif(not fd.verfuegbar(), reason="libcodec2 fehlt")


def _sprache(sekunden: float = 4.0) -> np.ndarray:
    t = np.arange(int(sekunden * 8000)) / 8000
    s = 0.3 * np.sin(2 * np.pi * 300 * t) * (1 + np.sin(2 * np.pi * 3 * t)) + 0.1 * np.sin(2 * np.pi * 1200 * t)
    return (s * 32767 * 0.7).astype(np.int16)


def _empfangen(x, rate, ablage, modus, testrahmen):
    from hamtoolbox.dsp.kanal import Umtaster, UsbDemodulator
    n = np.arange(len(x))
    y = Umtaster(rate)(x * np.exp(-2j * np.pi * (ablage / rate * n % 1.0)).astype(np.complex64))
    usb = UsbDemodulator()
    e = fd.FreedvEmpfaenger(modus, testrahmen=testrahmen, rauschsperre=False)
    syncs = 0
    for i in range(0, len(y), 1200):
        e.zufuehren(usb(y[i:i + 1200]))
        syncs += e.stand.sync
    return e, syncs


@pytest.mark.parametrize("modus", ["FREEDV-700D", "FREEDV-700E", "FREEDV-1600"])
def test_rundlauf_testrahmen_und_text(modus):
    rate = 2e6
    q = fd.FreedvQuelle(modus, rate, 100e3, text="DO6SJR JO31jf", testrahmen=True, datei_sprache=_sprache(),
                        wiederholen=False)
    teile = []
    while (b := q(262_144)) is not None:
        teile.append(b)
    x = np.concatenate(teile)
    assert np.abs(x).max() < 1.0
    x = x + 0.01 * (np.random.default_rng(0).standard_normal(len(x)) + 1j * np.random.default_rng(1).standard_normal(len(x)))
    e, syncs = _empfangen(x, rate, 100e3, modus, True)
    assert syncs > 10 and e.stand.bits > 1000 and e.stand.bitfehler / e.stand.bits < 0.01
    if modus != "FREEDV-1600":
        assert "DO6SJR" in e.stand.text


def test_sprache_kommt_an():
    rate = 2e6
    q = fd.FreedvQuelle("FREEDV-700D", rate, 100e3, datei_sprache=_sprache(5.0), wiederholen=False)
    teile = []
    while (b := q(262_144)) is not None:
        teile.append(b)
    e, syncs = _empfangen(np.concatenate(teile), rate, 100e3, "FREEDV-700D", False)
    a = e.ton_holen()
    assert syncs > 10 and len(a) > 20_000 and np.sqrt(np.mean(a ** 2)) > 0.01


def test_betriebsart_und_bandplan():
    from hamtoolbox.dienste import adif
    from hamtoolbox.geraete import bandplan as bp
    assert ba.ist_freedv("FREEDV") and ba.art("FREEDV-700D") == "sprache" and ba.feste_audio("FREEDV")
    assert ba.belegt("FREEDV-700D") == (850.0, 2150.0)
    assert adif._adif_modus("FREEDV-700E") == ("DIGITALVOICE", "FREEDV")
    assert bp.pruefen("A", 14.237e6, 14.2385e6, 1300, "sprache") is None
    assert "nicht für Sprechfunk" in bp.pruefen("A", 14.0745e6, 14.076e6, 1300, "sprache")    # Digimode-Segment
    assert bp.pruefen("A", 144.3e6, 144.3015e6, 1300, "sprache") is None                    # SSB/MGM (2 m)


def test_reiter_senden_testrahmen_ueber_datei_senke(tmp_path):
    import time

    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'fd'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "20 m|FREEDV"
    f = Hauptfenster(e, ntp_pruefen=False)
    f.freedv.testrahmen.setChecked(True)
    f.freedv.senden.setChecked(True)
    assert f._freedv_tx is not None, f.freedv.zustand.text()
    ende = time.time() + 3
    while time.time() < ende:
        app.processEvents()
        time.sleep(0.05)
    f.freedv.senden.setChecked(False)
    assert f._freedv_tx is None and not f.freedv.senden.isChecked()
    y, rate, mitte = lade_iq(tmp_path / "fd.sigmf-meta")
    e2, syncs = _empfangen(y[:int(rate * 8)], rate, 14.236e6 - mitte, "FREEDV-700D", True)
    assert syncs > 5 and e2.stand.bitfehler / max(1, e2.stand.bits) < 0.01
    f.close()
