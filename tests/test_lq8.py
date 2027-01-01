"""LQ8: Töne gegen die Referenznachrichten von lq_lib, Dekodierung mit Rauschen, QSO mit vier Aussendungen, Oberfläche."""

import json
from pathlib import Path

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import ftx, lq8, sender
from hamtoolbox.modi.ablauf import Dekodierer, Slot
from hamtoolbox.modi.qso import QsoAblauf

REFERENZ = json.loads((Path(__file__).parent / "daten" / "lq8_referenz.json").read_text(encoding="utf-8"))["nachrichten"]


def _slot(signale, rng=None):
    """Slot mit Signalen (Text, Hz, S/N in 2500 Hz, Zeitversatz) und Rauschen der Leistung 1."""
    y = (rng or np.random.default_rng(3)).normal(0, 1, 180_000)
    for text, f, snr, dt in signale:
        x = np.sin(ba.phase12(text, "LQ8") + 2 * np.pi * f * np.arange(int(12.64 * 12_000)) / 12_000)
        k = int((0.5 + dt) * 12_000)
        y[k:k + len(x)] += np.sqrt(2 * 10 ** (snr / 10) * 2500 / 6000) * x
    return y


def _gelesen(text, f=1000.0, snr=-5):
    from hamtoolbox.modi.ftx import Dekodierung
    d = lq8.Lq8Decoder().dekodiere(_slot([(text, f, snr, 0.0)]), "DL1ABC", "")
    assert len(d) == 1 and isinstance(d[0], Dekodierung)
    return d[0]


def test_toene_wie_referenz():
    assert len(REFERENZ) == 49
    for r in REFERENZ:
        assert "".join(map(str, lq8.kodiere(r["text"])[0])) == r["toene"], r["text"]


def test_eckdaten():
    assert (ba.periode("LQ8"), ba.dauer("LQ8"), ba.bandbreite("LQ8"), ba.startversatz("LQ8")) == (15.0, 12.64, 50.0, 0.5)
    assert ba.bekannt("LQ8") and ba.gueltig("LQ8") and ba.art("LQ8") == "digital"


def test_nicht_sendbar():
    with pytest.raises(ValueError, match="too long"):
        lq8.toene("TNX 73 GL STEFAN AND SO ON")
    with pytest.raises(ValueError, match="DX Call"):
        lq8.toene("<DX> DO6SJR JO31 -10")


def test_mehrere_signale_mit_rauschen():
    d = lq8.Lq8Decoder().dekodiere(_slot([("CQ DL1ABC JO62", 700.0, -15, 0.2), ("DL1ABC DO6SJR JO31 -12", 1234.0, -10, -0.1),
                                          ("DO6SJR DL1ABC R-07", 2700.0, -18, 1.0)]))
    nach = {x.text: x for x in d}
    assert set(nach) == {"CQ DL1ABC JO62", "DL1ABC DO6SJR JO31 -12", "DO6SJR DL1ABC R-07"}
    a = nach["DL1ABC DO6SJR JO31 -12"]
    assert (a.sender, a.gerufen, a.locator, a.art) == ("DO6SJR", "DL1ABC", "JO31", "call")
    assert abs(a.freq_hz - 1234) < 1.5 and abs(a.dt + 0.1) < 0.05 and abs(a.snr_db + 10) <= 2
    assert abs(nach["DO6SJR DL1ABC R-07"].dt - 1.0) < 0.05
    assert nach["CQ DL1ABC JO62"].sender == "DL1ABC"


def test_schwelle_und_keine_falschen():
    rng = np.random.default_rng(11)
    dek = lq8.Lq8Decoder()
    treffer = sum(any(x.text == "CQ DL1ABC JO62" for x in dek.dekodiere(_slot([("CQ DL1ABC JO62", 900 + 31.7 * i, -20, 0.0)], rng)))
                  for i in range(10))
    assert treffer >= 9
    assert not any(dek.dekodiere(rng.normal(0, 1, 180_000)) for _ in range(10))


