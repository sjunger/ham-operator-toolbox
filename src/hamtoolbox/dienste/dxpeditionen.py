"""DXpeditionskalender aus NG3K ADXO (Announced DX Operations, https://www.ng3k.com/Misc/adxo.html) und den
Meldungen von DX-World (https://www.dx-world.net/feed/), zusammengeführt nach Rufzeichen und einen Tag im
Konfigurationsordner zwischengespeichert (`dxpeditionen.json`).

NG3K liefert je Zeile Beginn, Ende, Gebiet, Rufzeichen, QSL-Weg und einen Infotext („160-6m; CW SSB FT8 (f/h);
planned FT8 QRGs: 7056, 10131, 14090 …“). Aus dem Infotext werden Frequenzen in kHz mit der zuletzt genannten
Betriebsart gelesen – das sind die abweichenden Frequenzen, auf denen die Expedition statt der üblichen ruft.
DX-World nennt in der Überschrift Rufzeichen und Gebiet („VK9XY – Christmas Island“), aber selten Daten; solche
Einträge gelten als „angekündigt“ und werden 60 Tage nach der Meldung nicht mehr angezeigt.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import logging
import re
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from hamtoolbox.dienste import pfade

log = logging.getLogger(__name__)

NG3K = "https://www.ng3k.com/Misc/adxo.html"
DXWORLD = "https://www.dx-world.net/feed/"
DATEI = "dxpeditionen.json"
GUELTIG_S = 86400
DXWORLD_TAGE = 60

_MONATE = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                                       "Dec"), 1)}
_RUF = re.compile(r"^(?:[A-Z0-9]{1,4}/)?(?:[A-Z]{1,2}|\d[A-Z]{1,2}|[A-Z]\d)\d{1,4}[A-Z]{1,4}(?:/[A-Z0-9]{1,4})?$")
#: Betriebsarten, die im Infotext vor Frequenzen stehen können (längere zuerst)
_MODI = ("FT8", "FT4", "RTTY", "PSK31", "PSK", "Q65", "MSK144", "JT65", "CW", "SSB", "FM", "SSTV")
_MODUS_RE = re.compile(r"\b(" + "|".join(_MODI) + r")\b", re.IGNORECASE)
_ZAHL = re.compile(r"(?<![\d.])(\d{4,6}(?:\.\d{1,3})?)(?![\d])")
#: Amateurfunkbänder in kHz (Region 1, großzügig), für Zahlen im Infotext
_BAENDER_KHZ = ((1810, 2000), (3500, 3800), (5351, 5367), (7000, 7200), (10100, 10150), (14000, 14350),
                (18068, 18168), (21000, 21450), (24890, 24990), (28000, 29700), (50000, 54000), (70000, 70500),
                (144000, 146000))


@dataclass
class Frequenz:
    khz: float
    modus: str = ""          # FT8, CW … (leer: nicht genannt)
    hinweis: str = ""        # z. B. „F/H“

    @property
    def dial_hz(self) -> float:
        return self.khz * 1000.0


@dataclass
class DXpedition:
    rufzeichen: list[str]
    gebiet: str = ""
    beginn: str = ""         # JJJJ-MM-TT, leer = unbekannt
    ende: str = ""
    qsl: str = ""
    info: str = ""
    frequenzen: list[Frequenz] = field(default_factory=list)
    quellen: list[str] = field(default_factory=list)       # „NG3K“, „DX-World“
    links: list[str] = field(default_factory=list)
    gemeldet: str = ""       # JJJJ-MM-TT der DX-World-Meldung

    @property
    def anzeige_ruf(self) -> str:
        return " / ".join(self.rufzeichen)

    def aktiv(self, heute: dt.date) -> bool:
        if self.beginn and self.ende:
            return dt.date.fromisoformat(self.beginn) <= heute <= dt.date.fromisoformat(self.ende)
        return False

    def kommend(self, heute: dt.date) -> bool:
        return bool(self.beginn) and dt.date.fromisoformat(self.beginn) > heute

    def vorbei(self, heute: dt.date) -> bool:
        if self.ende:
            return dt.date.fromisoformat(self.ende) < heute
        if self.gemeldet:
            return (heute - dt.date.fromisoformat(self.gemeldet)).days > DXWORLD_TAGE
        return False

    def zustand(self, heute: dt.date) -> str:
        if self.aktiv(heute):
            return "QRV"
        if self.kommend(heute):
            return "upcoming"
        if self.vorbei(heute):
            return "vorbei"
        return "announced"


# --- Hilfen ------------------------------------------------------------------------------------------
def _text(fragment: str) -> str:
    t = re.sub(r"<br\s*/?>", " ", fragment, flags=re.IGNORECASE)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    return re.sub(r"\s+", " ", t).strip()


def _datum(feld: str) -> str:
    """„2026 Oct20“ → „2026-10-20“."""
    m = re.match(r"(\d{4})\s*([A-Za-z]{3})\s*(\d{1,2})", feld.strip())
    if not m or m.group(2).title() not in _MONATE:
        return ""
    try:
        return dt.date(int(m.group(1)), _MONATE[m.group(2).title()], int(m.group(3))).isoformat()
    except ValueError:
        return ""


def ist_rufzeichen(t: str) -> bool:
    return bool(_RUF.match(t.upper()))


def frequenzen_aus_text(text: str) -> list[Frequenz]:
    """Frequenzen in kHz aus einem Infotext, je Abschnitt (durch „;“ getrennt) mit der zuletzt davor genannten
    Betriebsart; Zahlen außerhalb der Amateurfunkbänder (Jahre, IOTA-Nummern …) werden übergangen."""
    aus: list[Frequenz] = []
    gesehen = set()
    fh = "F/H" if re.search(r"f/h|fox|hound", text, re.IGNORECASE) else ""      # gilt für FT8/FT4 im ganzen Text
    for abschnitt in re.split(r"[;\n]", text):
        modus = ""
        pos = 0
        for m in _ZAHL.finditer(abschnitt):
            for mm in _MODUS_RE.finditer(abschnitt, pos, m.start()):
                modus = mm.group(1).upper()
            pos = m.end()
            khz = float(m.group(1))
            if khz > 1_000_000:                        # Angabe in Hz
                khz /= 1000
            if not any(a <= khz <= b for a, b in _BAENDER_KHZ):
                continue
            if not modus:
                nach = _MODUS_RE.search(abschnitt, m.end())
                modus_eintrag = nach.group(1).upper() if nach else ""
            else:
                modus_eintrag = modus
            schluessel = (khz, modus_eintrag)
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            aus.append(Frequenz(khz, modus_eintrag, fh if modus_eintrag in ("FT8", "FT4") else ""))
    return aus


# --- NG3K ADXO ---------------------------------------------------------------------------------------
def ng3k_lesen(seite: str) -> list[DXpedition]:
    aus = []
    for zeile in re.findall(r'<tr class="adxoitem"[^>]*>(.*?)</tr>', seite, flags=re.S | re.IGNORECASE):
        zellen = re.findall(r'<td([^>]*)>(.*?)</td>', zeile, flags=re.S | re.IGNORECASE)
        felder = {}
        for attr, inhalt in zellen:
            k = re.search(r'class="([^"]+)"', attr)
            k = k.group(1) if k else "call_zelle"
            felder.setdefault(k, []).append(inhalt)
        daten = felder.get("date", [])
        if len(daten) < 2:
            continue
        rufe: list[str] = []

        def dazu(r: str) -> None:
            r = urllib.parse.unquote(r).strip().upper()
            if r and ist_rufzeichen(r) and r not in rufe:
                rufe.append(r)

        for m in re.finditer(r'[?&;]c=([A-Za-z0-9/%]+)', zeile):          # dxwatch: tatsächlich gefunkt
            dazu(m.group(1))
        for m in re.finditer(r'<span class="call">(.*?)</span>', zeile, flags=re.S):
            for r in re.split(r"[\s,]+", _text(m.group(1))):
                dazu(r)
        for m in re.finditer(r'qrz\.com/db/([A-Za-z0-9/]+)', zeile):
            dazu(m.group(1))
        info = _text(" ".join(felder.get("info", [])))
        for m in re.finditer(r"\bas ([A-Z0-9/]{3,})", info):           # „By M0CFW as 3B9/M0CFW“
            dazu(m.group(1))
        # Heimatrufzeichen allein (NY9K neben VP2V/NY9K) nicht: sonst gälte die Station zu Hause als DXpedition
        teile = {t for r in rufe if "/" in r for t in r.split("/")}
        rufe = [r for r in rufe if "/" in r or r not in teile or len(r) <= 4 and r[0].isdigit()]
        if not rufe:
            continue
        aus.append(DXpedition(
            rufzeichen=rufe, gebiet=_text(" ".join(felder.get("cty", []))), beginn=_datum(_text(daten[0])),
            ende=_datum(_text(daten[1])), qsl=_text(" ".join(felder.get("qsl", []))), info=info,
            frequenzen=frequenzen_aus_text(info), quellen=["NG3K"], links=[NG3K]))
    return aus


# --- DX-World ----------------------------------------------------------------------------------------
def dxworld_lesen(feed: str) -> list[DXpedition]:
    aus = []
    for item in re.findall(r"<item>(.*?)</item>", feed, flags=re.S):
        def feld(name: str) -> str:
            m = re.search(rf"<{name}>(.*?)</{name}>", item, flags=re.S)
            if not m:
                return ""
            t = m.group(1)
            t = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", t, flags=re.S)
            return t
        titel = _text(feld("title"))
        teile = re.split(r"\s+[–—-]\s+", titel, maxsplit=1)
        if len(teile) < 2:
            continue
        rufe = [r.upper() for r in re.split(r"[\s,&]+|\s+and\s+", teile[0]) if r and ist_rufzeichen(r)]
        if not rufe:
            continue
        gemeldet = ""
        try:
            gemeldet = email.utils.parsedate_to_datetime(_text(feld("pubDate"))).date().isoformat()
        except (TypeError, ValueError):
            pass
        text = _text(feld("description"))
        text = re.sub(r"The post .*? first appeared on .*$", "", text).strip()
        aus.append(DXpedition(rufzeichen=rufe, gebiet=teile[1].strip(), info=text,
                              frequenzen=frequenzen_aus_text(text), quellen=["DX-World"],
                              links=[_text(feld("link"))], gemeldet=gemeldet))
    return aus


# --- Zusammenführen und Abfragen ---------------------------------------------------------------------
def zusammenfuehren(*listen: list[DXpedition]) -> list[DXpedition]:
    """Einträge mit gemeinsamem Rufzeichen vereinen (NG3K mit Daten zuerst, DX-World ergänzt Links/Frequenzen)."""
    aus: list[DXpedition] = []
    for liste in listen:
        for d in liste:
            ziel = next((a for a in aus if set(a.rufzeichen) & set(d.rufzeichen)), None)
            if ziel is None:
                aus.append(DXpedition(**{**asdict(d), "frequenzen": list(d.frequenzen)}))
                continue
            for r in d.rufzeichen:
                if r not in ziel.rufzeichen:
                    ziel.rufzeichen.append(r)
            for q in d.quellen:
                if q not in ziel.quellen:
                    ziel.quellen.append(q)
            for li in d.links:
                if li and li not in ziel.links:
                    ziel.links.append(li)
            bekannt = {(f.khz, f.modus) for f in ziel.frequenzen}
            ziel.frequenzen += [f for f in d.frequenzen if (f.khz, f.modus) not in bekannt]
            ziel.gemeldet = ziel.gemeldet or d.gemeldet
            if not ziel.beginn and d.beginn:
                ziel.beginn, ziel.ende = d.beginn, d.ende
            if d.info and d.info not in ziel.info:
                ziel.info = (ziel.info + " · " + d.info).strip(" ·") if ziel.info else d.info
    aus.sort(key=lambda d: (d.beginn or "9999", d.anzeige_ruf))
    return aus


class Kalender:
    def __init__(self, eintraege: list[DXpedition] | None = None, stand: float = 0.0):
        self.eintraege = eintraege or []
        self.stand = stand

    def aktuell(self, heute: dt.date | None = None) -> list[DXpedition]:
        """Alles außer vorbei: QRV, kommend, angekündigt."""
        heute = heute or dt.datetime.now(dt.timezone.utc).date()
        return [d for d in self.eintraege if not d.vorbei(heute)]

    def rufzeichen_aktiv(self, heute: dt.date | None = None) -> dict[str, DXpedition]:
        """Rufzeichen → DXpedition für alles, was heute QRV ist oder nur angekündigt (ohne Daten) wurde."""
        heute = heute or dt.datetime.now(dt.timezone.utc).date()
        aus = {}
        for d in self.eintraege:
            if d.aktiv(heute) or d.zustand(heute) == "announced":
                for r in d.rufzeichen:
                    aus[r] = d
        return aus

    def finde(self, ruf: str, heute: dt.date | None = None) -> DXpedition | None:
        r = ruf.upper().strip("<>")
        return self.rufzeichen_aktiv(heute).get(r) if r else None


# --- Laden mit Zwischenspeicher ----------------------------------------------------------------------
def _aus_json(text: str) -> Kalender:
    roh = json.loads(text)
    eintraege = []
    for e in roh.get("eintraege", []):
        e["frequenzen"] = [Frequenz(**f) for f in e.get("frequenzen", [])]
        eintraege.append(DXpedition(**e))
    return Kalender(eintraege, float(roh.get("stand", 0)))


def _holen(url: str, zeitlimit_s: float) -> str:
    anfrage = urllib.request.Request(url, headers={"User-Agent": "HAM Operator Toolbox"})
    with urllib.request.urlopen(anfrage, timeout=zeitlimit_s) as a:
        return a.read().decode("utf-8", errors="replace")


def laden(netz: bool = True, zeitlimit_s: float = 20.0, erzwingen: bool = False,
          datei: Path | None = None) -> Kalender:
    datei = datei or pfade.config_dir() / DATEI
    alt = Kalender()
    if datei.exists():
        try:
            alt = _aus_json(datei.read_text(encoding="utf-8"))
        except (ValueError, TypeError, KeyError) as exc:
            log.warning("DXpedition calendar in the cache unreadable: %s", exc)
        if not erzwingen and time.time() - alt.stand < GUELTIG_S and alt.eintraege:
            return alt
    if not netz:
        return alt
    listen = []
    for name, url, leser in (("NG3K", NG3K, ng3k_lesen), ("DX-World", DXWORLD, dxworld_lesen)):
        try:
            listen.append(leser(_holen(url, zeitlimit_s)))
        except Exception as exc:  # Netz: diese Quelle aus dem Zwischenspeicher
            log.warning("DXpeditions from %s could not be loaded: %s", url, exc)
            listen.append([d for d in alt.eintraege if name in d.quellen])
    neu = Kalender(zusammenfuehren(*listen), time.time())
    if not neu.eintraege:
        return alt
    try:
        datei.write_text(json.dumps({"stand": neu.stand, "eintraege": [asdict(d) for d in neu.eintraege]},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as exc:
        log.warning("DXpedition calendar could not be saved: %s", exc)
    return neu
