"""JT65 und JT4 (WSJT-X): 60-s-Betriebsarten für EME, Regenstreuung und Baken auf Mikrowelle.

Kodierung und Dekodierung stammen aus dem Original-Fortrancode von WSJT-X (`lib/`, GPL-3.0), gebaut als
`libjtc` (`native/jt`): `gen65`/`gen4` und die Decoderklassen `jt65_decoder`/`jt4_decoder` mit
Soft-Decision-Reed-Solomon (JT65) bzw. Fano-Decoder (JT4). Hier liegen die Anbindung und die Erzeugung
des Sendesignals (phasenstetige FSK, wie der WSJT-X-Modulator).

- JT65: 126 Symbole, 11025/4096 ≈ 2,69 Baud, 65 Töne (Ton 0 = Sync), Untermodi A/B/C (Tonabstand ×1/×2/×4).
- JT4:  206 Symbole, 11025/2520 = 4,375 Baud, 4 Töne, Untermodi A … G (Tonabstand ×1, 2, 4, 9, 18, 36, 72).
- Periode 60 s, Sendebeginn 1 s nach der vollen Minute; der Decoder erwartet 12 kS/s (JT65) bzw.
  11025 S/s (JT4).
"""

from __future__ import annotations

import ctypes
import re
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import signal

from hamtoolbox.modi.ftx import Dekodierung

RATE = 12_000
PERIODE_S = 60.0
STARTVERSATZ_S = 1.0
_MAX = 50

_lib = None
_lock = threading.Lock()


@dataclass(frozen=True)
class JtModus:
    name: str
    familie: str        # "JT65" oder "JT4"
    untermodus: str

    @property
    def baud(self) -> float:
        return 11025 / 4096 if self.familie == "JT65" else 11025 / 2520

    @property
    def faktor(self) -> int:
        if self.familie == "JT65":
            return {"A": 1, "B": 2, "C": 4}[self.untermodus]
        return {"A": 1, "B": 2, "C": 4, "D": 9, "E": 18, "F": 36, "G": 72}[self.untermodus]

    @property
    def tonabstand(self) -> float:
        return self.baud * self.faktor

    @property
    def symbole(self) -> int:
        return 126 if self.familie == "JT65" else 206

    @property
    def dauer(self) -> float:
        return self.symbole / self.baud

    @property
    def toene_anzahl(self) -> int:
        return 66 if self.familie == "JT65" else 4

    @property
    def bandbreite(self) -> float:
        return (self.toene_anzahl - 1) * self.tonabstand + self.baud

    @property
    def nsub(self) -> int:
        return ("ABCDEFG" if self.familie == "JT4" else "ABC").index(self.untermodus)


_NAME = re.compile(r"^(JT65|JT4)-?([A-G])$")


def ist_jt(modus: str) -> bool:
    return bool(_NAME.match(modus.upper()))


def modus_aus_name(name: str) -> JtModus:
    m = _NAME.match(name.upper())
    if not m or (m.group(1) == "JT65" and m.group(2) not in "ABC"):
        raise ValueError(f"Unbekannte Betriebsart {name!r} (JT65A–C, JT4A–G)")
    return JtModus(f"{m.group(1)}{m.group(2)}", m.group(1), m.group(2))


def _pfad() -> Path:
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    return Path(__file__).resolve().parent.parent / "_native" / f"libjtc.{endung}"


def verfuegbar() -> bool:
    return _pfad().exists()


def bibliothek():
    global _lib
    with _lock:
        if _lib is None:
            p = _pfad()
            if not p.exists():
                raise RuntimeError(f"JT65/JT4-Bibliothek fehlt ({p}) – native/bauen.sh mit gfortran ausführen")
            lib = ctypes.CDLL(str(p))
            for n in ("jt65_c_encode", "jt4_c_encode"):
                getattr(lib, n).argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p]
                getattr(lib, n).restype = ctypes.c_int
            ip, fp = ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_float)
            aus = [ctypes.c_char_p, ip, fp, ip, ip, fp, ip]
            lib.jt65_c_decode.argtypes = [fp] + [ctypes.c_int] * 7 + [ctypes.c_char_p] * 3 + aus
            lib.jt4_c_decode.argtypes = [fp] + [ctypes.c_int] * 5 + [ctypes.c_char_p] * 3 + aus
            _lib = lib
        return _lib


def _c(text: str, n: int) -> bytes:
    return text.upper().encode("ascii", errors="replace")[:n].ljust(n) + b"\0"


def kodieren(text: str, modus: JtModus) -> tuple[np.ndarray, str]:
    """Text → (Töne, Nachricht wie empfangen). Wirft ValueError, wenn nicht sendbar."""
    lib = bibliothek()
    n = modus.symbole
    toene = (ctypes.c_int * n)()
    gesendet = ctypes.create_string_buffer(23)
    roh = text.strip().upper().encode("ascii", errors="replace")[:22].ljust(22) + b"\0"
    with _lock:
        typ = (lib.jt65_c_encode if modus.familie == "JT65" else lib.jt4_c_encode)(roh, toene, gesendet)
    norm = gesendet.value.decode(errors="replace").strip()
    if typ <= 0 or not norm:
        raise ValueError(f"{modus.familie}: Nachricht nicht sendbar: {text!r}")
    return np.array(toene[:], dtype=np.int32), norm


def toene(text: str, modus: JtModus) -> np.ndarray:
    return kodieren(text, modus)[0]


