"""FM-Handfunkgerät am Tonadapter (DigiRig Mobile, DigiRig Lite, AIOC): Ton über die USB-Soundkarte des Adapters,
Sendetaste über seine serielle Leitung oder den Soundchip. Es gibt kein CAT: die Frequenz stellt der Nutzer am Gerät
ein, die App zeigt sie nur an und prüft sie gegen Band und Bandplan.

Das Gerät demoduliert und moduliert FM selbst. Damit die Betriebsarten der App unverändert bleiben:

* `fm` (Packet 1200 Bd, APRS): Empfangston → FM um die Kanalmitte; beim Senden FM → Ton.
* `ton` (SSTV, FM hören): der Ton erscheint wie ein USB-Signal über der Dial-Frequenz (wie beim CAT-Transceiver).

Andere Betriebsarten sperrt der Treiber beim Senden: SSB-Betriebsarten gehören nicht in FM-Kanäle, 9600 Bd und M17
brauchen einen Datenanschluss ohne Pre-/Deemphase.

Sendetaste (Quellen: Produktseiten digirig.net, README skuep/AIOC, Direwolf cm108.c; Stand 01.01.2027)
    rts     DigiRig Mobile: RTS seines COM-Ports (CP2102)
    dtr     AIOC: DTR = 1 und RTS = 0
    cm108   DigiRig Lite (auch AIOC ab Firmware 1.2.0): GPIO 3 des Soundchips über HID

Einstellungen im Geräteeintrag (`verstaerkung`): ptt, port (seriell; bei cm108 leer oder HID-Pfad), ton_ein, ton_aus,
pegel, vorlauf_ms (Sendetaste bis Signal). Kennung: `ht:NAME`.
"""

from __future__ import annotations

import atexit
import logging
import sys
import threading
from pathlib import Path

import numpy as np
from scipy import signal

from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.basis import Faehigkeiten, GeraeteFehler
from hamtoolbox.geraete.cat import RATE, Analytisch, CatTransceiver

log = logging.getLogger(__name__)

VORGABE = {"ptt": "rts", "port": "", "pegel": 0.3, "vorlauf_ms": 400}
#: Adapter → Art der Sendetaste
ADAPTER = {"rts": "DigiRig Mobile (serial port, RTS)", "dtr": "AIOC (serial port, DTR)",
           "cm108": "DigiRig Lite (sound chip, GPIO 3)"}
#: USB-Kennungen der seriellen Ports
SERIELL = {"rts": (0x10C4, 0xEA60), "dtr": (0x1209, 0x7388)}
#: Soundchips mit GPIO über HID (Direwolf cm108.c)
CMEDIA = 0x0D8C
CMEDIA_PID = {*range(0x0008, 0x0010), 0x0012, 0x0013, 0x0139, 0x013A, 0x013C}
AIOC = (0x1209, 0x7388)
GPIO = 3
HUB_HZ = 3_000.0
#: belegter Bereich eines FM-Kanals mit Ton bis 3 kHz (für Betriebsarten, die sonst als SSB zählen)
KANAL_HZ = 8_000.0
#: längste SSTV-Bilder dauern knapp 5 Minuten; danach fällt die Sendetaste in jedem Fall
HOECHSTENS_S = 360.0


def weg(modus: str) -> str | None:
    """„fm“, „ton“ oder None (Betriebsart geht nicht über Mikrofon- und Lautsprecherbuchse)."""
    from hamtoolbox.modi import betriebsarten as ba
    from hamtoolbox.modi import packet
    if ba.ist_sstv(modus):
        return "ton"
    if ba.ist_packet(modus) and not (packet.ist_kw(modus) or packet.ist_9600(modus) or packet.ist_lora(modus)):
        return "fm"
    return None


SPERRTEXT = ("A handheld on an audio adapter transmits FM only: choose Packet 1200 Bd / APRS or SSTV. {} is not possible "
             "with it.")


# --- Sendetaste ------------------------------------------------------------------------------------------------------
def cm108_bericht(an: bool, gpio: int = GPIO) -> bytes:
    """HID-Ausgabebericht: Berichtsnummer 0, dann GPIO-Werte und -Richtung (wie Direwolf)."""
    bit = 1 << (gpio - 1)
    return bytes((0, 0, bit if an else 0, bit, 0))


def _passt(vid: int, pid: int) -> bool:
    return (vid == CMEDIA and pid in CMEDIA_PID) or (vid, pid) == AIOC


def hid_geraete(wurzel: str = "/sys/class/hidraw") -> list[str]:
    """Pfade der Soundchips mit GPIO."""
    if sys.platform.startswith("linux"):
        aus = []
        for d in sorted(Path(wurzel).glob("hidraw*")):
            try:
                zeile = next(z for z in (d / "device" / "uevent").read_text().splitlines() if z.startswith("HID_ID="))
                _bus, vid, pid = zeile[7:].split(":")
            except (OSError, StopIteration, ValueError):
                continue
            if _passt(int(vid, 16), int(pid, 16)):
                aus.append(f"/dev/{d.name}")
        return aus
    try:
        import hid
    except ImportError:
        return []
    return list(dict.fromkeys(g["path"].decode() for g in hid.enumerate() if _passt(g["vendor_id"], g["product_id"])))


