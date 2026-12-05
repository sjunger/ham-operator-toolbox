"""FreeDATA-Station: Rahmen verteilen, auf Ping und CQ antworten, Stationsliste, ARQ-Sitzungen senden (ISS) und
empfangen (IRS), Nachrichten (P2P, zlib) mit Anhängen, Zustellstatus und Lesebestätigung.

Abläufe, Zeitgrenzen, Wiederholungen und Geschwindigkeitsstufen wie FreeDATA 0.18 (`arq_session_iss.py`,
`arq_session_irs.py`, `arq_session.py`, `frame_handler_*.py`, `arq_data_type_handler.py`, `message_p2p.py`,
GPL-3.0, DJ2LS und Mitwirkende), in HAM Operator Toolbox neu geschrieben.

Transport: `senden(mode, rahmen)` moduliert und sendet und kehrt erst nach dem Ende der Aussendung zurück (wie
`rf_modem.transmit` in FreeDATA); empfangene Rahmen kommen über `empfangen(Empfangen)` herein. `modi_setzen`
teilt mit, welche Modi der Demodulator gerade dekodieren soll.

Lesebestätigung (HAM-Operator-Toolbox-Erweiterung): eigene Nachrichten tragen das Feld „hamtoolbox“ (bis 0.18
„hamtoolbox“, wird weiter erkannt); nur solchen Stationen wird beim Lesen eine kurze Nachricht mit „read_receipt“
(Kennung der gelesenen Nachricht) zurückgeschickt. Original-FreeDATA ignoriert unbekannte Felder.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import logging
import lzma
import gzip
import random
import threading
import time
import zlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from hamtoolbox.modi.freedata import rahmen as R
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE as M
from hamtoolbox.modi.freedata.modem import Empfangen

log = logging.getLogger(__name__)

SPEED_LEVEL = {
    0: {"mode": M.datac4, "min_snr": -10, "bandwidth": 250},
    1: {"mode": M.data_ofdm_500, "min_snr": 0, "bandwidth": 500},
    2: {"mode": M.datac1, "min_snr": 3, "bandwidth": 1700},
    3: {"mode": M.data_ofdm_2438, "min_snr": 8.5, "bandwidth": 2438},
}
TYP_RAW, TYP_LZMA, TYP_GZIP, TYP_P2PMSG = 0, 10, 11, 20
GRUNDMODI = [M.signalling, M.signalling_ack, M.datac4]


def stufe_fuer(snr: float, max_bw: int) -> int:
    """FreeDATA `get_appropriate_speed_level` (Kanal als frei angenommen)."""
    if max_bw == 0:
        max_bw = max(d["bandwidth"] for d in SPEED_LEVEL.values())
    for stufe in sorted(SPEED_LEVEL, reverse=True):
        d = SPEED_LEVEL[stufe]
        if snr >= d["min_snr"] and d["bandwidth"] <= max_bw:
            return stufe
    return 0


# --- Datentypen -------------------------------------------------------------------------------------
def verpacken(daten: bytes, typ: int) -> bytes:
    if typ == TYP_LZMA:
        return lzma.compress(daten)
    if typ == TYP_GZIP:
        return gzip.compress(daten)
    if typ == TYP_P2PMSG:
        c = zlib.compressobj(level=6, wbits=-zlib.MAX_WBITS, strategy=zlib.Z_FILTERED)
        return c.compress(daten) + c.flush()
    return bytes(daten)


def entpacken(daten: bytes, typ: int) -> bytes:
    if typ == TYP_LZMA:
        return lzma.decompress(daten)
    if typ == TYP_GZIP:
        return gzip.decompress(daten)
    if typ == TYP_P2PMSG:
        d = zlib.decompressobj(wbits=-zlib.MAX_WBITS)
        return d.decompress(daten) + d.flush()
    return bytes(daten)


# --- Nachrichten ------------------------------------------------------------------------------------
@dataclass
class Nachricht:
    id: str
    origin: str
    destination: str
    body: str
    attachments: list = field(default_factory=list)      # {"name", "type", "data": bytes}
    eingehend: bool = False
    status: str = "queued"           # queued, transmitting, transmitted (zugestellt), failed, received
    gelesen: bool = False            # bei eingehenden: lokal gelesen; bei ausgehenden: Lesebestätigung erhalten
    hamtoolbox: bool = True             # Gegenseite kann Lesebestätigungen
    zeit: str = ""
    read_receipt: str = ""           # nur Lesebestätigung: Kennung der gelesenen Nachricht

    @staticmethod
    def neu(origin: str, destination: str, body: str, attachments: list | None = None) -> "Nachricht":
        ts = dt.datetime.now(dt.timezone.utc).isoformat()
        o, d = R.voll(origin), R.voll(destination)
        return Nachricht(f"{o}_{d}_{ts}", o, d, body, attachments or [], zeit=ts)

    def payload(self) -> bytes:
        inhalt = {"id": self.id, "origin": self.origin, "destination": self.destination, "body": self.body,
                  "attachments": [{"name": a["name"], "type": a.get("type", ""),
                                   "data": base64.b64encode(a["data"]).decode()} for a in self.attachments],
                  "hamtoolbox": 1}
        if self.read_receipt:
            inhalt["read_receipt"] = self.read_receipt
        return json.dumps(inhalt).encode("utf-8")

    @staticmethod
    def aus_payload(daten: bytes) -> "Nachricht":
        p = json.loads(daten.decode("utf-8"))
        anh = [{"name": a.get("name", ""), "type": a.get("type", a.get("mime_type", "")),
                "data": base64.b64decode(a.get("data", ""))} for a in p.get("attachments", [])]
        return Nachricht(p["id"], p["origin"], p["destination"], p.get("body", ""), anh, eingehend=True,
                         status="received", hamtoolbox=bool(p.get("hamtoolbox") or p.get("hamtoolbox")),
                         zeit=dt.datetime.now(dt.timezone.utc).isoformat(), read_receipt=p.get("read_receipt", ""))


# --- ARQ ----------------------------------------------------------------------------------------------
class ISS(Enum):
    NEW = 0
    OPEN_SENT = 1
    INFO_SENT = 2
    BURST_SENT = 3
    ENDED = 4
    FAILED = 5
    ABORTING = 6
    ABORTED = 7


class IRS(Enum):
    NEW = 0
    OPEN_ACK_SENT = 1
    INFO_ACK_SENT = 2
    BURST_REPLY_SENT = 3
    ENDED = 4
    FAILED = 5
    ABORTED = 6
    RESUME = 7


class _Sitzung:
    def __init__(self, st: "Station", dxcall: str):
        self.st = st
        self.dxcall = R.voll(dxcall)
        self.snr = 0.0
        self.stufe = 0
        self.vorige_stufe = 0
        self.je_burst = 1
        self.empfangen_ev = threading.Event()
        self.beginn = time.time()
        self.ende = 0.0
        self.id = 0
        self.state = None

    def senden(self, rahmen: bytes, mode) -> None:
        if mode == "auto":
            mode = SPEED_LEVEL[self.stufe]["mode"]
        self.st.senden(mode, [rahmen])

    def statistik(self, bytes_: int) -> dict:
        dauer = (self.ende or time.time()) - self.beginn
        return {"bytes": bytes_, "dauer_s": dauer, "bit_s": int(bytes_ * 8 / dauer) if dauer > 0 else 0}

    def rahmen(self, f: dict) -> None:
        self.empfangen_ev.set()
        aktion = self.UEBERGANG.get(self.state, {}).get(f["frame_type_int"])
        if aktion:
            getattr(self, aktion)(f)


class SitzungISS(_Sitzung):
    RETRIES_CONNECT, RETRIES_INFO, RETRIES_DATA, RETRIES_STOP = 5, 10, 25, 5
    TIMEOUT_CONNECT_ACK, TIMEOUT_TRANSFER, TIMEOUT_STOP_ACK = 4.5, 3.5, 4.5
    UEBERGANG = {
        ISS.OPEN_SENT: {R.FT.ARQ_SESSION_OPEN_ACK: "send_info"},
        ISS.INFO_SENT: {R.FT.ARQ_SESSION_OPEN_ACK: "send_info", R.FT.ARQ_SESSION_INFO_ACK: "send_data"},
        ISS.BURST_SENT: {R.FT.ARQ_SESSION_INFO_ACK: "send_data", R.FT.ARQ_BURST_ACK: "send_data"},
        ISS.FAILED: {R.FT.ARQ_STOP_ACK: "aborted"},
        ISS.ABORTING: {R.FT.ARQ_STOP_ACK: "aborted"},
        ISS.ABORTED: {R.FT.ARQ_STOP_ACK: "aborted"},
    }

    def __init__(self, st, dxcall: str, daten: bytes, typ: int, fertig: Callable[[bool, "SitzungISS"], None]):
        super().__init__(st, dxcall)
        self.daten = bytes(daten)
        self.laenge = len(daten)
        self.crc = R.crc32(self.daten)
        self.typ = typ
        self.fertig = fertig
        self.bestaetigt = 0
        self.erwartet = 0
        self.state = ISS.NEW
        crc_int = int.from_bytes(self.crc, "little") % 256
        belegt = set(st.iss)
        self.id = crc_int if crc_int and crc_int not in belegt else \
            next(i for i in random.sample(range(1, 256), 255) if i not in belegt)

    def _twr(self, burst: list[bytes], timeout: float, versuche: int, mode, ist_burst: bool = False) -> None:
        def lauf():
            n = versuche
            while n > 0 and self.state not in (ISS.ABORTED, ISS.ABORTING):
                self.empfangen_ev = threading.Event()
                for r in burst:
                    self.senden(r, mode)
                self.empfangen_ev.clear()
                if self.empfangen_ev.wait(timeout):
                    return
                n -= 1
                if n == self.RETRIES_DATA - 2 and ist_burst and self.stufe > 0 \
                        and self.state not in (ISS.ABORTED, ISS.ABORTING):
                    self.stufe = 0
                    self.send_data({"flag": {"ABORT": False, "FINAL": False}, "speed_level": 0}, ausweich=True)
                    return
            if self.state not in (ISS.ABORTED, ISS.ABORTING, ISS.ENDED):
                self._fehlgeschlagen()
        threading.Thread(target=lauf, daemon=True, name="freedata-iss").start()

    def start(self) -> None:
        self.st.ereignis("arq", {"richtung": "aus", "id": self.id, "dx": self.dxcall, "stand": 0,
                                 "gesamt": self.laenge, "zustand": "OPEN"})
        self.state = ISS.OPEN_SENT
        self._twr([self.st.fabrik.arq_open(self.dxcall, self.id, self.st.max_bw)], self.TIMEOUT_CONNECT_ACK,
                  self.RETRIES_CONNECT, M.signalling)

    def send_info(self, f: dict) -> None:
        if f["flag"]["ABORT"]:
            return self.aborted(f)
        self.state = ISS.INFO_SENT
        self._twr([self.st.fabrik.arq_info(self.id, self.laenge, self.crc, self.typ)], self.TIMEOUT_CONNECT_ACK,
                  self.RETRIES_INFO, M.signalling)

    def send_data(self, f: dict, ausweich: bool = False) -> None:
        if "offset" in f:
            self.erwartet = f["offset"]
        if self.state in (ISS.ABORTED, ISS.ABORTING):
            return
        if "speed_level" in f and 0 <= f["speed_level"] < len(SPEED_LEVEL):
            self.stufe = f["speed_level"]
        if self.erwartet > self.laenge:
            self.bestaetigt = self.laenge
        elif not ausweich:
            self.bestaetigt = self.erwartet
        self.st.ereignis("arq", {"richtung": "aus", "id": self.id, "dx": self.dxcall, "stand": self.bestaetigt,
                                 "gesamt": self.laenge, "zustand": "BURST", "stufe": self.stufe})
        if f["flag"]["ABORT"]:
            return self.aborted(f)
        if f["flag"].get("FINAL"):
            if self.bestaetigt == self.laenge and f["flag"].get("CHECKSUM"):
                self._beendet()
            else:
                self._fehlgeschlagen()
            return
        mode = SPEED_LEVEL[self.stufe]["mode"]
        groesse = R.nutzlast_burst(mode)
        burst = []
        for _ in range(self.je_burst):
            off = self.bestaetigt
            teil = self.daten[off:off + groesse]
            self.erwartet = off + len(teil)
            burst.append(self.st.fabrik.arq_burst(mode, self.id, off, teil, self.stufe))
        self.state = ISS.BURST_SENT
        self._twr(burst, self.TIMEOUT_TRANSFER, self.RETRIES_DATA, "auto", ist_burst=True)

    def _beendet(self) -> None:
        self.ende = time.time()
        self.state = ISS.ENDED
        self.st.ereignis("arq", {"richtung": "aus", "id": self.id, "dx": self.dxcall, "stand": self.laenge,
                                 "gesamt": self.laenge, "zustand": "ENDED", **self.statistik(self.laenge)})
        self.st.iss.pop(self.id, None)
        self.fertig(True, self)

    def _fehlgeschlagen(self) -> None:
        self.ende = time.time()
        self.state = ISS.FAILED
        self.st.ereignis("arq", {"richtung": "aus", "id": self.id, "dx": self.dxcall, "stand": self.bestaetigt,
                                 "gesamt": self.laenge, "zustand": "FAILED"})
        self.fertig(False, self)

    def abbrechen(self) -> None:
        self.state = ISS.ABORTING
        self.empfangen_ev.set()
        self._twr([self.st.fabrik.arq_stop(self.id)], self.TIMEOUT_STOP_ACK, self.RETRIES_STOP, M.signalling)

    def aborted(self, f=None) -> None:
        if self.state not in (ISS.ABORTED, ISS.ENDED):
            self.ende = time.time()
            self.state = ISS.ABORTED
            self.empfangen_ev.set()
            self.st.ereignis("arq", {"richtung": "aus", "id": self.id, "dx": self.dxcall, "stand": self.bestaetigt,
                                     "gesamt": self.laenge, "zustand": "ABORTED"})
            self.fertig(False, self)


class SitzungIRS(_Sitzung):
    TIMEOUT_CONNECT, TIMEOUT_DATA = 55.0, 90.0
    UEBERGANG = {
        IRS.NEW: {R.FT.ARQ_SESSION_OPEN: "send_open_ack", R.FT.ARQ_STOP: "send_stop_ack"},
        IRS.OPEN_ACK_SENT: {R.FT.ARQ_SESSION_OPEN: "send_open_ack", R.FT.ARQ_SESSION_INFO: "send_info_ack",
                            R.FT.ARQ_STOP: "send_stop_ack"},
        IRS.INFO_ACK_SENT: {R.FT.ARQ_SESSION_INFO: "send_info_ack", R.FT.ARQ_BURST_FRAME: "receive_data",
                            R.FT.ARQ_STOP: "send_stop_ack"},
        IRS.BURST_REPLY_SENT: {R.FT.ARQ_BURST_FRAME: "receive_data", R.FT.ARQ_STOP: "send_stop_ack"},
        IRS.ENDED: {R.FT.ARQ_BURST_FRAME: "receive_data", R.FT.ARQ_STOP: "send_stop_ack"},
        IRS.FAILED: {R.FT.ARQ_BURST_FRAME: "receive_data"},
        IRS.ABORTED: {R.FT.ARQ_STOP: "send_stop_ack"},
        IRS.RESUME: {R.FT.ARQ_SESSION_OPEN: "send_open_ack", R.FT.ARQ_BURST_FRAME: "receive_data"},
    }

    def __init__(self, st, dxcall: str, sid: int):
        super().__init__(st, dxcall)
        self.id = sid
        self.state = IRS.NEW
        self.typ = None
        self.laenge = 0
        self.crc_soll = ""
        self.daten: bytearray | None = None
        self.empfangen_bytes = 0
        self.max_bw = 0
        self.abbruch = False

    def _tuw(self, r: bytes, timeout: float, mode) -> None:
        def lauf():
            self.empfangen_ev.clear()
            self.senden(r, mode)
            if not self.empfangen_ev.wait(timeout) and self.state not in (IRS.ABORTED, IRS.FAILED, IRS.ENDED):
                self._fehlgeschlagen()
        threading.Thread(target=lauf, daemon=True, name="freedata-irs").start()

    def send_open_ack(self, f: dict) -> None:
        self.max_bw = min(f["maximum_bandwidth"], self.st.max_bw) if self.st.max_bw else f["maximum_bandwidth"]
        if f["protocol_version"] != R.ARQ_PROTOCOL_VERSION:
            self.abbruch = True
            self.state = IRS.ABORTED
        self.st.ereignis("arq", {"richtung": "ein", "id": self.id, "dx": self.dxcall, "stand": 0, "gesamt": 0,
                                 "zustand": "OPEN"})
        self._tuw(self.st.fabrik.arq_open_ack(self.id, self.dxcall, self.abbruch), self.TIMEOUT_CONNECT, M.signalling)
        if not self.abbruch:
            self.state = IRS.OPEN_ACK_SENT

    def send_info_ack(self, f: dict) -> None:
        if self.empfangen_bytes == 0:
            self.daten = bytearray(f["total_length"])
        self.laenge = f["total_length"]
        self.crc_soll = f["total_crc"]
        self.typ = f["type"]
        self._kalibrieren()
        self.st.ereignis("arq", {"richtung": "ein", "id": self.id, "dx": self.dxcall, "stand": self.empfangen_bytes,
                                 "gesamt": self.laenge, "zustand": "INFO"})
        self._tuw(self.st.fabrik.arq_info_ack(self.id, self.empfangen_bytes, self.stufe, self.je_burst,
                                              abbruch=self.abbruch), self.TIMEOUT_CONNECT, M.signalling)
        if not self.abbruch:
            self.state = IRS.INFO_ACK_SENT

    def _kalibrieren(self, f: dict | None = None) -> None:
        neu = stufe_fuer(self.snr if self.snr else -10, self.max_bw)
        modi = {SPEED_LEVEL[self.stufe]["mode"], SPEED_LEVEL[neu]["mode"]}
        if self.vorige_stufe != self.stufe:
            self.vorige_stufe = self.stufe
        modi.add(SPEED_LEVEL[self.vorige_stufe]["mode"])
        self.st.zusatzmodi(modi)
        self.stufe = neu

    def receive_data(self, f: dict) -> None:
        if f["offset"] != self.empfangen_bytes:
            self.empfangen_bytes = f["offset"]
        rest = self.laenge - self.empfangen_bytes
        teil = f["data"][:rest] if rest < len(f["data"]) else f["data"]
        if self.daten is None:
            return
        self.daten[f["offset"]:] = teil
        self.empfangen_bytes = len(self.daten)
        self.st.ereignis("arq", {"richtung": "ein", "id": self.id, "dx": self.dxcall, "stand": self.empfangen_bytes,
                                 "gesamt": self.laenge, "zustand": "BURST", "stufe": self.stufe})
        if self.empfangen_bytes != self.laenge:
            self._kalibrieren(f)
            ack = self.st.fabrik.arq_burst_ack(self.id, self.stufe, abbruch=self.abbruch)
            self.state = IRS.BURST_REPLY_SENT
            self._tuw(ack, self.TIMEOUT_DATA, M.signalling_ack)
            return
        if R.crc32(bytes(self.daten)).hex() == self.crc_soll:
            self.senden(self.st.fabrik.arq_burst_ack(self.id, self.stufe, final=True, pruefsumme=True),
                        M.signalling_ack)
            self.ende = time.time()
            self.state = IRS.ENDED
            self.st.ereignis("arq", {"richtung": "ein", "id": self.id, "dx": self.dxcall, "stand": self.laenge,
                                     "gesamt": self.laenge, "zustand": "ENDED", **self.statistik(self.laenge)})
            self.st.daten_erhalten(self.dxcall, bytes(self.daten), self.typ)
        else:
            self.senden(self.st.fabrik.arq_burst_ack(self.id, self.stufe, final=True, pruefsumme=False),
                        M.signalling_ack)
            self._fehlgeschlagen()

    def send_stop_ack(self, f: dict) -> None:
        self._tuw(self.st.fabrik.arq_stop_ack(self.id), self.TIMEOUT_CONNECT, M.signalling_ack)
        self.state = IRS.ABORTED
        self.st.ereignis("arq", {"richtung": "ein", "id": self.id, "dx": self.dxcall, "stand": self.empfangen_bytes,
                                 "gesamt": self.laenge, "zustand": "ABORTED"})
        self.st.zusatzmodi(set())

    def _fehlgeschlagen(self) -> None:
        self.ende = time.time()
        self.state = IRS.FAILED
        self.daten, self.empfangen_bytes = None, 0
        self.st.ereignis("arq", {"richtung": "ein", "id": self.id, "dx": self.dxcall, "stand": 0,
                                 "gesamt": self.laenge, "zustand": "FAILED"})
        self.st.zusatzmodi(set())


# --- Station ---------------------------------------------------------------------------------------
@dataclass
class Gehoert:
    ruf: str
    locator: str = ""
    snr: float = 0.0
    art: str = ""        # CQ, QRV, BEACON, PING, PING_ACK, ARQ
    zeit: float = 0.0
    away: bool = False


class Station:
    def __init__(self, rufzeichen: str, locator: str, senden: Callable[[M, list[bytes]], None],
                 ereignis: Callable[[str, dict], None] | None = None,
                 modi_setzen: Callable[[list[M]], None] | None = None, max_bw: int = 2438,
                 auf_cq_antworten: bool = True, darf_senden: Callable[[], bool] | None = None):
        self.fabrik = R.Fabrik(rufzeichen, locator)
        self._senden = senden
        self._ereignis = ereignis or (lambda art, d: None)
        self._modi_setzen = modi_setzen or (lambda m: None)
        self.max_bw = max_bw
        self.auf_cq_antworten = auf_cq_antworten
        self.iss: dict[int, SitzungISS] = {}
        self.irs: dict[int, SitzungIRS] = {}
        self.gehoert: dict[str, Gehoert] = {}
        self.nachrichten: list[Nachricht] = []
        self._tx = threading.Lock()
        self._warteschlange: list[Nachricht] = []
        self._zusatz: set = set()
        self._gepingt: set[str] = set()
        self.darf_senden = darf_senden or (lambda: True)
        self._quittungen: list[Nachricht] = []        # Lesebestätigungen, die ohne Sendefreigabe warten
        self._ssids = {R.voll(f"{rufzeichen.split('-')[0]}-{n}") for n in range(16)}

    # Transport
    def senden(self, mode: M, rahmen: list[bytes]) -> None:
        with self._tx:
            self._senden(mode, rahmen)

    def ereignis(self, art: str, daten: dict) -> None:
        try:
            self._ereignis(art, daten)
        except Exception:  # Anzeige darf das Protokoll nicht stören
            log.exception("FreeDATA-Ereignis")

    def zusatzmodi(self, modi: set) -> None:
        self._zusatz = set(modi)
        self._modi_setzen(GRUNDMODI + [m for m in SPEED_LEVEL_MODI if m in self._zusatz and m not in GRUNDMODI])

    def fuer_mich(self, crc_hex: str) -> bool:
        return any(R.crc24(r).hex() == crc_hex for r in self._ssids) or \
            R.crc24(self.fabrik.ruf.split("-")[0]).hex() == crc_hex

    def _hoeren(self, ruf: str, art: str, snr: float, locator: str = "", away: bool = False) -> None:
        g = self.gehoert.get(ruf) or Gehoert(ruf)
        g.art, g.snr, g.zeit, g.away = art, snr, time.time(), away
        if locator:
            g.locator = locator
        self.gehoert[ruf] = g
        self.ereignis("gehoert", {"ruf": ruf, "art": art, "snr": snr, "locator": g.locator, "away": away})

    # Empfang
    def empfangen(self, e: Empfangen) -> None:
        f = R.zerlegen(e.daten, e.mode)
        if f is None:
            return
        typ = f["frame_type_int"]
        snr = float(e.snr)
        if typ == R.FT.CQ:
            self._hoeren(f["origin"], "CQ", snr, f["gridsquare"])
            if self.auf_cq_antworten and not self.iss and not self.irs:
                def qrv():
                    time.sleep(random.randint(0, 5))
                    self.senden(M.signalling, [self.fabrik.qrv(snr)])
                    for n in [n for n in self._warteschlange if n.destination == R.voll(f["origin"])]:
                        self._senden_starten(n)
                threading.Thread(target=qrv, daemon=True).start()
        elif typ == R.FT.QRV:
            self._hoeren(f["origin"], "QRV", f["snr"], f["gridsquare"])
        elif typ == R.FT.BEACON:
            self._hoeren(f["origin"], "BEACON", snr, f["gridsquare"], f["flag"].get("AWAY_FROM_KEY", False))
        elif typ == R.FT.PING:
            self._hoeren(f["origin"], "PING", snr)
            if self.fuer_mich(f["destination_crc"]):
                threading.Thread(target=lambda: self.senden(M.signalling, [self.fabrik.ping_ack(f["origin"], snr)]),
                                 daemon=True).start()
        elif typ == R.FT.PING_ACK:
            if f["destination_crc"] == R.crc24(self.fabrik.ruf).hex():
                ruf = self._ruf_zu_crc(f["origin_crc"])
                self._hoeren(ruf or f["origin_crc"], "PING_ACK", f["snr"], f["gridsquare"])
                self.ereignis("ping_ack", {"ruf": ruf, "snr_dort": f["snr"], "snr_hier": snr,
                                           "locator": f["gridsquare"]})
        elif typ == R.FT.ARQ_SESSION_OPEN:
            if not self.fuer_mich(f["destination_crc"]):
                return
            s = self.irs.get(f["session_id"])
            if s is None or s.state in (IRS.ENDED, IRS.FAILED, IRS.ABORTED):
                s = self.irs[f["session_id"]] = SitzungIRS(self, f["origin"], f["session_id"])
            self._hoeren(f["origin"], "ARQ", snr)
            s.snr = snr
            s.rahmen(f)
        elif "session_id" in f:
            sid = f["session_id"]
            s = self.iss.get(sid) if typ in (R.FT.ARQ_SESSION_OPEN_ACK, R.FT.ARQ_SESSION_INFO_ACK,
                                             R.FT.ARQ_BURST_ACK, R.FT.ARQ_STOP_ACK) else self.irs.get(sid)
            if s is None and typ == R.FT.ARQ_STOP_ACK:
                s = self.irs.get(sid)
            if s is not None:
                s.snr = snr
                s.rahmen(f)

    def _ruf_zu_crc(self, crc_hex: str) -> str:
        for r in list(self._gepingt) + list(self.gehoert):
            if R.crc24(R.voll(r)).hex() == crc_hex:
                return r
        for n in self.nachrichten:
            for r in (n.origin, n.destination):
                if R.crc24(r).hex() == crc_hex:
                    return r
        return ""

    # Befehle
    def cq(self) -> None:
        threading.Thread(target=lambda: self.senden(M.signalling, [self.fabrik.cq()]), daemon=True).start()

    def ping(self, ziel: str) -> None:
        self._gepingt.add(R.voll(ziel))
        threading.Thread(target=lambda: self.senden(M.signalling, [self.fabrik.ping(ziel)]), daemon=True).start()

    def bake(self, away_from_key: bool = False) -> None:
        threading.Thread(target=lambda: self.senden(M.signalling, [self.fabrik.beacon(away_from_key)]),
                         daemon=True).start()

    def daten_senden(self, ziel: str, daten: bytes, typ: int = TYP_RAW,
                     fertig: Callable[[bool, SitzungISS], None] | None = None) -> SitzungISS:
        s = SitzungISS(self, ziel, verpacken(daten, typ), typ, fertig or (lambda ok, s: None))
        self.iss[s.id] = s
        s.start()
        return s

    def nachricht_senden(self, ziel: str, text: str, anhaenge: list | None = None) -> Nachricht:
        n = Nachricht.neu(self.fabrik.ruf, ziel, text, anhaenge)
        self.nachrichten.append(n)
        self._senden_starten(n)
        return n

    def _senden_starten(self, n: Nachricht) -> None:
        if n in self._warteschlange:
            self._warteschlange.remove(n)
        n.status = "transmitting"
        self.ereignis("nachricht", {"nachricht": n})

        def fertig(ok: bool, _s) -> None:
            n.status = "transmitted" if ok else "failed"
            if not ok:
                self._warteschlange.append(n)       # beim nächsten CQ/Wiederholen erneut
            self.ereignis("nachricht", {"nachricht": n})
        self.daten_senden(n.destination, n.payload(), TYP_P2PMSG, fertig)

    def wiederholen(self, n: Nachricht) -> None:
        self._senden_starten(n)

    def gelesen(self, n: Nachricht) -> None:
        """Eingehende Nachricht gelesen; HAM-Operator-Toolbox-Gegenstellen bekommen eine Lesebestätigung."""
        if not n.eingehend or n.gelesen:
            return
        n.gelesen = True
        self.ereignis("nachricht", {"nachricht": n})
        if n.hamtoolbox and not n.read_receipt:
            if not self.darf_senden():
                self._quittungen.append(n)
                return
            q = Nachricht.neu(self.fabrik.ruf, n.origin, "")
            q.read_receipt = n.id
            self.daten_senden(q.destination, q.payload(), TYP_P2PMSG)

    def nachholen(self) -> None:
        """Nach der Sendefreigabe: vorgemerkte Lesebestätigungen senden."""
        warten, self._quittungen = self._quittungen, []
        for n in warten:
            n.gelesen = False
            self.gelesen(n)

    def daten_erhalten(self, dxcall: str, daten: bytes, typ: int) -> None:
        roh = entpacken(daten, typ)
        if typ != TYP_P2PMSG:
            self.ereignis("daten", {"dx": dxcall, "daten": roh, "typ": typ})
            return
        n = Nachricht.aus_payload(roh)
        if n.read_receipt:
            for alt in self.nachrichten:
                if alt.id == n.read_receipt and not alt.eingehend:
                    alt.gelesen = True
                    self.ereignis("nachricht", {"nachricht": alt})
            return
        if any(a.id == n.id for a in self.nachrichten):
            return                       # doppelt (Wiederholung nach verlorener Schlussbestätigung)
        self.nachrichten.append(n)
        self.ereignis("nachricht", {"nachricht": n})


SPEED_LEVEL_MODI = [d["mode"] for d in SPEED_LEVEL.values()]
