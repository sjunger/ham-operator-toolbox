"""JS8: Modem (libjs8c), Varicode gegen das Original (Referenzdaten aus JS8Call) und Protokoll."""

import json
from pathlib import Path

import numpy as np
import pytest

from hamtoolbox.modi.js8 import modem, protokoll as p, varicode as v

REF = json.loads((Path(__file__).parent / "daten" / "js8_referenz.json").read_text("utf-8"))
SM = {0: "Normal", 1: "Fast", 2: "Turbo", 4: "Slow"}

braucht_lib = pytest.mark.skipif(not modem.verfuegbar(), reason="libjs8c nicht gebaut")


# ----------------------------------------------------------------------------------------------------- Varicode
def test_rahmen_bauen_wie_original():
    abw = []
    for f in REF["bauen"]:
        a = v.rahmen_bauen(f["eigen"], f["grid"], f["gewaehlt"], f["text"], bool(f["ident"]), bool(f["daten"]),
                           SM[f["submodus"]])
        if [[r.text, r.art] for r in a.rahmen] != f["rahmen"] or (a.an, a.befehl, a.zahl) != \
                (f["an"], f["befehl"], f["zahl"]):
            abw.append(f["text"])
    assert len(REF["bauen"]) > 300
    assert not abw


def test_entpacken_wie_original():
    abw = []
    for f in REF["entpacken"]:
        e = v.entpacken(f["rahmen"], f["bits"])
        if (e.rahmenart, e.heartbeat, e.alt, e.compound, e.gerichtet, e.extra, e.text) != \
                (f["art"], f["hb"], f["alt"], f["compound"], f["gerichtet"], f["extra"], f["text"]):
            abw.append(f["rahmen"])
    assert len(REF["entpacken"]) > 800
    assert not abw


def test_pruefsummen_und_snr():
    s = v.pruefsumme16("HELLO")
    assert len(s) == 3 and v.pruefsumme16_gueltig(s, "HELLO") and not v.pruefsumme16_gueltig(s, "HELL0")
    assert v.pruefsumme32_gueltig(v.pruefsumme32("TEST"), "TEST")
    assert (v.snr_text(-5), v.snr_text(7), v.snr_text(-15)) == ("-05", "+07", "-15")


def test_rufzeichen_packen_umkehrbar():
    for ruf in ("DL1ABC", "K1ABC", "W1AW", "3DA0AB", "G4ABC/P"):
        w, port = v.pack_rufzeichen(ruf)
        assert v.unpack_rufzeichen(w, port) == ruf
    assert v.unpack_grid(v.pack_grid("JO62")) == "JO62"


# -------------------------------------------------------------------------------------------------------- Modem
@braucht_lib
@pytest.mark.parametrize("sm", ["Normal", "Fast", "Turbo", "Slow"])
def test_modem_rundlauf_mit_rauschen(sm):
    rng = np.random.default_rng(3)
    a = v.rahmen_bauen("DL1ABC", "JO62", "", "K1ABC SNR?", submodus=sm)
    r = a.rahmen[0]
    x = modem.wellenform(modem.toene(r.text, r.art, sm), sm, 1200.0, rate=12_000)
    per = np.zeros(modem.SUBMODI[sm].periode_s * 12_000)
    per[:len(x)] = x[:len(per)]
    n0 = 0.5 / 10 ** (-10 / 10) / 2500              # −10 dB in 2500 Hz (Grenzen ≈ −19/−17/−14/−21 dB)
    e = modem.dekodiere(per + rng.normal(0, np.sqrt(n0 * 6000), len(per)), sm)
    assert [(d.rahmen, d.typ) for d in e] == [(r.text, r.art)]
    assert abs(e[0].freq_hz - 1200) < 2 and abs(e[0].dt) < 0.1


@braucht_lib
def test_costas_normal_wie_ft8_andere_geaendert():
    t = modem.toene("HB0DL1ABCDEF", 3, "Normal")
    assert list(t[:7]) == [4, 2, 5, 6, 1, 3, 0] == list(t[36:43]) == list(t[72:79])
    t = modem.toene("HB0DL1ABCDEF", 3, "Fast")
    assert list(t[:7]) == [0, 6, 2, 3, 5, 4, 1] and list(t[72:79]) == [2, 5, 0, 6, 4, 1, 3]
    with pytest.raises(ValueError):
        modem.toene("ZU KURZ", 0)


# ---------------------------------------------------------------------------------------------------- Protokoll
class _Uhr:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def _sende(von, grid, text, gewaehlt=""):
    f = p.Sendefolge(von, grid, p.Js8Einstellung())
    f.einreihen(p.Aussendung(text, gewaehlt=gewaehlt))
    aus = []
    while (x := f.naechster()):
        aus.append(x[0])
    return aus


