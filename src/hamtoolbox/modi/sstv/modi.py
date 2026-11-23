"""SSTV-Modi (übernommen aus KV4P Desk): Zeitmodell je Modus, bezogen auf den Beginn des Synchronimpulses.

Jeder Synchronimpuls (1200 Hz) beginnt eine Periode mit einer oder zwei Bildzeilen
(PD: zwei). Die Segmente geben an, wo in dieser Periode welcher Farbkanal liegt;
negative Startzeiten liegen vor dem Impuls (Scottie: Grün und Blau vor dem Sync).
Zeiten in ms nach den gängigen Spezifikationen (Dayton-Paper, MMSSTV, PySSTV).
"""

from __future__ import annotations

from dataclasses import dataclass

F_SYNC, F_SCHWARZ, F_WEISS, F_VIS_LEADER = 1200.0, 1500.0, 2300.0, 1900.0


@dataclass(frozen=True)
class Segment:
    kanal: str  # Y, Cr, Cb, R, G, B oder "C" (Robot36: Cr/Cb je nach Trenner)
    start_ms: float
    dauer_ms: float
    zeile: int = 0  # 0 oder 1: welche Zeile der Periode (PD)


@dataclass(frozen=True)
class SstvModus:
    name: str
    vis: int
    breite: int
    hoehe: int
    periode_ms: float  # Abstand zweier Synchronimpulse
    sync_ms: float
    segmente: tuple[Segment, ...]
    zeilen_je_periode: int = 1
    farbe: str = "RGB"  # RGB oder YCbCr
    erster_sync_ms: float = 0.0  # Erwartung: erster Sync nach dem Ende des VIS-Codes
    trenner_ms: float | None = None  # Robot36: Lage des Trenners (1500 = Cr, 2300 = Cb)

    @property
    def perioden(self) -> int:
        return self.hoehe // self.zeilen_je_periode

    @property
    def dauer_s(self) -> float:
        """Bilddauer ohne VIS (F-94: Anzeige vor dem Senden)."""
        return (self.erster_sync_ms + self.perioden * self.periode_ms) / 1000 + 0.91


def _pd(name: str, vis: int, pixel_ms: float, breite: int = 640, hoehe: int = 496) -> SstvModus:
    k = breite * pixel_ms
    p = 20 + 2.08
    return SstvModus(
        name, vis, breite, hoehe, 20 + 2.08 + 4 * k, 20,
        (Segment("Y", p, k, 0), Segment("Cr", p + k, k), Segment("Cb", p + 2 * k, k), Segment("Y", p + 3 * k, k, 1)),
        zeilen_je_periode=2, farbe="YCbCr",
    )


ROBOT36 = SstvModus(
    "Robot36", 0x08, 320, 240, 150.0, 9.0,
    (Segment("Y", 12.0, 88.0), Segment("C", 106.0, 44.0)),
    farbe="YCbCr", trenner_ms=100.0,
)
MARTIN_M1 = SstvModus(
    "Martin M1", 0x2C, 320, 256, 446.446, 4.862,
    (Segment("G", 5.434, 146.432), Segment("B", 152.438, 146.432), Segment("R", 299.442, 146.432)),
)
SCOTTIE_S1 = SstvModus(
    "Scottie S1", 0x3C, 320, 256, 428.22, 9.0,
    (Segment("G", -279.48, 138.24), Segment("B", -139.74, 138.24), Segment("R", 10.5, 138.24)),
    erster_sync_ms=279.48,
)
MARTIN_M2 = SstvModus(
    "Martin M2", 0x28, 320, 256, 226.798, 4.862,
    (Segment("G", 5.434, 73.216), Segment("B", 79.222, 73.216), Segment("R", 153.010, 73.216)),
)
SCOTTIE_S2 = SstvModus(
    "Scottie S2", 0x38, 320, 256, 277.692, 9.0,
    (Segment("G", -177.128, 88.064), Segment("B", -89.564, 88.064), Segment("R", 10.5, 88.064)),
    erster_sync_ms=177.128,
)
SCOTTIE_DX = SstvModus(
    "Scottie DX", 0x4C, 320, 256, 1050.3, 9.0,
    (Segment("G", -694.2, 345.6), Segment("B", -347.1, 345.6), Segment("R", 10.5, 345.6)),
    erster_sync_ms=694.2,
)
# Robot72: Farbe in jeder Zeile (Cr und Cb je 69 ms, Trenner 4,5 ms + Schwarzschulter 1,5 ms)
ROBOT72 = SstvModus(
    "Robot72", 0x0C, 320, 240, 300.0, 9.0,
    (Segment("Y", 12.0, 138.0), Segment("Cr", 156.0, 69.0), Segment("Cb", 231.0, 69.0)),
    farbe="YCbCr",
)
PD50 = _pd("PD50", 0x5D, 0.286, 320, 256)
PD90 = _pd("PD90", 0x63, 0.532, 320, 256)
PD120 = _pd("PD120", 0x5F, 0.19)
PD160 = _pd("PD160", 0x62, 0.382, 512, 400)
PD180 = _pd("PD180", 0x60, 0.286)
PD240 = _pd("PD240", 0x61, 0.382)
PD290 = _pd("PD290", 0x5E, 0.286, 800, 616)

MODI = {m.vis: m for m in (ROBOT36, ROBOT72, MARTIN_M1, MARTIN_M2, SCOTTIE_S1, SCOTTIE_S2, SCOTTIE_DX,
                            PD50, PD90, PD120, PD160, PD180, PD240, PD290)}
NACH_NAME = {m.name: m for m in MODI.values()}
