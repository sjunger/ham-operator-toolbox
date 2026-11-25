"""Packet Radio: AX.25, HDLC, AFSK 1200 über Audio und FM, APRS, Gegenprobe mit Direwolf, Senden im Hauptfenster."""

import shutil
import subprocess
import wave

import numpy as np
import pytest

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.packet import afsk, aprs, ax25


def test_fcs_und_rahmen():
    assert ax25.fcs(b"123456789") == 0x906E                       # Prüfwert CRC-16/X.25
    r = ax25.ui_rahmen("DO6SJR-7", "APZHOT", "WIDE1-1,WIDE2-1*", "!5113.00N/00648.00E-Test")
    zurueck = ax25.rahmen_lesen(r.kodieren())
    assert zurueck.text() == "DO6SJR-7>APZHOT,WIDE1-1,WIDE2-1*:!5113.00N/00648.00E-Test"
    kaputt = bytearray(r.kodieren())
    kaputt[20] ^= 1
    assert ax25.rahmen_lesen(bytes(kaputt)) is None
    with pytest.raises(ValueError):
        ax25.Adresse.aus_text("DO6SJR-16")


def test_bitstopfen():
    bits = ax25.hdlc_bits([bytes([0xFF, 0xFF])], 1, 1)
    folge = "".join(map(str, bits[8:-8]))
    assert "111111" not in folge and folge.count("111110") >= 3


@pytest.mark.parametrize("fm", [False, True])
def test_afsk_rundlauf(fm):
    rng = np.random.default_rng(1)
    rahmen = [ax25.ui_rahmen("DO6SJR-7", "APZHOT", "WIDE1-1", f"Test {i}").kodieren() for i in range(3)]
    a = np.concatenate([np.concatenate([np.zeros(3000), afsk.rahmen_audio([r])]) for r in rahmen] + [np.zeros(3000)])
    if fm:
        x = np.exp(1j * afsk.fm_phase(a)) * np.exp(2j * np.pi * 400 * np.arange(len(a)) / afsk.RATE)
        x = x + 0.2 * (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x)))
    else:
        x = a + 0.3 * rng.standard_normal(len(a))
    gef = []
    e = afsk.AfskEmpfaenger(gef.append, fm=fm)
    for i in range(0, len(x), 777):
        e.zufuehren(x[i:i + 777])
    assert [g.info for g in gef] == [b"Test 0", b"Test 1", b"Test 2"]


