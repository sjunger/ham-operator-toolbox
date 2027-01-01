"""Sendefreigabe nach Genehmigung und Bandplan (Deutschland, IARU Region 1).

Zwei Tabellen:

* `AFUV`: Frequenzbereiche je Genehmigungsklasse (A, E, N) mit der höchstzulässigen belegten Bandbreite
  nach Anlage 1 der Amateurfunkverordnung (Fassung BGBl. 2024 I Nr. 175).
* `SEGMENTE`: IARU-Region-1-Bandplan (KW: Novi Sad 2020, gültig ab 16.10.2020; UKW/UHF/SHF:
  Novi Sad, Dezember 2020) mit höchster Bandbreite und den Arten von Aussendungen, die das Segment vorsieht.

Arten einer Aussendung (`betriebsarten.art`): "sprache" (Sprechfunk, auch FreeDV), "cw" (Telegrafie, Abstimmträger), "digital" (Schmalband-
Digimodes und MGM wie FT8, PSK31, RTTY), "bild" (SSTV, KG-STV, Fax), "tv" (DATV, AM-ATV) und "fmtv" (FM-ATV;
wie "tv", aber mit der Bandbreitengrenze für FM-Fernsehen).
Der Bandplan ist eine Empfehlung, die Bandbreiten der AFuV sind verbindlich. Zwei Prüfmodi:

* Bandplan (Vorgabe): Art und Bandbreite müssen zum Segment passen.
* Contest: Die Segmentaufteilung ist nur Empfehlung (z. B. Feld-Hell auf den Frequenzen des Feld Hell Club
  im CW-Segment); weiter gesperrt bleiben Baken-, Relais-, FM- und Satelliten-Downlink-Segmente.
  Verbindlich bleiben Bänder, Klasse und Bandbreite nach AFuV.

Der Labor-Modus (Senden nur über Kabel) hebt beides auf.
"""

from __future__ import annotations

from dataclasses import dataclass

KLASSEN = ("A", "E", "N")


@dataclass
class Ort:
    """Wo gesendet wird: Land (DXCC-Hauptpräfix laut Rufzeichen, Gastland bei Präfix wie ON/…) und IARU-Region.
    In Deutschland gilt die AFuV; im Gastland gilt CEPT (Klasse A: T/R 61-01, Klasse E: ECC/REC (05)06) mit den
    Bandgrenzen und dem Bandplan der Region – die Bestimmungen des Gastlands gehen vor. Klasse N hat keine
    CEPT-Entsprechung. Bandpläne: Region 1 hier, Regionen 2 und 3 in `bandplan_regionen`."""
    land: str = "DL"
    region: int = 1
    eigen: bool = False      # Land des eigenen Rufzeichens (kein Gastbetrieb), siehe `landesklassen`
    locator: str = ""        # eigener Standort (Profil), für örtliche Sperren


ORT = Ort()

#: asiatische Länder in IARU-Region 1 (Nahost, Kaukasus, Zentralasien, Russland, Mongolei); DXCC-Hauptpräfix
_ASIEN_REGION1 = {"UA9", "UA0", "UN", "EX", "EY", "EZ", "UK", "JT", "EK", "4J", "4L", "TA", "4X", "JY", "OD", "YK",
                  "YI", "HZ", "9K", "A9", "A7", "A6", "A4", "7O", "5B", "ZC4", "E4"}
#: pazifische Gebiete in Region 2 (Hawaii u. a.)
_OZEANIEN_REGION2 = {"KH6", "KH7K", "KH9"}


def region_aus(praefix: str | None, kontinent: str | None) -> int:
    """IARU-Region zum Land (DXCC-Hauptpräfix, Kontinent aus cty.dat); unbekannt → 1."""
    p, k = (praefix or "").upper().lstrip("*"), (kontinent or "").upper()
    if k in ("NA", "SA"):
        return 2
    if k == "OC":
        return 2 if p in _OZEANIEN_REGION2 else 3
    if k == "AS":
        return 1 if p in _ASIEN_REGION1 else 3
    return 1
