"""APRS: Auswerten (Position unkomprimiert und komprimiert, Nachricht, Status) und Erzeugen (Position aus dem
Locator, Nachricht, Status). Was nicht erkannt wird (Mic-E, Objekte, Telemetrie …), bleibt als Rohtext stehen."""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Ziel („tocall“) für Software im Versuchsstadium (APZ…)
TOCALL = "APZHOT"


@dataclass
class Aprs:
    art: str                        # "Position", "Nachricht", "Status", "Bestätigung", "" (unbekannt)
    lat: float | None = None
    lon: float | None = None
    symbol: str = ""
    kommentar: str = ""
    an: str = ""                     # Nachricht: Empfänger
    text: str = ""
    nummer: str = ""                 # Nachricht: {nummer}

    def kurz(self) -> str:
        if self.art == "Position" and self.lat is not None:
            return f"Position {self.lat:.4f}, {self.lon:.4f}" + (f" – {self.kommentar}" if self.kommentar else "")
        if self.art == "Nachricht":
            return f"Nachricht an {self.an}: {self.text}" + (f" {{{self.nummer}}}" if self.nummer else "")
        if self.art == "Bestätigung":
            return f"Bestätigung an {self.an}: {self.text}"
        if self.art == "Status":
            return f"Status: {self.text}"
        return ""


_POS = re.compile(r"^(\d{2})(\d{2}\.\d{2})([NS])(.)(\d{3})(\d{2}\.\d{2})([EW])(.)(.*)$", re.S)


def _b91(s: str) -> int:
    v = 0
    for c in s:
        v = v * 91 + (ord(c) - 33)
    return v


def _position(rest: str) -> Aprs | None:
    m = _POS.match(rest)
    if m:
        lat = int(m[1]) + float(m[2]) / 60
        lon = int(m[5]) + float(m[6]) / 60
        return Aprs("Position", -lat if m[3] == "S" else lat, -lon if m[7] == "W" else lon, m[4] + m[8],
                    m[9].strip())
    if len(rest) >= 13 and rest[0] in "/\\" or (len(rest) >= 13 and rest[0].isalpha()):
        try:                                               # komprimiert: Tabelle, 4 Zeichen lat, 4 lon, Symbol
            lat = 90 - _b91(rest[1:5]) / 380926
            lon = -180 + _b91(rest[5:9]) / 190463
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return Aprs("Position", lat, lon, rest[0] + rest[9], rest[13:].strip())
        except (IndexError, ValueError):
            return None
    return None


def auswerten(info: bytes) -> Aprs:
    t = info.decode("latin-1").rstrip("\r\n")
    if not t:
        return Aprs("")
    kennung, rest = t[0], t[1:]
    if kennung in "!=":
        return _position(rest) or Aprs("")
    if kennung in "/@" and len(rest) > 7:                  # mit Zeitstempel (7 Zeichen)
        return _position(rest[7:]) or Aprs("")
    if kennung == ":" and len(rest) >= 10 and rest[9] == ":":
        an, inhalt = rest[:9].strip(), rest[10:]
        if inhalt.startswith(("ack", "rej")) and len(inhalt) <= 8:
            return Aprs("Bestätigung", an=an, text=inhalt)
        text, _, nr = inhalt.partition("{")
        return Aprs("Nachricht", an=an, text=text, nummer=nr.rstrip("}"))
    if kennung == ">":
        return Aprs("Status", text=rest)
    return Aprs("")


def locator_mitte(locator: str) -> tuple[float, float]:
    """Mitte eines Maidenhead-Locators (4 oder 6 Zeichen) → (Breite, Länge)."""
    loc = locator.strip().upper()
    if len(loc) < 4:
        raise ValueError("Locator zu kurz")
    lon = (ord(loc[0]) - 65) * 20 - 180 + int(loc[2]) * 2
    lat = (ord(loc[1]) - 65) * 10 - 90 + int(loc[3])
    if len(loc) >= 6:
        lon += (ord(loc[4]) - 65) * 5 / 60 + 2.5 / 60
        lat += (ord(loc[5]) - 65) * 2.5 / 60 + 1.25 / 60
    else:
        lon += 1.0
        lat += 0.5
    return lat, lon


def locator_aus(lat: float, lon: float) -> str:
    lon += 180
    lat += 90
    a = chr(65 + int(lon // 20)) + chr(65 + int(lat // 10))
    b = str(int(lon % 20 // 2)) + str(int(lat % 10))
    c = chr(97 + int(lon % 2 * 12)) + chr(97 + int(lat % 1 * 24))
    return a + b + c


def position(lat: float, lon: float, kommentar: str = "", symbol: str = "/-") -> str:
    """Unkomprimierte Position ohne Zeitstempel ('!'), Symbol z. B. '/-' (Haus)."""
    ns, ew = ("N" if lat >= 0 else "S"), ("E" if lon >= 0 else "W")
    lat, lon = abs(lat), abs(lon)
    la = f"{int(lat):02d}{(lat % 1) * 60:05.2f}{ns}"
    lo = f"{int(lon):03d}{(lon % 1) * 60:05.2f}{ew}"
    return f"!{la}{symbol[0]}{lo}{symbol[1]}{kommentar}"


def nachricht(an: str, text: str, nummer: str = "") -> str:
    return f":{an.upper():<9}:{text[:67]}" + (f"{{{nummer}" if nummer else "")


def status(text: str) -> str:
    return ">" + text[:62]
