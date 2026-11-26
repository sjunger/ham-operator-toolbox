"""M17 (offene digitale Sprache, m17project.org) über FM: Kanalkodierung mit der Referenzbibliothek libm17
(`native/m17`), Modem und Sprache (Codec2 3200) in HAM Operator Toolbox.

Physikalisch: 4FSK mit 4800 Symbolen/s (Symbole ±1, ±3), RRC-Filter α = 0,5, FM mit 800 Hz je Symbolwert
(±3 → ±2,4 kHz), hier bei 48 kS/s (10 Abtastwerte je Symbol). Eine Aussendung: Präambel (40 ms), LSF mit
Quell- und Zielrufzeichen, Sprachrahmen zu 40 ms (je zwei Codec2-3200-Rahmen, 16 Byte, LICH mit einem Sechstel
des LSF), letzter Rahmen mit gesetztem Ende-Bit, EOT-Kennung.
"""

from __future__ import annotations

import ctypes
import sys
import threading
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import signal

RATE = 48_000
SPS = 10                                   # Abtastwerte je Symbol
BAUD = 4_800
HZ_JE_SYMBOL = 800.0                       # ±3 → ±2400 Hz
#: Viterbi-Fehlermaß (normiert), ab dem ein Rahmen als Rauschen gilt (echte Rahmen live < 2, bei 6 dB S/N < 30;
#: dekodiertes Rauschen um 45)
GRENZE_FEHLERMASS = 30.0
BANDBREITE_HZ = 9_000.0                    # belegt etwa ±4,5 kHz um die Kanalmitte
SYM_FRAME, SYM_PLD, SYM_SYNC = 192, 184, 8
TYP_STROM_SPRACHE = 0x0005                 # Stream, Sprache, unverschlüsselt, CAN 0
SYNC_LSF, SYNC_STR, EOT = 0x55F7, 0xFF5D, 0x555D
_SYMBOLE = (1, 3, -1, -3)                  # Dibit → Symbol (libm17 symbol_map)
_NATIV = Path(__file__).resolve().parent.parent / "_native"
_lock = threading.Lock()


class Lsf(ctypes.Structure):
    _fields_ = [("dst", ctypes.c_uint8 * 6), ("src", ctypes.c_uint8 * 6), ("type", ctypes.c_uint8 * 2),
                ("meta", ctypes.c_uint8 * 14), ("crc", ctypes.c_uint8 * 2)]