#: Regionen, deren IARU-Bandplan hinterlegt ist (sonst nur Empfang)
REGIONEN_MIT_BANDPLAN = (1, 2, 3)


def _segmente():
    if ORT.region in (2, 3):
        from hamtoolbox.geraete import bandplan_regionen
        return bandplan_regionen.SEGMENTE[ORT.region]
    return SEGMENTE


@dataclass(frozen=True)
class Bereich:
    """Zeile der AFuV-Anlage 1: Klassen und höchste belegte Bandbreite (Hz); `tv_hz` für Fernsehen,
    `fm_tv_hz` für FM-Fernsehen, wo die AFuV es gesondert nennt (23 cm: 18 MHz)."""
    von: int
    bis: int
    klassen: str
    bandbreite_hz: float
    tv_hz: float = 0.0
    hinweis: str = ""
    fm_tv_hz: float = 0.0


def _khz(a: float, b: float) -> tuple[int, int]:
    return int(round(a * 1e3)), int(round(b * 1e3))


def _mhz(a: float, b: float) -> tuple[int, int]:
    return int(round(a * 1e6)), int(round(b * 1e6))


#: Anlage 1 AFuV (bis 10,5 GHz; darüber arbeitet HAM Operator Toolbox nicht direkt).
AFUV: tuple[Bereich, ...] = (
    Bereich(*_khz(1810, 2000), "AE", 2_700),
    Bereich(*_khz(3500, 3800), "AE", 2_700),
    Bereich(*_khz(5351.5, 5366.5), "A", 2_700),
    Bereich(*_khz(7000, 7200), "A", 2_700),
    Bereich(*_khz(10100, 10150), "A", 800),
    Bereich(*_khz(14000, 14350), "A", 2_700),
    Bereich(*_khz(18068, 18168), "A", 2_700),
    Bereich(*_khz(21000, 21450), "AE", 2_700),
    Bereich(*_khz(24890, 24990), "A", 2_700),
    Bereich(*_mhz(28, 29), "AEN", 7_000),
    Bereich(*_mhz(29, 29.7), "AEN", 40_000),
    Bereich(*_mhz(50, 52), "A", 12_000),
    Bereich(*_mhz(70.15, 70.2), "A", 12_000,
            hinweis="4 m not in the German amateur radio ordinance (AFuV): only with a valid permit of the Federal Network Agency (class A)"),
    Bereich(*_mhz(144, 146), "AEN", 40_000),
    Bereich(*_mhz(430, 440), "AEN", 2_000_000, 7_000_000),
    Bereich(*_mhz(1240, 1300), "AE", 2_000_000, 7_000_000, fm_tv_hz=18_000_000),
    Bereich(*_mhz(2320, 2450), "AE", 10_000_000, 20_000_000),
    Bereich(*_mhz(3400, 3475), "AE", 10_000_000, 20_000_000),
    Bereich(*_mhz(5650, 5850), "AE", 10_000_000, 20_000_000),
    Bereich(*_mhz(10000, 10500), "AE", 10_000_000, 20_000_000),
)

CW = frozenset({"cw"})
SSB = frozenset({"cw", "sprache"})                  # SSB und Telegrafie (6 m)
SCHMAL = frozenset({"cw", "digital"})               # Narrow band modes, MGM & Telegraphy
SSB_MGM = frozenset({"cw", "digital", "sprache"})   # SSB, Telegrafie, MGM (UKW)
SCHMAL_BILD = frozenset({"cw", "digital", "bild", "sprache"})  # 23 cm 1296,15–1296,8: MGM, CW, SSB, Fax
ALLE = frozenset({"cw", "digital", "bild", "tv", "sprache", "fmdv"})
FM_DV = frozenset({"fmdv"})                         # FM-/DV-Simplex (digitale Sprache über FM, z. B. M17)
KEINE = frozenset()                                 # Baken, FM-/DV-Kanäle, Relais, Lücken

OHNE = None   # keine Bandbreitengrenze im Bandplan (dann gilt die AFuV)


@dataclass(frozen=True)
class Segment:
    von: int
    bis: int
    bandbreite_hz: float | None
    arten: frozenset
    text: str


