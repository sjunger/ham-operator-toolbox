"""HackRF One über libhackrf (ctypes, keine Python-Bindings). Mehrere Geräte gleichzeitig,
Auswahl über die Seriennummer (Kennung `hackrf:SERIENNUMMER`).

Empfang und Senden laufen als durchgehende Streams: Der Sender wird einmal gestartet und zieht
Samples aus einer Quelle; bis zur nächsten Aussendung liefert die Quelle Nullen. So beginnt eine
Aussendung zeitgenau, ohne den Startverzug eines neuen Prozesses (Messung Phase 0: 0,3–1,8 s).

Sicherheit: Der Vorverstärker (Antennen-/TX-Amp) bleibt aus; die Antennenspeisung wird nie
eingeschaltet. Jeder Sendestart wird über `sicherheit.pruefe` freigegeben.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import sys
import threading
import time
from collections.abc import Callable

import numpy as np

from hamtoolbox import nativ
from hamtoolbox.geraete import freigabe, sicherheit
from hamtoolbox.geraete.basis import (Faehigkeiten, GeraeteFehler, IqBlock, RxQuelle, SendeQuelle, TxSenke,
                                   Zeitbezug)

log = logging.getLogger(__name__)

RATEN = (2e6, 4e6, 8e6, 10e6, 16e6, 20e6)
#: Basisbandfilter beim Senden (kleinste Einstellung des MAX2837); bestimmt den Durchlassbereich
TX_FILTER_HZ = 1_750_000


_FILTERSTUFEN = (1_750_000, 2_500_000, 3_500_000, 5_000_000, 5_500_000, 6_000_000, 7_000_000, 8_000_000,
                 9_000_000, 10_000_000, 12_000_000, 14_000_000, 15_000_000, 20_000_000, 24_000_000, 28_000_000)


def tx_filter_hz(mitte_hz: float, belegt_hz: tuple[float, float] | None = None) -> int:
    """Basisbandfilter beim Senden: kleinste Stufe des MAX2837, die den belegten Bereich samt Ablage zur Mitte
    (+20 kHz) umfasst, mindestens 1,75 MHz – z. B. DVB-T 2 MHz (±0,95 MHz um die Mitte) → 2,5 MHz."""
    noetig = TX_FILTER_HZ
    if belegt_hz:
        noetig = max(noetig, 2 * max(abs(belegt_hz[0] - mitte_hz), abs(belegt_hz[1] - mitte_hz)) + 20_000)
    return next((s for s in _FILTERSTUFEN if s >= noetig), _FILTERSTUFEN[-1])


class _Transfer(ctypes.Structure):
    _fields_ = [("device", ctypes.c_void_p), ("buffer", ctypes.POINTER(ctypes.c_uint8)),
                ("buffer_length", ctypes.c_int), ("valid_length", ctypes.c_int),
                ("rx_ctx", ctypes.c_void_p), ("tx_ctx", ctypes.c_void_p)]


class _Liste(ctypes.Structure):
    _fields_ = [("serial_numbers", ctypes.POINTER(ctypes.c_char_p)), ("usb_board_ids", ctypes.c_void_p),
                ("usb_device_index", ctypes.c_void_p), ("devicecount", ctypes.c_int),
                ("usb_devices", ctypes.c_void_p), ("usb_devicecount", ctypes.c_int)]


_RUECKRUF = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(_Transfer))
_lib = None
_lib_lock = threading.Lock()


def bibliothek():
    """libhackrf laden und einmal initialisieren."""
    global _lib
    with _lib_lock:
        if _lib is not None:
            return _lib
        kandidaten = nativ.mitgeliefert("libhackrf") + [ctypes.util.find_library("hackrf")] + nativ.fremd(
            ["/opt/homebrew/lib/libhackrf.dylib", "/usr/local/lib/libhackrf.dylib"], ["libhackrf.so.0"],
            ["hackrf.dll", "libhackrf.dll"])
        for k in kandidaten:
            if not k:
                continue
            try:
                lib = nativ.lade(k)
                break
            except OSError:
                continue
        else:
            raise GeraeteFehler("libhackrf not found – please install the HackRF software "
                                "(macOS: brew install hackrf)")
        lib.hackrf_device_list.restype = ctypes.POINTER(_Liste)
        lib.hackrf_device_list_free.argtypes = [ctypes.POINTER(_Liste)]
        lib.hackrf_open_by_serial.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
        for name in ("hackrf_close", "hackrf_stop_rx", "hackrf_stop_tx", "hackrf_is_streaming"):
            getattr(lib, name).argtypes = [ctypes.c_void_p]
        lib.hackrf_set_freq.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        lib.hackrf_set_sample_rate.argtypes = [ctypes.c_void_p, ctypes.c_double]
        for name in ("hackrf_set_lna_gain", "hackrf_set_vga_gain", "hackrf_set_txvga_gain"):
            getattr(lib, name).argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.hackrf_set_baseband_filter_bandwidth.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.hackrf_compute_baseband_filter_bw.argtypes = [ctypes.c_uint32]
        lib.hackrf_compute_baseband_filter_bw.restype = ctypes.c_uint32
        lib.hackrf_set_amp_enable.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        lib.hackrf_set_antenna_enable.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        lib.hackrf_start_rx.argtypes = [ctypes.c_void_p, _RUECKRUF, ctypes.c_void_p]
        lib.hackrf_start_tx.argtypes = [ctypes.c_void_p, _RUECKRUF, ctypes.c_void_p]
        rc = lib.hackrf_init()
        if rc != 0:
            raise GeraeteFehler(f"hackrf_init failed ({rc})")
        _lib = lib
        return lib


def _liste() -> tuple[list[str], int]:
    """(Seriennummern der zugänglichen HackRF, Zahl der angesteckten ohne Zugriff). libhackrf zählt jeden HackRF am
    USB, liest die Seriennummer aber nur, wenn es das Gerät öffnen kann – fehlt sie, fehlt der Zugriff (Windows: kein
    WinUSB-Treiber, Linux: keine udev-Regel)."""
    lib = bibliothek()
    liste = lib.hackrf_device_list()
    if not liste:
        return [], 0
    try:
        roh = [liste.contents.serial_numbers[i] for i in range(liste.contents.devicecount)]
    finally:
        lib.hackrf_device_list_free(liste)
    return [r.decode() for r in roh if r], sum(1 for r in roh if not r)


def seriennummern() -> list[str]:
    """Seriennummern aller angeschlossenen HackRF."""
    return _liste()[0]


def ohne_zugriff() -> int:
    """Zahl der angesteckten HackRF, die sich nicht öffnen lassen."""
    return _liste()[1]


def zugriff_hinweis(plattform: str = sys.platform) -> str:
    """Was zu tun ist, wenn ein HackRF angesteckt ist, sich aber nicht öffnen lässt."""
    if plattform == "win32":
        # Ab Firmware 2017.02.1 meldet sich der HackRF als WinUSB-Gerät (WCID); Windows 8/10/11 richtet den Treiber
        # dann selbst ein. Ältere Firmware braucht ihn einmal von Hand.
        return ("Windows has no WinUSB driver for it. HackRF firmware 2017.02.1 or newer gets it automatically – "
                "update the firmware (hackrf_spiflash), or install WinUSB once with Zadig (zadig.akeo.ie). "
                "Is another program using it?")
    if plattform.startswith("linux"):
        return ("No access rights: install the HackRF udev rule (Debian/Ubuntu: apt install hackrf), then unplug "
                "and plug in the HackRF again. Is another program using it?")
    return "Is another program using it?"


def _pruefen(rc: int, was: str) -> None:
    if rc != 0:
        raise GeraeteFehler(f"HackRF: {was} failed (error {rc})")


#: Pause nach dem Schließen, bevor das Gerät für die andere Richtung neu geöffnet wird
UMSCHALT_PAUSE_S = 0.05


def vorverzerren(x: np.ndarray, k: complex) -> np.ndarray:
    """Vorverzerrung gegen den Spiegel: erzeugt der Sender aus x das Signal x + k·x̄ (Spiegel mit Faktor k), wird aus
    (x − k·x̄)/(1 + |k|) genau x·(1 − |k|) – der Spiegel ist weg, das Nutzsignal um 20·log(1 − |k|) dB schwächer
    (|k| = 0,75: −12 dB). Geteilt durch 1 + |k| bleibt |x| ≤ 1."""
    return ((x - k * np.conj(x)) / (1.0 + abs(k))).astype(np.complex64)


def lo_korrigieren(x: np.ndarray, d: complex) -> np.ndarray:
    """Gleichanteil d gegen das LO-Übersprechen addieren; geteilt durch 1 + |d| bleibt |x| ≤ 1."""
    return ((x + d) / (1.0 + abs(d))).astype(np.complex64)


class HackRF(RxQuelle, TxSenke):
    """Ein HackRF One. Halbduplex: Empfang und Senden schließen sich am selben Gerät aus."""

    def __init__(self, kennung: str, ppm: float = 0.0, lna: int = 24, vga: int = 20, txvga: int = 0,
                 bandfilter: bool = False, iq_k: complex = 0j, iq_baender: dict[str, complex] | None = None,
                 lo_baender: dict[str, complex] | None = None):
        super().__init__(ppm)
        #: Vorverzerrung gegen den Spiegel beim Senden: gesendet wird (x − k·x̄)/(1 + |k|). Der HackRF hat auf KW kaum
        #: Spiegelunterdrückung (V31: Spiegel −1,5 … −2,5 dB); k wird mit werkzeuge/messung/iq_kalibrieren.py eingemessen
        #: und darf sich während einer Aussendung ändern (Kalibrierung)
        self.iq_k = complex(iq_k)
        #: k je Amateurband (Name wie in sicherheit, z. B. "13 cm"); gilt statt iq_k, wenn die Sendemitte in dem Band
        #: liegt. Ab etwa 1 GHz hängt k von der Frequenz ab (V36: k aus KW verschlechtert 13 cm um 8 dB)
        self.iq_baender = {n: complex(k) for n, k in (iq_baender or {}).items()}
        #: LO-Korrektur je Band: ein kleiner Gleichanteil d im Basisband hebt das Übersprechen des LO auf (V36: LO-Rest
        #: −35 … −43 dBc). `lo_d` gilt für alle Bänder ohne eigenen Wert und darf sich während einer Aussendung ändern
        self.lo_baender = {n: complex(d) for n, d in (lo_baender or {}).items()}
        self.lo_d = 0j
        #: externes Bandfilter am Ausgang (Haken unter Einstellungen → Geräte): auf Bändern, die schmaler sind als das
        #: Basisbandfilter (KW, 4 m), darf gesendet werden, solange Mitte, Signal und Spiegel im Band liegen
        self.bandfilter = bool(bandfilter)
        self.kennung = kennung
        self.seriennummer = kennung.split(":", 1)[1] if ":" in kennung else ""
        self.name = f"HackRF {self.seriennummer[-8:]}" if self.seriennummer else "HackRF"
        self.lna, self.vga, self.txvga = lna, vga, txvga
        self._dev = ctypes.c_void_p()
        self._rueckruf = None  # Referenz halten, sonst räumt Python den C-Rückruf weg
        self._rx_aktiv = False
        self._tx_aktiv = False
        self._tx_gestartet = False
        self._index = 0
        self._zeit: Zeitbezug | None = None
        self.rate = 0.0
        self.mitte_hz = 0.0

    @property
    def faehigkeiten(self) -> Faehigkeiten:
        return Faehigkeiten(True, True, 1e6, 6e9, RATEN, vollduplex=False,
                            hinweis="Preamplifier and antenna power stay off")

    # --- Verbindung ----------------------------------------------------------------------------
    def oeffnen(self) -> None:
        if self._dev:
            return
        lib = bibliothek()
        rc = lib.hackrf_open_by_serial(self.seriennummer.encode() or None, ctypes.byref(self._dev))
        if rc != 0:
            self._dev = ctypes.c_void_p()
            raise GeraeteFehler(f"HackRF {self.seriennummer or ''} cannot be opened (error {rc}) – is it "
                                f"connected? {zugriff_hinweis()}")
        lib.hackrf_set_amp_enable(self._dev, 0)
        lib.hackrf_set_antenna_enable(self._dev, 0)

    def schliessen(self) -> None:
        self.stoppe_empfang()
        self.stoppe_senden()
        if self._dev:
            bibliothek().hackrf_close(self._dev)
            self._dev = ctypes.c_void_p()

    def umschalten(self, warten_s: float = 1.0) -> None:
        """Halbduplex: vor dem Wechsel zwischen Senden und Empfangen alle Datenströme beenden, warten, bis das
        Gerät nicht mehr streamt, und es schließen; der nächste Start öffnet es frisch. Der direkte Wechsel
        stop_tx → start_rx am offenen Gerät ließ einen HackRF im Test hängen (Pegel −40 dB bis zum Neustecken)."""
        self.stoppe_empfang()
        self.stoppe_senden()
        if self._dev:
            lib = bibliothek()
            ende = time.monotonic() + warten_s
            while time.monotonic() < ende and lib.hackrf_is_streaming(self._dev) == 1:
                time.sleep(0.01)
            lib.hackrf_close(self._dev)
            self._dev = ctypes.c_void_p()
        time.sleep(UMSCHALT_PAUSE_S)

    def _einstellen(self, mitte_hz: float, rate: float) -> None:
        lib = bibliothek()
        _pruefen(lib.hackrf_set_sample_rate(self._dev, float(rate)), "sample rate")
        _pruefen(lib.hackrf_set_freq(self._dev, self.korrigiert(mitte_hz)), "frequency")
        lib.hackrf_set_amp_enable(self._dev, 0)
        self.rate, self.mitte_hz = rate, mitte_hz

    # --- Empfang -------------------------------------------------------------------------------
    def starte_empfang(self, mitte_hz: float, rate: float, beim_block: Callable[[IqBlock], None]) -> None:
        if self._tx_aktiv:
            raise GeraeteFehler(f"{self.name} is transmitting (half duplex)")
        self.oeffnen()
        self.stoppe_empfang()
        self._einstellen(mitte_hz, rate)
        lib = bibliothek()
        # Empfangsfilter passend zur Abtastrate (wie hackrf_transfer: 0,75 × Rate)
        _pruefen(lib.hackrf_set_baseband_filter_bandwidth(
            self._dev, lib.hackrf_compute_baseband_filter_bw(int(0.75 * rate))), "baseband filter")
        lib.hackrf_set_lna_gain(self._dev, int(self.lna))
        lib.hackrf_set_vga_gain(self._dev, int(self.vga))
        self._index = 0
        self._zeit = Zeitbezug(rate)

        def rueckruf(t):
            try:
                n = t.contents.valid_length
                roh = np.ctypeslib.as_array(t.contents.buffer, shape=(n,)).view(np.int8)
                x = (roh[0::2].astype(np.float32) + 1j * roh[1::2].astype(np.float32)) / 128.0
                self._zeit.melde(self._index + len(x), time.time())
                beim_block(IqBlock(x.astype(np.complex64), self._index, self.rate, self.mitte_hz,
                                   self._zeit.utc(self._index)))
                self._index += len(x)
            except Exception:  # Fehler im Rückruf dürfen libusb nicht abbrechen lassen
                log.exception("Error in the HackRF receive callback")
            return 0 if self._rx_aktiv else 1

        self._rueckruf = _RUECKRUF(rueckruf)
        self._rx_aktiv = True
        rc = lib.hackrf_start_rx(self._dev, self._rueckruf, None)
        if rc != 0:
            self._rx_aktiv = False
            raise GeraeteFehler(f"HackRF: receiving cannot be started (error {rc})")

    def stoppe_empfang(self) -> None:
        if self._rx_aktiv and self._dev:
            self._rx_aktiv = False
            bibliothek().hackrf_stop_rx(self._dev)

    def setze_frequenz(self, mitte_hz: float) -> None:
        if self._dev:
            _pruefen(bibliothek().hackrf_set_freq(self._dev, self.korrigiert(mitte_hz)), "frequency")
            self.mitte_hz = mitte_hz

    def setze_verstaerkung(self, werte: dict) -> None:
        self.lna = int(werte.get("lna", self.lna))
        self.vga = int(werte.get("vga", self.vga))
        self.txvga = int(werte.get("txvga", self.txvga))
        if self._dev:
            lib = bibliothek()
            lib.hackrf_set_lna_gain(self._dev, self.lna)
            lib.hackrf_set_vga_gain(self._dev, self.vga)
            lib.hackrf_set_txvga_gain(self._dev, self.txvga)

    @property
    def empfaengt(self) -> bool:
        return self._rx_aktiv

    # --- Senden --------------------------------------------------------------------------------
    def iq_k_fuer(self, band_name: str | None) -> complex:
        """I/Q-Korrektur für das Band der Sendemitte: Eintrag fürs Band, sonst der allgemeine Wert iq_k."""
        return self.iq_baender.get(band_name, self.iq_k) if band_name else self.iq_k

    def lo_d_fuer(self, band_name: str | None) -> complex:
        """LO-Korrektur für das Band der Sendemitte: Eintrag fürs Band, sonst lo_d."""
        return self.lo_baender.get(band_name, self.lo_d) if band_name else self.lo_d

    def starte_senden(self, mitte_hz: float, rate: float, quelle: SendeQuelle,
                      beim_ende: Callable[[], None] | None = None,
                      belegt_hz: tuple[float, float] | None = None, kabeltest: bool = False) -> None:
        """Startet den Sendestream. `belegt_hz` (absolut) wird zusätzlich zur Mitte freigegeben geprüft;
        ohne Angabe gilt die ganze Bandbreite ±rate/2 als belegt. Zusätzlich muss der Durchlassbereich
        des Basisbandfilters (Mitte ± TX_FILTER_HZ/2) im Band liegen."""
        von, bis = belegt_hz or (mitte_hz - rate / 2, mitte_hz + rate / 2)
        filter_hz = tx_filter_hz(mitte_hz, belegt_hz)
        sicherheit.pruefe(mitte_hz, von, bis, durchlass_hz=max(filter_hz, rate if not belegt_hz else 0),
                          kabeltest=kabeltest, bandfilter=self.bandfilter)
        freigabe.pruefe(self.kennung, self.name, mitte_hz, {"txvga": self.txvga}, kabeltest)
        if self._rx_aktiv:
            raise GeraeteFehler(f"{self.name} is receiving (half duplex) – stop receiving first")
        if not 0 <= self.txvga <= 47:
            raise GeraeteFehler("TX-VGA must be 0…47")
        self.oeffnen()
        self._einstellen(mitte_hz, rate)
        lib = bibliothek()
        _pruefen(lib.hackrf_set_baseband_filter_bandwidth(self._dev, filter_hz), "baseband filter")
        lib.hackrf_set_txvga_gain(self._dev, int(self.txvga))
        lib.hackrf_set_amp_enable(self._dev, 0)
        ende_gemeldet = threading.Event()
        band = sicherheit.amateurband(mitte_hz)
        band_name = band[2] if band else None

        def rueckruf(t):
            n = t.contents.buffer_length
            puffer = np.ctypeslib.as_array(t.contents.buffer, shape=(n,)).view(np.int8)
            x = quelle(n // 2) if self._tx_aktiv else None
            if x is None:
                puffer[:] = 0
                t.contents.valid_length = n
                if not ende_gemeldet.is_set():
                    ende_gemeldet.set()
                    self._tx_aktiv = False
                    if beim_ende:
                        threading.Thread(target=beim_ende, daemon=True).start()
                return 1
            x = np.asarray(x, np.complex64)
            k = self.iq_k_fuer(band_name)
            if k:
                x = vorverzerren(x, k)
            d = self.lo_d_fuer(band_name)
            if d:
                x = lo_korrigieren(x, d)
            m = min(len(x), n // 2)
            puffer[0:2 * m:2] = np.clip(np.round(x[:m].real * 127), -127, 127)
            puffer[1:2 * m:2] = np.clip(np.round(x[:m].imag * 127), -127, 127)
            puffer[2 * m:] = 0
            t.contents.valid_length = n
            return 0

        self._rueckruf = _RUECKRUF(rueckruf)
        self._tx_aktiv = True
        self._tx_gestartet = True
        rc = lib.hackrf_start_tx(self._dev, self._rueckruf, None)
        if rc != 0:
            self._tx_aktiv = self._tx_gestartet = False
            raise GeraeteFehler(f"HackRF: transmitting cannot be started (error {rc})")

    def stoppe_senden(self) -> None:
        if self._dev and self._tx_gestartet:
            self._tx_aktiv = self._tx_gestartet = False
            bibliothek().hackrf_stop_tx(self._dev)

    @property
    def sendet(self) -> bool:
        return self._tx_aktiv


def ist_verfuegbar() -> bool:
    try:
        bibliothek()
        return True
    except GeraeteFehler:
        return False

