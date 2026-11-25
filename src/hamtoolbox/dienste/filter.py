"""Filter für Band Activity und Wasserfall: am UTC-Tag bzw. auf Band und Betriebsart gearbeitete Stationen
markieren oder ausblenden, Blacklist (ausblenden), Wish-List (hervorheben, Ton), neues DXCC, nur CQ, Mindest-SNR.

Listeneinträge: Rufzeichen oder Muster mit * und ? (DL1ABC, VK0*, */P), „dxcc:“ mit Hauptpräfix oder Name des
Gebiets (dxcc:3D2, dxcc:Fiji), „loc:“ mit Locatoranfang (loc:JO, loc:IO91).
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field

from hamtoolbox.dienste.laender import Laender


@dataclass
class Filterregeln:
    tag_markieren: bool = True           # am UTC-Tag gearbeitet
    tag_ausblenden: bool = False
    band_markieren: bool = True          # auf Band und Betriebsart schon gearbeitet
    band_ausblenden: bool = False
    nur_cq: bool = False
    min_snr: int = -30
    neues_dxcc: bool = True              # nie gearbeitetes DXCC-Gebiet hervorheben
    wunsch_ton: bool = True
    dxpeditionen: bool = True            # Rufzeichen aus dem DXpeditionskalender hervorheben (violett, Ton)
    blacklist: list = field(default_factory=list)
    wunschliste: list = field(default_factory=list)


@dataclass
class Gearbeitet:
    """Aus dem Logbuch: Rufzeichen je UTC-Tag, je (Band, Betriebsart) und gearbeitete DXCC-Gebiete."""
    tag: set = field(default_factory=set)              # Rufzeichen am heutigen UTC-Tag
    band_modus: set = field(default_factory=set)       # (Rufzeichen, Band, Betriebsart)
    dxcc: set = field(default_factory=set)             # Hauptpräfixe
    tag_datum: str = ""


@dataclass
class Bewertung:
    zeigen: bool = True
    art: str = ""                 # "", "cq", "an_mich", "wunsch", "dxped", "neu", "gearbeitet"
    grund: str = ""
    wunsch: bool = False


def _basis(ruf: str) -> str:
    """Rufzeichen ohne Portabel-Zusätze für den Vergleich mit dem Log (DL1ABC/P → DL1ABC)."""
    teile = [t for t in ruf.upper().strip("<>").split("/") if t]
    return max(teile, key=len) if teile else ""


def trifft(eintrag: str, ruf: str, locator: str, laender: Laender | None) -> bool:
    e = eintrag.strip()
    if not e or e.startswith("#"):
        return False
    klein = e.lower()
    if klein.startswith("dxcc:"):
        ziel = e[5:].strip().upper()
        g = laender.gebiet(ruf) if laender else None
        return bool(g) and (g.praefix.upper().rstrip("*") == ziel.rstrip("*") or g.name.upper() == ziel)
    if klein.startswith("loc:"):
        return bool(locator) and locator.upper().startswith(e[4:].strip().upper())
    r = ruf.upper()
    return fnmatch.fnmatchcase(r, e.upper()) or fnmatch.fnmatchcase(_basis(r), e.upper())


def bewerten(ruf: str, text: str, snr: int, band: str, modus: str, eigen: str, locator: str,
             r: Filterregeln, g: Gearbeitet, laender: Laender | None = None, dxped=None) -> Bewertung:
    """Bewertung einer Dekodierung; `band`/`modus` in ADIF-Schreibweise (20m, FT8 bzw. MFSK/FT4 …);
    `dxped`: DXpedition aus dem Kalender, die zum Rufzeichen gehört (oder None)."""
    woerter = text.upper().split()
    an_mich = bool(eigen) and eigen.upper() in woerter
    cq = bool(woerter) and woerter[0] == "CQ"
    b = Bewertung(art="an_mich" if an_mich else "cq" if cq else "")
    basis = _basis(ruf)
    if an_mich:
        return b                                        # Anrufe an mich nie ausblenden, auch nicht per Blacklist
    if ruf and any(trifft(e, ruf, locator, laender) for e in r.blacklist):
        return Bewertung(False, b.art, "Blacklist")
    if r.nur_cq and not cq:
        return Bewertung(False, b.art, "nur CQ")
    if snr < r.min_snr:
        return Bewertung(False, b.art, f"SNR unter {r.min_snr} dB")
    if ruf and any(trifft(e, ruf, locator, laender) for e in r.wunschliste):
        return Bewertung(True, "wunsch", "Wish-List", True)
    if ruf and dxped is not None and r.dxpeditionen:
        neu_band = not (basis and (basis, band.lower(), modus.upper()) in g.band_modus)
        if neu_band:
            return Bewertung(True, "dxped", f"DXpedition {dxped.gebiet}".strip(), True)
    if ruf and r.neues_dxcc and laender and g.dxcc is not None:
        geb = laender.gebiet(ruf)
        if geb and geb.praefix not in g.dxcc:
            return Bewertung(True, "neu", f"neues DXCC: {geb.name}")
    if basis and basis in g.tag:
        if r.tag_ausblenden:
            return Bewertung(False, b.art, "heute gearbeitet")
        if r.tag_markieren:
            return Bewertung(True, "gearbeitet", "heute (UTC) schon gearbeitet")
    if basis and (basis, band.lower(), modus.upper()) in g.band_modus:
        if r.band_ausblenden:
            return Bewertung(False, b.art, "auf Band/Betriebsart gearbeitet")
        if r.band_markieren:
            return Bewertung(True, "gearbeitet", "auf diesem Band in dieser Betriebsart schon gearbeitet")
    return b


def gearbeitet_aus_log(saetze: list[dict], tag: str, laender: Laender | None = None) -> Gearbeitet:
    g = Gearbeitet(tag_datum=tag)
    for s in saetze:
        ruf = _basis(s.get("CALL", ""))
        if not ruf:
            continue
        if s.get("QSO_DATE") == tag:
            g.tag.add(ruf)
        modi = {s.get("MODE", "").upper(), s.get("SUBMODE", "").upper()} - {""}
        for m in modi:
            g.band_modus.add((ruf, s.get("BAND", "").lower(), m))
        if laender:
            geb = laender.gebiet(s.get("CALL", ""))
            if geb:
                g.dxcc.add(geb.praefix)
    return g
