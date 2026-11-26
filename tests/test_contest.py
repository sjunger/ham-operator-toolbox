"""Contest-Austausch beim QSO: Nachrichten EU VHF und WW Digi, Auto Seq, laufende Nummern, ADIF-Felder, Cabrillo."""

import numpy as np
import pytest

from hamtoolbox.dienste import adif, cabrillo
from hamtoolbox.modi import ftx
from hamtoolbox.modi.qso import QsoAblauf


def _dek(text, snr=-8, f=1500.0):
    w = [x.strip("<>") for x in text.split()]
    sender = w[2] if w[0] == "CQ" and len(w) > 3 else w[1]          # „CQ TEST DO6SJR JO31“
    return ftx.Dekodierung(snr, 0.1, f, "", 0, 0.0, sender, "", "", "", text)


def _qso_durchspielen(art):
    """Zwei Stationen im Contest-Betrieb: A ruft CQ, B antwortet; Texte gehen wechselseitig hin und her."""
    a = QsoAblauf("DO6SJR", "JO31JF", contest=art, naechste_nr=12)
    b = QsoAblauf("PA3XYZ", "JO22DB", contest=art, naechste_nr=7)
    a.cq()
    b.anrufen(_dek(a.aktueller_text), 0.0, 14.074e6)          # B ruft A auf dessen CQ (Tx1)
    verlauf = [a.aktueller_text, b.aktueller_text]
    sender, empf = b, a
    for _ in range(8):
        empf.auf_dekodierungen([_dek(sender.aktueller_text)], 0.0, 14.074e6)
        sender.nach_aussendung()
        verlauf.append(empf.aktueller_text)
        sender, empf = empf, sender
        if a.fertig and b.fertig:
            break
    return a, b, verlauf


def test_eu_vhf_austausch_und_nummern():
    a, b, verlauf = _qso_durchspielen("eu_vhf")
    assert "<DO6SJR> <PA3XYZ> 590007 JO22DB" in verlauf or "<PA3XYZ> <DO6SJR> 590012 JO31JF" in verlauf
    assert a.fertig and b.fertig
    assert (a.qso.stx, a.qso.srx, a.qso.dx_locator) == ("012", "0007", "JO22DB")
    assert (b.qso.stx, b.qso.srx, b.qso.dx_locator) == ("007", "0012", "JO31JF")
    assert a.texte()[5] == "CQ TEST DO6SJR JO31"


def test_ww_digi_austausch():
    a, b, verlauf = _qso_durchspielen("ww_digi")
    assert a.fertig and b.fertig
    assert a.qso.dx_locator == "JO22" and b.qso.dx_locator == "JO31"
    assert any(t.endswith("R JO22") or t.endswith("R JO31") for t in verlauf)
    assert a.texte()[5] == "CQ WW DO6SJR JO31"


def test_eu_vhf_nachricht_ueber_libftx():
    text = "<DO6SJR> <PA3XYZ> R 570123 JO22DB"
    x = np.sin(ftx.gfsk_phase(ftx.toene(text, "FT8"), "FT8", 1200.0, 12_000))
    per = np.zeros(15 * 12_000)
    per[6000:6000 + len(x)] = x[:len(per) - 6000]
    d = ftx.FtxDecoder()
    d.dekodiere(np.sin(ftx.gfsk_phase(ftx.toene("DO6SJR PA3XYZ JO22", "FT8"), "FT8", 1200.0, 12_000)), "FT8")
    e = d.dekodiere(per + np.random.default_rng(1).normal(0, 0.05, len(per)), "FT8", eigen="DO6SJR", gegen="PA3XYZ")
    assert [x.text for x in e] == [text]
    q = QsoAblauf("DO6SJR", "JO31JF", contest="eu_vhf", naechste_nr=5)
    q.tx, q.qso.dx = 1, "PA3XYZ"
    q.auf_dekodierungen(e, 0.0, 144.2e6)
    assert (q.tx, q.qso.srx, q.qso.rst_empfangen, q.qso.dx_locator) == (3, "0123", "57", "JO22DB")


