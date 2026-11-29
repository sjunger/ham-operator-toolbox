"""Kopfzeile der Arbeitsplätze: schon beim Bandwechsel ohne Empfang das Band beschreiben (nicht „Choose a band …“)."""

import pytest


@pytest.fixture(scope="module")
def fenster():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31JF"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    yield f
    f.close()


@pytest.mark.parametrize("modus, ansicht, erwartet", [
    ("HELL", "hell", "HELL"), ("PSK31", "klartext", "PSK31"), ("RTTY", "klartext", "RTTY"),
    ("Olivia", "klartext", "OLIVIA"), ("Listen", "hoera", "Listen"), ("FreeDV", "freedv", "FreeDV"),
    ("M17", "m17a", "M17"), ("APRS/Packet", "packet", "Packet"),
])
def test_kopfzeile_ohne_empfang(fenster, modus, ansicht, erwartet):
    f = fenster
    f.kopf.modus.setCurrentText(modus)
    b = f.kopf.aktuelles_band
    assert b is not None
    text = getattr(f, ansicht).kopf.text()
    assert not text.startswith("Choose")
    assert erwartet.upper() in text.upper()
    assert text.endswith("– start RX")
    if modus != "Listen":                                   # Hören: Filterbreite statt Dial
        assert f"{b.dial_hz / 1e6:.4f}" in text
