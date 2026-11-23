"""MSK144 (WSJT-X): Meteorscatter-Betriebsart, 72-ms-Rahmen, die während der ganzen Periode wiederholt werden.

Kodierung (`genmsk_128_90`) und Echtzeitdecoder (`mskrtd`) stammen aus WSJT-X (`lib/`, GPL-3.0), gebaut als
`libmskc` (`native/msk`). Der Decoder wird wie in WSJT-X im Halbblockraster (3584 Samples, 0,3 s) mit
Blöcken von 7168 Samples gefüttert; er findet kurze Pings (Meteore, Flugzeuge) und mittelt Rahmen.

- 2000 Baud, MSK = phasenstetige 2-FSK mit 1000 Hz Tonabstand; Ton 0 bei der Audiofrequenz
  (WSJT-X: 1000 Hz, Mitte 1500 Hz), belegt ≈ 2,4 kHz.
- Periode 15 s („MSK144“, 6 m) oder 30 s („MSK144-30“, 2 m und höher).
- Kurznachrichten (`<DL1ABC DO6SJR> R+12`) als 40-Bit-Rahmen (20 ms).
"""

from __future__ import annotations

import ctypes
import re
import sys
import threading
from pathlib import Path

import numpy as np

from hamtoolbox.modi.ftx import Dekodierung

RATE = 12_000
BAUD = 2000.0
TONABSTAND = 1000.0
BANDBREITE = 2400.0
NZ = 7168
SCHRITT = 3584
STARTVERSATZ_S = 0.5

_lib = None
_lock = threading.Lock()


def ist_msk(modus: str) -> bool:
    return modus.upper() in ("MSK144", "MSK144-15", "MSK144-30")


def periode(modus: str) -> float:
    return 30.0 if modus.upper().endswith("-30") else 15.0


def dauer(modus: str) -> float:
    """Sendedauer: ganze 72-ms-Rahmen von 0,5 s bis 0,5 s vor Periodenende."""
    rahmen = 144 / BAUD
    return int((periode(modus) - 1.0) / rahmen) * rahmen


def _pfad() -> Path:
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    return Path(__file__).resolve().parent.parent / "_native" / f"libmskc.{endung}"


def verfuegbar() -> bool:
    return _pfad().exists()


def bibliothek():
    global _lib
    with _lock:
        if _lib is None:
            p = _pfad()
            if not p.exists():
                raise RuntimeError(f"MSK144-Bibliothek fehlt ({p}) – native/bauen.sh mit gfortran ausführen")
            lib = ctypes.CDLL(str(p))
            lib.msk_c_encode.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                                         ctypes.c_char_p]
            lib.msk_c_encode.restype = ctypes.c_int
            lib.msk_c_block.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.c_int, ctypes.c_float, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
            lib.crc13.argtypes = [ctypes.c_char_p, ctypes.c_int]
            lib.crc13.restype = ctypes.c_short
            _lib = lib
        return _lib


def kodieren(text: str) -> tuple[np.ndarray, str]:
    """Text → (Töne 0/1 eines Rahmens: 144 oder 40, Nachricht wie empfangen)."""
    lib = bibliothek()
    toene = (ctypes.c_int * 144)()
    n = ctypes.c_int()
    gesendet = ctypes.create_string_buffer(38)
    roh = text.strip().upper().encode("ascii", errors="replace")[:37].ljust(37) + b"\0"
    with _lock:
        typ = lib.msk_c_encode(roh, toene, ctypes.byref(n), gesendet)
    norm = gesendet.value.decode(errors="replace").strip()
    if typ < 0 or not norm or n.value not in (40, 144):
        raise ValueError(f"MSK144: Nachricht nicht sendbar: {text!r}")
    return np.array(toene[:n.value], dtype=np.int32), norm


def toene(text: str) -> np.ndarray:
    return kodieren(text)[0]


def phase(rahmen: np.ndarray, sekunden: float, ton0_hz: float = 0.0, rate: float = RATE) -> np.ndarray:
    """Phasenstetige MSK: der Rahmen wird für `sekunden` wiederholt; Ton k bei ton0 + k·1000 Hz."""
    n = int(round(sekunden * rate))
    t = np.arange(n) / rate
    idx = (t * BAUD).astype(int) % len(rahmen)
    f = ton0_hz + rahmen[idx] * TONABSTAND
    return 2 * np.pi * np.cumsum(f) / rate


def audio(text: str, sekunden: float, f0: float = 1000.0, rate: float = RATE) -> np.ndarray:
    return np.sin(phase(toene(text), sekunden, f0, rate))


_ZEILE = re.compile(r"^\s*(\d{6})\s*(-?\d+)\s+(-?[\d.]+)\s+(-?\d+)\s?(.{0,4}?)\s+(\S.*)$")


def dekodiere(audio12: np.ndarray, f_ton0: float = 1000.0, toleranz: int = 100, eigen: str = "", gegen: str = "",
              utc: int = 0, tiefe: int = 3) -> list[Dekodierung]:
    """`audio12`: reell, 12 kS/s (eine Periode). Liefert jede Nachricht einmal (die stärkste Meldung)."""
    lib = bibliothek()
    x = np.asarray(audio12, np.float64)
    s = float(np.sqrt(np.mean(x * x))) + 1e-12
    y = np.clip(np.round(x / s * 100.0), -32767, 32767).astype(np.int16)
    zeile = ctypes.create_string_buffer(81)
    me = eigen.upper().encode()[:12].ljust(12) + b"\0"
    he = gegen.upper().encode()[:12].ljust(12) + b"\0"
    beste: dict[str, Dekodierung] = {}
    ip = ctypes.POINTER(ctypes.c_int16)
    with _lock:   # mskrtd hält globalen Zustand
        for k in range(NZ, len(y) + 1, SCHRITT):
            blk = np.ascontiguousarray(y[k - NZ:k])
            lib.msk_c_block(blk.ctypes.data_as(ip), utc, (k - NZ) / RATE, int(toleranz), int(round(f_ton0 + 500)),
                            tiefe, me, he, zeile)
            z = zeile.value.decode(errors="replace")
            m = _ZEILE.match(z)
            if not m:
                continue
            text = m.group(6).strip()
            w = text.split()
            loc = w[2] if len(w) > 2 and re.fullmatch(r"[A-R]{2}\d{2}", w[2]) else ""
            d = Dekodierung(int(m.group(2)), float(m.group(3)), float(m.group(4)) - 500.0,
                            "MSK144" + m.group(5).strip(), 0, 0.0, w[1] if len(w) > 1 else "",
                            w[0] if w else "", loc, "Standard", text)
            alt = beste.get(text)
            if alt is None or d.snr_db > alt.snr_db:
                beste[text] = d
    return sorted(beste.values(), key=lambda d: d.dt)
