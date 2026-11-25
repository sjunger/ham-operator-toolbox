"""Airplane Scatter (Reflexion an Flugzeugen, 2 m bis 13 cm, Schwerpunkt 23 cm): Flugzeugpositionen aus ADS-B,
Sichtbarkeit von beiden Stationen, Abstand zum Großkreis der Strecke, bistatischer Doppler und Vorhersage der
nächsten Durchgänge – nach der Idee von AirScout (DL2ALF).

Quellen: die freie Netzquelle adsb.lol (`/v2/point/<lat>/<lon>/<radius nm>`, ohne Schlüssel) und wahlweise ein
eigener Empfänger über dump1090/readsb im SBS-Format (TCP-Port 30003).

Modell: Kugelerde mit 4/3-Radius (troposphärische Brechung) für Sichtbarkeit und Höhenwinkel; Fortschreibung
der Flugzeuge mit Kurs und Geschwindigkeit auf dem Großkreis. Ein Durchgang ist die Zeit, in der das Flugzeug
von beiden Stationen über dem Mindesthöhenwinkel steht und höchstens `max_quer_km` vom Pfad entfernt ist.
Die Güte (0 … 1) wächst, je näher das Flugzeug dem Pfad und dem Mittelpunkt kommt, je größer es ist und je
höher es fliegt – eine Rangfolge, keine Pegelvorhersage.
"""

from __future__ import annotations

import json
import logging
import math
import socket
import threading
import time
import urllib.request
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

R_ERDE = 6_371_000.0
K_BRECHUNG = 4 / 3
FUSS = 0.3048
KNOTEN = 0.514444
NETZ = "https://api.adsb.lol/v2/point/{lat:.2f}/{lon:.2f}/{radius:.0f}"
#: Größe nach ADS-B-Kategorie (A1 leicht … A5 schwer, A3 groß, A4 Hochleistung/Wirbelschleppe B757)
GROESSE = {"A1": 0.15, "A2": 0.35, "A3": 0.7, "A4": 0.8, "A5": 1.0, "A6": 0.6, "A7": 0.2}


@dataclass
class Flugzeug:
    hex: str
    ruf: str
    lat: float
    lon: float
    hoehe_m: float
    geschw_ms: float
    kurs: float
    zeit: float                  # Unix-Zeit der Position
    typ: str = ""
    kategorie: str = ""

    @property
    def groesse(self) -> float:
        return GROESSE.get(self.kategorie, 0.5)

    def position(self, t: float) -> tuple[float, float, float]:
        """Fortgeschrieben auf Zeit t (Großkreis, gleichbleibende Höhe)."""
        lat, lon = vorwaerts(self.lat, self.lon, self.kurs, self.geschw_ms * (t - self.zeit))
        return lat, lon, self.hoehe_m


@dataclass
class Station:
    lat: float
    lon: float
    hoehe_m: float = 10.0


@dataclass
class Durchgang:
    flugzeug: Flugzeug
    beginn: float
    ende: float
    bester: float                # Zeitpunkt der größten Güte
    quer_km: float               # kleinster Abstand zum Pfad
    laengs: float                # Lage auf der Strecke beim besten Zeitpunkt (0 = hier, 1 = Gegenstation)
    doppler_hz: float
    el_hier: float
    el_dort: float
    az_hier: float
    guete: float

    @property
    def dauer(self) -> float:
        return self.ende - self.beginn


# --- Geometrie -----------------------------------------------------------------------------------------
def _r(x: float) -> float:
    return math.radians(x)


