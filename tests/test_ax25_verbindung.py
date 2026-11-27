"""AX.25 verbindungsorientiert: zwei Stationen über einen (verlustbehafteten) Kanal, Aufbau, Daten, Abbau."""

import pytest

from hamtoolbox.modi.packet import ax25
from hamtoolbox.modi.packet import verbindung as vb


class Uhr:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _paar(verlust=lambda r: False, annehmen=True):
    uhr = Uhr()
    unterwegs = []
    empfangen = {"A": bytearray(), "B": bytearray()}
    meldungen = {"A": [], "B": []}

    def kanal(rahmen):          # über HDLC-Bytes: Kodierung und Lesen wie auf der Funkstrecke
        for r in rahmen:
            roh = r.kodieren()
            if not verlust(r):
                unterwegs.append(ax25.rahmen_lesen(roh))

    a = vb.Verbindung("DO6SJR-1", kanal, empfangen["A"].extend, meldungen["A"].append, jetzt=uhr)
    b = vb.Verbindung("DL1ABC", kanal, empfangen["B"].extend, meldungen["B"].append, jetzt=uhr, annehmen=annehmen)

    def laufen(sekunden=30.0):
        ende = uhr.t + sekunden
        while uhr.t < ende:
            while unterwegs:
                r = unterwegs.pop(0)
                a.empfangen(r)
                b.empfangen(r)
            a.takt()
            b.takt()
            uhr.t += 0.25
    return a, b, laufen, empfangen, meldungen


def test_aufbau_daten_abbau():
    a, b, laufen, empfangen, meldungen = _paar()
    a.verbinden("DL1ABC")
    laufen(2)
    assert a.zustand == b.zustand == vb.VERBUNDEN and str(b.gegen) == "DO6SJR-1"
    text = ("Hallo aus HAM Operator Toolbox! " * 40).encode()                    # 800 Bytes: 7 I-Rahmen, Fenster 4
    a.schreiben(text)
    b.schreiben(b"Antwort\r")
    laufen(10)
    assert bytes(empfangen["B"]) == text and bytes(empfangen["A"]) == b"Antwort\r"
    assert a.unquittiert == 0 and b.unquittiert == 0
    a.trennen()
    laufen(2)
    assert a.zustand == b.zustand == vb.GETRENNT
    assert any("Connected" in m for m in meldungen["B"]) and any("disconnected" in m for m in meldungen["B"])


def test_verluste_werden_wiederholt():
    zaehler = {"n": 0}

    def verlust(r):              # jeder dritte I-Rahmen und jede zweite Quittung geht verloren
        zaehler["n"] += 1
        return (vb.art(r.steuer) == "I" and zaehler["n"] % 3 == 0) or (vb.art(r.steuer) == "RR" and zaehler["n"] % 2 == 0)
    a, b, laufen, empfangen, _ = _paar(verlust)
    a.verbinden("DL1ABC")
    laufen(20)
    assert a.zustand == vb.VERBUNDEN
    text = bytes(range(256)) * 4
    a.schreiben(text)
    laufen(300)
    assert bytes(empfangen["B"]) == text and a.unquittiert == 0


def test_ablehnung_und_keine_antwort():
    a, b, laufen, _, meldungen = _paar(annehmen=False)
    a.verbinden("DL1ABC")
    laufen(2)
    assert a.zustand == vb.GETRENNT and any("rejects" in m for m in meldungen["A"])
    a2, _b2, laufen2, _, m2 = _paar(verlust=lambda r: True)
    a2.verbinden("DL1ABC")
    laufen2(a2.einst.t1_s * (a2.einst.n2 + 1))
    assert a2.zustand == vb.GETRENNT and any("given up" in m for m in m2["A"])


def test_kommando_und_antwortbits():
    r = ax25.Rahmen(ax25.Adresse("DL1ABC"), ax25.Adresse("DO6SJR", 1), [], b"", vb.UA | vb.PF, None, False)
    roh = r.kodieren()
    assert roh[6] & 0x80 == 0 and roh[13] & 0x80                  # Antwort: C-Bit in der Quelle
    g = ax25.rahmen_lesen(roh)
    assert not g.befehl and vb.art(g.steuer) == "UA" and vb.beschreibung(g) == "UA F"
    s = ax25.rahmen_lesen(ax25.Rahmen(ax25.Adresse("DL1ABC"), ax25.Adresse("DO6SJR"), [], b"x", 0x22, 0xF0).kodieren())
    assert s.befehl and vb.art(s.steuer) == "I" and s.info == b"x" and "N(S)=1 N(R)=1" in vb.beschreibung(s)


def test_terminal_zwischen_zwei_arbeitsplaetzen():
    """Zwei Packet-Arbeitsplätze, deren Aussendungen beim jeweils anderen ankommen: Verbinden, Text, Trennen."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hamtoolbox.ui.packet_ansicht import PacketAnsicht
    uhr = Uhr()
    a, b = PacketAnsicht(), PacketAnsicht()
    a.eigen, b.eigen = "DO6SJR", "DL1ABC"
    a.ssid.setValue(1)
    b.ssid.setValue(0)
    for x in (a, b):
        x.verbindung.jetzt = uhr
    unterwegs = []
    a.senden.connect(lambda rahmen: unterwegs.extend((b, r) for r in rahmen))
    b.senden.connect(lambda rahmen: unterwegs.extend((a, r) for r in rahmen))

    def laufen(s):
        ende = uhr.t + s
        while uhr.t < ende:
            while unterwegs:
                ziel, r = unterwegs.pop(0)
                ziel.rahmen(ax25.rahmen_lesen(r.kodieren()))
            a.verbindung.takt()
            b.verbindung.takt()
            uhr.t += 0.25
    a.v_gegen.setText("DL1ABC")
    a._verbinden()
    laufen(2)
    assert b.verbindung.zustand == vb.GETRENNT                       # Anrufe annehmen ist aus: DM
    assert "rejects" in a.terminal.toPlainText()
    b.v_annehmen.setChecked(True)
    a._verbinden()
    laufen(2)
    assert a.verbindung.zustand == b.verbindung.zustand == vb.VERBUNDEN and b.v_eingabe.isEnabled()
    a.v_eingabe.setText("Hallo Bernd")
    a._v_senden()
    laufen(3)
    assert "Hallo Bernd" in b.terminal.toPlainText() and "Hallo Bernd" in a.terminal.toPlainText()
    assert any(a.liste.item(z, 5).text().startswith("RR") for z in range(a.liste.rowCount()))     # Monitor
    a.verbindung.trennen()
    laufen(2)
    assert b.verbindung.zustand == vb.GETRENNT and "disconnected" in b.terminal.toPlainText()
