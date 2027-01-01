"""Ausbreitungskarten: Tropo, MUF und Aurora als Raster (Breite × Länge) für die Kartenansicht.

* Tropo: Brechwertgradient der unteren Luftschichten aus Wettermodelldaten von Open-Meteo (CC BY 4.0, kostenlos für
  nichtkommerzielle Programme; Link „Weather data by Open-Meteo.com“ neben der Karte ist Pflicht).
  N = 77,6·p/T + 3,73·10⁵·e/T² (p, e in hPa, T in K); gesucht ist der stärkste Abfall −dN/dh zwischen zwei Schichten.
  Normal sind rund 40 N/km, ab 79 Überreichweite, ab 157 Wellenleiter (Duct). Das Modell hat nur grobe Schichten und
  glättet dünne Inversionen – die Karte zeigt Gebiete mit guten Aussichten, keine Zusage.
* MUF: aus NmF2 und hmF2 des Modells GloTEC (NOAA SWPC, gemeinfrei, alle 10 Minuten) selbst gerechnet:
  foF2 = √(NmF2 / 1,24·10¹⁰) MHz, M(3000) = 1490 / (hmF2 + 176) (Shimazaki), MUF = foF2 · M(3000).
  Der Wert gilt für einen 3000-km-Sprung, dessen MITTE am abgelesenen Ort liegt.
* Aurora: Modell OVATION (NOAA SWPC, gemeinfrei), Werte 0 … 100, dazu der planetare Kp-Index.

Karten von KC2G und Ionosondendaten von GIRO werden bewusst nicht benutzt (keine Erlaubnis bzw. nur für Nutzer mit
GIRO-Konto, Stand 01.01.2027).
"""

from __future__ import annotations

import calendar
import json
import math
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

import numpy as np

ZEITLIMIT_S = 30.0
SWPC = "https://services.swpc.noaa.gov"
AURORA_URL = SWPC + "/json/ovation_aurora_latest.json"
KP_URL = SWPC + "/products/noaa-planetary-k-index.json"
GLOTEC_LISTE_URL = SWPC + "/products/glotec/geojson_2d_urt.json"
GLOTEC_PFAD = "/products/glotec/geojson_2d_urt/"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

#: Druckflächen (hPa) für den Brechwertgradienten: Boden bis rund 1500 m
FLAECHEN = (1000, 975, 950, 925, 900, 850)
#: Raster der Tropokarte: Schritte und halbe Ausdehnung in Grad. 13 × 13 Orte mit 21 Werten zählen bei Open-Meteo
#: höchstens als rund 360 Abfragen (frei: 600 je Minute, 10 000 je Tag) – deshalb höchstens alle 3 Stunden laden.
TROPO_SCHRITT = (1.0, 1.5)
TROPO_HALB = 6
#: dünnere Schichten (Bodennebel im Modell) ergeben nur Ausreißer
MIN_SCHICHT_M = 80.0
STUNDEN = 25
#: so lange gelten die Daten, bevor die sichtbare Karte neu lädt (s)
GUELTIG_S = {"tropo": 3 * 3600.0, "muf": 15 * 60.0, "aurora": 10 * 60.0}


@dataclass
class Raster:
    """Werte[Zeit, Breite, Länge]; Breiten und Längen aufsteigend, NaN = kein Wert."""
    art: str
    breiten: np.ndarray
    laengen: np.ndarray
    werte: np.ndarray
    zeiten: list[float]
    zusatz: dict = field(default_factory=dict)

    def index(self, t: float) -> int:
        """Zeitschritt, der t am nächsten liegt."""
        return int(np.argmin([abs(z - t) for z in self.zeiten]))

    def wert(self, lat: float, lon: float, i: int = 0) -> float | None:
        """Wert am Ort (nächster Rasterpunkt), None außerhalb oder ohne Daten."""
        b, l = self.breiten, self.laengen
        db, dl = abs(b[1] - b[0]) / 2 + 1e-6, abs(l[1] - l[0]) / 2 + 1e-6
        mitte = (l[0] + l[-1]) / 2
        lon = mitte + (lon - mitte + 180.0) % 360.0 - 180.0
        y, x = int(np.argmin(np.abs(b - lat))), int(np.argmin(np.abs(l - lon)))
        if abs(b[y] - lat) > db or abs(l[x] - lon) > dl:
            return None
        w = float(self.werte[i, y, x])
        return None if math.isnan(w) else w


#: nach einem Fehler so lange warten (NOAA bittet um mindestens 1 Minute zwischen Wiederholungen)
NACH_FEHLER_S = {"tropo": 300.0, "muf": 60.0, "aurora": 60.0}


