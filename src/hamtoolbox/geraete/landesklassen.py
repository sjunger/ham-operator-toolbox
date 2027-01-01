"""Sendegrenzen für Funkamateure im eigenen Land außerhalb Deutschlands: nationale Klassen mit ihren Bändern.

Quellen (gelesen am 01.01.2027):
* USA: 47 CFR 97.301 (Bänder je Klasse, Spalte ITU-Region 2, Stand 14.01.2026), 97.305 (Aussendungsarten) und 97.307(f).
  219–220 MHz fehlt (nur Punkt-zu-Punkt mit Anmeldung, 97.303/97.305(f)(13)).
* Kanada: ISED RBR-4, Anhang I. 220–222 MHz fehlt (nur in Ausnahmefällen).
* Australien: Radiocommunications (Amateur Stations) Class Licence 2023 (F2023L01648), Anhang 2, Tabellen A–C. Wo eine
  größere Bandbreite nur mit begrenzter Leistungsdichte erlaubt ist, gilt hier die Bandbreite ohne diese Auflage.
* Japan: Klassen aus der Verordnung zum Funkgesetz (電波法施行令, 413CO0000000245) Artikel 3; Nutzung je Abschnitt aus der
  Bekanntmachung des Ministeriums 令和5年総務省告示第80号, zuletzt geändert durch 令和7年告示第259号 (Übersicht
  soumu.go.jp/main_content/001040318.pdf). 135/472 kHz: 200 Hz nach dem JARL-Bandplan vom 17.07.2025 (Übersicht des
  Ministeriums: 500 Hz). Engere freiwillige Absprachen der JARL sind nicht hinterlegt. Abschnitte nur für Satelliten,
  EME oder Relais kann die App nicht erkennen (Hinweis statt Sperre); AM-Sprechfunk bis 6 kHz ist nicht vorgesehen.
* Vereinigtes Königreich: Ofcom, Amateur Radio Wireless Telegraphy Licence Conditions Booklet (OFW611) vom 21.02.2024,
  Anhang 1, Tabellen A bis C; gelesen als Kopie im Lizenzarchiv wiki.oarc.uk, weil ofcom.org.uk Abrufe sperrt.
  Tabelle A und B nennen „10000 to 10150 kHz“, Tabelle C 10,10: hier gilt 10,10. 24,05–24,15 GHz fehlt (nur mit
  schriftlicher Erlaubnis), 10,475–10,5 GHz auch (nur Satellit).
* CEPT-Entsprechung der Klassen: T/R 61-01 (Anhang 2 Februar 2024, Anhang 4 Oktober 2024) und für Novizen
  ECC/REC/(05)06 (USA: General); Japan steht dort nicht.
Leistungsgrenzen: `leistungsgrenzen` (Anzeige und Warnung, keine Sperre).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache

KURZ_SPRACHE = {"sprache": "voice", "digital": "digimodes", "bild": "images", "cw": "CW", "tv": "television",
                "fmtv": "television", "fmdv": "digital voice"}
ALLE = frozenset(KURZ_SPRACHE)
CW = frozenset({"cw"})
DATEN = frozenset({"cw", "digital"})
TON_BILD = ALLE - {"digital"}            # „phone, image“; CW geht überall


@dataclass(frozen=True)
class Zeile:
    von: int
    bis: int
    bandbreite_hz: float | None = None
    arten: frozenset = ALLE
    mehr_als_hz: float = 0.0             # nur breitere Aussendungen (Japan)


@dataclass(frozen=True)
class Klasse:
    name: str                            # Name in Landessprache bzw. Englisch, auch Teil der Kennung
    zeilen: tuple[Zeile, ...]
    cept: str = ""                       # entsprechende CEPT-Klasse im Ausland („A“, „E“ = Novize oder keine)


@dataclass(frozen=True)
class Landesrecht:
    name: str
    quelle: str
    klassen: tuple[Klasse, ...]          # höchste Klasse zuerst
    hinweis: str = ""


def _m(*bereiche, bw: float | None = None, arten: frozenset = ALLE) -> tuple[Zeile, ...]:
    """Bereiche in MHz."""
    return tuple(Zeile(round(a * 1e6), round(b * 1e6), bw, arten) for a, b in bereiche)


def _schnitt(a: tuple[Zeile, ...], b: tuple[Zeile, ...]) -> tuple[Zeile, ...]:
    return tuple(Zeile(max(x.von, y.von), min(x.bis, y.bis), y.bandbreite_hz, x.arten & y.arten)
                 for x in a for y in b if max(x.von, y.von) < min(x.bis, y.bis) and x.arten & y.arten)


# --- USA -------------------------------------------------------------------------------------------------------------
_US_KANAELE = tuple((f - 0.0014, f + 0.0014) for f in (5.332, 5.348, 5.373, 5.405))
_US_ARTEN = (                            # 97.305(c), Region 2; CW überall (97.305(a))
    _m((1.8, 2.0), (28.0, 29.7), (0.1357, 0.1378), (0.472, 0.479), (3.5, 4.0), (7.0, 7.3), (10.1, 10.15), (14.0, 14.35),
       (18.068, 18.168), (21.0, 21.45), (24.89, 24.99), (50.0, 54.0), (144.0, 148.0), (222.0, 225.0), arten=CW)
    + _m((0.1357, 0.1378), (0.472, 0.479), arten=frozenset({"digital"}), bw=1_000)
    + _m((1.8, 2.0), (3.5, 3.6), (7.0, 7.125), (10.1, 10.15), (14.0, 14.15), (18.068, 18.11), (21.0, 21.2), (24.89, 24.93),
         (28.0, 28.3), arten=frozenset({"digital"}), bw=2_800)
    + _m((0.1357, 0.1378), (0.472, 0.479), (1.8, 2.0), (3.6, 4.0), (7.125, 7.3), (14.15, 14.35), (18.11, 18.168), (21.2, 21.45),
         (24.93, 24.99), (28.3, 29.7), arten=TON_BILD - CW)
    + _m((5.3515, 5.3665), *_US_KANAELE, arten=frozenset({"cw", "digital", "sprache"}), bw=2_800)
    + _m((50.1, 54.0), (144.1, 148.0), arten=frozenset({"digital"}), bw=20_000)
    + _m((50.1, 54.0), (144.1, 148.0), (222.0, 225.0), (420.0, 450.0), arten=TON_BILD)
    + _m((222.0, 225.0), (420.0, 450.0), arten=frozenset({"digital"}), bw=100_000)
    + _m((902.0, 928.0), (1240.0, 1300.0), (2300.0, 2310.0), (2390.0, 2450.0), (5650.0, 5925.0), (10000.0, 10500.0)))
_US_UKW = _m((50, 54), (144, 148), (222, 225), (420, 450), (902, 928), (1240, 1300), (2300, 2310), (2390, 2450),
             (5650, 5925), (10000, 10500))
_US_TIEF = _m((0.1357, 0.1378), (0.472, 0.479), (1.8, 2.0), (5.3515, 5.3665), *_US_KANAELE, (10.1, 10.15),
              (18.068, 18.168), (24.89, 24.99), (28.0, 29.7))
_US_ANFAENGER = (_m((3.525, 3.6), (7.025, 7.125), (21.025, 21.2), arten=CW) + _m((28.0, 28.3), arten=DATEN)
                 + _m((28.3, 28.5), arten=frozenset({"cw", "sprache"})))      # 97.307(f)(9), (10)


def _us(name: str, kw: tuple[Zeile, ...], cept: str = "") -> Klasse:
    return Klasse(name, _schnitt(kw, _US_ARTEN), cept)


_USA = Landesrecht("USA", "47 CFR 97.301 and 97.305", (
    _us("Amateur Extra", _US_TIEF + _US_UKW + _m((3.5, 4.0), (7.0, 7.3), (14.0, 14.35), (21.0, 21.45)), "A"),
    _us("Advanced", _US_TIEF + _US_UKW + _m((3.525, 3.6), (3.7, 4.0), (7.025, 7.3), (14.025, 14.15), (14.175, 14.35),
                                            (21.025, 21.2), (21.225, 21.45)), "A"),
    _us("General", _US_TIEF + _US_UKW + _m((3.525, 3.6), (3.8, 4.0), (7.025, 7.125), (7.175, 7.3), (14.025, 14.15),
                                           (14.225, 14.35), (21.025, 21.2), (21.275, 21.45)), "E"),
    _us("Technician", _US_UKW + _US_ANFAENGER),
    _us("Novice", _US_ANFAENGER + _m((222, 225), (1270, 1295))),
))

# --- Kanada ----------------------------------------------------------------------------------------------------------
_CA_UKW = (_m((50, 54), (144, 148), bw=30_000) + _m((219, 220), (222, 225), bw=100_000)
           + _m((430, 450), (902, 928), bw=12_000_000)
           + _m((1240, 1300), (2300, 2450), (3300, 3500), (5650, 5925), (10000, 10500)))
_CA_KW = (_m((0.1357, 0.1378), bw=100) + _m((0.472, 0.479), (10.1, 10.15), bw=1_000)
          + _m((1.8, 2.0), (3.5, 4.0), (7.0, 7.3), (14.0, 14.35), (18.068, 18.168), (21.0, 21.45), (24.89, 24.99), bw=6_000)
          + _m((5.3515, 5.3665), *_US_KANAELE, bw=2_800) + _m((28.0, 29.7), bw=20_000))
_KANADA = Landesrecht("Canada", "ISED RBR-4, Schedule I", (
    Klasse("Advanced", _CA_KW + _CA_UKW, "A"),
    Klasse("Basic with Honours or Morse", _CA_KW + _CA_UKW),
    Klasse("Basic", _CA_UKW),
))

# --- Australien ------------------------------------------------------------------------------------------------------
_AU_A = (_m((3.5, 3.7), (7.0, 7.1), (7.1, 7.3), (21.0, 21.45), bw=8_000) + _m((28.0, 29.7), bw=16_000)
         + _m((144, 148), (430, 450)))
_AU_B = _AU_A + _m((14.0, 14.35), bw=8_000) + _m((50, 52), bw=100_000) + _m((52, 54), (1240, 1300), (2400, 2450), (5650, 5850))
_AU_C = (_AU_B + _m((0.1357, 0.1378), bw=2_100) + _m((0.472, 0.479), bw=3_000)
         + _m((1.8, 1.875), (3.776, 3.8), (10.1, 10.15), (18.068, 18.168), (24.89, 24.99), bw=8_000)
         + _m((2300, 2302), (3300, 3600), (10000, 10500)))
_AUSTRALIEN = Landesrecht("Australia", "Amateur Stations Class Licence 2023, Schedule 2", (
    Klasse("Advanced", _AU_C, "A"), Klasse("Standard", _AU_B), Klasse("Foundation", _AU_A)))

# --- Japan -----------------------------------------------------------------------------------------------------------
_JA_BREIT = frozenset({"sprache", "bild", "tv", "fmtv", "fmdv"})         # „breitbandig: Telegrafie, Telefonie, Bild“
_JA = tuple(sorted(
    _m((0.1357, 0.1378), (0.472, 0.479), bw=200)
    + _m((0.1357, 0.1378), (0.472, 0.479), (1.9075, 1.9125), bw=500, arten=CW) + _m((1.9075, 1.9125), bw=500, arten=ALLE - CW)
    + _m((1.8, 1.83), (3.5, 3.53), (7.0, 7.03), (10.1, 10.12), (14.0, 14.07), (18.068, 18.08), (21.0, 21.07), (24.89, 24.9),
         (28.0, 28.07), (430.0, 430.1), arten=CW)
    + _m((10.12, 10.15), (50.0, 50.07), bw=2_000)
    + _m((1.83, 1.875), (3.53, 3.58), (3.599, 3.612), (3.662, 3.687), (3.702, 3.716), (3.745, 3.77), (3.791, 3.805),
         (7.03, 7.2), (14.07, 14.35), (18.08, 18.168), (21.07, 21.45), (24.9, 24.99), (28.07, 29.0), (50.07, 51.0),
         (144.0, 144.5), (430.1, 430.7), bw=3_000)
    + tuple(Zeile(z.von, z.bis, None, _JA_BREIT, 3_000) for z in _m((144.7, 145.65), (431.4, 431.9), (432.1, 434.0)))
    + _m((29.0, 29.7), (51.0, 54.0), (144.5, 144.7), (145.65, 146.0), (430.7, 431.4), (431.9, 432.1), (434.0, 440.0),
         (1260, 1300), (2400, 2450), (5650, 5850), (10000, 10250), (10450, 10500)), key=lambda z: (z.von, z.bis)))
_JAPAN = Landesrecht("Japan", "MIC Notice 80/2023, 2025 edition", (
    Klasse("1st Class", _JA), Klasse("2nd Class", _JA),
    Klasse("3rd Class", tuple(z for z in _JA if z.bis <= 8_000_000 or z.von >= 18_000_000)),
    Klasse("4th Class", tuple(replace(z, arten=z.arten - CW) for z in _JA
                              if (z.bis <= 8_000_000 or z.von >= 21_000_000) and z.arten - CW))),
    "use the segments for satellites, EME and repeaters for that purpose only (not checked)")


# --- Vereinigtes Königreich --------------------------------------------------------------------------------------------
def _uk() -> Landesrecht:
    from hamtoolbox.geraete import gastland
    voll = tuple(Zeile(a, b) for a, b in gastland.baender("G", "A") or ())
    voll = tuple(z for z in voll if z.von != 24_050_000_000)             # nur mit schriftlicher Erlaubnis
    mittel = tuple(z for z in voll if not (z.von == 472_000 or 5_000_000 < z.von < 6_000_000))
    grund = tuple(z for z in mittel if z.bis <= 440_000_000 or 10_000_000_000 <= z.von < 10_500_000_000)
    return Landesrecht("United Kingdom", "Ofcom OFW611, 2024", (
        Klasse("Full", voll, "A"), Klasse("Intermediate", mittel), Klasse("Foundation", grund + _m((2400, 2450), (5650, 5680), (5755, 5765), (5820, 5830)))),
        "431–432 MHz is blocked within 100 km of Charing Cross, London (checked with your locator)")


#: DXCC-Hauptpräfix → Land mit gemeinsamen Klassen
_FAMILIE = {**{p: "K" for p in ("K", "KL", "KH6", "KP2", "KP4")},
            **{p: "G" for p in ("G", "GD", "GI", "GJ", "GM", "GM/S", "GU", "GW")}, "VE": "VE", "VK": "VK", "JA": "JA"}


def familie(praefix: str | None) -> str:
    p = (praefix or "").upper().lstrip("*")
    return _FAMILIE.get(p, p)


@lru_cache(maxsize=None)
def land(praefix: str | None) -> Landesrecht | None:
    f = familie(praefix)
    return _uk() if f == "G" else {"K": _USA, "VE": _KANADA, "VK": _AUSTRALIEN, "JA": _JAPAN}.get(f)


def kennung(praefix: str, name: str) -> str:
    return f"{familie(praefix)}:{name}"


def auswahl(praefix: str | None) -> list[tuple[str, str]]:
    """Klassen für die Auswahl im Profil: (gespeicherte Kennung, Anzeige)."""
    if familie(praefix) in ("", "DL"):
        return [("A", "Class A"), ("E", "Class E"), ("N", "Class N")]
    r = land(praefix)
    if r is None:
        return [("A", "Full licence (CEPT)"), ("E", "Novice licence (CEPT)")]
    return [(kennung(praefix, k.name), k.name) for k in r.klassen]


def finde(wert: str) -> Klasse | None:
    """Klasse zur gespeicherten Kennung („K:General“); None bei A/E/N oder Unbekanntem."""
    p, trenner, name = (wert or "").partition(":")
    r = land(p) if trenner else None
    return next((k for k in r.klassen if k.name == name), None) if r else None


def passend(praefix: str | None, wert: str) -> str:
    """Kennung, die zur Auswahl des Lands passt: unverändert, wenn vorhanden; „A“ (ältere Einstellungen) → höchste
    Klasse; sonst die niedrigste."""
    kennungen = [k for k, _ in auswahl(praefix)]
    if wert in kennungen:
        return wert
    voll = wert == "A" or (k := finde(wert)) is not None and k.cept == "A"
    return kennungen[0] if voll else kennungen[-1]


def anzeige(wert: str) -> str:
    k = finde(wert)
    return k.name if k else f"Class {wert}"


def im_ausland(wert: str) -> str:
    """Klasse nach CEPT (A, E, N) für Gastbetrieb; „“, wenn für die nationale Klasse nichts belegt ist."""
    k = finde(wert)
    return k.cept if k else wert if wert in ("A", "E", "N") else ""


#: Charing Cross, London (Breite, Länge): 431–432 MHz im Umkreis von 100 km nicht verfügbar (OFW611, Schedule 1)
_CHARING_CROSS = (51.5073, -0.1276)
_LONDON_KM = 100.0


def _abstand_feld_km(locator: str, lat: float, lon: float) -> float:
    """Entfernung vom nächstgelegenen Punkt des Locator-Felds (ein grobes Feld zählt damit vorsichtig)."""
    from hamtoolbox.dienste.standort import entfernung_richtung, maidenhead_to_latlon
    loc = locator.strip()
    mitte_lat, mitte_lon = maidenhead_to_latlon(loc)
    hoch = {2: 10.0, 4: 1.0, 6: 2.5 / 60, 8: 0.25 / 60}[len(loc)] / 2          # halbe Höhe; Breite doppelt so groß
    return entfernung_richtung(lat, lon, min(max(lat, mitte_lat - hoch), mitte_lat + hoch),
                               min(max(lon, mitte_lon - 2 * hoch), mitte_lon + 2 * hoch))[0]


def oertliche_sperre(praefix: str, locator: str, von: float, bis: float) -> str | None:
    """Örtliche Einschränkung am eigenen Standort: UK 431–432 MHz rund um London. Ohne gültigen Locator in England gesperrt."""
    if familie(praefix) != "G" or bis <= 431_000_000 or von >= 432_000_000:
        return None
    from hamtoolbox.dienste.standort import is_maidenhead
    regel = "431–432 MHz is not available within 100 km of Charing Cross, London"
    if not is_maidenhead(locator or ""):
        return f"{regel}: please enter your locator in the profile" if praefix.upper().lstrip("*") == "G" else None
    return f"{regel} (your locator: {locator.strip()})" if _abstand_feld_km(locator, *_CHARING_CROSS) <= _LONDON_KM else None


def grund(praefix: str, wert: str, von: float, bis: float, bandbreite_hz: float, art: str) -> str | None:
    """Warum diese Klasse im eigenen Land nicht senden darf, sonst None."""
    r = land(praefix)
    k = finde(wert if ":" in wert else passend(praefix, wert))
    if r is None or k is None or k not in r.klassen:
        return f"Please choose your licence class for {r.name if r else praefix} in the profile (operator and station)"
    wo = f"{von / 1e6:.6f} MHz"

    def deckt(zeilen) -> bool:
        pos = von
        for z in sorted(zeilen, key=lambda z: z.von):
            if z.von <= pos < z.bis:
                pos = z.bis
        return pos >= bis
    if not deckt(k.zeilen):
        return f"{wo} is not allowed for {k.name} ({r.name}, {r.quelle})"
    passt = [z for z in k.zeilen if art in z.arten]
    if not deckt(passt):
        return f"{wo}: no {KURZ_SPRACHE.get(art, art)} for {k.name} ({r.name}, {r.quelle})"
    if not deckt([z for z in passt if bandbreite_hz > z.mehr_als_hz]):
        return f"{wo}: only emissions wider than 3 kHz here ({r.name}, {r.quelle})"
    if not deckt([z for z in passt if z.bandbreite_hz is None or bandbreite_hz <= z.bandbreite_hz]):
        return f"{wo}: bandwidth {bandbreite_hz / 1e3:g} kHz is too wide here ({r.name}, {r.quelle})"
    return None


def beschreibung(praefix: str, wert: str, hinweis: bool = True) -> str:
    r = land(praefix)
    if r is None:
        return ""
    k = finde(wert if ":" in wert else passend(praefix, wert))
    return f"{r.name}: {k.name if k else '?'} – bands per {r.quelle}" + (f"; {r.hinweis}" if hinweis and r.hinweis else "")
