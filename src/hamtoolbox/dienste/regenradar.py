"""Regenradar des Deutschen Wetterdienstes (DWD, Open Data über WMS) für die Rain-Scatter-Planung.

* Bild: Radarkomposit WN (Reflektivität, 1 km, alle 5 Minuten) mit Grenzen als durchsichtiges PNG (ohne Regen
  durchsichtig) für einen Kartenausschnitt in geographischen Koordinaten (EPSG:4326).
* Wert: Reflektivität in dBZ an einem Punkt (GetFeatureInfo).

Abdeckung: Deutschland und Grenzgebiete (Reichweite der deutschen Radare). Abgefragt wird nur der Kartenausschnitt
um die Stationen, keine weiteren Daten. Quelle: Deutscher Wetterdienst (maps.dwd.de).
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from dataclasses import dataclass

DIENST = "https://maps.dwd.de/geoserver/wms"
RADAR = "dwd:Radar_wn-product_1x1km_ger"
GRUND = ("dwd:Laender",)                         # über dem Radar: Landes- und Staatsgrenzen
KEIN_REGEN_DBZ = 5.0                             # darunter: kein Niederschlag (Radarrauschen, -64 = nichts)
ZEITLIMIT_S = 20.0
QUELLE = "Radar: Deutscher Wetterdienst"


@dataclass(frozen=True)
class Ausschnitt:
    lat_min: float
    lon_min: float
    lat_max: float
    lon_max: float

    @property
    def wms_bbox(self) -> str:
        """WMS 1.3.0 mit EPSG:4326: Achsenfolge Breite, Länge."""
        return f"{self.lat_min:.4f},{self.lon_min:.4f},{self.lat_max:.4f},{self.lon_max:.4f}"


def ausschnitt_um(punkte: list[tuple[float, float]], rand_grad: float = 1.0, min_lat: float = 3.0,
                  min_lon: float = 4.5) -> Ausschnitt:
    """Kartenausschnitt um die Punkte (lat, lon) mit Rand und Mindestgröße."""
    lats, lons = [p[0] for p in punkte], [p[1] for p in punkte]
    mlat, mlon = (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2
    hlat = max((max(lats) - min(lats)) / 2 + rand_grad, min_lat / 2)
    hlon = max((max(lons) - min(lons)) / 2 + rand_grad * 1.5, min_lon / 2)
    return Ausschnitt(max(-90.0, mlat - hlat), max(-180.0, mlon - hlon), min(90.0, mlat + hlat),
                      min(180.0, mlon + hlon))


def passend(a: Ausschnitt, breite: int, hoehe: int) -> Ausschnitt:
    """Ausschnitt auf das Seitenverhältnis der Karte erweitern (Länge mit cos(Breite) verkürzt)."""
    mlat, mlon = (a.lat_min + a.lat_max) / 2, (a.lon_min + a.lon_max) / 2
    k = math.cos(math.radians(mlat))
    hlat, hlon = (a.lat_max - a.lat_min) / 2, (a.lon_max - a.lon_min) / 2
    soll = breite / max(1, hoehe)                     # Breite : Höhe in Bildpunkten
    if hlon * k / hlat < soll:
        hlon = hlat * soll / k
    else:
        hlat = hlon * k / soll
    return Ausschnitt(mlat - hlat, mlon - hlon, mlat + hlat, mlon + hlon)


def karten_url(a: Ausschnitt, breite: int, hoehe: int) -> str:
    q = {"service": "WMS", "version": "1.3.0", "request": "GetMap", "layers": ",".join((RADAR,) + GRUND),
         "styles": "", "crs": "EPSG:4326", "bbox": a.wms_bbox, "width": str(breite), "height": str(hoehe),
         "format": "image/png", "transparent": "true"}
    return DIENST + "?" + urllib.parse.urlencode(q)


def wert_url(lat: float, lon: float) -> str:
    d = 0.01
    q = {"service": "WMS", "version": "1.3.0", "request": "GetFeatureInfo", "layers": RADAR,
         "query_layers": RADAR, "styles": "", "crs": "EPSG:4326",
         "bbox": f"{lat - d:.5f},{lon - d:.5f},{lat + d:.5f},{lon + d:.5f}", "width": "3", "height": "3",
         "i": "1", "j": "1", "info_format": "application/json"}
    return DIENST + "?" + urllib.parse.urlencode(q)


def _abruf(url: str) -> tuple[bytes, str]:
    anfrage = urllib.request.Request(url, headers={"User-Agent": "HAM Operator Toolbox"})
    with urllib.request.urlopen(anfrage, timeout=ZEITLIMIT_S) as antwort:   # noqa: S310 (feste https-Adresse)
        return antwort.read(), antwort.headers.get("Content-Type", "")


def _holen(url: str) -> bytes:
    try:
        daten, art = _abruf(url)
    except OSError:                              # der Dienst bricht gelegentlich die Verbindung ab: einmal neu
        daten, art = _abruf(url)
    if "xml" in art or daten[:5] == b"<?xml":
        raise OSError("DWD-Kartendienst meldet einen Fehler")
    return daten


def karte(a: Ausschnitt, breite: int = 900, hoehe: int = 700) -> bytes:
    """PNG des Radarbilds mit Grenzen (durchsichtig, wo kein Regen fällt)."""
    return _holen(karten_url(a, breite, hoehe))


def reflektivitaet(lat: float, lon: float) -> tuple[float | None, str]:
    """(dBZ oder None ohne Niederschlag/außerhalb, Zeitpunkt UTC als Text)."""
    daten = json.loads(_holen(wert_url(lat, lon)).decode("utf-8"))
    for f in daten.get("features", []):
        p = f.get("properties", {})
        wert = p.get("WN_ANALYSIS")
        zeit = str(p.get("TIME", ""))[11:16]
        if wert is None:
            return None, zeit
        return (float(wert) if float(wert) >= KEIN_REGEN_DBZ else None), zeit
    return None, ""