def _holen(url: str) -> bytes:
    anfrage = urllib.request.Request(url, headers={"User-Agent": "HAM-Operator-Toolbox"})
    with urllib.request.urlopen(anfrage, timeout=ZEITLIMIT_S) as antwort:   # noqa: S310 (feste https-Adressen)
        return antwort.read()


def _json(url: str):
    return json.loads(_holen(url).decode("utf-8"))


def _unix(text: str) -> float:
    return float(calendar.timegm(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")))


# --- Aurora --------------------------------------------------------------------------------------------------------
def aurora_raster(daten: dict) -> Raster:
    a = np.asarray(daten["coordinates"], float)
    lon = (a[:, 0] + 180.0) % 360.0 - 180.0
    breiten, laengen = np.unique(a[:, 1]), np.unique(lon)
    w = np.full((1, len(breiten), len(laengen)), np.nan)
    w[0, np.searchsorted(breiten, a[:, 1]), np.searchsorted(laengen, lon)] = a[:, 2]
    return Raster("aurora", breiten, laengen, w, [_unix(daten["Forecast Time"])])


def kp_letzter(daten: list) -> tuple[float, float] | None:
    """(Kp, Beginn des 3-Stunden-Abschnitts als Unix-Zeit) oder None."""
    for z in reversed(daten):
        try:
            return float(z["Kp"]), _unix(z["time_tag"])
        except (KeyError, TypeError, ValueError):
            continue
    return None


def aurora() -> Raster:
    r = aurora_raster(_json(AURORA_URL))
    try:
        r.zusatz["kp"] = kp_letzter(_json(KP_URL))
    except (OSError, ValueError):                        # die Karte geht auch ohne Kp
        r.zusatz["kp"] = None
    return r


# --- MUF -----------------------------------------------------------------------------------------------------------
def muf3000(nmf2: np.ndarray, hmf2: np.ndarray) -> np.ndarray:
    """MUF für 3000 km in MHz aus Elektronendichte (1/m³) und Höhe (km) des F2-Maximums."""
    return np.sqrt(np.maximum(nmf2, 0.0) / 1.24e10) * 1490.0 / (hmf2 + 176.0)


def muf_raster(daten: dict) -> Raster:
    zeilen = []
    for f in daten["features"]:
        p, (lon, lat) = f["properties"], f["geometry"]["coordinates"][:2]
        if p.get("NmF2") is not None and p.get("hmF2") is not None:
            zeilen.append((lat, lon, p["NmF2"], p["hmF2"]))
    a = np.asarray(zeilen, float)
    breiten, laengen = np.unique(a[:, 0]), np.unique(a[:, 1])
    w = np.full((1, len(breiten), len(laengen)), np.nan)
    w[0, np.searchsorted(breiten, a[:, 0]), np.searchsorted(laengen, a[:, 1])] = muf3000(a[:, 2], a[:, 3])
    return Raster("muf", breiten, laengen, w, [_unix(daten["time_tag"])])


def muf() -> Raster:
    liste = _json(GLOTEC_LISTE_URL)
    if not liste:                                        # kommt vor, während NOAA die Liste neu schreibt (01.01.2027)
        raise OSError("NOAA is just updating the data – the program tries again in a minute")
    pfad = str(liste[-1]["url"])
    if not pfad.startswith(GLOTEC_PFAD):
        raise ValueError("Unexpected address in the GloTEC list")
    return muf_raster(_json(SWPC + pfad))


#: höchstes Band, das die MUF noch trägt: (ab MHz, Band)
MUF_BAENDER = ((1.8, "160 m"), (3.5, "80 m"), (5.35, "60 m"), (7.0, "40 m"), (10.1, "30 m"), (14.0, "20 m"),
               (18.07, "17 m"), (21.0, "15 m"), (24.9, "12 m"), (28.0, "10 m"), (50.0, "6 m"))


def hoechstes_band(mhz: float) -> str | None:
    return next((n for f, n in reversed(MUF_BAENDER) if mhz >= f), None)


# --- Tropo ---------------------------------------------------------------------------------------------------------
def brechwert(t_c, rf, p_hpa):
    """Brechwert N aus Temperatur (°C), relativer Feuchte (%) und Luftdruck (hPa)."""
    t_c, rf, p_hpa = np.asarray(t_c, float), np.asarray(rf, float), np.asarray(p_hpa, float)
    t = t_c + 273.15
    e = rf / 100.0 * 6.112 * np.exp(17.67 * t_c / (t_c + 243.5))          # Dampfdruck (Bolton)
    return 77.6 * p_hpa / t + 3.73e5 * e / t ** 2


def _reihe(stunden: dict, name: str) -> np.ndarray:
    return np.asarray([np.nan if x is None else x for x in stunden[name]], float)


def gradient_ort(ort: dict) -> np.ndarray:
    """Stärkster Brechwertabfall −dN/dh (N/km) je Stunde für einen Ort; NaN, wenn keine Schicht über Grund liegt."""
    s, grund = ort["hourly"], float(ort["elevation"])
    n_alt = brechwert(_reihe(s, "temperature_2m"), _reihe(s, "relative_humidity_2m"), _reihe(s, "surface_pressure"))
    h_alt = np.full(len(n_alt), grund + 2.0)
    bester = np.full(len(n_alt), np.nan)
    for p in FLAECHEN:
        h = _reihe(s, f"geopotential_height_{p}hPa")
        n = brechwert(_reihe(s, f"temperature_{p}hPa"), _reihe(s, f"relative_humidity_{p}hPa"), p)
        gut = (h - h_alt >= MIN_SCHICHT_M) & np.isfinite(n) & np.isfinite(n_alt)
        with np.errstate(invalid="ignore", divide="ignore"):
            g = np.where(gut, (n_alt - n) / (h - h_alt) * 1000.0, np.nan)
        bester = np.fmax(bester, g)
        h_alt, n_alt = np.where(gut, h, h_alt), np.where(gut, n, n_alt)
    return bester


def tropo_orte(lat: float, lon: float) -> tuple[np.ndarray, np.ndarray]:
    """Breiten und Längen des Rasters um den auf ganze Grad gerundeten Standort (der genaue Ort geht nicht hinaus)."""
    mitte_b = max(-83.0, min(83.0, float(round(lat))))
    i = np.arange(-TROPO_HALB, TROPO_HALB + 1)
    return mitte_b + i * TROPO_SCHRITT[0], float(round(lon)) + i * TROPO_SCHRITT[1]


def tropo_url(breiten: np.ndarray, laengen: np.ndarray) -> str:
    groessen = ["temperature_2m", "relative_humidity_2m", "surface_pressure"]
    for p in FLAECHEN:
        groessen += [f"temperature_{p}hPa", f"relative_humidity_{p}hPa", f"geopotential_height_{p}hPa"]
    orte = [(b, (x + 180.0) % 360.0 - 180.0) for b in breiten for x in laengen]
    q = {"latitude": ",".join(f"{b:g}" for b, _ in orte), "longitude": ",".join(f"{x:g}" for _, x in orte),
         "hourly": ",".join(groessen), "forecast_hours": str(STUNDEN), "timeformat": "unixtime"}
    return OPEN_METEO_URL + "?" + urllib.parse.urlencode(q, safe=",")


def tropo_raster(daten: list, breiten: np.ndarray, laengen: np.ndarray) -> Raster:
    if len(daten) != len(breiten) * len(laengen):
        raise ValueError("Open-Meteo: incomplete answer")
    w = np.array([gradient_ort(o) for o in daten])                          # Ort × Stunde
    w = w.T.reshape(-1, len(breiten), len(laengen))
    return Raster("tropo", breiten, laengen, w, [float(t) for t in daten[0]["hourly"]["time"]])


def tropo(lat: float, lon: float) -> Raster:
    b, x = tropo_orte(lat, lon)
    return tropo_raster(_json(tropo_url(b, x)), b, x)


#: Stufen −dN/dh (N/km): (ab, Bezeichnung)
TROPO_STUFEN = ((0.0, "normal"), (60.0, "slightly raised"), (79.0, "enhanced"), (120.0, "strong"), (157.0, "ducting"))


def tropo_stufe(g: float) -> str:
    return next((n for ab, n in reversed(TROPO_STUFEN) if g >= ab), "normal")


def kp_hinweis(kp: float) -> str:
    """Grobe Faustregel für Funk über Aurora in mittleren Breiten."""
    if kp >= 7:
        return "aurora contacts possible far south – try 2 m, 4 m and 6 m towards the aurora"
    if kp >= 5:
        return "aurora contacts possible – try 6 m, 4 m and 2 m towards the aurora"
    return "aurora contacts only likely at high latitudes"


def karte_fuer(f_hz: float) -> str:
    """Passende Karte zum Band: Kurzwelle MUF, 6 m und 4 m Aurora, ab 2 m Tropo."""
    return "muf" if f_hz < 30e6 else "aurora" if f_hz < 100e6 else "tropo"
