"""ESP32-C5 mit der HAM-Operator-Toolbox-Firmware (osmosdr_serial von esp-sdr-zephyr v0.2.0 + Patches) über
den nativen USB-Port (USB-Serial-JTAG). Kennung `esp32c5:/dev/cu.usbmodem…`.

Protokoll (eigene Umsetzung nach `esdr_proto.h` / `esdr_serial.py`):
- Anfrage/Antwort: Kopf `<IBBHHh` (Magic 0x4C525345, Anfrage, Flags, Wert, Länge, Status) + Daten.
  Status < 0 ist ein negativer errno-Wert.
- Empfangsblöcke: 4096 Byte, Kopf `<IHHQ` (Magic 0x4B4C4245, Flags, Anzahl, Sample-Index),
  danach int8-I/Q (Flag 4: int16). Flag 1 = Lücke vor dem Block.
- Sendedaten: Kopf mit Anfrage 0x80, danach int8-I/Q.

Gemessen (Phase 0): 250 kS/s lückenlos; brauchbarer Arbeitspunkt HF-Gain 40 (13 cm) bzw. 50–60 (6 cm),
Digitalverstärkung 30–42 dB. Der C5 driftet beim Erwärmen stark (siehe docs/bericht-phase0.md).
Senden ist experimentell und nur nach `sicherheit.pruefe` möglich.
"""

from __future__ import annotations

import logging
import os
import queue
import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from hamtoolbox.geraete import freigabe, sicherheit
from hamtoolbox.geraete.basis import (Faehigkeiten, GeraeteFehler, IqBlock, RxQuelle, SendeQuelle, TxSenke,
                                   Zeitbezug)

log = logging.getLogger(__name__)

#: Durchlassbereich beim Senden einschließlich der DAC-Abbilder bei ±500 kHz
TX_DURCHLASS_HZ = 1_100_000

SER_MAGIC = 0x4C525345
BLOCK_MAGIC = 0x4B4C4245
SER_IN, SER_TX_DATA = 0x01, 0x80
HDR = struct.Struct("<IBBHHh")
BLK = struct.Struct("<IHHQ")
BLOCK_BYTES = 4096
REQ = dict(GET_INFO=1, SET_MODE=2, SET_FREQ=3, SET_SAMPLE_RATE=4, SET_RX_GAIN=5, SET_TX_GAIN=6,
           SET_BANDWIDTH=7, SET_FORMAT=8, SET_FREQ_CORR=9, GET_STATE=10, GET_STATS=11,
           SET_OPTIONS=12, SET_DIGITAL_GAIN=13, GET_TEMP=0x18, GET_CAL=0x19, SET_CAL=0x1A)
MODE_OFF, MODE_RX, MODE_TX = 0, 1, 2
INFO = struct.Struct("<IHH32sQQIHHHHHH")
STATS = struct.Struct("<QQQQQQIIIIIIIIIIQQIIII")
STATS_NAMEN = ("rx_samples rx_overflow_samples rx_ring_lost_pairs rx_restart_samples usb_in_bytes "
               "usb_out_bytes rx_blocks rx_overflows ring_runs ring_errors ring_late_max "
               "ring_cycles_x100 ring_abandoned ring_gain_refreshed ring_last_status "
               "ring_last_detail tx_samples tx_dropped tx_underruns tx_sessions tx_restarts "
               "tx_queued_max").split()
CAL_HDR = struct.Struct("<iihhhH")
CAL_SIZE = CAL_HDR.size + struct.calcsize("<iiIhHhBB") + 8 * struct.calcsize("<hhi")
TEMP_UNBEKANNT = -32768
FLAG_LUECKE = 1
FLAG_INT16 = 4
ESPRESSIF_VID = 0x303A
RATEN = (250e3, 125e3, 62.5e3, 31.25e3, 15.625e3)


@dataclass
class C5Info:
    firmware: str
    f_min_hz: int
    f_max_hz: int
    rate_max: int
    rx_gain_max: int
    tx_gain_max: int


class Verbindung:
    """Byte-Verbindung (pyserial oder nachgebildet in Tests)."""

    def write(self, data: bytes) -> None: ...
    def read(self, n: int) -> bytes: ...
    def close(self) -> None: ...