def entfernung_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = _r(lat1), _r(lat2)
    dp, dl = p2 - p1, _r(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_ERDE * math.asin(min(1.0, math.sqrt(a)))


def richtung(lat1, lon1, lat2, lon2) -> float:
    p1, p2, dl = _r(lat1), _r(lat2), _r(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def vorwaerts(lat, lon, kurs, strecke_m) -> tuple[float, float]:
    d = strecke_m / R_ERDE
    p1, l1, k = _r(lat), _r(lon), _r(kurs)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(k))
    l2 = l1 + math.atan2(math.sin(k) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), (math.degrees(l2) + 540) % 360 - 180


def hoehenwinkel(st: Station, lat, lon, h) -> float:
    """Höhenwinkel (°) von der Station zum Punkt, Kugelerde mit 4/3-Radius."""
    re = R_ERDE * K_BRECHUNG
    d = entfernung_m(st.lat, st.lon, lat, lon)
    theta = d / re
    r1, r2 = re + st.hoehe_m, re + h
    # Dreieck Erdmitte–Station–Punkt
    x = r2 * math.cos(theta) - r1
    y = r2 * math.sin(theta)
    return math.degrees(math.atan2(x, y))


def schraegentfernung(st: Station, lat, lon, h) -> float:
    re = R_ERDE
    theta = entfernung_m(st.lat, st.lon, lat, lon) / re
    r1, r2 = re + st.hoehe_m, re + h
    return math.sqrt(r1 ** 2 + r2 ** 2 - 2 * r1 * r2 * math.cos(theta))


def quer_laengs(a: Station, b: Station, lat, lon) -> tuple[float, float]:
    """Abstand (m) vom Großkreis a→b und Lage längs (0 … 1, außerhalb < 0 oder > 1)."""
    d13 = entfernung_m(a.lat, a.lon, lat, lon) / R_ERDE
    t13, t12 = _r(richtung(a.lat, a.lon, lat, lon)), _r(richtung(a.lat, a.lon, b.lat, b.lon))
    quer = math.asin(max(-1.0, min(1.0, math.sin(d13) * math.sin(t13 - t12))))
    laengs = math.acos(max(-1.0, min(1.0, math.cos(d13) / max(1e-12, math.cos(quer)))))
    if math.cos(t13 - t12) < 0:
        laengs = -laengs
    return abs(quer) * R_ERDE, laengs * R_ERDE / max(1.0, entfernung_m(a.lat, a.lon, b.lat, b.lon))


def mittelpunkt(a: Station, b: Station) -> tuple[float, float]:
    return vorwaerts(a.lat, a.lon, richtung(a.lat, a.lon, b.lat, b.lon), entfernung_m(a.lat, a.lon, b.lat, b.lon) / 2)


def doppler_hz(f: Flugzeug, a: Station, b: Station, t: float, f_hz: float) -> float:
    """Bistatischer Doppler: −(d/dt)(r_a + r_b)/λ."""
    def summe(tt):
        lat, lon, h = f.position(tt)
        return schraegentfernung(a, lat, lon, h) + schraegentfernung(b, lat, lon, h)
    rate = (summe(t + 1.0) - summe(t - 1.0)) / 2.0
    return -rate * f_hz / 299_792_458.0


def guete(quer_m: float, laengs: float, f: Flugzeug, el_a: float, el_b: float, max_quer_km: float) -> float:
    if el_a < 0 or el_b < 0 or quer_m > max_quer_km * 1000:
        return 0.0
    g_quer = 1.0 - quer_m / (max_quer_km * 1000)
    g_mitte = max(0.0, 1.0 - 2.0 * abs(laengs - 0.5))
    g_hoehe = min(1.0, max(0.2, f.hoehe_m / 11_000))
    return round(g_quer ** 1.5 * (0.5 + 0.5 * g_mitte) * f.groesse * g_hoehe, 3)


def durchgaenge(flugzeuge: list[Flugzeug], a: Station, b: Station, f_hz: float, jetzt: float | None = None,
                horizont_s: float = 1800.0, schritt_s: float = 10.0, max_quer_km: float = 25.0,
                min_el: float = 0.0) -> list[Durchgang]:
    """Kommende (und laufende) Durchgänge aller Flugzeuge, nach Beginn sortiert."""
    jetzt = time.time() if jetzt is None else jetzt
    aus = []
    n = int(horizont_s / schritt_s) + 1
    for f in flugzeuge:
        if f.geschw_ms <= 1 or f.hoehe_m < 1_000:
            continue
        beginn = None
        bestes = (0.0, None)
        quer_min = 1e12
        for i in range(n):
            t = jetzt + i * schritt_s
            lat, lon, h = f.position(t)
            ea, eb = hoehenwinkel(a, lat, lon, h), hoehenwinkel(b, lat, lon, h)
            q, l = quer_laengs(a, b, lat, lon)
            g = guete(q, l, f, ea - min_el, eb - min_el, max_quer_km)
            if g > 0:
                if beginn is None:
                    beginn = t
                quer_min = min(quer_min, q)
                if g > bestes[0]:
                    bestes = (g, t, l, ea, eb)
            if (g == 0 or i == n - 1) and beginn is not None:
                tb = bestes[1]
                lat_b, lon_b, h_b = f.position(tb)
                aus.append(Durchgang(f, beginn, t if g == 0 else t + schritt_s, tb, quer_min / 1000, bestes[2],
                                     doppler_hz(f, a, b, tb, f_hz), bestes[3], bestes[4],
                                     richtung(a.lat, a.lon, lat_b, lon_b), bestes[0]))
                beginn, bestes, quer_min = None, (0.0, None), 1e12
    aus.sort(key=lambda d: d.beginn)
    return aus


def az_el(st: Station, f: Flugzeug, t: float) -> tuple[float, float]:
    lat, lon, h = f.position(t)
    return richtung(st.lat, st.lon, lat, lon), hoehenwinkel(st, lat, lon, h)


# --- Quellen ------------------------------------------------------------------------------------------
def aus_adsb_lol(daten: dict, jetzt: float | None = None) -> list[Flugzeug]:
    jetzt = daten.get("now", (jetzt or time.time()) * 1000) / 1000 if isinstance(daten.get("now"), (int, float)) \
        else (jetzt or time.time())
    aus = []
    for a in daten.get("ac", []):
        try:
            hoehe = a.get("alt_geom", a.get("alt_baro"))
            if not isinstance(hoehe, (int, float)) or a.get("lat") is None:
                continue                    # "ground" oder ohne Position
            aus.append(Flugzeug(a["hex"], (a.get("flight") or "").strip(), float(a["lat"]), float(a["lon"]),
                                hoehe * FUSS, float(a.get("gs", 0)) * KNOTEN, float(a.get("track", 0)),
                                jetzt - float(a.get("seen_pos", 0)), a.get("t", ""), a.get("category", "")))
        except (KeyError, TypeError, ValueError):
            continue
    return aus


def laden_netz(lat: float, lon: float, radius_nm: float = 250, zeitlimit_s: float = 15.0) -> list[Flugzeug]:
    """Flugzeuge im Umkreis (Seemeilen, höchstens 250) aus der freien Netzquelle."""
    url = NETZ.format(lat=lat, lon=lon, radius=min(250, radius_nm))
    anfrage = urllib.request.Request(url, headers={"User-Agent": "HAM Operator Toolbox"})
    with urllib.request.urlopen(anfrage, timeout=zeitlimit_s) as a:
        return aus_adsb_lol(json.loads(a.read().decode("utf-8")))


@dataclass
class SbsQuelle:
    """Eigener Empfänger: dump1090/readsb im SBS-Format (BaseStation, TCP 30003). Sammelt im Hintergrund."""
    host: str = "127.0.0.1"
    port: int = 30003
    flugzeuge: dict = field(default_factory=dict)
    fehler: str = ""

    def __post_init__(self):
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._faden = None

    def starten(self) -> None:
        if self._faden is None:
            self._faden = threading.Thread(target=self._lauf, daemon=True, name="sbs")
            self._faden.start()

    def beenden(self) -> None:
        self._stop.set()

    def _lauf(self) -> None:
        while not self._stop.is_set():
            try:
                with socket.create_connection((self.host, self.port), timeout=5) as s:
                    s.settimeout(5)
                    self.fehler = ""
                    rest = b""
                    while not self._stop.is_set():
                        try:
                            daten = s.recv(65536)
                        except socket.timeout:
                            continue
                        if not daten:
                            break
                        rest += daten
                        *zeilen, rest = rest.split(b"\n")
                        for z in zeilen:
                            self.zeile(z.decode("ascii", "replace").strip())
            except OSError as exc:
                self.fehler = f"SBS {self.host}:{self.port}: {exc}"
                self._stop.wait(10)

    def zeile(self, z: str, jetzt: float | None = None) -> None:
        """Eine SBS-Zeile (MSG,1 Kennung; MSG,3 Position/Höhe; MSG,4 Geschwindigkeit/Kurs) einarbeiten."""
        t = z.split(",")
        if len(t) < 22 or t[0] != "MSG":
            return
        jetzt = time.time() if jetzt is None else jetzt
        hexcode = t[4].lower()
        with self._lock:
            d = self.flugzeuge.setdefault(hexcode, {"hex": hexcode, "zeit": jetzt})
            if t[1] == "1" and t[10].strip():
                d["ruf"] = t[10].strip()
            if t[1] in ("2", "3") and t[14] and t[15]:
                d["lat"], d["lon"], d["zeit"] = float(t[14]), float(t[15]), jetzt
                if t[11]:
                    d["hoehe_m"] = float(t[11]) * FUSS
            if t[1] in ("2", "4") and t[12] and t[13]:
                d["geschw_ms"], d["kurs"] = float(t[12]) * KNOTEN, float(t[13])

    def liste(self, max_alter_s: float = 60.0, jetzt: float | None = None) -> list[Flugzeug]:
        jetzt = time.time() if jetzt is None else jetzt
        aus = []
        with self._lock:
            for d in self.flugzeuge.values():
                if {"lat", "lon", "hoehe_m", "geschw_ms", "kurs"} <= d.keys() and jetzt - d["zeit"] <= max_alter_s:
                    aus.append(Flugzeug(d["hex"], d.get("ruf", ""), d["lat"], d["lon"], d["hoehe_m"], d["geschw_ms"],
                                        d["kurs"], d["zeit"]))
        return aus


@dataclass
class FlugscatterEinstellung:
    gegen_locator: str = ""
    quelle: str = "netz"           # "netz", "sbs", "beide"
    sbs_host: str = "127.0.0.1"
    sbs_port: int = 30003
    max_quer_km: float = 25.0
    min_el: float = 0.5
    rotor_host: str = "127.0.0.1"
    rotor_port: int = 4533
    folgen: str = "aus"            # "aus", "mitte", "flugzeug"
    ton: bool = True               # Hinweiston vor einem Durchgang
