"""Niedriggenaue Astronomie für die Ausbreitungsplanung (wie meteor-scatter.j-lab.io): Julianisches Datum,
Sternzeit, Sonne, Mond (gekürzte Reihe), Apex der Erdbahnbewegung, Umrechnung äquatorial → Horizont, Entfernung
und Richtung auf der Kugel."""

from __future__ import annotations

import math
from dataclasses import dataclass


def wrap360(x: float) -> float:
    return x % 360.0


def wrap180(x: float) -> float:
    return (x + 180.0) % 360.0 - 180.0


def jd(t_unix: float) -> float:
    return t_unix / 86400.0 + 2440587.5


def gmst_grad(j: float) -> float:
    t = (j - 2451545.0) / 36525.0
    return wrap360(280.46061837 + 360.98564736629 * (j - 2451545.0) + 0.000387933 * t * t)


def sonne_ekl(j: float) -> tuple[float, float]:
    """Ekliptikale Länge der Sonne und Schiefe der Ekliptik (Grad)."""
    n = j - 2451545.0
    lo = wrap360(280.460 + 0.9856474 * n)
    g = math.radians(wrap360(357.528 + 0.9856003 * n))
    return wrap360(lo + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)), 23.439 - 0.0000004 * n


def ekl_zu_aeq(lam: float, bet: float, eps: float) -> tuple[float, float]:
    lr, br, er = math.radians(lam), math.radians(bet), math.radians(eps)
    ra = math.degrees(math.atan2(math.sin(lr) * math.cos(er) - math.tan(br) * math.sin(er), math.cos(lr)))
    dec = math.degrees(math.asin(math.sin(br) * math.cos(er) + math.cos(br) * math.sin(er) * math.sin(lr)))
    return wrap360(ra), dec


def sonne_aeq(j: float) -> tuple[float, float]:
    lam, eps = sonne_ekl(j)
    return ekl_zu_aeq(lam, 0.0, eps)


def apex_aeq(j: float) -> tuple[float, float]:
    """Apex der Erdbahnbewegung: 90° vor der Sonne in der Ekliptik."""
    lam, eps = sonne_ekl(j)
    return ekl_zu_aeq(wrap360(lam - 90.0), 0.0, eps)


def mond_ekl(j: float) -> tuple[float, float]:
    t = (j - 2451545.0) / 36525.0

    def s(x: float) -> float:
        return math.sin(math.radians(x))
    lam = (218.32 + 481267.881 * t + 6.29 * s(134.9 + 477198.85 * t) - 1.27 * s(259.2 - 413335.38 * t)
           + 0.66 * s(235.7 + 890534.23 * t) + 0.21 * s(269.9 + 954397.70 * t)
           - 0.19 * s(357.5 + 35999.05 * t) - 0.11 * s(186.6 + 966404.05 * t))
    bet = (5.13 * s(93.3 + 483202.03 * t) + 0.28 * s(228.2 + 960400.87 * t)
           - 0.28 * s(318.3 + 6003.18 * t) - 0.17 * s(217.6 - 407332.20 * t))
    return wrap360(lam), bet


@dataclass
class Mond:
    ra: float
    dec: float
    beleuchtet: float          # 0 … 1
    zunehmend: bool


def mond(j: float) -> Mond:
    lam, bet = mond_ekl(j)
    slam, eps = sonne_ekl(j)
    ra, dec = ekl_zu_aeq(lam, bet, eps)
    elong = wrap360(lam - slam)
    return Mond(ra, dec, (1 - math.cos(math.radians(elong))) / 2, elong < 180)


def aeq_zu_hor(ra: float, dec: float, lat: float, lst: float) -> tuple[float, float]:
    """Rektaszension/Deklination → (Azimut, Höhe) in Grad."""
    h, phi, d = math.radians(lst - ra), math.radians(lat), math.radians(dec)
    alt = math.asin(math.sin(phi) * math.sin(d) + math.cos(phi) * math.cos(d) * math.cos(h))
    az = math.atan2(math.sin(h), math.cos(h) * math.sin(phi) - math.tan(d) * math.cos(phi))
    return wrap360(math.degrees(az) + 180.0), math.degrees(alt)


def entfernung_richtung(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Großkreis: Entfernung (km) und Anfangskurs (Grad) von Punkt 1 nach Punkt 2."""
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    dkm = 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    th = math.degrees(math.atan2(math.sin(dl) * math.cos(p2),
                                 math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)))
    return dkm, wrap360(th)


def mittelpunkt(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Mittelpunkt des Großkreises (Breite, Länge)."""
    p1, p2, l1 = math.radians(lat1), math.radians(lat2), math.radians(lon1)
    dl = math.radians(lon2 - lon1)
    bx, by = math.cos(p2) * math.cos(dl), math.cos(p2) * math.sin(dl)
    p = math.atan2(math.sin(p1) + math.sin(p2), math.hypot(math.cos(p1) + bx, by))
    lo = l1 + math.atan2(by, math.cos(p1) + bx)
    return math.degrees(p), wrap180(math.degrees(lo))