class SerielleVerbindung(Verbindung):
    def __init__(self, port: str):
        import serial  # spät importieren: nur nötig, wenn das Gerät genutzt wird
        try:
            self._s = serial.Serial(port, timeout=0.05, write_timeout=2.0)
        except (serial.SerialException, OSError) as exc:
            raise GeraeteFehler(f"Port {port} cannot be opened: {exc} – "
                                "is the native USB port of the C5 plugged in and free?") from exc

    def write(self, data: bytes) -> None:
        self._s.write(data)

    def read(self, n: int) -> bytes:
        return self._s.read(max(1, min(n, self._s.in_waiting or 1)))

    def close(self) -> None:
        self._s.close()


class Protokoll:
    """Anfragen und Empfangsblöcke über eine Verbindung; ein Lesethread verteilt beides."""

    def __init__(self, verbindung: Verbindung):
        self.v = verbindung
        self._antworten: queue.Queue = queue.Queue()
        self._schreib_lock = threading.Lock()
        self._anfrage_lock = threading.Lock()
        self.beim_block: Callable[[tuple, bytes], None] | None = None
        self._halt = threading.Event()
        # Ein früherer Host kann mitten in Sendedaten aufgehört haben: Nullen vervollständigen sie
        self._schreiben(bytes(HDR.size + 4096))
        self._faden = threading.Thread(target=self._lesen, name="esp32c5-lesen", daemon=True)
        self._faden.start()

    def _schreiben(self, data: bytes) -> None:
        with self._schreib_lock:
            self.v.write(data)

    def _lesen(self) -> None:
        puffer = bytearray()
        while not self._halt.is_set():
            try:
                teil = self.v.read(65536)
            except Exception as exc:  # Gerät abgezogen
                log.warning("ESP32-C5: connection lost: %s", exc)
                self._antworten.put(GeraeteFehler(f"Connection to the ESP32-C5 lost: {exc}"))
                return
            if teil:
                puffer += teil
            while len(puffer) >= 4:
                magic = struct.unpack_from("<I", puffer)[0]
                if magic == BLOCK_MAGIC:
                    if len(puffer) < BLOCK_BYTES:
                        break
                    blk = bytes(puffer[:BLOCK_BYTES])
                    del puffer[:BLOCK_BYTES]
                    if self.beim_block:
                        self.beim_block(BLK.unpack_from(blk), blk[BLK.size:])
                elif magic == SER_MAGIC:
                    if len(puffer) < HDR.size:
                        break
                    h = HDR.unpack_from(puffer)
                    if len(puffer) < HDR.size + h[4]:
                        break
                    daten = bytes(puffer[HDR.size:HDR.size + h[4]])
                    del puffer[:HDR.size + h[4]]
                    self._antworten.put((h, daten))
                else:
                    del puffer[:1]  # neu synchronisieren

    def anfrage(self, name: str, wert: int = 0, daten: bytes = b"", in_len: int = 0, timeout: float = 2.0) -> bytes:
        req = REQ[name]
        with self._anfrage_lock:
            while not self._antworten.empty():
                self._antworten.get_nowait()
            self._schreiben(HDR.pack(SER_MAGIC, req, SER_IN if in_len else 0, wert, in_len or len(daten), 0) + daten)
            ende = time.monotonic() + timeout
            while True:
                rest = ende - time.monotonic()
                if rest <= 0:
                    raise GeraeteFehler(f"ESP32-C5 does not answer {name}")
                try:
                    a = self._antworten.get(timeout=rest)
                except queue.Empty:
                    continue
                if isinstance(a, Exception):
                    raise a
                h, d = a
                if h[1] != req:
                    continue
                if h[5] != 0:
                    raise GeraeteFehler(f"ESP32-C5 rejects {name}: {os.strerror(-h[5])}")
                return d

    def sende_daten(self, roh: bytes) -> None:
        for k in range(0, len(roh), 4096):
            teil = roh[k:k + 4096]
            self._schreiben(HDR.pack(SER_MAGIC, SER_TX_DATA, 0, 0, len(teil), 0) + teil)

    def schliessen(self) -> None:
        self._halt.set()
        self._faden.join(timeout=1)
        self.v.close()