def test_streuwert_wird_mit_gehoertem_ruf_aufgeloest():
    dek = lq8.Lq8Decoder()
    text = "DL1ABC/P DO6SJR JO31 -10"                          # Ruf mit Zusatz wird als Streuwert gesendet
    assert dek.dekodiere(_slot([(text, 1000.0, 0, 0.0)]))[0].text.startswith("<ce247a> DO6SJR")
    dek.dekodiere(_slot([("CQ DL1ABC/P JO62", 1000.0, 0, 0.0)]))
    d = dek.dekodiere(_slot([(text, 1000.0, 0, 0.0)]))[0]
    assert d.text == "<DL1ABC/P> DO6SJR JO31 -10" and d.gerufen == "DL1ABC/P"


def test_sendeweg_bis_dekodierer():
    w = sender.Wellenform(sender.Auftrag("CQ DO6SJR JO31", "LQ8", 0.0, 1500.0, 0.0, snr_db=-5), 12_000, 1500.0)
    slot = np.zeros(180_000, np.complex64)
    slot[6_000:6_000 + w.n] = w.abschnitt(0, w.n)
    erg = []
    Dekodierer(erg.append)._dekodiere(Slot("LQ8", 0.0, slot, 180_000, 180_000))
    assert [d.text for d in erg[0].dekodierungen] == ["CQ DO6SJR JO31"]
    assert abs(erg[0].dekodierungen[0].dt) < 0.05


def test_qso_mit_vier_aussendungen():
    """Zwei Stationen, jede Nachricht durch Kodierer, Rauschen und Dekodierer."""
    a, b = (QsoAblauf(r, loc, lq8=True, senden_an=True) for r, loc in (("DL1ABC", "JO62"), ("DO6SJR", "JO31")))
    assert a.aktueller_text == "CQ DL1ABC JO62"
    b.anrufen(_gelesen(a.aktueller_text), 15.0, 14_084_000)
    assert b.aktueller_text.startswith("DL1ABC DO6SJR JO31 -")
    a.nach_aussendung()
    assert a.auf_dekodierungen([_gelesen(b.aktueller_text)], 30.0, 14_084_000)
    assert a.qso.dx == "DO6SJR" and a.qso.dx_locator == "JO31" and a.aktueller_text.startswith("DO6SJR DL1ABC R-")
    a.nach_aussendung()
    assert not a.fertig                                          # erst mit dem 73 vollständig
    assert b.auf_dekodierungen([_gelesen(a.aktueller_text)], 45.0, 14_084_000)
    assert b.aktueller_text == "DL1ABC DO6SJR 73" and not b.fertig
    b.nach_aussendung()
    assert b.fertig and not b.senden_an
    assert a.auf_dekodierungen([_gelesen("DL1ABC DO6SJR 73")], 60.0, 14_084_000)
    assert a.fertig and not a.senden_an and a.tx == 5
    assert a.qso.rst_empfangen == b.qso.rst_gesendet and b.qso.rst_empfangen == a.qso.rst_gesendet
    # 73 nicht gehört: die Gegenstation wiederholt ihren Rapport, das 73 wird nochmals gesendet, aber nicht neu geloggt
    b.log_erledigt()
    b.auf_dekodierungen([_gelesen("DO6SJR DL1ABC R-05")], 75.0, 14_084_000)
    assert b.tx == 4
    b.nach_aussendung()
    assert not b.fertig
    # nächster Anrufer auf den folgenden CQ
    a.log_erledigt()
    assert a.auf_dekodierungen([_gelesen("DL1ABC K1ABC FN42 -11")], 90.0, 14_084_000)
    assert a.qso.dx == "K1ABC" and a.tx == 2 and not a.fertig


