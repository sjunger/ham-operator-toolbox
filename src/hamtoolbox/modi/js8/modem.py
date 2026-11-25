"""JS8-Modem: Submodi, Töne und Dekodierung über libjs8c (JS8.cpp aus JS8Call, GPL-3.0, per ctypes).

Ein JS8-Rahmen trägt 12 Zeichen des 64-Zeichen-Alphabets (72 Bit) und 3 Bit Rahmentyp, gesichert durch CRC-12 und
LDPC (174,87). Gesendet werden 79 Symbole 8-FSK mit drei 7×7-Costas-Feldern (wie FT8, aber ohne GFSK): Normal mit
den FT8-Feldern, Fast/Turbo/Slow mit den geänderten Feldern. Die Aussendung beginnt `start_ms` nach Periodenbeginn.

Wellenform wie der JS8Call-Modulator: phasenstetige FSK, am Ende auf 1,7 % des letzten Symbols ausgeblendet.
"""

from __future__ import annotations

import ctypes
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RATE = 12_000
SYMBOLE = 79
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-+"


@dataclass(frozen=True)
class Submodus:
    name: str
    kennung: int          # Nummer in libjs8c (0 A, 1 B, 2 C, 3 E)
    sps: int              # Abtastwerte je Symbol bei 12 kHz
    periode_s: int
    start_ms: int
    geaendert: bool       # geänderte Costas-Felder
    schwelle_db: int      # Empfindlichkeitsgrenze laut JS8Call

    @property
    def tonabstand_hz(self) -> float:
        return RATE / self.sps

    @property
    def bandbreite_hz(self) -> float:
        return 8 * RATE / self.sps

    @property
    def dauer_s(self) -> float:
        return SYMBOLE * self.sps / RATE


SUBMODI = {
    "Normal": Submodus("Normal", 0, 1920, 15, 500, False, -24),
    "Fast": Submodus("Fast", 1, 1200, 10, 200, True, -22),
    "Turbo": Submodus("Turbo", 2, 600, 6, 100, True, -20),
    "Slow": Submodus("Slow", 3, 3840, 30, 500, True, -28),
}

#: Rahmentypen (unterste 3 Bit): Lage des Rahmens in einer Aussendung
RAHMEN_MITTE, RAHMEN_ERSTER, RAHMEN_LETZTER, RAHMEN_EINZELN = 0, 1, 2, 3


@dataclass(frozen=True)
class Empfangen:
    snr_db: int
    dt: float
    freq_hz: float
    typ: int
    guete: float
    rahmen: str           # 12 Zeichen
    submodus: str


def _bibliothek_pfad() -> Path:
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    return Path(__file__).resolve().parents[2] / "_native" / f"libjs8c.{endung}"


_lib = None
_lib_lock = threading.Lock()
_PUFFER = 1 << 16


def bibliothek():
    global _lib
    with _lib_lock:
        if _lib is None:
            pfad = _bibliothek_pfad()
            if not pfad.exists():
                raise RuntimeError(f"libjs8c fehlt ({pfad}) – bitte tools/js8_quellen.sh und native/bauen.sh ausführen")
            lib = ctypes.CDLL(str(pfad))
            lib.js8c_encode.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
            lib.js8c_encode.restype = ctypes.c_int
            lib.js8c_decode.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int16), ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
            lib.js8c_decode.restype = ctypes.c_int
            _lib = lib
        return _lib


def verfuegbar() -> bool:
    try:
        bibliothek()
        return True
    except (RuntimeError, OSError):
        return False


def toene(rahmen: str, typ: int, submodus: str = "Normal") -> np.ndarray:
    """12-Zeichen-Rahmen und Rahmentyp → 79 Töne (0–7)."""
    if len(rahmen) != 12 or any(c not in ALPHABET for c in rahmen):
        raise ValueError(f"JS8-Rahmen muss 12 Zeichen aus dem JS8-Alphabet haben: {rahmen!r}")
    puffer = (ctypes.c_int * SYMBOLE)()
    if bibliothek().js8c_encode(int(typ), int(SUBMODI[submodus].geaendert), rahmen.encode(), puffer) != 0:
        raise ValueError(f"JS8-Rahmen nicht kodierbar: {rahmen!r}")
    return np.array(puffer[:], dtype=np.int32)


def wellenform(symbole: np.ndarray, submodus: str = "Normal", ton0_hz: float = 1500.0, rate: int = 48_000,
               mit_start: bool = True) -> np.ndarray:
    """Audio (−1…1) einer Aussendung ab Periodenbeginn (mit Startverzögerung) oder ab dem ersten Symbol."""
    sm = SUBMODI[submodus]
    sps = sm.sps * rate // RATE
    f = ton0_hz + np.repeat(np.asarray(symbole, float), sps) * sm.tonabstand_hz
    phase = np.cumsum(2 * np.pi * f / rate)
    amp = np.ones(len(f))
    i0 = int((SYMBOLE - 0.017) * sps)
    if i0 < len(amp):
        amp[i0:] = 0.98 ** np.arange(1, len(amp) - i0 + 1)
    x = amp * np.sin(phase)
    if mit_start:
        x = np.concatenate([np.zeros(int(sm.start_ms * rate / 1000)), x])
    return x


def dekodiere(audio: np.ndarray, submodus: str = "Normal", f_min: int = 200, f_max: int = 3000,
              f_qso: int = 1500) -> list[Empfangen]:
    """Eine Periode Audio (12 kHz, ab Periodenbeginn, Pegel beliebig) dekodieren."""
    sm = SUBMODI[submodus]
    x = np.asarray(audio, float)
    spitze = float(np.max(np.abs(x))) if len(x) else 0.0
    if spitze > 0:
        x = x * (3000.0 / max(spitze, 1e-12)) if spitze < 1000 or spitze > 32000 else x
    x16 = np.ascontiguousarray(np.clip(np.round(x), -32767, 32767).astype(np.int16))
    puffer = ctypes.create_string_buffer(_PUFFER)
    n = bibliothek().js8c_decode(sm.kennung, x16.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), len(x16),
                                 int(f_min), int(f_max), int(f_qso), puffer, _PUFFER)
    text = puffer.value.decode(errors="replace")
    if n < 0:
        raise RuntimeError(f"libjs8c: {text}")
    aus = []
    for zeile in text.splitlines():
        f = zeile.split("\t")
        if len(f) >= 6:
            aus.append(Empfangen(int(f[0]), float(f[1]), float(f[2]), int(f[3]), float(f[4]), f[5], submodus))
    return aus