def serielle_ports(art: str) -> list[str]:
    """COM-Ports, die zum Adapter passen."""
    from serial.tools import list_ports
    return [p.device for p in list_ports.comports() if (p.vid, p.pid) == SERIELL.get(art)]


def _seriell():
    import serial
    return serial.Serial()


class _Hid:
    """Schreibzugriff auf den HID-Teil des Soundchips."""

    def __init__(self, pfad: str):
        if sys.platform.startswith("linux"):
            self._f = open(pfad, "wb", buffering=0)                       # noqa: SIM115
            self.schreiben, self.close = self._f.write, self._f.close
        else:
            import hid
            self._d = hid.device()
            self._d.open_path(pfad.encode())
            self.schreiben, self.close = self._d.write, self._d.close


class Sendetaste:
    """Tritt für den CAT-Treiber an die Stelle von rigctld: kann nur die Sendetaste."""

    def __init__(self, art: str, port: str = ""):
        if art not in ADAPTER:
            raise GeraeteFehler(f"Unknown PTT method: {art}")
        self.art, self.port = art, port
        self.gesperrt = False
        self._sock = None                       # Name wie bei Rigctld: offene Verbindung
        self._an = False
        self._lock = threading.RLock()
        self._waechter: threading.Timer | None = None

    def verbinden(self) -> None:
        with self._lock:
            if self._sock is not None:
                return
            port = self.port or next(iter(hid_geraete() if self.art == "cm108" else serielle_ports(self.art)), "")
            if not port:
                raise GeraeteFehler(f"{ADAPTER[self.art]} not found – plug in the adapter or choose its port (Settings → "
                                    "Devices → double-click the device)")
            try:
                if self.art == "cm108":
                    self._sock = _Hid(port)
                else:
                    s = _seriell()
                    s.port = port
                    s.rts = s.dtr = False                                # beim Öffnen nicht senden
                    s.open()
                    self._sock = s
                self._schalten(False)
            except (OSError, ValueError) as exc:                         # SerialException ist ein OSError
                self._sock = None
                rat = " Run ./install.sh once more and plug the adapter in again." \
                    if isinstance(exc, PermissionError) and sys.platform.startswith("linux") else ""
                raise GeraeteFehler(f"PTT via {port} not possible: {exc}.{rat}") from exc
            atexit.register(self.trennen)            # der Soundchip hielte die Taste sonst nach dem Programmende

    def _schalten(self, an: bool) -> None:
        s = self._sock
        if self.art == "cm108":
            if s.schreiben(cm108_bericht(an)) < 0:
                raise OSError("the sound chip did not accept the command")
        elif self.art == "rts":
            s.rts = an
        else:                                        # AIOC: DTR = 1 und RTS = 0
            s.rts = False
            s.dtr = an

    def ptt(self, an: bool) -> None:
        with self._lock:
            if self._waechter is not None:
                self._waechter.cancel()
                self._waechter = None
            if self._sock is None:
                if not an:
                    return
                if self.gesperrt:
                    raise GeraeteFehler("PTT: connection closed")
                self.verbinden()
            try:
                self._schalten(an)
            except (OSError, ValueError) as exc:
                raise GeraeteFehler(f"PTT could not be switched {'on' if an else 'off'}: {exc}") from exc
            self._an = an
            if an:
                self._waechter = threading.Timer(HOECHSTENS_S, self._zu_lange)
                self._waechter.daemon = True
                self._waechter.start()

    def _zu_lange(self) -> None:
        log.warning("PTT released after %.0f s", HOECHSTENS_S)
        self.ptt(False)

    def ptt_an(self) -> bool:
        return self._an

    def trennen(self) -> None:
        with self._lock:
            if self._sock is None:
                return
            try:
                self.ptt(False)
            except GeraeteFehler:
                log.exception("PTT could not be released")
            s, self._sock = self._sock, None
            try:
                s.close()
            except OSError:
                pass
            atexit.unregister(self.trennen)

    def messwert(self, name: str) -> float:
        raise GeraeteFehler(f"{name} not available without CAT")

    def setze_modus(self, _modus: str, _breite: int = 0) -> None:
        pass


# --- Ton ↔ FM --------------------------------------------------------------------------------------------------------
class FmAusTon:
    """Ton der Lautsprecherbuchse → FM um die Kanalmitte (Vollaussteuerung = 3 kHz Hub), stetig über Blöcke."""

    def __init__(self, rate: float = RATE):
        self._k = 2 * np.pi * HUB_HZ / rate
        self._phase = 0.0

    def __call__(self, x: np.ndarray) -> np.ndarray:
        ph = self._phase + self._k * np.cumsum(x)
        if len(ph):
            self._phase = float(ph[-1] % (2 * np.pi))
        return np.exp(1j * ph).astype(np.complex64)


