"""Rain Scatter auf 3 cm (10,368 GHz) – experimentell vorbereitet (noch keine 3-cm-Hardware; HackRF reicht bis 6 GHz).

Zwei Stationen richten ihre Antennen auf dieselbe Regenzelle (aus dem Regenradar) und nutzen die Streuung an den
Regentropfen. Berechnet werden:

* Richtung und Erhebung beider Stationen zur Zelle in der angegebenen Höhe (Erde mit 4/3-Radius für die
  normale Brechung), Schrägentfernung und Streuwinkel;
* eine grobe Pegelabschätzung mit der bistatischen Radargleichung für Rayleigh-Streuung:
  Pr = Pt·Gt·Gr·λ²·η·V / ((4π)³·R1²·R2²), η = π⁵·|K|²·Z / λ⁴ (|K|² = 0,93 für Wasser, Z aus dBZ),
  V = gemeinsames Volumen beider Keulen, höchstens das Volumen der Zelle.

Die Pegel sind eine Näherung für die Planung (Dämpfung im Regen, Polarisation und Zellstruktur fehlen); sie sagen,
ob ein Versuch lohnt, nicht, ob er gelingt.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from hamtoolbox.dienste.standort import entfernung_richtung

C = 299_792_458.0
FREQ_HZ = 10_368_100_000.0                # 3-cm-Schmalband (Bandplan 10368,000–10368,750 MHz)
ERDRADIUS_KM = 6371.0
K_FAKTOR = 4.0 / 3.0                      # normale Brechung
K2_WASSER = 0.93


@dataclass(frozen=True)
class Blick:
    azimut: float                         # Grad von Nord
    erhebung: float                       # Grad über dem Horizont
    entfernung_km: float                  # Schrägentfernung zur Zelle


@dataclass(frozen=True)
class Ergebnis:
    a: Blick                              # eigene Station → Zelle
    b: Blick                              # Gegenstation → Zelle
    streuwinkel: float                    # Grad, 0 = Vorwärtsstreuung
    grosskreis_km: float                  # Entfernung der Stationen
    volumen_km3: float
    eta_pro_m: float                      # Rückstreuquerschnitt je Volumen [m²/m³]
    pegel_dbm: float                      # Empfangspegel an der Gegenstation (Näherung)
    rauschen_dbm: float
    snr_db: float

    @property
    def sichtbar(self) -> bool:
        """Beide sehen die Zelle über dem Horizont."""
        return self.a.erhebung > 0.0 and self.b.erhebung > 0.0


def _ecef(lat: float, lon: float, hoehe_km: float = 0.0) -> np.ndarray:
    """Erdfeste Koordinaten (Kugel mit wahrem Radius) – für Richtungen und den Streuwinkel."""
    r = ERDRADIUS_KM + hoehe_km
    la, lo = math.radians(lat), math.radians(lon)
    return np.array([r * math.cos(la) * math.cos(lo), r * math.cos(la) * math.sin(lo), r * math.sin(la)])


def blick(lat: float, lon: float, ziel_lat: float, ziel_lon: float, hoehe_km: float) -> Blick:
    """Richtung, Erhebung und Schrägentfernung von einer Station (Boden) zu einem Punkt in `hoehe_km`;
    Erhebung mit dem 4/3-Erdradius (normale Brechung), Bodenentfernung wahr."""
    s, az = entfernung_richtung(lat, lon, ziel_lat, ziel_lon)
    a = ERDRADIUS_KM * K_FAKTOR
    b = a + hoehe_km
    g = s / a                                                     # Mittelpunktswinkel auf der Ersatzerde
    d = math.sqrt(max(0.0, a * a + b * b - 2 * a * b * math.cos(g)))
    el = math.degrees(math.atan2(b * math.cos(g) - a, b * math.sin(g))) if d > 1e-9 else 90.0
    return Blick(az, el, d)


def keulenbreite(gewinn_dbi: float) -> float:
    """Halbwertsbreite einer runden Keule [rad] aus dem Gewinn (G ≈ 41253 / θ²[Grad])."""
    return math.radians(math.sqrt(41253.0 / 10 ** (gewinn_dbi / 10.0)))


def berechnen(eigen: tuple[float, float], gegen: tuple[float, float], zelle: tuple[float, float],
              hoehe_km: float = 3.0, durchmesser_km: float = 10.0, dbz: float = 45.0, leistung_w: float = 10.0,
              gewinn_a_dbi: float = 30.0, gewinn_b_dbi: float = 30.0, bandbreite_hz: float = 2500.0,
              rauschzahl_db: float = 2.0, freq_hz: float = FREQ_HZ) -> Ergebnis:
    a = blick(*eigen, *zelle, hoehe_km)
    b = blick(*gegen, *zelle, hoehe_km)
    pa, pb, pz = _ecef(*eigen), _ecef(*gegen), _ecef(*zelle, hoehe_km)
    rein, raus = (pz - pa) / np.linalg.norm(pz - pa), (pb - pz) / np.linalg.norm(pb - pz)
    streu = math.degrees(math.acos(max(-1.0, min(1.0, float(rein @ raus)))))
    lam = C / freq_hz
    z = 10 ** (dbz / 10.0) * 1e-18                                   # mm⁶/m³ → m⁶/m³
    eta = math.pi ** 5 * K2_WASSER * z / lam ** 4
    r1, r2 = a.entfernung_km * 1e3, b.entfernung_km * 1e3
    wa, wb = r1 * keulenbreite(gewinn_a_dbi), r2 * keulenbreite(gewinn_b_dbi)    # Keulendurchmesser an der Zelle
    zwischen = math.radians(180.0 - streu)                           # Winkel zwischen den beiden Keulen
    v = math.pi / 4 * wa * wb * min(wa, wb) / max(0.2, math.sin(zwischen))
    v_zelle = math.pi / 4 * (durchmesser_km * 1e3) ** 2 * (2 * hoehe_km * 1e3)
    v = min(v, v_zelle)
    ga, gb = 10 ** (gewinn_a_dbi / 10), 10 ** (gewinn_b_dbi / 10)
    pr = leistung_w * ga * gb * lam ** 2 * eta * v / ((4 * math.pi) ** 3 * r1 ** 2 * r2 ** 2)
    pegel = 10 * math.log10(pr * 1e3) if pr > 0 else -300.0
    rauschen = -174.0 + 10 * math.log10(bandbreite_hz) + rauschzahl_db
    gk, _ = entfernung_richtung(*eigen, *gegen)
    return Ergebnis(a, b, streu, gk, v / 1e9, eta, pegel, rauschen, pegel - rauschen)


def mitte(p: tuple[float, float], q: tuple[float, float]) -> tuple[float, float]:
    """Mittelpunkt auf dem Großkreis (Vorschlag für die Zelle)."""
    a, b = _ecef(*p), _ecef(*q)
    m = (a + b) / 2
    lat = math.degrees(math.atan2(m[2], math.hypot(m[0], m[1])))
    return lat, math.degrees(math.atan2(m[1], m[0]))
