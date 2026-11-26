"""IARU-Region und Gastland (CEPT): Region aus dem Land, Prüfung je Ort."""

import pytest

from hamtoolbox.dienste.baender import Band
from hamtoolbox.geraete import bandplan as bp, sicherheit
from hamtoolbox.modi import sender


@pytest.fixture(autouse=True)
def ort():
    yield
    bp.ORT.land, bp.ORT.region = "DL", 1


def test_region_aus_land():
    assert [bp.region_aus(p, k) for p, k in (("DL", "EU"), ("K", "NA"), ("PY", "SA"), ("JA", "AS"), ("VK", "OC"),
                                              ("UA9", "AS"), ("4X", "AS"), ("KH6", "OC"), (None, None))] == \
        [1, 2, 2, 3, 3, 1, 1, 2, 1]


def test_gastland_cept_und_klassen():
    b = Band("40 m", "FT8", 7_074_000)
    assert sender.sendebewertung(b, "E") == (True, "Klasse E darf hier nicht senden")      # DL: AFuV
    bp.ORT.land = "ON"                                                                  # ON/DO6SJR
    assert sender.sendebewertung(b, "E") == (True, "")                                  # CEPT im Gastland
    assert sender.sendebewertung(b, "N")[1]                                             # N: keine CEPT-Entsprechung
    assert bp.pruefen("E", 7_074_000, 7_077_000, 2_700, "digital") is None
    assert bp.pruefen("E", 7_000_000, 7_003_000, 2_700, "digital")                      # Bandplan gilt weiter


def test_region_ohne_bandplan_nur_empfang():
    bp.ORT.land, bp.ORT.region = "K", 2
    ok, grund = sender.sendebewertung(Band("40 m", "FT8", 7_074_000), "A")
    assert ok and "Region 2" in grund
    assert bp.pruefen("A", 7_074_000, 7_077_000, 2_700, "digital")
    assert sicherheit.amateurband(7_250_000) and sicherheit.amateurband(147_000_000)     # Region-2-Bandgrenzen
    bp.ORT.region = 1
    assert sicherheit.amateurband(7_250_000) is None


def test_gastland_aus_praefix_ohne_cty():
    from hamtoolbox.dienste import baender as bd
    assert bd.land_ersatz("ON/DO6SJR")[0] == "ON" and bd.land_ersatz("DO6SJR/ON")[0] == "ON"
    assert bd.land_ersatz("DO6SJR/P") == ("DL", "EU") and bd.land_ersatz("PD/DO6SJR")[0] == "PA"
