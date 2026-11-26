"""JS8-Protokoll wie JS8Call (mainwindow.cpp): Rahmen zu Nachrichten zusammensetzen, gerichtete Befehle auswerten,
automatisch antworten, weiterleiten (Relais „>“), Nachrichten speichern (MSG, MSG TO:, QUERY MSGS) und senden.

Empfang: `Protokoll.empfangen()` nimmt dekodierte Rahmen, `verarbeiten()` liefert danach die Ereignisse
(Bandaktivität, gerichtete Nachrichten, Antworten zum Senden). Senden: `Sendefolge` zerlegt Texte in Rahmen
(`varicode.rahmen_bauen`) und gibt je Periode einen Rahmen aus (erster/letzter Rahmen wie JS8Call markiert).

Postfach (`Postfach`): JSON-Datei statt der SQLite-Datenbank von JS8Call, gleiche Felder (UTC, FROM, TO, PATH,
CMD, TEXT, SNR, OFFSET, DIAL, SUBMODE) und Arten STORE (für andere gespeichert), UNREAD/READ (an mich).
"""

from __future__ import annotations

import json
import random
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from hamtoolbox.modi.js8 import varicode as v

EOT = "♢"     # ♢ wie JS8Call (Ende einer Aussendung)
#: Fangbereich in Hz, in dem ein Signal als dieselbe Station gilt (JS8::Submode::rxThreshold)
FANGBEREICH = {"Normal": 10, "Fast": 16, "Turbo": 32, "Slow": 10}
PERIODE = {"Normal": 15, "Fast": 10, "Turbo": 6, "Slow": 30}
#: Prioritäten der Sendewarteschlange (JS8Call: PriorityLow … PriorityHigh)
NIEDRIG, NORMAL, HOCH = 10, 20, 30

_RELAIS_ZIEL = re.compile(r"^(?P<callsign>\b(?P<prefix>[A-Z0-9]{1,4}\/)?(?P<base>([0-9A-Z])?([0-9A-Z])([0-9])([A-Z])?"
                          r"([A-Z])?([A-Z])?)(?P<suffix>\/[A-Z0-9]{1,4})?(?P<type>[> ]))\b", re.ASCII)
_RELAIS_DE = re.compile(r"\s([*]DE[*]|VIA)\s(?P<callsign>\b(?P<prefix>[A-Z0-9]{1,4}\/)?(?P<base>([0-9A-Z])?([0-9A-Z])"
                        r"([0-9])([A-Z])?([A-Z])?([A-Z])?)(?P<suffix>\/[A-Z0-9]{1,4})?)\b", re.ASCII)


def basisrufzeichen(ruf: str) -> str:
    """Radio::base_callsign: bei „/“ den längeren Teil."""
    i = ruf.find("/")
    if i >= 0:
        rechts = len(ruf) - i - 1
        ruf = ruf[i + 1:] if rechts >= i else ruf[:i]
    return ruf.upper()


def relaispfad(von: str, text: str) -> list[str]:
    """parseRelayPathCallsigns: Absender und alle „*DE* RUF“/„VIA RUF“, letzter Weiterleiter zuerst."""
    rufe = [m.group("callsign") for m in _RELAIS_DE.finditer(text)]
    rufe.reverse()
    return [von] + rufe


def seit(t: float, jetzt: float) -> str:
    d = int(jetzt - t)
    if d >= 86400:
        return f"{d // 86400}d"
    if d >= 3600:
        return f"{d // 3600}h"
    if d >= 60:
        return f"{d // 60}m"
    if d >= 15:
        return f"{d - d % 15}s"
    return "now"


