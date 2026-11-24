"""C-Kern für den DATV-Empfang (native/datv/datv.c → hamtoolbox/_native/libdatvc.*): Viterbi, QPSK-PLL und
Reed-Solomon-Korrektur RS(204,188).

Fehlt die Bibliothek (native/bauen.sh nicht ausgeführt), rechnen die Aufrufer in Python weiter.
"""

from __future__ import annotations

import ctypes
import sys
import threading
from pathlib import Path

import numpy as np

_lib = None
_lock = threading.Lock()
_i8 = np.ctypeslib.ndpointer(np.int8, flags="C_CONTIGUOUS")
_u8 = np.ctypeslib.ndpointer(np.uint8, flags="C_CONTIGUOUS")
_f8 = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")


def _pfad() -> Path:
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    return Path(__file__).resolve().parent.parent.parent / "_native" / f"libdatvc.{endung}"


def verfuegbar() -> bool:
    try:
        bibliothek()
        return True
    except (OSError, RuntimeError):
        return False


def bibliothek():
    global _lib
    with _lock:
        if _lib is None:
            p = _pfad()
            if not p.exists():
                raise RuntimeError(f"DATV-Bibliothek fehlt ({p}) – native/bauen.sh ausführen")
            lib = ctypes.CDLL(str(p))
            lib.datv_viterbi_block.argtypes = [_i8, _i8, ctypes.c_long, _i8, _u8]
            lib.datv_viterbi_block.restype = ctypes.c_int
            lib.datv_viterbi_neu.argtypes = [_i8, ctypes.c_long]
            lib.datv_viterbi_neu.restype = ctypes.c_void_p
            lib.datv_viterbi_frei.argtypes = [ctypes.c_void_p]
            lib.datv_viterbi_weiter.argtypes = [ctypes.c_void_p, _i8, _i8, ctypes.c_long, _u8]
            lib.datv_viterbi_weiter.restype = ctypes.c_long
            lib.datv_qpsk_pll.argtypes = [_f8, ctypes.c_long, ctypes.POINTER(ctypes.c_double),
                                          ctypes.POINTER(ctypes.c_double), ctypes.c_double, ctypes.c_double]
            lib.datv_rs_dekodieren.argtypes = [_u8]
            lib.datv_rs_dekodieren.restype = ctypes.c_int
            _lib = lib
        return _lib


def viterbi_block(x: np.ndarray, y: np.ndarray, ausg: np.ndarray) -> np.ndarray:
    """Ganzer Block, vollständige Rückverfolgung (bitgleich zur Python-Fassung)."""
    n = len(x)
    bits = np.zeros(n, np.uint8)
    if bibliothek().datv_viterbi_block(np.ascontiguousarray(x, np.int8), np.ascontiguousarray(y, np.int8), n,
                                       np.ascontiguousarray(ausg, np.int8).ravel(), bits) != 0:
        raise MemoryError("Viterbi: kein Speicher")
    return bits


class ViterbiStrom:
    """Fortlaufender Dekoder; die Bits kommen um `tiefe` Schritte verzögert heraus."""

    def __init__(self, ausg: np.ndarray, tiefe: int = 256):
        self._lib = bibliothek()
        self._h = self._lib.datv_viterbi_neu(np.ascontiguousarray(ausg, np.int8).ravel(), tiefe)
        if not self._h:
            raise MemoryError("Viterbi: kein Speicher")

    def __call__(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        bits = np.zeros(len(x) + 4096, np.uint8)
        n = self._lib.datv_viterbi_weiter(self._h, np.ascontiguousarray(x, np.int8),
                                          np.ascontiguousarray(y, np.int8), len(x), bits)
        if n < 0:
            raise MemoryError("Viterbi: kein Speicher")
        return bits[:n]

    def __del__(self):
        h, self._h = getattr(self, "_h", None), None
        if h:
            self._lib.datv_viterbi_frei(h)


def qpsk_pll(s: np.ndarray, zustand: list[float], k_f: float = 1e-4, k_p: float = 0.02) -> np.ndarray:
    """Entscheidungsgestützte QPSK-PLL; `zustand` = [Phase, Frequenz] wird fortgeschrieben."""
    feld = np.ascontiguousarray(np.asarray(s, np.complex128)).view(np.float64).copy()
    ph, fr = ctypes.c_double(zustand[0]), ctypes.c_double(zustand[1])
    bibliothek().datv_qpsk_pll(feld, len(s), ctypes.byref(ph), ctypes.byref(fr), k_f, k_p)
    zustand[0], zustand[1] = ph.value, fr.value
    return feld.view(np.complex128)


def rs_dekodieren(block: bytes) -> tuple[bytes | None, int]:
    """204 Byte → (korrigiertes Wort oder None, Zahl korrigierter Bytes)."""
    feld = np.frombuffer(block, np.uint8).copy()
    n = bibliothek().datv_rs_dekodieren(feld)
    return (feld.tobytes(), n) if n >= 0 else (None, -1)
