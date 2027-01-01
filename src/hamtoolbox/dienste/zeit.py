"""Zeit: Prüfung der Rechneruhr per SNTP (RFC 4330) und Zeitraster der Betriebsarten.

FT8/FT4 brauchen eine Uhr auf besser als ±0,5 s; ab 0,2 s wird gewarnt, ab 1 s gilt sie als falsch.
SNTP-Teil nach SatSDR (nur Standardbibliothek).
"""

from __future__ import annotations

import socket
import struct
import time
from dataclasses import dataclass

NTP_PORT = 123
NTP_EPOCHE = 2_208_988_800  # Sekunden 1900 → 1970
STANDARD_SERVER = "pool.ntp.org"
WARNUNG_S = 0.2
FEHLER_S = 1.0


@dataclass(frozen=True)
class Zeitpruefung:
    server: str
    abweichung_s: float | None  # positiv = Rechneruhr geht nach
    laufzeit_s: float | None
    fehler: str = ""

    @property
    def zustand(self) -> str:
        """"ok", "warnung", "falsch" oder "unbekannt"."""
        if self.abweichung_s is None:
            return "unbekannt"
        a = abs(self.abweichung_s)
        return "ok" if a < WARNUNG_S else "warnung" if a < FEHLER_S else "falsch"


def _zu_ntp(t: float) -> bytes:
    return struct.pack("!II", int(t) + NTP_EPOCHE, int((t % 1.0) * 2**32))


def _aus_ntp(d: bytes) -> float:
    s, f = struct.unpack("!II", d)
    return s - NTP_EPOCHE + f / 2**32


def anfrage(t_send: float) -> bytes:
    return bytes([0x23]) + bytes(39) + _zu_ntp(t_send)


def auswerten(paket: bytes, t1: float, t4: float) -> tuple[float, float]:
    """(Abweichung, Laufzeit); t1/t4 = lokale Sende-/Empfangszeit."""
    if len(paket) < 48:
        raise ValueError("NTP reply too short")
    modus, stratum = paket[0] & 0x7, paket[1]
    if modus not in (4, 5) or stratum == 0 or stratum > 15:
        raise ValueError(f"Invalid NTP reply (mode {modus}, stratum {stratum})")
    t2, t3 = _aus_ntp(paket[32:40]), _aus_ntp(paket[40:48])
    return ((t2 - t1) + (t3 - t4)) / 2.0, (t4 - t1) - (t3 - t2)


def pruefe(server: str = STANDARD_SERVER, timeout: float = 3.0) -> Zeitpruefung:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            t1 = time.time()
            s.sendto(anfrage(t1), (server, NTP_PORT))
            paket, _ = s.recvfrom(512)
            t4 = time.time()
        a, l = auswerten(paket, t1, t4)
        return Zeitpruefung(server, a, l)
    except (OSError, ValueError) as exc:
        return Zeitpruefung(server, None, None, str(exc) or type(exc).__name__)


# --- Zeitraster -----------------------------------------------------------------------------------

PERIODE_S = {"FT8": 15.0, "FT4": 7.5, "FT2": 3.75, "LQ8": 15.0}


@dataclass(frozen=True)
class Slot:
    periode_s: float
    beginn: float     # Unix-Zeit des Slotbeginns
    nummer: int       # fortlaufend seit 1970
    sekunde: float    # vergangene Zeit im Slot

    @property
    def gerade(self) -> bool:
        """WSJT-X-Konvention: „even“ = erste Periode der Minute (bei FT8 Sekunde 0 und 30)."""
        return self.nummer % 2 == 0

    @property
    def rest_s(self) -> float:
        return self.periode_s - self.sekunde


def slot(t: float, periode_s: float) -> Slot:
    nummer = int(t // periode_s)
    beginn = nummer * periode_s
    return Slot(periode_s, beginn, nummer, t - beginn)
