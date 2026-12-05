"""FreeDATA-Modem: libcodec2 laden, Modi öffnen, Rahmen modulieren (Präambel + Rahmen mit CRC16 + Postambel,
8 kHz, int16 – wie FreeDATA `modulator.create_burst`) und demodulieren (nin-Takt je Modus, wie FreeDATA
`demodulator.demodulate_audio`).

Bibliothek: zuerst vendor/codec2/lib (tools/codec2_bauen.sh, codec2 nach 1.2.0 mit DATAC14 und DATA_CUSTOM),
sonst eine installierte. Ohne DATAC14 und eigene OFDM-Modi ist FreeDATA nicht kompatibel – `verfuegbar()` meldet
dann den Grund.
"""

from __future__ import annotations

import ctypes
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from hamtoolbox import nativ
from hamtoolbox.modi.freedata import c2modi
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE

RATE = 8_000
DATA_CUSTOM = 21
FSK_CUSTOM = 9

_lib = None
_grund = ""
_sperre = threading.Lock()


def _kandidaten() -> list[str]:
    hier = Path(__file__).resolve()
    aus = []
    for basis in hier.parents:
        lib = basis / "vendor" / "codec2" / "lib"
        if lib.is_dir():
            aus += [str(p) for p in sorted(lib.glob("libcodec2*.dylib")) + sorted(lib.glob("libcodec2*.so*"))]
            break
    return nativ.mitgeliefert("libcodec2") + aus + nativ.fremd([], [], ["libcodec2.dll", "codec2.dll"]) + [
                  "/opt/homebrew/lib/libcodec2.dylib", "/usr/local/lib/libcodec2.dylib", "libcodec2.so.1.2",
                  "libcodec2.so"]


def lib():
    """libcodec2 mit DATAC14 und DATA_CUSTOM; OSError mit Grund, wenn keine passende da ist."""
    global _lib, _grund
    with _sperre:
        if _lib is not None:
            return _lib
        gruende = []
        for k in _kandidaten():
            try:
                l = nativ.lade(k)
            except OSError:
                continue
            _signaturen(l)
            f = l.freedv_open(FREEDV_MODE.signalling_ack.value)
            if not f:
                gruende.append(f"{k}: without DATAC14")
                continue
            l.freedv_close(f)
            _lib = l
            return l
        _grund = "; ".join(gruende) or "libcodec2 not found"
        raise OSError("libcodec2 for FreeDATA missing (tools/codec2_bauen.sh): " + _grund)


def verfuegbar() -> tuple[bool, str]:
    try:
        lib()
        return True, ""
    except OSError as exc:
        return False, str(exc)


def _signaturen(l) -> None:
    v, i = ctypes.c_void_p, ctypes.c_int
    l.freedv_open.argtypes, l.freedv_open.restype = [i], v
    l.freedv_open_advanced.argtypes = [i, ctypes.POINTER(c2modi.FREEDV_ADVANCED)]
    l.freedv_open_advanced.restype = v
    l.freedv_close.argtypes = [v]
    for name in ("freedv_get_bits_per_modem_frame", "freedv_nin", "freedv_get_n_tx_modem_samples",
                 "freedv_get_n_tx_preamble_modem_samples", "freedv_get_n_tx_postamble_modem_samples",
                 "freedv_get_rx_status", "freedv_get_n_max_modem_samples"):
        getattr(l, name).argtypes, getattr(l, name).restype = [v], i
    l.freedv_set_frames_per_burst.argtypes, l.freedv_set_frames_per_burst.restype = [v, i], None
    l.freedv_rawdatarx.argtypes, l.freedv_rawdatarx.restype = [v, ctypes.c_char_p, ctypes.c_void_p], i
    l.freedv_rawdatatx.argtypes, l.freedv_rawdatatx.restype = [v, ctypes.c_void_p, ctypes.c_void_p], None
    l.freedv_rawdatapreambletx.argtypes, l.freedv_rawdatapreambletx.restype = [v, ctypes.c_void_p], i
    l.freedv_rawdatapostambletx.argtypes, l.freedv_rawdatapostambletx.restype = [v, ctypes.c_void_p], i
    l.freedv_gen_crc16.argtypes, l.freedv_gen_crc16.restype = [ctypes.c_char_p, i], ctypes.c_ushort
    l.freedv_get_modem_stats.argtypes = [v, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_float)]
    l.freedv_get_modem_stats.restype = None


def oeffnen(mode: FREEDV_MODE) -> int:
    """Neue codec2-Instanz für einen FreeDATA-Modus (wie FreeDATA `open_instance`)."""
    l = lib()
    if mode.value in c2modi.ofdm_configurations:
        z = l.freedv_open_advanced(DATA_CUSTOM, ctypes.byref(c2modi.ofdm_configurations[mode.value]))
    elif mode.value in c2modi.fsk_configurations:
        z = l.freedv_open_advanced(FSK_CUSTOM, ctypes.byref(c2modi.fsk_configurations[mode.value]))
    else:
        z = l.freedv_open(mode.value)
    if not z:
        raise OSError(f"codec2 cannot open {mode.name}")
    return z