def _wav_lesen(pfad):
    with wave.open(str(pfad)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768, w.getframerate()


@pytest.mark.skipif(not shutil.which("atest") or not shutil.which("gen_packets"), reason="Direwolf fehlt")
def test_gegenprobe_direwolf(tmp_path):
    # HAM Operator Toolbox → Direwolf (atest)
    texte = ["!5113.00N/00648.00E-HAM Operator Toolbox", ":DL1ABC   :Hallo{1", ">Status"]
    a = np.concatenate([np.concatenate([np.zeros(6000), afsk.rahmen_audio(
        [ax25.ui_rahmen("DO6SJR-7", "APZHOT", "WIDE1-1", t).kodieren()])]) for t in texte] + [np.zeros(6000)])
    with wave.open(str(tmp_path / "h.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(afsk.RATE)
        w.writeframes((a * 0.5 * 32767).astype("<i2").tobytes())
    aus = subprocess.run(["atest", str(tmp_path / "h.wav")], capture_output=True, text=True).stdout
    assert "3 packets decoded" in aus
    # Direwolf (gen_packets) → HAM Operator Toolbox
    (tmp_path / "m.txt").write_text("DL1ABC-9>APDW17,WIDE1-1:!4237.14NS07120.83W#Direwolf\n"
                                    "DL1ABC>APDW17::DO6SJR   :Hallo HAM Operator Toolbox{7\n")
    subprocess.run(["gen_packets", "-r", "12000", "-o", str(tmp_path / "d.wav"), str(tmp_path / "m.txt")],
                   capture_output=True, check=True)
    x, rate = _wav_lesen(tmp_path / "d.wav")
    gef = []
    e = afsk.AfskEmpfaenger(gef.append, fm=False)
    e.zufuehren(x)
    assert [str(g.quelle) for g in gef] == ["DL1ABC-9", "DL1ABC"]
    assert aprs.auswerten(gef[1].info).text.startswith("Hallo HAM Operator Toolbox")


def test_aprs():
    p = aprs.auswerten(b"!5113.00N/00648.00E-HAM Operator Toolbox")
    assert p.art == "Position" and abs(p.lat - 51.2167) < 1e-3 and abs(p.lon - 6.8) < 1e-3 and p.kommentar == "HAM Operator Toolbox"
    lat, lon = aprs.locator_mitte("JO31jf")
    assert aprs.locator_aus(lat, lon) == "JO31jf"
    assert aprs.auswerten(aprs.position(lat, lon, "x").encode()).lat == pytest.approx(lat, abs=1e-3)
    n = aprs.auswerten(aprs.nachricht("DL1ABC-9", "Hallo", "12").encode())
    assert (n.art, n.an, n.text, n.nummer) == ("Nachricht", "DL1ABC-9", "Hallo", "12")
    assert aprs.auswerten(b":DO6SJR   :ack12").art == "Bestätigung"
    assert aprs.auswerten(b">Status").text == "Status"
    k = aprs.auswerten(b"!/5L!!<*e7>{?!")                  # komprimiert (Beispiel aus der APRS-Spezifikation)
    assert k.art == "Position" and abs(k.lat - 49.5) < 0.01 and abs(k.lon + 72.75) < 0.01


def test_betriebsart():
    from hamtoolbox.dienste import adif
    assert ba.ist_packet("PACKET") and ba.feste_audio("PACKET") and ba.art("PACKET") == "digital"
    assert ba.belegt("PACKET") == (-5500.0, 5500.0) and ba.startversatz("PACKET") == 0.0
    assert adif._adif_modus("PACKET") == ("PKT", "")


def test_senden_ueber_datei_senke_und_empfang(tmp_path):
    import time

    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.dsp.kanal import Umtaster
    from hamtoolbox.geraete.datei import lade_iq
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.standort_text, e.station.locator = "DO6SJR", "JO31jf", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'pk'}", "senden", "Datei-Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "2 m|PACKET"
    f = Hauptfenster(e, ntp_pruefen=False)
    assert f.kopf.aktuelles_band.modus == "PACKET"
    f.packet._position()
    ende = time.time() + 30
    while time.time() < ende and f.packet.zustand.text() != "Gesendet":
        app.processEvents()
        time.sleep(0.05)
    assert f.packet.zustand.text() == "Gesendet"
    y, rate, mitte = lade_iq(tmp_path / "pk.sigmf-meta")
    dial = 144.8e6
    n = np.arange(len(y))
    z = Umtaster(rate)(y * np.exp(-2j * np.pi * ((dial - mitte) / rate * n % 1.0)))
    gef = []
    afsk.AfskEmpfaenger(gef.append).zufuehren(z)
    assert gef and str(gef[0].quelle) == "DO6SJR-7"
    p = aprs.auswerten(gef[0].info)
    assert p.art == "Position" and aprs.locator_aus(p.lat, p.lon)[:4] == "JO31"
    f.close()


def test_kurzwelle_300_bd_ssb_rundlauf():
    """APRS Kurzwelle: Aussendung (Tonphase, Auftrag Audio 0) → komplexes Basisband → USB → 300-Bd-Empfänger."""
    from hamtoolbox.dsp.kanal import UsbDemodulator
    from hamtoolbox.modi import packet
    rng = np.random.default_rng(2)
    rahmen = [ax25.ui_rahmen("DO6SJR-7", "APZHOT", "WIDE2-1", f"HF {i}") for i in range(2)]
    teile = []
    for r in rahmen:
        ph = packet.phase12(packet.vorbereiten([r], "PACKET-300"))
        teile += [np.zeros(4000, complex), np.exp(1j * ph)]
    z = np.concatenate(teile + [np.zeros(4000, complex)])
    z = z + 0.15 * (rng.standard_normal(len(z)) + 1j * rng.standard_normal(len(z)))
    usb, gef = UsbDemodulator(), []
    e = afsk.AfskEmpfaenger(gef.append, fm=False, p=afsk.P300)
    for i in range(0, len(z), 1000):
        e.zufuehren(usb(z[i:i + 1000].astype(np.complex64)))
    assert [g.info for g in gef] == [b"HF 0", b"HF 1"]
    assert ba.ist_packet("PACKET-300") and ba.belegt("PACKET-300") == (1450.0, 1950.0)
    assert packet.dauer_s(rahmen[:1], "PACKET-300") > 2 * packet.dauer_s(rahmen[:1])
