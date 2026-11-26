"""AX.25 2.0 verbindungsorientiert (Modulo 8): Verbindungsaufbau, nummerierte Daten mit Quittung, Wiederholung, Abbau.

Rahmen: SABM/UA/DISC/DM (unnummeriert), I (Daten mit N(S)/N(R)), RR/RNR/REJ (Quittungen). Ablauf wie in der
AX.25-Spezifikation 2.0, vereinfacht auf das, was ein Terminalbetrieb braucht:

* Aufbau: SABM (P) → UA (F); Ablehnung: DM. Wiederholung nach T1, höchstens N2 Versuche.
* Daten: in Stücken bis PACLEN Bytes, höchstens k = MAXFRAME unquittierte I-Rahmen. Empfangene I-Rahmen in der
  richtigen Folge werden zugestellt und mit RR quittiert, sonst einmal REJ.
* T1 abgelaufen: unquittierte I-Rahmen erneut senden (oder RR mit Poll), nach N2 Versuchen Verbindung aufgeben.
* Abbau: DISC (P) → UA (F) oder DM.

Die Klasse kennt kein Funkgerät: `senden(liste)` gibt Rahmen aus, `empfangen(rahmen)` und `takt(jetzt)` treiben sie.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from hamtoolbox.modi.packet.ax25 import PID_KEIN_L3, Adresse, Rahmen

SABM, UA, DISC, DM, UI_S = 0x2F, 0x63, 0x43, 0x0F, 0x03
RR, RNR, REJ = 0x01, 0x05, 0x09
PF = 0x10

GETRENNT, VERBINDEN, VERBUNDEN, TRENNEN = "getrennt", "verbinden", "verbunden", "trennen"


def art(steuer: int) -> str:
    """Rahmenart aus dem Steuerbyte: I, RR, RNR, REJ, SABM, UA, DISC, DM, UI, FRMR, ?"""
    if steuer & 0x01 == 0:
        return "I"
    if steuer & 0x03 == 0x01:
        return {RR: "RR", RNR: "RNR", REJ: "REJ"}.get(steuer & 0x0F, "?")
    return {SABM: "SABM", UA: "UA", DISC: "DISC", DM: "DM", UI_S: "UI", 0x87: "FRMR"}.get(steuer & ~PF & 0xFF, "?")


def beschreibung(r: Rahmen) -> str:
    """Kurzform für den Monitor, z. B. „SABM P“, „I 3/5“, „RR 4 F“."""
    a = art(r.steuer)
    pf = " P" if r.befehl else " F"
    pf = pf if r.steuer & PF else ""
    if a == "I":
        return f"I N(S)={(r.steuer >> 1) & 7} N(R)={r.steuer >> 5}{pf}"
    if a in ("RR", "RNR", "REJ"):
        return f"{a} N(R)={r.steuer >> 5}{pf}"
    return a + pf


@dataclass
class Einstellung:
    t1_s: float = 8.0               # Wartezeit auf Quittung (an die Baudrate anpassen)
    t2_s: float = 1.0               # Quittung sammeln: RR erst, wenn so lange kein weiterer I-Rahmen kommt
    n2: int = 10                    # Versuche
    maxframe: int = 4               # k: unquittierte I-Rahmen
    paclen: int = 128               # Bytes je I-Rahmen


@dataclass
class Verbindung:
    eigen: str
    senden: Callable[[list[Rahmen]], None]
    daten: Callable[[bytes], None] = lambda b: None
    meldung: Callable[[str], None] = lambda t: None
    einst: Einstellung = field(default_factory=Einstellung)
    annehmen: bool = True           # eingehende Verbindungen annehmen
    jetzt: Callable[[], float] = time.monotonic

    def __post_init__(self):
        self.zustand = GETRENNT
        self.gegen: Adresse | None = None
        self.pfad: list[Adresse] = []
        self._ruecksetzen()

    def _ruecksetzen(self) -> None:
        self.vs = self.vr = self.va = 0
        self._offen: dict[int, bytes] = {}           # N(S) → Info (unquittiert)
        self._warte: bytearray = bytearray()          # noch nicht gesendete Daten
        self._t1: float | None = None
        self._t2: float | None = None
        self._versuche = 0
        self._rej_gesendet = False

    # --- Rahmen bauen -------------------------------------------------------------------------------------
    def _rahmen(self, steuer: int, befehl: bool, info: bytes = b"", pid: int | None = None) -> Rahmen:
        return Rahmen(self.gegen, Adresse.aus_text(self.eigen), [Adresse(a.ruf, a.ssid, False) for a in self.pfad],
                      info, steuer, pid, befehl)

    def _u(self, steuer: int, pf: bool, befehl: bool) -> Rahmen:
        return self._rahmen(steuer | (PF if pf else 0), befehl)

    def _s(self, s: int, pf: bool = False, befehl: bool = False) -> Rahmen:
        return self._rahmen((self.vr << 5) | (PF if pf else 0) | s, befehl)

    def _i(self, ns: int, info: bytes, p: bool = False) -> Rahmen:
        return self._rahmen((self.vr << 5) | (PF if p else 0) | (ns << 1), True, info, PID_KEIN_L3)

    def _t1_starten(self) -> None:
        self._t1 = self.jetzt() + self.einst.t1_s

    # --- Bedienung ----------------------------------------------------------------------------------------
    def verbinden(self, gegen: str, ueber: str = "") -> None:
        self.gegen = Adresse.aus_text(gegen)
        self.pfad = [Adresse.aus_text(t) for t in ueber.replace(" ", ",").split(",") if t.strip()]
        self._ruecksetzen()
        self.zustand = VERBINDEN
        self.meldung(f"Verbinde mit {self.gegen} …")
        self.senden([self._u(SABM, True, True)])
        self._t1_starten()

    def trennen(self) -> None:
        if self.zustand in (VERBUNDEN, VERBINDEN):
            self.zustand = TRENNEN
            self._versuche = 0
            self.senden([self._u(DISC, True, True)])
            self._t1_starten()
            self.meldung(f"Trenne von {self.gegen} …")

    def schreiben(self, daten: bytes) -> None:
        """Daten in die Verbindung geben (werden in PACLEN-Stücke geteilt)."""
        if self.zustand != VERBUNDEN:
            raise RuntimeError("Nicht verbunden")
        self._warte += daten
        self._ausgeben()

    @property
    def unquittiert(self) -> int:
        return (self.vs - self.va) % 8

    def _ausgeben(self) -> None:
        aus = []
        while self._warte and self.unquittiert < self.einst.maxframe:
            stueck = bytes(self._warte[:self.einst.paclen])
            del self._warte[:self.einst.paclen]
            self._offen[self.vs] = stueck
            aus.append(self._i(self.vs, stueck))
            self.vs = (self.vs + 1) % 8
        if aus:
            self.senden(aus)
            if self._t1 is None:
                self._t1_starten()

    # --- Empfang ------------------------------------------------------------------------------------------
    def fuer_mich(self, r: Rahmen) -> bool:
        if str(r.ziel).upper() != self.eigen.upper():
            return False
        return all(a.h for a in r.pfad)                   # über Digipeater erst, wenn alle wiederholt haben

    def empfangen(self, r: Rahmen) -> None:
        if not self.fuer_mich(r):
            return
        a = art(r.steuer)
        if a in ("UI", "?", "FRMR"):                       # APRS und Unbekanntes gehören nicht zur Verbindung
            return
        von = Adresse(r.quelle.ruf, r.quelle.ssid)
        gleich = self.gegen is not None and (von.ruf, von.ssid) == (self.gegen.ruf, self.gegen.ssid)
        pf = bool(r.steuer & PF)
        if a == "SABM":
            if self.zustand in (GETRENNT,) and self.annehmen or gleich:
                self.gegen = von
                self.pfad = [Adresse(x.ruf, x.ssid, False) for x in reversed(r.pfad)]
                self._ruecksetzen()
                self.zustand = VERBUNDEN
                self.senden([self._u(UA, pf, False)])
                self.meldung(f"Verbunden mit {von} (Gegenstation hat angerufen)")
            else:
                alt, self.gegen = self.gegen, von
                self.senden([self._u(DM, pf, False)])
                self.gegen = alt
            return
        if not gleich:
            if a not in ("UI", "DM", "UA"):                # fremde Verbindungsrahmen an mich: abweisen
                alt, self.gegen = self.gegen, von
                self.senden([self._u(DM, pf, False)])
                self.gegen = alt
            return
        if a == "UA":
            if self.zustand == VERBINDEN:
                self._ruecksetzen()
                self.zustand = VERBUNDEN
                self.meldung(f"Verbunden mit {von}")
            elif self.zustand == TRENNEN:
                self._getrennt(f"Getrennt von {von}")
            return
        if a == "DM":
            if self.zustand == VERBINDEN:
                self._getrennt(f"{von} lehnt die Verbindung ab (DM)")
            elif self.zustand in (VERBUNDEN, TRENNEN):
                self._getrennt(f"Getrennt von {von}")
            return
        if a == "DISC":
            self.senden([self._u(UA, pf, False)])
            if self.zustand != GETRENNT:
                self._getrennt(f"{von} hat die Verbindung getrennt")
            return
        if self.zustand != VERBUNDEN:
            return
        nr = r.steuer >> 5
        self._quittung(nr)
        if a == "I":
            ns = (r.steuer >> 1) & 7
            if ns == self.vr:
                self.vr = (self.vr + 1) % 8
                self._rej_gesendet = False
                self.daten(r.info)
                if pf:
                    self._t2 = None
                    self.senden([self._s(RR, True)])
                else:
                    self._t2 = self.jetzt() + self.einst.t2_s     # gesammelt quittieren
            elif not self._rej_gesendet:
                self._rej_gesendet = True
                self.senden([self._s(REJ, pf)])
            elif pf:
                self.senden([self._s(RR, True)])
        elif a in ("RR", "RNR", "REJ"):
            if a == "REJ":
                self._wiederholen(von_nr=nr)
            if r.befehl and pf:                            # Abfrage: mit Final antworten
                self.senden([self._s(RR, True)])
        self._ausgeben()

    def _quittung(self, nr: int) -> None:
        """Alle I-Rahmen bis N(R) − 1 sind angekommen."""
        while self.va != nr and self._offen:
            self._offen.pop(self.va, None)
            self.va = (self.va + 1) % 8
        if self.va == nr:
            self._versuche = 0
            self._t1 = None if not self._offen else self.jetzt() + self.einst.t1_s

    def _wiederholen(self, von_nr: int | None = None) -> None:
        nrn = sorted(self._offen, key=lambda n: (n - self.va) % 8)
        if von_nr is not None:
            nrn = [n for n in nrn if (n - von_nr) % 8 < (self.vs - von_nr) % 8]
        if nrn:
            self.senden([self._i(n, self._offen[n], p=(n == nrn[-1])) for n in nrn])
            self._t1_starten()

    def _getrennt(self, text: str) -> None:
        self.zustand = GETRENNT
        self._ruecksetzen()
        self.meldung(text)

    # --- Zeit ---------------------------------------------------------------------------------------------
    def takt(self) -> None:
        if self._t2 is not None and self.jetzt() >= self._t2 and self.zustand == VERBUNDEN:
            self._t2 = None
            self.senden([self._s(RR)])
        if self._t1 is None or self.jetzt() < self._t1:
            return
        self._versuche += 1
        if self._versuche >= self.einst.n2:
            if self.zustand == VERBUNDEN:
                self.senden([self._u(DISC, True, True)])
            self._getrennt(f"Keine Antwort von {self.gegen} – Verbindung aufgegeben")
            return
        if self.zustand == VERBINDEN:
            self.senden([self._u(SABM, True, True)])
        elif self.zustand == TRENNEN:
            self.senden([self._u(DISC, True, True)])
        elif self._offen:
            self._wiederholen()
            return
        else:
            self._t1 = None
            return
        self._t1_starten()