def _s(einheit, a: float, b: float, bw: float | None, arten: frozenset, text: str) -> Segment:
    return Segment(*einheit(a, b), bw, arten, text)


K, M = _khz, _mhz
#: IARU-Region-1-Bandplan
SEGMENTE: tuple[Segment, ...] = (
    # 160 m
    _s(K, 1810, 1838, 200, CW, "CW"),
    _s(K, 1838, 1840, 500, SCHMAL, "narrowband"),
    _s(K, 1840, 2000, 2_700, ALLE, "all modes"),
    # 80 m
    _s(K, 3500, 3570, 200, CW, "CW"),
    _s(K, 3570, 3580, 200, SCHMAL, "digimodes up to 200 Hz"),
    _s(K, 3580, 3600, 500, SCHMAL, "digimodes up to 500 Hz"),
    _s(K, 3600, 3800, 2_700, ALLE, "all modes"),
    # 60 m
    _s(K, 5351.5, 5354, 200, SCHMAL, "CW, narrowband"),
    _s(K, 5354, 5366, 2_700, ALLE, "all modes"),
    _s(K, 5366, 5366.5, 20, SCHMAL, "weak signal up to 20 Hz"),
    # 40 m
    _s(K, 7000, 7040, 200, CW, "CW"),
    _s(K, 7040, 7050, 500, SCHMAL, "digimodes up to 500 Hz"),
    _s(K, 7050, 7200, 2_700, ALLE, "all modes"),
    # 30 m
    _s(K, 10100, 10130, 200, CW, "CW"),
    _s(K, 10130, 10150, 500, SCHMAL, "digimodes up to 500 Hz"),
    # 20 m
    _s(K, 14000, 14070, 200, CW, "CW"),
    _s(K, 14070, 14099, 500, SCHMAL, "digimodes up to 500 Hz"),
    _s(K, 14099, 14101, 0, KEINE, "beacons (IBP)"),
    _s(K, 14101, 14350, 2_700, ALLE, "all modes"),
    # 17 m
    _s(K, 18068, 18095, 200, CW, "CW"),
    _s(K, 18095, 18109, 500, SCHMAL, "digimodes up to 500 Hz"),
    _s(K, 18109, 18111, 0, KEINE, "beacons (IBP)"),
    _s(K, 18111, 18168, 2_700, ALLE, "all modes"),
    # 15 m
    _s(K, 21000, 21070, 200, CW, "CW"),
    _s(K, 21070, 21110, 500, SCHMAL, "digimodes up to 500 Hz"),
    _s(K, 21110, 21120, 2_700, ALLE, "all modes (no SSB)"),
    _s(K, 21120, 21149, 500, SCHMAL, "narrowband"),
    _s(K, 21149, 21151, 0, KEINE, "beacons (IBP)"),
    _s(K, 21151, 21450, 2_700, ALLE, "all modes"),
    # 12 m
    _s(K, 24890, 24915, 200, CW, "CW"),
    _s(K, 24915, 24929, 500, SCHMAL, "digimodes up to 500 Hz"),
    _s(K, 24929, 24931, 0, KEINE, "beacons (IBP)"),
    _s(K, 24931, 24990, 2_700, ALLE, "all modes"),
    # 10 m
    _s(K, 28000, 28070, 200, CW, "CW"),
    _s(K, 28070, 28190, 500, SCHMAL, "digimodes up to 500 Hz"),
    _s(K, 28190, 28225, 0, KEINE, "beacons (IBP)"),
    _s(K, 28225, 29000, 2_700, ALLE, "all modes"),
    _s(K, 29000, 29100, 6_000, ALLE, "all modes"),
    _s(K, 29100, 29200, 0, KEINE, "FM-Simplex"),
    _s(K, 29200, 29300, OHNE, ALLE, "all modes, digimodes"),
    _s(K, 29300, 29510, OHNE, ALLE, "satellites"),
    _s(K, 29510, 29700, 0, KEINE, "guard channel, FM repeaters"),
    # 6 m
    _s(M, 50.000, 50.030, 0, KEINE, "beacons (Region 1–3)"),
    _s(M, 50.030, 50.100, 500, CW, "CW"),
    _s(M, 50.100, 50.300, 2_700, SSB, "SSB and CW"),
    _s(M, 50.300, 50.400, 2_700, SCHMAL, "narrowband, MGM"),
    _s(M, 50.400, 50.500, 0, KEINE, "beacons"),
    _s(M, 50.500, 50.700, 12_000, ALLE, "all modes"),
    _s(M, 50.700, 50.900, 0, KEINE, "FM/DV repeaters"),
    _s(M, 50.900, 51.200, 12_000, ALLE, "all modes"),
    _s(M, 51.200, 51.400, 0, KEINE, "FM/DV repeaters"),
    _s(M, 51.400, 52.000, 12_000, ALLE, "all modes"),
    # 4 m (deutscher Ausschnitt 70,150–70,200 MHz)
    _s(M, 70.100, 70.250, 2_700, SSB_MGM, "SSB, CW, MGM"),
    # 2 m
    _s(M, 144.000, 144.025, 0, KEINE, "satellite downlink"),
    _s(M, 144.025, 144.100, 500, CW, "CW"),
    _s(M, 144.100, 144.150, 500, SCHMAL, "MGM and CW"),
    _s(M, 144.150, 144.400, 2_700, SSB_MGM, "SSB, CW, MGM"),
    _s(M, 144.400, 144.500, 0, KEINE, "beacons"),
    _s(M, 144.500, 144.794, 20_000, ALLE, "all modes (image 144.500, data 144.600)"),
    _s(M, 144.794, 144.9625, 12_000, SCHMAL, "MGM, digital communication"),
    _s(M, 144.9625, 145.1935, 0, KEINE, "FM/DV, repeater inputs"),
    _s(M, 145.1935, 145.5935, 12_000, FM_DV, "FM/DV simplex (DV calling 145.375)"),
    _s(M, 145.5935, 145.806, 0, KEINE, "FM/DV, repeater outputs"),
    _s(M, 145.806, 146.000, 12_000, ALLE, "satellites"),
    # 70 cm
    _s(M, 430.000, 432.000, 20_000, ALLE, "all modes"),
    _s(M, 432.000, 432.100, 500, SCHMAL, "MGM and CW"),
    _s(M, 432.100, 432.400, 2_700, SSB_MGM, "MGM, CW, SSB"),
    _s(M, 432.400, 432.500, 0, KEINE, "beacons"),
    _s(M, 432.500, 433.000, 12_000, ALLE, "all modes"),
    _s(M, 433.000, 433.3875, 0, KEINE, "FM/DV, repeaters"),
    _s(M, 433.3875, 433.600, 12_000, FM_DV, "FM/DV simplex (DV calling 433.450)"),
    _s(M, 433.600, 434.000, OHNE, ALLE, "all modes"),
    _s(M, 434.000, 434.594, OHNE, ALLE, "ATV (video carrier 434.250)"),
    _s(M, 434.594, 434.981, 12_000, ALLE, "all modes"),
    _s(M, 434.981, 435.000, 0, KEINE, "gap"),
    _s(M, 435.000, 436.000, OHNE, ALLE, "satellites"),
    _s(M, 436.000, 438.000, OHNE, ALLE, "satellites, DATV and data"),
    _s(M, 438.000, 440.000, OHNE, ALLE, "all modes"),
    # 23 cm
    _s(M, 1240.000, 1240.500, 2_700, ALLE, "all modes"),
    _s(M, 1240.500, 1241.000, 0, KEINE, "beacons, FM/DV"),
    _s(M, 1241.000, 1243.250, 20_000, ALLE, "all modes"),
    _s(M, 1243.250, 1260.000, OHNE, ALLE, "(D)ATV"),
    _s(M, 1260.000, 1270.000, OHNE, ALLE, "satellites"),
    _s(M, 1270.000, 1272.000, 20_000, ALLE, "all modes"),
    _s(M, 1272.000, 1290.994, OHNE, ALLE, "(D)ATV"),
    _s(M, 1290.994, 1291.494, 0, KEINE, "FM/DV repeaters"),
    _s(M, 1291.494, 1296.000, OHNE, ALLE, "all modes"),
    _s(M, 1296.000, 1296.150, 500, SCHMAL, "MGM and CW (EME)"),
    _s(M, 1296.150, 1296.750, 2_700, SCHMAL_BILD, "MGM, CW, SSB (fax 1296.500)"),
    _s(M, 1296.750, 1297.994, 0, KEINE, "beacons, FM/DV"),
    _s(M, 1297.994, 1299.000, 20_000, ALLE, "all modes"),
    _s(M, 1299.000, 1299.750, 150_000, ALLE, "data channels"),
    _s(M, 1299.750, 1300.000, 20_000, ALLE, "all modes"),
    # 13 cm
    _s(M, 2320.000, 2320.750, OHNE, ALLE, "all modes (narrowband)"),
    _s(M, 2320.750, 2322.000, 0, KEINE, "beacons, FM/DV"),
    _s(M, 2322.000, 2400.000, OHNE, ALLE, "all modes (ATV)"),
    _s(M, 2400.000, 2450.000, OHNE, ALLE, "satellites (QO-100 uplink)"),
    # 9 cm
    _s(M, 3400.000, 3400.750, 500, SCHMAL, "MGM and CW (EME)"),
    _s(M, 3400.750, 3401.000, 0, KEINE, "beacons"),
    _s(M, 3401.000, 3402.000, 2_700, ALLE, "all modes"),
    _s(M, 3402.000, 3475.000, OHNE, ALLE, "all modes, satellites"),
    # 6 cm
    _s(M, 5650.000, 5668.000, 2_700, ALLE, "satellite uplink"),
    _s(M, 5668.000, 5670.000, 2_700, ALLE, "all modes"),
    _s(M, 5670.000, 5700.000, OHNE, SCHMAL, "MGM"),
    _s(M, 5720.000, 5760.000, OHNE, ALLE, "all modes"),
    _s(M, 5760.000, 5760.750, 2_700, ALLE, "all modes (narrowband)"),
    _s(M, 5760.750, 5761.000, 0, KEINE, "beacons"),
    _s(M, 5761.000, 5762.000, 2_700, ALLE, "all modes"),
    _s(M, 5762.000, 5850.000, OHNE, ALLE, "all modes"),
    # 3 cm
    _s(M, 10000.000, 10150.000, OHNE, SCHMAL, "MGM"),
    _s(M, 10150.000, 10250.000, OHNE, ALLE, "all modes"),
    _s(M, 10250.000, 10350.000, OHNE, SCHMAL, "MGM"),
    _s(M, 10350.000, 10368.000, OHNE, ALLE, "all modes"),
    _s(M, 10368.000, 10368.750, 2_700, ALLE, "all modes (narrowband)"),
    _s(M, 10368.750, 10369.000, 0, KEINE, "beacons"),
    _s(M, 10369.000, 10370.000, 2_700, ALLE, "all modes"),
    _s(M, 10370.000, 10500.000, OHNE, ALLE, "all modes"),
)

