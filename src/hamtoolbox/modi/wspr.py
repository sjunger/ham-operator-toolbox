"""WSPR (Weak Signal Propagation Reporter, K1JT) über die Originalquellen aus WSJT-X (`native/wspr`).

* Senden: Nachricht „RUF LOC4 dBm“ → 162 Kanalsymbole (`get_wspr_channel_symbols`, libwsprc) → 4-FSK mit
  stetiger Phase, Tonabstand 12000/8192 ≈ 1,465 Hz, Symboldauer 8192/12000 ≈ 0,683 s (110,6 s), Beginn 1 s nach
  der geraden Minute.
* Empfang: 120 s Audio (12 kHz) als WAV an den Originaldekoder `hamtoolbox-wsprd` (wie WSJT-X), Ausgabe einlesen.
"""

from __future__ import annotations

import ctypes
import re
import subprocess
import sys
import tempfile
import threading
import wave
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

RATE = 12_000
NSPS = 8192
SYMBOLE = 162
TONABSTAND = RATE / NSPS                  # 1,4648 Hz
DAUER_S = SYMBOLE * NSPS / RATE           # 110,6 s
PERIODE_S = 120
START_S = 1.0
BANDBREITE_HZ = 4 * TONABSTAND            # ≈ 6 Hz
#: Leistungsangaben, die WSPR zulässt (dBm, Endziffer 0, 3 oder 7)
DBM = [0, 3, 7, 10, 13, 17, 20, 23, 27, 30, 33, 37, 40, 43, 47, 50, 53, 57, 60]

_NATIV = Path(__file__).resolve().parent.parent / "_native"
_lock = threading.Lock()


@lru_cache(maxsize=1)
def _lib():
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    lib = ctypes.CDLL(str(_NATIV / f"libwsprc.{endung}"))
    lib.hamtoolbox_wspr_symbole.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_ubyte)]
    lib.hamtoolbox_wspr_symbole.restype = ctypes.c_int
    return lib


def dekoder() -> Path:
    return _NATIV / ("hamtoolbox-wsprd.exe" if sys.platform == "win32" else "hamtoolbox-wsprd")


def verfuegbar() -> bool:
    try:
        _lib()
    except OSError:
        return False
    return dekoder().exists()


def dbm_aus_watt(w: float) -> int:
    """Leistung in W → nächste zulässige dBm-Angabe."""
    d = 10 * np.log10(max(w, 1e-3) * 1000)
    return min(DBM, key=lambda x: abs(x - d))


def nachricht(ruf: str, locator: str, dbm: int) -> str:
    return f"{ruf.upper()} {locator[:4].upper()} {int(dbm)}"


def symbole(text: str) -> np.ndarray:
    """Nachricht → 162 Kanalsymbole (0 … 3)."""
    aus = (ctypes.c_ubyte * SYMBOLE)()
    with _lock:
        ok = _lib().hamtoolbox_wspr_symbole(text.upper().encode("ascii"), aus)
    if not ok:
        raise ValueError(f"WSPR-Nachricht nicht kodierbar: „{text}“ (Rufzeichen, 4-stelliger Locator, dBm)")
    return np.frombuffer(bytes(aus), np.uint8).copy()


def phase(text: str, ton0_hz: float = 1_500.0, rate: int = RATE) -> np.ndarray:
    """Phase des 4-FSK-Signals (Ton 0 bei `ton0_hz`) mit stetiger Phase bei `rate`."""
    s = symbole(text)
    nsps = int(round(NSPS * rate / RATE))
    f = ton0_hz + np.repeat(s.astype(np.float64), nsps) * TONABSTAND
    return 2 * np.pi * np.cumsum(f) / rate


@dataclass(frozen=True)
class Empfangen:
    snr_db: int
    dt: float
    freq_hz: float           # Signalfrequenz absolut (Dial + Audio)
    drift: int
    text: str

    @property
    def rufzeichen(self) -> str:
        return self.text.split()[0].strip("<>") if self.text.split() else ""

    @property
    def locator(self) -> str:
        t = self.text.split()
        return t[1] if len(t) >= 3 and re.fullmatch(r"[A-R]{2}\d{2}([a-x]{2})?", t[1], re.I) else ""

    @property
    def dbm(self) -> int | None:
        t = self.text.split()
        return int(t[-1]) if t and t[-1].lstrip("-").isdigit() else None


_ZEILE = re.compile(r"^\s*\d{4}\s+(-?\d+)\s+(-?[\d.]+)\s+([\d.]+)\s+(-?\d+)\s+(.+?)\s*$")


def dekodiere(audio: np.ndarray, dial_hz: float, tief: bool = True, arbeitsordner: Path | None = None) -> list[Empfangen]:
    """120 s Audio (12 kHz, reell, ab Periodenbeginn) mit dem Originaldekoder auswerten."""
    x = np.asarray(audio, np.float64)
    spitze = float(np.max(np.abs(x))) if len(x) else 0.0
    x16 = (np.clip(x / spitze * 0.5, -1, 1) * 32767).astype("<i2") if spitze > 0 else np.zeros(len(x), "<i2")
    with tempfile.TemporaryDirectory(dir=arbeitsordner) as ordner:
        wav = Path(ordner) / "000000_0000.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(x16.tobytes())
        argumente = [str(dekoder()), "-a", ordner, "-f", f"{dial_hz / 1e6:.6f}"] + (["-d"] if tief else []) + [str(wav)]
        erg = subprocess.run(argumente, capture_output=True, text=True, timeout=120, cwd=ordner)
    aus = []
    for zeile in erg.stdout.splitlines():
        m = _ZEILE.match(zeile)
        if m and "<DecodeFinished>" not in zeile:
            aus.append(Empfangen(int(m[1]), float(m[2]), float(m[3]) * 1e6, int(m[4]), m[5].strip()))
    return aus


def ist_wspr(modus: str) -> bool:
    return modus.upper() == "WSPR"


def dekodierungen(audio: np.ndarray, f_min: float = 1_300.0, f_max: float = 1_700.0) -> list:
    """Für den Slot-Dekodierer: Ergebnisse als `ftx.Dekodierung` (Frequenz als Audio über Dial)."""
    from hamtoolbox.modi.ftx import Dekodierung
    aus = []
    for e in dekodiere(audio, 0.0):
        if not f_min - 200 <= e.freq_hz <= f_max + 200:
            continue
        aus.append(Dekodierung(e.snr_db, e.dt, e.freq_hz, "WSPR", 0, 0.0, e.rufzeichen, "", e.locator, "WSPR",
                               e.text, drift_hz_s=e.drift / 60.0))
    return aus
