"""IARU-Bandpläne der Regionen 2 und 3 und die Bandgrenzen dort (für Gastbetrieb und Stationen außerhalb Region 1).

Quellen:
* Region 2: „IARU Region 2 Band Plan“, September 2020 (iaru-r2.org, IARU-Region-2-Band-plan.pdf).
* Region 3: „IARU Region 3 Interim Band Plan“, Dokument R3-004, revidiert 3. September 2019
  (iaru.org, R3-004-IARU-Region-3-Bandplan-rev.2.pdf).

Abbildung auf die Arten von `bandplan`: „CW“ → Telegrafie; „DM“/„Digimodes“/„Narrowband modes“ (bis 500 Hz) mit
CW → Schmalband; „CW, SSB“/„CW, Phone“ → Telegrafie und Sprache; „CW, SSB, DM“ → MGM, Telegrafie, Sprache;
„All modes“ → alle; „FM, DV“ → Sprache; „ATV“ → Fernsehen; Baken (auch IBP mit Schutzabstand), Schutzbänder,
„Local Option“ (Regelung des Lands) und Radioastronomie → keine Aussendung. Überlappende Zeilen des Plans sind
aufgelöst (die engere Zeile gilt). Bandbreiten wie im Plan; ohne Angabe keine Grenze (dann gilt das Landesrecht).
"""

from __future__ import annotations

from hamtoolbox.geraete.bandplan import (ALLE, CW, KEINE, OHNE, SCHMAL, SSB, SSB_MGM, Segment, _khz, _mhz)

DM = frozenset({"digital"})
FMDV = frozenset({"sprache"})
ATV = frozenset({"tv", "bild"})
BREIT_DIGITAL = frozenset({"digital", "tv"})


def _s(einheit, a: float, b: float, bw, arten, text: str) -> Segment:
    return Segment(*einheit(a, b), bw, arten, text)


K, M = _khz, _mhz

