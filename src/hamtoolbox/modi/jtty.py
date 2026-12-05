"""JTTY (WSJT-X 3.2.0-rc1): Tastatur-zu-Tastatur-Betriebsart ohne UTC-Raster.

Grundlage ist der Original-Fortrancode aus WSJT-X (`lib/jtty`, GPL-3.0), als `libjttyc` gebaut
(`native/jtty`). Hier liegen die Python-Anbindung, die Erzeugung des Sendesignals und ein
Dauerempfänger, der das Audio fortlaufend an den JTTY-Decoder gibt und neue Nachrichten meldet.

Signal: Rahmen von 1,888 s (13 Synchron- + 46 Datensymbole), 4-GFSK, 31,25 Baud, BT 2,0, ≈ 127 Hz.
Eine Nachricht hat 1 … 16 Rahmen; Rahmen tragen eine Kennung, sodass eine Nachricht im Empfang
fortgeschrieben wird, bis das Ende-Bit kommt.

Status: Release-Kandidat; das Format kann sich bis zur Freigabe ändern (vorgemerkt: eigene
Umsetzung, sobald der Standard fest ist).
"""

from __future__ import annotations

import ctypes
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from hamtoolbox import nativ

log = logging.getLogger(__name__)

RATE = 12_000
NSPS = 384
BAUD = RATE / NSPS                  # 31,25
SYMBOLE_JE_RAHMEN = 59
RAHMEN_S = SYMBOLE_JE_RAHMEN * NSPS / RATE   # 1,888
BANDBREITE = 4 * BAUD               # ≈ 125–127 Hz
MAX_PUFFER_S = 120.0                # danach beginnt der Empfangspuffer neu
FFTW_PLANUNG_S = 0.2                # Höchstzeit je FFTW-Plan (s)

_lib = None
_lib_lock = threading.Lock()


def _pfad() -> Path:
    return nativ.pfad("libjttyc")


def verfuegbar() -> bool:
    return _pfad().exists()


def bibliothek():
    global _lib
    with _lib_lock:
        if _lib is None:
            p = _pfad()
            if not p.exists():
                raise RuntimeError(f"JTTY library missing ({p}) – run native/bauen.sh with gfortran")
            lib = nativ.lade(p)
            lib.jtty_c_encode.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                                          ctypes.c_char_p]
            lib.jtty_c_wave.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_int, ctypes.c_float,
                                        ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_int)]
            lib.jtty_c_feed.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_float, ctypes.c_float]
            lib.jtty_c_updates.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int64),
                                           ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float),
                                           ctypes.POINTER(ctypes.c_bool), ctypes.POINTER(ctypes.c_int)]
            if hasattr(lib, "jtty_c_fftw_zeitlimit"):   # FFTW_MEASURE-Planung begrenzen (Linux arm64 sonst ~30 s)
                lib.jtty_c_fftw_zeitlimit.argtypes = [ctypes.c_double]
                lib.jtty_c_fftw_zeitlimit(FFTW_PLANUNG_S)
            _lib = lib
        return _lib


def kodieren(text: str) -> tuple[np.ndarray, str]:
    """Text → (Kanalsymbole 0…3, normalisierte Nachricht). Wirft ValueError, wenn nicht sendbar."""
    roh = text.encode("ascii", errors="replace")[:80].ljust(80) + b"\0"
    toene = (ctypes.c_int * (SYMBOLE_JE_RAHMEN * 16))()
    n = ctypes.c_int(0)
    norm = ctypes.create_string_buffer(81)
    bibliothek().jtty_c_encode(roh, toene, ctypes.byref(n), norm)
    if n.value <= 0:
        raise ValueError(f"JTTY: message cannot be sent (too long or invalid): {text!r}")
    return np.array(toene[:n.value], dtype=np.int32), norm.value.decode(errors="replace").strip()


def audio(toene: np.ndarray, f0: float = 1500.0) -> np.ndarray:
    """Kanalsymbole → reelles Audio (12 kS/s, Ton 0 bei f0), wie WSJT-X es sendet."""
    n = ctypes.c_int(len(toene) * NSPS)
    w = (ctypes.c_float * n.value)()
    t = (ctypes.c_int * len(toene))(*map(int, toene))
    bibliothek().jtty_c_wave(t, len(toene), float(f0), w, ctypes.byref(n))
    return np.array(w[:n.value], dtype=np.float64)