def phase(toene_: np.ndarray, modus: JtModus, ton0_hz: float = 0.0, rate: float = RATE) -> np.ndarray:
    """Phasenstetige FSK (wie der WSJT-X-Modulator): Ton k bei ton0 + k·Tonabstand."""
    n = int(round(modus.dauer * rate))
    t = np.arange(n) / rate
    idx = np.minimum((t * modus.baud).astype(int), len(toene_) - 1)
    f = ton0_hz + toene_[idx] * modus.tonabstand
    return 2 * np.pi * np.cumsum(f) / rate


def audio(text: str, modus: JtModus, f0: float = 1270.5, rate: float = RATE) -> np.ndarray:
    return np.sin(phase(toene(text, modus), modus, f0, rate))


def _ergebnisse(text, snr, dt, freq, drift, sync, n, modus: JtModus) -> list[Dekodierung]:
    aus = []
    for i in range(n.value):
        t = text.raw[i * 22:(i + 1) * 22].decode(errors="replace").strip()
        if not t:
            continue
        w = t.split()
        loc = w[2] if len(w) > 2 and re.fullmatch(r"[A-R]{2}\d{2}", w[2]) else ""
        aus.append(Dekodierung(int(snr[i]), round(float(dt[i]), 2), float(freq[i]), modus.name, 0,
                               float(sync[i]), w[1] if len(w) > 1 else "", w[0] if w else "", loc, "Standard", t,
                               drift_hz_s=float(drift[i]) / 60.0))
    return aus


def _luecken_fuellen(x: np.ndarray, block: int = 1200) -> np.ndarray:
    """Abschnitte ohne Daten (z. B. der Rest der Minute, wenn früh dekodiert wird; nach der Bandpassfilterung
    nicht exakt 0, aber um Größenordnungen leiser) mit Rauschen in Höhe des Grundrauschens füllen. Der
    WSJT-X-Code schätzt sonst ein Rauschniveau nahe null, und die Synchronsuche findet starke Signale nicht
    mehr (Live-Test 23.11.: JT65B mit 27 dB S/N, 11 s ohne Daten am Ende)."""
    n = len(x) // block
    if n < 10:
        return x
    rms = np.sqrt(np.mean(x[:n * block].reshape(n, block) ** 2, axis=1))
    leer = rms < 0.01 * (np.median(rms) + 1e-30)
    if not leer.any() or leer.all():
        return x
    pegel = float(np.percentile(rms[~leer], 10))
    y = x.copy()
    rng = np.random.default_rng(0)
    for i in np.flatnonzero(leer):
        y[i * block:(i + 1) * block] = rng.standard_normal(block) * pegel
    if len(x) > n * block and leer[-1]:
        y[n * block:] = rng.standard_normal(len(x) - n * block) * pegel
    return y


def dekodiere(audio12: np.ndarray, modus: JtModus, f_min: float = 200.0, f_max: float = 3000.0,
              f_rx: float = 1270.0, toleranz: int = 1000, eigen: str = "", gegen: str = "",
              gegen_loc: str = "", tiefe: int = 3) -> list[Dekodierung]:
    """`audio12`: reell, 12 kS/s, ab Minutenbeginn (bis 60 s). JT4 sucht um `f_rx` ± `toleranz`."""
    lib = bibliothek()
    x = _luecken_fuellen(np.asarray(audio12, np.float64))
    s = float(np.sqrt(np.mean(x * x))) + 1e-12
    x = (x / s * 100.0).astype(np.float32)     # Pegel wie bei WSJT-X (int16-Rohdaten, rms ≈ 100)
    text = ctypes.create_string_buffer(22 * _MAX)
    snr, freq, drift, n = (ctypes.c_int * _MAX)(), (ctypes.c_int * _MAX)(), (ctypes.c_int * _MAX)(), ctypes.c_int()
    dt, sync = (ctypes.c_float * _MAX)(), (ctypes.c_float * _MAX)()
    fp = ctypes.POINTER(ctypes.c_float)
    with _lock:   # der Fortran-Code hält globalen Zustand
        if modus.familie == "JT65":
            y = np.zeros(60 * RATE, np.float32)
            y[:min(len(x), len(y))] = x[:len(y)]
            lib.jt65_c_decode(y.ctypes.data_as(fp), len(y), int(f_min), int(f_max), int(f_rx), int(toleranz),
                              modus.nsub, tiefe, _c(eigen, 12), _c(gegen, 12), _c(gegen_loc, 6),
                              text, snr, dt, freq, drift, sync, ctypes.byref(n))
        else:
            y11 = signal.resample_poly(x, 147, 160).astype(np.float32)   # 12000 → 11025
            y = np.zeros(52 * 11025, np.float32)
            y[:min(len(y11), len(y))] = y11[:len(y)]
            lib.jt4_c_decode(y.ctypes.data_as(fp), len(y), int(f_rx), int(toleranz), modus.nsub, tiefe,
                             _c(eigen, 12), _c(gegen, 12), _c(gegen_loc, 6),
                             text, snr, dt, freq, drift, sync, ctypes.byref(n))
    return _ueberlappende_entfernen(_ergebnisse(text, snr, dt, freq, drift, sync, n, modus), modus)


def _ueberlappende_entfernen(res: list[Dekodierung], modus: JtModus) -> list[Dekodierung]:
    """Eine Dekodierung, deren Frequenzbereich sich mit einer besser synchronisierten Dekodierung derselben
    Minute überschneidet, ist ein Nebenprodukt dieses Signals (Live-Test 23.11.: „8J5SAH OS0PPN JC39“
    85 Hz unter einem echten JT65B-Signal) – sie wird verworfen."""
    behalten: list[Dekodierung] = []
    for d in sorted(res, key=lambda d: -d.sync):
        if all(abs(d.freq_hz - b.freq_hz) >= modus.bandbreite for b in behalten):
            behalten.append(d)
    return sorted(behalten, key=lambda d: d.freq_hz)
