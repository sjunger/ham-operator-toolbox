"""C-Kern für DATV (native/datv/datv.c → hamtoolbox/_native/libdatvc.*): Vorstufe (Gleichanteil, Mischer,
Umtaster, RRC), Viterbi, QPSK-PLL und Reed-Solomon RS(204,188) – Korrektur beim Empfang, Kodierung beim Senden.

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
            lib.datv_rs_kodieren.argtypes = [_u8, _u8, ctypes.c_long]
            _f4 = np.ctypeslib.ndpointer(np.float32, flags="C_CONTIGUOUS")
            lib.datv_vorstufe_neu.argtypes = [ctypes.c_int, ctypes.c_int, _f4, ctypes.c_int, _f4, ctypes.c_int,
                                              ctypes.c_double, ctypes.c_double, ctypes.c_double]
            lib.datv_vorstufe_neu.restype = ctypes.c_void_p
            _i4 = np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS")
            lib.datv_ldpc.argtypes = [_f4, ctypes.c_int, _i4, ctypes.c_int, _i4, ctypes.c_int, ctypes.c_float,
                                      _u8, _f4, _f4, _f4]
            lib.datv_ldpc.restype = ctypes.c_int
            lib.datv_bch_kodieren.argtypes = [_u8, ctypes.c_long, _u8, ctypes.c_int, _u8]
            lib.datv_crc8.argtypes = [_u8, ctypes.c_long]
            lib.datv_crc8.restype = ctypes.c_int
            lib.datv_dvbt_weich.argtypes = [_f4, _f4, _f4, ctypes.c_int, ctypes.c_int, _i8, _f4, _u8, ctypes.c_int,
                                            _i4, ctypes.c_int, _i4, _i4, _f4, _f4, _f4, _f8]
            lib.datv_vorstufe_frei.argtypes = [ctypes.c_void_p]
            lib.datv_vorstufe.argtypes = [ctypes.c_void_p, _f4, ctypes.c_long, _f4, ctypes.c_long]
            lib.datv_vorstufe.restype = ctypes.c_long
            _lib = lib
        return _lib


def viterbi_block(x: np.ndarray, y: np.ndarray, ausg: np.ndarray) -> np.ndarray:
    """Ganzer Block, vollständige Rückverfolgung. x/y: weiche Werte (int8, positiv = Bit 0, 0 = ausgelassen);
    mit ±127 aus harten Bits bitgleich zur Python-Fassung (`dvbs.weich`)."""
    n = len(x)
    bits = np.zeros(n, np.uint8)
    if bibliothek().datv_viterbi_block(np.ascontiguousarray(x, np.int8), np.ascontiguousarray(y, np.int8), n,
                                       np.ascontiguousarray(ausg, np.int8).ravel(), bits) != 0:
        raise MemoryError("Viterbi: kein Speicher")
    return bits


class ViterbiStrom:
    """Fortlaufender Dekoder (weiche Werte wie `viterbi_block`); die Bits kommen um `tiefe` Schritte verzögert."""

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


def rs_kodieren(pakete: bytes) -> bytes:
    """n·188 Byte → n·204 Byte (je Paket 16 Prüfbytes angehängt)."""
    ein = np.frombuffer(pakete, np.uint8).copy()
    n = len(ein) // 188
    aus = np.zeros(n * 204, np.uint8)
    bibliothek().datv_rs_kodieren(ein, aus, n)
    return aus.tobytes()


class Vorstufe:
    """Gleichanteil-Sperre, Mischen (−osz_hz), Polyphasen-Umtaster L/M mit Tiefpass h und optional FIR f am
    Ausgang (z. B. RRC) – in einem Durchlauf im C-Kern, Zustand fortlaufend."""

    def __init__(self, l: int, m: int, h: np.ndarray, f: np.ndarray | None, dc_r: float, osz_hz: float, rate: float):
        self._lib = bibliothek()
        self.l, self.m = l, m
        h = np.ascontiguousarray(h, np.float32)
        f = np.ascontiguousarray(f if f is not None else np.zeros(0), np.float32)
        self._h = self._lib.datv_vorstufe_neu(l, m, h, len(h), f, len(f), dc_r, osz_hz, rate)
        if not self._h:
            raise MemoryError("Vorstufe: kein Speicher")

    def __call__(self, iq: np.ndarray) -> np.ndarray:
        ein = np.ascontiguousarray(iq, np.complex64).view(np.float32)
        n = len(ein) // 2
        aus = np.empty(2 * (n * self.l // self.m + 8), np.float32)
        k = self._lib.datv_vorstufe(self._h, ein, n, aus, len(aus) // 2)
        if k < 0:
            raise MemoryError("Vorstufe: kein Speicher")
        return aus[:2 * k].view(np.complex64)

    def __del__(self):
        h, self._h = getattr(self, "_h", None), None
        if h:
            self._lib.datv_vorstufe_frei(h)


def dvbt_weich(zellen: np.ndarray, gewicht: np.ndarray, v: int, tab: dict, ungerade: int) -> tuple[float, float]:
    """DVB-T-Zellen → weiche Werte (float, entschachtelt) in tab["aus"]; liefert (Fehler-, Signalleistung) je Zelle."""
    zr = np.ascontiguousarray(zellen.real, np.float32)
    zi = np.ascontiguousarray(zellen.imag, np.float32)
    g = np.ascontiguousarray(gewicht, np.float32)
    f = np.zeros(2)
    bibliothek().datv_dvbt_weich(zr, zi, g, len(zr), v, tab["achse"], tab["stufen"], tab["eins"], tab["nlev"],
                                 tab["h"], ungerade, tab["bit_idx"], tab["perm"], tab["llr"], tab["lw"], tab["aus"], f)
    return f[0] / len(zr), f[1] / len(zr)


def ldpc(llr: np.ndarray, start: np.ndarray, var: np.ndarray, n_pruef: int, iterationen: int = 40,
         faktor: float = 0.75) -> tuple[np.ndarray, bool]:
    """LDPC Min-Sum (DVB-S2). llr > 0 ⇒ Bit 0. Liefert (harte Bits, Syndrom null)."""
    l = np.ascontiguousarray(llr, np.float32)
    n_kanten = len(var)
    hart = np.zeros(len(l), np.uint8)
    it = bibliothek().datv_ldpc(l, len(l), start, n_pruef, var, iterationen, faktor, hart,
                                np.empty(n_kanten, np.float32), np.empty(n_kanten, np.float32),
                                np.empty(len(l), np.float32))
    return hart, it > 0


def bch_kodieren(nachricht: np.ndarray, g_hoch: np.ndarray) -> np.ndarray:
    """DVB-S2-BCH: Prüfbits (r = len(g_hoch) − 1) zur Nachricht (Bits, höchster Grad zuerst)."""
    m = np.ascontiguousarray(nachricht, np.uint8)
    g = np.ascontiguousarray(g_hoch, np.uint8)
    p = np.zeros(len(g) - 1, np.uint8)
    bibliothek().datv_bch_kodieren(m, len(m), g, len(g) - 1, p)
    return p


def crc8(daten: np.ndarray) -> int:
    d = np.ascontiguousarray(daten, np.uint8)
    return int(bibliothek().datv_crc8(d, len(d)))