#: IARU Region 2 (September 2020)
SEGMENTE_R2: tuple[Segment, ...] = (
    # 160 m
    _s(K, 1800, 1810, 500, DM, "digimodes"),
    _s(K, 1810, 1839, 200, CW, "CW"),
    _s(K, 1839, 1840, 200, SCHMAL, "CW, digimodes"),
    _s(K, 1840, 1843, 2_700, SSB_MGM, "CW, SSB, digimodes"),
    _s(K, 1843, 1850, 2_700, SSB, "CW, SSB"),
    _s(K, 1850, 2000, 2_700, ALLE, "all modes"),
    # 80 m
    _s(K, 3500, 3570, 200, CW, "CW"),
    _s(K, 3570, 3580, 200, SCHMAL, "CW, digimodes up to 200 Hz"),
    _s(K, 3580, 3600, 500, SCHMAL, "CW, digimodes up to 500 Hz"),
    _s(K, 3600, 4000, 2_700, ALLE, "all modes"),
    # 60 m
    _s(K, 5351.5, 5354, 500, SCHMAL, "CW, digimodes"),
    _s(K, 5354, 5366, 2_700, ALLE, "all modes"),
    _s(K, 5366, 5366.5, 20, SCHMAL, "CW, digimodes up to 20 Hz"),
    # 40 m
    _s(K, 7000, 7040, 200, CW, "CW"),
    _s(K, 7040, 7050, 500, SCHMAL, "CW, digimodes"),
    _s(K, 7050, 7300, 2_700, ALLE, "all modes"),
    # 30 m
    _s(K, 10100, 10130, 200, CW, "CW"),
    _s(K, 10130, 10140, 500, SCHMAL, "CW, digimodes"),
    _s(K, 10140, 10150, 2_700, SCHMAL, "CW, digimodes"),
    # 20 m
    _s(K, 14000, 14070, 200, CW, "CW"),
    _s(K, 14070, 14099, 500, SCHMAL, "CW, digimodes"),
    _s(K, 14099, 14101, 0, KEINE, "beacons (IBP)"),
    _s(K, 14101, 14350, 2_700, ALLE, "all modes"),
    # 17 m
    _s(K, 18068, 18095, 200, CW, "CW"),
    _s(K, 18095, 18109, 500, SCHMAL, "CW, digimodes"),
    _s(K, 18109, 18111, 0, KEINE, "beacons (IBP)"),
    _s(K, 18111, 18168, 2_700, ALLE, "all modes"),
    # 15 m
    _s(K, 21000, 21070, 200, CW, "CW"),
    _s(K, 21070, 21110, 500, SCHMAL, "CW, digimodes"),
    _s(K, 21110, 21120, 2_700, SCHMAL, "CW, digimodes"),
    _s(K, 21120, 21149, 500, ALLE, "all modes up to 500 Hz"),
    _s(K, 21149, 21151, 0, KEINE, "beacons (IBP)"),
    _s(K, 21151, 21450, 2_700, ALLE, "all modes"),
    # 12 m
    _s(K, 24890, 24915, 200, CW, "CW"),
    _s(K, 24915, 24929, 500, SCHMAL, "CW, digimodes"),
    _s(K, 24929, 24931, 0, KEINE, "beacons (IBP)"),
    _s(K, 24931, 24990, 2_700, ALLE, "all modes"),
    # 10 m
    _s(K, 28000, 28070, 200, CW, "CW"),
    _s(K, 28070, 28190, 500, SCHMAL, "CW, digimodes"),
    _s(K, 28190, 28225, 0, KEINE, "beacons"),
    _s(K, 28225, 29000, 2_700, ALLE, "all modes"),
    _s(K, 29000, 29510, 6_000, ALLE, "all modes, satellites 29.3–29.51"),
    _s(K, 29510, 29520, 0, KEINE, "guard band"),
    _s(K, 29520, 29700, 6_000, FMDV, "FM, DV (repeaters, calling 29.600)"),
    # 6 m
    _s(M, 50.000, 50.100, 500, CW, "CW, beacons"),
    _s(M, 50.100, 50.125, 2_700, SSB, "CW, SSB (DX window)"),
    _s(M, 50.125, 50.400, 2_700, SSB_MGM, "CW, SSB, digimodes"),
    _s(M, 50.400, 50.600, 2_700, ALLE, "all modes"),
    _s(M, 50.600, 51.000, 12_000, ALLE, "all modes"),
    _s(M, 51.000, 51.110, 2_700, SSB, "CW, SSB (DX window)"),
    _s(M, 51.110, 51.480, 12_000, FMDV, "FM, DV (repeater inputs)"),
    _s(M, 51.480, 51.500, 0, KEINE, "gap"),
    _s(M, 51.500, 51.600, 12_000, FMDV, "FM, DV (Simplex)"),
    _s(M, 51.600, 51.620, 0, KEINE, "gap"),
    _s(M, 51.620, 51.980, 12_000, FMDV, "FM, DV (repeater outputs)"),
    _s(M, 51.980, 52.000, 0, KEINE, "gap"),
    _s(M, 52.000, 52.100, 12_000, FMDV, "FM, DV (IVG)"),
    _s(M, 52.100, 54.000, 12_000, ALLE, "all modes"),
    # 2 m
    _s(M, 144.000, 144.110, 500, CW, "CW (EME, Weak Signal)"),
    _s(M, 144.110, 144.150, 2_700, SCHMAL, "CW, digimodes (EME, Weak Signal)"),
    _s(M, 144.150, 144.180, 2_700, SSB_MGM, "CW, digimodes, SSB (Weak Signal)"),
    _s(M, 144.180, 144.275, 2_700, SSB, "CW, SSB (calling 144.200)"),
    _s(M, 144.275, 144.300, 0, KEINE, "beacons"),
    _s(M, 144.300, 144.360, 2_700, SSB, "CW, SSB"),
    _s(M, 144.360, 144.400, 12_000, DM, "digimodes (APRS 144.390)"),
    _s(M, 144.400, 144.600, 0, KEINE, "beacons, Local Option"),
    _s(M, 144.600, 145.000, 12_000, FMDV, "FM, DV"),
    _s(M, 145.000, 145.100, 12_000, ALLE, "all modes"),
    _s(M, 145.100, 145.200, 0, KEINE, "Local Option"),
    _s(M, 145.200, 145.500, 12_000, FMDV, "FM, DV (repeater outputs)"),
    _s(M, 145.500, 145.790, 12_000, ALLE, "all modes"),
    _s(M, 145.790, 145.800, 0, KEINE, "guard band"),
    _s(M, 145.800, 146.000, 12_000, ALLE, "satellites"),
    _s(M, 146.000, 148.000, 12_000, FMDV, "FM, DV"),
    # 1,25 m
    _s(M, 220.000, 222.000, 12_000, ALLE, "all modes"),
    _s(M, 222.000, 222.050, 500, SCHMAL, "CW, digimodes (EME)"),
    _s(M, 222.050, 222.070, 0, KEINE, "beacons"),
    _s(M, 222.070, 222.100, 500, SSB_MGM, "CW, SSB, digimodes"),
    _s(M, 222.100, 222.150, 2_700, SSB, "CW, SSB"),
    _s(M, 222.150, 222.250, 0, KEINE, "Local Option"),
    _s(M, 222.250, 223.520, 12_000, FMDV, "FM, DV"),
    _s(M, 223.520, 223.700, 12_000, ALLE, "all modes"),
    _s(M, 223.700, 223.750, 12_000, FMDV, "FM, DV"),
    _s(M, 223.750, 223.850, 0, KEINE, "Local Option"),
    _s(M, 223.850, 225.000, 12_000, FMDV, "FM, DV (repeater outputs)"),
    # 70 cm
    _s(M, 420.000, 432.000, OHNE, ATV, "ATV"),
    _s(M, 432.000, 432.025, 500, CW, "CW (EME)"),
    _s(M, 432.025, 432.100, 500, SCHMAL, "CW, digimodes (EME, Weak Signal)"),
    _s(M, 432.100, 432.300, 2_700, SSB, "CW, SSB"),
    _s(M, 432.300, 432.420, 0, KEINE, "beacons"),
    _s(M, 432.420, 433.000, 2_700, SSB_MGM, "CW, SSB, digimodes"),
    _s(M, 433.000, 433.050, 12_000, DM, "digimodes"),
    _s(M, 433.050, 433.100, 12_000, ALLE, "all modes (IVG)"),
    _s(M, 433.100, 435.000, 0, KEINE, "Local Option"),
    _s(M, 435.000, 438.000, OHNE, ALLE, "satellites"),
    _s(M, 438.000, 450.000, 0, KEINE, "Local Option"),
    # 33 cm
    _s(M, 902.000, 902.075, 0, KEINE, "Local Option"),
    _s(M, 902.075, 902.125, 2_700, SSB, "CW, SSB"),
    _s(M, 902.125, 903.000, 12_000, FMDV, "FM, DV"),
    _s(M, 903.000, 903.100, 2_700, SSB_MGM, "CW, SSB, digimodes"),
    _s(M, 903.100, 903.400, 2_700, SSB, "CW, SSB"),
    _s(M, 903.400, 927.000, OHNE, ALLE, "all modes"),
    _s(M, 927.000, 927.075, 0, KEINE, "Local Option"),
    _s(M, 927.075, 928.000, OHNE, FMDV, "FM, DV"),
    # 23 cm
    _s(M, 1240.000, 1246.000, OHNE, ATV, "ATV"),
    _s(M, 1246.000, 1248.000, 20_000, FMDV, "FM, DV"),
    _s(M, 1248.000, 1252.000, 20_000, DM, "digimodes"),
    _s(M, 1252.000, 1258.000, OHNE, ATV, "ATV"),
    _s(M, 1258.000, 1260.000, 20_000, FMDV, "FM, DV"),
    _s(M, 1260.000, 1270.000, OHNE, ALLE, "all modes (satellites)"),
    _s(M, 1270.000, 1276.000, 20_000, FMDV, "FM, DV"),
    _s(M, 1276.000, 1282.000, OHNE, ATV, "ATV"),
    _s(M, 1282.000, 1288.000, 20_000, FMDV, "FM, DV"),
    _s(M, 1288.000, 1294.000, OHNE, ALLE, "all modes"),
    _s(M, 1294.000, 1295.000, 20_000, FMDV, "FM, DV"),
    _s(M, 1295.000, 1295.800, OHNE, ALLE, "all modes (narrowband image)"),
    _s(M, 1295.800, 1296.080, 2_700, SSB_MGM, "CW, SSB, digimodes (EME)"),
    _s(M, 1296.080, 1296.200, 2_700, SSB, "CW, SSB"),
    _s(M, 1296.200, 1296.400, 0, KEINE, "beacons"),
    _s(M, 1296.400, 1297.000, 2_700, ALLE, "all modes"),
    _s(M, 1297.000, 1300.000, 150_000, DM, "digimodes"),
    # 13 cm
    _s(M, 2300.000, 2303.750, 1_000_000, ALLE, "all modes"),
    _s(M, 2303.750, 2304.300, 3_000, SSB_MGM, "CW, SSB, digimodes"),
    _s(M, 2304.300, 2304.400, 0, KEINE, "beacons"),
    _s(M, 2304.400, 2304.750, 6_000, SSB_MGM, "CW, SSB, digimodes, NBFM"),
    _s(M, 2304.750, 2310.000, 1_000_000, ALLE, "all modes"),
    _s(M, 2310.000, 2390.000, 0, KEINE, "Local Option"),
    _s(M, 2390.000, 2400.000, 1_000_000, ALLE, "all modes"),
    _s(M, 2400.000, 2450.000, OHNE, ALLE, "satellites"),
    # 9 cm
    _s(M, 3300.000, 3332.000, 1_000_000, ALLE, "all modes"),
    _s(M, 3332.000, 3339.000, 0, KEINE, "radio astronomy"),
    _s(M, 3339.000, 3345.800, 1_000_000, ALLE, "all modes"),
    _s(M, 3345.800, 3352.500, 0, KEINE, "radio astronomy"),
    _s(M, 3352.500, 3360.000, 200_000, ALLE, "all modes"),
    _s(M, 3360.000, 3400.000, 22_000_000, BREIT_DIGITAL, "wideband, ATV"),
    _s(M, 3400.000, 3401.000, 3_000, SSB_MGM, "CW, SSB, digimodes (EME)"),
    _s(M, 3401.000, 3410.000, OHNE, ALLE, "satellites"),
    _s(M, 3410.000, 3455.500, 1_000_000, ALLE, "all modes"),
    _s(M, 3455.500, 3456.300, 6_000, SSB_MGM, "CW, SSB, digimodes, NBFM"),
    _s(M, 3456.300, 3457.000, 0, KEINE, "beacons"),
    _s(M, 3457.000, 3460.000, 50_000, ALLE, "all modes"),
    _s(M, 3460.000, 3500.000, 22_000_000, ALLE, "wideband, ATV"),
    # 5 cm
    _s(M, 5650.000, 5760.000, OHNE, ALLE, "all modes (satellite uplink 5650–5670)"),
    _s(M, 5760.000, 5760.300, 2_700, ALLE, "all modes (EME)"),
    _s(M, 5760.300, 5761.000, 0, KEINE, "beacons"),
    _s(M, 5761.000, 5925.000, OHNE, ALLE, "all modes"),
    # 3 cm
    _s(M, 10000.000, 10368.000, OHNE, ALLE, "all modes"),
    _s(M, 10368.000, 10368.300, 2_700, ALLE, "all modes (narrowband)"),
    _s(M, 10368.300, 10368.400, 0, KEINE, "beacons"),
    _s(M, 10368.400, 10500.000, OHNE, ALLE, "all modes"),
)

