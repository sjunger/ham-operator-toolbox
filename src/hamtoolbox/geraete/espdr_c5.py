"""ESP32-C5 with the espdr firmware of esp32-sdr-trx (firmware-c5/), over the native USB port.
ID `espdr-c5:/dev/cu.usbmodem…`. The Zephyr firmware's driver (esp32c5.py) stays as it is, next to this one.

The protocol is not implemented here: the `espdr` package of esp32-sdr-trx (0BSD) does it
(`pip install -e path/to/esp32-sdr-trx`). This driver loads the firmware's transmitter image into the C5's RAM
over the board's USB-UART bridge (the flash is not touched) and uses it for both directions: that image
receives as well, so switching between receive and transmit needs no new load.

Receive: the firmware's gapless stream at 250 kS/s (cs8), tuned in kHz (2.2 to 2.6 and 4.9 to 5.95 GHz); the
rest of the kHz is moved in software, lower rates are decimated here. Gain index 60 by default (below it SSB
speech breaks up in the C5's 4-bit ring; measured in esp32-sdr-trx, firmware-c5/README.md).

Transmit: the firmware takes the S3's polar records (a frequency offset in 1/16 PLL steps of 28.6 Hz and a gain
code, 40 000 a second), not I/Q. This driver turns I/Q into such records: the instantaneous frequency and the
envelope at 40 kS/s. That carries narrowband signals within about ±19 kHz of the centre (FM, SSB, CW, FT8,
RTTY, packet); wider ones (ATV, DATV) and more than 18 dB of envelope range do not fit. Bands: 2320 to 2450 and
5650 to 5850 MHz. The carrier drifts while transmitting; the thermal model of esp32-sdr-trx corrects most of it.
"""

from __future__ import annotations

import logging
import math
import queue
import threading
import time
from collections.abc import Callable

import numpy as np
from scipy import signal

from hamtoolbox.geraete import freigabe, sicherheit
from hamtoolbox.geraete.basis import (Faehigkeiten, GeraeteFehler, IqBlock, RxQuelle, SendeQuelle, TxSenke,
                                   Zeitbezug)

log = logging.getLogger(__name__)

STREAM_RATE = 250_000
RATEN = (250e3, 125e3, 62.5e3, 31.25e3, 15.625e3)
RECORD_RATE = 40_000
#: Around the centre: the DAC is written at 480 kS/s, its replicas at multiples of that belong to the passband
TX_DURCHLASS_HZ = 1_000_000
BLOCK_S = 0.01
GAIN_VORGABE = 60
#: At most one restart for a new ring window in this time (a level that keeps changing must not stop the stream)
NEUSTART_ABSTAND_S = 2.0


def empfangsband(hz: float) -> bool:
    """Whether the C5 tunes `hz` (its two receive ranges, as espdr's rtl_tcp bridge has them)."""
    return 2.2e9 <= hz <= 2.6e9 or 4.9e9 <= hz <= 5.95e9


def _espdr():
    try:
        from espdr import board, nb, thermal, txlink, txmodes
    except ImportError as exc:
        raise GeraeteFehler("The espdr package of esp32-sdr-trx is missing: pip install -e path/to/esp32-sdr-trx") from exc
    return board, nb, thermal, txlink, txmodes