class TonAusFm:
    """FM-Aussendung der App → Ton für die Mikrofonbuchse (3 kHz Hub = ±1), stetig über Blöcke. Der Tiefpass glättet
    die Stufen der auf 12 kS/s berechneten Phase."""

    def __init__(self, rate: float = RATE):
        self._k = rate / (2 * np.pi * HUB_HZ)
        self._vor = 0j
        self._taps = signal.firwin(65, 4_500.0, fs=rate)
        self._zf = np.zeros(len(self._taps) - 1)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if not len(x):
            return np.zeros(0)
        d = x * np.conj(np.concatenate([[self._vor], x[:-1]]))
        self._vor = x[-1]
        y, self._zf = signal.lfilter(self._taps, 1.0, np.where(np.abs(d) > 1e-4, np.angle(d) * self._k, 0.0), zi=self._zf)
        return y


class Handfunk(CatTransceiver):
    """Ton- und Sendeablauf wie beim CAT-Transceiver, ohne Abstimmung."""

    def __init__(self, kennung: str, ppm: float = 0.0, einstellung: dict | None = None):
        e = {**VORGABE, **(einstellung or {})}
        for fremd in ("transverter", "leistung"):
            e.pop(fremd, None)
        super().__init__(kennung, ppm, e)
        self.rig = Sendetaste(str(e["ptt"]), str(e.get("port", "")))
        self.ptt_mindest_s = max(0.0, float(e["vorlauf_ms"]) / 1000)
        self._rx_weg = "ton"
        self._tx_modus: str | None = None
        self._wege: dict = {}

    @property
    def faehigkeiten(self) -> Faehigkeiten:
        return Faehigkeiten(empfang=True, senden=True, f_min_hz=28e6, f_max_hz=1_300e6, raten=(float(RATE),),
                            hinweis="FM handheld on an audio adapter; set the frequency at the radio")

    def oeffnen(self) -> None:
        self.rig.gesperrt = False
        # Nur die Sendetaste braucht den Adapter-Port; Empfang geht auch ohne (dann meldet erst das Senden den Fehler)
        try:
            self.rig.verbinden()
        except GeraeteFehler as exc:
            log.warning("%s: %s", self.name, exc)

    def _abstimmen(self, dial_hz: float) -> None:
        if sicherheit.amateurband(dial_hz) is None:
            raise GeraeteFehler(f"{dial_hz / 1e6:.6f} MHz is outside the amateur bands")
        self._dial = float(dial_hz)

    def _frequenz_folgen(self, halt: threading.Event) -> None:
        return                                       # keine Rückmeldung vom Gerät

    @property
    def einstellen_text(self) -> str:
        """Was am Gerät eingestellt sein muss."""
        return f"set the radio to {self._dial / 1e6:.4f} MHz FM" if self._dial else ""

    # --- Empfang
    def setze_betriebsart(self, modus: str) -> None:
        """Betriebsart der App: bestimmt, ob der Empfangston als FM oder als Ton weitergeht. Gilt sofort."""
        self._rx_weg = weg(modus) or "ton"

    def setze_empfangsmodus(self, art: str | None, breite_hz: int = 0) -> None:
        if art is not None:
            self._rx_weg = "ton"                     # Hörbetrieb: das Gerät demoduliert selbst

    def _rx_wandler(self):
        self._wege = {"fm": FmAusTon(), "ton": Analytisch(RATE)}
        return lambda x: self._wege[self._rx_weg](x)

    # --- Senden
    def sendeart(self, modus: str) -> None:
        """Betriebsart der nächsten Aussendung; ohne diese Angabe sendet der Treiber nicht."""
        self._tx_modus = modus

    def sende_dial(self, von_hz: float, bis_hz: float) -> float:
        return float(self._dial_vorschlag if self._dial_vorschlag is not None else (von_hz + bis_hz) / 2)

    def starte_senden(self, mitte_hz, rate, quelle, beim_ende=None, belegt_hz=None, kabeltest=False) -> None:
        modus, self._tx_modus = self._tx_modus, None
        w = weg(modus) if modus else None
        if w is None:
            raise GeraeteFehler(SPERRTEXT.format(modus or "This mode"))
        self._ton_aus_fm = TonAusFm() if w == "fm" else None
        self.rig.gesperrt = False
        self.rig.verbinden()                         # ohne Sendetaste gar nicht erst anfangen
        super().starte_senden(mitte_hz, rate, quelle, beim_ende, belegt_hz, kabeltest)

    def _tx_ton(self, x: np.ndarray) -> np.ndarray:
        return self._ton_aus_fm(x) if self._ton_aus_fm is not None else np.real(x)
