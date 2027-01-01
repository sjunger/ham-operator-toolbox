"""ARDOP-Station: bindet das Modem an Empfangston und Sender der App, führt Verbindungszustand und Textverlauf und
stellt auf Wunsch die Befehls- und Datenschnittstelle von ardopcf für andere Programme bereit (`Bruecke`, z. B. Pat
für Winlink).

Halbduplex: Das Modem gibt eine ganze Aussendung ab und wartet, bis sie gesendet ist. Seine Uhr läuft nach dem
Empfangston; für die Sendezeit bekommt es deshalb ebenso viel Stille."""

from __future__ import annotations

import logging
import re
import select
import socket
import struct
import threading
import time

import numpy as np

from hamtoolbox.modi.ardop.modem import RATE, Modem

log = logging.getLogger(__name__)
#: Zustände des Modems, in denen eine Verbindung besteht
VERBUNDEN = ("ISS", "IRS", "IDLE", "IRSTOISS")


def breite_hz(rahmen: str) -> float:
    """Belegte Bandbreite einer Aussendung nach ihrem Rahmennamen (z. B. 4PSK.2000.100.E); Steuerrahmen und
    Kennungen liegen in 200 Hz."""
    m = re.search(r"\.(200|500|1000|2000)\.", rahmen or "")
    return float(m.group(1)) if m else 200.0


def belegt(rahmen: str) -> tuple[float, float]:
    """Belegter Bereich relativ zum Dial (Hz), Mitte 1500 Hz."""
    b = breite_hz(rahmen) / 2 + 50
    return 1_500.0 - b, 1_500.0 + b


