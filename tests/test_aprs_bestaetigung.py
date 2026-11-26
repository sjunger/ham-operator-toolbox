"""APRS-Bestätigungen: Nachrichten an mich mit ack beantworten, eigene bis zur Bestätigung wiederholen."""

import pytest

from hamtoolbox.modi.packet import aprs, ax25


@pytest.fixture
def ansicht():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.ui.packet_ansicht import PacketAnsicht
    a = PacketAnsicht()
    a.eigen = "DO6SJR"
    a.ssid.setValue(7)
    gesendet = []
    a.senden.connect(lambda rahmen: gesendet.extend(aprs.auswerten(r.info) for r in rahmen))
    return a, gesendet


def _von(quelle, info):
    return ax25.ui_rahmen(quelle, aprs.TOCALL, "", info)


def test_ack_nur_mit_haken_und_genauer_ssid(ansicht):
    a, gesendet = ansicht
    a.rahmen(_von("DL1ABC-9", aprs.nachricht("DO6SJR-7", "Hallo", "12")))
    assert gesendet == []                                         # ohne Haken: nichts senden
    a.auto_ack.setChecked(True)
    a.rahmen(_von("DL1ABC-9", aprs.nachricht("DO6SJR-7", "Hallo", "12")))
    assert [(g.art, g.an, g.text) for g in gesendet] == [("Bestätigung", "DL1ABC-9", "ack12")]
    a.rahmen(_von("DL1ABC-9", aprs.nachricht("DO6SJR-5", "andere SSID", "13")))
    a.rahmen(_von("DL1ABC-9", aprs.nachricht("DO6SJR-7", "ohne Nummer")))
    assert len(gesendet) == 1


def test_wiederholen_bis_bestaetigt(ansicht):
    a, gesendet = ansicht
    a.auto_ack.setChecked(True)
    a.an.setText("DL1ABC-9")
    a.nachricht.setText("Test")
    a._nachricht()
    assert len(gesendet) == 1 and gesendet[0].nummer == "1" and ("DL1ABC-9", "1") in a.offen
    t0 = a.offen[("DL1ABC-9", "1")][2]
    a._wiederholen(t0 - 1)
    assert len(gesendet) == 1                                     # noch nicht fällig
    a._wiederholen(t0 + 1)
    assert len(gesendet) == 2 and "Wiederholung 1" in a.zustand.text()
    a.rahmen(_von("DL1ABC-9", aprs.nachricht("DO6SJR-7", "ack1")))
    assert not a.offen and "bestätigt ✓" in a.zustand.text()
    # ohne Bestätigung: nach drei Wiederholungen aufgeben
    a.nachricht.setText("Noch einer")
    a._nachricht()
    t = a.offen[("DL1ABC-9", "2")][2]
    for _ in range(10):
        t += 1000
        a._wiederholen(t)
    assert not a.offen and "aufgegeben" in a.zustand.text() and len(gesendet) == 2 + 1 + 3
