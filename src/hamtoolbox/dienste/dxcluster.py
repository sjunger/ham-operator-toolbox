"""DX-Cluster (Telnet): Anmeldung mit dem eigenen Rufzeichen, Spots lesen, bei Abbruch neu verbinden.

Spot-Zeilen wie bei DX Spider, AR-Cluster und CC Cluster:
``DX de DL1ABC:     14074.0  JA1XYZ       FT8 -12 dB from PM95       1234Z JO31``

Verbunden wird nur mit eingeschaltetem Schalter (Einstellungen → Dienste); der Knoten bekommt dabei das eigene
Rufzeichen (Anmeldung), sonst nichts.
"""

from __future__ import annotations

import logging
import re
import socket
import threading
import time
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

STANDARD = "dxc.ve7cc.net:23"
_verbinden = socket.create_connection           # in Tests ersetzbar
_SPOT = re.compile(r"^DX de\s+([A-Z0-9/\-#]+?)-?#?:\s+([\d.]+)\s+([A-Z0-9/]+)\s+(.*?)\s*(\d{4})Z(?:\s+([A-R]{2}\d{2}))?\s*$",
                   re.I)
#: Betriebsart aus dem Kommentar → Familie der Bandauswahl
_MODI = (("FT8", "FT8"), ("FT4", "FT4"), ("FT2", "FT2"), ("LQ8", "LQ8"), ("JS8", "JS8"), ("Q65", "Q65"), ("MSK144", "MSK144"),
         ("JT65", "JT65"), ("JT4", "JT4"), ("FST4W", "FST4W"), ("FST4", "FST4"), ("WSPR", "WSPR"), ("PSK31", "PSK31"),
         ("PSK63", "PSK63"), ("PSK125", "PSK125"), ("BPSK31", "PSK31"), ("RTTY", "RTTY"), ("OLIVIA", "Olivia"),
         ("HELL", "HELL"), ("SSTV", "SSTV"), ("FREEDV", "FreeDV"), ("M17", "M17"), ("CW", "CW"))


@dataclass(frozen=True)
class Spot:
    spotter: str
    freq_hz: float
    dx: str
    kommentar: str
    zeit: str                    # „1234Z“
    locator: str = ""
    empfangen: float = field(default=0.0, compare=False)

    @property
    def betriebsart(self) -> str:
        """Familie der Bandauswahl aus dem Kommentar (FT8, CW, …) oder ""."""
        worte = re.findall(r"[A-Z0-9]+", self.kommentar.upper())
        for schluessel, fam in _MODI:
            if schluessel in worte:
                return fam
        return ""


def auswerten(zeile: str, jetzt: float | None = None) -> Spot | None:
    m = _SPOT.match(zeile.strip())
    if not m:
        return None
    try:
        f = float(m[2]) * 1e3
    except ValueError:
        return None
    return Spot(m[1].rstrip("-#:").upper(), f, m[3].upper(), m[4].strip(), m[5] + "Z", (m[6] or "").upper(),
                time.time() if jetzt is None else jetzt)


def adresse(text: str) -> tuple[str, int]:
    """„host:port“ (ohne Port: 23) → (host, port)."""
    t = text.strip()
    if not t:
        raise ValueError("No address for the DX cluster")
    host, _, port = t.rpartition(":") if ":" in t else (t, "", "23")
    if not host:
        host, port = t, "23"
    return host, int(port)


class ClusterVerbindung:
    """Hält die Verbindung im Hintergrund; `spot(Spot)` und `zustand(text)` werden aus dem Faden gerufen."""

    def __init__(self, adresse_text: str, rufzeichen: str, spot, zustand=lambda t: None):
        self.host, self.port = adresse(adresse_text)
        self.rufzeichen = rufzeichen.upper()
        self._spot, self._zustand = spot, zustand
        self._stop = threading.Event()
        self._sock: socket.socket | None = None
        self._faden = threading.Thread(target=self._lauf, daemon=True, name="dxcluster")

    def starten(self) -> None:
        self._faden.start()

    def stoppen(self) -> None:
        self._stop.set()
        s = self._sock
        if s is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _lauf(self) -> None:
        warte = 10.0
        while not self._stop.is_set():
            try:
                self._zustand(f"Connecting to {self.host}:{self.port} …")
                with _verbinden((self.host, self.port), timeout=20) as s:
                    self._sock = s
                    s.settimeout(300)
                    self._sitzung(s)
                warte = 10.0
            except OSError as exc:
                if self._stop.is_set():
                    break
                self._zustand(f"Disconnected ({exc}) – retry in {warte:.0f} s")
            finally:
                self._sock = None
            if self._stop.wait(warte):
                break
            warte = min(120.0, warte * 2)
        self._zustand("Off")

    def _sitzung(self, s: socket.socket) -> None:
        angemeldet = False
        rest = b""
        while not self._stop.is_set():
            daten = s.recv(4096)
            if not daten:
                raise OSError("Connection closed by the node")
            rest += daten
            if not angemeldet and re.search(rb"(login|call|callsign)\s*[:?>]?\s*$", rest.lower()):
                s.sendall(self.rufzeichen.encode() + b"\r\n")
                angemeldet = True
                rest = b""                                    # Anmeldeaufforderung nicht vor die erste Zeile
                self._zustand(f"Connected to {self.host} as {self.rufzeichen}")
            *zeilen, rest = rest.split(b"\n")
            for z in zeilen:
                t = z.decode("latin-1", "replace").strip("\r\x07 ")
                sp = auswerten(t)
                if sp is not None:
                    if not angemeldet:            # manche Knoten fragen nicht, sondern senden gleich
                        angemeldet = True
                        self._zustand(f"Connected to {self.host}")
                    self._spot(sp)