@dataclass
class Js8Einstellung:
    """Stationsangaben und Automatik (wird in den Einstellungen gemerkt)."""
    submodus: str = "Normal"
    mehrfach: bool = True                # alle Geschwindigkeiten gleichzeitig dekodieren (wie JS8Call Multi-Decode)
    info: str = ""                       # Antwort auf INFO?
    status: str = ""                     # Antwort auf STATUS?
    gruppen: list[str] = field(default_factory=list)      # eigene Gruppen (@…)
    autoantwort: bool = False            # AUTO: Abfragen automatisch beantworten
    hb_quittung: bool = True             # Heartbeats mit HEARTBEAT SNR quittieren (nur mit AUTO und HB)
    hb_betrieb: bool = False             # Heartbeat-Betrieb (HB-Knopf)
    hb_intervall_min: int = 0            # automatische Heartbeats (0 = aus)
    relais_aus: bool = False
    allcall_meiden: bool = False
    identifizieren: bool = True          # eigenes Rufzeichen vor Daten ohne Adressat
    alter_min: int = 0                   # Rufzeichen älter als … Minuten nicht melden (0 = alle)
    antwort_bestaetigen: bool = False    # Antworten erst nach Bestätigung senden
    sperrliste: list[str] = field(default_factory=list)   # keine Automatik für diese Stationen
    nur_liste: list[str] = field(default_factory=list)    # Automatik nur für diese (leer = alle)


@dataclass
class Aktivitaet:
    offset: int
    snr: int
    text: str
    bits: int
    zeit: float
    submodus: str
    gering: bool = False
    gerichtet: bool = False
    compound: bool = False
    gepuffert: bool = False
    dt: float = 0.0


@dataclass
class Rufdetail:
    ruf: str
    snr: int
    zeit: float
    offset: int = 0
    grid: str = ""
    submodus: str = "Normal"
    ueber: str = ""            # über Relais gehört
    quittiert: float = 0.0     # Zeit der letzten Quittung an mich


@dataclass
class Befehl:
    von: str
    an: str
    befehl: str
    text: str = ""
    extra: str = ""
    grid: str = ""
    snr: int = 0
    offset: int = 0
    dial: float = 0.0
    bits: int = 0
    zeit: float = 0.0
    submodus: str = "Normal"
    relaispfad: str = ""
    compound: bool = False
    gepuffert: bool = False


@dataclass
class _Puffer:
    befehl: Befehl | None = None
    compound: list[Rufdetail] = field(default_factory=list)
    teile: list[Aktivitaet] = field(default_factory=list)


@dataclass
class Ereignis:
    art: str                  # "band", "gerichtet", "antwort", "postfach", "hinweis", "quittung"
    text: str = ""
    befehl: Befehl | None = None
    aktivitaet: Aktivitaet | None = None
    offset: int | None = None           # Antwort: Sendefrequenz (None = eigene TX-Frequenz)
    prioritaet: int = 20
    nach_senden: Callable[[], None] | None = None
    an_mich: bool = False
    sofort: bool = False      # Antwort: gleich senden (AUTO, HB, ACK); sonst nur ins Eingabefeld