@lru_cache(maxsize=1)
def _lib():
    endung = {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")
    lib = ctypes.CDLL(str(_NATIV / f"libm17c.{endung}"))
    f, u8, u16, u32 = ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint16, ctypes.c_uint32
    lib.set_LSF.argtypes = [ctypes.POINTER(Lsf), ctypes.c_char_p, ctypes.c_char_p, u16, u8]
    lib.set_LSF.restype = ctypes.c_int8
    lib.gen_preamble.argtypes = [f, ctypes.POINTER(u32), ctypes.c_int]
    lib.gen_frame.argtypes = [f, u8, ctypes.c_int, ctypes.POINTER(Lsf), ctypes.c_uint8, u16]
    lib.gen_frame.restype = ctypes.c_int8
    lib.gen_eot.argtypes = [f, ctypes.POINTER(u32)]
    lib.decode_LSF.argtypes = [ctypes.POINTER(Lsf), f]
    lib.decode_LSF.restype = u32
    lib.decode_str_frame.argtypes = [u8, u8, ctypes.POINTER(u16), u8, f]
    lib.decode_str_frame.restype = u32
    lib.LSF_CRC.argtypes = [ctypes.POINTER(Lsf)]
    lib.LSF_CRC.restype = u16
    lib.decode_callsign_bytes.argtypes = [ctypes.c_char_p, u8]
    return lib


def verfuegbar() -> bool:
    try:
        _lib()
        from hamtoolbox.modi.freedv import verfuegbar as codec2_da
        return codec2_da()
    except OSError:
        return False


@lru_cache(maxsize=1)
def rrc() -> np.ndarray:
    """RRC-Filter (α 0,5, 8 Symbole) für 10 Abtastwerte je Symbol aus libm17, auf Energie 1 normiert."""
    h = np.array((ctypes.c_float * 81).in_dll(_lib(), "rrc_taps_10"), np.float64)
    return h / np.sqrt(np.sum(h ** 2))


def sync_symbole(wort: int) -> np.ndarray:
    return np.array([_SYMBOLE[(wort >> (14 - 2 * i)) & 3] for i in range(SYM_SYNC)], np.float64)


_PRAEAMBEL = np.tile([3.0, -3.0], 8)                 # Ende der LSF-Präambel (16 Symbole)


def ist_m17(modus: str) -> bool:
    return modus.upper() == "M17"


# --- Codec2 3200 --------------------------------------------------------------------------------------------------
class Codec2:
    """Codec2 3200 bit/s: 160 Abtastwerte (8 kHz, 20 ms) ↔ 8 Byte."""

    def __init__(self):
        from hamtoolbox.modi.freedv import _laden
        self.lib = lib = _laden()
        lib.codec2_create.restype, lib.codec2_create.argtypes = ctypes.c_void_p, [ctypes.c_int]
        lib.codec2_destroy.argtypes = [ctypes.c_void_p]
        lib.codec2_encode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(ctypes.c_short)]
        lib.codec2_decode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_short), ctypes.POINTER(ctypes.c_ubyte)]
        self.c2 = lib.codec2_create(0)                  # CODEC2_MODE_3200

    def kodieren(self, sprache160: np.ndarray) -> bytes:
        s = np.ascontiguousarray(sprache160, np.int16)
        aus = (ctypes.c_ubyte * 8)()
        self.lib.codec2_encode(self.c2, aus, s.ctypes.data_as(ctypes.POINTER(ctypes.c_short)))
        return bytes(aus)

    def dekodieren(self, daten8: bytes) -> np.ndarray:
        aus = np.zeros(160, np.int16)
        roh = (ctypes.c_ubyte * 8).from_buffer_copy(daten8[:8].ljust(8, b"\0"))
        self.lib.codec2_decode(self.c2, aus.ctypes.data_as(ctypes.POINTER(ctypes.c_short)), roh)
        return aus

    def __del__(self):
        try:
            self.lib.codec2_destroy(self.c2)
        except Exception:  # Interpreter-Ende
            pass


# --- Senden -------------------------------------------------------------------------------------------------------
def lsf(quelle: str, ziel: str = "@ALL") -> Lsf:
    l = Lsf()
    meta = (ctypes.c_uint8 * 14)()
    if _lib().set_LSF(ctypes.byref(l), quelle.upper().encode(), ziel.upper().encode(), TYP_STROM_SPRACHE, meta) != 0:
        raise ValueError(f"Rufzeichen für M17 ungültig: {quelle} → {ziel}")
    return l


def symbole_aussendung(quelle: str, ziel: str, nutzdaten: list[bytes]) -> np.ndarray:
    """Präambel, LSF, Stream-Rahmen (je 16 Byte), EOT → Symbolfolge (±1, ±3)."""
    lib = _lib()
    l = lsf(quelle, ziel)
    aus = []
    puffer = (ctypes.c_float * SYM_FRAME)()
    n = ctypes.c_uint32(0)
    with _lock:
        lib.gen_preamble(puffer, ctypes.byref(n), 0)
        aus.append(np.array(puffer))
        lib.gen_frame(puffer, None, 0, ctypes.byref(l), 0, 0)
        aus.append(np.array(puffer))
        for fn, d in enumerate(nutzdaten):
            letzte = fn == len(nutzdaten) - 1
            roh = (ctypes.c_uint8 * 16).from_buffer_copy(d[:16].ljust(16, b"\0"))
            lib.gen_frame(puffer, roh, 1, ctypes.byref(l), fn % 6, (fn & 0x7FFF) | (0x8000 if letzte else 0))
            aus.append(np.array(puffer))
        n.value = 0
        lib.gen_eot(puffer, ctypes.byref(n))
        aus.append(np.array(puffer))
    return np.concatenate(aus)


def basisband(symbole: np.ndarray) -> np.ndarray:
    """Symbole → RRC-geformtes Basisband in Symbolwerten (Effektivwert an den Abtastzeitpunkten wie die Symbole)."""
    imp = np.zeros(len(symbole) * SPS)
    imp[::SPS] = symbole
    return np.convolve(imp, rrc(), mode="full")[:len(imp) + len(rrc()) - 1] * np.sqrt(SPS)


