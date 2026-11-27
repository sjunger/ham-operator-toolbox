"""Gastbetrieb nach T/R 61-01 und ECC/REC (05)06: Rechte je Klasse und Land, verifizierte Bänder."""

import pytest

from hamtoolbox.dienste.baender import Band
from hamtoolbox.geraete import bandplan as bp, gastland
from hamtoolbox.modi import sender


@pytest.fixture(autouse=True)
def ort():
    yield
    bp.ORT.land, bp.ORT.region = "DL", 1


def _bewertung(land, region, klasse, f):
    bp.ORT.land, bp.ORT.region = land, region
    return sender.sendebewertung(Band("x", "FT8", f), klasse)


def test_rechte_nach_cept():
    assert gastland.recht("ON", "A")[0] and gastland.recht("ON", "E")[0]          # Belgien: Klasse B
    assert not gastland.recht("F", "E")[0]                                       # Frankreich: kein (05)06
    assert not gastland.recht("G", "E")[0] and gastland.recht("G", "A")[0]
    assert not gastland.recht("JA", "A")[0]                                      # Japan nicht in T/R 61-01
    assert gastland.recht("K", "E")[0] and "DARC" in gastland.recht("K", "E")[1]
    assert gastland.recht("ON", "E")[0] and len(gastland.baender("ON", "E")) >= 14             # Klasse B: 160–10 m …
    assert not gastland.recht("LA", "E")[0] and gastland.recht("LA", "A")[0]
    assert not gastland.recht("ON", "N")[0]
    assert "approximation" in gastland.recht("ZZ", "A")[1]                            # unbekanntes Land


def test_verifizierte_baender():
    assert _bewertung("LA", 1, "A", 70_154_000)[0] is True                       # Norwegen: 4 m 69,9–70,5
    assert _bewertung("OE", 1, "A", 70_154_000)[0] is False                      # Österreich: kein 4 m
    assert _bewertung("OE", 1, "A", 50_313_000) == (True, "")
    bp.ORT.land, bp.ORT.region = "OE", 1
    assert bp.genehmigung("A", 2_320_100_000, 2_320_103_000, 2700, "digital") is None     # 2320–2322
    assert bp.genehmigung("A", 2_330_000_000, 2_330_003_000, 2700, "digital")             # nicht in OE
    bp.ORT.land, bp.ORT.region = "K", 2
    assert bp.genehmigung("A", 222_100_000, 222_103_000, 2700, "digital") is None         # 1,25 m USA
    assert bp.genehmigung("A", 2_350_000_000, 2_350_003_000, 2700, "digital")             # 2310–2390 nicht


def test_klasse_e_naeherung_und_sperre():
    assert _bewertung("ON", 1, "E", 7_074_000) == (True, "")                     # Belgien Klasse B: 40 m
    assert _bewertung("OE", 1, "E", 21_074_000) == (True, "")                    # ÖVSV-Novizenbänder
    assert _bewertung("OE", 1, "E", 50_313_000)[1]
    assert _bewertung("F", 1, "E", 3_573_000)[1]                                  # nur Empfang
    assert _bewertung("JA", 3, "A", 7_041_000)[0] is False


def test_hinweis_in_der_statuszeile(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.station.klasse = "F/DO6SJR", "JN18", "E"
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    assert "no guest privileges for CEPT novices" in f._ort_text
    f.close()
