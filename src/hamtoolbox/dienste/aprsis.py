"""APRS-IS: Verbindung zum APRS-Internet-System für alle APRS-Quellen der App (nur Richtung Internet).

* Packet/APRS über Funk: Empfangs-iGate – gehörte APRS-Rahmen gehen mit „qAR,<eigenes Rufzeichen>“ hinaus. Nicht
  weitergegeben werden Rahmen mit NOGATE, RFONLY oder TCPIP im Pfad, Fremdverkehr („}“), Abfragen („?“) und
  Wiederholungen desselben Rahmens innerhalb von 30 s.
* JS8 (wie JS8Call): „@APRSIS GRID <Locator>“ wird eine Positionsmeldung der Station, „@APRSIS CMD :ZIEL     :Text“ eine
  APRS-Nachricht; beides mit Zielkennung APJ8CL und „qAS,<eigenes Rufzeichen>“.
* Später auch LoRa APRS.

Verbunden wird nur mit eingeschaltetem Schalter (Einstellungen → Dienste); angemeldet mit dem eigenen Rufzeichen und
dem daraus berechneten Passcode (öffentliches Standardverfahren). Aus dem Internet wird nichts auf Funk gesendet.
"""

from __future__ import annotations

import logging
import queue
import re
import socket
import threading
import time

log = logging.getLogger(__name__)

STANDARD = "rotate.aprs2.net:14580"
_verbinden = socket.create_connection           # in Tests ersetzbar
JS8_ZIEL = "APJ8CL"                              # Zielkennung von JS8Call
WIEDERHOLUNG_S = 30.0
_RUF = re.compile(r"^[A-Z0-9]{1,6}(-[0-9A-Z]{1,2})?$")


def passcode(rufzeichen: str) -> int:
    """APRS-IS-Passcode zum Rufzeichen (ohne SSID), öffentliches Standardverfahren."""
    ruf = rufzeichen.upper().split("-")[0]
    h = 0x73E2
    for i in range(0, len(ruf), 2):
        h ^= ord(ruf[i]) << 8
        if i + 1 < len(ruf):
            h ^= ord(ruf[i + 1])
    return h & 0x7FFF


def gueltiger_ruf(ruf: str) -> bool:
    return bool(_RUF.match(ruf.upper()))


# --- Rahmen für APRS-IS (TNC2-Text) --------------------------------------------------------------------------------
def igate_zeile(text: str, eigen: str) -> str | None:
    """Gehörter Rahmen „QUELLE>ZIEL,PFAD:Info“ → Zeile fürs Empfangs-iGate oder None (nicht weiterzugeben)."""
    kopf, sep, info = text.partition(":")
    if not sep or not info or not eigen:
        return None
    quelle, _, rest = kopf.partition(">")
    teile = [t for t in rest.split(",") if t]
    if not teile or not gueltiger_ruf(quelle):
        return None
    pfad = [t.rstrip("*").upper() for t in teile[1:]]
    if any(p in ("NOGATE", "RFONLY", "TCPIP", "TCPXX") or p.startswith("Q") and len(p) == 3 for p in pfad):
        return None
    if info.startswith(("}", "?")):
        return None
    info = info.replace("⏎", "\r").split("\r")[0].split("\n")[0]
    if not info:
        return None
    return f"{kopf},qAR,{eigen.upper()}:{info}"


def js8_zeile(von: str, befehl: str, text: str, eigen: str) -> str | None:
    """JS8-Nachricht an @APRSIS (Befehl „ GRID“ oder „ CMD“) → APRS-IS-Zeile oder None."""
    from hamtoolbox.modi.js8.protokoll import basisrufzeichen
    from hamtoolbox.modi.packet import aprs
    ruf = basisrufzeichen(von).upper()
    if not eigen or not gueltiger_ruf(ruf):
        return None
    text = text.replace("♢", "").strip()
    if befehl.strip() == "GRID":
        m = re.match(r"^([A-R]{2}[0-9]{2}(?:[A-X]{2})?)\b", text.upper())
        if not m:
            return None
        lat, lon = aprs.locator_mitte(m.group(1))
        pos = aprs.position(lat, lon, f"#JS8 {m.group(1)}", symbol="/G")
        return f"{ruf}>{JS8_ZIEL},qAS,{eigen.upper()}:={pos[1:]}"
    if befehl.strip() == "CMD":
        # APRS-Nachricht: „:“ + Empfänger auf 9 Stellen + „:“ + Text
        m = re.match(r"^:([A-Z0-9\- ]{1,9})\s*:(.+)$", text, re.I)
        if not m or not m.group(2).strip():
            return None
        return f"{ruf}>{JS8_ZIEL},qAS,{eigen.upper()}:{aprs.nachricht(m.group(1).strip(), m.group(2).strip())}"
    return None