def _uebertragen(rahmen, empf, uhr, off=1500, snr=-9):
    ev = []
    for r in rahmen:
        uhr.t += 15
        empf.empfangen(r.text, r.art, snr, off)
        ev += empf.verarbeiten()
    uhr.t += 1
    return ev + empf.verarbeiten()


def _station(ruf, uhr, **kw):
    return p.Protokoll(ruf, "FN31", p.Js8Einstellung(**kw), p.Postfach(None), uhr)


def test_abfragen_mit_autoantwort():
    uhr = _Uhr()
    k = _station("K1ABC", uhr, autoantwort=True, info="HACKRF 10 MW", status="QRV")
    for frage, antwort in (("K1ABC SNR?", "DL1ABC SNR -09"), ("K1ABC GRID?", "DL1ABC GRID FN31"),
                           ("K1ABC INFO?", "DL1ABC INFO HACKRF 10 MW"), ("K1ABC STATUS?", "DL1ABC STATUS QRV"),
                           ("K1ABC QUERY MSGS", "DL1ABC NO")):
        ev = _uebertragen(_sende("DL1ABC", "JO62", frage), k, uhr)
        a = [e for e in ev if e.art == "antwort"]
        assert [x.text for x in a] == [antwort] and a[0].sofort


def test_ohne_auto_nur_vorschlag_und_kein_allcall():
    uhr = _Uhr()
    k = _station("K1ABC", uhr, autoantwort=False)
    a = [e for e in _uebertragen(_sende("DL1ABC", "JO62", "K1ABC SNR?"), k, uhr) if e.art == "antwort"]
    assert a and not a[0].sofort
    a = [e for e in _uebertragen(_sende("W1AW", "FN31", "@ALLCALL SNR?"), k, uhr) if e.art == "antwort"]
    assert not a


def test_nachricht_mit_pruefsumme_ins_postfach(tmp_path):
    uhr = _Uhr()
    k = p.Protokoll("K1ABC", "FN31", p.Js8Einstellung(autoantwort=True), p.Postfach(tmp_path / "js8.json"), uhr)
    r = _sende("DL1ABC", "JO62", "K1ABC MSG HELLO FROM BERLIN")
    assert len(r) >= 2
    ev = _uebertragen(r, k, uhr)
    assert [e.text for e in ev if e.art == "antwort"] == ["DL1ABC ACK"]
    pf = p.Postfach(tmp_path / "js8.json")
    assert pf.ungelesen() == 1 and pf.eintraege[0]["params"]["TEXT"] == "HELLO FROM BERLIN"


def test_falsche_pruefsumme_verworfen():
    uhr = _Uhr()
    k = _station("K1ABC", uhr, autoantwort=True)
    r = _sende("DL1ABC", "JO62", "K1ABC MSG HELLO FROM BERLIN")
    falsch = v.rahmen_bauen("DL1ABC", "JO62", "", "HELLO FROM BERLIN ZZZ", nur_daten=True).rahmen
    for x in falsch:
        x.art &= ~v.JS8_ERSTER          # Fortsetzung der Nachricht, kein neuer Anfang
    ev = _uebertragen([r[0]] + falsch, k, uhr)
    assert not [e for e in ev if e.art in ("antwort", "postfach")]
    assert any(e.art == "hinweis" for e in ev)


def test_speichern_und_abholen():
    uhr = _Uhr()
    k = _station("K1ABC", uhr, autoantwort=True)
    ev = _uebertragen(_sende("DL1ABC", "JO62", "K1ABC MSG TO:W1AW TREFFEN 20 UHR"), k, uhr)
    assert [e.text for e in ev if e.art == "antwort"] == ["DL1ABC ACK"]
    ev = _uebertragen(_sende("W1AW", "FN31", "K1ABC QUERY MSGS"), k, uhr)
    assert [e.text for e in ev if e.art == "antwort"] == ["W1AW YES MSG ID 1"]
    ev = _uebertragen(_sende("W1AW", "FN31", "K1ABC QUERY MSG 1"), k, uhr)
    a = [e for e in ev if e.art == "antwort"]
    assert [x.text for x in a] == ["W1AW MSG TREFFEN 20 UHR FROM DL1ABC"]
    a[0].nach_senden()
    assert k.postfach.naechste_fuer("W1AW") == -1


