"""EME (Erde-Mond-Erde): Mondstand, Doppler, Laufzeit, Libration und Spreizung, Himmelsrauschen, Streckendämpfung,
Funkbilanz mit Schwund und Bewertung je Betriebsart, Mondfenster und gemeinsames Fenster mit einer Gegenstation.

Übertragen aus dem EME Explorer (eme-explorer.j-lab.io, Stefan Junger), Funktion für Funktion mit denselben
Konstanten; die Ergebnisse sind gegen das JavaScript der Seite geprüft (tests/daten/eme_referenz.json).

- Mond nach Meeus Kap. 47 (Reihen 47.A/47.B), Sonne nach Meeus Kap. 25, Beobachter auf dem WGS84-Ellipsoid.
- Streckendämpfung nach der Radargleichung, Rückstrahlfläche σ = 0,065·π·R²(Mond).
- Himmelsrauschen: galaktisches Kontinuum bei 408 MHz (genähert), Spektralindex −2,55, plus 2,725 K.
- Schwund: Rayleigh, Kohärenzzeit τ = 1/(π·σ) aus der wirksamen Doppler-Spreizung; Mittelung über N = 1 + T/τ
  Stichproben (Gamma-Verteilung); CW nach Gehör eigens.
- Schwellen der Betriebsarten aus dem WSJT-X-Handbuch (K1JT), Q65-Submodes mit +0,7 dB je Stufe.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

R2D, D2R = 180 / math.pi, math.pi / 180
CLIGHT, KB, RMOON, T0 = 299792458.0, 1.380649e-23, 1738.1, 290.0
REARTH = 6378.137


def _s(x: float) -> float:
    return math.sin(x * D2R)


def _c(x: float) -> float:
    return math.cos(x * D2R)


def wrap360(a: float) -> float:
    return ((a % 360) + 360) % 360


def wrap180(a: float) -> float:
    return ((a + 540) % 360) - 180


def clamp(v: float, a: float, b: float) -> float:
    return max(a, min(b, v))


def jd_aus_unix(t: float) -> float:
    return t / 86400 + 2440587.5


# --- Astronomie ------------------------------------------------------------------------------------
def gmst_deg(jd: float) -> float:
    t = (jd - 2451545) / 36525
    return wrap360(280.46061837 + 360.98564736629 * (jd - 2451545) + 0.000387933 * t * t - t ** 3 / 38710000)


def obliq(jd: float) -> float:
    t = (jd - 2451545) / 36525
    return 23.439291 - 0.0130042 * t - 1.64e-7 * t * t + 5.04e-7 * t ** 3


T47A = [
    (0, 0, 1, 0, 6288774, -20905355), (2, 0, -1, 0, 1274027, -3699111), (2, 0, 0, 0, 658314, -2955968),
    (0, 0, 2, 0, 213618, -569925), (0, 1, 0, 0, -185116, 48888), (0, 0, 0, 2, -114332, -3149),
    (2, 0, -2, 0, 58793, 246158), (2, -1, -1, 0, 57066, -152138), (2, 0, 1, 0, 53322, -170733),
    (2, -1, 0, 0, 45758, -204586), (0, 1, -1, 0, -40923, -129620), (1, 0, 0, 0, -34720, 108743),
    (0, 1, 1, 0, -30383, 104755), (2, 0, 0, -2, 15327, 10321), (0, 0, 1, 2, -12528, 0),
    (0, 0, 1, -2, 10980, 79661), (4, 0, -1, 0, 10675, -34782), (0, 0, 3, 0, 10034, -23210),
    (4, 0, -2, 0, 8548, -21636), (2, 1, -1, 0, -7888, 24208), (2, 1, 0, 0, -6766, 30824),
    (1, 0, -1, 0, -5163, -8379), (2, -1, 1, 0, 4987, -16675), (2, 0, 2, 0, 4036, -12831),
    (4, 0, 0, 0, 3994, -10445), (2, 0, -3, 0, 3861, -11650), (0, 1, -2, 0, 3665, 14403),
    (2, -1, -2, 0, -2689, -7003), (1, 0, 1, 0, -2602, 0), (2, -2, 0, 0, 2390, 10056),
    (0, 1, 2, 0, -2348, 0), (2, -2, -1, 0, 2236, -9884), (2, 0, 1, -2, -2120, 5751),
    (2, 0, 0, 2, -2069, 0), (4, -1, -1, 0, 2048, -4950), (0, 0, 2, -2, -1773, 4130),
    (3, 0, -1, 0, -1595, 0), (2, 1, 1, 0, -1110, 0), (4, -1, -2, 0, -892, 3958),
    (0, 2, -1, 0, -810, 0), (2, -1, 2, 0, 759, 0), (1, 1, 0, 0, -713, 0), (2, -1, 0, -2, -700, 0),
    (0, 0, 4, 0, -630, 0), (4, -1, 0, 0, 596, -3958)]
T47B = [
    (0, 0, 0, 1, 5128122), (0, 0, 1, 1, 280602), (0, 0, 1, -1, 277693), (2, 0, 0, -1, 173237),
    (2, 0, -1, 1, 55413), (2, 0, -1, -1, 46271), (2, 0, 0, 1, 32573), (0, 0, 2, 1, 17198),
    (2, 0, 1, -1, 9266), (0, 0, 2, -1, 8822), (2, -1, 0, -1, 8216), (2, 0, -2, -1, 4324),
    (2, 0, 1, 1, 4200), (2, 1, 0, -1, -3359), (2, -1, -1, 1, 2463), (2, -1, 0, 1, 2211),
    (2, -1, -1, -1, 2065), (0, 1, -1, -1, -1870), (4, 0, -1, -1, 1828), (0, 1, 0, 1, -1794),
    (0, 0, 0, 3, -1749), (0, 1, -1, 1, -1565), (1, 0, 0, 1, -1491), (0, 1, 1, 1, -1475),
    (0, 1, 1, -1, -1410), (0, 1, 0, -1, -1344), (1, 0, 0, -1, -1335), (0, 0, 3, 1, 1107),
    (4, 0, 0, -1, 1021), (4, 0, -1, 1, 833), (0, 0, 1, -3, 777), (4, 0, -2, 1, 671),
    (2, 0, 0, -3, 607), (2, 0, 2, -1, 596), (2, -1, 1, -1, 491), (2, 0, -2, 1, -451),
    (0, 0, 3, -1, 439), (2, 0, 2, 1, 422), (2, 0, -3, -1, 421), (2, 1, -1, 1, -366)]


def moon_geo(jd: float) -> tuple[float, float, float]:
    """Geozentrische ekliptikale Länge, Breite [°] und Entfernung [km] des Mondes."""
    t = (jd - 2451545) / 36525
    t2, t3, t4 = t * t, t ** 3, t ** 4
    lp = wrap360(218.3164477 + 481267.88123421 * t - 0.0015786 * t2 + t3 / 538841 - t4 / 65194000)
    d = wrap360(297.8501921 + 445267.1114034 * t - 0.0018819 * t2 + t3 / 545868 - t4 / 113065000)
    m = wrap360(357.5291092 + 35999.0502909 * t - 0.0001536 * t2 + t3 / 24490000)
    mp = wrap360(134.9633964 + 477198.8675055 * t + 0.0087414 * t2 + t3 / 69699 - t4 / 14712000)
    f = wrap360(93.2720950 + 483202.0175233 * t - 0.0036539 * t2 - t3 / 3526000 + t4 / 863310000)
    a1, a2, a3 = 119.75 + 131.849 * t, 53.09 + 479264.290 * t, 313.45 + 481266.484 * t
    e = 1 - 0.002516 * t - 0.0000074 * t2
    e2 = e * e
    sl = sr = sb = 0.0
    for k in T47A:
        arg = k[0] * d + k[1] * m + k[2] * mp + k[3] * f
        ef = 1 if k[1] == 0 else (e if abs(k[1]) == 1 else e2)
        sl += k[4] * ef * _s(arg)
        sr += k[5] * ef * _c(arg)
    for k in T47B:
        arg = k[0] * d + k[1] * m + k[2] * mp + k[3] * f
        ef = 1 if k[1] == 0 else (e if abs(k[1]) == 1 else e2)
        sb += k[4] * ef * _s(arg)
    sl += 3958 * _s(a1) + 1962 * _s(lp - f) + 318 * _s(a2)
    sb += -2235 * _s(lp) + 382 * _s(a3) + 175 * _s(a1 - f) + 175 * _s(a1 + f) + 127 * _s(lp - mp) - 115 * _s(lp + mp)
    return wrap360(lp + sl / 1e6), sb / 1e6, 385000.56 + sr / 1000


def sun_geo(jd: float) -> tuple[float, float, float]:
    t = (jd - 2451545) / 36525
    l0 = wrap360(280.46646 + 36000.76983 * t + 0.0003032 * t * t)
    m = wrap360(357.52911 + 35999.05029 * t - 0.0001537 * t * t)
    e = 0.016708634 - 0.000042037 * t
    cc = (1.914602 - 0.004817 * t - 0.000014 * t * t) * _s(m) + (0.019993 - 0.000101 * t) * _s(2 * m) \
        + 0.000289 * _s(3 * m)
    v = m + cc
    r = 1.000001018 * (1 - e * e) / (1 + e * _c(v))
    return wrap360(l0 + cc), 0.0, r * 149597870.7


def ecl_to_vec(lam: float, bet: float, dist: float, eps: float) -> list[float]:
    cb = _c(bet)
    return [dist * cb * _c(lam), dist * (cb * _s(lam) * _c(eps) - _s(bet) * _s(eps)),
            dist * (cb * _s(lam) * _s(eps) + _s(bet) * _c(eps))]


def observer_vec(lat: float, lon: float, jd: float) -> list[float]:
    a, f = 6378.137, 1 / 298.257223563
    u = math.atan((1 - f) * math.tan(lat * D2R))
    rs, rc = (1 - f) * math.sin(u), math.cos(u)
    th = gmst_deg(jd) + lon
    return [a * rc * _c(th), a * rc * _s(th), a * rs]


def vec_to_azalt(v: list[float], lat: float, lon: float, jd: float) -> dict:
    d = math.hypot(*v)
    ra = wrap360(math.atan2(v[1], v[0]) * R2D)
    dec = math.asin(v[2] / d) * R2D
    lst = wrap360(gmst_deg(jd) + lon)
    h, phi, dc = (lst - ra) * D2R, lat * D2R, dec * D2R
    alt = math.asin(math.sin(phi) * math.sin(dc) + math.cos(phi) * math.cos(dc) * math.cos(h)) * R2D
    az = wrap360(math.atan2(math.sin(h), math.cos(h) * math.sin(phi) - math.tan(dc) * math.cos(phi)) * R2D + 180)
    return {"az": az, "alt": alt, "ra": ra, "dec": dec, "dist": d}


@dataclass
class Mond:
    az: float
    alt: float
    ra: float
    dec: float
    dist: float            # topozentrisch [km]
    geo_dist: float
    beleuchtet: float      # 0 … 1
    zunehmend: bool
    lam: float
    bet: float


def moon_topo(jd: float, lat: float, lon: float) -> Mond:
    lam, bet, dist = moon_geo(jd)
    eps = obliq(jd)
    g = ecl_to_vec(lam, bet, dist, eps)
    o = observer_vec(lat, lon, jd)
    h = vec_to_azalt([g[0] - o[0], g[1] - o[1], g[2] - o[2]], lat, lon, jd)
    slam = sun_geo(jd)[0]
    elong = wrap360(lam - slam)
    return Mond(h["az"], h["alt"], h["ra"], h["dec"], h["dist"], dist, (1 - _c(elong)) / 2, elong < 180, lam, bet)


def sun_topo(jd: float, lat: float, lon: float) -> dict:
    lam, _, dist = sun_geo(jd)
    return vec_to_azalt(ecl_to_vec(lam, 0, dist, obliq(jd)), lat, lon, jd)


GAL_X = [_c(-28.93617) * _c(266.40498), _c(-28.93617) * _s(266.40498), _s(-28.93617)]
GAL_Z = [_c(27.12825) * _c(192.85948), _c(27.12825) * _s(192.85948), _s(27.12825)]
GAL_Y = [GAL_Z[1] * GAL_X[2] - GAL_Z[2] * GAL_X[1], GAL_Z[2] * GAL_X[0] - GAL_Z[0] * GAL_X[2],
         GAL_Z[0] * GAL_X[1] - GAL_Z[1] * GAL_X[0]]


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def eq_to_gal(ra: float, dec: float) -> tuple[float, float]:
    e = [_c(dec) * _c(ra), _c(dec) * _s(ra), _s(dec)]
    x, y, z = _dot(e, GAL_X), _dot(e, GAL_Y), _dot(e, GAL_Z)
    return wrap360(math.atan2(y, x) * R2D), math.asin(clamp(z, -1, 1)) * R2D


def gal_to_eq(l: float, b: float) -> tuple[float, float]:
    g = [_c(b) * _c(l), _c(b) * _s(l), _s(b)]
    e = [GAL_X[i] * g[0] + GAL_Y[i] * g[1] + GAL_Z[i] * g[2] for i in range(3)]
    return wrap360(math.atan2(e[1], e[0]) * R2D), math.asin(clamp(e[2], -1, 1)) * R2D


def _moon_ecl_vec(jd: float) -> list[float]:
    lam, bet, dist = moon_geo(jd)
    cb = _c(bet)
    return [dist * cb * _c(lam), dist * cb * _s(lam), dist * _s(bet)]


def _obs_ecl_vec(jd: float, lat: float, lon: float) -> list[float]:
    o = observer_vec(lat, lon, jd)
    e = obliq(jd) * D2R
    return [o[0], o[1] * math.cos(e) + o[2] * math.sin(e), -o[1] * math.sin(e) + o[2] * math.cos(e)]


def _sub_obs_unit(jd: float, lat: float, lon: float) -> list[float]:
    m, o = _moon_ecl_vec(jd), _obs_ecl_vec(jd, lat, lon)
    v = [o[0] - m[0], o[1] - m[1], o[2] - m[2]]
    n = math.hypot(*v)
    return [v[0] / n, v[1] / n, v[2] / n]


def libration_rate(jd: float, lat: float, lon: float) -> float:
    """Drehrate des Beobachtervektors im mitrotierenden Mondsystem [rad/s] (optische + tägliche Libration)."""
    dt = 60 / 86400
    u0, u1, u = _sub_obs_unit(jd - dt, lat, lon), _sub_obs_unit(jd + dt, lat, lon), _sub_obs_unit(jd, lat, lon)
    k = 1 / (2 * dt * 86400)
    du = [(u1[i] - u0[i]) * k for i in range(3)]
    t = (jd - 2451545) / 36525
    om = wrap360(125.0445479 - 1934.1362891 * t)
    inc, w = 1.543, 2 * math.pi / (27.321661 * 86400)
    n = [-_s(inc) * _s(om) * w, _s(inc) * _c(om) * w, _c(inc) * w]
    wu = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]]
    return math.hypot(du[0] - wu[0], du[1] - wu[1], du[2] - wu[2])


def sub_lunar(jd: float) -> tuple[float, float, float]:
    """Mondfußpunkt (Breite, Länge) und geozentrische Entfernung."""
    lam, bet, dist = moon_geo(jd)
    v = ecl_to_vec(lam, bet, dist, obliq(jd))
    d = math.hypot(*v)
    return math.asin(v[2] / d) * R2D, wrap180(wrap360(math.atan2(v[1], v[0]) * R2D) - gmst_deg(jd)), d


def elev_at(lat: float, lon: float, sub: tuple[float, float, float]) -> float:
    """Mondhöhe an einem Ort aus dem Fußpunkt (geozentrisch genähert, wie die Karte der Seite)."""
    cg = _s(lat) * _s(sub[0]) + _c(lat) * _c(sub[0]) * _c(lon - sub[1])
    sg = math.sqrt(max(0.0, 1 - cg * cg))
    return math.atan2(cg - REARTH / sub[2], sg) * R2D


# --- Bänder, Gegenstationen, Betriebsarten -----------------------------------------------------------
@dataclass(frozen=True)
class EmeBand:
    f: float          # MHz
    name: str
    nf: float         # typische LNA-Rauschzahl
    pol: float        # typische Polarisationseinbuße
    atm_z: float      # Dämpfung der klaren Atmosphäre im Zenit (ein Weg)
    sub: str          # typischer Q65-Submode
    cw: str
    dg: str
    jt: str


BANDS = [
    EmeBand(50.190, "6 m · 50 MHz", 0.60, 4.0, 0.004, "60A", "50.190 (CW)", "50.190–50.200 (Q65)", "50.190–50.200 (JT65A)"),
    EmeBand(144.140, "2 m · 144 MHz", 0.35, 3.0, 0.008, "60A", "144.010–144.035 (CW)", "144.116–144.174 (Q65)",
            "144.116–144.130 (JT65B)"),
    EmeBand(432.070, "70 cm · 432 MHz", 0.40, 2.5, 0.013, "60B", "432.000–432.025 (CW)", "432.065–432.100 (Q65)",
            "432.065–432.080 (JT65B)"),
    EmeBand(1296.070, "23 cm · 1296 MHz", 0.45, 1.5, 0.025, "60C", "1296.000–1296.025 (CW)",
            "1296.065–1296.100 (Q65)", "1296.065–1296.080 (JT65C)"),
    EmeBand(2320.070, "13 cm · 2320 MHz", 0.60, 1.2, 0.033, "60C", "2320.000–2320.025 (CW)",
            "2320.065–2320.100 (Q65)", "2320.065–2320.080 (JT65C) · JT4D"),
    EmeBand(3400.100, "9 cm · 3400 MHz", 0.70, 1.0, 0.040, "60C", "3400.100 (CW)", "3400.100–3400.130 (Q65)",
            "JT65 unüblich – JT4D/E · Q65-60D"),
    EmeBand(5760.100, "6 cm · 5760 MHz", 0.80, 1.0, 0.055, "60D", "5760.100 (CW)", "5760.100–5760.130 (Q65)",
            "JT65 unüblich – JT4F · Q65-60D"),
    EmeBand(10368.100, "3 cm · 10368 MHz", 1.00, 0.8, 0.100, "60D", "10368.100 (CW)", "10368.100–10368.130 (Q65)",
            "JT65 unüblich – JT4F · Q65-60D"),
    EmeBand(24048.100, "1,2 cm · 24 GHz", 1.80, 0.8, 0.550, "120E", "24048.100 (CW)", "24048.100–24048.130 (Q65)",
            "JT65 unüblich – JT4G · Q65-120E")]

#: HAM-Operator-Toolbox-Bandname → Index in BANDS
BAND_INDEX = {"6 m": 0, "2 m": 1, "70 cm": 2, "23 cm": 3, "13 cm": 4, "9 cm": 5, "6 cm": 6, "3 cm": 7, "1,2 cm": 8}

DXREF = {"s": {"g": [9, 14, 18, 24, 27, 29, 33, 38, 42], "p": [300, 400, 300, 100, 60, 40, 25, 15, 5]},
         "m": {"g": [13, 20, 23, 30, 33, 35, 39, 44, 46], "p": [600, 800, 600, 300, 150, 120, 80, 50, 20]},
         "l": {"g": [17, 25, 28, 36, 39, 41, 44, 48, 50], "p": [1500, 1500, 1500, 600, 300, 250, 150, 100, 40]}}
GEGEN = {"echo": "Eigenes Echo (gleiche Station)", "s": "Klein (Single Yagi / kleiner Spiegel)", "m": "Mittel",
         "l": "Groß (DX-Contest-Station)"}

Q65TR = {15: (-22.2, 1.5, 6.667), 30: (-24.8, 1.8, 3.333), 60: (-27.6, 2.6, 1.667), 120: (-30.8, 1.7, 0.750),
         300: (-33.8, 3.6, 0.289)}
SUBIDX = {"A": 0, "B": 1, "C": 2, "D": 3, "E": 4}
JT65SP = {"A": 2.6917, "B": 5.3833, "C": 10.7667}
JT4T = {"A": (4.375, -23), "B": (8.75, -22), "C": (17.5, -21), "D": (39.375, -20), "E": (78.75, -19),
        "F": (157.5, -18), "G": (315.0, -17)}
QRA64T = {"A": (1.736, -26), "B": (3.472, -25), "C": (6.944, -24), "D": (13.889, -23), "E": (27.778, -22)}


@dataclass
class ModusInfo:
    name: str
    thr: float       # Schwelle (SNR in 2500 Hz)
    ap: float
    sp: float        # Tonabstand [Hz]
    tr: int = 60
    cw: bool = False


def mode_info(mid: str) -> ModusInfo:
    import re
    if mid == "CW":
        return ModusInfo("CW", -17, 0, 50, 60, True)
    m = re.match(r"^JT65([ABC])$", mid)
    if m:
        return ModusInfo("JT65" + m.group(1), -25, 2.0, JT65SP[m.group(1)], 60)
    m = re.match(r"^JT4([A-G])$", mid)
    if m:
        return ModusInfo("JT4" + m.group(1), JT4T[m.group(1)][1], 0, JT4T[m.group(1)][0], 60)
    m = re.match(r"^QRA64([A-E])$", mid)
    if m:
        return ModusInfo("QRA64" + m.group(1), QRA64T[m.group(1)][1], 1.5, QRA64T[m.group(1)][0], 60)
    m = re.match(r"^(\d+)([A-E])$", mid)
    if not m:
        return ModusInfo("CW", -17, 0, 50, 60, True)
    tr, si = int(m.group(1)), SUBIDX[m.group(2)]
    thr, ap, sp = Q65TR[tr]
    return ModusInfo("Q65-" + mid, thr + 0.7 * si, ap, sp * 2 ** si, tr)


def modus_id_aus_name(name: str) -> str:
    """HAM-Operator-Toolbox-Betriebsart (Q65-60A, JT65B, JT4D) → Kennung des Modells (60A, JT65B, JT4D); sonst „auto“."""
    n = name.upper()
    if n.startswith("Q65-") and n[4:-1].isdigit() and int(n[4:-1]) in Q65TR:
        return n[4:]
    if (n.startswith("JT65") and n[4:] in JT65SP) or (n.startswith("JT4") and n[3:] in JT4T):
        return n
    return "auto"


# --- Station und Antennen -------------------------------------------------------------------------
DISH_ETA = {"pf": 0.55, "off": 0.65, "cas": 0.62, "mesh": 0.45}


@dataclass
class EmeStation:
    band: int = 1
    modus: str = "auto"
    ant_typ: str = "yagi"          # "yagi" oder "dish"
    elemente: int = 17
    stapel: int = 4
    spiegel_d: float = 3.0
    spiegel_typ: str = "pf"
    leistung_w: float = 700.0
    gegen: str = "m"               # "echo", "s", "m", "l"
    kabel_tx: float = 0.6
    kabel_rx: float = 0.3
    nf: float = 0.35
    pol: float = 3.0
    wolken: bool = False
    horizont: float = 3.0          # Mindesthöhe über dem eigenen Horizont (Bäume, Gebäude)
    doppler: str = "aus"           # Nachführung: "aus", "echo" (eigenes Echo), "dx" (Weg zur Gegenstation)
    gegen_ruf: str = ""
    gegen_locator: str = ""
    rotor_host: str = "127.0.0.1"
    rotor_port: int = 4533
    rotor_takt_s: int = 30         # Mondnachführung: alle … Sekunden


def yagi_spec(n: int) -> tuple[float, float]:
    hpbw_e = 116 / math.sqrt(n)
    return hpbw_e, 10 * math.log10(26000 / (hpbw_e * hpbw_e * 1.2))


def dish_spec(d: float, lam: float, typ: str) -> tuple[float, float]:
    eta = DISH_ETA.get(typ, 0.55)
    return 70 * lam / d, 10 * math.log10(eta * (math.pi * d / lam) ** 2)


def own_antenna(st: EmeStation) -> tuple[float, float]:
    """(Gewinn dBi, Keulenbreite °)."""
    lam = CLIGHT / (BANDS[st.band].f * 1e6)
    if st.ant_typ == "dish":
        hp, g = dish_spec(st.spiegel_d, lam, st.spiegel_typ)
        return g, hp
    hp, g = yagi_spec(st.elemente)
    stack = 10 * math.log10(st.stapel) - (0.3 if st.stapel > 1 else 0)
    return g + stack, hp / math.sqrt(st.stapel)


def ground_coupling(elev: float, st: EmeStation) -> float:
    e = max(elev, 0)
    if st.ant_typ == "dish":
        if st.spiegel_typ == "off":
            return 0.055 * math.exp(-e / 6) + 0.012
        if st.spiegel_typ == "mesh":
            return 0.130 * math.exp(-e / 7) + 0.045
        return 0.095 * math.exp(-e / 6) + 0.030
    return 0.200 * math.exp(-e / 8) + 0.080


# --- Rauschen und Atmosphäre -----------------------------------------------------------------------
def t_gal408(l: float, b: float) -> float:
    dl = abs(wrap180(l))
    core = math.exp(-(dl / 32) ** 2)
    amp = 34 + 178 * core
    bw = 8 + 6 * (1 - core)
    return 15 + amp * math.exp(-(b / bw) ** 2)


def t_sky(f_mhz: float, ra: float, dec: float) -> float:
    l, b = eq_to_gal(ra, dec)
    return t_gal408(l, b) * (f_mhz / 408) ** -2.55 + 2.725


CLOUD_L = 0.4


def cloud_zenith(st: EmeStation) -> float:
    return 0.50 * (BANDS[st.band].f / 1000 / 10) ** 1.95 * CLOUD_L if st.wolken else 0.0


def airmass(elev: float) -> float:
    if elev <= -1:
        return 40.0
    h = max(elev, 0)
    return 1 / (_s(h) + 0.50572 * (h + 6.07995) ** -1.6364)


# --- Funkbilanz ---------------------------------------------------------------------------------------
@dataclass
class Bilanz:
    path_db: float
    fspl_one: float
    am: float
    atm_db: float
    cloud_db: float
    sky: float
    t_gnd: float
    t_moon: float
    t_sys: float
    t_sys_dx: float
    snr: float
    snr_rx: float
    snr_tx: float
    eirp: float
    gain: float
    hpbw: float
    g_dx: float
    p_dx: float
    degr: float
    noise: float


def link_budget(mo: Mond, st: EmeStation) -> Bilanz:
    b = BANDS[st.band]
    lam = CLIGHT / (b.f * 1e6)
    gain, hpbw = own_antenna(st)
    echo = st.gegen == "echo"
    g_dx = gain if echo else DXREF[st.gegen]["g"][st.band]
    p_dx = st.leistung_w if echo else DXREF[st.gegen]["p"][st.band]
    dm = mo.dist * 1000
    sigma = 0.065 * math.pi * (RMOON * 1000) ** 2
    path_db = 10 * math.log10(64 * math.pi ** 3 * dm ** 4 / (lam * lam * sigma))
    fspl_one = 20 * math.log10(4 * math.pi * dm / lam)
    am = airmass(mo.alt)
    cld_z = cloud_zenith(st)
    atm1 = (b.atm_z + cld_z) * am
    cld1 = cld_z * am
    atm_db = 2 * atm1
    t_atm = 275 * (1 - 10 ** (-atm1 / 10))
    sky = t_sky(b.f, mo.ra, mo.dec)
    t_gnd = T0 * ground_coupling(mo.alt, st)
    moon_frac = clamp((0.52 / max(hpbw, 0.05)) ** 2, 0, 1)
    t_moon = 210 * moon_frac
    t_ant = sky + t_gnd + t_atm + t_moon
    lrx = 10 ** (st.kabel_rx / 10)
    t_rx = T0 * (10 ** (st.nf / 10) - 1)
    t_sys = t_ant / lrx + T0 * (1 - 1 / lrx) + t_rx
    eirp = 10 * math.log10(st.leistung_w) - st.kabel_tx + gain
    noise = 10 * math.log10(KB * t_sys * 2500)
    gc_dx = 0.05 if st.gegen in ("l", "m") else 0.09
    t_sys_dx = t_sys if echo else sky + t_atm + T0 * gc_dx + t_moon + T0 * (10 ** (0.30 / 10) - 1)
    noise_dx = 10 * math.log10(KB * t_sys_dx * 2500)
    prx_rx = 10 * math.log10(p_dx) - 0.6 + g_dx + gain - path_db - atm_db - st.pol
    prx_tx = eirp + g_dx - path_db - atm_db - st.pol
    snr_rx, snr_tx = prx_rx - noise, prx_tx - noise_dx
    sky_min = 15 * (b.f / 408) ** -2.55 + 2.725
    t_ant_best = sky_min + T0 * ground_coupling(90, st) + 275 * (1 - 10 ** (-b.atm_z / 10)) + t_moon
    t_sys_best = t_ant_best / lrx + T0 * (1 - 1 / lrx) + t_rx
    degr = 40 * math.log10(mo.dist / 356500) + 10 * math.log10(t_sys / t_sys_best)
    return Bilanz(path_db, fspl_one, am, atm_db, 2 * cld1, sky, t_gnd + t_atm, t_moon, t_sys, t_sys_dx,
                  min(snr_rx, snr_tx), snr_rx, snr_tx, eirp, gain, hpbw, g_dx, p_dx, degr, noise)


# --- Schwund -------------------------------------------------------------------------------------------
FADE_TDIT = 0.10
_LANCZOS = (676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905,
            -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7)


def ln_gamma(z: float) -> float:
    if z < 0.5:
        return math.log(math.pi / math.sin(math.pi * z)) - ln_gamma(1 - z)
    z -= 1
    x = 0.99999999999980993
    for i, g in enumerate(_LANCZOS):
        x += g / (z + i + 1)
    t = z + 7.5
    return 0.5 * math.log(2 * math.pi) + (z + 0.5) * math.log(t) - t + math.log(x)


def gamma_p(a: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x < a + 1:
        ap, s = a, 1 / a
        de = s
        for _ in range(400):
            ap += 1
            de *= x / ap
            s += de
            if abs(de) < abs(s) * 1e-14:
                break
        return s * math.exp(-x + a * math.log(x) - ln_gamma(a))
    b = x + 1 - a
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 400):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = d if abs(d) >= 1e-300 else 1e-300
        c = b + an / c
        c = c if abs(c) >= 1e-300 else 1e-300
        d = 1 / d
        de = d * c
        h *= de
        if abs(de - 1) < 1e-14:
            break
    return 1 - math.exp(-x + a * math.log(x) - ln_gamma(a)) * h


def gamma_quantile(a: float, p: float) -> float:
    lo, hi = 0.0, max(2 * a, 10)
    while gamma_p(a, hi) < p:
        hi *= 2
    for _ in range(60):
        m = (lo + hi) / 2
        if gamma_p(a, m) < p:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def coh_time(spread: float) -> float:
    return 1 / (math.pi * spread) if spread > 1e-9 else 1e6


@dataclass
class Schwund:
    tau: float
    db: float
    n: float = 0.0              # digital: Stichproben je Durchgang
    per_dit: float = 0.0        # CW
    looks: float = 0.0
    lvl: float = 0.0
    rasp: float = 0.0
    regime: str = ""

    def p_of(self, margin: float) -> float | None:
        if self.n <= 0:
            return None
        return 1 - gamma_p(self.n, self.n * 10 ** (-margin / 10))


def fade_digital(spread: float, tr: float) -> Schwund:
    tau = coh_time(spread)
    n = 1 + tr / tau
    med = gamma_quantile(n, 0.5) / n
    return Schwund(tau, -10 * math.log10(med), n=n)


def fade_cw(spread: float, t_call: float) -> Schwund:
    tau = coh_time(spread)
    per_dit = FADE_TDIT / tau
    looks = max(t_call / tau, 1)
    a = max(1, per_dit)
    q = clamp(0.5 / (1 + 0.35 * math.log(looks)), 0.12, 0.5)
    lvl = gamma_quantile(a, 1 - q) / a
    rasp = 4 * math.log10(per_dit) if per_dit > 1 else 0
    regime = "zerhackt" if per_dit > 1 else ("steht still" if looks < 4 else "Spitzen nutzbar")
    return Schwund(tau, -10 * math.log10(lvl) + rasp, per_dit=per_dit, looks=looks, lvl=lvl, rasp=rasp,
                   regime=regime)


@dataclass
class Bewertung:
    info: ModusInfo
    thr: float
    penalty: float
    ratio: float
    dead: bool
    margin_awgn: float
    margin: float
    fade: Schwund
    p_seq: float | None


def mode_eval(mid: str, snr: float, spread: float) -> Bewertung:
    m = mode_info(mid)
    ratio = spread / m.sp
    penalty = 4 * math.log10(ratio) if ratio > 1 else 0
    thr = m.thr + penalty
    margin = snr - thr
    fade = fade_cw(spread, 60) if m.cw else fade_digital(spread, m.tr or 60)
    p = fade.p_of(margin)
    return Bewertung(m, thr, penalty, ratio, ratio > 10, margin, margin - fade.db, fade,
                     None if p is None else clamp(p, 0, 1))


def recommend_mode(spread: float, band: int) -> str:
    order = ["60A", "60B", "60C", "60D", "60E", "120E"]
    best = BANDS[band].sub
    start = max(0, order.index(best) if best in order else 0)
    for mid in order[start:]:
        best = mid
        if spread <= 2 * mode_info(mid).sp:
            break
    return best


def urteil(margin: float, dead: bool, sichtbar: bool) -> tuple[str, str]:
    if not sichtbar:
        return "Mond nicht arbeitbar", "Unter Horizont oder hinter Hindernissen"
    if dead:
        return "Spreizung zu groß", "Submode mit größerem Tonabstand wählen"
    if margin >= 10:
        return "Ausgezeichnet", "Große Reserve – auch CW-Versuche lohnen"
    if margin >= 6:
        return "Sehr gut", "Sichere Dekodierung, auch im Schwund"
    if margin >= 2:
        return "Gut", "Dekodierung wahrscheinlich"
    if margin >= 0:
        return "Grenzwertig", "Etwa jeder zweite Durchgang – Geduld nötig"
    if margin >= -4:
        return "Knapp zu wenig", "Mit AP-Dekodierung oder längerem T/R möglich"
    return "Nicht ausreichend", "Mehr Gewinn, Leistung oder empfindlichere Betriebsart"


def marge_farbe(m: float) -> str:
    return "#57e389" if m >= 6 else "#a8e05f" if m >= 2 else "#f2a54a" if m >= 0 else "#ff9d6b" if m >= -4 \
        else "#ff7b6b"


# --- Zustand zu einem Zeitpunkt ------------------------------------------------------------------------
@dataclass
class Zustand:
    jd: float
    mond: Mond
    sonne: dict
    range_rate: float        # m/s
    doppler: float           # Hz, eigenes Echo
    delay: float             # s
    lib_rad: float
    lib_deg_h: float
    spread: float            # Hz
    bilanz: Bilanz
    modus_id: str
    bewertung: Bewertung
    sonnenabstand: float
    gal: tuple[float, float]
    sichtbar: bool


def _spread(f_mhz: float, lib: float) -> float:
    return 0.4 * f_mhz * 1e6 * lib * RMOON * 1000 / CLIGHT


def zustand(t_unix: float, lat: float, lon: float, st: EmeStation) -> Zustand:
    jd = jd_aus_unix(t_unix)
    mo = moon_topo(jd, lat, lon)
    su = sun_topo(jd, lat, lon)
    dt = 30 / 86400
    m0, m1 = moon_topo(jd - dt, lat, lon), moon_topo(jd + dt, lat, lon)
    rr = (m1.dist - m0.dist) * 1000 / 60
    f_hz = BANDS[st.band].f * 1e6
    lib = libration_rate(jd, lat, lon)
    sp = _spread(BANDS[st.band].f, lib)
    lb = link_budget(mo, st)
    mid = recommend_mode(sp, st.band) if st.modus == "auto" else st.modus
    me = mode_eval(mid, lb.snr, sp)
    sep = math.acos(clamp(_s(mo.alt) * _s(su["alt"]) + _c(mo.alt) * _c(su["alt"]) * _c(mo.az - su["az"]), -1, 1))
    return Zustand(jd, mo, su, rr, -2 * rr / CLIGHT * f_hz, 2 * mo.dist * 1000 / CLIGHT, lib, lib * R2D * 3600, sp,
                   lb, mid, me, sep * R2D, eq_to_gal(mo.ra, mo.dec), mo.alt > st.horizont)


def doppler_hz(t_unix: float, lat: float, lon: float, f_hz: float, dx: tuple[float, float] | None = None) -> float:
    """Doppler auf f: eigenes Echo (dx None) oder Weg zur Gegenstation (Summe der Entfernungsänderungen)."""
    jd = jd_aus_unix(t_unix)
    dt = 30 / 86400

    def rate(la: float, lo: float) -> float:
        return (moon_topo(jd + dt, la, lo).dist - moon_topo(jd - dt, la, lo).dist) * 1000 / 60
    r_hier = rate(lat, lon)
    r_dort = rate(*dx) if dx else r_hier
    return -(r_hier + r_dort) / CLIGHT * f_hz


def versatz(art: str, t_unix: float, lat: float, lon: float, f_hz: float,
            dx: tuple[float, float] | None = None) -> tuple[float, float]:
    """(RX-Versatz, TX-Versatz) in Hz für die Doppler-Nachführung.

    „echo“: RX um den Echo-Doppler verschoben, TX nominal. „dx“: der Weg zur Gegenstation verschiebt um D; TX wird
    um −D vorab korrigiert (kommt dort nominal an), RX um +D nachgeführt (ihr nominales Signal erscheint hier
    nominal). „aus“ oder „dx“ ohne Gegenstation: (0, 0).
    """
    if art == "echo":
        return doppler_hz(t_unix, lat, lon, f_hz), 0.0
    if art == "dx" and dx is not None:
        d = doppler_hz(t_unix, lat, lon, f_hz, dx)
        return d, -d
    return 0.0, 0.0


# --- Mondfenster -------------------------------------------------------------------------------------
@dataclass
class Probe:
    t: float
    alt: float
    az: float
    snr: float
    margin: float
    degr: float
    sichtbar: bool
    dx_alt: float | None = None


def probe(t: float, lat: float, lon: float, st: EmeStation, dx: tuple[float, float] | None = None) -> Probe:
    jd = jd_aus_unix(t)
    mo = moon_topo(jd, lat, lon)
    sp = _spread(BANDS[st.band].f, libration_rate(jd, lat, lon))
    lb = link_budget(mo, st)
    me = mode_eval(recommend_mode(sp, st.band) if st.modus == "auto" else st.modus, lb.snr, sp)
    dx_alt = moon_topo(jd, dx[0], dx[1]).alt if dx else None
    sichtbar = mo.alt > st.horizont and (dx_alt is None or dx_alt > 0)
    return Probe(t, mo.alt, mo.az, lb.snr, me.margin, lb.degr, sichtbar, dx_alt)


def fenster(t_mitte: float, lat: float, lon: float, st: EmeStation, dx: tuple[float, float] | None = None,
            n: int = 97, spanne_h: float = 24.0) -> list[Probe]:
    t0 = t_mitte - spanne_h / 2 * 3600
    return [probe(t0 + i * spanne_h * 3600 / (n - 1), lat, lon, st, dx) for i in range(n)]


def bestes(proben: list[Probe]) -> Probe | None:
    vis = [p for p in proben if p.sichtbar]
    if not vis:
        return None
    mx, mn = max(p.margin for p in vis), min(p.margin for p in vis)
    tol = clamp(0.15 * (mx - mn), 0.05, 0.3)
    return next(p for p in vis if p.margin >= mx - tol)


def bestes_voraus(t: float, lat: float, lon: float, st: EmeStation, stunden: float = 24,
                  dx: tuple[float, float] | None = None) -> Probe | None:
    schritt = 600
    n = round(stunden * 3600 / schritt) + 1
    return bestes([probe(t + i * schritt, lat, lon, st, dx) for i in range(n)])


def gemeinsam_erreichbar(t: float, welt: list) -> list[tuple[str, str, float]]:
    """DXCC-Gebiete (Präfix, Name, beste Mondhöhe), in denen der Mond über dem Horizont steht."""
    sub = sub_lunar(jd_aus_unix(t))
    aus = []
    for name, pfx, ringe in welt:
        best = -90.0
        for ring in ringe:
            schritt = max(1, len(ring) // 8)
            punkte = list(ring[::schritt]) + ([ring[-1]] if ring else [])
            for lo, la in punkte:
                best = max(best, elev_at(la, lo, sub))
        if best > 0:
            aus.append((pfx or name, name, best))
    aus.sort(key=lambda x: -x[2])
    return aus