def fm_phase(b: np.ndarray) -> np.ndarray:
    return 2 * np.pi * HZ_JE_SYMBOL * np.cumsum(b) / RATE


def sprache_in_rahmen(sprache8k: np.ndarray) -> list[bytes]:
    """Sprache (int16, 8 kHz) → Stream-Nutzdaten (je 40 ms: zwei Codec2-3200-Rahmen)."""
    c2 = Codec2()
    s = np.asarray(sprache8k, np.int16)
    s = np.concatenate([s, np.zeros((-len(s)) % 320, np.int16)])
    return [c2.kodieren(s[i:i + 160]) + c2.kodieren(s[i + 160:i + 320]) for i in range(0, len(s), 320)]


# --- Empfang ------------------------------------------------------------------------------------------------------
@dataclass
class M17Stand:
    sync: bool = False
    quelle: str = ""
    ziel: str = ""
    rahmen: int = 0
    fehler: float = 0.0            # Viterbi-Metrik je Rahmen (0 = fehlerfrei)
    ende: bool = False


class M17Empfaenger:
    """Komplexes FM-Basisband (48 kS/s, Kanalmitte bei 0 Hz) → Sprache 8 kHz (`ton_holen`), Stand mit Rufzeichen."""

    def __init__(self, melden=None):
        self.melden = melden or (lambda st: None)
        self.stand = M17Stand()
        self.c2 = Codec2()
        h = rrc()
        self._h = h
        self._zi = np.zeros(len(h) - 1)
        self._vorher = np.complex64(1)
        self._puffer = np.zeros(0)
        self._muster = {w: sync_symbole(w) for w in (SYNC_LSF, SYNC_STR, EOT)}
        self._erwartet: int | None = None          # Position des nächsten Rahmens im Puffer
        self._warten: int | None = None
        self._schlecht = 0
        self.nutzdaten: deque[bytes] = deque(maxlen=2000)   # angenommene Stream-Nutzdaten (Messung, Tests)
        self._skala, self._gleich = 1.0, 0.0
        self._ton: deque[np.ndarray] = deque()
        self._lock = threading.Lock()
        self._zuletzt = 0

    def ton_holen_48k(self) -> np.ndarray:
        """Empfangene Sprache für die Tonausgabe (48 kHz, float ±1)."""
        a = self.ton_holen()
        if not len(a):
            return np.zeros(0, np.float32)
        return signal.resample_poly(a.astype(np.float32) / 32768.0, 6, 1).astype(np.float32)

    def ton_holen(self) -> np.ndarray:
        with self._lock:
            if not self._ton:
                return np.zeros(0, np.int16)
            a = np.concatenate(self._ton)
            self._ton.clear()
        return a

    def zufuehren(self, x: np.ndarray) -> None:
        y = np.concatenate([[self._vorher], np.asarray(x, np.complex64)])
        if len(y) < 2:
            return
        self._vorher = y[-1]
        f = np.angle(y[1:] * np.conj(y[:-1])) * (RATE / (2 * np.pi * HZ_JE_SYMBOL))      # in Symbolwerten
        g, self._zi = signal.lfilter(self._h / np.sqrt(SPS), 1.0, f, zi=self._zi)       # stetig über Blöcke
        self._puffer = np.concatenate([self._puffer, g])
        self._verarbeiten()

    def _symbole(self, start: int, n: int) -> np.ndarray:
        return self._puffer[start:start + n * SPS:SPS][:n]

    def _korrelation(self, pos: int, m: np.ndarray) -> float:
        f = self._symbole(pos, len(m))
        if len(f) < len(m):
            return 0.0
        f0, m0 = f - f.mean(), m - m.mean()
        return float(f0 @ m0 / (np.linalg.norm(m0) * (np.linalg.norm(f0) + 1e-9)))

    def _bestaetigt(self, i: int, wort: int) -> bool | None:
        """Sync-Wort echt? LSF: Präambel davor; sonst ein Sync-Wort genau einen Rahmen später (None: Daten fehlen)."""
        if wort == SYNC_LSF and i >= 16 * SPS and self._korrelation(i - 16 * SPS, _PRAEAMBEL) > 0.8:
            return True
        if wort == EOT:
            return False                                    # EOT nur am erwarteten Platz eines laufenden Stroms
        naechste = i + SYM_FRAME * SPS
        if naechste + SYM_SYNC * SPS + 2 > len(self._puffer):
            return None
        return max(self._korrelation(naechste + d, self._muster[w]) for d in (-1, 0, 1) for w in (SYNC_STR, EOT)) > 0.8

    def _suche(self) -> tuple[int, int, float, float] | None:
        """Frühestes bestätigtes Sync-Wort im Puffer: (Position, Wort, Skala, Gleichanteil) oder None.
        Bei unvollständiger Bestätigung bleibt die Stelle im Puffer (self._warten)."""
        n = len(self._puffer) - SYM_SYNC * SPS
        self._warten = None
        if n <= 0:
            return None
        idx = np.arange(n)[:, None] + np.arange(SYM_SYNC)[None, :] * SPS
        fenster = self._puffer[idx]
        f0 = fenster - fenster.mean(axis=1, keepdims=True)       # unabhängig von der Frequenzablage
        kandidaten = []
        for wort, m in self._muster.items():
            m0 = m - m.mean()
            k = f0 @ m0 / (np.linalg.norm(m0) * (np.linalg.norm(f0, axis=1) + 1e-9))
            for i0 in np.flatnonzero(k > 0.9)[:200]:
                kandidaten.append((int(i0), wort, k))
        kandidaten.sort()
        letzte = -SPS
        for i0, wort, k in kandidaten:
            if i0 < letzte + SPS and i0 != letzte:
                continue
            i = i0 + int(np.argmax(k[i0:i0 + SPS]))
            letzte = i0
            skala, gleich = _pegel(fenster[i], self._muster[wort])
            if not 0.4 <= skala <= 2.5:
                continue
            ok = self._bestaetigt(i, wort)
            if ok is None:
                self._warten = i
                return None
            if ok:
                return i, wort, skala, gleich
        return None

    def _verarbeiten(self) -> None:
        lib = _lib()
        while True:
            if self._erwartet is None:
                treffer = self._suche()
                if treffer is None:
                    behalten = 2 * SYM_FRAME * SPS
                    ab = len(self._puffer) - behalten
                    if self._warten is not None:
                        ab = min(ab, self._warten - 20 * SPS)
                    if ab > 0:
                        self._puffer = self._puffer[ab:]
                    if self.stand.sync and self._zuletzt > 3:
                        self.stand.sync = False
                        self.melden(self.stand)
                    return
                pos, wort, skala, gleich = treffer
            else:
                pos = self._erwartet
                if pos + (SYM_FRAME + 1) * SPS > len(self._puffer):
                    return
                # Feinlage ±3 Abtastwerte am erwarteten Sync-Wort
                beste = None
                for d in range(-3, 4):
                    s = self._symbole(pos + d, SYM_SYNC)
                    for w, m in self._muster.items():
                        s0 = s - s.mean()
                        k = s0 @ (m - m.mean()) / (np.linalg.norm(m - m.mean()) * (np.linalg.norm(s0) + 1e-9))
                        if beste is None or k > beste[0]:
                            beste = (k, pos + d, w) + _pegel(s, m)
                if beste[0] < 0.7:
                    self._erwartet = None
                    self._zuletzt += 1
                    continue
                _, pos, wort, skala, gleich = beste
            if pos + SYM_FRAME * SPS > len(self._puffer):
                self._erwartet = pos
                return
            if self.stand.sync:
                self._skala, self._gleich = 0.7 * self._skala + 0.3 * skala, 0.7 * self._gleich + 0.3 * gleich
            else:
                self._skala, self._gleich = skala, gleich
            nutz = ((self._symbole(pos + SYM_SYNC * SPS, SYM_PLD) - self._gleich) / max(self._skala, 1e-6)
                    ).astype(np.float32)
            p = nutz.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
            if wort == SYNC_LSF:
                l = Lsf()
                with _lock:
                    m = lib.decode_LSF(ctypes.byref(l), p)
                    crc_ok = lib.LSF_CRC(ctypes.byref(l)) == ((l.crc[0] << 8) | l.crc[1])
                if crc_ok:
                    self.stand = M17Stand(True, _ruf(bytes(l.src)), _ruf(bytes(l.dst)), 0, m / 0xFFFF, False)
                    self.melden(self.stand)
            elif wort == SYNC_STR:
                daten = (ctypes.c_uint8 * 16)()
                lich = (ctypes.c_uint8 * 6)()
                fn = ctypes.c_uint16(0)
                cnt = ctypes.c_uint8(0)
                with _lock:
                    m = lib.decode_str_frame(daten, lich, ctypes.byref(fn), ctypes.byref(cnt), p)
                if m / 0xFFFF > GRENZE_FEHLERMASS:                 # Rauschen statt Rahmen
                    self._schlecht += 1
                    if self._schlecht >= 2 or not self.stand.sync:
                        self._erwartet = None
                        self._schlecht = 0
                        if self.stand.sync:
                            self.stand.sync = False
                            self.melden(self.stand)
                        ab = pos + SYM_SYNC * SPS
                        self._puffer = self._puffer[ab:]
                        continue
                    self._erwartet = pos + SYM_FRAME * SPS
                    continue
                self._schlecht = 0
                d = bytes(daten)
                self.nutzdaten.append(d)
                ton = np.concatenate([self.c2.dekodieren(d[:8]), self.c2.dekodieren(d[8:])])
                with self._lock:
                    self._ton.append(ton)
                    while sum(len(t) for t in self._ton) > 8_000 * 2:
                        self._ton.popleft()
                self.stand.sync = True
                self.stand.rahmen += 1
                self.stand.fehler = m / 0xFFFF
                self.stand.ende = bool(fn.value & 0x8000)
                self.melden(self.stand)
            else:                                            # EOT
                self.stand.sync = False
                self.stand.ende = True
                self.melden(self.stand)
                self._erwartet = None
                self._puffer = self._puffer[pos + SYM_FRAME * SPS:]
                continue
            self._zuletzt = 0
            self._erwartet = pos + SYM_FRAME * SPS
            # verarbeitete Rahmen abwerfen (Position nachziehen)
            ab = max(0, self._erwartet - 10 * SPS)
            self._puffer = self._puffer[ab:]
            self._erwartet -= ab


