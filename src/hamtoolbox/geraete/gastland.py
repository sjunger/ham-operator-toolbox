"""Gastbetrieb im Ausland: Wer darf was nach den CEPT-Regeln, und welche Bänder gibt das Gastland frei.

Rechtsgrundlagen (Stand der Anhänge):
* CEPT T/R 61-01 (Anhang 2 vom 16.02.2024, Anhang 4 vom 18.10.2024): Die CEPT-Lizenz (deutsche Klasse A) erlaubt
  „alle Frequenzbänder, die dem Amateurfunkdienst und dem Amateurfunkdienst über Satelliten zugewiesen und im
  besuchten Land zugelassen sind“ (Anhang 1). Nicht-CEPT-Länder in Anhang 4 mit eigenen Rechten (USA: Amateur
  Extra; Kanada: Advanced; Australien und Neuseeland: alle zugewiesenen Amateurbänder).
* ECC/REC (05)06 (Anhang 2 vom 16.02.2024): CEPT-Einsteigerlizenz (deutsche Klasse E) – nur in den dort
  genannten Ländern, mit den Rechten der jeweils gleichgestellten Landesklasse; Finnland: eigene Rechte, höchstens
  die finnische Einsteigerklasse; USA (Anhang 4): die Rechte der eigenen CEPT-Einsteigerlizenz.
* Deutsche Klasse N hat keine CEPT-Entsprechung.

Bänder und Gastrechte je Land: CEPT-Länderliste des DARC (DK5JI, „Countries with CEPT Licence“, tagesaktuell;
Auszug der Tatsachen in data/gastlaender.json, erzeugt mit werkzeuge/gastland_daten.py) – Spalten „Full“ (Klasse A)
und „Novice“ (Klasse E), Kurzzeitbetrieb ohne Gastgenehmigung. Fehlt ein Land dort, gelten die Bänder der
IARU-Region als Näherung, und die Oberfläche weist darauf hin. Die Bestimmungen des Gastlands gehen immer vor.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Gastland:
    praefix: str                     # DXCC-Hauptpräfix (cty.dat)
    name: str
    klasse_a: bool                   # Gastbetrieb mit Klasse A (T/R 61-01 bzw. Abkommen)
    praefix_a: str                   # zu verwendender Präfix
    klasse_e: str                    # "" keine Gastrechte; "eigene" eigene Klasse-E-Rechte; sonst Landesklasse
    praefix_e: str = ""
    baender_a: tuple[tuple[int, int], ...] | None = None   # verifizierte Bänder der höchsten Klasse
    quelle_baender: str = ""
    hinweis: str = ""
    baender_e: tuple[tuple[int, int], ...] | None = None   # Bänder für CEPT-Einsteiger (Klasse E)
    quelle_e: str = ""


LAENDER: dict[str, Gastland] = {g.praefix: g for g in (
    # Nachbarländer
    Gastland("ON", "Belgium", True, "ON", "B", "ON"),
    Gastland("PA", "Netherlands", True, "PA", "N", "PD"),
    Gastland("LX", "Luxembourg", True, "LX", "CEPT Novice", "LX6"),
    Gastland("F", "France", True, "F", ""),
    Gastland("HB", "Switzerland", True, "HB9", "3", "HB3"),
    Gastland("OE", "Austria", True, "OE", "CEPT novice licence", "OE"),
    Gastland("OK", "Czech Republic", True, "OK", "N", "OK"),
    Gastland("SP", "Poland", True, "SP", "3", "SP"),
    Gastland("OZ", "Denmark", True, "OZ", "B", "OZ"),
    # weitere EU/CEPT
    Gastland("G", "England", True, "M", ""),
    Gastland("GM", "Scotland", True, "MM", ""),
    Gastland("GW", "Wales", True, "MW", ""),
    Gastland("GI", "Northern Ireland", True, "MI", ""),
    Gastland("EI", "Ireland", True, "EI", ""),
    Gastland("I", "Italy", True, "I", ""),
    Gastland("EA", "Spain", True, "EA", ""),
    Gastland("CT", "Portugal", True, "CT7", "2", "CS7"),
    Gastland("SM", "Sweden", True, "SM", ""),
    Gastland("LA", "Norway", True, "LA", ""),
    Gastland("OH", "Finland", True, "OH", "eigene", "OH",
             hinweis="Class E: own privileges, at most those of the Finnish entry class"),
    Gastland("9A", "Croatia", True, "9A", "P", "9A"),
    Gastland("S5", "Slovenia", True, "S5", "N", "S5"),
    Gastland("HA", "Hungary", True, "HA", "CEPT Novice", "HA"),
    # außerhalb der CEPT
    Gastland("K", "USA", True, "W/K (state)", "eigene", "W/K",
             hinweis="Class A with the privileges of the Amateur Extra (T/R 61-01 Annex 4); class E with its own privileges "
             "(ECC/REC (05)06 Anhang 4)"),
    Gastland("VE", "Canada", True, "VE/VO/VY", "", hinweis="Class A with the privileges of the Advanced qualification"),
    Gastland("VK", "Australia", True, "VK", "", hinweis="Class A: all allocated amateur bands, up to 365 days"),
    Gastland("ZL", "New Zealand", True, "ZL", "", hinweis="Class A: all allocated amateur bands, up to 90 days"),
    Gastland("JA", "Japan", False, "", "",
             hinweis="Japan does not take part in T/R 61-01 – guest operation only with its own Japanese license"),
)}


def land(praefix: str | None) -> Gastland | None:
    return LAENDER.get((praefix or "").upper().lstrip("*"))


def recht(praefix: str, klasse: str) -> tuple[bool, str]:
    """Darf diese deutsche Klasse im Gastland senden? (ja/nein, Erklärung für die Oberfläche)"""
    g = land(praefix)
    if klasse == "N":
        return False, "Class N has no CEPT equivalent – RX only abroad"
    d = darc(praefix)
    if d is not None and d.get("short_voll") is not None:
        name = g.name if g else DARC_NAMEN.get(praefix.upper(), praefix)
        if klasse == "A" and not d["short_voll"]:
            return False, f"{name}: no short-term operation with a CEPT license without a guest permit ({quelle()})"
        if klasse == "E" and not d["short_novice"]:
            return False, f"{name}: no guest privileges for CEPT novices – RX only ({quelle()})"
        bez = (f"as {g.praefix_a}/…" if klasse == "A" else f"as {g.praefix_e or g.praefix_a}/…") if g else ""
        return True, f"{name}: class {klasse} {bez} – bands per {quelle()}".replace("  ", " ")
    if g is None:
        return True, f"Guest country {praefix}: rules not available – bands of the region as an approximation"
    if klasse == "A":
        if not g.klasse_a:
            return False, f"{g.name}: {g.hinweis or 'no guest operation under T/R 61-01'}"
        return True, f"{g.name}: class A under T/R 61-01 as {g.praefix_a}/…" + (f" – {g.hinweis}" if g.hinweis else "")
    if not g.klasse_e:
        return False, f"{g.name}: no guest privileges for CEPT novices (ECC/REC (05)06) – RX only"
    if g.klasse_e == "eigene":
        return True, f"{g.name}: class E with its own privileges" + (f" – {g.hinweis}" if g.hinweis else "")
    if g.baender_e:
        return True, f"{g.name}: class E under ECC/REC (05)06 as national class {g.klasse_e} ({g.praefix_e}/…)"
    return True, (f"{g.name}: class E under ECC/REC (05)06 as national class {g.klasse_e} ({g.praefix_e}/…); "
                  "Entry-level bands of the country not available – German class E bands as an approximation")


def baender(praefix: str, klasse: str) -> tuple[tuple[int, int], ...] | None:
    """Bänder der Klasse im Gastland (sonst None: Näherung über Region bzw. deutsche Klasse E)."""
    d = darc(praefix)
    if d is not None:
        liste = d.get("voll") if klasse == "A" else d.get("novice") if klasse == "E" else None
        if liste:
            return tuple((int(a), int(b)) for a, b in liste)
    g = land(praefix)
    if g is None:
        return None
    return g.baender_a if klasse == "A" else g.baender_e if klasse == "E" else None


#: DXCC-Hauptpräfix (cty.dat) → Abschnitt der DARC-Länderliste (bei Frankreich/USA je Region)
DARC_NAMEN = {
    "ZA": "Albania", "C3": "Andorra", "P4": "Aruba", "VK": "Australia", "OE": "Austria", "4J": "Azerbaijan",
    "EU": "Belarus", "ON": "Belgium", "E7": "Bosnia and Herzegovina", "LZ": "Bulgaria", "VE": "Canada",
    "ZF": "Cayman Islands", "9A": "Croatia", "PJ2": "Curaçao", "5B": "Cyprus", "OK": "Czech Republic",
    "OZ": "Denmark", "ES": "Estonia", "OH": "Finland", "F": "France – ITU Region 1", "4L": "Georgia",
    "DL": "Germany", "SV": "Greece", "OX": "Greenland", "VR": "Hong Kong", "HA": "Hungary", "TF": "Iceland",
    "EI": "Ireland", "4X": "Israel", "I": "Italy", "JA": "Japan", "YL": "Latvia", "HB0": "Liechtenstein",
    "LY": "Lithuania", "LX": "Luxembourg", "9H": "Malta", "ER": "Moldova", "3A": "Monaco", "4O": "Montenegro",
    "PA": "Netherlands", "ZL": "New Zealand", "Z3": "North Macedonia", "LA": "Norway", "OA": "Peru",
    "SP": "Poland", "CT": "Portugal", "YO": "Romania", "UA": "Russian Federation", "UA9": "Russian Federation",
    "T7": "San Marino", "YU": "Serbia", "PJ7": "Sint Maarten", "OM": "Slovak Republic", "S5": "Slovenia",
    "ZS": "South Africa", "EA": "Spain", "SM": "Sweden", "HB": "Switzerland", "TA": "Türkiye", "UR": "Ukraine",
    "G": "United Kingdom of Great Britain and Northern", "GM": "United Kingdom of Great Britain and Northern",
    "GW": "United Kingdom of Great Britain and Northern", "GI": "United Kingdom of Great Britain and Northern",
    "K": "United States of America – ITU Region 2", "KH6": "United States of America – ITU Region 3",
    "HV": "Vatican City", "PJ4": "Caribbean Netherlands",
}


@lru_cache(maxsize=1)
def _liste() -> dict:
    pfad = Path(__file__).resolve().parents[1] / "data" / "gastlaender.json"
    try:
        return json.loads(pfad.read_text("utf-8"))
    except (OSError, ValueError):
        return {"laender": {}, "stand": ""}


def darc(praefix: str) -> dict | None:
    """Eintrag der DARC-Länderliste zum Präfix (oder None)."""
    name = DARC_NAMEN.get((praefix or "").upper().lstrip("*"))
    return _liste()["laender"].get(name) if name else None


def quelle() -> str:
    return f"DARC CEPT country list (DK5JI), as of {_liste().get('stand', '')}"