def phase12(text: str) -> np.ndarray:
    """Phasenverlauf (12 kS/s, Ton 0 bei 0 Hz) für den Sender: analytisches Signal des Originalaudios."""
    f0 = 1500.0
    a = audio(kodieren(text)[0], f0)
    spek = np.fft.fft(a)
    spek[len(a) // 2:] = 0
    ph = np.unwrap(np.angle(np.fft.ifft(2 * spek)))
    return ph - 2 * np.pi * f0 * np.arange(len(a)) / RATE


@dataclass
class JttyMeldung:
    kennung: int        # Nachrichtenkennung des Decoders (Fortschreibungen tragen dieselbe)
    text: str
    freq_hz: float
    beginn_s: float     # Synchronzeitpunkt bezogen auf den Pufferbeginn
    fertig: bool        # Ende-Bit empfangen
    t_utc: float | None = None


class JttyEmpfaenger:
    """Fortlaufender JTTY-Empfang aus reellem 12-kS/s-Audio. `zufuehren()` ist thread-sicher; das
    Dekodieren läuft in einem eigenen Thread etwa zweimal je Sekunde."""

    def __init__(self, melden: Callable[[JttyMeldung], None], f_min: int = 200, f_max: int = 2800,
                 f0: float = 1500.0, ftol: float = 50.0):
        self.melden = melden
        self.f_min, self.f_max, self.f0, self.ftol = f_min, f_max, f0, ftol
        self._puffer = np.zeros(int(MAX_PUFFER_S * RATE), np.int16)
        self._n = 0
        self._t0: float | None = None
        self._lock = threading.Lock()
        self._neu = threading.Event()
        self._halt = threading.Event()
        self._pegel = 0.0
        self._faden = threading.Thread(target=self._lauf, name="jtty-dekodieren", daemon=True)
        self._neustart = True
        bibliothek()
        self._faden.start()

    def zufuehren(self, a: np.ndarray, t_utc: float | None = None) -> None:
        if not len(a):
            return
        with self._lock:
            # Pegel langsam nachführen und auf int16 skalieren (rms ≈ 2000)
            rms = float(np.sqrt(np.mean(a * a))) + 1e-12
            self._pegel = rms if not self._pegel else 0.98 * self._pegel + 0.02 * rms
            x = np.clip(a / self._pegel * 2000.0, -32767, 32767).astype(np.int16)
            if self._n + len(x) > len(self._puffer):
                # Puffer voll: die letzten 10 s behalten und neu beginnen (Decoder startet neu)
                behalten = int(10 * RATE)
                self._puffer[:behalten] = self._puffer[self._n - behalten:self._n]
                if self._t0 is not None:
                    self._t0 += (self._n - behalten) / RATE
                self._n = behalten
                self._neustart = True
            if self._t0 is None and t_utc is not None:
                self._t0 = t_utc - self._n / RATE
            self._puffer[self._n:self._n + len(x)] = x
            self._n += len(x)
        self._neu.set()

    def _lauf(self) -> None:
        lib = bibliothek()
        text = ctypes.create_string_buffer(30 * 80)
        ids = (ctypes.c_int64 * 30)()
        fr = (ctypes.c_float * 30)()
        ts = (ctypes.c_float * 30)()
        eom = (ctypes.c_bool * 30)()
        cnt = ctypes.c_int()
        while not self._halt.is_set():
            if not self._neu.wait(0.5):
                continue
            self._neu.clear()
            with self._lock:
                n = self._n
                kopie = (ctypes.c_int16 * n).from_buffer_copy(self._puffer[:n].tobytes())
                neustart, self._neustart = self._neustart, False
                t0 = self._t0
            try:
                if neustart:
                    lib.jtty_c_feed((ctypes.c_int16 * 1)(0), 1, self.f_min, self.f_max, self.f0, self.ftol)
                lib.jtty_c_feed(kopie, n, self.f_min, self.f_max, self.f0, self.ftol)
                lib.jtty_c_updates(text, ids, fr, ts, eom, ctypes.byref(cnt))
            except Exception:  # Fehler im Decoder dürfen den Empfang nicht beenden
                log.exception("JTTY-Dekodierung fehlgeschlagen")
                continue
            for i in range(cnt.value):
                t = text.raw[i * 80:(i + 1) * 80].decode(errors="replace").strip()
                self.melden(JttyMeldung(int(ids[i]), t, float(fr[i]), float(ts[i]), bool(eom[i]),
                                        None if t0 is None else t0 + float(ts[i])))

    def neu_beginnen(self) -> None:
        with self._lock:
            self._n = 0
            self._t0 = None
            self._neustart = True

    def beenden(self) -> None:
        self._halt.set()
        self._neu.set()
        self._faden.join(timeout=3)


#: Vorlagen der Funktionstasten wie in WSJT-X (%M eigenes Rufzeichen, %H Gegenstation, %E Austausch,
#: %Q nächste wartende Station, %G eigener Locator)
VORLAGEN = ("CQ %M CQ", "%H %E", "%H TU CQ %M CQ", "%M", "%H", "TU NOW %Q %E", "%H AGN?", "%E")


def vorlage_fuellen(vorlage: str, eigen: str, gegen: str, austausch: str, warteschlange: str = "",
                    locator: str = "") -> str:
    t = vorlage.replace("%M", eigen.upper()).replace("%H", gegen.upper()).replace("%E", austausch.upper())
    t = t.replace("%Q", (warteschlange or gegen).upper()).replace("%G", locator[:4].upper())
    return " ".join(t.split())
