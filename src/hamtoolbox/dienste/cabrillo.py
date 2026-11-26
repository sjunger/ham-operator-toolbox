"""Cabrillo 3.0 für Contest-Logs (wwrof.org/cabrillo): Kopf (CONTEST, CALLSIGN, CATEGORY-…, GRID-LOCATOR …),
QSO-Zeilen und END-OF-LOG, aus den ADIF-Sätzen des Logbuchs.

QSO-Zeile: ``QSO: freq mo datum zeit eigenes-rufzeichen austausch-gesendet rufzeichen austausch-empfangen [t]``.
Frequenz unter 30 MHz in kHz, ab 50 MHz die Bandkennung (50, 70, 144, 432, 1.2G, 2.3G, 3.4G, 5.7G, 10G, 24G …).
Betriebsart: CW, PH (Sprechfunk), FM, RY (RTTY), DG (übrige digitale Betriebsarten).

Austausch je Contest (`Austausch`): nur Locator (z. B. WW-DIGI), RST + laufende Nummer, RST + laufende Nummer +
Locator (UKW-Contests), RST + Locator oder frei (ADIF STX_STRING/SRX_STRING). Eigene laufende Nummern kommen aus
STX oder werden fortlaufend vergeben; fehlende empfangene Angaben werden nicht erfunden, sondern gemeldet.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from hamtoolbox import __version__

AUSTAUSCH = {
    "loc": "Locator (4 Stellen, z. B. WW-DIGI)",
    "rst_nr": "RST + laufende Nummer",
    "rst_nr_loc": "RST + laufende Nummer + Locator (UKW-Contests)",
    "rst_loc": "RST + Locator",
    "rst_dok": "RST + DOK (DARC-Contests; DARC_DOK, eigener DOK)",
    "frei": "frei (ADIF STX_STRING / SRX_STRING)",
}
KAT_OPERATOR = ["SINGLE-OP", "MULTI-OP", "CHECKLOG"]
KAT_LEISTUNG = ["LOW", "HIGH", "QRP"]
KAT_ASSISTIERT = ["NON-ASSISTED", "ASSISTED"]
KAT_SENDER = ["ONE", "TWO", "LIMITED", "UNLIMITED", "SWL"]

#: Cabrillo-Bandkennung ab 50 MHz (ADIF-Band → Kennung)
VHF = {"6m": "50", "4m": "70", "2m": "144", "1.25m": "222", "70cm": "432", "33cm": "902", "23cm": "1.2G",
       "13cm": "2.3G", "9cm": "3.4G", "6cm": "5.7G", "3cm": "10G", "1.25cm": "24G", "6mm": "47G", "4mm": "75G",
       "2.5mm": "122G", "2mm": "134G", "1mm": "241G"}
#: CATEGORY-BAND aus dem ADIF-Band
KAT_BAND = {**{b: b.upper() for b in ("160m", "80m", "40m", "20m", "15m", "10m", "6m", "4m", "2m")},
            "70cm": "432", "23cm": "1.2G", "13cm": "2.3G", "9cm": "3.4G", "6cm": "5.7G", "3cm": "10G",
            "1.25cm": "24G"}


@dataclass
class CabrilloVorgabe:
    """Kopfangaben und Austausch; werden in den Einstellungen gemerkt (nur lokal)."""
    contest: str = ""
    austausch: str = "rst_nr"
    operator: str = "SINGLE-OP"
    leistung: str = "LOW"
    assistiert: str = "NON-ASSISTED"
    sender: str = "ONE"
    name: str = ""
    adresse: str = ""
    email: str = ""
    location: str = ""
    operators: str = ""
    soapbox: str = ""
    snr_als_599: bool = True      # dB-Rapporte digitaler Betriebsarten als 599 ausgeben
    erste_nummer: int = 1


def cab_modus(mode: str, submode: str = "") -> str:
    m = (mode or "").upper()
    if m == "CW":
        return "CW"
    if m in ("SSB", "AM", "USB", "LSB"):
        return "PH"
    if m == "FM":
        return "FM"
    if m == "RTTY":
        return "RY"
    return "DG"


def frequenz(satz: dict) -> str:
    band = (satz.get("BAND") or "").lower()
    if band in VHF:
        return VHF[band]
    try:
        return str(int(round(float(satz.get("FREQ", "0")) * 1000)))
    except ValueError:
        return "0"


def _rst(wert: str, modus: str, als_599: bool) -> str:
    w = (wert or "").strip()
    if not w:
        return "599" if modus in ("CW", "RY", "DG") else "59"
    if als_599 and re.fullmatch(r"[+-]?\d{1,2}", w) and (w.startswith(("-", "+")) or int(w) < 10):
        return "599" if modus in ("CW", "RY", "DG") else "59"     # S/N in dB statt RST
    return w


@dataclass
class Ergebnis:
    text: str
    qsos: int
    warnungen: list[str] = field(default_factory=list)


def erzeugen(saetze: list[dict], rufzeichen: str, locator: str, v: CabrilloVorgabe,
             erstellt: dt.datetime | None = None, eigener_dok: str = "") -> Ergebnis:
    """Cabrillo-Text aus ADIF-Sätzen (zeitlich sortiert)."""
    saetze = sorted(saetze, key=lambda s: (s.get("QSO_DATE", ""), s.get("TIME_ON", "")))
    ruf = (rufzeichen or "").upper()
    loc = (locator or "")[:6].upper()
    warn: list[str] = []
    zeilen = []
    modi, baender = set(), set()
    nummer = v.erste_nummer
    for i, s in enumerate(saetze, 1):
        modus = cab_modus(s.get("MODE", ""), s.get("SUBMODE", ""))
        modi.add(modus)
        baender.add((s.get("BAND") or "").lower())
        datum = s.get("QSO_DATE", "")
        datum = f"{datum[:4]}-{datum[4:6]}-{datum[6:8]}" if len(datum) == 8 else datum
        zeit = (s.get("TIME_ON", "") + "0000")[:4]
        gegen = (s.get("CALL") or "").upper()
        eigen = (s.get("STATION_CALLSIGN") or ruf).upper()
        rst_s, rst_r = _rst(s.get("RST_SENT", ""), modus, v.snr_als_599), _rst(s.get("RST_RCVD", ""), modus,
                                                                              v.snr_als_599)
        eigene_nr = s.get("STX") or f"{nummer:03d}"
        nummer = (int(s["STX"]) if str(s.get("STX", "")).isdigit() else nummer) + 1
        ihre_nr = s.get("SRX", "")
        ihr_loc = (s.get("GRIDSQUARE") or "").upper()
        mein_loc = (s.get("MY_GRIDSQUARE") or loc).upper()
        a = v.austausch
        if a == "loc":
            gesendet, empfangen = [mein_loc[:4]], [ihr_loc[:4]]
            if not ihr_loc:
                warn.append(f"{gegen} {datum} {zeit}: Locator der Gegenstation fehlt")
        elif a in ("rst_nr", "rst_nr_loc"):
            gesendet, empfangen = [rst_s, f"{int(eigene_nr):03d}" if str(eigene_nr).isdigit() else eigene_nr], \
                [rst_r, ihre_nr or "0"]
            if not ihre_nr:
                warn.append(f"{gegen} {datum} {zeit}: empfangene laufende Nummer fehlt (ADIF SRX)")
            if a == "rst_nr_loc":
                gesendet.append(mein_loc[:6])
                empfangen.append(ihr_loc[:6])
                if not ihr_loc:
                    warn.append(f"{gegen} {datum} {zeit}: Locator der Gegenstation fehlt")
        elif a == "rst_dok":
            mein_dok = (s.get("MY_DARC_DOK") or eigener_dok or "").upper()
            ihr_dok = (s.get("DARC_DOK") or "").upper()
            gesendet, empfangen = [rst_s, mein_dok], [rst_r, ihr_dok]
            if not ihr_dok:
                warn.append(f"{gegen} {datum} {zeit}: DOK der Gegenstation fehlt (ADIF DARC_DOK)")
            if not mein_dok:
                warn.append(f"{gegen} {datum} {zeit}: eigener DOK fehlt (Einstellungen → Station)")
        elif a == "rst_loc":
            gesendet, empfangen = [rst_s, mein_loc[:6]], [rst_r, ihr_loc[:6]]
            if not ihr_loc:
                warn.append(f"{gegen} {datum} {zeit}: Locator der Gegenstation fehlt")
        else:
            gesendet, empfangen = [s.get("STX_STRING", "")], [s.get("SRX_STRING", "")]
            if not s.get("SRX_STRING"):
                warn.append(f"{gegen} {datum} {zeit}: empfangener Austausch fehlt (ADIF SRX_STRING)")
        gesendet = [x or "-" for x in gesendet]
        empfangen = [x or "-" for x in empfangen]
        zeilen.append(f"QSO: {frequenz(s):>5} {modus} {datum} {zeit} {eigen:<13} {' '.join(f'{x:<6}' for x in gesendet)} "
                      f"{gegen:<13} {' '.join(f'{x:<6}' for x in empfangen)}".rstrip())
    kat_modus = "MIXED" if len(modi) > 1 else {"CW": "CW", "PH": "SSB", "FM": "FM", "RY": "RTTY", "DG": "DIGI"}.get(
        next(iter(modi), "DG"), "DIGI")
    kat_band = KAT_BAND.get(next(iter(baender)), "ALL") if len(baender) == 1 else "ALL"
    erstellt = erstellt or dt.datetime.now(dt.timezone.utc)
    kopf = ["START-OF-LOG: 3.0", f"CREATED-BY: HAM Operator Toolbox {__version__}", f"CONTEST: {v.contest or 'UNBEKANNT'}",
            f"CALLSIGN: {ruf}", f"CATEGORY-OPERATOR: {v.operator}", f"CATEGORY-ASSISTED: {v.assistiert}",
            f"CATEGORY-BAND: {kat_band}", f"CATEGORY-MODE: {kat_modus}", f"CATEGORY-POWER: {v.leistung}",
            f"CATEGORY-TRANSMITTER: {v.sender}", f"GRID-LOCATOR: {loc}"]
    for schl, wert in (("LOCATION", v.location), ("OPERATORS", v.operators or ruf), ("NAME", v.name),
                       ("EMAIL", v.email)):
        if wert:
            kopf.append(f"{schl}: {wert}")
    for z in (v.adresse or "").splitlines():
        if z.strip():
            kopf.append(f"ADDRESS: {z.strip()}")
    for z in (v.soapbox or "").splitlines():
        if z.strip():
            kopf.append(f"SOAPBOX: {z.strip()}")
    kopf.append(f"X-Q: erstellt {erstellt:%Y-%m-%d %H:%M} UTC, {len(zeilen)} QSOs")
    if not v.contest:
        warn.insert(0, "Contest-Name fehlt (CONTEST)")
    if not ruf:
        warn.insert(0, "Eigenes Rufzeichen fehlt (Einstellungen → Station)")
    return Ergebnis("\r\n".join(kopf + zeilen + ["END-OF-LOG:"]) + "\r\n", len(zeilen), warn)


def zeitraum(saetze: list[dict], von: dt.datetime, bis: dt.datetime) -> list[dict]:
    """Sätze mit QSO-Beginn im UTC-Zeitraum [von, bis]."""
    aus = []
    for s in saetze:
        try:
            t = dt.datetime.strptime(s.get("QSO_DATE", "") + (s.get("TIME_ON", "") + "000000")[:6], "%Y%m%d%H%M%S")
        except ValueError:
            continue
        t = t.replace(tzinfo=dt.timezone.utc)
        if von <= t <= bis:
            aus.append(s)
    return aus
