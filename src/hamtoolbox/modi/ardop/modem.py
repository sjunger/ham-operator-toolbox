"""Verbindung zum ARDOP-Modem `hamtoolbox-ardop` (Satzformat: native/ardop/hamtoolbox_ardop.c). Ton in beide
Richtungen int16 bei 12 kHz. Ein Lesefaden ruft `ziel(art, inhalt)`:

* "befehl" (str) – Antworten und Meldungen wie an der Befehlsschnittstelle von ardopcf (CONNECTED, NEWSTATE, …)
* "daten" ((kennung, bytes)) – Empfangsdaten mit Kennung ARQ, FEC, ERR oder IDF
* "senden" (np.ndarray int16) – eine ganze Aussendung; danach `sendung_fertig()` aufrufen
* "rx" ((gut, name)) – empfangener Rahmen; "tx" (str) – gesendeter Rahmen; "ende" (None) – Modem beendet"""

from __future__ import annotations

import logging
import os
import struct
import subprocess
import threading

import numpy as np

from hamtoolbox import nativ

log = logging.getLogger(__name__)
RATE = 12_000
PROGRAMM = "hamtoolbox-ardop"
BANDBREITEN = (200, 500, 1000, 2000)
#: FEC-Betriebsarten nach Robustheit (ardopcf HostInterface, FECMODE)
FEC_MODI = ("4FSK.200.50S", "4FSK.500.100S", "4FSK.500.100", "4PSK.200.100", "4PSK.500.100", "4PSK.1000.100",
            "4PSK.2000.100")


def verfuegbar() -> tuple[bool, str]:
    p = nativ.programm(PROGRAMM)
    if p.is_file() and os.access(p, os.X_OK):
        return True, ""
    return False, "ARDOP modem missing (native/bauen.sh)"


class Modem:
    def __init__(self, ziel):
        self.ziel = ziel
        self._p = subprocess.Popen([str(nativ.programm(PROGRAMM))], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, creationflags=nativ.OHNE_FENSTER)
        self._lock = threading.Lock()
        self._sync = threading.Event()
        self._zu = False
        self._faden = threading.Thread(target=self._lesen, daemon=True, name="ardop-modem")
        self._faden.start()

    # --- zum Modem ---
    def _satz(self, art: bytes, inhalt: bytes = b"") -> None:
        if self._zu:
            return
        try:
            with self._lock:
                self._p.stdin.write(art + struct.pack("<I", len(inhalt)) + inhalt)
                self._p.stdin.flush()
        except (OSError, ValueError):
            pass                                    # Ende meldet der Lesefaden

    def befehl(self, text: str) -> None:
        self._satz(b"C", text.encode("ascii", "replace"))

    def daten(self, inhalt: bytes) -> None:
        for i in range(0, len(inhalt), 4096):
            self._satz(b"D", inhalt[i:i + 4096])

    def ton(self, pcm: np.ndarray) -> None:
        self._satz(b"A", np.asarray(pcm, "<i2").tobytes())

    def sendung_fertig(self) -> None:
        self._satz(b"E")

    def abgleich(self, zeit_s: float = 20.0) -> bool:
        """Warten, bis alles bisher Geschickte verarbeitet ist (für Tests)."""
        self._sync.clear()
        self._satz(b"S")
        return self._sync.wait(zeit_s)

    # --- vom Modem ---
    def _genau(self, n: int) -> bytes | None:
        d = self._p.stdout.read(n)
        return d if d is not None and len(d) == n else None

    def _lesen(self) -> None:
        while True:
            try:
                kopf = self._genau(5)
                inhalt = self._genau(struct.unpack("<I", kopf[1:])[0]) if kopf else None
            except (OSError, ValueError):
                inhalt = None
            if inhalt is None:
                break
            art = kopf[:1]
            try:
                if art == b"S":
                    self._sync.set()
                elif art == b"C":
                    self.ziel("befehl", inhalt.decode("latin-1"))
                elif art == b"D":
                    self.ziel("daten", (inhalt[:3].decode("latin-1"), inhalt[3:]))
                elif art == b"T":
                    self.ziel("senden", np.frombuffer(inhalt, "<i2").copy())
                elif art == b"R":
                    self.ziel("rx", (inhalt[:1] == b"1", inhalt[1:].decode("latin-1")))
                elif art == b"X":
                    self.ziel("tx", inhalt.decode("latin-1"))
            except Exception:                       # noqa: BLE001 – der Lesefaden muss weiterlaufen
                log.exception("ARDOP: message could not be processed")
        if not self._zu:
            log.warning("ARDOP modem ended unexpectedly (%s)", self._p.poll())
            self.ziel("ende", None)

    def beenden(self) -> None:
        if self._zu:
            return
        self._zu = True
        try:
            self._p.stdin.close()
        except OSError:
            pass
        try:
            self._p.wait(2)
        except subprocess.TimeoutExpired:
            self._p.kill()
            self._p.wait(2)
        if threading.current_thread() is not self._faden:
            self._faden.join(2)
        self._p.stdout.close()
