"""LQ8 (Luis Quesada HB9IPH, lq_lib, MIT): 8-GFSK wie FT8 (79 Töne, 6,25 Hz, 12,64 s im 15-s-Raster), aber andere
Nachrichten, Synchronisation und Fehlerkorrektur. Ein QSO braucht vier Aussendungen (siehe `nachrichten.lq8`).

Kodierung und Dekodierung macht `_native/liblqc` (native/lq). Den Beginn im Slot nennt die Beschreibung von lq_lib
nicht; wie bei FT8 angenommen: 0,5 s nach Slotbeginn.
"""

from __future__ import annotations

import ctypes
import os
import threading

import numpy as np

from hamtoolbox import nativ

RATE = 12_000
PERIODE_S = 15.0
DAUER_S = 12.64
TONABSTAND_HZ = 6.25
BANDBREITE_HZ = 50.0
STARTVERSATZ_S = 0.5
#: Grenzen des Rapports im Nachrichtenformat (dB)
RAPPORT = (-26, 5)
_PUFFER = 1 << 18
_MERKEN = 2_000

_lib = None
_lib_lock = threading.Lock()


def ist_lq8(modus: str) -> bool:
    return modus.upper() == "LQ8"


def bibliothek():
    global _lib
    with _lib_lock:
        if _lib is None:
            pfad = nativ.pfad("liblqc")
            if not pfad.exists():
                raise RuntimeError(f"LQ8 library missing ({pfad}) – please run native/bauen.sh")
            lib = nativ.lade(pfad)
            lib.lq_kodiere.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_int, ctypes.c_char_p,
                                       ctypes.c_int]
            lib.lq_dekodiere.argtypes = [ctypes.POINTER(ctypes.c_float), ctypes.c_int, ctypes.c_double, ctypes.c_double,
                                         ctypes.c_double, ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p,
                                         ctypes.c_int]
            _lib = lib
        return _lib


def kodiere(text: str) -> tuple[np.ndarray, str]:
    """Nachricht → (79 Töne, Text, wie ihn die Gegenstelle liest). Wirft ValueError, wenn nicht kodierbar."""
    toene = (ctypes.c_int * 79)()
    gelesen = ctypes.create_string_buffer(256)
    n = bibliothek().lq_kodiere(text.strip().upper().encode("utf-8"), toene, 79, gelesen, 256)
    if n != 79:
        raise ValueError(f"Message cannot be encoded in LQ8: {text!r}")
    return np.array(toene, dtype=np.int32), gelesen.value.decode("utf-8", "replace")


def toene(text: str) -> np.ndarray:
    """79 Töne zum Senden. Wirft ValueError auch, wenn die Gegenstation fehlt oder freier Text nicht ganz hineinpasst."""
    text = " ".join(text.upper().split())
    if "<DX>" in text:
        raise ValueError("DX Call is missing")
    t, gelesen = kodiere(text)
    if text != gelesen and text.startswith(gelesen) and not text.startswith("CQ "):     # CQ: Locator darf entfallen
        raise ValueError(f"Text too long for LQ8 – only {gelesen!r} would be sent")
    return t


class Lq8Decoder:
    """Merkt sich offen gehörte Rufzeichen, um die Streuwerte in <…> aufzulösen."""

    def __init__(self, faeden: int | None = None):
        self._lib = bibliothek()
        self.faeden = faeden or max(1, min(8, (os.cpu_count() or 2) - 1))
        self._gehoert: dict[str, None] = {}
        self._puffer = ctypes.create_string_buffer(_PUFFER)
        self._lock = threading.Lock()

    def dekodiere(self, audio: np.ndarray, eigen: str = "", gegen: str = "", f_min: float = 200.0,
                  f_max: float = 3000.0, tief: bool = True) -> list:
        """`audio`: reell, 12 kS/s, ab Slotbeginn."""
        from hamtoolbox.modi.ftx import Dekodierung
        x = np.ascontiguousarray(audio, dtype=np.float32)
        with self._lock:
            bekannt = [r for r in (gegen.strip().upper(), eigen.strip().upper()) if r]
            bekannt += [r for r in reversed(self._gehoert) if r not in bekannt]     # zuletzt gehörte zuerst
            n = self._lib.lq_dekodiere(x.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), len(x), float(RATE), f_min,
                                       f_max, self.faeden, int(tief), " ".join(bekannt).encode("utf-8", "ignore"),
                                       self._puffer, _PUFFER)
            if n < 0:
                raise RuntimeError(f"LQ8 decoder: error {n}")
            aus = []
            for zeile in self._puffer.value.decode("utf-8", "replace").splitlines():
                f = zeile.split("\t")
                if len(f) < 8:
                    continue
                sender = "" if "." in f[3] else f[3]                 # „...“: Streuwert unbekannt
                aus.append(Dekodierung(int(f[0]), round(float(f[1]) - STARTVERSATZ_S, 2), float(f[2]), "LQ8", 0, 0.0,
                                       sender, f[4], f[5], f[6], f[7]))
                if sender and f"<{sender}>" not in f[7]:
                    self._gehoert.pop(sender, None)
                    self._gehoert[sender] = None
            while len(self._gehoert) > _MERKEN:
                self._gehoert.pop(next(iter(self._gehoert)))
        return aus