class Umtaster:
    """Rational resampler for complex blocks that keeps its state from block to block (up/down in lowest terms)."""

    def __init__(self, rate_ein: float, rate_aus: float, taps_je_phase: int = 16):
        a, b = int(round(rate_aus)), int(round(rate_ein))
        g = math.gcd(a, b)
        self.up, self.down = a // g, b // g
        n = taps_je_phase * max(self.up, self.down) | 1
        self.h = (signal.firwin(n, 0.9 / max(self.up, self.down)) * self.up).astype(np.float32)
        self.hist_len = math.ceil(n / self.up / self.down) * self.down        # a multiple of down: the output grid stays aligned
        self.hist = np.zeros(self.hist_len, np.complex64)
        self.rest = np.zeros(0, np.complex64)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if self.up == self.down == 1:
            return x.astype(np.complex64)
        x = np.concatenate([self.rest, x.astype(np.complex64)])
        k = len(x) // self.down * self.down
        self.rest, x = x[k:], x[:k]
        if not k:
            return np.zeros(0, np.complex64)
        buf = np.concatenate([self.hist, x])
        y = signal.upfirdn(self.h, buf, self.up, self.down)
        start = self.hist_len * self.up // self.down
        self.hist = buf[-self.hist_len:]
        return y[start:start + k * self.up // self.down].astype(np.complex64)


def iq_zu_records(z: np.ndarray, letzte: complex, peak: int, versatz_hz: float, txmodes) -> tuple[np.ndarray, complex]:
    """Polar records from I/Q at RECORD_RATE (|z| <= 1): the frequency between successive samples (plus `versatz_hz`)
    and the envelope as gain codes below `peak`. Near zero envelope the phase means nothing: no frequency step there.
    Returns the records and the last sample (the next block's predecessor)."""
    if not len(z):
        return np.zeros(0, np.uint32), letzte
    vor = np.concatenate([[letzte], z[:-1]])
    env = np.minimum(np.abs(z), 1.0)
    f = np.angle(z * np.conj(vor)) * RECORD_RATE / (2 * np.pi)
    f = np.where((env > 1e-3) & (np.abs(vor) > 1e-3), f, 0.0) + versatz_hz
    return txmodes.pack(f / txmodes.Q4_HZ, txmodes.codes_for_levels(env, peak)), complex(z[-1])


class Wache:
    """Watches the noise floor of the received blocks for the C5's 4-bit ring running over.

    The firmware sets the ring's window from the level when a run starts. A signal that comes later and is far
    stronger wraps the samples, and the noise floor across the whole band jumps (a strong but clean signal raises
    only its own bins, not the median). The floor is the median of a block's spectrum; after a baseline of
    BASIS_BLOECKE blocks, SPRUNG_DB above it for HALTE_BLOECKE blocks in a row means: start the run again, so the
    firmware measures the window anew."""

    BASIS_BLOECKE = 20
    SPRUNG_DB = 10.0
    HALTE_BLOECKE = 30

    def __init__(self):
        self.anfang: list[float] = []
        self.basis: float | None = None
        self.hoch = 0

    def __call__(self, x: np.ndarray) -> bool:
        n = 1 << int(np.log2(len(x))) if len(x) >= 64 else 0
        if not n:
            return False
        boden = 10 * np.log10(np.median(np.abs(np.fft.fft(x[:n])) ** 2) / n + 1e-20)
        if self.basis is None:
            self.anfang.append(boden)
            if len(self.anfang) >= self.BASIS_BLOECKE:
                self.basis = float(np.median(self.anfang))
            return False
        if boden > self.basis + self.SPRUNG_DB:
            self.hoch += 1
        else:
            self.hoch = 0
            self.basis += 0.01 * (boden - self.basis)          # follows slow changes of the floor
        return self.hoch >= self.HALTE_BLOECKE


class _Sammler:
    """Turns the firmware's packets into IqBlocks: cs8 to complex64, LO minus RF to RF minus LO, the rest of the
    kHz moved, decimated to the wanted rate, 10 ms blocks; a jump in the sample index marks a gap."""

    def __init__(self, rate: float, verschiebung_hz: float, mitte_hz: float, zeit: Zeitbezug,
                 beim_block: Callable[[IqBlock], None], index0: int, bei_ueberlast: Callable[[], None] | None = None):
        self.rate, self.mitte_hz, self.zeit, self.beim_block = rate, mitte_hz, zeit, beim_block
        self.wache = Wache()
        self.bei_ueberlast = bei_ueberlast
        self.teiler = int(round(STREAM_RATE / rate))
        self.um = Umtaster(STREAM_RATE, rate)
        self.dreh = np.exp(-2j * np.pi * verschiebung_hz / STREAM_RATE)
        self.phase = 1.0 + 0j
        self.erwartet: int | None = None
        self.index = index0
        self.teile: list[np.ndarray] = []
        self.n = 0
        self.luecke = False
        self.block = max(1, int(BLOCK_S * rate))

    def __call__(self, h: dict, nutz: bytes) -> None:
        if h["format"] != 1:
            return
        if self.erwartet is not None and h["first"] != self.erwartet:
            fehlt = (h["first"] - self.erwartet) & 0xFFFFFFFF
            self.flush()
            self.index += fehlt // self.teiler
            self.luecke = True
        self.erwartet = (h["first"] + h["count"]) & 0xFFFFFFFF
        v = np.frombuffer(nutz, np.int8).astype(np.float32) / 128.0
        x = np.conj(v[0::2] + 1j * v[1::2]).astype(np.complex64)
        d = self.phase * self.dreh ** np.arange(1, len(x) + 1)
        self.phase = d[-1] / abs(d[-1]) if len(d) else self.phase
        y = self.um(x * d.astype(np.complex64))
        if len(y):
            self.teile.append(y)
            self.n += len(y)
        if self.n >= self.block:
            self.flush()

    def flush(self) -> None:
        if not self.n:
            return
        x = np.concatenate(self.teile)
        self.teile, self.n = [], 0
        self.zeit.melde(self.index + len(x), time.time())
        self.beim_block(IqBlock(x, self.index, self.rate, self.mitte_hz, self.zeit.utc(self.index), self.luecke))
        self.index += len(x)
        self.luecke = False
        if self.bei_ueberlast is not None and self.wache(x):
            self.bei_ueberlast()


class EspdrC5(RxQuelle, TxSenke):
    """ESP32-C5 running the espdr firmware: receive and transmit, half duplex."""

    def __init__(self, kennung: str, ppm: float = 0.0, gain: int = GAIN_VORGABE, tx_leistung_db: float = -6.0,
                 thermal_modell: str | None = None, link=None):
        super().__init__(ppm)
        self.kennung = kennung
        self.port = kennung.split(":", 1)[1] if ":" in kennung else kennung
        self.name = "ESP32-C5 (espdr)"
        self.gain, self.tx_leistung_db, self.thermal_modell = int(gain), float(tx_leistung_db), thermal_modell
        self.link = link
        self.mitte_hz = 0.0
        self.rate = 0.0
        self._rx_faden: threading.Thread | None = None
        self._rx_halt = threading.Event()
        self._neu = threading.Event()
        self._tx_faden: threading.Thread | None = None
        self._tx_halt = threading.Event()
        self._sendet = False
        self.letzte_sendung: dict | None = None
        self._letzter_neustart = 0.0
        self.neustarts = 0          # runs started again because the level rose (Wache)

    @property
    def faehigkeiten(self) -> Faehigkeiten:
        return Faehigkeiten(True, True, 2.2e9, 5.95e9, RATEN, vollduplex=False,
                            hinweis="espdr firmware, experimental: transmit 2320-2450 and 5650-5850 MHz, narrowband "
                                    "(±19 kHz) only; strong thermal drift while transmitting")

    def oeffnen(self) -> None:
        if self.link is not None:
            return
        board, nb, *_ = _espdr()
        try:
            port = board.ensure(board.TX, port=self.port or None, bridge=None, load="auto", native=False, image=None,
                                log=lambda m: log.info("espdr: %s", m))
            self.link = nb.open_link(port)
            chip = nb.check_firmware(self.link)
        except Exception as exc:  # noqa: BLE001 - espdr raises its own errors; the user needs the message
            self.link = None
            raise GeraeteFehler(f"ESP32-C5 (espdr) could not be opened: {exc}") from exc
        if chip != "esp32c5":
            self.schliessen()
            raise GeraeteFehler(f"The board on {self.port} runs the espdr firmware of a {chip}, not of an ESP32-C5")
        self.name = f"ESP32-C5 espdr ({port})"

    def schliessen(self) -> None:
        self.stoppe_empfang()
        self.stoppe_senden()
        if self.link is not None:
            try:
                self.link.ser.close()
            except Exception:  # noqa: BLE001
                pass
            self.link = None

    # --- receive -----------------------------------------------------------------------------------
    def starte_empfang(self, mitte_hz: float, rate: float, beim_block: Callable[[IqBlock], None]) -> None:
        if rate not in RATEN:
            raise GeraeteFehler(f"ESP32-C5 (espdr) takes the rates {', '.join(f'{r / 1e3:g}' for r in RATEN)} kS/s")
        if not empfangsband(mitte_hz):
            raise GeraeteFehler(f"ESP32-C5 (espdr) receives only 2200-2600 and 4900-5950 MHz, not {mitte_hz / 1e6:.3f} MHz")
        self.oeffnen()
        self.stoppe_empfang()
        _, nb, *_ = _espdr()
        self.mitte_hz, self.rate = float(mitte_hz), float(rate)
        self._rx_halt.clear()
        self._neu.clear()
        zeit = Zeitbezug(rate)

        def lauf() -> None:
            index = 0
            luecke_vor = False
            try:
                while not self._rx_halt.is_set():
                    self._neu.clear()
                    mitte = self.mitte_hz
                    f = self.korrigiert(mitte)
                    try:
                        lo = nb.configure_receiver(self.link, f, 4, nb.FORMATS["cs8"], 4, self.gain)
                    except nb.CommandError as exc:
                        # A frequency the C5 cannot tune (another band chosen): wait for the next one, do not end
                        log.warning("espdr: %.3f MHz refused (%s); waiting for another frequency", mitte / 1e6, exc)
                        while not (self._rx_halt.is_set() or self._neu.is_set()):
                            time.sleep(0.05)
                        continue
                    neu_messen = threading.Event()

                    def ueberlast() -> None:
                        # the ring runs over: a new run measures the window again (a gap of some 10 ms, marked)
                        if time.monotonic() - self._letzter_neustart > NEUSTART_ABSTAND_S:
                            log.info("espdr: the level rose; starting the run again to measure the ring's window")
                            neu_messen.set()

                    sammler = _Sammler(rate, lo * (1 + self.ppm * 1e-6) - mitte, mitte, zeit, beim_block, index, ueberlast)
                    sammler.luecke = luecke_vor             # every run after the first follows a pause in the stream
                    status, wert, stats = self.link.run(
                        0, sammler, stop_flag=lambda: self._rx_halt.is_set() or self._neu.is_set() or neu_messen.is_set())
                    sammler.flush()
                    index = sammler.index
                    luecke_vor = True
                    if neu_messen.is_set():
                        self._letzter_neustart = time.monotonic()
                        self.neustarts += 1
                        index += int(0.1 * rate)            # about the time the restart takes
                    if wert:
                        log.warning("espdr: run failed, code %s; restarting", wert)
                        time.sleep(0.3)
            except Exception as exc:  # noqa: BLE001 - reported, the thread ends
                log.error("espdr: receiving stopped: %s", exc)

        self._rx_faden = threading.Thread(target=lauf, name="espdr-c5-empfang", daemon=True)
        self._rx_faden.start()

    def stoppe_empfang(self) -> None:
        self._rx_halt.set()
        if self._rx_faden and self._rx_faden.is_alive() and self._rx_faden is not threading.current_thread():
            self._rx_faden.join(timeout=5)
        self._rx_faden = None

    def setze_frequenz(self, mitte_hz: float) -> None:
        self.mitte_hz = float(mitte_hz)
        self._neu.set()

    def setze_verstaerkung(self, werte: dict) -> None:
        self.gain = int(werte.get("gain", self.gain))
        self.tx_leistung_db = float(werte.get("txpower_db", self.tx_leistung_db))
        if self.empfaengt:
            self._neu.set()

    @property
    def empfaengt(self) -> bool:
        return self._rx_faden is not None and self._rx_faden.is_alive()

    # --- transmit (experimental) -------------------------------------------------------------------
    def starte_senden(self, mitte_hz: float, rate: float, quelle: SendeQuelle,
                      beim_ende: Callable[[], None] | None = None,
                      belegt_hz: tuple[float, float] | None = None, kabeltest: bool = False) -> None:
        _, _, thermal, txlink, txmodes = _espdr()
        von, bis = belegt_hz or (mitte_hz - rate / 2, mitte_hz + rate / 2)
        sicherheit.pruefe(mitte_hz, von, bis, durchlass_hz=TX_DURCHLASS_HZ, kabeltest=kabeltest)
        freigabe.pruefe(self.kennung, self.name, mitte_hz, {"txpower_db": self.tx_leistung_db}, kabeltest)
        if not txlink.in_band(mitte_hz, "esp32c5"):
            raise GeraeteFehler(f"ESP32-C5 (espdr) transmits only on {txlink.bands_text('esp32c5')}")
        if max(abs(von - mitte_hz), abs(bis - mitte_hz)) > txmodes.MAX_Q4 * txmodes.Q4_HZ:
            raise GeraeteFehler("ESP32-C5 (espdr) transmits narrowband signals only (within about ±19 kHz of the centre)")
        self.oeffnen()
        self.stoppe_empfang()
        self.stoppe_senden()
        f = self.korrigiert(mitte_hz)
        lo_hz = int(round(f / 100.0)) * 100
        sitzung = txlink.Session(self.link)
        korrektur = None
        if self.thermal_modell:
            werte = thermal.load_params(self.thermal_modell)
            korrektur = thermal.Thermal(sitzung.chip_temperature(), RECORD_RATE, mitte_hz, werte)
        try:
            sitzung.configure(lo_hz, RECORD_RATE, drift_hz=0, limit_s=3600)
            sitzung.begin(expect_word=txlink.lo_word(lo_hz))
        except Exception as exc:  # noqa: BLE001
            raise GeraeteFehler(f"ESP32-C5 (espdr) did not start transmitting: {exc}") from exc
        peak = txmodes.peak_code(max(-txmodes.RANGE_DB, min(0.0, self.tx_leistung_db)))
        records: queue.Queue = queue.Queue(maxsize=32)
        self._tx_halt.clear()
        self._sendet = True

        def erzeuger() -> None:
            um = Umtaster(rate, RECORD_RATE)
            letzte = 0j
            stueck = max(1, int(rate * 0.05))
            try:
                while not self._tx_halt.is_set():
                    x = quelle(stueck)
                    if x is None:
                        break
                    rec, letzte = iq_zu_records(um(np.asarray(x, np.complex64)), letzte, peak, f - lo_hz, txmodes)
                    if korrektur is not None:
                        rec = korrektur.apply(rec)
                    records.put(rec)
            except Exception as exc:  # noqa: BLE001
                log.error("espdr: transmit source failed: %s", exc)
            finally:
                records.put(None)

        def lauf() -> None:
            threading.Thread(target=erzeuger, name="espdr-c5-records", daemon=True).start()
            try:
                self.letzte_sendung = sitzung.stream(records, stop=self._tx_halt)
                if self.letzte_sendung.get("underruns"):
                    log.warning("espdr: %s underruns while transmitting", self.letzte_sendung["underruns"])
            except Exception as exc:  # noqa: BLE001
                log.error("espdr: transmitting stopped: %s", exc)
            finally:
                self._sendet = False
                if beim_ende:
                    beim_ende()

        self._tx_faden = threading.Thread(target=lauf, name="espdr-c5-senden", daemon=True)
        self._tx_faden.start()

    def stoppe_senden(self) -> None:
        self._tx_halt.set()
        if self._tx_faden and self._tx_faden.is_alive() and self._tx_faden is not threading.current_thread():
            self._tx_faden.join(timeout=12)
        self._tx_faden = None

    @property
    def sendet(self) -> bool:
        return self._sendet