class Postfach:
    """Gespeicherte Nachrichten (JSON-Datei)."""

    def __init__(self, pfad: Path | None):
        self.pfad = pfad
        self._lock = threading.Lock()
        self.eintraege: list[dict] = []
        if pfad and pfad.exists():
            try:
                self.eintraege = json.loads(pfad.read_text("utf-8")).get("nachrichten", [])
            except (OSError, ValueError):
                self.eintraege = []

    def _sichern(self) -> None:
        if self.pfad is None:
            return
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.pfad.with_suffix(".tmp")
        tmp.write_text(json.dumps({"nachrichten": self.eintraege}, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(self.pfad)

    def hinzufuegen(self, art: str, b: Befehl) -> int:
        with self._lock:
            nr = max((e["id"] for e in self.eintraege), default=0) + 1
            p = {"UTC": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(b.zeit)), "TO": b.an, "FROM": b.von,
                 "PATH": b.relaispfad, "FREQ": b.dial + b.offset, "DIAL": b.dial, "OFFSET": b.offset, "CMD": b.befehl,
                 "SNR": b.snr, "SUBMODE": b.submodus}
            if b.grid:
                p["GRID"] = b.grid
            if b.extra:
                p["EXTRA"] = b.extra
            if b.text:
                p["TEXT"] = b.text
            self.eintraege.append({"id": nr, "art": art, "params": p, "zugestellt": []})
            self._sichern()
            return nr

    def wert(self, nr: int) -> dict | None:
        return next((e for e in self.eintraege if e["id"] == nr), None)

    def naechste_fuer(self, ruf: str) -> int:
        """getNextMessageIdForCallsign: gespeicherte Nachricht (STORE) an das Rufzeichen oder sein Basisrufzeichen."""
        for wer in (ruf, basisrufzeichen(ruf)):
            for e in self.eintraege:
                if e["art"] == "STORE" and e["params"].get("TO") == wer and e["params"].get("TEXT", "").strip():
                    return e["id"]
        return -1

    def naechste_gruppe_fuer(self, gruppe: str, ruf: str) -> int:
        for e in self.eintraege:
            if e["art"] == "STORE" and e["params"].get("TO") == gruppe and e["params"].get("TEXT", "").strip() \
                    and ruf not in e["zugestellt"] and basisrufzeichen(ruf) not in e["zugestellt"]:
                return e["id"]
        return -1

    def zugestellt(self, nr: int, ruf: str = "") -> None:
        with self._lock:
            e = self.wert(nr)
            if e is None:
                return
            if e["params"].get("TO", "").startswith("@"):
                e["zugestellt"].append(ruf)
            else:
                e["art"] = "DELIVERED"
            self._sichern()

    def gelesen(self, nr: int) -> None:
        with self._lock:
            e = self.wert(nr)
            if e and e["art"] == "UNREAD":
                e["art"] = "READ"
                self._sichern()

    def loeschen(self, nr: int) -> None:
        with self._lock:
            self.eintraege = [e for e in self.eintraege if e["id"] != nr]
            self._sichern()

    def ungelesen(self) -> int:
        return sum(1 for e in self.eintraege if e["art"] == "UNREAD")


class Protokoll:
    """Empfangsseite und Automatik einer JS8-Station."""

    def __init__(self, rufzeichen: str, grid: str, einst: Js8Einstellung, postfach: Postfach,
                 jetzt: Callable[[], float] = time.time):
        self.rufzeichen = rufzeichen.upper().strip()
        self.grid = grid
        self.e = einst
        self.postfach = postfach
        self.jetzt = jetzt
        self.band: dict[int, list[Aktivitaet]] = {}
        self.rufe: dict[str, Rufdetail] = {}
        self.gehoert: dict[str, set[str]] = {}
        self._puffer: dict[int, _Puffer] = {}
        self._doppelt: dict[tuple[str, str], float] = {}
        self._befehle: list[Befehl] = []
        self._allcall_zuletzt: dict[str, float] = {}
        self._aus: list[Ereignis] = []
        self.gewaehlt = ""                    # ausgewählte Station (QSO-Pause für HB-Quittungen)
        self.letzte_aussendung = ""           # für AGN?
        self.sendet = False                   # Wachhund/Senden: keine Automatik
        self.eingabe_belegt: Callable[[], bool] = lambda: False

    # --------------------------------------------------------------------------------------------- Hilfen
    @property
    def basis(self) -> str:
        return basisrufzeichen(self.rufzeichen)

    def an_mich(self, an: str) -> bool:
        return an in (self.rufzeichen, self.basis)

    @staticmethod
    def ist_allcall(an: str) -> bool:
        return "@ALLCALL" in an or "@HB" in an

    def ist_gruppe(self, an: str) -> bool:
        return an in self.e.gruppen

    def _vorhanden(self, d: dict, submodus: str, offset: int, mitnehmen: bool) -> int | None:
        if offset in d:
            return offset
        r = FANGBEREICH.get(submodus, 10)
        for alt in range(offset - r, offset + r + 1):
            if alt in d:
                if mitnehmen:
                    d[offset] = d.pop(alt)
                    return offset
                return alt
        return None

    def _ruf_merken(self, cd: Rufdetail) -> None:
        alt = self.rufe.get(cd.ruf)
        if alt and not cd.grid:
            cd.grid = alt.grid
        if alt and not cd.quittiert:
            cd.quittiert = alt.quittiert
        self.rufe[cd.ruf] = cd

    def _gehoert(self, von: str, an: str) -> None:
        self.gehoert.setdefault(von, set()).add(an)

    # ------------------------------------------------------------------------------------------- Empfang
    def empfangen(self, rahmen: str, bits: int, snr: int, offset: float, dt: float = 0.0,
                  submodus: str = "Normal", dial: float = 0.0, guete: float = 1.0) -> Ereignis | None:
        """Einen dekodierten Rahmen aufnehmen (processDecodedLine). Liefert die Bandaktivität oder None (doppelt)."""
        jetzt = self.jetzt()
        for k in [k for k, t in self._doppelt.items() if jetzt - t > PERIODE.get(k[0], 15)]:
            del self._doppelt[k]
        schl = (submodus, rahmen)
        if schl in self._doppelt and jetzt - self._doppelt[schl] < 0.5 * PERIODE.get(submodus, 15):
            return None
        self._doppelt[schl] = jetzt
        dek = v.entpacken(rahmen, bits)
        off = int(offset)
        if off not in self.band:
            alt = self._vorhanden(self.band, submodus, off, False)
            if alt is not None:
                self.band[off] = self.band.pop(alt)
        a = Aktivitaet(off, snr, dek.text, bits, jetzt, submodus, gering=guete < 0.17, gerichtet=dek.ist_gerichtet,
                       compound=bool(dek.compound), dt=dt)
        if (bits & v.JS8_ERSTER) and self._vorhanden(self._puffer, submodus, off, True) is not None:
            self._puffer.pop(off, None)
        if self._vorhanden(self._puffer, submodus, off, True) is not None and not dek.compound \
                and not dek.ist_gerichtet:
            a.gepuffert = True
            self._puffer[off].teile.append(a)
        self.band.setdefault(off, []).append(a)
        del self.band[off][:-10]

        if dek.compound and not dek.ist_gerichtet:
            cd = Rufdetail(dek.compound, snr, jetzt, off, dek.extra.strip(), submodus)
            cd_bits = bits
            if dek.heartbeat:
                if dek.alt:
                    self._befehle.append(Befehl(cd.ruf, "@ALLCALL", " CQ", text=dek.text, grid=cd.grid, snr=snr,
                                                offset=off, dial=dial, bits=cd_bits, zeit=jetzt, submodus=submodus))
                else:
                    self._befehle.append(Befehl(cd.ruf, "@HB", " HEARTBEAT", grid=cd.grid, snr=snr, offset=off,
                                                dial=dial, bits=cd_bits, zeit=jetzt, submodus=submodus))
            else:
                self._vorhanden(self._puffer, submodus, off, True)
                cd_puffer = self._puffer.setdefault(off, _Puffer())
                cd.quittiert = float(cd_bits)      # Bits merken (für LAST)
                cd_puffer.compound.append(cd)

        if dek.ist_gerichtet:
            t = dek.gerichtet
            b = Befehl(t[0], t[1], t[2], snr=snr, offset=off, dial=dial, bits=bits, zeit=jetzt, submodus=submodus,
                       extra=" ".join(t[3:]) if len(t) > 2 else "")
            if (v.befehl_gepuffert(b.befehl) and not (b.bits & v.JS8_LETZTER)) or "<....>" in (b.von, b.an):
                if "<....>" not in (b.von, b.an):
                    self._ruf_merken(Rufdetail(b.von, snr, jetzt, off, "", submodus,
                                               quittiert=jetzt if self.an_mich(b.an) else 0.0))
                    self._gehoert(b.von, b.an)
                self._vorhanden(self._puffer, submodus, off, True)
                p = self._puffer.setdefault(off, _Puffer())
                p.befehl = b
                p.teile.clear()
            else:
                self._befehle.append(b)
        return Ereignis("band", dek.text, aktivitaet=a)

    # ---------------------------------------------------------------------------------------- Auswertung
    def verarbeiten(self) -> list[Ereignis]:
        """Puffer schließen und Befehle auswerten (processCompoundActivity, processBufferedActivity,
        processCommandActivity). Einmal je Sekunde bzw. nach jeder Dekodierung aufrufen."""
        self._compound()
        self._gepuffert()
        self._befehle_auswerten()
        aus, self._aus = self._aus, []
        return aus

    def _compound(self) -> None:
        for off in list(self._puffer):
            p = self._puffer[off]
            if not p.compound or p.befehl is None:
                continue
            b = p.befehl
            if b.von == "<....>" and b.an == "<....>" and len(p.compound) < 2:
                continue
            if "<....>" in (b.von, b.an) and len(p.compound) < 1:
                continue
            for feld in ("von", "an"):
                if getattr(b, feld) == "<....>":
                    d = p.compound.pop(0)
                    setattr(b, feld, d.ruf)
                    if feld == "von":
                        b.grid = d.grid
                    b.compound = True
                    b.zeit = min(b.zeit, d.zeit)
                    if int(d.quittiert) & v.JS8_LETZTER:
                        b.bits = int(d.quittiert)
            if not (b.bits & v.JS8_LETZTER):
                continue
            b.zeit = min([b.zeit] + [c.zeit for c in p.compound] + [m.zeit for m in p.teile])
            self._befehle.append(b)
            del self._puffer[off]

    def _gepuffert(self) -> None:
        jetzt = self.jetzt()
        for off in list(self._puffer):
            p = self._puffer[off]
            t = jetzt - 86400
            if p.befehl is not None:
                t = max(t, p.befehl.zeit)
            if p.compound:
                t = max(t, p.compound[-1].zeit)
            if p.teile:
                t = max(t, p.teile[-1].zeit)
            if jetzt - t > 60 and p.teile:
                p.teile[-1].bits |= v.JS8_LETZTER
            if jetzt - t > 90:
                del self._puffer[off]
                continue
            if not p.teile or not (p.teile[-1].bits & v.JS8_LETZTER) or p.befehl is None:
                continue
            text = "".join(m.text for m in p.teile).rstrip()
            b = p.befehl
            gueltig = True
            if v.befehl_gepuffert(b.befehl):
                g = v.befehl_pruefsumme(b.befehl)
                if g == 32:
                    text = text.lstrip()
                    pruef, text = text[-6:], text[:-7]
                    gueltig = v.pruefsumme32_gueltig(pruef, text)
                elif g == 16:
                    text = text.lstrip()
                    pruef, text = text[-3:], text[:-4]
                    gueltig = v.pruefsumme16_gueltig(pruef, text)
            if gueltig:
                b.bits |= v.JS8_LETZTER
                b.text = text
                b.gepuffert = True
                self._befehle.append(b)
            else:
                self._aus.append(Ereignis("hinweis", f"{b.von}: Prüfsumme falsch – Nachricht verworfen", befehl=b))
            del self._puffer[off]

    def _auto_erlaubt(self, von: str) -> bool:
        nur = [x.upper() for x in self.e.nur_liste if x.strip()]
        if nur and not (von in nur or basisrufzeichen(von) in nur):
            return False
        sperr = [x.upper() for x in self.e.sperrliste if x.strip()]
        return not (sperr and (von in sperr or basisrufzeichen(von) in sperr))

    def _befehle_auswerten(self) -> None:
        jetzt = self.jetzt()
        while self._befehle:
            d = self._befehle.pop(0)
            allcall, gruppe = self.ist_allcall(d.an), self.ist_gruppe(d.an)
            if "<....>" in (d.von, d.an) or not v.befehl_erlaubt(d.befehl):
                continue
            an_mich = self.an_mich(d.an)
            self._ruf_merken(Rufdetail(d.von, d.snr, d.zeit, d.offset, d.grid, d.submodus,
                                       quittiert=d.zeit if (": ACK" in d.text or an_mich) else 0.0))
            self._gehoert(d.von, d.an)
            if d.befehl == " HEARING":
                for r in v.rufzeichen_finden(d.text):
                    self._gehoert(d.von, r)
            if d.befehl == " GRID":
                for g in re.finditer(v.GRID_MUSTER, d.text, re.ASCII):
                    if g.group("grid") != "RR73":
                        self._ruf_merken(Rufdetail(d.von, d.snr, d.zeit, d.offset, g.group("grid"), d.submodus))
            teile = [f"{d.von}: {d.an}{d.befehl}"] + [x for x in (d.extra, d.text) if x]
            text = " ".join(teile)
            if d.bits & v.JS8_LETZTER:
                text = f"{text.rstrip()} {EOT} "
            if allcall and self.e.allcall_meiden and d.befehl not in (" CQ", " HB", " HEARTBEAT"):
                continue
            if not allcall and not an_mich and not gruppe:
                self._aus.append(Ereignis("gerichtet", text, befehl=d, an_mich=False))
                continue
            anzeigen = not (allcall and (d.befehl != " " or "@HB HEARTBEAT" in text))
            self._aus.append(Ereignis("gerichtet", text, befehl=d, an_mich=anzeigen))
            if not self._auto_erlaubt(d.von):
                continue
            if allcall and d.von in self._allcall_zuletzt and (jetzt - self._allcall_zuletzt[d.von]) / 60 < 15:
                continue
            if self.sendet:
                continue
            if v.befehl_autoantwort(d.befehl) and d.relaispfad and not d.befehl.startswith((" MSG", " QUERY")):
                d.von = d.relaispfad
            antwort, rueckruf = self._antwort(d, allcall, gruppe, jetzt)
            if antwort is None or not antwort:
                continue
            if not self.e.autoantwort and allcall:
                continue
            if self.eingabe_belegt():
                continue
            if any(p.befehl is not None and p.befehl.an in (self.rufzeichen, self.basis)
                   for p in self._puffer.values()):
                continue
            if allcall:
                self._allcall_zuletzt[d.von] = jetzt
            sofort = self.e.autoantwort or any(w in antwort for w in (" HEARTBEAT ", " HB ", " ACK "))
            self._aus.append(Ereignis("antwort", antwort, befehl=d, nach_senden=rueckruf, prioritaet=NORMAL,
                                      sofort=sofort))

    def _antwort(self, d: Befehl, allcall: bool, gruppe: bool, jetzt: float):
        """Antworttext (oder None) und Rückruf nach dem Senden. Ohne AUTO schlägt JS8Call die Antwort nur vor."""
        auto = self.e.autoantwort
        b = d.befehl
        if b == " SNR?" and not allcall:
            return f"{d.von} SNR {v.snr_text(d.snr)}", None
        if b == " INFO?" and not allcall:
            return (f"{d.von} INFO {self.e.info}" if self.e.info else None), None
        if b == " STATUS?" and not allcall:
            return (f"{d.von} STATUS {self.e.status}" if self.e.status else None), None
        if b == " GRID?" and not allcall:
            return (f"{d.von} GRID {self.grid}" if self.grid else None), None
        if b == " HEARING?" and not allcall:
            rufe = sorted(self.rufe.values(), key=lambda c: -c.zeit)
            liste = []
            for c in rufe:
                if len(liste) >= 4:
                    break
                if c.ruf == d.von:
                    continue
                if self.e.alter_min and (jetzt - c.zeit) / 60 >= self.e.alter_min:
                    continue
                liste.append(c.ruf)
            return " ".join([f"{d.von} HEARING"] + liste), None
        if b == ">" and not allcall and not self.e.relais_aus:
            return self._relais(d), None
        if b == " MSG TO:" and not allcall and not self.e.relais_aus:
            segs = d.text.split(" ")
            if not segs:
                return None, None
            an, text = segs[0], " ".join(segs[1:]).strip()
            rufe = relaispfad(d.von, text)
            d.relaispfad = ">".join(rufe)
            gespeichert = Befehl(d.von, basisrufzeichen(an), d.befehl, text=text, extra=d.extra, grid=d.grid,
                                 snr=d.snr, offset=d.offset, dial=d.dial, bits=d.bits, zeit=d.zeit,
                                 submodus=d.submodus, relaispfad=d.relaispfad)
            nr = self.postfach.hinzufuegen("STORE", gespeichert)
            self._aus.append(Ereignis("postfach", f"Nachricht von {d.von} für {gespeichert.an} gespeichert (#{nr})",
                                      befehl=gespeichert))
            return f"{d.relaispfad if len(rufe) > 1 else d.von} ACK", None
        if b == " AGN?" and not allcall and not gruppe and self.letzte_aussendung:
            return self.letzte_aussendung.rstrip(), None
        if b in (" HB", " HEARTBEAT"):
            if not (self.e.hb_betrieb and auto and self.e.hb_quittung):
                return None, None
            if self._puffer or self.gewaehlt:
                return None, None
            extra = ""
            nr = self.postfach.naechste_fuer(d.von)
            if nr == -1 and gruppe:
                nr = self.postfach.naechste_gruppe_fuer(d.an, d.von)
            if nr != -1:
                extra = f"MSG ID {nr}"
            if allcall:
                self._allcall_zuletzt[d.von] = jetzt
            text = f"{d.von} HEARTBEAT SNR {v.snr_text(d.snr)} {extra}".strip()
            self._aus.append(Ereignis("antwort", text, befehl=d, offset=hb_frequenz(self), prioritaet=NIEDRIG + 1,
                                      sofort=True))
            return None, None
        if b == " MSG" and not allcall:
            rufe = relaispfad(d.von, d.text)
            d.befehl = " MSG "
            d.relaispfad = ">".join(rufe)
            nr = self.postfach.hinzufuegen("UNREAD", d)
            self._aus.append(Ereignis("postfach", f"Neue Nachricht von {d.von} (#{nr})", befehl=d, an_mich=True))
            return f"{d.relaispfad if len(rufe) > 1 else d.von} ACK", None
        if b == " ACK" and not allcall:
            self._aus.append(Ereignis("quittung", f"{d.von} hat bestätigt", befehl=d))
            return None, None
        if b == " QUERY" and not allcall:
            wer, pfad = d.von, d.von
            if ">" in d.relaispfad:
                wer, pfad = d.relaispfad.split(">")[-1], d.relaispfad
            segs = d.text.split(" ")
            if len(segs) >= 2 and segs[0] == "MSG":
                try:
                    nr = int(segs[1])
                except ValueError:
                    return None, None
                e = self.postfach.wert(nr)
                if not e:
                    return None, None
                p = e["params"]
                an, von, text = p.get("TO", "").strip(), p.get("FROM", "").strip(), p.get("TEXT", "").strip()
                gruppe_msg = an.startswith("@")
                if (not gruppe_msg and an != wer and an != basisrufzeichen(wer)) or not text:
                    return None, None
                rueck = (lambda: self.postfach.zugestellt(nr, wer))
                return f"{pfad} MSG {text} FROM {von}", rueck
            return None, None
        if b == " QUERY MSGS" and auto:
            wer, pfad = d.von, d.von
            if ">" in d.relaispfad:
                wer, pfad = d.relaispfad.split(">")[-1], d.relaispfad
            nr = self.postfach.naechste_fuer(wer)
            if nr == -1 and gruppe:
                nr = self.postfach.naechste_gruppe_fuer(d.an, d.von)
            if nr != -1:
                return f"{pfad} YES MSG ID {nr}", None
            return (f"{pfad} NO" if not allcall else None), None
        if b == " QUERY CALL" and auto:
            pfad = d.relaispfad if ">" in d.relaispfad else d.von
            rufe = v.rufzeichen_finden(d.text) if d.text else []
            if not rufe:
                return None, None
            ziel = rufe[0]
            for c in self.rufe.values():
                if self.e.alter_min and (jetzt - c.zeit) / 60 >= self.e.alter_min:
                    continue
                if ziel in (c.ruf, basisrufzeichen(c.ruf)):
                    return f"{pfad} YES {v.snr_text(c.snr)} ({seit(c.zeit, jetzt)})".strip(), None
            return None, None
        return None, None

    def _relais(self, d: Befehl) -> str | None:
        """Relais „>“: weitergeben (… *DE* VON) oder als Ziel quittieren und den weitergeleiteten Befehl ausführen."""
        text = d.text
        m = _RELAIS_ZIEL.search(text)
        if m and not self.ist_gruppe(d.an):
            if m.group("type") != ">":
                text = text[:m.start("type")] + ">" + text[m.end("type"):]
            return f"{text} *DE* {d.von}"
        if text.startswith("ACK"):
            return None
        rufe = relaispfad(d.von, d.text)
        for r in rufe:
            self._ruf_merken(Rufdetail(r, -64, self.jetzt(), d.offset, "", d.submodus, ueber=d.von))
        d.relaispfad = ">".join(rufe)
        weitere = d.text.split(" ")
        if weitere:
            erster = weitere[0]
            if not v.befehl_erlaubt(erster):
                erster = " " + erster
                if v.befehl_erlaubt(erster):
                    weitere.pop(0)
            if weitere:
                if erster == " MSG":
                    zweiter = weitere[0]
                    if zweiter == "TO:":
                        erster = " MSG TO:"
                        weitere.pop(0)
                    elif zweiter.startswith("TO:"):
                        erster = " MSG TO:"
                        weitere[0] = zweiter[3:]
                elif erster == " QUERY":
                    zweiter = weitere[0]
                    if zweiter in ("MSGS", "MSGS?"):
                        erster = " QUERY MSGS"
                        weitere.pop(0)
                    elif zweiter == "CALL":
                        erster = " QUERY CALL"
                        weitere.pop(0)
            if v.befehl_erlaubt(erster) and v.befehl_autoantwort(erster):
                self._befehle.insert(0, Befehl(d.von, d.an, erster, text=" ".join(weitere), bits=d.bits,
                                               offset=d.offset, dial=d.dial, zeit=d.zeit, relaispfad=d.relaispfad,
                                               submodus=d.submodus, snr=d.snr))
                return None
        return f"{d.relaispfad} ACK"


def hb_frequenz(p: Protokoll | None = None, belegt: Callable[[int], bool] | None = None) -> int:
    """Heartbeats im Unterkanal 500 … 1000 Hz (findFreeFreqOffset mit 50-Hz-Raster)."""
    frei = belegt or (lambda f: _frei(p, f))
    for _ in range(10):
        f = 500 + 50 * random.randrange(10)
        if frei(f):
            return f
    for _ in range(10):
        f = 500 + random.randrange(500)
        if frei(f):
            return f
    return 500 + 50 * random.randrange(10)


def _frei(p: Protokoll | None, f: int, breite: int = 50) -> bool:
    if p is None:
        return True
    jetzt = p.jetzt()
    for off, liste in p.band.items():
        if liste and jetzt - liste[-1].zeit < 30 and abs(off - f) < breite:
            return False
    return True


@dataclass
class Aussendung:
    text: str
    offset: int | None = None
    prioritaet: int = NORMAL
    nur_daten: bool = False
    gewaehlt: str = ""
    nach_senden: Callable[[], None] | None = None


class Sendefolge:
    """Sendewarteschlange: Nachrichten nach Priorität, je Periode ein Rahmen."""

    def __init__(self, rufzeichen: str, grid: str, einst: Js8Einstellung):
        self.rufzeichen, self.grid, self.e = rufzeichen.upper(), grid, einst
        self.nachrichten: list[Aussendung] = []
        self.rahmen: list[v.Rahmen] = []
        self.aktuell: Aussendung | None = None
        self.gesendet = 0
        self.text_gesendet = ""

    def einreihen(self, a: Aussendung) -> None:
        self.nachrichten.append(a)
        self.nachrichten.sort(key=lambda x: -x.prioritaet)

    def leer(self) -> bool:
        return not self.rahmen and not self.nachrichten

    def abbrechen(self) -> None:
        self.nachrichten.clear()
        self.rahmen.clear()
        self.aktuell = None

    def vorschau(self, text: str, gewaehlt: str = "") -> list[str]:
        """Texte der Rahmen, wie sie gesendet würden."""
        a = v.rahmen_bauen(self.rufzeichen, self.grid[:4], gewaehlt, text, self.e.identifizieren, False,
                           self.e.submodus)
        return [v.entpacken(r.text, r.art).text for r in a.rahmen]

    def naechster(self) -> tuple[v.Rahmen, str, Aussendung] | None:
        """Nächster Rahmen (mit endgültigen Bits) und sein Klartext, oder None."""
        if not self.rahmen:
            if not self.nachrichten:
                return None
            self.aktuell = self.nachrichten.pop(0)
            a = v.rahmen_bauen(self.rufzeichen, self.grid[:4], self.aktuell.gewaehlt, self.aktuell.text,
                               self.e.identifizieren, self.aktuell.nur_daten, self.e.submodus)
            self.rahmen = list(a.rahmen)
            self.gesendet = 0
            self.text_gesendet = ""
            if not self.rahmen:
                return None
        r = self.rahmen.pop(0)
        bits = r.art
        if self.gesendet > 0:
            bits &= ~v.JS8_ERSTER
        if not self.rahmen:
            bits |= v.JS8_LETZTER
        self.gesendet += 1
        klartext = v.entpacken(r.text, bits).text
        self.text_gesendet += klartext
        return v.Rahmen(r.text, bits), klartext, self.aktuell


def einstellung_aus(d: dict | None) -> Js8Einstellung:
    e = Js8Einstellung()
    for k, w in (d or {}).items():
        if hasattr(e, k):
            setattr(e, k, w)
    return e


def einstellung_als_dict(e: Js8Einstellung) -> dict:
    return asdict(e)
