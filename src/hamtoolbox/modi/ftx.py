"""FT8/FT4-Dekodierung über libftx (C++, aus Minimal-FTx, Port von FTx-Decoder) per ctypes.

Die Bibliothek liegt nach `native/bauen.sh` unter `hamtoolbox/_native/libftxc.*`. Ein `FtxDecoder` hält
die Rufzeichen-Streuwerte über die Slots hinweg (für <…>-Rufzeichen).
"""

from __future__ import annotations

import ctypes
import os
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RATE = 12_000
PERIODE_S = {"FT8": 15.0, "FT4": 7.5}
#: Länge einer Aussendung (79 bzw. 105 Symbole)
DAUER_S = {"FT8": 12.64, "FT4": 5.04}
TONABSTAND_HZ = {"FT8": 6.25, "FT4": 20.833}
_PUFFER = 1 << 20


@dataclass(frozen=True)
class Dekodierung:
    snr_db: int
    dt: float
    freq_hz: float
    methode: str
    korrigiert: int
    sync: float
    sender: str
    gerufen: str
    locator: str
    art: str
    text: str
    drift_hz_s: float = 0.0
    slot_beginn: float = 0.0

    def zeile(self) -> str:
        return f"{self.snr_db:+4d} {self.dt:4.1f} {self.freq_hz:5.0f} ~  {self.text}"


def _bibliothek_pfad() -> Path:
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    return Path(__file__).resolve().parent.parent / "_native" / f"libftxc.{endung}"


_lib = None
_lib_lock = threading.Lock()


def bibliothek():
    global _lib
    with _lib_lock:
        if _lib is None:
            pfad = _bibliothek_pfad()
            if not pfad.exists():
                raise RuntimeError(f"libftx fehlt ({pfad}) – bitte native/bauen.sh ausführen")
            lib = ctypes.CDLL(str(pfad))
            lib.ftx_decoder_new.restype = ctypes.c_void_p
            lib.ftx_decoder_free.argtypes = [ctypes.c_void_p]
            lib.ftx_decoder_add_call.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            lib.ftx_decode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_double), ctypes.c_int, ctypes.c_int,
                                       ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
                                       ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_char_p,
                                       ctypes.c_int]
            lib.ftx_decode.restype = ctypes.c_int
            lib.ftx_encode_tones.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_int]
            lib.ftx_gfsk_phase.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_int, ctypes.c_double,
                                           ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.c_int]
            _lib = lib
        return _lib


class FtxDecoder:
    def __init__(self, threads: int | None = None):
        self._lib = bibliothek()
        self._h = ctypes.c_void_p(self._lib.ftx_decoder_new())
        self.threads = threads or max(1, min(8, (os.cpu_count() or 2) - 1))
        self._puffer = ctypes.create_string_buffer(_PUFFER)
        self._lock = threading.Lock()

    def __del__(self):
        h = getattr(self, "_h", None)
        if h:
            self._lib.ftx_decoder_free(h)

    def dekodiere(self, audio: np.ndarray, modus: str = "FT8", eigen: str = "", gegen: str = "",
                  zeitbudget_s: float = 0.0, f_min: float = 200.0, f_max: float = 3000.0) -> list[Dekodierung]:
        """`audio`: reell, 12 kS/s, ab Slotbeginn."""
        x = np.ascontiguousarray(audio, dtype=np.float64)
        with self._lock:
            n = self._lib.ftx_decode(self._h, x.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), len(x), RATE,
                                     modus.encode(), eigen.upper().encode(), gegen.upper().encode(), self.threads,
                                     zeitbudget_s, f_min, f_max, self._puffer, _PUFFER)
            text = self._puffer.value.decode(errors="replace")
        if n < 0:
            raise RuntimeError(f"libftx: Fehler {n}")
        ergebnis = []
        for zeile in text.splitlines():
            f = zeile.split("\t")
            if len(f) < 11:
                continue
            # DT wie bei WSJT-X: bezogen auf den Sollbeginn 0,5 s nach Slotbeginn (libftx: ab Slotbeginn)
            ergebnis.append(Dekodierung(int(f[0]), round(float(f[1]) - 0.5, 2), float(f[2]), f[3], int(f[4]),
                                        float(f[5]),
                                        f[6], f[7], f[8], f[9], "\t".join(f[10:])))
        return ergebnis


def toene(text: str, modus: str = "FT8") -> np.ndarray:
    """Nachricht → Kanalsymbole (FT8: 79, FT4: 105). Wirft ValueError, wenn nicht kodierbar."""
    puffer = (ctypes.c_int * 256)()
    n = bibliothek().ftx_encode_tones(modus.encode(), text.upper().encode(), puffer, 256)
    if n <= 0:
        raise ValueError(f"Nachricht nicht kodierbar: {text!r}")
    return np.array(puffer[:n], dtype=np.int32)


def gfsk_phase(symbole: np.ndarray, modus: str = "FT8", ton0_hz: float = 1500.0, rate: int = RATE) -> np.ndarray:
    """Phasenverlauf (rad) des GFSK-Signals bei `rate`, Ton 0 bei `ton0_hz`."""
    s = np.ascontiguousarray(symbole, dtype=np.int32)
    maximal = int(DAUER_S[modus] * rate) + 2 * rate
    phase = np.zeros(maximal, np.float64)
    n = bibliothek().ftx_gfsk_phase(modus.encode(), s.ctypes.data_as(ctypes.POINTER(ctypes.c_int)), len(s),
                                    float(ton0_hz), int(rate), phase.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                                    maximal)
    if n <= 0:
        raise RuntimeError(f"libftx gfsk_phase: Fehler {n} (Rate {rate} passt nicht zur Symbolrate?)")
    return phase[:n]
