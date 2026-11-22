"""Standortangaben: Maidenhead-Locator, Dezimalkoordinaten und Stadtnamen."""

from __future__ import annotations

import re
from dataclasses import dataclass

_LOCATOR_RE = re.compile(r"^[A-R]{2}(?:[0-9]{2}(?:[A-X]{2}(?:[0-9]{2})?)?)?$", re.IGNORECASE)


@dataclass(frozen=True)
class Location:
    name: str
    latitude: float  # Grad, Nord positiv
    longitude: float  # Grad, Ost positiv
    altitude_m: float = 0.0

    @property
    def locator(self) -> str:
        return latlon_to_maidenhead(self.latitude, self.longitude)


def is_maidenhead(text: str) -> bool:
    return bool(_LOCATOR_RE.match(text.strip()))


def maidenhead_to_latlon(locator: str) -> tuple[float, float]:
    """Mittelpunkt des Locator-Feldes (2, 4, 6 oder 8 Stellen) als (lat, lon)."""
    loc = locator.strip()
    if not is_maidenhead(loc):
        raise ValueError(f"Ungültiger Maidenhead-Locator: {locator!r}")
    loc = loc[:2].upper() + loc[2:4] + loc[4:6].lower() + loc[6:8]

    lon = (ord(loc[0]) - ord("A")) * 20.0 - 180.0
    lat = (ord(loc[1]) - ord("A")) * 10.0 - 90.0
    lon_size, lat_size = 20.0, 10.0
    if len(loc) >= 4:
        lon += int(loc[2]) * 2.0
        lat += int(loc[3]) * 1.0
        lon_size, lat_size = 2.0, 1.0
    if len(loc) >= 6:
        lon += (ord(loc[4]) - ord("a")) * (5.0 / 60.0)
        lat += (ord(loc[5]) - ord("a")) * (2.5 / 60.0)
        lon_size, lat_size = 5.0 / 60.0, 2.5 / 60.0
    if len(loc) == 8:
        lon += int(loc[6]) * (0.5 / 60.0)
        lat += int(loc[7]) * (0.25 / 60.0)
        lon_size, lat_size = 0.5 / 60.0, 0.25 / 60.0
    return lat + lat_size / 2.0, lon + lon_size / 2.0


def latlon_to_maidenhead(lat: float, lon: float, precision: int = 6) -> str:
    """Wandelt Koordinaten in einen Locator mit 4, 6 oder 8 Stellen."""
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise ValueError("Koordinaten außerhalb des gültigen Bereichs")
    # Rand bei +90/+180 in das letzte Feld legen
    lon_r = min(lon + 180.0, 359.999999)
    lat_r = min(lat + 90.0, 179.999999)
    out = chr(ord("A") + int(lon_r // 20)) + chr(ord("A") + int(lat_r // 10))
    lon_r %= 20
    lat_r %= 10
    if precision >= 4:
        out += f"{int(lon_r // 2)}{int(lat_r // 1)}"
        lon_r %= 2
        lat_r %= 1
    if precision >= 6:
        out += chr(ord("a") + int(lon_r * 60 // 5)) + chr(ord("a") + int(lat_r * 60 // 2.5))
        lon_r %= 5 / 60
        lat_r %= 2.5 / 60
    if precision >= 8:
        out += f"{int(lon_r * 60 // 0.5)}{int(lat_r * 60 // 0.25)}"
    return out


_COORD_PART = r"([+-]?\d+(?:[.,]\d+)?)\s*°?\s*([NSEOW])?"
_COORD_RE = re.compile(rf"^\s*{_COORD_PART}\s*[,;\s]\s*{_COORD_PART}\s*$", re.IGNORECASE)


def parse_coordinates(text: str) -> tuple[float, float] | None:
    """Erkennt ``51.22, 6.79`` oder ``51.22N 6.79E`` (auch O für Ost). Sonst None."""
    m = _COORD_RE.match(text)
    if not m:
        return None
    values = []
    for num, hemi in ((m.group(1), m.group(2)), (m.group(3), m.group(4))):
        v = float(num.replace(",", "."))
        if hemi and hemi.upper() in "SW":
            v = -abs(v)
        values.append((v, hemi.upper() if hemi else None))
    (a, ha), (b, hb) = values
    # Reihenfolge über Himmelsrichtungen erkennen (z. B. "6.79E 51.22N")
    if ha in ("E", "O", "W") and hb in ("N", "S"):
        a, b = b, a
    lat, lon = a, b
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise ValueError("Koordinaten außerhalb des gültigen Bereichs")
    return lat, lon


def parse_location(text: str, altitude_m: float = 0.0) -> Location:
    """Interpretiert eine freie Eingabe als Locator, Koordinaten oder Stadtname."""
    from hamtoolbox.dienste.staedte import find_city

    text = text.strip()
    if not text:
        raise ValueError("Leere Standortangabe")
    if is_maidenhead(text) and len(text) >= 4:
        lat, lon = maidenhead_to_latlon(text)
        return Location(text[:2].upper() + text[2:4] + text[4:].lower(), lat, lon, altitude_m)
    coords = parse_coordinates(text)
    if coords:
        return Location(f"{coords[0]:.4f}, {coords[1]:.4f}", coords[0], coords[1], altitude_m)
    city = find_city(text)
    if city:
        return Location(city.display_name, city.latitude, city.longitude, altitude_m)
    raise ValueError(f"Standort nicht erkannt: {text!r}")


ERDRADIUS_KM = 6371.0


def entfernung_richtung(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Großkreisentfernung in km und Anfangsrichtung (Azimut, Grad von Nord) von Punkt 1 zu Punkt 2."""
    import math

    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    km = 2 * ERDRADIUS_KM * math.asin(min(1.0, math.sqrt(a)))
    az = math.degrees(math.atan2(math.sin(dl) * math.cos(p2),
                                 math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)))
    return km, az % 360.0
