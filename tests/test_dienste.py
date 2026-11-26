import pytest

from hamtoolbox.dienste import baender, konfiguration, standort, zeit


def test_vorlage_bandtabelle_gueltig():
    b = baender.lade_text(baender.vorlage_text())
    namen = {x.schluessel for x in b}
    assert "13 cm|FT8" in namen and "6 cm|FT8" in namen
    ft8_13 = next(x for x in b if x.schluessel == "13 cm|FT8")
    assert ft8_13.dial_hz == 2_320_065_000
    assert ft8_13.experimentell
    assert "(experimentell)" in ft8_13.anzeige
    kw = next(x for x in b if x.schluessel == "20 m|FT8")
    assert not kw.experimentell


def test_bandtabelle_konverter_und_fehler():
    b = baender.lade_text('[[band]]\nname="QO"\nmodus="ft8"\ndial_mhz=10489.540\nlo_mhz=9750\n')
    assert b[0].modus == "FT8" and b[0].abstimm_hz == 739_540_000
    with pytest.raises(baender.BandFehler):
        baender.lade_text('[[band]]\nname="x"\nmodus="FT8"\n')
    with pytest.raises(baender.BandFehler):
        baender.lade_text('[[band]]\nname="x"\nmodus="FT8"\ndial_mhz=1\n[[band]]\nname="x"\nmodus="FT8"\ndial_mhz=2\n')


def test_bandtabelle_wird_kopiert():
    b = baender.lade()
    assert baender.benutzer_datei().exists() and b


def test_einstellungen_rundlauf(tmp_path):
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.geraete.append(konfiguration.Geraet("hackrf:abc", "senden", ppm=0.39, verstaerkung={"txvga": 10}))
    pfad = tmp_path / "e.toml"
    konfiguration.speichere(e, pfad)
    f = konfiguration.lade(pfad)
    assert f.station.rufzeichen == "DO6SJR"
    assert f.geraet("hackrf:abc").ppm == pytest.approx(0.39)
    assert f.geraet("hackrf:abc").verstaerkung == {"txvga": 10}
    assert f.dienste.pskreporter is False


def test_einstellungen_defekt_wird_gesichert(tmp_path):
    pfad = tmp_path / "e.toml"
    pfad.write_text("das ist [kein toml", encoding="utf-8")
    e = konfiguration.lade(pfad)
    assert e.station.rufzeichen == ""
    assert (tmp_path / "e.defekt.toml").exists()


def test_slots():
    s = zeit.slot(1_000_000_007.5, 15.0)
    assert s.beginn == 1_000_000_005.0 and s.sekunde == pytest.approx(2.5)
    assert zeit.slot(30.0, 15.0).gerade and not zeit.slot(15.0, 15.0).gerade


def test_ntp_auswertung():
    t1, t4 = 1000.0, 1000.2
    antwort = bytearray(48)
    antwort[0] = 0x24  # Modus 4
    antwort[1] = 2
    antwort[32:40] = zeit._zu_ntp(1000.6)
    antwort[40:48] = zeit._zu_ntp(1000.6)
    a, laufzeit = zeit.auswerten(bytes(antwort), t1, t4)
    assert a == pytest.approx(0.5, abs=1e-6) and laufzeit == pytest.approx(0.2, abs=1e-6)
    assert zeit.Zeitpruefung("x", 0.05, 0.1).zustand == "ok"
    assert zeit.Zeitpruefung("x", 0.5, 0.1).zustand == "warnung"
    assert zeit.Zeitpruefung("x", None, None).zustand == "unbekannt"


def test_standort():
    lat, lon = standort.maidenhead_to_latlon("JO31jf")
    assert standort.latlon_to_maidenhead(lat, lon) == "JO31jf"
    km, az = standort.entfernung_richtung(51.2, 6.8, 48.1, 11.6)
    assert 450 < km < 500 and 100 < az < 160


def test_standardnachrichten():
    from hamtoolbox.modi.nachrichten import standard
    t = standard("do6sjr", "JO31jf", "dl1abc", -7)
    assert t == ["DL1ABC DO6SJR JO31", "DL1ABC DO6SJR -07", "DL1ABC DO6SJR R-07",
                 "DL1ABC DO6SJR RR73", "DL1ABC DO6SJR 73", "CQ DO6SJR JO31"]
    assert standard("DO6SJR", "JO31")[0].startswith("<DX>")


def test_adif_rundlauf(tmp_path):
    from hamtoolbox.dienste import adif
    assert adif.band(2_320_066_500) == "13cm" and adif.band(5_760_066_500) == "6cm" and adif.band(14_074_000) == "20m"
    q = adif.Qso("dl1abc", "FT4", 2_320_076_200, 1_800_000_000, 1_800_000_090, "-07", "-12", "JO62",
                 "DO6SJR", "JO31jf", "Süd-Test")
    p = adif.eintragen(q, tmp_path / "log.adi")
    adif.eintragen(q, p)
    saetze = adif.lesen(p)
    assert len(saetze) == 2
    s = saetze[0]
    assert s["CALL"] == "DL1ABC" and s["MODE"] == "MFSK" and s["SUBMODE"] == "FT4" and s["BAND"] == "13cm"
    assert s["FREQ"] == "2320.076200" and s["TIME_ON"] == "080000" and s["COMMENT"] == "Süd-Test"
    assert p.read_text().count("<EOH>") == 1


def test_pskreporter_baut_pakete_ohne_senden():
    from hamtoolbox.dienste import pskreporter as psk
    r = psk.Reporter(psk.Receiver("DO6SJR", "JO31jf"), dry_run=True)
    assert r.receiver.program == "HAM Operator Toolbox" and r.receiver.locator == "JO31JF"
    r.add("DL1ABC", -12, 2_320_066_500, "FT8", 1_800_000_000, "JO62")
    assert r.pending == 1 if isinstance(r.pending, int) else r.pending() == 1
    assert r.flush(force=True) == 1


def test_bandtabelle_vollstaendig_und_ergaenzbar():
    from hamtoolbox.dienste import baender
    from hamtoolbox.geraete import sicherheit
    from hamtoolbox.modi import betriebsarten as ba
    v = baender.vorlage_text()
    b = baender.lade_text(v)
    for x in b:
        if x.lo_hz == 0 and "QO-100" not in x.name:
            # in einem Amateurfunkband irgendeiner Region (1,25 m nur Region 2)
            from hamtoolbox.geraete import bandplan_regionen
            assert sicherheit.amateurband(x.dial_hz) or any(
                a <= x.dial_hz <= b for r in (2, 3) for a, b, _ in bandplan_regionen.BAENDER[r]), x.schluessel
    modi = {x.modus for x in b}
    assert {"FT8", "FT4", "JT65A", "JT65B", "JT65C", "JT4F", "JT4G", "Q65-60A", "Q65-60D", "MSK144", "JTTY"} <= modi
    assert {x.name for x in b} >= {"160 m", "80 m", "40 m", "20 m", "10 m", "6 m", "2 m", "70 cm", "23 cm", "13 cm"}
    # alte Benutzertabelle ohne Version: Einträge bleiben, neue kommen hinzu, zweiter Lauf ändert nichts
    alt = '[[band]]\nname = "20 m"\nmodus = "FT8"\ndial_mhz = 14.075\n'
    neu = baender.ergaenzen(alt, v)
    nb = {x.schluessel: x for x in baender.lade_text(neu)}
    assert nb["20 m|FT8"].dial_hz == 14_075_000 and len(nb) == len(b)
    assert baender.ergaenzen(neu, v) == neu
    assert all(ba.gueltig(m) for m in modi)
