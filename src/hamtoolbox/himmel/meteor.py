"""Meteor-Scatter-Modell wie auf meteor-scatter.j-lab.io: Ströme (Rate als Gaußkurve um das Maximum, Radiant mit
täglicher Drift), sporadischer Untergrund aus der Apex-Höhe, Dichte über dem Azimut (quer zum Radianten am
günstigsten) und Antennenempfehlung; Yagi-Keule, Scatter-Sektor 500–2200 km mit erreichbaren Ländern (DXCC)."""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass, field

from hamtoolbox.himmel import astro

SPOR_ISO, SPOR_APEX = 9.5, 8.0
SCATTER_MIN_KM, SCATTER_MAX_KM = 500.0, 2200.0


@dataclass(frozen=True)
class Strom:
    code: str
    name: str
    peak: tuple[int, float]        # Monat, Tag (mit Tagesbruchteil)
    ra: float
    dec: float
    dra: float                     # Drift je Tag
    ddec: float
    zhr: float
    rise: float                    # Breite der Gaußkurve vor/nach dem Maximum (Tage)
    fall: float
    farbe: str = "#ffffff"
    tag: bool = False              # Tagstrom

    @staticmethod
    def aus_dict(d: dict) -> "Strom":
        return Strom(d["code"], d["name"], (int(d["peak"][0]), float(d["peak"][1])), float(d["ra"]),
                     float(d["dec"]), float(d.get("dra", 0)), float(d.get("ddec", 0)), float(d["zhr"]),
                     float(d.get("rise", 1)), float(d.get("fall", 1)), d.get("col", "#ffffff"), bool(d.get("day")))


@dataclass
class StromLage:
    strom: Strom
    tage: float                    # Abstand zum Maximum
    zhr: float
    ra: float
    dec: float
    az: float = 0.0
    alt: float = 0.0
    hoehenfaktor: float = 0.0
    wirksam: float = 0.0           # ZHR · Höhenfaktor


def _peak_unix(strom: Strom, jahr: int) -> float:
    monat, tag = strom.peak
    return calendar.timegm((jahr, monat, int(tag), round((tag % 1) * 24), 0, 0))


def strom_lage(strom: Strom, t_unix: float) -> StromLage:
    import time as _t
    jahr = _t.gmtime(t_unix).tm_year
    dd = (t_unix - _peak_unix(strom, jahr)) / 86400.0
    if dd > 183:
        dd = (t_unix - _peak_unix(strom, jahr + 1)) / 86400.0
    if dd < -183:
        dd = (t_unix - _peak_unix(strom, jahr - 1)) / 86400.0
    sig = strom.rise if dd < 0 else strom.fall
    zhr = strom.zhr * math.exp(-0.5 * (dd / sig) ** 2)
    return StromLage(strom, dd, zhr, astro.wrap360(strom.ra + strom.dra * dd),
                     max(-89.0, min(89.0, strom.dec + strom.ddec * dd)))


def apex_faktor(alt: float) -> float:
    return 0.0 if alt <= 0 else math.sin(math.radians(alt)) ** 0.8


@dataclass
class Lage:
    """Himmel und Meteorlage für einen Ort und Zeitpunkt."""
    t_unix: float
    lat: float
    lon: float
    lst: float
    sonne_az: float
    sonne_alt: float
    apex_az: float
    apex_alt: float
    apex_dec: float
    mond_az: float
    mond_alt: float
    mond_beleuchtet: float
    mond_zunehmend: bool
    stroeme: list[StromLage] = field(default_factory=list)
    sporadisch: float = 0.0
    gesamt: float = 0.0
    dichte: list[float] = field(default_factory=list)     # 180 Werte, Azimut 0, 2, 4 … 358°
    beste_az: float = 0.0

    @property
    def nacht(self) -> float:
        return max(0.0, min(1.0, (-self.sonne_alt - 3) / 6))