ARTEN_TEXT = {"cw": "CW", "digital": "digimodes", "bild": "image transmission", "tv": "television",
              "sprache": "voice (including digital voice)"}


def _abdeckung(zeilen, von: float, bis: float) -> list | None:
    """Zeilen, die von … bis lückenlos abdecken (sonst None)."""
    treffer = sorted((z for z in zeilen if z.von < bis and z.bis > von), key=lambda z: z.von)
    pos = von
    for z in treffer:
        if z.von > pos:
            return None
        pos = max(pos, z.bis)
    return treffer if treffer and pos >= bis else None


def genehmigung(klasse: str, von: float, bis: float, bandbreite_hz: float, art: str) -> str | None:
    """Grund, warum Klasse `klasse` von … bis nicht belegen darf, sonst None (AFuV Anlage 1; im Gastland CEPT
    innerhalb der Bandgrenzen der Region)."""
    if ORT.region not in REGIONEN_MIT_BANDPLAN:
        return f"Band plan of IARU Region {ORT.region} not yet available – RX only"
    from hamtoolbox.geraete import landesklassen
    oertlich = landesklassen.oertliche_sperre(ORT.land, ORT.locator, von, bis)      # auch für Gäste
    if oertlich:
        return oertlich
    if ORT.eigen and landesklassen.land(ORT.land) is not None:
        return landesklassen.grund(ORT.land, klasse, von, bis, bandbreite_hz, art)
    if ":" in klasse:                        # nationale Klasse eines anderen Lands: nur mit CEPT-Entsprechung
        cept = landesklassen.im_ausland(klasse)
        if not cept:
            return f"{landesklassen.anzeige(klasse)}: no guest privileges on record outside the own country – RX only"
        klasse = cept
    if ORT.eigen and ORT.land not in ("", "DL"):     # eigenes Land ohne hinterlegte Klassen: Bänder der DARC-Länderliste
        from hamtoolbox.geraete import gastland
        liste = gastland.baender(ORT.land, klasse)
        if not liste and klasse != "A":
            return f"Entry-level bands of {ORT.land} are not on record – RX only"
        if liste:
            if _abdeckung([Bereich(a, b, "AE", 0) for a, b in liste], von, bis) is None:
                return f"{von / 1e6:.6f} MHz is not allowed for this licence in {ORT.land} ({gastland.quelle()})"
            return None
    if (ORT.land and ORT.land != "DL") or ORT.region != 1:
        from hamtoolbox.geraete import gastland
        erlaubt, grund = gastland.recht(ORT.land, klasse)
        if not erlaubt and not ORT.eigen:
            return grund
        verifiziert = gastland.baender(ORT.land, klasse)
        g = gastland.land(ORT.land)
        if verifiziert:
            baender = [Bereich(a, b, "AE", 0) for a, b in verifiziert]
        elif klasse == "E" and g is not None:
            # Einsteigerbänder des Gastlands nicht hinterlegt: deutsche Klasse-E-Bänder als Näherung
            baender = [z for z in AFUV if "E" in z.klassen]
        elif ORT.region in (2, 3):
            from hamtoolbox.geraete import bandplan_regionen
            baender = [Bereich(a, b, "AE", 0) for a, b, _ in bandplan_regionen.BAENDER[ORT.region]]
        else:
            baender = AFUV
        if _abdeckung(baender, von, bis) is None:
            return (f"{von / 1e6:.6f} MHz is not allowed for class {klasse} in the guest country {ORT.land}"
                    if g is not None else f"{von / 1e6:.6f} MHz is not in an amateur radio band of Region {ORT.region}")
        return None          # CEPT: Bänder des Gastlands; Bandbreite prüft der Bandplan
    zeilen = _abdeckung(AFUV, von, bis)
    if zeilen is None:
        return f"{von / 1e6:.6f} MHz is not in an amateur radio band"
    for z in zeilen:
        if klasse not in z.klassen:
            return f"Class {klasse} may not transmit on {z.von / 1e6:g}–{z.bis / 1e6:g} MHz"
        grenze = z.bandbreite_hz
        if art in ("tv", "fmtv") and z.tv_hz:
            grenze = (z.fm_tv_hz or z.tv_hz) if art == "fmtv" else z.tv_hz
        if bandbreite_hz > grenze:
            return (f"Bandwidth {bandbreite_hz / 1e3:g} kHz exceeds the AFuV limit "
                    f"({grenze / 1e3:g} kHz on {z.von / 1e6:g}–{z.bis / 1e6:g} MHz)")
    return None