def test_relais_ueber_zwei_stationen():
    uhr = _Uhr()
    k, w = _station("K1ABC", uhr, autoantwort=True), _station("W1AW", uhr, autoantwort=True)
    ev = _uebertragen(_sende("DL1ABC", "JO62", "K1ABC>W1AW HELLO"), k, uhr)
    weiter = [e.text for e in ev if e.art == "antwort"]
    assert weiter == ["W1AW>HELLO *DE* DL1ABC"]
    ev = _uebertragen(_sende("K1ABC", "FN31", weiter[0]), w, uhr)
    assert [e.text for e in ev if e.art == "antwort"] == ["K1ABC>DL1ABC ACK"]
    assert any(e.art == "gerichtet" and "HELLO" in e.text and e.an_mich for e in ev)


def test_compound_rufzeichen():
    uhr = _Uhr()
    k = _station("K1ABC", uhr, autoantwort=True)
    r = _sende("VE3/DL1ABC", "JO62", "K1ABC SNR?")
    assert len(r) == 2
    ev = _uebertragen(r, k, uhr)
    assert [e.text for e in ev if e.art == "antwort"] == ["VE3/DL1ABC SNR -09"]


def test_heartbeat_quittung_nur_mit_hb_betrieb():
    uhr = _Uhr()
    k = _station("K1ABC", uhr, autoantwort=True, hb_betrieb=True)
    ev = _uebertragen(_sende("DL1ABC", "JO62", "DL1ABC: HEARTBEAT JO62"), k, uhr)
    a = [e for e in ev if e.art == "antwort"]
    assert [x.text for x in a] == ["DL1ABC HEARTBEAT SNR -09"] and 500 <= a[0].offset < 1000 and a[0].sofort
    assert k.rufe["DL1ABC"].grid == "JO62"
    k2 = _station("K1ABC", uhr, autoantwort=True, hb_betrieb=False)
    assert not [e for e in _uebertragen(_sende("DL1ABC", "JO62", "HEARTBEAT JO62"), k2, uhr) if e.art == "antwort"]


def test_sperrliste_ohne_automatik():
    uhr = _Uhr()
    k = _station("K1ABC", uhr, autoantwort=True, sperrliste=["DL1ABC"])
    ev = _uebertragen(_sende("DL1ABC", "JO62", "K1ABC SNR?"), k, uhr)
    assert not [e for e in ev if e.art == "antwort"] and any(e.art == "gerichtet" for e in ev)


def test_sendefolge_markiert_ersten_und_letzten():
    r = _sende("DL1ABC", "JO62", "THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG")
    assert len(r) >= 3
    assert r[0].art & v.JS8_ERSTER and not r[0].art & v.JS8_LETZTER
    assert all(not x.art & (v.JS8_ERSTER | v.JS8_LETZTER) for x in r[1:-1])
    assert r[-1].art & v.JS8_LETZTER and not r[-1].art & v.JS8_ERSTER


def test_basisrufzeichen_und_seit():
    assert p.basisrufzeichen("PA/DL1ABC") == "DL1ABC" and p.basisrufzeichen("DL1ABC/P") == "DL1ABC"
    assert (p.seit(0, 5), p.seit(0, 47), p.seit(0, 125), p.seit(0, 7300)) == ("now", "45s", "2m", "2h")