class Station:
    """`senden(pcm, rahmen)` überträgt eine Aussendung und kehrt nach ihrem Ende zurück (eigener Faden);
    `melden(art, daten)` kommt aus Fäden: zustand, verbunden, getrennt, text, gehoert, daten_offen, fehler, tx."""

    def __init__(self, ruf: str, locator: str, senden, melden, darf_senden, bandbreite: int = 500):
        self.ruf, self.locator = ruf.upper(), locator
        self._senden, self._melden, self._darf = senden, melden, darf_senden
        self.bandbreite = bandbreite
        self.gegenstation, self.modemzustand, self.offen = "", "DISC", 0
        self.sendet = threading.Event()
        self.bruecke: Bruecke | None = None
        self.einrichten_offen = False            # eigene Einstellungen setzen, sobald getrennt ist
        self._rahmen = ""
        self._pegel = 0.0
        self._rest = bytearray()
        self._zu = False
        self.modem = Modem(self._vom_modem)
        self._einrichten()

    def _einrichten(self) -> None:
        for c in ("INITIALIZE", f"MYCALL {self.ruf}", f"GRIDSQUARE {self.locator[:6]}", "PROTOCOLMODE ARQ",
                  "ARQTIMEOUT 120", "MONITOR TRUE", "AUTOBREAK TRUE", "BUSYBLOCK FALSE"):
            self.modem.befehl(c)
        self.setze_bandbreite(self.bandbreite)
        self.setze_freigabe(self._darf())

    def setze_bandbreite(self, hz: int) -> None:
        self.bandbreite = int(hz)
        self.modem.befehl(f"ARQBW {self.bandbreite}MAX")

    def setze_freigabe(self, an: bool) -> None:
        """Nur mit Freigabe auf Anrufe und Pings antworten."""
        self.modem.befehl(f"LISTEN {'TRUE' if an else 'FALSE'}")
        self.modem.befehl(f"ENABLEPINGACK {'TRUE' if an else 'FALSE'}")
        if not an and self.modemzustand != "DISC":
            self.modem.befehl("ABORT")

    # --- Bedienung ---
    def anrufen(self, ruf: str) -> None:
        self.modem.befehl(f"ARQCALL {ruf.upper()} 10")

    def ping(self, ruf: str) -> None:
        self.modem.befehl(f"PING {ruf.upper()} 3")

    def trennen(self) -> None:
        self.modem.befehl("DISCONNECT")

    def programm_weg(self) -> None:
        """Fremdes Programm hat die Schnittstelle verlassen: Verbindung trennen, dann eigene Einstellungen setzen.
        Erst nach dem Trennen: PROTOCOLMODE bricht es sonst ab, und die Gegenstation wartet bis zum Zeitlimit."""
        if self.modemzustand in VERBUNDEN:
            self.einrichten_offen = True
            self.modem.befehl("DISCONNECT")
            self.modem.befehl("PURGEBUFFER")
            if self.modemzustand != "DISC" or not self.einrichten_offen:
                return                                      # weiter in `_befehl`, sobald das Modem DISC meldet
            self.einrichten_offen = False
        else:
            self.modem.befehl("ABORT")
            self.modem.befehl("PURGEBUFFER")
        self._einrichten()

    def abbrechen(self) -> None:
        self.modem.befehl("ABORT")

    def text(self, zeile: str) -> None:
        self.modem.daten((zeile + "\r").encode("utf-8"))

    def rundruf(self, zeile: str, betriebsart: str, wiederholungen: int = 0) -> None:
        """Text ohne Verbindung an alle (FEC)."""
        self.modem.befehl("PROTOCOLMODE FEC")
        self.modem.befehl(f"FECMODE {betriebsart}")
        self.modem.befehl(f"FECREPEATS {int(wiederholungen)}")
        self.text(zeile)
        self.modem.befehl("FECSEND TRUE")

    # --- Ton ---
    def zufuehren(self, audio12k: np.ndarray) -> None:
        if not len(audio12k) or self.sendet.is_set():
            return
        x = np.asarray(audio12k).real.astype(np.float64)
        rms = float(np.sqrt(np.mean(x ** 2))) + 1e-9
        # langsame Regelung: Amplituden innerhalb eines Rahmens (16QAM) bleiben erhalten
        a = min(1.0, len(x) / (2.0 * RATE))
        self._pegel = rms if self._pegel == 0.0 else max((1 - a) * self._pegel + a * rms, rms / 6)
        self.modem.ton(np.clip(x * (2_000.0 / self._pegel), -32767, 32767).astype(np.int16))

    def _aussenden(self, pcm: np.ndarray, rahmen: str) -> None:
        self.sendet.set()
        beginn = time.monotonic()
        try:
            if self._darf():
                self._melden("tx", {"rahmen": rahmen})
                self._senden(pcm, rahmen)
            else:
                self._melden("fehler", {"text": "TX not enabled – transmission suppressed"})
        except Exception as exc:                        # noqa: BLE001 – das Modem muss weiterlaufen
            log.exception("ARDOP: transmission failed")
            self._melden("fehler", {"text": f"Transmission failed: {exc}"})
            self.modem.befehl("ABORT")
        finally:
            self.modem.ton(np.zeros(int((time.monotonic() - beginn) * RATE), np.int16))
            self.sendet.clear()
            self.modem.sendung_fertig()

    # --- Meldungen des Modems (Lesefaden) ---
    def _vom_modem(self, art: str, d) -> None:
        if art == "tx":
            self._rahmen = d
        elif art == "senden":
            r, self._rahmen = self._rahmen, ""
            threading.Thread(target=self._aussenden, args=(d, r), daemon=True, name="ardop-tx").start()
        elif art == "befehl":
            if self.bruecke:
                self.bruecke.befehl_senden(d)
            self._befehl(d)
        elif art == "daten":
            if self.bruecke:
                self.bruecke.daten_senden(*d)
            self._daten(*d)
        elif art == "ende" and not self._zu:
            self._melden("fehler", {"text": "The ARDOP modem has stopped – choose the band again"})

    def _befehl(self, t: str) -> None:
        wort, _, rest = t.strip().partition(" ")
        if wort == "NEWSTATE":
            vorher, self.modemzustand = self.modemzustand, rest.strip().upper()
            self._melden("zustand", {"zustand": self.modemzustand})
            if self.modemzustand == "DISC" and self.einrichten_offen:
                self.einrichten_offen = False
                self._einrichten()
            elif self.modemzustand == "DISC" and vorher == "FECSEND" and not (self.bruecke and self.bruecke.belegt):
                # nach einem eigenen Rundruf wieder Verbindungen annehmen; nur dann, denn PROTOCOLMODE bricht auch
                # einen gerade begonnenen Anruf ab
                self.modem.befehl("PROTOCOLMODE ARQ")
        elif wort == "CONNECTED":
            teile = rest.split()
            self.gegenstation = teile[0] if teile else ""
            self._rest.clear()
            self._melden("verbunden", {"ruf": self.gegenstation, "bandbreite": teile[1] if len(teile) > 1 else ""})
        elif wort == "DISCONNECTED":
            if self._rest:
                self._zeile(bytes(self._rest), "ARQ")
                self._rest.clear()
            ruf, self.gegenstation = self.gegenstation, ""
            self._melden("getrennt", {"ruf": ruf})
        elif wort == "BUFFER" and rest.strip().isdigit():
            self.offen = int(rest)
            self._melden("daten_offen", {"bytes": self.offen})
        elif wort in ("PING", "PINGREPLY", "PINGACK"):
            self._melden("ping", {"text": t.strip()})
            if wort == "PING" and ">" in rest:
                self._melden("gehoert", {"ruf": rest.split(">")[0], "art": "PING"})
        elif wort in ("FAULT", "REJECTEDBW", "REJECTEDBUSY") or t.startswith("STATUS CONNECT TO"):
            self._melden("fehler", {"text": t.strip()})

    def _zeile(self, roh: bytes, art: str) -> None:
        t = roh.decode("utf-8", "replace").strip("\r\n\0")
        if t:
            self._melden("text", {"text": t, "art": art, "ruf": self.gegenstation if art == "ARQ" else ""})

    def _daten(self, kennung: str, d: bytes) -> None:
        if kennung == "ARQ":
            self._rest += d
            while True:
                i = min((k for k in (self._rest.find(b"\r"), self._rest.find(b"\n")) if k >= 0), default=-1)
                if i < 0:
                    break
                self._zeile(bytes(self._rest[:i]), "ARQ")
                del self._rest[:i + 1]
        elif kennung == "FEC":
            self._zeile(d, "FEC")
        elif kennung == "IDF":
            t = d.decode("latin-1").strip(" \0")
            m = re.search(r"ID:?\s*([A-Z0-9/-]+)\s*(?:\[([A-Za-z0-9]+)\])?", t)
            if m:
                self._melden("gehoert", {"ruf": m.group(1), "art": "ID", "locator": m.group(2) or ""})

    def bruecke_oeffnen(self, port: int) -> None:
        self.bruecke_schliessen()
        self.bruecke = Bruecke(self, port)

    def bruecke_schliessen(self) -> None:
        b, self.bruecke = self.bruecke, None
        if b:
            b.schliessen()

    def beenden(self) -> None:
        self._zu = True
        self.bruecke_schliessen()
        self.modem.beenden()