# --- Verbindung -----------------------------------------------------------------------------------------------------
def adresse(text: str) -> tuple[str, int]:
    t = text.strip() or STANDARD
    host, _, port = t.rpartition(":") if ":" in t else (t, "", "14580")
    return (host or t), int(port or 14580)


class AprsIs:
    """Hält die Verbindung im Hintergrund und gibt eingereihte Zeilen weiter. `zustand(text)` aus dem Faden."""

    def __init__(self, adresse_text: str, rufzeichen: str, zustand=lambda t: None, version: str = ""):
        self.host, self.port = adresse(adresse_text)
        self.rufzeichen = rufzeichen.upper()
        self._zustand = zustand
        self._version = version
        self._schlange: queue.Queue[str] = queue.Queue(maxsize=500)
        self._zuletzt: dict[str, float] = {}
        self._stop = threading.Event()
        self._sock: socket.socket | None = None
        self.gesendet = 0
        self._faden = threading.Thread(target=self._lauf, daemon=True, name="aprsis")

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

    def senden(self, zeile: str | None) -> bool:
        """Zeile einreihen (gleiche Zeile höchstens alle 30 s). False, wenn verworfen."""
        if not zeile:
            return False
        jetzt = time.monotonic()
        kern = zeile.split(",qA", 1)[0] + ":" + zeile.split(":", 1)[-1]
        if jetzt - self._zuletzt.get(kern, -1e9) < WIEDERHOLUNG_S:
            return False
        self._zuletzt = {k: t for k, t in self._zuletzt.items() if jetzt - t < WIEDERHOLUNG_S}
        self._zuletzt[kern] = jetzt
        try:
            self._schlange.put_nowait(zeile)
        except queue.Full:
            return False
        return True

    def _lauf(self) -> None:
        warte = 10.0
        while not self._stop.is_set():
            try:
                self._zustand(f"Verbinde mit {self.host}:{self.port} …")
                with _verbinden((self.host, self.port), timeout=20) as s:
                    self._sock = s
                    self._sitzung(s)
                warte = 10.0
            except OSError as exc:
                if self._stop.is_set():
                    break
                self._zustand(f"Getrennt ({exc}) – neuer Versuch in {warte:.0f} s")
            finally:
                self._sock = None
            if self._stop.wait(warte):
                break
            warte = min(120.0, warte * 2)
        self._zustand("Aus")

    def _sitzung(self, s: socket.socket) -> None:
        s.settimeout(1.0)
        anmeldung = f"user {self.rufzeichen} pass {passcode(self.rufzeichen)} vers HAM Operator Toolbox {self._version}\r\n"
        s.sendall(anmeldung.encode("ascii", "replace"))
        rest = b""
        zuletzt_rx = time.monotonic()
        while not self._stop.is_set():
            try:
                daten = s.recv(4096)
                if not daten:
                    raise OSError("Verbindung vom Server beendet")
                zuletzt_rx = time.monotonic()
                rest += daten
                *zeilen, rest = rest.split(b"\n")
                for z in zeilen:
                    t = z.decode("latin-1", "replace").strip()
                    if t.startswith("# logresp"):
                        geprueft = " verified" in t and "unverified" not in t
                        self._zustand(f"Verbunden mit {self.host} als {self.rufzeichen}"
                                      + ("" if geprueft else " – Passcode nicht anerkannt, nur lesend"))
            except socket.timeout:
                if time.monotonic() - zuletzt_rx > 180:
                    raise OSError("keine Lebenszeichen vom Server")
            while True:
                try:
                    zeile = self._schlange.get_nowait()
                except queue.Empty:
                    break
                s.sendall((zeile + "\r\n").encode("latin-1", "replace"))
                self.gesendet += 1
                log.info("APRS-IS: %s", zeile)