def test_adif_contest_und_satellit():
    q = adif.Qso("PA3XYZ", "FT8", 2400.05e6, 0, 60, stx="012", srx="0007", contest_id="EU-VHF", darc_dok="",
                 my_darc_dok="r19", prop_mode="SAT", sat_name="QO-100", sat_mode="SX", freq_rx_hz=10489.55e6,
                 extra={"ANT_AZ": "152.3", "MS_SHOWER": "Geminiden"})
    r = adif.lesen_text(adif.kopf() + adif.datensatz(q))[0]
    assert (r["STX"], r["SRX"], r["CONTEST_ID"], r["MY_DARC_DOK"]) == ("012", "0007", "EU-VHF", "R19")
    assert (r["PROP_MODE"], r["SAT_NAME"], r["BAND"], r["BAND_RX"]) == ("SAT", "QO-100", "13cm", "3cm")
    assert r["ANT_AZ"] == "152.3" and r["MS_SHOWER"] == "Geminiden"
    assert "3.1.7" in adif.kopf()


def test_cabrillo_mit_dok():
    satz = {"CALL": "DL2XYZ", "QSO_DATE": "20261126", "TIME_ON": "1000", "BAND": "80m", "FREQ": "3.573",
            "MODE": "FT8", "RST_SENT": "-10", "RST_RCVD": "-12", "DARC_DOK": "K03", "MY_DARC_DOK": "R19"}
    erg = cabrillo.erzeugen([satz], "DO6SJR", "JO31JF", cabrillo.CabrilloVorgabe(contest="DARC-WAG", austausch="rst_dok"))
    zeile = [z for z in erg.text.splitlines() if z.startswith("QSO:")][0]
    assert "R19" in zeile and "K03" in zeile and not erg.warnungen[1:]


@pytest.fixture
def fenster(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui import hauptfenster as hf
    QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.station.dok = "DO6SJR", "JO31jf", "R19"
    e.sitzung.band = "20 m|FT8"
    f = hf.Hauptfenster(e, ntp_pruefen=False)
    yield hf, f, e
    f.close()


def test_bedienung_contest_und_log(fenster, monkeypatch):
    hf, f, e = fenster
    f.bedienung.contest.setCurrentIndex(f.bedienung.contest.findData("eu_vhf"))
    f.bedienung.nummer.setValue(41)
    assert f.qso.contest == "eu_vhf" and e.contest.contest_id == "EU-VHF"
    f.bedienung.dx_ruf.setText("PA3XYZ")
    assert f.bedienung.tx_text[1].text() == "<PA3XYZ> <DO6SJR> 590041 JO31JF"
    gesehen = []
    monkeypatch.setattr(hf.LogDialog, "exec", lambda self: gesehen.append(self) or 1)
    monkeypatch.setattr(f, "_qso_eintragen", lambda q: None)
    f._loggen_von_hand()
    d = gesehen[0]
    assert (d.stx.text(), d.contest_id.text(), d.eigener_dok.text()) == ("041", "EU-VHF", "R19")
    assert d.qso().stx == "041" and f.bedienung.nummer.value() == 42          # Nummer verbraucht


def test_log_vorgaben_qo100_und_msk(fenster, monkeypatch):
    hf, f, e = fenster
    from hamtoolbox.dienste.baender import Band
    b = Band("QO-100", "FT8", 10_489_540_000, lo_hz=10_057_000_000, sende_versatz_hz=8_089_500_000)
    monkeypatch.setattr(type(f.kopf), "aktuelles_band", property(lambda self: b))
    v = f._log_vorgaben("FT8")
    assert (v.prop_mode, v.sat_name, v.sat_mode) == ("SAT", "QO-100", "SX")
    assert 2.4e9 < v.freq_tx_hz < 2.45e9 and 10.4895e9 < v.freq_rx_hz < 10.49e9
    monkeypatch.setattr(type(f.kopf), "aktuelles_band", property(lambda self: Band("2 m", "MSK144", 144_360_000)))
    assert f._log_vorgaben("MSK144").prop_mode == "MS"
    d = hf.LogDialog(f.qso.qso, "MSK144", "DO6SJR", "JO31JF", f, f._log_vorgaben("MSK144"))
    d.ruf.setText("PA3XYZ")
    d.loc.setText("JO22DB")
    q = d.qso()
    assert q.prop_mode == "MS" and int(q.extra["DISTANCE"]) > 100
