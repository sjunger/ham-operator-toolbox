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
QUELLE = "Radar: Deutscher Wetterdienst (German Weather Service)"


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


def karten_url(a: Ausschnitt, breite: int, hoehe: int, nur_grenzen: bool = False) -> str:
    q = {"service": "WMS", "version": "1.3.0", "request": "GetMap",
         "layers": ",".join(GRUND if nur_grenzen else (RADAR,) + GRUND),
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
    anfrage = urllib.request.Request(url, headers={"User-Agent": "HAM-Operator-Toolbox"})
    with urllib.request.urlopen(anfrage, timeout=ZEITLIMIT_S) as antwort:   # noqa: S310 (feste https-Adresse)
        return antwort.read(), antwort.headers.get("Content-Type", "")


def _holen(url: str) -> bytes:
    try:
        daten, art = _abruf(url)
    except OSError:                              # der Dienst bricht gelegentlich die Verbindung ab: einmal neu
        daten, art = _abruf(url)
    if "xml" in art or daten[:5] == b"<?xml":
        raise OSError("DWD map service reports an error")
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


# --- RainViewer (weltweit, Kacheln bis Zoomstufe 7, ohne dBZ-Werte) ------------------------------------------------
RAINVIEWER_INDEX = "https://api.rainviewer.com/public/weather-maps.json"
RAINVIEWER_QUELLE = "Radar: RainViewer (rainviewer.com)"
RAINVIEWER_ZOOM_MAX = 7

#: grob die Reichweite der deutschen Radare (DWD-Komposit); außerhalb: RainViewer
DWD_GEBIET = Ausschnitt(47.2, 5.6, 55.2, 15.2)


def im_dwd_gebiet(punkte: list[tuple[float, float]]) -> bool:
    g = DWD_GEBIET
    return all(g.lat_min <= p[0] <= g.lat_max and g.lon_min <= p[1] <= g.lon_max for p in punkte)


def _kachel(lat: float, lon: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    lat = max(-85.0, min(85.0, lat))
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def kachel_rand(x: int, y: int, z: int) -> Ausschnitt:
    n = 2 ** z
    def breite(yy):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))
    return Ausschnitt(breite(y + 1), x / n * 360.0 - 180.0, breite(y), (x + 1) / n * 360.0 - 180.0)


def kacheln_fuer(a: Ausschnitt, hoechstens: int = 16) -> tuple[int, list[tuple[int, int]]]:
    """Zoomstufe (≤ 7) und Kacheln, die den Ausschnitt abdecken (höchstens `hoechstens`)."""
    for z in range(RAINVIEWER_ZOOM_MAX, 1, -1):
        x0, y0 = _kachel(a.lat_max, a.lon_min, z)
        x1, y1 = _kachel(a.lat_min, a.lon_max, z)
        liste = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
        if len(liste) <= hoechstens:
            return z, liste
    return 2, [(0, 0)]


def grenzen(a: Ausschnitt, breite: int = 900, hoehe: int = 700) -> bytes:
    """Nur die Grenzlinien (DWD-Kartendienst, Europa) als durchsichtiges PNG."""
    return _holen(karten_url(a, breite, hoehe, nur_grenzen=True))


def rainviewer(a: Ausschnitt) -> tuple[list[tuple[Ausschnitt, bytes]], str]:
    """Radarkacheln (Rand, PNG) für den Ausschnitt und Zeitpunkt UTC als Text."""
    index = json.loads(_holen(RAINVIEWER_INDEX).decode("utf-8"))
    letzte = index["radar"]["past"][-1]
    z, liste = kacheln_fuer(a)
    aus = []
    for x, y in liste:
        url = f"{index['host']}{letzte['path']}/256/{z}/{x}/{y}/2/1_0.png"     # Farben „Universal Blue“, geglättet
        aus.append((kachel_rand(x, y, z), _holen(url)))
    import time as _t
    return aus, _t.strftime("%H:%M", _t.gmtime(int(letzte["time"])))