#: IARU Region 3 (Interim, R3-004, 3. September 2019)
SEGMENTE_R3: tuple[Segment, ...] = (
    # 160 m
    _s(K, 1800, 1830, 200, CW, "CW"),
    _s(K, 1830, 1840, 500, SCHMAL, "CW, narrowband"),
    _s(K, 1840, 2000, 2_700, ALLE, "all modes"),
    # 80 m
    _s(K, 3500, 3535, 200, CW, "CW"),
    _s(K, 3535, 3775, 2_700, ALLE, "CW, voice, digimodes"),
    _s(K, 3775, 3800, 2_700, SSB, "CW, voice (DX)"),
    _s(K, 3800, 3900, 2_700, ALLE, "CW, voice, digimodes"),
    # 60 m
    _s(K, 5351.5, 5354, 500, SCHMAL, "CW, narrowband"),
    _s(K, 5354, 5366, 2_700, ALLE, "all modes"),
    _s(K, 5366, 5366.5, 20, SCHMAL, "weak signal up to 20 Hz"),
    # 40 m
    _s(K, 7000, 7030, 200, CW, "CW"),
    _s(K, 7030, 7040, 2_700, SSB_MGM, "CW, narrowband, voice"),
    _s(K, 7040, 7200, 2_700, ALLE, "all modes"),
    # 30 m
    _s(K, 10100, 10130, 200, CW, "CW"),
    _s(K, 10130, 10150, 500, SCHMAL, "CW, narrowband"),
    # 20 m
    _s(K, 14000, 14070, 200, CW, "CW"),
    _s(K, 14070, 14099.75, 500, SCHMAL, "CW, narrowband"),
    _s(K, 14099.75, 14100.25, 0, KEINE, "beacon 14.100 (guard distance)"),
    _s(K, 14100.25, 14112, 2_700, SSB_MGM, "CW, narrowband, voice"),
    _s(K, 14112, 14350, 2_700, SSB, "CW, voice"),
    # 17 m
    _s(K, 18068, 18095, 200, CW, "CW"),
    _s(K, 18095, 18109.75, 2_700, SCHMAL, "CW, narrowband"),
    _s(K, 18109.75, 18110.25, 0, KEINE, "beacon 18.110 (guard distance)"),
    _s(K, 18110.25, 18120, 2_700, SSB_MGM, "CW, narrowband, voice"),
    _s(K, 18120, 18168, 2_700, SSB, "CW, voice"),
    # 15 m
    _s(K, 21000, 21070, 200, CW, "CW"),
    _s(K, 21070, 21110, 500, SCHMAL, "CW, narrowband"),
    _s(K, 21110, 21149.75, 2_700, SCHMAL, "CW, narrowband"),
    _s(K, 21149.75, 21150.25, 0, KEINE, "beacon 21.150 (guard distance)"),
    _s(K, 21150.25, 21450, 2_700, SSB, "CW, voice"),
    # 12 m
    _s(K, 24890, 24915, 200, CW, "CW"),
    _s(K, 24915, 24929.75, 500, SCHMAL, "CW, narrowband"),
    _s(K, 24929.75, 24930.25, 0, KEINE, "beacon 24.930 (guard distance)"),
    _s(K, 24930.25, 24940, 2_700, SSB_MGM, "CW, narrowband, voice"),
    _s(K, 24940, 24990, 2_700, SSB, "CW, voice"),
    # 10 m
    _s(K, 28000, 28070, 200, CW, "CW"),
    _s(K, 28070, 28190, 500, SCHMAL, "CW, narrowband"),
    _s(K, 28190, 28225, 0, KEINE, "beacons"),
    _s(K, 28225, 29100, 2_700, ALLE, "all modes"),
    _s(K, 29100, 29700, 6_000, ALLE, "all modes, satellites 29.3–29.51, FM"),
    # 6 m
    _s(M, 50.000, 50.100, 200, CW, "CW, beacons"),
    _s(M, 50.100, 50.500, 2_700, ALLE, "CW, voice, narrowband, digimodes"),
    _s(M, 50.500, 54.000, 25_000, ALLE, "all modes"),
    # 2 m
    _s(M, 144.000, 144.035, 2_700, SCHMAL, "narrowband, EME"),
    _s(M, 144.035, 145.800, 25_000, ALLE, "all modes"),
    _s(M, 145.800, 146.000, 25_000, ALLE, "satellites"),
    _s(M, 146.000, 148.000, 25_000, ALLE, "all modes"),
    # 70 cm
    _s(M, 430.000, 431.900, 25_000, ALLE, "all modes"),
    _s(M, 431.900, 432.240, 2_700, SSB_MGM, "EME, Weak Signal"),
    _s(M, 432.240, 435.000, 25_000, ALLE, "all modes"),
    _s(M, 435.000, 438.000, 25_000, ALLE, "satellites"),
    _s(M, 438.000, 440.000, 25_000, ALLE, "all modes"),
    # 23 cm
    _s(M, 1240.000, 1296.000, OHNE, ALLE, "all modes (satellites 1260–1270)"),
    _s(M, 1296.000, 1297.000, 2_700, SSB_MGM, "EME, Weak Signal, SSB, digimodes"),
    _s(M, 1297.000, 1300.000, OHNE, ALLE, "all modes"),
    # 13 cm
    _s(M, 2300.000, 2303.750, OHNE, ALLE, "all modes"),
    _s(M, 2303.750, 2304.300, 2_700, SSB_MGM, "Weak Signal, EME"),
    _s(M, 2304.300, 2304.400, 0, KEINE, "beacons"),
    _s(M, 2304.400, 2400.000, OHNE, ALLE, "all modes"),
    _s(M, 2400.000, 2450.000, OHNE, ALLE, "satellites"),
    # 9 cm
    _s(M, 3300.000, 3345.800, OHNE, ALLE, "all modes"),
    _s(M, 3345.800, 3352.500, 0, KEINE, "radio astronomy"),
    _s(M, 3352.500, 3400.000, OHNE, ALLE, "all modes"),
    _s(M, 3400.000, 3410.000, 2_700, SSB_MGM, "CW, voice, digimodes (EME, satellites)"),
    _s(M, 3410.000, 3455.500, OHNE, ALLE, "all modes"),
    _s(M, 3455.500, 3456.300, OHNE, SSB_MGM, "CW, SSB, digimodes, NBFM (Weak Signal)"),
    _s(M, 3456.300, 3457.000, 0, KEINE, "beacons"),
    _s(M, 3457.000, 3500.000, OHNE, ALLE, "all modes"),
    # 5 cm
    _s(M, 5650.000, 5760.000, OHNE, ALLE, "all modes (satellite uplink 5650–5670)"),
    _s(M, 5760.000, 5760.300, 2_700, SSB_MGM, "EME, Weak Signal"),
    _s(M, 5760.300, 5761.000, 0, KEINE, "beacons"),
    _s(M, 5761.000, 5925.000, OHNE, ALLE, "all modes (satellite downlink 5830–5850)"),
    # 3 cm
    _s(M, 10000.000, 10368.000, OHNE, ALLE, "all modes"),
    _s(M, 10368.000, 10368.300, 2_700, SSB_MGM, "Weak Signal"),
    _s(M, 10368.300, 10368.400, 0, KEINE, "beacons"),
    _s(M, 10368.400, 10500.000, OHNE, ALLE, "all modes"),
)