#: Einzelne Kanäle, die der Bandplan des DARC über Segmentgrenzen hinweg vorsieht: (Mitte Hz, halbe Breite Hz,
#: Arten, Text). APRS 432,500 MHz: FM-Kanal (±6 kHz), unterer Rand ragt ins Bakensegment 432,400–432,500.
KANAELE = (
    (432_500_000, 6_000, frozenset({"digital"}), "APRS channel 432.500 MHz (Germany)"),
)


def bandplan(von: float, bis: float, bandbreite_hz: float, art: str, contest: bool = False,
             traeger_hz: float | None = None) -> str | None:
    """Grund, warum eine Aussendung der Art `art` auf von … bis nicht dem Bandplan entspricht, sonst None.
    `contest`: nur gesperrte Segmente (Baken, Relais, FM, Satelliten-Downlink) zählen.

    Fernsehen ("tv") überdeckt zwangsläufig mehrere Segmente (AM-ATV 70 cm: 433,0–439,85 MHz): Hier muss der
    Bildträger (`traeger_hz`, sonst die Mitte) in einem Segment für ATV/DATV bzw. „alle Betriebsarten“ ohne
    Bandbreitengrenze liegen; die Gesamtbreite begrenzt die AFuV."""
    if art in ("tv", "fmtv"):
        f = traeger_hz if traeger_hz is not None else (von + bis) / 2
        s = next((s for s in _segmente() if s.von <= f < s.bis), None)
        if s is None:
            return f"{f / 1e6:.6f} MHz is not in the band plan"
        if "tv" not in s.arten or s.bandbreite_hz is not None:
            return (f"Band plan: carrier {f / 1e6:.3f} MHz is in “{s.text}” ({s.von / 1e6:.3f}–{s.bis / 1e6:.3f} MHz), "
                    "no segment for television")
        return None
    for mitte, halb, arten, _text in (KANAELE if ORT.region == 1 else ()):
        if art in arten and mitte - halb <= von and bis <= mitte + halb:
            return None
    zeilen = _abdeckung(_segmente(), von, bis)
    if zeilen is None:
        return f"{von / 1e6:.6f}–{bis / 1e6:.6f} MHz is not completely within the band plan"
    for s in zeilen:
        if contest:
            if not s.arten:
                return f"Band plan: {s.von / 1e6:.4f}–{s.bis / 1e6:.4f} MHz is “{s.text}” (blocked in contests as well)"
            continue
        if art not in s.arten:
            return (f"Band plan: {s.von / 1e6:.4f}–{s.bis / 1e6:.4f} MHz is “{s.text}” "
                    f"(not for {ARTEN_TEXT.get(art, art)})")
        if s.bandbreite_hz is not None and bandbreite_hz > s.bandbreite_hz:
            return (f"Band plan: {s.von / 1e6:.4f}–{s.bis / 1e6:.4f} MHz allows at most "
                    f"{s.bandbreite_hz:g} Hz (“{s.text}”), the transmission occupies {bandbreite_hz:.0f} Hz")
    return None


