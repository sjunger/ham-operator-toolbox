"""FreeDV (digitale Sprache) über libcodec2 (LGPL-2.1, dynamisch geladen; `brew install codec2`).

Modi 700D, 700E und 1600 (Codec 2 mit OFDM- bzw. FDMDV-Modem, Modem-Audio 8 kHz um 1500 Hz, gesendet als USB).
Empfang: USB-Audio des Kanals (12 kS/s) → 8 kS/s → `freedv_rx` → Sprache 8 kHz → 48 kHz für die Wiedergabe;
Synchronisation, SNR und der Textkanal (Rufzeichen) werden mitgeliefert. Senden: Sprache (Mikrofon oder Datei,
8 kHz) → `freedv_tx` → Modem-Audio → analytisches Signal (USB) → Geräterate, Signal bei Dial + Audio.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import signal as sp

from hamtoolbox import nativ

log = logging.getLogger(__name__)

MODI = {"FREEDV": 7, "FREEDV-700D": 7, "FREEDV-700E": 13, "FREEDV-1600": 0}   # „FREEDV“ = Bandeintrag, 700D
#: belegter Audiobereich je Modus (Hz über Dial, gemessen: 99 % der Leistung, mit Rand)
BELEGT = {"FREEDV-700D": (850.0, 2_150.0), "FREEDV-700E": (600.0, 2_400.0), "FREEDV-1600": (800.0, 2_200.0),
          "FREEDV": (600.0, 2_400.0)}                 # Bandeintrag: der breiteste Modus
MODEM_RATE = 8_000
AUDIO_RATE = 48_000

_lib = None
_RX_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_char)
_TX_CB = ctypes.CFUNCTYPE(ctypes.c_char, ctypes.c_void_p)


def ist_freedv(modus: str) -> bool:
    return modus.upper() in MODI


def _laden():
    global _lib
    if _lib is not None:
        return _lib
    kandidaten = nativ.mitgeliefert("libcodec2") + [ctypes.util.find_library("codec2")] + nativ.fremd(
        ["/opt/homebrew/lib/libcodec2.dylib", "/usr/local/lib/libcodec2.dylib"], ["libcodec2.so.1.2", "libcodec2.so"],
        ["libcodec2.dll", "codec2.dll"])
    for k in kandidaten:
        if not k:
            continue
        try:
            lib = nativ.lade(k)
            break
        except OSError:
            continue
    else:
        raise OSError("libcodec2 missing (brew install codec2)")
    v, i, s, f = ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_float
    lib.freedv_open.restype, lib.freedv_open.argtypes = v, [i]
    lib.freedv_close.argtypes = [v]
    for fn in ("freedv_get_n_speech_samples", "freedv_get_n_nom_modem_samples", "freedv_get_n_max_modem_samples",
               "freedv_nin", "freedv_get_speech_sample_rate", "freedv_get_modem_sample_rate", "freedv_get_sync",
               "freedv_get_total_bits", "freedv_get_total_bit_errors", "freedv_get_n_max_speech_samples"):
        getattr(lib, fn).argtypes, getattr(lib, fn).restype = [v], i
    lib.freedv_tx.argtypes = [v, s, s]
    lib.freedv_rx.argtypes, lib.freedv_rx.restype = [v, s, s], i
    lib.freedv_get_modem_stats.argtypes = [v, ctypes.POINTER(i), ctypes.POINTER(f)]
    lib.freedv_set_callback_txt.argtypes = [v, _RX_CB, _TX_CB, v]
    lib.freedv_set_test_frames.argtypes = [v, i]
    lib.freedv_set_squelch_en.argtypes = [v, ctypes.c_bool]
    lib.freedv_set_snr_squelch_thresh.argtypes = [v, f]
    lib.freedv_set_clip.argtypes = [v, ctypes.c_bool]
    lib.freedv_set_tx_bpf.argtypes = [v, i]
    _lib = lib
    return lib


def verfuegbar() -> bool:
    try:
        _laden()
        return True
    except OSError:
        return False


def _p(a: np.ndarray):
    return a.ctypes.data_as(ctypes.POINTER(ctypes.c_short))


class FreeDV:
    """Ein FreeDV-Kanal (Senden oder Empfangen). `text`: wird im Textkanal laufend wiederholt."""

    def __init__(self, modus: str, text: str = "", testrahmen: bool = False):
        self.lib = _laden()
        self.modus = modus.upper()
        self._sperre = threading.Lock()      # Senden/Empfangen und Schließen nie gleichzeitig (Absturzgefahr)
        self.f = self.lib.freedv_open(MODI[self.modus])
        if not self.f:
            raise OSError(f"FreeDV {modus} cannot be opened")
        self.n_sprache = self.lib.freedv_get_n_speech_samples(self.f)
        self.n_modem = self.lib.freedv_get_n_nom_modem_samples(self.f)
        self.n_max_modem = self.lib.freedv_get_n_max_modem_samples(self.f)
        self.sprachrate = self.lib.freedv_get_speech_sample_rate(self.f)
        self.empfangen_text = ""
        self._text = (text.strip() + "\r").encode("ascii", "replace") if text.strip() else b""
        self._ti = 0
        self._rx_cb = _RX_CB(self._zeichen)
        self._tx_cb = _TX_CB(self._naechstes)
        self.lib.freedv_set_callback_txt(self.f, self._rx_cb, self._tx_cb, None)
        if self.modus in ("FREEDV-700D", "FREEDV-700E"):
            self.lib.freedv_set_clip(self.f, True)        # wie im FreeDV-Programm: geringerer Spitzenwert
            self.lib.freedv_set_tx_bpf(self.f, 1)
        if testrahmen:
            self.lib.freedv_set_test_frames(self.f, 1)

    def _zeichen(self, _state, c: bytes) -> None:
        z = c.decode("ascii", "replace")
        self.empfangen_text = (self.empfangen_text + ("\n" if z == "\r" else z))[-500:]

    def _naechstes(self, _state) -> bytes:
        if not self._text:
            return b" "
        c = self._text[self._ti % len(self._text):self._ti % len(self._text) + 1]
        self._ti += 1
        return c

    def tx(self, sprache: np.ndarray) -> np.ndarray:
        """n_sprache Samples (int16) → n_modem Samples Modem-Audio (int16)."""
        s = np.ascontiguousarray(sprache, np.int16)
        o = np.zeros(self.n_modem, np.int16)
        with self._sperre:
            if self.f:                       # nach dem Schließen: Stille statt Zugriff auf freigegebenen Speicher
                self.lib.freedv_tx(self.f, _p(o), _p(s))
        return o

    def nin(self) -> int:
        with self._sperre:
            return self.lib.freedv_nin(self.f) if self.f else self.n_max_modem

    def rx(self, modem: np.ndarray) -> np.ndarray:
        m = np.ascontiguousarray(modem, np.int16)
        with self._sperre:
            if not self.f:
                return np.zeros(0, np.int16)
            o = np.zeros(max(self.lib.freedv_get_n_max_speech_samples(self.f), self.n_sprache), np.int16)
            n = self.lib.freedv_rx(self.f, _p(o), _p(m))
        return o[:n]

    def stand(self) -> tuple[bool, float]:
        s, snr = ctypes.c_int(), ctypes.c_float()
        with self._sperre:
            if self.f:
                self.lib.freedv_get_modem_stats(self.f, ctypes.byref(s), ctypes.byref(snr))
        return bool(s.value), float(snr.value)

    def bitfehler(self) -> tuple[int, int]:
        with self._sperre:
            if not self.f:
                return 0, 0
            return self.lib.freedv_get_total_bits(self.f), self.lib.freedv_get_total_bit_errors(self.f)

    def schliessen(self) -> None:
        with self._sperre:
            if self.f:
                self.lib.freedv_close(self.f)
                self.f = None


# --- Empfang -------------------------------------------------------------------------------------
@dataclass
class FreedvStand:
    sync: bool = False
    snr_db: float = 0.0
    text: str = ""
    bits: int = 0
    bitfehler: int = 0


class FreedvEmpfaenger:
    """Reelles USB-Audio bei 12 kS/s → Sprache 48 kHz (`ton_holen()`), Stand mit Sync, SNR und Text."""

    def __init__(self, modus: str, testrahmen: bool = False, rauschsperre: bool = True):
        self.fdv = FreeDV(modus, testrahmen=testrahmen)
        self.stand = FreedvStand()
        if rauschsperre:
            self.fdv.lib.freedv_set_squelch_en(self.fdv.f, True)
            self.fdv.lib.freedv_set_snr_squelch_thresh(self.fdv.f, -2.0)
        from hamtoolbox.dsp.kanal import Umtaster
        self._runter = Umtaster(12_000, MODEM_RATE, durchlass_hz=3_600)          # stetig über Blockgrenzen
        self._hoch = Umtaster(self.fdv.sprachrate, AUDIO_RATE, durchlass_hz=3_800)
        self._puffer = np.zeros(0, np.float64)
        self._pegel = 0.0                                                         # geglätteter Effektivwert
        self._ton: deque[np.ndarray] = deque()
        self._ton_n = 0
        self._lock = threading.Lock()

    def zufuehren(self, audio12k: np.ndarray) -> None:
        if not len(audio12k):
            return
        x8 = self._runter(np.asarray(audio12k, np.complex64)).real.astype(np.float64)   # 12 → 8 kS/s
        if not len(x8):
            return
        rms = float(np.sqrt(np.mean(x8 ** 2))) + 1e-9
        self._pegel = rms if self._pegel == 0.0 else 0.95 * self._pegel + 0.05 * rms
        self._puffer = np.concatenate([self._puffer, x8])
        skala = 3_000.0 / self._pegel                     # Pegelregelung: Effektivwert ≈ 3000 (int16)
        while len(self._puffer) >= self.fdv.nin():
            n = self.fdv.nin()
            seg = np.clip(self._puffer[:n] * skala, -32767, 32767).astype(np.int16)
            self._puffer = self._puffer[n:]
            s = self.fdv.rx(seg)
            if len(s):
                a = self._hoch((s.astype(np.float32) / 32768.0).astype(np.complex64)).real
                with self._lock:
                    self._ton.append(a.astype(np.float32))
                    self._ton_n += len(a)
                    while self._ton_n > AUDIO_RATE:
                        self._ton_n -= len(self._ton.popleft())
        sync, snr = self.fdv.stand()
        bits, fehler = self.fdv.bitfehler()
        self.stand = FreedvStand(sync, snr, self.fdv.empfangen_text, bits, fehler)

    def ton_holen(self) -> np.ndarray:
        with self._lock:
            if not self._ton:
                return np.zeros(0, np.float32)
            a = np.concatenate(self._ton)
            self._ton.clear()
            self._ton_n = 0
        return a

    def beenden(self) -> None:
        self.fdv.schliessen()


# --- Senden --------------------------------------------------------------------------------------
def sprache_aus_datei(pfad: str | Path, ffmpeg: str = "ffmpeg") -> np.ndarray:
    """Beliebige Audiodatei → Sprache 8 kHz mono int16 (über ffmpeg)."""
    import subprocess
    roh = subprocess.run([ffmpeg, "-loglevel", "error", "-i", str(pfad), "-ac", "1", "-ar", "8000", "-f", "s16le",
                          "pipe:1"], capture_output=True, check=True, creationflags=nativ.OHNE_FENSTER).stdout
    return np.frombuffer(roh, "<i2").copy()


class FreedvQuelle:
    """Sendequelle: Sprache (int16, 8 kHz; `sprache_zufuehren` vom Mikrofon oder als Datei) → FreeDV → USB-Signal
    bei `ablage_hz` (Dial + Audio relativ zur Gerätemitte) mit der Geräterate. Fehlt Sprache, sendet FreeDV Stille
    (das Modem bleibt synchron)."""

    def __init__(self, modus: str, rate: float, ablage_hz: float, text: str = "", testrahmen: bool = False,
                 datei_sprache: np.ndarray | None = None, wiederholen: bool = True):
        from hamtoolbox.dsp.kanal import Umtaster
        self.fdv = FreeDV(modus, text, testrahmen)
        self.rate = rate
        self.ablage_hz = ablage_hz
        self._hoch = Umtaster(MODEM_RATE, rate, durchlass_hz=2_900)
        # analytisches Signal (nur positives Seitenband): komplexer Bandpass 250 … 2950 Hz bei 8 kS/s
        n = 129
        h = sp.firwin(n, 1_350.0, fs=MODEM_RATE)
        self._hilbert = (h * np.exp(2j * np.pi * 1_600.0 / MODEM_RATE * (np.arange(n) - n // 2))).astype(np.complex64)
        self._hrest = np.zeros(n - 1, np.complex64)
        self._sprache: deque[np.int16] = deque()
        self._datei = datei_sprache
        self._datei_pos = 0
        self._wiederholen = wiederholen
        self._rest = np.zeros(0, np.complex64)
        self._k = 0
        self._lock = threading.Lock()
        self._ende = threading.Event()
        self.rahmen = 0

    def sprache_zufuehren(self, s: np.ndarray) -> None:
        with self._lock:
            self._sprache.extend(np.asarray(s, np.int16).tolist())
            while len(self._sprache) > 3 * MODEM_RATE:          # höchstens 3 s Rückstau
                self._sprache.popleft()

    def _naechste_sprache(self) -> np.ndarray:
        n = self.fdv.n_sprache
        if self._datei is not None and len(self._datei):
            if self._datei_pos + n > len(self._datei):
                if not self._wiederholen:
                    self._ende.set()
                    return np.zeros(n, np.int16)
                self._datei_pos = 0
            s = self._datei[self._datei_pos:self._datei_pos + n]
            self._datei_pos += n
            return s
        with self._lock:
            if len(self._sprache) >= n:
                return np.array([self._sprache.popleft() for _ in range(n)], np.int16)
        return np.zeros(n, np.int16)

    def __call__(self, n: int) -> np.ndarray | None:
        if self._ende.is_set() and not len(self._rest):
            return None
        while len(self._rest) < n and not self._ende.is_set():
            m = self.fdv.tx(self._naechste_sprache()).astype(np.float32) / 32768.0
            self.rahmen += 1
            voll = np.concatenate([self._hrest, m.astype(np.complex64)])
            self._hrest = voll[-(len(self._hilbert) - 1):]
            a = sp.oaconvolve(voll, self._hilbert, mode="valid").astype(np.complex64)
            y = self._hoch(a)
            k = self._k + np.arange(len(y))
            self._k += len(y)
            y = y * np.exp(2j * np.pi * ((self.ablage_hz / self.rate * k) % 1.0)).astype(np.complex64)
            self._rest = np.concatenate([self._rest, y.astype(np.complex64)])
        if self._ende.is_set() and len(self._rest) < n:
            y = np.concatenate([self._rest, np.zeros(n - len(self._rest), np.complex64)])
            self._rest = np.zeros(0, np.complex64)
            return (0.9 * y / 2.0).astype(np.complex64)
        y, self._rest = self._rest[:n], self._rest[n:]
        return (0.9 * y / 2.0).astype(np.complex64)     # Modem-Spitzen bis ≈ 2 nach dem Bandpass

    def beenden(self) -> None:
        self._ende.set()
        self.fdv.schliessen()
