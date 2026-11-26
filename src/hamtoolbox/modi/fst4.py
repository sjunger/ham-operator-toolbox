"""FST4 und FST4W (K1JT, WSJT-X) über die Originalquellen (`native/fst4`, libfst4c).

* FST4: Langsam-QSOs mit FT8-Nachrichten (77 Bit, LDPC 240/101 + CRC24), Perioden 15 … 1800 s.
* FST4W: Bakenbetrieb wie WSPR (50 Bit, LDPC 240/74 + CRC24), Perioden 120, 300, 900, 1800 s.

160 Symbole (5 × 8 Sync, 4 × 30 Daten), 4-GFSK mit BT 2 und Tonabstand 12000/NSPS. Die Signalfrequenz ist die
Mitte der vier Töne. Beginn 1 s nach Periodenbeginn.
"""

from __future__ import annotations

import ctypes
import sys
import tempfile
import threading
from dataclasses import dataclass
from functools import lru_cache
from math import erf, log, pi, sqrt
from pathlib import Path

import numpy as np

RATE = 12_000
NN = 160
#: Abtastwerte je Symbol je Periode (fst4_decode.f90)
NSPS = {15: 720, 30: 1680, 60: 3888, 120: 8200, 300: 21504, 900: 66560, 1800: 134400}
PERIODEN_FST4W = (120, 300, 900, 1800)
START_S = 1.0
MAXERG = 50

_NATIV = Path(__file__).resolve().parent.parent / "_native"
_lock = threading.Lock()
_DATEN = Path(tempfile.gettempdir()) / "hamtoolbox_fst4"


@lru_cache(maxsize=1)
def _lib():
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    lib = ctypes.CDLL(str(_NATIV / f"libfst4c.{endung}"))
    lib.fst4_c_encode.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p]
    lib.fst4_c_decode.argtypes = [ctypes.POINTER(ctypes.c_int16)] + [ctypes.c_int] * 8 + [ctypes.c_char_p] * 3 + \
        [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float),
         ctypes.POINTER(ctypes.c_int)]
    return lib


def verfuegbar() -> bool:
    try:
        _lib()
        return True
    except OSError:
        return False


def tonabstand(periode: int) -> float:
    return RATE / NSPS[periode]


def dauer(periode: int) -> float:
    return NN * NSPS[periode] / RATE


def bandbreite(periode: int) -> float:
    return 4 * tonabstand(periode)


def toene(text: str, wspr: bool) -> tuple[np.ndarray, str]:
    """Nachricht → 160 Töne (0 … 3) und die Nachricht, wie sie empfangen wird."""
    t = (ctypes.c_int * NN)()
    gesendet = ctypes.create_string_buffer(38)
    with _lock:
        _lib().fst4_c_encode(text.upper().encode("ascii")[:37].ljust(37, b"\0"), int(wspr), t, gesendet)
    g = gesendet.raw[:37].decode("ascii", "replace").strip()
    if not g:
        raise ValueError(f"Nachricht nicht kodierbar: „{text}“")
    return np.frombuffer(bytes(t), np.int32).astype(np.int64), g


def _puls(nsps: int) -> np.ndarray:
    c = pi * sqrt(2 / log(2))
    tt = (np.arange(3 * nsps) - 1.5 * nsps) / nsps
    return np.array([0.5 * (erf(c * 2.0 * (t + 0.5)) - erf(c * 2.0 * (t - 0.5))) for t in tt])


def modus_aus_name(name: str) -> tuple[int, bool]:
    """„FST4-60“ → (60, False), „FST4W-120“ → (120, True)."""
    n = name.upper()
    wspr = n.startswith("FST4W-")
    if not (wspr or n.startswith("FST4-")):
        raise ValueError(f"Keine FST4-Betriebsart: {name}")
    periode = int(n.split("-", 1)[1])
    if periode not in NSPS or (wspr and periode not in PERIODEN_FST4W):
        raise ValueError(f"Periode {periode} s gibt es bei {name[:5]} nicht")
    return periode, wspr