def pruefen(klasse: str, von: float, bis: float, bandbreite_hz: float, art: str,
            contest: bool = False, traeger_hz: float | None = None) -> str | None:
    """Genehmigung und Bandplan zusammen; None = Senden zulässig."""
    return (genehmigung(klasse, von, bis, bandbreite_hz, art)
            or bandplan(von, bis, bandbreite_hz, art, contest, traeger_hz))


def hinweis(von: float) -> str:
    return next((z.hinweis for z in AFUV if z.von <= von <= z.bis and z.hinweis), "")


def freie_audio(klasse: str, dial_hz: float, unten: float, oben: float, bandbreite_hz: float, art: str,
                audio: tuple[float, float] = (200.0, 3_000.0), schritt: float = 10.0,
                rand: float = 50.0, contest: bool = False) -> list[tuple[float, float]]:
    """Audio-Lagen (Hz), bei denen dial + audio + [unten, oben] (± `rand`) senden darf, als zusammenhängende
    Bereiche. Mit audio = (a, a) wird nur diese eine Lage geprüft (SSTV, KG-STV: feste Audiofrequenz)."""
    erste, letzte = audio[0], max(audio[0], audio[1] - max(oben, 0.0))
    bereiche: list[tuple[float, float]] = []
    a = erste
    while a <= letzte + 1e-9:
        ok = pruefen(klasse, dial_hz + a + unten - rand, dial_hz + a + oben + rand, bandbreite_hz, art,
                     contest) is None
        if ok:
            if bereiche and abs(bereiche[-1][1] - (a - schritt)) < 1e-6:
                bereiche[-1] = (bereiche[-1][0], a)
            else:
                bereiche.append((a, a))
        a += schritt
    return bereiche
