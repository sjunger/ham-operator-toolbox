"""Sporadic-E: Geometrie eines Sprungs über die E-Schicht und Abschätzung der kritischen Frequenz foEs aus
Empfangsberichten.

Modell: Kugelerde (R = 6371 km), dünne reflektierende Schicht in h = 110 km. Für die Bodenentfernung d gilt der
halbe Zentriwinkel θ = d/(2R); Erhebungswinkel β mit tan β = (cos θ − R/(R+h)) / sin θ; Einfallswinkel an der
Schicht sin φ = R·cos β/(R+h). Nach dem Sekantengesetz reflektiert die Schicht Frequenzen bis f = foEs·sec φ.
Wer eine Station in d km auf f MHz hört, weiß also: foEs ≥ f·cos φ. Umgekehrt ist die höchste Frequenz für einen
Sprung über die größtmögliche Entfernung (β = 0, ≈ 2340 km) foEs·5,3.

Saison und Tageszeit sind eine grobe Klimatologie für mittlere Breiten der Nordhalbkugel (Hauptsaison Mai bis
August mit Maximum Ende Juni, kleiner Nebengipfel um die Jahreswende; tagsüber Gipfel am Vormittag und am frühen
Abend Ortszeit) – ein Hinweis, keine Vorhersage.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

R_KM = 6371.0
H_KM = 110.0
EIN_SPRUNG_MIN_KM = 900.0      # darunter: sehr steiler Einfall, nur bei hoher foEs (short skip)


def max_sprung_km(h_km: float = H_KM) -> float:
    """Größte Entfernung eines Sprungs (Abstrahlung flach am Horizont)."""
    return 2 * R_KM * math.acos(R_KM / (R_KM + h_km))


EIN_SPRUNG_MAX_KM = max_sprung_km()


def winkel(d_km: float, h_km: float = H_KM) -> tuple[float, float]:
    """(Erhebungswinkel β, Einfallswinkel φ) in Grad für einen Sprung über d km (d > 0)."""
    d = min(max(d_km, 1.0), max_sprung_km(h_km))
    theta = d / (2 * R_KM)
    beta = math.atan2(math.cos(theta) - R_KM / (R_KM + h_km), math.sin(theta))
    phi = math.asin(min(1.0, R_KM * math.cos(beta) / (R_KM + h_km)))
    return math.degrees(beta), math.degrees(phi)


def sprung_faktor(d_km: float, h_km: float = H_KM) -> float:
    """sec φ: Verhältnis der höchsten übertragbaren Frequenz zu foEs für einen Sprung über d km."""
    return 1.0 / math.cos(math.radians(winkel(d_km, h_km)[1]))


def foes_mindestens(f_mhz: float, d_km: float) -> float:
    """Untergrenze für foEs, wenn auf f MHz über d km (ein Sprung) empfangen wurde."""
    return f_mhz / sprung_faktor(d_km)


def muf(foes_mhz: float, d_km: float = EIN_SPRUNG_MAX_KM) -> float:
    return foes_mhz * sprung_faktor(d_km)


def foes_fuer(f_mhz: float, d_km: float = EIN_SPRUNG_MAX_KM) -> float:
    """foEs, die mindestens nötig ist, damit f MHz über d km reflektiert werden."""
    return f_mhz / sprung_faktor(d_km)


def sprungart(d_km: float) -> str:
    if d_km < EIN_SPRUNG_MIN_KM:
        return "kurz"
    if d_km <= EIN_SPRUNG_MAX_KM:
        return "1 Sprung"
    if d_km <= 2 * EIN_SPRUNG_MAX_KM:
        return "2 Sprünge"
    return "mehrfach"


#: Mittenfrequenzen der Bänder, die für Sporadic-E in Frage kommen (MHz)
BAENDER = {"10 m": 28.1, "6 m": 50.3, "4 m": 70.1, "2 m": 144.2}


# --- Klimatologie --------------------------------------------------------------------------------
def saison(t: float | None = None, breite: float = 50.0) -> float:
    """Relative Häufigkeit 0 … 1 nach Jahreszeit (Nordhalbkugel; Südhalbkugel um ein halbes Jahr verschoben)."""
    t = time.time() if t is None else t
    tag = time.gmtime(t).tm_yday
    if breite < 0:
        tag = (tag + 182) % 365
    def gipfel(mitte: float, breite_d: float) -> float:
        a = min(abs(tag - mitte), 365 - abs(tag - mitte))
        return math.exp(-0.5 * (a / breite_d) ** 2)
    return min(1.0, gipfel(177, 32) + 0.25 * gipfel(360, 14))


def tageszeit(t: float | None = None, laenge: float = 10.0) -> float:
    """Relative Häufigkeit 0 … 1 nach Ortszeit (Gipfel um 10 und 19 Uhr, nachts gering)."""
    t = time.time() if t is None else t
    stunde = (time.gmtime(t).tm_hour + time.gmtime(t).tm_min / 60 + laenge / 15) % 24
    def gipfel(mitte: float, b: float) -> float:
        a = min(abs(stunde - mitte), 24 - abs(stunde - mitte))
        return math.exp(-0.5 * (a / b) ** 2)
    return min(1.0, 0.1 + gipfel(10.5, 2.2) + 0.8 * gipfel(19.0, 2.0))


def aussicht(t: float | None = None, breite: float = 50.0, laenge: float = 10.0) -> str:
    s, z = saison(t, breite), tageszeit(t, laenge)
    w = s * z
    stufe = "good" if w > 0.5 else "possible" if w > 0.2 else "low" if w > 0.05 else "hardly"
    return f"{stufe} (season {s:.0%}, time of day {z:.0%})"


# --- Auswertung von Empfangsberichten ------------------------------------------------------------
@dataclass
class Bericht:
    t: float
    station: str
    locator: str
    snr: int
    f_mhz: float
    km: float
    richtung: float
    mitte_lat: float
    mitte_lon: float

    @property
    def foes(self) -> float:
        # unter 900 km eher Troposphäre (oder sehr steiles Es): keine Aussage; über einem Sprung zwei Sprünge
        if self.km < EIN_SPRUNG_MIN_KM:
            return 0.0
        if self.km <= EIN_SPRUNG_MAX_KM:
            return foes_mindestens(self.f_mhz, self.km)
        if self.km <= 2 * EIN_SPRUNG_MAX_KM:
            return foes_mindestens(self.f_mhz, self.km / 2)
        return 0.0


@dataclass
class Oeffnung:
    anzahl: int
    foes: float               # größte Untergrenze aus den Berichten
    muf: float                # höchste Frequenz über den größten Sprung
    richtung: float | None    # mittlere Richtung (vektoriell)
    bereich: tuple[float, float] | None   # kleinste/größte Entfernung
    offen: list[str]          # Bänder, die nach der Abschätzung über einen ganzen Sprung gehen


def auswerten(berichte: list[Bericht], jetzt: float | None = None, fenster_s: float = 900) -> Oeffnung:
    """Berichte der letzten `fenster_s` Sekunden zwischen 900 km und zwei Sprüngen zu einer Öffnung zusammenfassen."""
    jetzt = time.time() if jetzt is None else jetzt
    es = [b for b in berichte if jetzt - b.t <= fenster_s and EIN_SPRUNG_MIN_KM <= b.km <= 2 * EIN_SPRUNG_MAX_KM]
    if not es:
        return Oeffnung(0, 0.0, 0.0, None, None, [])
    foes = max(b.foes for b in es)
    sx = sum(math.sin(math.radians(b.richtung)) for b in es)
    cx = sum(math.cos(math.radians(b.richtung)) for b in es)
    richtung = math.degrees(math.atan2(sx, cx)) % 360
    m = muf(foes)
    offen = [n for n, f in BAENDER.items() if f <= m]
    return Oeffnung(len(es), foes, m, richtung, (min(b.km for b in es), max(b.km for b in es)), offen)
