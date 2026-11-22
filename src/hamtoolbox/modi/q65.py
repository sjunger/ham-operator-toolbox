"""Q65 (K1JT/IV3NWV): Kodierung, Modulation und Dekodierung.

Aufbau einer Aussendung (nach WSJT-X `genq65.f90`):
- Nachricht → 77 Bits (gleiche Packung wie FT8) → 13 Sechs-Bit-Symbole (78-Bit-Nutzlast)
- QRA-Code (15,65) über GF(64), zwei Symbole punktiert → 63 Datensymbole
- 85 Kanalsymbole: 22 Synchronsymbole (Ton 0) an festen Stellen, Datensymbol v als Ton v+1
- 65-FSK, phasenstetig; Symbolrate 12000/nsps, Tonabstand = Symbolrate × 2^Untermodus (A…E)

Dekodierung: Symbolspektren mit FFT-Länge nsps im Achtel-Symbol-Raster, Synchronsuche über die 22
Synchronsymbole (Zeit und Frequenz), Energien der Datensymbole → Wahrscheinlichkeiten mit
Fast-Fading-Modell → QRA-Decoder (Codec aus WSJT-X, GPL-3.0, in libftxc).
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass

import numpy as np

from hamtoolbox.modi.ftx import RATE, Dekodierung, bibliothek

#: Periode (s) → Samples je Symbol bei 12 kS/s (WSJT-X)
NSPS = {15: 1800, 30: 3600, 60: 7200, 120: 16000, 300: 41472}
SYNC = (1, 9, 12, 13, 15, 22, 23, 26, 27, 33, 35, 38, 46, 50, 55, 60, 62, 66, 69, 74, 76, 85)  # 1-basiert
UNTERMODI = "ABCDE"
SCHRITTE = 8            # Zeitbins je Symbol (wie WSJT-X NSTEP)
F_MAX = 5000.0


def _lib():
    lib = bibliothek()
    if not hasattr(lib, "_q65_bereit"):
        lib.q65c_encode.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        lib.q65c_decode.argtypes = [ctypes.POINTER(ctypes.c_float), ctypes.c_int, ctypes.c_float, ctypes.c_int,
                                    ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_float)]
        lib.ftx_pack77.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_ubyte)]
        lib.ftx_unpack77.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ubyte), ctypes.c_char_p, ctypes.c_int]
        lib._q65_bereit = True
    return lib


@dataclass(frozen=True)
class Q65Modus:
    periode: int            # 15, 30, 60, 120, 300 s
    untermodus: str         # "A" … "E"

    @property
    def name(self) -> str:
        return f"Q65-{self.periode}{self.untermodus}"

    @property
    def nsps(self) -> int:
        return NSPS[self.periode]

    @property
    def baud(self) -> float:
        return RATE / self.nsps

    @property
    def faktor(self) -> int:
        return 1 << UNTERMODI.index(self.untermodus)

    @property
    def tonabstand(self) -> float:
        return self.baud * self.faktor

    @property
    def dauer(self) -> float:
        return 85 * self.nsps / RATE

    @property
    def startversatz(self) -> float:
        """Sollbeginn nach Slotbeginn (WSJT-X: 1 s ab 60-s-Perioden, sonst 0,5 s)."""
        return 1.0 if self.periode >= 60 else 0.5

    @property
    def bandbreite(self) -> float:
        return 65 * self.tonabstand


def modus_aus_name(name: str) -> Q65Modus:
    """„Q65-30A“ → Q65Modus(30, "A")."""
    rest = name.upper().removeprefix("Q65-").removeprefix("Q65")
    return Q65Modus(int(rest[:-1]), rest[-1])


# --- Kodierung ------------------------------------------------------------------------------------

def bits77(text: str) -> np.ndarray:
    puffer = (ctypes.c_ubyte * 77)()
    if _lib().ftx_pack77(text.upper().encode(), puffer) != 0:
        raise ValueError(f"Nachricht nicht kodierbar: {text!r}")
    b = np.array(puffer[:], dtype=np.uint8)
    # wie genq65: Locator-Feld 32373 („RR73“) wird durch ein festes Muster ersetzt
    if int("".join(map(str, b[59:74])), 2) == 32373:
        b[59:74] = [int(c) for c in "111111010010011"]
    return b


def nutzlast(b77: np.ndarray) -> np.ndarray:
    """77 Bits → 13 Sechs-Bit-Symbole (letztes Symbol: 5 Bits × 2)."""
    x = [int("".join(map(str, b77[6 * i:6 * i + 6])), 2) for i in range(12)]
    x.append(2 * int("".join(map(str, b77[72:77])), 2))
    return np.array(x, dtype=np.int32)


def toene(text: str) -> np.ndarray:
    """85 Kanalsymbole (Tonnummern 0 … 64)."""
    x = (ctypes.c_int * 13)(*nutzlast(bits77(text)))
    y = (ctypes.c_int * 63)()
    if _lib().q65c_encode(x, y) < 0:
        raise RuntimeError("Q65: Kodierung fehlgeschlagen")
    daten = iter(y[:])
    return np.array([0 if i + 1 in SYNC else next(daten) + 1 for i in range(85)], dtype=np.int32)


def phase(symbole: np.ndarray, modus: Q65Modus, ton0_hz: float, rate: float = RATE) -> np.ndarray:
    """Phasenverlauf der 65-FSK (phasenstetig), Ton 0 bei ton0_hz."""
    sps = modus.nsps * rate / RATE
    n = int(round(85 * sps))
    k = np.arange(n)
    idx = np.minimum((k / sps).astype(int), 84)
    f = ton0_hz + symbole[idx] * modus.tonabstand
    return 2 * np.pi * np.cumsum(f) / rate


def _entpacken(x13: np.ndarray) -> str:
    bits = []
    for v in x13[:12]:
        bits += [int(c) for c in f"{int(v):06b}"]
    bits += [int(c) for c in f"{int(x13[12]) // 2:05b}"]
    b = (ctypes.c_ubyte * 77)(*bits)
    out = ctypes.create_string_buffer(64)
    if _lib().ftx_unpack77(None, b, out, 64) != 0:
        return ""
    return out.value.decode(errors="replace")


# --- Dekodierung ----------------------------------------------------------------------------------

def symbolspektren(audio: np.ndarray, modus: Q65Modus) -> tuple[np.ndarray, float]:
    """s1[Zeitschritt, Bin] (Energie), Bins im Abstand der Symbolrate bis F_MAX. Rückgabe (s1, Zeitschritt)."""
    nsps = modus.nsps
    schritt = nsps // SCHRITTE
    iz = int(F_MAX / modus.baud)
    jz = (len(audio) - nsps) // schritt
    if jz <= 0:
        return np.zeros((0, iz), np.float32), schritt / RATE
    idx = np.arange(jz)[:, None] * schritt + np.arange(nsps)[None, :]
    spek = np.fft.rfft(audio[idx], axis=1)[:, 1:iz + 1]
    s1 = (np.abs(spek) ** 2).astype(np.float32)
    # je Bin auf den Rauschboden normieren (Median über die Zeit)
    s1 /= np.median(s1, axis=0, keepdims=True) + 1e-12
    return s1, schritt / RATE


def dekodiere(audio: np.ndarray, modus: Q65Modus, f_min: float = 200.0, f_max: float = 4500.0,
              dt_max: float = 2.0, kandidaten: int = 6, maxiter: int = 100) -> list[Dekodierung]:
    """`audio`: reell, 12 kS/s, ab Slotbeginn. Liefert höchstens eine Dekodierung je Kandidat."""
    s1, dt_schritt = symbolspektren(audio, modus)
    if not len(s1):
        return []
    jz, iz = s1.shape
    sync = np.array(SYNC) - 1
    j0 = int(round(modus.startversatz / dt_schritt))
    js = np.arange(max(0, j0 - int(dt_max / dt_schritt)), j0 + int(dt_max / dt_schritt) + 1)
    js = js[js + SCHRITTE * 84 < jz]
    if not len(js):
        return []
    # Synchronmaß: Summe der Energien an den 22 Synchronstellen (Ton 0) je Startzeit und Bin
    zeilen = js[:, None] + SCHRITTE * sync[None, :]
    ccf = s1[zeilen].sum(axis=1)                         # [Startzeit, Bin]
    i_min, i_max = int(f_min / modus.baud), min(iz - 1, int(f_max / modus.baud))
    bereich = ccf[:, i_min:i_max]
    rausch = np.median(bereich)
    streu = np.median(np.abs(bereich - rausch)) * 1.4826 + 1e-9
    ergebnisse: list[Dekodierung] = []
    gesehen: set[str] = set()
    LL = 64 * (2 + modus.faktor)
    flach = np.argsort(bereich, axis=None)[::-1]
    gewaehlt: list[tuple[int, int]] = []
    for pos in flach:
        jj, ii = np.unravel_index(pos, bereich.shape)
        if any(abs(ii - i2) * modus.baud < modus.bandbreite / 4 and abs(jj - j2) < SCHRITTE for j2, i2 in gewaehlt):
            continue
        if (bereich[jj, ii] - rausch) / streu < 4.0 or len(gewaehlt) >= kandidaten:
            break
        gewaehlt.append((jj, ii))
    for jj, ii in gewaehlt:
        j_start, i_ton0 = js[jj], ii + i_min
        # Energien der 63 Datensymbole: Bins ab (Ton0 + faktor − 64) über LL Bins
        i1 = i_ton0 + modus.faktor - 64
        s3 = np.zeros((63, LL), np.float32)
        n = 0
        for k in range(85):
            if k in sync:
                continue
            j = j_start + SCHRITTE * k
            a, b = max(0, i1), min(iz, i1 + LL)
            if b > a:
                s3[n, a - i1:b - i1] = s1[j, a:b]
            n += 1
        s3[s3 == 0] = 1.0
        for ibw in range(0, 5):
            b90ts = (1.72 ** ibw) / modus.baud
            x = (ctypes.c_int * 13)()
            es = ctypes.c_float(0)
            rc = _lib().q65c_decode(np.ascontiguousarray(s3).ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                                    UNTERMODI.index(modus.untermodus), ctypes.c_float(b90ts), 1, maxiter, x,
                                    ctypes.byref(es))
            if rc >= 0 and sum(x[:]) > 0:
                text = _entpacken(np.array(x[:]))
                if text and text not in gesehen:
                    gesehen.add(text)
                    snr = es.value - 10 * np.log10(2500.0 / modus.baud) + 3.0
                    w = text.split()
                    absender = w[1] if len(w) > 1 else ""
                    loc = w[2] if len(w) > 2 and len(w[2]) == 4 and w[2][:2].isalpha() and w[2] != "RR73" else ""
                    ergebnisse.append(Dekodierung(int(round(snr)), round(j_start * dt_schritt - modus.startversatz, 2),
                                                  (i_ton0 + 1) * modus.baud, f"Q65 b90={1.72 ** ibw:.1f}", 0,
                                                  float((bereich[gewaehlt[0]] - rausch) / streu), absender,
                                                  w[0] if w else "", loc, "Standard", text))
                break
    return ergebnisse