def _pegel(s: np.ndarray, m: np.ndarray) -> tuple[float, float]:
    """Skala und Gleichanteil (Frequenzablage) aus dem Sync-Wort: s ≈ skala · m + gleich."""
    skala, gleich = np.polyfit(m, s, 1)
    return float(skala), float(gleich)


def _ruf(roh6: bytes) -> str:
    puffer = ctypes.create_string_buffer(12)
    _lib().decode_callsign_bytes(puffer, (ctypes.c_uint8 * 6).from_buffer_copy(roh6))
    return puffer.value.decode("ascii", "replace").strip()


# --- Sendequelle für das Gerät -----------------------------------------------------------------------------------
class M17Quelle:
    """Sendequelle für `geraet.starte_senden`: Sprache (int16, 8 kHz; Mikrofon über `sprache_zufuehren` oder Datei)
    → Codec2 3200 → M17-Rahmen → 4FSK/FM bei 48 kS/s → Gerätrate, Kanalmitte bei `ablage_hz` relativ zur Gerätmitte.
    Fehlt Sprache, gehen Rahmen mit Stille hinaus (der Strom bleibt bestehen). `ende_anfordern()` schickt den
    letzten Rahmen mit Ende-Bit und die EOT-Kennung; danach liefert die Quelle None."""

    def __init__(self, quelle: str, ziel: str, rate: float, ablage_hz: float,
                 datei_sprache: np.ndarray | None = None):
        from hamtoolbox.dsp.kanal import Umtaster
        self.lsf = lsf(quelle, ziel)
        self.c2 = Codec2()
        self.rate = rate
        self.ablage_hz = ablage_hz
        self._hoch = Umtaster(RATE, rate, durchlass_hz=7_000)
        self._sprache: deque[np.ndarray] = deque()
        self._sprache_n = 0
        self._datei = None if datei_sprache is None else np.asarray(datei_sprache, np.int16)
        self._datei_pos = 0
        self._fn = 0
        self._phase = 0.0
        self._zi = np.zeros(len(rrc()) - 1)
        self._rest = np.zeros(0, np.complex64)
        self._k = 0
        self._ende = threading.Event()
        self._fertig = False
        self.fertig = threading.Event()
        self._lock = threading.Lock()
        anfang = (ctypes.c_float * SYM_FRAME)()
        n = ctypes.c_uint32(0)
        with _lock:
            _lib().gen_preamble(anfang, ctypes.byref(n), 0)
            vor = np.array(anfang)
            _lib().gen_frame(anfang, None, 0, ctypes.byref(self.lsf), 0, 0)
        self._warteschlange = [vor, np.array(anfang)]
        self.rahmen = 0

    def sprache_zufuehren(self, s: np.ndarray) -> None:
        with self._lock:
            self._sprache.append(np.asarray(s, np.int16))
            self._sprache_n += len(s)
            while self._sprache_n > 3 * 8_000:                     # höchstens 3 s Rückstau
                self._sprache_n -= len(self._sprache.popleft())

    def ende_anfordern(self) -> None:
        self._ende.set()

    def beenden(self) -> None:
        self._ende.set()
        self._fertig = True

    def _naechste_sprache(self) -> np.ndarray:
        if self._datei is not None:
            s = self._datei[self._datei_pos:self._datei_pos + 320]
            self._datei_pos += 320
            if self._datei_pos >= len(self._datei):
                self._ende.set()
            return np.concatenate([s, np.zeros(320 - len(s), np.int16)])
        with self._lock:
            if self._sprache_n < 320:
                return np.zeros(320, np.int16)
            alles = np.concatenate(self._sprache)
            self._sprache.clear()
            s, rest = alles[:320], alles[320:]
            if len(rest):
                self._sprache.append(rest)
            self._sprache_n = len(rest)
        return s

    def _naechster_rahmen(self) -> np.ndarray | None:
        if self._warteschlange:
            return self._warteschlange.pop(0)
        if self._fertig:
            return None
        letzte = self._ende.is_set()
        s = self._naechste_sprache()
        daten = self.c2.kodieren(s[:160]) + self.c2.kodieren(s[160:])
        puffer = (ctypes.c_float * SYM_FRAME)()
        roh = (ctypes.c_uint8 * 16).from_buffer_copy(daten)
        with _lock:
            _lib().gen_frame(puffer, roh, 1, ctypes.byref(self.lsf), self._fn % 6,
                             (self._fn & 0x7FFF) | (0x8000 if letzte else 0))
        self._fn += 1
        self.rahmen += 1
        aus = np.array(puffer)
        if letzte:
            eot = (ctypes.c_float * SYM_FRAME)()
            n = ctypes.c_uint32(0)
            with _lock:
                _lib().gen_eot(eot, ctypes.byref(n))
            self._warteschlange = [np.array(eot), np.zeros(SYM_FRAME)]   # EOT, danach Ausklingen
            self._fertig = True
        return aus

    def __call__(self, n: int) -> np.ndarray | None:
        while len(self._rest) < n:
            sym = self._naechster_rahmen()
            if sym is None:
                if not len(self._rest):
                    self.fertig.set()
                    return None
                break
            imp = np.zeros(len(sym) * SPS)
            imp[::SPS] = sym
            b, self._zi = signal.lfilter(rrc() * np.sqrt(SPS), 1.0, imp, zi=self._zi)
            ph = self._phase + 2 * np.pi * HZ_JE_SYMBOL * np.cumsum(b) / RATE
            self._phase = float(ph[-1] % (2 * np.pi))
            z = self._hoch(np.exp(1j * ph).astype(np.complex64))
            k = self._k + np.arange(len(z))
            z = z * np.exp(2j * np.pi * ((self.ablage_hz / self.rate * k) % 1.0))
            self._k += len(z)
            self._rest = np.concatenate([self._rest, (0.9 * z).astype(np.complex64)])
        y, self._rest = self._rest[:n], self._rest[n:]
        if len(y) < n:
            y = np.concatenate([y, np.zeros(n - len(y), np.complex64)])
        return y
