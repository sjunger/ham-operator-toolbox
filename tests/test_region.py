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
    bp.ORT.land = "OE"                                                                  # OE/DO6SJR
    assert sender.sendebewertung(Band("80 m", "FT8", 3_573_000), "E") == (True, "")     # ÖVSV: 3,5–3,8
    assert sender.sendebewertung(b, "E")[1]                                             # 40 m nicht für Novizen
    bp.ORT.land = "ON"
    assert sender.sendebewertung(b, "N")[1]                                             # N: keine CEPT-Entsprechung
    assert bp.pruefen("A", 7_074_000, 7_077_000, 2_700, "digital") is None
    assert bp.pruefen("A", 7_000_000, 7_003_000, 2_700, "digital")                      # Bandplan gilt weiter


def test_bandplaene_region_2_und_3():
    bp.ORT.land, bp.ORT.region = "K", 2
    assert sender.sendebewertung(Band("40 m", "FT8", 7_074_000), "A") == (True, "")
    assert bp.pruefen("A", 7_250_000, 7_252_700, 2_700, "sprache") is None                # 40 m bis 7,3 MHz
    assert bp.pruefen("A", 144_390_000 - 6_000, 144_390_000 + 6_000, 11_000, "digital") is None   # APRS 144,390
    assert bp.pruefen("A", 432_174_000, 432_177_000, 50, "digital")                      # 432,1–432,3: CW, SSB
    assert sicherheit.amateurband(7_250_000) and sicherheit.amateurband(447_000_000)
    assert bp.pruefen("N", 14_074_000, 14_077_000, 50, "digital")                        # N: keine CEPT
    bp.ORT.land, bp.ORT.region = "VK", 3
    assert bp.pruefen("A", 7_250_000, 7_252_700, 2_700, "sprache")                       # Region 3: bis 7,2 MHz
    assert bp.pruefen("A", 14_200_000, 14_202_700, 2_700, "digital")                     # 14,112–14,35: CW, Phone
    assert bp.pruefen("A", 14_074_000, 14_077_000, 50, "digital") is None
    assert sicherheit.amateurband(447_000_000) is None
    bp.ORT.land, bp.ORT.region = "DL", 1
    assert sicherheit.amateurband(7_250_000) is None


def test_gastland_aus_praefix_ohne_cty():
    from hamtoolbox.dienste import baender as bd
    assert bd.land_ersatz("ON/DO6SJR")[0] == "ON" and bd.land_ersatz("DO6SJR/ON")[0] == "ON"
    assert bd.land_ersatz("DO6SJR/P") == ("DL", "EU") and bd.land_ersatz("PD/DO6SJR")[0] == "PA"


def test_log_knopf_von_hand(monkeypatch):
    """Knopf „Log“: QSO ohne 73 loggen, Werte aus DX Call/Grid/Rapport, nur nach Bestätigung im Dialog."""
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui import hauptfenster as hf
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "20 m|FT8"
    f = hf.Hauptfenster(e, ntp_pruefen=False)
    gesehen, eingetragen = [], []
    monkeypatch.setattr(hf.LogDialog, "exec", lambda self: gesehen.append(self) or 1)
    monkeypatch.setattr(hf.LogDialog, "qso", lambda self: "QSO")
    monkeypatch.setattr(f, "_qso_eintragen", eingetragen.append)
    f._loggen_von_hand()
    assert not gesehen                                    # ohne DX Call kein Dialog
    f.bedienung.dx_ruf.setText("K1ABC")
    f.bedienung.dx_loc.setText("FN31")
    f.bedienung.rapport.setValue(-7)
    f.bedienung.log_qso.click()
    assert len(gesehen) == 1 and eingetragen == ["QSO"]
    f.close()
