"""ALL.TXT im Stil von WSJT-X: jede Dekodierung (und später jede Aussendung) als Zeile.

    221122_215815  2320.065 Rx FT8    -12  0.3 1234 CQ DO6SJR JO31
"""

from __future__ import annotations

import time
from pathlib import Path

from hamtoolbox.dienste import pfade


def datei() -> Path:
    return pfade.log_dir() / "ALL.TXT"


def zeile(t_slot: float, dial_hz: float, richtung: str, modus: str, snr: int, dt: float, freq: float,
          text: str) -> str:
    return (f"{time.strftime('%y%m%d_%H%M%S', time.gmtime(t_slot))} {dial_hz / 1e6:9.3f} {richtung} {modus:<4} "
            f"{snr:+4d} {dt:4.1f} {freq:4.0f} {text}")


def anhaengen(zeilen: list[str], pfad: Path | None = None) -> None:
    if not zeilen:
        return
    with open(pfad or datei(), "a", encoding="utf-8") as fh:
        fh.write("\n".join(zeilen) + "\n")
