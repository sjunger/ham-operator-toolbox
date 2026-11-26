"""ADIF-Log (ADIF 3.1): QSOs an eine Logdatei anhängen, wie `wsjtx_log.adi` bei WSJT-X.

Das Eintragen der QSOs (Log-Dialog nach RR73/73) folgt mit dem Senden in Phase 3; dieser Baustein
schreibt und liest die Datei.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path

from hamtoolbox import __version__
from hamtoolbox.dienste import pfade

DATEINAME = "hamtoolbox_log.adi"

#: ADIF-Bandbezeichnungen (untere/obere Grenze in MHz), Auszug der Spezifikation
BAENDER = (
    ("2190m", 0.1357, 0.1378), ("630m", 0.472, 0.479), ("160m", 1.8, 2.0), ("80m", 3.5, 4.0),
    ("60m", 5.06, 5.45), ("40m", 7.0, 7.3), ("30m", 10.1, 10.15), ("20m", 14.0, 14.35),
    ("17m", 18.068, 18.168), ("15m", 21.0, 21.45), ("12m", 24.89, 24.99), ("10m", 28.0, 29.7),
    ("6m", 50.0, 54.0), ("4m", 70.0, 71.0), ("2m", 144.0, 148.0), ("70cm", 420.0, 450.0),
    ("23cm", 1240.0, 1300.0), ("13cm", 2300.0, 2450.0), ("9cm", 3300.0, 3500.0), ("6cm", 5650.0, 5925.0),
    ("3cm", 10000.0, 10500.0), ("1.25cm", 24000.0, 24250.0),
)


def band(freq_hz: float) -> str:
    mhz = freq_hz / 1e6
    return next((n for n, a, b in BAENDER if a <= mhz <= b), "")


@dataclass
class Qso:
    rufzeichen: str
    modus: str                 # FT8, FT4, Q65 …
    freq_hz: float             # Sendefrequenz der Gegenstation (Dial + Audio)
    beginn: float              # Unix-Zeit
    ende: float
    rst_gesendet: str = ""
    rst_empfangen: str = ""
    locator: str = ""
    eigen_rufzeichen: str = ""
    eigen_locator: str = ""
    kommentar: str = ""
    leistung_w: float | None = None


def _feld(name: str, wert: str) -> str:
    return f"<{name}:{len(wert.encode('utf-8'))}>{wert} " if wert else ""


def kopf() -> str:
    jetzt = time.strftime("%Y%m%d %H%M%S", time.gmtime())
    return (f"HAM Operator Toolbox ADIF-Export\n{_feld('ADIF_VER', '3.1.4')}{_feld('PROGRAMID', 'HAM Operator Toolbox')}"
            f"{_feld('PROGRAMVERSION', __version__)}{_feld('CREATED_TIMESTAMP', jetzt)}<EOH>\n")


def _adif_modus(m: str) -> tuple[str, str]:
    """ADIF 3.1.4: FT4 und Q65 sind Untermodi von MFSK; JT65A–C bzw. JT4A–G Untermodi von JT65 bzw. JT4;
    PSK31/63/125 Untermodi von PSK."""
    m = m.upper()
    if m in ("FT4", "FT2") or m.startswith("Q65"):
        return "MFSK", m if m in ("FT4", "FT2") else "Q65"      # FT2: Untermodus seit ADIF 3.1.7
    if m in ("PSK31", "PSK63", "PSK125"):
        return "PSK", m
    if m.startswith("RTTY"):
        return "RTTY", ""
    if m.startswith("FREEDV"):
        return "DIGITALVOICE", "FREEDV"
    if m == "JS8" or m.startswith("JS8-"):
        return "MFSK", "JS8"                 # ADIF 3.1.4: JS8 ist Untermodus von MFSK
    if m == "PACKET":
        return "PKT", ""
    if m == "KG-STV":
        return "SSTV", ""                    # ADIF kennt KG-STV nicht; Bildbetrieb als SSTV
    if m == "HELL":
        return "HELL", ""                    # Feld-Hell ist die Grundform von HELL (ADIF)
    if m.startswith("OLIVIA-"):
        _, t, b = m.split("-")
        return "OLIVIA", f"OLIVIA {t}/{b}"
    for fam in ("JT65", "JT4"):
        if m.startswith(fam) and len(m) == len(fam) + 1:
            return fam, m
    return m, ""


def datensatz(q: Qso) -> str:
    modus, untermodus = _adif_modus(q.modus)
    teile = [
        _feld("CALL", q.rufzeichen.upper()), _feld("GRIDSQUARE", q.locator),
        _feld("MODE", modus), _feld("SUBMODE", untermodus),
        _feld("RST_SENT", q.rst_gesendet), _feld("RST_RCVD", q.rst_empfangen),
        _feld("QSO_DATE", time.strftime("%Y%m%d", time.gmtime(q.beginn))),
        _feld("TIME_ON", time.strftime("%H%M%S", time.gmtime(q.beginn))),
        _feld("QSO_DATE_OFF", time.strftime("%Y%m%d", time.gmtime(q.ende))),
        _feld("TIME_OFF", time.strftime("%H%M%S", time.gmtime(q.ende))),
        _feld("BAND", band(q.freq_hz)), _feld("FREQ", f"{q.freq_hz / 1e6:.6f}"),
        _feld("STATION_CALLSIGN", q.eigen_rufzeichen.upper()), _feld("MY_GRIDSQUARE", q.eigen_locator),
        _feld("TX_PWR", f"{q.leistung_w:g}" if q.leistung_w else ""), _feld("COMMENT", q.kommentar),
    ]
    return "".join(teile) + "<EOR>\n"


def datei() -> Path:
    return pfade.config_dir() / DATEINAME


def eintragen(q: Qso, pfad: Path | None = None) -> Path:
    pfad = pfad or datei()
    neu = not pfad.exists()
    with open(pfad, "a", encoding="utf-8") as fh:
        if neu:
            fh.write(kopf())
        fh.write(datensatz(q))
    return pfad


_FELD_RE = re.compile(r"<([A-Za-z_]+):(\d+)(?::[A-Za-z])?>", re.IGNORECASE)


def lesen(pfad: Path | None = None) -> list[dict[str, str]]:
    """Alle Datensätze als Wörterbücher (Feldnamen in Großbuchstaben)."""
    return lesen_text((pfad or datei()).read_text(encoding="utf-8", errors="replace"))


def lesen_text(text: str) -> list[dict[str, str]]:
    eoh = text.upper().find("<EOH>")
    text = text[eoh + 5:] if eoh >= 0 else text
    saetze, aktuell, pos = [], {}, 0
    while pos < len(text):
        m = _FELD_RE.search(text, pos)
        eor = text.upper().find("<EOR>", pos)
        if eor >= 0 and (m is None or eor < m.start()):
            saetze.append(aktuell)
            aktuell, pos = {}, eor + 5
            continue
        if m is None:
            break
        laenge = int(m.group(2))
        wert_b = text[m.end():].encode("utf-8")[:laenge].decode("utf-8", errors="ignore")
        aktuell[m.group(1).upper()] = wert_b
        pos = m.end() + len(wert_b)
    return saetze