def test_antwort_an_zwei_stationen_und_fremde_nachrichten():
    b = QsoAblauf("DO6SJR", "JO31", lq8=True)
    b.anrufen(_gelesen("CQ DL1ABC JO62"), 0.0, 14_084_000)
    assert not b.auf_dekodierungen([_gelesen("K1ABC DL1ABC R-05"), _gelesen("DO6SJR PA3XYZ JO22 -05")], 15.0, 0.0)
    assert not b.auf_dekodierungen([_gelesen("DO6SJR DL1ABC 73")], 15.0, 0.0) and not b.fertig
    dek = lq8.Lq8Decoder()
    d = dek.dekodiere(_slot([("<K1ABC> R+02 <DO6SJR> R-07 <DL1ABC>", 1000.0, 0, 0.0)]), "DO6SJR", "DL1ABC")
    assert d[0].sender == "DL1ABC" and b.auf_dekodierungen(d, 30.0, 0.0)
    assert b.tx == 4 and b.qso.rst_empfangen == "-07"


def test_adif_logdienste_baender():
    from hamtoolbox.dienste import adif, baender, logserver
    from hamtoolbox.ui.kopfleiste import familie
    assert adif._adif_modus("LQ8") == ("MFSK", "LQ8") and familie("LQ8") == "LQ8"
    satz = {"CALL": "DL1ABC", "MODE": "MFSK", "SUBMODE": "LQ8"}
    assert logserver._modus_fuer("lotw", satz)["MODE"] == logserver._modus_fuer("qrz", satz)["MODE"] == "DATA"
    assert "SUBMODE" not in logserver._modus_fuer("eqsl", satz) and logserver._modus_fuer("clublog", satz) == satz
    assert satz == {"CALL": "DL1ABC", "MODE": "MFSK", "SUBMODE": "LQ8"}
    ft4 = {"MODE": "MFSK", "SUBMODE": "FT4"}
    assert all(logserver._modus_fuer(d, ft4) is ft4 for d in ("lotw", "qrz", "eqsl"))
    lq = [b for b in baender.lade_text(baender.vorlage_text()) if b.modus == "LQ8"]
    assert [b.dial_hz for b in lq] == [7_084_000, 10_146_000, 14_084_000, 18_106_000, 21_084_000, 24_925_000, 28_084_000]
    for b in lq:
        assert sender.sendebewertung(b, "A") == (True, ""), b.name


def test_phase_wie_ft8_formung():
    ph = ba.phase12("CQ HB9IPH JN47", "LQ8")
    assert len(ph) == 79 * 1920
    f = np.diff(ph) * 12_000 / (2 * np.pi) / 6.25
    mitten = [round(f[i * 1920 + 900:i * 1920 + 1020].mean()) for i in range(1, 78)]
    assert mitten == [int(c) for c in REFERENZ[0]["toene"][1:78]]


def test_bedienung_und_log(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from test_kopfleiste import _fenster

    from hamtoolbox.modi.ablauf import SlotErgebnis
    app, f = _fenster()
    b = f.bedienung
    try:
        b.setze_tx_index(1)
        assert f.kopf.abstimmen("LQ8", 14_084_000) and f.qso.lq8
        assert [not t.isHidden() for t in b.tx_text] == [True, False, True, False, True, True] and b.contest.isHidden()
        assert b.tx_index == 5 and b.tx_text[5].text() == "CQ DO6SJR JO31"
        geloggt = []
        monkeypatch.setattr(f, "_loggen", lambda: geloggt.append(f.qso.qso.dx))
        for text in ("DO6SJR DL1ABC JO62 -11", "DO6SJR DL1ABC 73"):
            f._ergebnis(SlotErgebnis("LQ8", 30.0, [_gelesen(text)], 0.1, 0.0, 1.0))
            QApplication.processEvents()
            if text.endswith("-11"):
                assert b.tx_index == 2 and b.tx_text[2].text().startswith("DL1ABC DO6SJR R") and not geloggt
        assert geloggt == ["DL1ABC"] and b.tx_index == 5
        f.kopf.abstimmen("FT8", 14_074_000)
        assert not any(t.isHidden() for t in b.tx_text) and not b.contest.isHidden() and not f.qso.lq8
        assert b.tx_text[0].text() == "DL1ABC DO6SJR JO31"
    finally:
        f.close()
