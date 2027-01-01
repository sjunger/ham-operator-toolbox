"""Bildschirmfotos für das Handbuch (docs/handbuch/bilder/) erzeugen – ohne Funkgerät und ohne echte Einstellungen.

Die Signale entstehen mit dem Sendeweg der App (modi.sender.Wellenform), werden als I/Q-Datei gespeichert und von
der App wie ein Empfangsgerät abgespielt (Gerät „datei:“, mit Slotbezug, schneller als Echtzeit). Die App dekodiert
sie wirklich; fotografiert wird das Fenster mit QWidget.grab() auf der Plattform „offscreen“.

    .venv/bin/python tools/handbuch_bilder.py            # alle Bilder
    .venv/bin/python tools/handbuch_bilder.py ft8 cat    # nur diese
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ZIEL = REPO / "docs" / "handbuch" / "bilder"
HOME = Path(tempfile.mkdtemp(prefix="handbuch-"))
os.environ["HAMTOOLBOX_HOME"] = str(HOME)            # nie die echten Einstellungen
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1.5")      # schärfere Bilder im PDF
sys.path.insert(0, str(REPO / "src"))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication(sys.argv)
APP.setApplicationName("HAM Operator Toolbox")

from hamtoolbox import geraete as _geraete  # noqa: E402
from hamtoolbox.geraete import hackrf as _hackrf  # noqa: E402

_geraete.suche = lambda: []                          # angesteckte Geräte (Seriennummern) nie ins Bild
_hackrf.seriennummern = lambda: []
from hamtoolbox.dienste import konfiguration  # noqa: E402
from hamtoolbox.modi import betriebsarten as ba  # noqa: E402
from hamtoolbox.modi.sender import Auftrag, Wellenform  # noqa: E402

RATE = 250_000.0
ABLAGE = 25_000.0                 # Dial liegt 25 kHz über der Gerätemitte
GROESSE = (1500, 940)
RUF, LOC = "DO6SJR", "JO31JF"


def warten(s: float, bis=None) -> bool:
    ende = time.time() + s
    while time.time() < ende:
        APP.processEvents()
        if bis is not None and bis():
            return True
        time.sleep(0.02)
    return bis() if bis is not None else True


def iq_datei(name: str, modus: str, dial_hz: float, stationen: list, slots: int = 1, rauschen_db: float = 0.0,
             dauer_s: float | None = None, echtzeit: bool = False) -> str:
    """I/Q-Datei mit Aussendungen `(text, audio_hz, snr_db)` in `slots` aufeinanderfolgenden Perioden. `text` darf
    eine Funktion sein (SSTV, Packet: Aussendung erst unmittelbar vorher vorbereiten). Liefert die Gerätekennung mit
    Slotbezug t0 in der Vergangenheit; die App spielt die Datei schneller als Echtzeit ab."""
    periode = ba.periode(modus) if ba.bekannt(modus) else 15.0
    t0 = (time.time() // periode - slots - 2) * periode
    n = int((dauer_s or slots * periode + 1.0) * RATE)
    rng = np.random.default_rng(1)
    rausch = 10 ** (rauschen_db / 20)
    x = (rausch * (rng.standard_normal(n) + 1j * rng.standard_normal(n)) / np.sqrt(2)).astype(np.complex64)
    for s in range(slots):
        for text, audio, snr_db, *spaeter in stationen:          # optional: Sekunden nach dem Beginn
            text = text() if callable(text) else text
            # S/N bezogen auf 2500 Hz wie WSJT-X: Rauschleistung in 2500 Hz = rausch² · 2500 / RATE
            pegel = rausch * np.sqrt(2500 / RATE * 10 ** (snr_db / 10))
            a = Auftrag(text=text, modus=modus, dial_hz=dial_hz, audio_hz=audio, slot_beginn=t0 + s * periode,
                        pegel=float(pegel))
            w = Wellenform(a, RATE, ABLAGE + audio)
            k0 = int((s * periode + ba.startversatz(modus) + sum(spaeter)) * RATE)
            m = max(0, min(w.n, n - k0))
            x[k0:k0 + m] += w.abschnitt(0, m)
    pfad = HOME / f"{name}.npy"
    np.save(pfad, x)
    return f"datei:{pfad}?rate={RATE:.0f}&f={dial_hz - ABLAGE:.0f}&t0={t0}&echtzeit={int(echtzeit)}&schleife=0"


def einstellungen(empfaenger: str = "", band: str = "20 m|FT8") -> konfiguration.Einstellungen:
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator, e.station.standort_text = RUF, LOC, LOC
    e.sitzung.band = band
    if empfaenger:
        e.geraete.append(konfiguration.Geraet(empfaenger, "empfang", "I/Q file"))
        e.sitzung.empfaenger = empfaenger
    return e


def fenster(e):
    from hamtoolbox.dienste.zeit import Zeitpruefung
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    f = Hauptfenster(e, ntp_pruefen=False)
    f.kopf.zeige_zeitpruefung(Zeitpruefung("pool.ntp.org", 0.012, 0.03))
    f.resize(*GROESSE)
    f.show()
    warten(0.5)
    return f


def speichern(widget, name: str) -> None:
    ZIEL.mkdir(parents=True, exist_ok=True)
    warten(0.3)
    widget.grab().save(str(ZIEL / f"{name}.png"))
    print("  ", name)


def modusbild(name: str, band: str, stationen: list, sekunden: float = 12.0, bis=None, slots: int = 2,
              vorher=None, nachher=None, dauer_s: float | None = None, echtzeit: bool = False,
              modus: str = "") -> None:
    """Arbeitsplatz einer Betriebsart mit echten, von der App dekodierten Signalen fotografieren. Ohne `stationen`
    nur der Arbeitsplatz; `modus` wählt eine Betriebsart ohne Bandeintrag (DATV, ATV) in der Kopfleiste."""
    from hamtoolbox.dienste import baender
    b = next(b for b in baender.lade() if b.schluessel == band)
    kennung = iq_datei(name, b.modus, b.dial_hz, stationen, slots=slots, dauer_s=dauer_s,
                       echtzeit=echtzeit) if stationen else ""
    f = fenster(einstellungen(kennung, band))
    if modus:
        f.kopf.modus.setCurrentText(modus)
        warten(0.5)
    if vorher:
        vorher(f)
    if kennung:
        f.kopf.start.setChecked(True)
        warten(sekunden, (lambda: bis(f)) if bis else None)
        warten(1.0)
    if nachher:
        nachher(f)
    speichern(f, name)
    f.kopf.start.setChecked(False)
    f.close()


# --- Bilder ---------------------------------------------------------------------------------------------------------
FT8_STATIONEN = [("CQ DL1ABC JO62", 1200, -8), ("CQ EA8XYZ IL18", 650, -15), ("DO6SJR G4ABC IO91", 1840, -11),
                 ("OH2XX DK5YY JO40", 2210, -17), ("CQ DX JA1QRP PM95", 980, -20), ("W1AW F5ABC -08", 1510, -13),
                 ("CQ IK2ZZZ JN45", 2480, -16)]
KLARTEXT = "CQ CQ CQ DE DL1ABC DL1ABC DL1ABC PSE K"


def zeilen(f) -> int:
    return f.activity.liste.rowCount()


def bild_ft8() -> None:
    def vorher(f):
        f.bedienung.rx_hz.setValue(1200)
        f.bedienung.tx_hz.setValue(1500)
    modusbild("ft8-hauptfenster", "20 m|FT8", FT8_STATIONEN, 40, lambda f: zeilen(f) >= 2 * len(FT8_STATIONEN),
              vorher=vorher)

    def wasserfall(f):
        f.reiter.setCurrentIndex(1)                          # Band Activity + Waterfall
    modusbild("ft8-wasserfall", "20 m|FT8", FT8_STATIONEN, 40, lambda f: zeilen(f) >= 2 * len(FT8_STATIONEN),
              vorher=vorher, nachher=wasserfall)


def bild_readme() -> None:
    """Bildschirmfoto der README (docs/bildschirm.png)."""
    def nachher(f):
        f.resize(1600, 1000)
        f.reiter.setCurrentIndex(1)
        warten(1.0)
    modusbild("../../bildschirm", "2 m|FT8", FT8_STATIONEN, 60, lambda f: zeilen(f) >= 3 * len(FT8_STATIONEN),
              slots=3, nachher=nachher)


def bild_schmal() -> None:
    """Schmales Fenster: die Reiterleiste bricht um."""
    def nachher(f):
        f.resize(1120, 760)
        f.reiter.setCurrentIndex(0)
        warten(1.0)
    modusbild("ft8-schmal", "2 m|FT8", FT8_STATIONEN, 40, lambda f: zeilen(f) >= 2 * len(FT8_STATIONEN),
              nachher=nachher)


def bild_ft4() -> None:
    st = [("CQ DL1ABC JO62", 900, -8), ("CQ TEST OK1XYZ JO70", 1450, -12), ("G4ABC SP3XX R-09", 2100, -14)]
    modusbild("ft4", "20 m|FT4", st, 30, lambda f: zeilen(f) >= 2 * len(st))


def bild_q65() -> None:
    st = [("CQ DL1ABC JO62", 1000, -20), ("DO6SJR SM5XYZ JO89", 1500, -24)]
    modusbild("q65", "2 m|Q65-60A", st, 60, lambda f: zeilen(f) >= len(st), slots=1)


def bild_jt65() -> None:
    st = [("CQ DL1ABC JO62", 1270, -22)]
    modusbild("jt65", "2 m|JT65B", st, 60, lambda f: zeilen(f) >= 1, slots=1)


def bild_msk144() -> None:
    st = [("CQ DL1ABC JO62", 1000, 0)]      # Ton 0 bei 1000 Hz wie WSJT-X
    modusbild("msk144", "2 m|MSK144-30", st, 75, lambda f: any(
        f.activity.liste.item(r, 4) and "DL1ABC" in f.activity.liste.item(r, 4).text()
        for r in range(zeilen(f))), slots=2)


def bild_wspr() -> None:
    st = [("DL1ABC JO62 37", 1450, -20), ("G4ABC IO91 23", 1520, -24), ("K1XYZ FN42 30", 1560, -26)]
    modusbild("wspr", "20 m|WSPR", st, 120, lambda f: zeilen(f) >= len(st), slots=1)


def bild_klartext(name: str, band: str, text: str = KLARTEXT, snr: float = 10) -> None:
    modusbild(name, band, [(text, 1500, snr)], 45, slots=1, dauer_s=40, echtzeit=True)


def sstv_text() -> str:
    from PIL import Image, ImageDraw
    from hamtoolbox.modi.sstv import modi, sender
    m = modi.NACH_NAME["Martin M1"]
    bild = Image.new("RGB", (320, 256))
    zeichnen = ImageDraw.Draw(bild)
    for i, farbe in enumerate(["white", "yellow", "cyan", "lime", "magenta", "red", "blue", "black"]):
        zeichnen.rectangle([i * 40, 0, i * 40 + 39, 255], fill=farbe)
    return sender.vorbereiten(sender.bild_vorbereiten(bild, m, "DL1ABC", "73 from JO62"), "Martin M1")


def aprs_text(quelle: str, info: str):
    def text() -> str:
        from hamtoolbox.modi import packet
        from hamtoolbox.modi.packet import ax25
        r = ax25.Rahmen(ziel=ax25.Adresse.aus_text("APZHOT"), quelle=ax25.Adresse.aus_text(quelle),
                        pfad=[ax25.Adresse.aus_text("WIDE1-1")], info=info.encode())
        return packet.vorbereiten([r])
    return text


def bild_packet() -> None:
    from hamtoolbox.modi.packet import aprs
    st = [(aprs_text("DL1ABC-9", aprs.position(51.23, 6.78, "Mobile 144.800", "/>")), 0, 20, 0.5),
          (aprs_text("DB0XYZ", aprs.position(51.45, 7.01, "Digipeater JO31", "/#")), 0, 20, 4.0),
          (aprs_text("DL2DEF-7", aprs.nachricht("DO6SJR", "Hello from the hill", "1")), 0, 20, 7.5)]
    modusbild("packet", "2 m|PACKET", st, 30, slots=1, dauer_s=12)


GERAETE = [("cat:Yaesu FTX-1", "empfang+senden", "Yaesu FTX-1",
            {"modell": 1051, "port": "COM8", "baud": 38400, "rigctld": "127.0.0.1:4532", "starten": 1, "pegel": 0.5,
             "tx_verzug_ms": 0, "ton_ein": "Microphone (USB Audio Device)",
             "ton_aus": "Speakers (USB Audio Device)"}),
           ("hackrf:0000000000000000457863dc2d3b6d1f", "empfang+senden", "HackRF One",
            {"lna": 24, "vga": 20, "txvga": 0})]
QSOS = [("DL1ABC", "JO62", "20m", 14.075200, "FT8", "-08", "-12"), ("EA8XYZ", "IL18", "20m", 14.074650, "FT8", "-15", "-17"),
        ("G4ABC", "IO91", "40m", 7.075840, "FT8", "-11", "-09"), ("OK1XYZ", "JO70", "20m", 14.081450, "FT4", "-05", "-07"),
        ("SM5XYZ", "JO89", "2m", 144.117500, "Q65", "-24", "-21"), ("DK5YY", "JO40", "2m", 144.361000, "MSK144", "+02", "+04"),
        ("IK2ZZZ", "JN45", "20m", 14.071500, "PSK31", "599", "579"), ("F5ABC", "JN18", "15m", 21.075300, "FT8", "-13", "-10")]


def mit_geraeten(e) -> None:
    for kennung, rolle, name, werte in GERAETE:
        e.geraete.append(konfiguration.Geraet(kennung, rolle, name, 0.0, dict(werte)))
    e.sitzung.empfaenger = e.sitzung.sender = GERAETE[0][0]


def mit_log() -> None:
    from hamtoolbox.dienste import logbuch
    buch = logbuch.Logbuch.standard()
    for i, (ruf, loc, band, mhz, modus, gesendet, empfangen) in enumerate(QSOS):
        t = time.gmtime(time.time() - (len(QSOS) - i) * 1900)
        buch.hinzufuegen({"CALL": ruf, "GRIDSQUARE": loc, "BAND": band, "FREQ": f"{mhz:.6f}", "MODE": modus,
                          "RST_SENT": gesendet, "RST_RCVD": empfangen, "QSO_DATE": time.strftime("%Y%m%d", t),
                          "TIME_ON": time.strftime("%H%M%S", t), "STATION_CALLSIGN": RUF, "MY_GRIDSQUARE": LOC})


def dialogbild(name: str, dialog, groesse=None, vorher=None) -> None:
    if groesse:
        dialog.resize(*groesse)
    if vorher:
        vorher(dialog)
    dialog.show()
    warten(0.8)
    speichern(dialog, name)
    dialog.close()


def reiter(f, titel: str) -> None:
    for i in range(f.reiter.count()):
        if f.reiter.tabText(i) == titel:
            f.reiter.setCurrentIndex(i)
            warten(1.0)
            return
    raise KeyError(titel)


def bild_einstellungen() -> None:
    from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
    e = einstellungen(band="20 m|FT8")
    mit_geraeten(e)
    f = fenster(e)
    for i, name in enumerate(("einstellungen-station", "einstellungen-geraete", "einstellungen-dienste")):
        dialogbild(name, EinstellungenDialog(e, f), (1300, 760), lambda d, i=i: d.reiter.setCurrentIndex(i))
    from hamtoolbox.ui.cat_dialog import CatDialog
    dialogbild("cat-dialog", CatDialog("Yaesu FTX-1", GERAETE[0][3], f))
    from hamtoolbox.ui.baender_dialog import BaenderDialog
    from hamtoolbox.geraete import sicherheit
    dialogbild("baender", BaenderDialog(f.baender, sicherheit.FREIGABE.klasse, False, f), (1300, 760))
    from hamtoolbox.ui.profil_dialog import ProfilDialog
    dialogbild("profile", ProfilDialog(e, [(GERAETE[0][0], GERAETE[0][2])], f), (1200, 680))
    from hamtoolbox.ui.handfunk_dialog import HandfunkDialog
    dialogbild("handfunk-dialog", HandfunkDialog("FM handheld", {"ptt": "rts", "port": "COM5", "pegel": 0.2,
                                                                  "vorlauf_ms": 600}, f))
    f.close()


def bild_log() -> None:
    mit_log()
    e = einstellungen(band="20 m|FT8")
    f = fenster(e)
    f.logbuch_zeigen()
    dialogbild("log", f._log_fenster, (1400, 700))
    from hamtoolbox.ui.log_ansicht import ZugaengeDialog
    dialogbild("log-dienste", ZugaengeDialog(e.logserver, f), (1000, 700))
    f.close()


def bild_cluster() -> None:
    from hamtoolbox.dienste.dxcluster import Spot
    e = einstellungen(band="20 m|FT8")
    f = fenster(e)
    f.dxcluster_zeigen()
    for spotter, khz, dx, kommentar in [("DL8XYZ", 14074.0, "VP8ABC", "FT8 -12 dB tnx QSO"),
                                         ("G4XYZ", 21074.5, "JA1QRP", "FT8 CQ DX"),
                                         ("OH2XX", 7030.0, "UA9ABC", "CW 18 wpm"),
                                         ("DK5YY", 144300.0, "SM5XYZ", "SSB 59 JO89"),
                                         ("EA8XYZ", 28074.0, "PY2ABC", "FT8 -05"),
                                         ("F5ABC", 50313.0, "CT1XYZ", "FT8 Es IM58")]:
        f._cluster_neu(Spot(spotter, khz * 1e3, dx, kommentar, time.strftime("%H%MZ", time.gmtime())))
    warten(0.5)
    dialogbild("dxcluster", f._cluster_fenster, (1200, 560))
    f.close()


def bild_reiter(name: str, band: str, titel: str, stationen=None, **kw) -> None:
    nachwarten = kw.pop("nachwarten", 0)                 # Karten aus dem Netz brauchen einen Moment

    def nachher(f):
        reiter(f, titel)
        warten(nachwarten)
    modusbild(name, band, stationen or [], kw.pop("sekunden", 40), nachher=nachher, **kw)


BILDER = {"ft8": bild_ft8, "ft4": bild_ft4, "q65": bild_q65, "jt65": bild_jt65, "msk144": bild_msk144,
          "wspr": bild_wspr, "schmal": bild_schmal, "readme": bild_readme,
          "ft2": lambda: modusbild("ft2", "20 m|FT2", [("CQ DL1ABC JO62", 1200, -6), ("CQ OK1XYZ JO70", 1800, -9)],
                                   30, lambda f: zeilen(f) >= 2),
          "jtty": lambda: bild_klartext("jtty", "20 m|JTTY", "CQ DL1ABC JO62", -10),
          "psk31": lambda: bild_klartext("psk31", "20 m|PSK31"),
          "rtty": lambda: bild_klartext("rtty", "20 m|RTTY"),
          "olivia": lambda: bild_klartext("olivia", "20 m|OLIVIA-32-1000", snr=0),
          "hell": lambda: bild_klartext("hell", "40 m|HELL"),
          "cw": lambda: bild_klartext("cw", "2 m|CW", "CQ CQ DE DL1ABC DL1ABC K"),
          "sstv": lambda: modusbild("sstv", "20 m|SSTV", [(sstv_text, 0, 15)], 130, slots=1, dauer_s=120,
                                    echtzeit=True),
          "packet": bild_packet,
          "kgstv": lambda: modusbild("kgstv", "20 m|KG-STV", []),
          "js8": lambda: modusbild("js8", "20 m|JS8", []),
          "freedv": lambda: modusbild("freedv", "20 m|FREEDV", []),
          "m17": lambda: modusbild("m17", "2 m|M17", []),
          "lq8": lambda: modusbild("lq8", "20 m|LQ8", [("CQ DL1ABC JO62", 1200, -10), ("CQ OK1XYZ JO70", 1800, -14)],
                                   40, lambda f: zeilen(f) >= 4),
          "ardop": lambda: modusbild("ardop", "20 m|ARDOP", []),
          "ausbreitung": lambda: bild_reiter("ausbreitung", "20 m|FT8", "Propagation", [], nachwarten=15),
          "freedata": lambda: modusbild("freedata", "20 m|FREEDATA", []),
          "hoeren": lambda: modusbild("hoeren", "20 m|USB", []),
          "datv": lambda: modusbild("datv", "20 m|FT8", [], modus="DATV"),
          "atv": lambda: modusbild("atv", "20 m|FT8", [], modus="ATV"),
          "einstellungen": bild_einstellungen, "log": bild_log, "cluster": bild_cluster,
          "karte": lambda: bild_reiter("karte", "20 m|FT8", "Map", FT8_STATIONEN,
                                       bis=lambda f: zeilen(f) >= len(FT8_STATIONEN)),
          "meteor": lambda: bild_reiter("meteor", "2 m|MSK144-30", "Meteor-Scatter"),
          "es": lambda: bild_reiter("es", "6 m|FT8", "Sporadic-E"),
          "eme": lambda: bild_reiter("eme", "2 m|Q65-60A", "EME"),
          "flug": lambda: bild_reiter("flug", "2 m|FT8", "Airplane Scatter")}


def main() -> int:
    wahl = sys.argv[1:] or list(BILDER)
    for name in wahl:
        print(name)
        BILDER[name]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