def ist_fst4(modus: str) -> bool:
    try:
        modus_aus_name(modus)
        return True
    except (ValueError, IndexError):
        return False


def startversatz(periode: int) -> float:
    return 0.5 if periode == 15 else START_S


def phase(tone: np.ndarray, periode: int, f_mitte: float, rate: int = RATE) -> np.ndarray:
    """4-GFSK-Phase wie gen_fst4wave (BT 2, Mitte der Töne bei `f_mitte`) bei `rate`."""
    nsps = int(round(NSPS[periode] * rate / RATE))
    dphi = np.zeros((len(tone) + 2) * nsps)
    spitze = 2 * pi / nsps
    p = _puls(nsps)
    for j, t in enumerate(tone):
        dphi[j * nsps:j * nsps + 3 * nsps] += spitze * p * t
    dphi += 2 * pi * (f_mitte - 1.5 * rate / nsps) / rate
    return np.cumsum(dphi[nsps:(len(tone) + 1) * nsps])


@dataclass(frozen=True)
class Empfangen:
    snr_db: int
    dt: float
    freq_hz: float           # Audiofrequenz von Ton 0 über Dial (wie WSJT-X)
    text: str


def dekodierungen(audio: np.ndarray, modus: str, f_min: float = 200.0, f_max: float = 3000.0, f_rx: float = 1500.0,
                  eigen: str = "", gegen: str = "") -> list:
    """Für den Slot-Dekodierer: Ergebnisse als `ftx.Dekodierung` (Sender, Gerufener, Locator wie bei FT8)."""
    import re

    from hamtoolbox.modi.ftx import Dekodierung
    periode, wspr = modus_aus_name(modus)
    aus = []
    for e in dekodiere(audio, periode, wspr, int(f_min), int(f_max), int(f_rx), eigen=eigen, gegen=gegen):
        w = e.text.split()
        if wspr:
            sender, gerufen, loc = (w[0].strip("<>") if w else ""), "", (w[1] if len(w) > 2 else "")
        else:
            sender = w[1] if len(w) > 1 else ""
            gerufen = w[0] if w else ""
            loc = w[2] if len(w) > 2 and re.fullmatch(r"[A-R]{2}\d{2}", w[2]) else ""
        aus.append(Dekodierung(e.snr_db, e.dt, e.freq_hz, modus, 0, 0.0, sender, gerufen, loc,
                               "WSPR" if wspr else "Standard", e.text))
    return aus


def dekodiere(audio: np.ndarray, periode: int, wspr: bool, f_von: int = 200, f_bis: int = 3000, f_qso: int = 1500,
              toleranz: int = 100, tiefe: int = 3, eigen: str = "", gegen: str = "") -> list[Empfangen]:
    """Audio einer Periode (12 kHz, reell, ab Periodenbeginn) dekodieren."""
    x = np.asarray(audio, np.float64)
    spitze = float(np.max(np.abs(x))) if len(x) else 0.0
    x16 = np.ascontiguousarray((x / spitze * 10_000).astype(np.int16) if spitze > 0 else np.zeros(len(x), np.int16))
    text = ctypes.create_string_buffer(37 * MAXERG)
    snr = (ctypes.c_int * MAXERG)()
    dt = (ctypes.c_float * MAXERG)()
    fr = (ctypes.c_float * MAXERG)()
    n = ctypes.c_int(0)
    _DATEN.mkdir(exist_ok=True)
    with _lock:
        _lib().fst4_c_decode(x16.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), len(x16), int(periode), int(f_von),
                             int(f_bis), int(f_qso), int(toleranz), int(wspr), int(tiefe),
                             eigen.upper().encode()[:12].ljust(12, b"\0"), gegen.upper().encode()[:12].ljust(12, b"\0"),
                             str(_DATEN).encode()[:499].ljust(500, b"\0"), text, snr, dt, fr, ctypes.byref(n))
    aus = []
    for i in range(n.value):
        t = text.raw[37 * i:37 * (i + 1)].decode("ascii", "replace").strip()
        aus.append(Empfangen(snr[i], round(dt[i], 2), float(fr[i]), t))
    return aus