_bpf: dict[int, int] = {}


def bytes_je_rahmen(mode: FREEDV_MODE) -> int:
    """Bytes je Modemrahmen einschließlich der 2 Byte CRC16."""
    if mode.value not in _bpf:
        z = oeffnen(mode)
        _bpf[mode.value] = lib().freedv_get_bits_per_modem_frame(z) // 8
        lib().freedv_close(z)
    return _bpf[mode.value]


class Modulator:
    def __init__(self):
        self._inst: dict[int, int] = {}

    def _f(self, mode: FREEDV_MODE) -> int:
        if mode.value not in self._inst:
            self._inst[mode.value] = oeffnen(mode)
        return self._inst[mode.value]

    def burst(self, mode: FREEDV_MODE, rahmen: list[bytes], wiederholungen: int = 1, pause_ms: int = 0,
              vorlauf_ms: int = 0) -> np.ndarray:
        """Wie FreeDATA `create_burst`: je Rahmen Präambel, Rahmen (aufgefüllt, CRC16 big-endian), Postambel."""
        l, f = lib(), self._f(mode)
        teile = [np.zeros(int(RATE * vorlauf_ms / 1000), np.int16)]
        bpf = l.freedv_get_bits_per_modem_frame(f) // 8
        for _ in range(wiederholungen):
            for r in rahmen:
                n = l.freedv_get_n_tx_preamble_modem_samples(f)
                buf = np.zeros(n, np.int16)
                l.freedv_rawdatapreambletx(f, buf.ctypes.data)
                teile.append(buf)
                nutz = bytearray(bpf - 2)
                nutz[:len(r)] = r
                crc = l.freedv_gen_crc16(bytes(nutz), bpf - 2)
                daten = bytes(nutz) + int(crc).to_bytes(2, "big")
                n = l.freedv_get_n_tx_modem_samples(f)
                buf = np.zeros(n, np.int16)
                ein = (ctypes.c_ubyte * bpf).from_buffer_copy(daten)
                l.freedv_rawdatatx(f, buf.ctypes.data, ein)
                teile.append(buf)
                n = l.freedv_get_n_tx_postamble_modem_samples(f)
                buf = np.zeros(n, np.int16)
                l.freedv_rawdatapostambletx(f, buf.ctypes.data)
                teile.append(buf)
            teile.append(np.zeros(int(RATE * pause_ms / 1000), np.int16))
        return np.concatenate(teile)

    def schliessen(self) -> None:
        for z in self._inst.values():
            lib().freedv_close(z)
        self._inst.clear()


@dataclass
class Empfangen:
    mode: FREEDV_MODE
    daten: bytes          # einschließlich CRC16 am Ende (wie in FreeDATA)
    snr: int


class Demodulator:
    """Mehrere Modi parallel; `zufuehren` nimmt 8-kHz-Audio (float −1 … 1 oder int16) und liefert Rahmen."""

    def __init__(self, modi: list[FREEDV_MODE] | None = None):
        self._z: dict[int, dict] = {}
        self.setze_modi(modi or [FREEDV_MODE.signalling, FREEDV_MODE.signalling_ack, FREEDV_MODE.datac4])

    def setze_modi(self, modi: list[FREEDV_MODE]) -> None:
        l = lib()
        werte = {m.value for m in modi}
        for v in list(self._z):
            if v not in werte:
                l.freedv_close(self._z.pop(v)["f"])
        for m in modi:
            if m.value not in self._z:
                f = oeffnen(m)
                l.freedv_set_frames_per_burst(f, 1)
                bpf = l.freedv_get_bits_per_modem_frame(f) // 8
                self._z[m.value] = {"f": f, "mode": m, "bpf": bpf, "aus": ctypes.create_string_buffer(bpf),
                                    "puffer": np.zeros(0, np.int16)}

    @property
    def modi(self) -> list[FREEDV_MODE]:
        return [z["mode"] for z in self._z.values()]

    def zufuehren(self, audio: np.ndarray) -> list[Empfangen]:
        l = lib()
        if audio.dtype != np.int16:
            audio = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
        aus = []
        for z in self._z.values():
            z["puffer"] = np.concatenate([z["puffer"], audio])
            f = z["f"]
            nin = l.freedv_nin(f)
            while len(z["puffer"]) >= nin:
                stueck = np.ascontiguousarray(z["puffer"][:nin])
                n = l.freedv_rawdatarx(f, z["aus"], stueck.ctypes.data)
                z["puffer"] = z["puffer"][nin:]
                nin = l.freedv_nin(f)
                if n == z["bpf"]:
                    sync, snr = ctypes.c_int(), ctypes.c_float()
                    l.freedv_get_modem_stats(f, ctypes.byref(sync), ctypes.byref(snr))
                    aus.append(Empfangen(z["mode"], bytes(z["aus"].raw[:n]), int(round(snr.value))))
        return aus

    def schliessen(self) -> None:
        for z in self._z.values():
            lib().freedv_close(z["f"])
        self._z.clear()