# ------------------------------------------------------------------------------------------------- Oberfläche
def test_arbeitsplatz_js8(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f.kopf.modus.setCurrentText("JS8")
    app.processEvents()
    b = f.kopf.aktuelles_band
    assert b.modus == "JS8" and b.name == "20 m" and abs(b.dial_hz - 14.078e6) < 1
    assert f._ap_name == "js8" and f.wasserfall.parent() is f._wf_platz["js8"]
    assert f._js8 is not None and f.js8.protokoll is f._js8[0]
    # Vorschau der Rahmen und Empfang eines gerichteten Rahmens an mich
    f.js8.waehle("K1ABC")
    f.js8.eingabe.setPlainText("HELLO")
    assert "Rahmen" in f.js8.vorschau.text()
    f.js8.eingabe.clear()                 # mit Text im Eingabefeld antwortet JS8Call nicht automatisch
    r = v.rahmen_bauen("K1ABC", "FN31", "", "DO6SJR SNR?").rahmen[0]
    from hamtoolbox.modi.js8.modem import Empfangen
    spots = []
    monkeypatch.setattr(f, "_psk_reporter", lambda: type("R", (), {"add": lambda self, *a: spots.append(a)})())
    f._js8_ergebnis(("Normal", [Empfangen(-10, 0.1, 1234.0, r.art, 0.9, r.text, "Normal")], 14.078e6, 0.0))
    assert "K1ABC" in [f.js8.rufe.item(i, 0).text() for i in range(f.js8.rufe.rowCount())]
    assert spots and spots[0][0] == "K1ABC" and spots[0][3] == "JS8" and abs(spots[0][2] - 14.079234e6) < 1
    assert "DO6SJR SNR?" in f.js8.verlauf.toPlainText()
    # ohne Freigabe wird nichts gesendet, Antwort nur gemeldet
    assert f._js8[1].leer() and "nicht freigegeben" in f.js8.zustand.text()
    # Loggen: Dialog mit Rufzeichen und Rapport aus der Anrufliste
    from hamtoolbox.ui import hauptfenster as hf
    gesehen = {}
    monkeypatch.setattr(hf.LogDialog, "exec", lambda self: gesehen.setdefault("q", self) and 0)
    f._js8_loggen("K1ABC")
    assert "q" in gesehen
    # Geschwindigkeit wechseln: Periode der Sendeplanung folgt
    f.js8.submodus.setCurrentIndex(f.js8.submodus.findData("Turbo"))
    assert e.js8.submodus == "Turbo"
    f.close()


@braucht_lib
@pytest.mark.parametrize("sm", ["Normal", "Turbo"])
def test_sendeweg_bis_decoder(sm):
    """Wellenform des Senders (Auftrag „RAHMEN:BITS“) → komplexes Basisband → USB → libjs8c."""
    from hamtoolbox.modi import sender
    from hamtoolbox.modi.ablauf import entzerren
    from hamtoolbox.modi import betriebsarten as ba
    modus = f"JS8-{sm}"
    r = v.rahmen_bauen("DL1ABC", "JO62", "", "K1ABC GRID?", submodus=sm).rahmen[0]
    a = sender.Auftrag(f"{r.text}:{r.art}", modus, 0.0, 1500.0, 0.0, snr_db=-5)
    w = sender.Wellenform(a, 12_000, 1500.0)
    slot = np.zeros(int(ba.periode(modus) * 12_000), np.complex64)
    k0 = int(ba.startversatz(modus) * 12_000)
    n = min(w.n, len(slot) - k0)
    slot[k0:k0 + n] = w.abschnitt(0, n)
    e = modem.dekodiere(entzerren(slot, 0.0, 0.0), sm)
    assert [(d.rahmen, d.typ) for d in e] == [(r.text, r.art)]
    assert abs(e[0].freq_hz - 1500) < 2 and abs(e[0].dt) < 0.05


@braucht_lib
def test_alle_geschwindigkeiten_gleichzeitig(tmp_path, monkeypatch):
    """Multi-Decode: Turbo und Fast im selben Audiostrom, jede Geschwindigkeit mit eigener Periode erkannt."""
    from hamtoolbox.modi import betriebsarten as ba
    from hamtoolbox.modi.ablauf import MehrfachSammler, SlotSammler
    rate = 12_000
    strom = np.zeros(30 * rate)
    gesendet = {}
    for sm, beginn, f0, text in (("Turbo", 6.0, 1200.0, "K1ABC SNR?"), ("Fast", 10.0, 1900.0, "K2XYZ GRID?")):
        r = v.rahmen_bauen("DL1ABC", "JO62", "", text, submodus=sm).rahmen[0]
        x = modem.wellenform(modem.toene(r.text, r.art, sm), sm, f0, rate=rate)
        i = int(beginn * rate)
        strom[i:i + len(x)] += x
        gesendet[sm] = r.text
    slots = []
    m = MehrfachSammler([SlotSammler(f"JS8-{k}", slots.append) for k in modem.SUBMODI])
    for i in range(0, len(strom), 4800):                         # in Blöcken wie vom Empfänger
        m.fuettern(i / rate, strom[i:i + 4800].astype(np.complex64))
    gefunden = {}
    for s in slots:
        sm = ba.js8_submodus(s.modus)
        for d in modem.dekodiere(np.real(s.daten), sm):
            gefunden.setdefault(sm, set()).add(d.rahmen)
    assert gefunden.get("Turbo") == {gesendet["Turbo"]} and gefunden.get("Fast") == {gesendet["Fast"]}
    # Oberfläche: Haken „alle dekodieren“ richtet vier Sammler ein, ohne Haken nur die gewählte Geschwindigkeit
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f.kopf.modus.setCurrentText("JS8")
    app.processEvents()
    f._dekodierung_einrichten()
    assert isinstance(f.sammler, MehrfachSammler) and len(f.sammler.sammler) == 4
    f.js8.mehrfach.setChecked(False)
    f._dekodierung_einrichten()
    assert isinstance(f.sammler, SlotSammler) and f.sammler.modus == "JS8-Normal" and not e.js8.mehrfach
    f.close()