def lage(lat: float, lon: float, t_unix: float, stroeme: list[Strom]) -> Lage:
    j = astro.jd(t_unix)
    lst = astro.wrap360(astro.gmst_grad(j) + lon)
    s_az, s_alt = astro.aeq_zu_hor(*astro.sonne_aeq(j), lat, lst)
    a_ra, a_dec = astro.apex_aeq(j)
    a_az, a_alt = astro.aeq_zu_hor(a_ra, a_dec, lat, lst)
    m = astro.mond(j)
    m_az, m_alt = astro.aeq_zu_hor(m.ra, m.dec, lat, lst)
    aus = Lage(t_unix, lat, lon, lst, s_az, s_alt, a_az, a_alt, a_dec, m_az, m_alt, m.beleuchtet, m.zunehmend)
    for st in stroeme:
        sl = strom_lage(st, t_unix)
        if sl.zhr < 0.8:
            continue
        sl.az, sl.alt = astro.aeq_zu_hor(sl.ra, sl.dec, lat, lst)
        sl.hoehenfaktor = max(0.05, math.sin(math.radians(max(sl.alt, 3)))) if sl.alt > -10 else 0.03
        sl.wirksam = sl.zhr * sl.hoehenfaktor
        aus.stroeme.append(sl)
    aus.stroeme.sort(key=lambda s: -s.wirksam)
    spor_apex = SPOR_APEX * apex_faktor(a_alt)
    aus.sporadisch = SPOR_ISO + spor_apex
    aus.gesamt = aus.sporadisch + sum(s.wirksam for s in aus.stroeme)
    beste, best_v = 0.0, -1.0
    for i in range(180):
        az = i * 2.0
        v = SPOR_ISO * 0.55 + spor_apex * (0.35 + 0.65 * math.sin(math.radians(az - a_az)) ** 2)
        for s in aus.stroeme:
            v += s.wirksam * (0.35 + 0.65 * math.sin(math.radians(az - s.az)) ** 2)
        aus.dichte.append(v)
        if v > best_v:
            best_v, beste = v, az
    aus.beste_az = beste
    return aus


# --- Antenne und Reichweite ----------------------------------------------------------------------
def yagi(elemente: int) -> tuple[float, float]:
    """(Keulenbreite −3 dB in der E-Ebene, Gewinn dBd) einer Yagi mit N Elementen (Näherung)."""
    hpbw_e = 116.0 / math.sqrt(elemente)
    hpbw_h = hpbw_e * 1.2
    dbi = 10 * math.log10(26000.0 / (hpbw_e * hpbw_h))
    return hpbw_e, dbi - 2.15


def keule(winkel: float, hpbw: float) -> float:
    """Relative Leistung der Keule (Gauß, −3 dB bei hpbw/2) samt kleiner Rückkeule."""
    d = abs(astro.wrap180(winkel))
    haupt = math.exp(-2.7726 * (d / hpbw) ** 2)
    rueck = 0.13 * math.exp(-2.7726 * ((180 - d) / 45) ** 2)
    return max(haupt, rueck)


@dataclass
class Land:
    name: str
    praefix: str
    ab_km: float


def erreichbar(lat: float, lon: float, sektor_az: float, hpbw: float, welt: list,
               min_km: float = SCATTER_MIN_KM, max_km: float = SCATTER_MAX_KM) -> list[Land]:
    """Länder (DXCC-Präfix) mit Landfläche im Sektor sektor_az ± hpbw/2 zwischen min_km und max_km."""
    halb = hpbw / 2
    aus = []
    for name, pfx, ringe in welt:
        best = 0.0
        for ring in ringe:
            for lo, la in ring:
                dk, br = astro.entfernung_richtung(lat, lon, la, lo)
                if dk < min_km or dk > max_km or abs(astro.wrap180(br - sektor_az)) > halb:
                    continue
                if not best or dk < best:
                    best = dk
        if best:
            aus.append(Land(name, pfx or name, best))
    aus.sort(key=lambda x: x.ab_km)
    return aus