def _baender(segmente, namen) -> tuple[tuple[int, int, str], ...]:
    """Bandgrenzen aus den Segmenten (zusammenhängende Bereiche) mit Namen."""
    aus: list[list] = []
    for s in sorted(segmente, key=lambda s: s.von):
        if aus and s.von <= aus[-1][1]:
            aus[-1][1] = max(aus[-1][1], s.bis)
        else:
            aus.append([s.von, s.bis])
    return tuple((a, b, next((n for f, n in namen if a <= f <= b), f"{a / 1e6:g} MHz")) for a, b in aus)


_NAMEN = [(1.9e6, "160 m"), (3.6e6, "80 m"), (5.36e6, "60 m"), (7.1e6, "40 m"), (10.12e6, "30 m"),
          (14.1e6, "20 m"), (18.1e6, "17 m"), (21.1e6, "15 m"), (24.9e6, "12 m"), (28.5e6, "10 m"),
          (51e6, "6 m"), (145e6, "2 m"), (223e6, "1,25 m"), (435e6, "70 cm"), (915e6, "33 cm"),
          (1270e6, "23 cm"), (2400e6, "13 cm"), (3400e6, "9 cm"), (5760e6, "6 cm"), (10368e6, "3 cm")]

#: Bandgrenzen je Region (aus den Bandplänen; Region 1 siehe sicherheit.AMATEURBAENDER)
BAENDER = {2: _baender(SEGMENTE_R2, _NAMEN), 3: _baender(SEGMENTE_R3, _NAMEN)}
SEGMENTE = {2: SEGMENTE_R2, 3: SEGMENTE_R3}