class Bruecke:
    """Schnittstelle wie ardopcf: Befehle auf `port` (Zeilen mit CR), Daten auf `port`+1 (Länge 2 Byte big endian +
    Inhalt). Nur auf diesem Rechner erreichbar (127.0.0.1), ein Programm zur Zeit."""

    #: gehören der App: Modem beenden, Soundkarte, Sendetaste
    GESPERRT = ("CLOSE", "CAPTURE", "PLAYBACK", "RADIOPTTON", "RADIOPTTOFF", "RADIOHEX", "RADIOFREQ", "INPUTNOISE")

    def __init__(self, station: Station, port: int):
        self.station, self.port = station, port
        self._zu = False
        self._lock = threading.Lock()
        self._c: dict[str, socket.socket | None] = {"befehl": None, "daten": None}
        self._s = []
        try:
            for name, p in (("befehl", port), ("daten", port + 1)):
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self._s.append(s)
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):              # Windows: Port nicht mit anderen teilen
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("127.0.0.1", p))
                s.listen(1)
                threading.Thread(target=self._annehmen, args=(s, name), daemon=True, name=f"ardop-{name}").start()
        except OSError:
            self.schliessen()
            raise

    @property
    def belegt(self) -> bool:
        """Ein Programm ist verbunden."""
        return self._c["befehl"] is not None

    def _annehmen(self, s: socket.socket, name: str) -> None:
        while not self._zu:
            try:
                c, _ = s.accept()
            except OSError:
                return
            with self._lock:
                self._c[name] = c
            if name == "befehl":
                self.station.einrichten_offen = False       # neues Programm bringt eigene Einstellungen mit
                self.station._melden("programm", {"an": True})
            try:
                (self._befehle if name == "befehl" else self._daten)(c)
            except OSError:
                pass
            with self._lock:
                self._c[name] = None
            c.close()
            if name == "befehl" and not self._zu:       # Programm weg: trennen, eigene Einstellungen wieder setzen
                self.station.programm_weg()
                self.station._melden("programm", {"an": False})

    def _befehle(self, c: socket.socket) -> None:
        puffer = b""
        while d := c.recv(4096):
            puffer += d
            if len(puffer) > 65_536:
                return
            while b"\r" in puffer:
                z, puffer = puffer.split(b"\r", 1)
                t = z.decode("latin-1").strip()
                if t and t.split()[0].upper() not in self.GESPERRT:
                    self.station.modem.befehl(t)

    def _daten(self, c: socket.socket) -> None:
        puffer = b""
        while d := c.recv(8192):
            puffer += d
            while len(puffer) >= 2 and len(puffer) >= 2 + (n := struct.unpack(">H", puffer[:2])[0]):
                self.station.modem.daten(puffer[2:2 + n])
                puffer = puffer[2 + n:]

    def _raus(self, name: str, d: bytes) -> None:
        with self._lock:
            c = self._c[name]
        if c:
            try:
                if select.select([], [c], [], 1.0)[1]:      # liest das Programm nicht, darf es das Modem nicht aufhalten
                    c.sendall(d)
            except (OSError, ValueError):
                pass

    def befehl_senden(self, t: str) -> None:
        self._raus("befehl", t.encode("latin-1", "replace") + b"\r")

    def daten_senden(self, kennung: str, d: bytes) -> None:
        self._raus("daten", struct.pack(">H", len(d) + 3) + kennung.encode("latin-1") + d)

    def schliessen(self) -> None:
        self._zu = True
        with self._lock:
            offen = self._s + [c for c in self._c.values() if c]
        for s in offen:
            for f in (lambda s=s: s.shutdown(socket.SHUT_RDWR), s.close):
                try:
                    f()
                except OSError:
                    pass