def finde_ports() -> list[str]:
    """Native USB-Ports von Espressif-Chips (VID 0x303A)."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return sorted(p.device for p in list_ports.comports() if p.vid == ESPRESSIF_VID)


class ESP32C5(RxQuelle, TxSenke):
    def __init__(self, kennung: str, ppm: float = 0.0, gain: int = 40, dgain: int = 42, txgain: int = 0,
                 verbindung: Verbindung | None = None):
        super().__init__(ppm)
        self.kennung = kennung
        self.port = kennung.split(":", 1)[1] if ":" in kennung else kennung
        self.name = "ESP32-C5"
        self.gain, self.dgain, self.txgain = gain, dgain, txgain
        self._verbindung_vorgabe = verbindung
        self.p: Protokoll | None = None
        self.info: C5Info | None = None
        self._modus = MODE_OFF
        self._zeit: Zeitbezug | None = None
        self.rate = 0.0
        self.mitte_hz = 0.0
        self._erwartet = 0
        self._tx_faden: threading.Thread | None = None
        self._tx_halt = threading.Event()

    @property
    def faehigkeiten(self) -> Faehigkeiten:
        return Faehigkeiten(True, True, 2.2e9, 5.9e9, RATEN, vollduplex=False,
                            hinweis="experimental: strong thermal drift; transmit only for experiments")

    def oeffnen(self) -> None:
        if self.p:
            return
        self.p = Protokoll(self._verbindung_vorgabe or SerielleVerbindung(self.port))
        f = INFO.unpack(self.p.anfrage("GET_INFO", in_len=INFO.size)[:INFO.size])
        werte = dict(zip("magic proto size firmware fmin fmax rate_max rate_count rx_gain_max "
                         "tx_gain_max block_bytes full_scale16 reserved".split(), f))
        self.info = C5Info(werte["firmware"].split(b"\0")[0].decode(errors="replace"), werte["fmin"],
                           werte["fmax"], werte["rate_max"], werte["rx_gain_max"], werte["tx_gain_max"])
        self.name = f"ESP32-C5 ({self.info.firmware})"

    def schliessen(self) -> None:
        self.stoppe_empfang()
        self.stoppe_senden()
        if self.p:
            self.p.schliessen()
            self.p = None

    def statistik(self) -> dict:
        assert self.p
        return dict(zip(STATS_NAMEN, STATS.unpack(self.p.anfrage("GET_STATS", in_len=STATS.size)[:STATS.size])))

    def temperatur(self) -> float | None:
        assert self.p
        h = CAL_HDR.unpack_from(self.p.anfrage("GET_CAL", in_len=CAL_SIZE))
        return None if h[2] == TEMP_UNBEKANNT else h[2] / 10.0

    def _frequenz(self, mitte_hz: float) -> None:
        assert self.p
        self.p.anfrage("SET_FREQ", daten=struct.pack("<Q", self.korrigiert(mitte_hz)))
        self.mitte_hz = mitte_hz

    # --- Empfang -------------------------------------------------------------------------------
    def starte_empfang(self, mitte_hz: float, rate: float, beim_block: Callable[[IqBlock], None]) -> None:
        self.oeffnen()
        assert self.p
        self.stoppe_empfang()
        self._frequenz(mitte_hz)
        self.p.anfrage("SET_SAMPLE_RATE", daten=struct.pack("<I", int(rate)))
        self.p.anfrage("SET_FORMAT", wert=8)
        self.p.anfrage("SET_RX_GAIN", wert=int(self.gain))
        self.p.anfrage("SET_DIGITAL_GAIN", wert=int(self.dgain))
        self.rate = rate
        self._zeit = Zeitbezug(rate)
        self._erwartet = -1

        def block(h: tuple, nutz: bytes) -> None:
            _, flags, n, index = h
            dt = np.int16 if flags & FLAG_INT16 else np.int8
            skala = 32768.0 if flags & FLAG_INT16 else 128.0
            v = np.frombuffer(nutz, dt)[:2 * n].astype(np.float32) / skala
            x = (v[0::2] + 1j * v[1::2]).astype(np.complex64)
            # Der erste Block eines Laufs trägt die Lückenmarke der Firmware (Laufbeginn) – keine echte Lücke
            luecke = self._erwartet >= 0 and (bool(flags & FLAG_LUECKE) or index != self._erwartet)
            self._erwartet = index + n
            self._zeit.melde(index + n, time.time())
            beim_block(IqBlock(x, int(index), self.rate, self.mitte_hz, self._zeit.utc(int(index)), luecke))

        self.p.beim_block = block
        self.p.anfrage("SET_MODE", wert=MODE_RX)
        self._modus = MODE_RX

    def stoppe_empfang(self) -> None:
        if self.p and self._modus == MODE_RX:
            self.p.anfrage("SET_MODE", wert=MODE_OFF, timeout=5.0)
            self.p.beim_block = None
            self._modus = MODE_OFF

    def setze_frequenz(self, mitte_hz: float) -> None:
        if self.p:
            self._frequenz(mitte_hz)

    def setze_verstaerkung(self, werte: dict) -> None:
        self.gain = int(werte.get("gain", self.gain))
        self.dgain = int(werte.get("dgain", self.dgain))
        self.txgain = int(werte.get("txgain", self.txgain))
        if self.p and self._modus == MODE_RX:
            self.p.anfrage("SET_RX_GAIN", wert=self.gain)
            self.p.anfrage("SET_DIGITAL_GAIN", wert=self.dgain)

    @property
    def empfaengt(self) -> bool:
        return self._modus == MODE_RX

    # --- Senden (experimentell) ----------------------------------------------------------------
    def starte_senden(self, mitte_hz: float, rate: float, quelle: SendeQuelle,
                      beim_ende: Callable[[], None] | None = None,
                      belegt_hz: tuple[float, float] | None = None, kabeltest: bool = False) -> None:
        von, bis = belegt_hz or (mitte_hz - rate / 2, mitte_hz + rate / 2)
        # DAC-Abbilder bei ±500 kHz (Phase 0: −17 … −25 dBc) gehören zum Durchlassbereich
        sicherheit.pruefe(mitte_hz, von, bis, durchlass_hz=TX_DURCHLASS_HZ, kabeltest=kabeltest)
        freigabe.pruefe(self.kennung, self.name, mitte_hz, {"txgain": self.txgain}, kabeltest)
        self.oeffnen()
        assert self.p
        self.stoppe_empfang()
        self._frequenz(mitte_hz)
        self.p.anfrage("SET_SAMPLE_RATE", daten=struct.pack("<I", int(rate)))
        self.p.anfrage("SET_FORMAT", wert=8)
        self.p.anfrage("SET_TX_GAIN", wert=int(self.txgain))
        vorher = self.statistik()["tx_sessions"]
        self.p.anfrage("SET_MODE", wert=MODE_TX)
        self._modus = MODE_TX
        self._tx_halt.clear()

        def lauf():
            try:
                while not self._tx_halt.is_set():
                    x = quelle(4096)
                    if x is None:
                        break
                    v = np.empty(2 * len(x), np.int8)
                    v[0::2] = np.clip(np.round(x.real * 127), -127, 127)
                    v[1::2] = np.clip(np.round(x.imag * 127), -127, 127)
                    self.p.sende_daten(v.tobytes())  # blockiert im Takt der Firmware
            finally:
                try:
                    self.p.anfrage("SET_MODE", wert=MODE_OFF, timeout=10.0)
                finally:
                    self._modus = MODE_OFF
                    if beim_ende:
                        beim_ende()

        self._tx_faden = threading.Thread(target=lauf, name="esp32c5-senden", daemon=True)
        self._tx_faden.start()
        # Lehnt die Firmware den Start ab (z. B. Frequenzbereich), steigt der Sitzungszähler nicht
        time.sleep(0.3)
        if self.statistik()["tx_sessions"] == vorher:
            self.stoppe_senden()
            raise GeraeteFehler("ESP32-C5 did not start transmitting (frequency range of the firmware?)")

    def stoppe_senden(self) -> None:
        self._tx_halt.set()
        if self._tx_faden and self._tx_faden.is_alive() and self._tx_faden is not threading.current_thread():
            self._tx_faden.join(timeout=12)
        self._tx_faden = None

    @property
    def sendet(self) -> bool:
        return self._modus == MODE_TX
