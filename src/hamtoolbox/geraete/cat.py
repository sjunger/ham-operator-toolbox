"""CAT-Transceiver (z. B. Xiegu X6200) über Hamlib `rigctld` und die USB-Soundkarte des Geräts.

Für die App sieht der Transceiver aus wie ein I/Q-Gerät:

* Empfang: Das USB-Audio (Realsignal, 48 kHz, Transceiver in USB-D) wird zum analytischen Signal um die
  Dial-Frequenz – ein USB-Ton bei Dial + f liegt im I/Q-Strom bei +f. Mitte = Dial; der Kanal (Dial → 12 kS/s)
  und alle Dekoder arbeiten unverändert. Sichtbar ist nur, was durch das Empfangsfilter des Transceivers geht.
* Senden: Die Sendequelle liefert I/Q um eine Mitte; der Treiber legt den Transceiver auf eine Dial-Frequenz
  knapp darunter, macht daraus USB-Audio (Realteil nach Verschiebung um Mitte − Dial), schaltet die PTT über
  CAT und spielt das Audio auf der Soundkarte ab. Nur schmale Signale (≤ 2,8 kHz, USB-Datenbetrieb).

Einstellungen stehen im Geräteeintrag (`verstaerkung`, gerätespezifisch):
    modell     Hamlib-Modell (X6200: 3091)
    port       serieller Port des Transceivers (macOS /dev/cu.usbserial-…, Linux /dev/ttyUSB0, Windows COM3), nur
               wenn HAM Operator Toolbox rigctld startet
    baud       Baudrate (Vorgabe 19200)
    rigctld    Adresse von rigctld (Vorgabe 127.0.0.1:4532)
    starten    1: HAM Operator Toolbox startet rigctld selbst (Modell, Port, Baud), 0: läuft schon
    ton_ein    Name (Teil) der Soundkarte für den Empfang, ton_aus für das Senden
    pegel      Audiopegel beim Senden 0 … 1 (Vorgabe 0.5)
    leistung   Sendeleistung 0 … 1 (Hamlib RFPOWER) vor jeder Aussendung; ohne Angabe unverändert
    transverter  Transverter hinter dem Gerät, mehrere möglich (Format: geraete/transverter.py)
    tx_verzug_ms  Sendeverzug: Aussendungen mit Zeitraster beginnen so viel früher (wie bei allen Geräten)

Kennung: `cat:NAME`.
"""

from __future__ import annotations

import collections
import logging
import re
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Callable

import numpy as np
from scipy import signal

from hamtoolbox import nativ
from hamtoolbox.geraete import sicherheit, transverter
from hamtoolbox.geraete.basis import (Faehigkeiten, GeraeteFehler, IqBlock, RxQuelle, SendeQuelle, TxSenke,
                                   Zeitbezug)

log = logging.getLogger(__name__)

RATE = 48_000
#: breitestes Signal, das über den Audioweg (SSB-Filter des Transceivers) gesendet wird
MAX_BREITE_HZ = 2_800.0
#: nutzbarer Audiobereich über der Dial-Frequenz beim Senden
AUDIO_VON_HZ, AUDIO_BIS_HZ = 150.0, 3_000.0
#: tx_verzug_ms: Restverzug zwischen Soundkarte und Antenne. Der Treiber legt das Audio selbst auf die geplante
#: Uhrzeit (Ausgabezeit der Soundkarte); CAT-Befehle, PTT und das Öffnen der Ausgabe zählen nicht mehr dazu.
VORGABE = {"modell": 3091, "baud": 19200, "rigctld": "127.0.0.1:4532", "starten": 1, "pegel": 0.5,
           "tx_verzug_ms": 0}
#: Notliste, falls rigctld fehlt; sonst kommen alle Modelle aus Hamlib selbst (hamlib_modelle)
MODELLE = {3091: "Xiegu X6200", 3087: "Xiegu X6100", 3088: "Xiegu G90", 1: "Hamlib Dummy (test)"}
DATEN_MODUS = "PKTUSB"
#: Hörbetrieb: der Transceiver demoduliert selbst (Hamlib-Modus je Art), HAM Operator Toolbox reicht das Audio weiter
#: Transverter in Kehrlage: Seitenband am Gerät vertauscht
SEITE_TAUSCHEN = {"PKTUSB": "PKTLSB", "USB": "LSB", "LSB": "USB"}
HOER_MODI = {"USB": "USB", "LSB": "LSB", "AM": "AM", "FM": "FM"}
VORLAUF_S = 0.05                # ohne Zeitangabe der Soundkarte: Stille nach PTT, bevor das Signal beginnt
#: Aussendungen mit Zeitraster öffnen den Transceiver so viel früher (CAT-Befehle, PTT, Soundkarte)
PTT_VORLAUF_S = 1.0
#: Signal frühestens so lange nach der bestätigten PTT an der Buchse (X6200 sendet 50–100 ms danach, V30)
PTT_MINDEST_S = 0.3
#: nach dem Signal noch so lange Stille (zusätzlich zur Ausgabeverzögerung der Soundkarte), bevor die PTT fällt –
#: sonst schneidet sie das Ende ab, das noch in Soundkarte und Transceiver steckt (PSK31 verlor die letzten Zeichen)
NACHLAUF_S = 0.3
#: Während des Sendens den Sendezustand so oft über CAT abfragen. Der X6200 beendet eine per CAT getastete Sendung
#: nach etwa 10 s von selbst, wenn währenddessen kein CAT-Verkehr kommt (V30); die Abfrage hält ihn auf Sendung.
PTT_HALTEN_S = 0.5
#: ab diesem Betrag gilt eine Empfangsprobe als übersteuert (Vollaussteuerung 1,0)
UEBERSTEUERT = 0.98
#: Während des Empfangs die Frequenz des Transceivers so oft abfragen (Drehknopf am Gerät → App)
FOLGEN_S = 0.5

_verbinden = socket.create_connection      # in Tests ersetzbar


def _sd():
    """sounddevice erst bei Bedarf laden (in Tests ersetzbar)."""
    import sounddevice
    return sounddevice


# --- rigctld -------------------------------------------------------------------------------------------------------
class Rigctld:
    """Verbindung zu Hamlib rigctld (Textprotokoll, eine Anfrage nach der anderen)."""

    def __init__(self, adresse: str, timeout: float = 3.0):
        host, _, port = adresse.strip().rpartition(":")
        self.host, self.port = host or "127.0.0.1", int(port or 4532)
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()
        self._rest = b""
        #: absichtlich geschlossen: eine noch laufende Abfrage darf die Verbindung nicht wieder aufbauen
        self.gesperrt = False

    def verbinden(self) -> None:
        if self._sock is None:
            try:
                self._sock = _verbinden((self.host, self.port), timeout=self.timeout)
            except OSError as exc:
                raise GeraeteFehler(f"rigctld {self.host}:{self.port} not reachable ({exc})") from exc
            self._rest = b""

    def trennen(self) -> None:
        s, self._sock = self._sock, None
        if s:
            try:
                s.close()
            except OSError:
                pass

    def _zeile(self) -> str:
        while b"\n" not in self._rest:
            s = self._sock                          # ein anderer Faden kann gerade trennen
            if s is None:
                raise OSError("connection closed")
            daten = s.recv(4096)
            if not daten:
                raise OSError("rigctld closed the connection")
            self._rest += daten
        z, self._rest = self._rest.split(b"\n", 1)
        return z.decode("ascii", "replace").strip()

    def anfrage(self, befehl: str, zeilen: int = 1) -> list[str]:
        """Befehl senden; Antwort: `zeilen` Werte oder „RPRT n“ (n < 0: Fehler → GeraeteFehler)."""
        with self._lock:
            if self.gesperrt:
                raise GeraeteFehler("rigctld: connection closed")
            self.verbinden()
            try:
                s = self._sock
                if s is None:
                    raise OSError("connection closed")
                s.sendall((befehl + "\n").encode("ascii"))
                antwort = [self._zeile()]
                if antwort[0].startswith("RPRT"):
                    code = int(antwort[0].split()[1])
                    if code != 0:
                        raise GeraeteFehler(f"Transceiver refused “{befehl}” (Hamlib error {code})")
                    return []
                while len(antwort) < zeilen:
                    antwort.append(self._zeile())
                return antwort
            except OSError as exc:
                self.trennen()
                raise GeraeteFehler(f"rigctld: {exc}") from exc

    # bequeme Befehle
    def frequenz(self) -> float:
        return float(self.anfrage("f")[0])

    def setze_frequenz(self, hz: float) -> None:
        self.anfrage(f"F {int(round(hz))}")

    def modus(self) -> tuple[str, int]:
        m, b = self.anfrage("m", 2)
        return m, int(b)

    def setze_modus(self, modus: str, breite: int = 0) -> None:
        self.anfrage(f"M {modus} {breite}")

    def ptt(self, an: bool) -> None:
        self.anfrage(f"T {1 if an else 0}")

    def ptt_an(self) -> bool:
        return self.anfrage("t")[0].strip() == "1"

    def setze_leistung(self, anteil: float) -> None:
        self.anfrage(f"L RFPOWER {max(0.0, min(1.0, anteil)):.3f}")

    def s_meter_db(self) -> float:
        """Signalstärke relativ zu S9 in dB (Hamlib STRENGTH)."""
        return float(self.anfrage("l STRENGTH")[0])

    def messwert(self, name: str) -> float:
        """Beliebiger Messwert (Hamlib-Level, z. B. ALC, SWR)."""
        return float(self.anfrage(f"l {name}")[0])


def s_stufe(db_s9: float) -> str:
    """dB relativ zu S9 → S-Stufe („S5“, „S9+20“); 6 dB je Stufe."""
    if db_s9 > 0:
        return f"S9+{int(round(db_s9))}"
    return f"S{max(0, int(round(9 + db_s9 / 6.0)))}"


#: Homebrew-Ordner: eine aus Dock oder Finder gestartete App kennt den Shell-PATH nicht (wie bei ffmpeg)
SUCHORDNER = ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin")


OHNE_FENSTER = nativ.OHNE_FENSTER


def programm_pfad(name: str) -> str | None:
    """Hamlib-Programm (rigctld, rigctl): zuerst das mitgelieferte (Windows: _native/rigctld.exe), dann im PATH oder
    in den üblichen Homebrew-/MacPorts-Ordnern."""
    import os
    mit = nativ.programm(name)
    if mit.is_file():
        return str(mit)
    gefunden = shutil.which(name)
    if gefunden:
        return gefunden
    for ordner in SUCHORDNER:
        p = os.path.join(ordner, name)
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


_MODELL_CACHE: dict[int, str] | None = None


def modellliste_lesen(text: str) -> dict[int, str]:
    """Ausgabe von `rigctld -l` → {Nummer: "Hersteller Modell"}. Spalten sind durch mindestens zwei Leerzeichen
    getrennt: Nummer, Hersteller, Modell, Version, Status, Makro."""
    modelle: dict[int, str] = {}
    for zeile in text.splitlines():
        teile = re.split(r"\s{2,}", zeile.strip())
        if len(teile) >= 3 and teile[0].isdigit():
            hersteller, modell = teile[1].strip(), teile[2].strip()
            modelle[int(teile[0])] = modell if modell.lower().startswith(hersteller.lower()) else f"{hersteller} {modell}"
    return modelle


def hamlib_modelle() -> dict[int, str]:
    """Alle Transceiver, die das mitgelieferte Hamlib kennt (rigctld -l), nach Hersteller und Modell sortiert;
    ohne rigctld die kurze Notliste MODELLE."""
    global _MODELL_CACHE
    if _MODELL_CACHE is None:
        modelle: dict[int, str] = {}
        programm = programm_pfad("rigctld") or programm_pfad("rigctl")
        if programm:
            try:
                r = subprocess.run([programm, "-l"], capture_output=True, text=True, timeout=15,
                                   creationflags=OHNE_FENSTER, errors="replace")
                modelle = modellliste_lesen(r.stdout)
            except (OSError, subprocess.TimeoutExpired) as exc:
                log.warning("Hamlib model list not available: %s", exc)
        if len(modelle) < len(MODELLE):
            modelle = dict(MODELLE)
        _MODELL_CACHE = dict(sorted(modelle.items(), key=lambda kv: (kv[1].lower(), kv[0])))
    return _MODELL_CACHE


#: macOS-Namensteile von USB-Seriell-Wandlern (gelten zusätzlich zur USB-Kennung, die pyserial meldet)
USB_NAMEN = ("usbmodem", "usbserial", "SLAB", "wchusb")
#: macOS-Ports, die nie ein Transceiver sind
INTERN = ("Bluetooth-Incoming-Port", "debug-console")


def port_schluessel(port: str) -> list:
    """Natürliche Reihenfolge: COM9 vor COM10, usbmodem9 vor usbmodem11."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", port)]


def _ports() -> list[tuple[str, bool]]:
    """(Port, ist USB) für alle seriellen Ports: macOS /dev/cu.…, Linux /dev/ttyUSB…/ttyACM…, Windows COM…"""
    try:
        from serial.tools import list_ports
        infos = list_ports.comports()
    except Exception:  # noqa: BLE001 – ohne pyserial-Liste: keine Vorschläge, Port von Hand
        return []
    return [(p.device, p.vid is not None or any(k in p.device for k in USB_NAMEN))
            for p in infos if not any(k in p.device for k in INTERN)]


def usb_ports() -> list[str]:
    """Serielle USB-Ports (keine Bluetooth-Geräte wie Lautsprecher, keine internen)."""
    return sorted((p for p, usb in _ports() if usb), key=port_schluessel)


def alle_ports() -> list[str]:
    """Alle seriellen Ports zur Auswahl, USB-Ports zuerst (Bluetooth-Geräte wie Lautsprecher danach)."""
    return [p for p, _ in sorted(_ports(), key=lambda pu: (not pu[1], port_schluessel(pu[0])))]


def suchreihenfolge(ports: list[str]) -> list[str]:
    """Reihenfolge der Portsuche: höhere Ports zuerst – der zweite Port einer Doppel-Schnittstelle trägt beim X6200
    (CH342) das CAT; natürlich sortiert, also COM10 vor COM9."""
    return sorted(ports, key=port_schluessel, reverse=True)


def ist_usb(port: str) -> bool:
    return any(k in port for k in USB_NAMEN) or port in usb_ports()


def port_suchen(modell: int, baud: int, ports: list[str] | None = None, ausser: str = "") -> str | None:
    """Ersten USB-Port, an dem der Transceiver (Hamlib-Modell, Baudrate) auf die Frequenzabfrage antwortet – nur
    lesend über rigctl. Die zweiten Ports von Doppel-Schnittstellen (X6200: CH342, CAT auf dem zweiten) zuerst."""
    rigctl = programm_pfad("rigctl")
    if not rigctl:
        return None
    kandidaten = [p for p in (ports if ports is not None else usb_ports()) if p != ausser]
    for port in suchreihenfolge(kandidaten):
        try:
            r = subprocess.run([rigctl, "-m", str(modell), "-r", port, "-s", str(baud), "f"], capture_output=True,
                               text=True, timeout=6, creationflags=OHNE_FENSTER)
        except subprocess.TimeoutExpired:
            continue
        if r.returncode == 0 and r.stdout.strip().split("\n")[0].strip().isdigit():
            return port
    return None


def _meldungen_lesen(proz: subprocess.Popen, meldungen: collections.deque) -> None:
    """Fehlerausgabe von rigctld laufend abholen: sonst füllt sich die Pipe (unter Windows wenige KB), und rigctld
    bleibt mitten im Betrieb stehen. Jede Meldung einmal ins Protokoll, Wiederholungen nicht."""
    gesehen: set[str] = set()
    try:
        for roh in proz.stderr:
            zeile = roh.decode("utf-8", "replace").strip()
            if not zeile:
                continue
            meldungen.append(zeile)
            if zeile not in gesehen and len(gesehen) < 50:
                gesehen.add(zeile)
                log.info("rigctld: %s", zeile)
    except (OSError, ValueError, TypeError):
        pass


def rigctld_starten(modell: int, port: str, baud: int, adresse: str) -> subprocess.Popen:
    """rigctld im Hintergrund starten und warten, bis es Verbindungen annimmt."""
    programm = programm_pfad("rigctld")
    if not programm:
        raise GeraeteFehler("rigctld not found – install Hamlib (macOS: brew install hamlib, Linux: apt install "
                             "libhamlib-utils)")
    if not port:
        raise GeraeteFehler("No serial port set for the transceiver (Settings → Devices)")
    r = Rigctld(adresse)
    befehl = [programm, "-m", str(modell), "-r", port, "-s", str(baud), "-T", r.host, "-t", str(r.port)]
    log.info("Starting %s", " ".join(befehl))
    proz = subprocess.Popen(befehl, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=OHNE_FENSTER)
    meldungen: collections.deque[str] = collections.deque(maxlen=20)
    leser = threading.Thread(target=_meldungen_lesen, args=(proz, meldungen), name="rigctld-meldungen", daemon=True)
    leser.start()
    ende = time.monotonic() + 5.0
    while time.monotonic() < ende:
        if proz.poll() is not None:
            leser.join(1.0)
            fehler = list(meldungen)
            raise GeraeteFehler("rigctld ended: " + (fehler[-1] if fehler else f"exit code {proz.returncode}"))
        try:
            with _verbinden((r.host, r.port), timeout=0.5):
                return proz
        except OSError:
            time.sleep(0.1)
    proz.terminate()
    raise GeraeteFehler("rigctld did not start within 5 s")


# --- Audio → I/Q und zurück ----------------------------------------------------------------------------------------
class Analytisch:
    """Reelles USB-Audio → analytisches Signal (nur positive Frequenzen 0 … 4 kHz), stetig über Blöcke:
    um −2 kHz verschieben, komplex tiefpassen (±2,1 kHz), um +2 kHz zurück."""

    MITTE_HZ = 2_000.0

    def __init__(self, rate: float = RATE):
        self.rate = rate
        self.taps = signal.firwin(255, 2_100.0, fs=rate).astype(np.float64)
        self._zf = np.zeros(len(self.taps) - 1, np.complex128)
        self._n = 0

    def __call__(self, x: np.ndarray) -> np.ndarray:
        n = np.arange(self._n, self._n + len(x))
        self._n += len(x)
        dreh = np.exp(-2j * np.pi * self.MITTE_HZ / self.rate * n)
        y, self._zf = signal.lfilter(self.taps, 1.0, x * dreh, zi=self._zf)
        return (2.0 * y * np.conj(dreh)).astype(np.complex64)


def _teil(name: str, geraete: list[dict], richtung: str) -> int | None:
    """Index der Soundkarte, deren Name `name` enthält (Groß/klein egal) und die die Richtung kann."""
    if not name:
        return None
    kanaele = "max_input_channels" if richtung == "ein" else "max_output_channels"
    for i, d in enumerate(geraete):
        if name.lower() in d["name"].lower() and d[kanaele] > 0:
            return i
    raise GeraeteFehler(f"Sound device “{name}” not found ({'input' if richtung == 'ein' else 'output'})")


class CatTransceiver(RxQuelle, TxSenke):
    def __init__(self, kennung: str, ppm: float = 0.0, einstellung: dict | None = None):
        super().__init__(ppm)
        self.kennung = kennung
        self.name = kennung.split(":", 1)[1] if ":" in kennung else kennung
        self.e = {**VORGABE, **(einstellung or {})}
        self.rig = Rigctld(str(self.e["rigctld"]))
        try:
            self.transverter = transverter.lesen(self.e.get("transverter"))
        except ValueError as exc:
            raise GeraeteFehler(f"{self.name}: {exc} (Settings → Devices → double-click the transceiver)") from exc
        self.tv: transverter.Transverter | None = None     # gerade benutzter Transverter
        #: Umstimmen und Abfragen nie gleichzeitig: sonst gälte die neue ZF kurz als am Knopf gedrehte Frequenz
        self._abstimm_sperre = threading.Lock()
        self._proz: subprocess.Popen | None = None
        self._rx_strom = None
        self._tx_strom = None
        self._dial: float | None = None
        self._tx_halt = threading.Event()
        self._sendet = False
        self._ptt = False
        self.ptt_mindest_s = PTT_MINDEST_S
        self.vorlauf_s = PTT_VORLAUF_S          # Aussendungen öffnen das Gerät so viel früher (PTT-Umschaltung)
        self.ausrichtung_ms: float | None = None   # letzte Korrektur beim Ausrichten (Diagnose)
        self.port_korrigiert: str | None = None    # beim Öffnen selbst gefundener Port (App speichert ihn)
        #: Ereignisse der letzten Aussendung mit Unix-Zeit (PTT, Soundkarte, Signal an der Buchse) – zur Fehlersuche
        self.ereignisse: list[tuple[float, str]] = []
        #: Empfangspegel an der Soundkarte seit dem Start des Empfangs: Spitze (Vollaussteuerung 1,0) und Zahl der
        #: Proben an der Grenze (übersteuert – OFDM wie FreeDV leidet darunter, FSK/PSK kaum)
        self.rx_spitze = 0.0
        self.rx_uebersteuert = 0
        self.rx_proben = 0
        #: Rückruf (aus dem Abfragefaden), wenn am Gerät eine andere Frequenz eingestellt wurde: wahre Frequenz in Hz
        self.bei_frequenz: Callable[[float], None] | None = None
        #: Gerät steht außerhalb der Amateurbänder (am Knopf gedreht): Empfangsdaten werden nicht weitergegeben
        self.ausserhalb = False
        self._gesetzt_hz: float | None = None      # zuletzt von HAM Operator Toolbox eingestellte Gerätefrequenz
        self.rx_modus: tuple[str, int] = (DATEN_MODUS, 0)  # Hamlib-Modus und Filterbreite im Empfang
        self._dial_vorschlag: float | None = None  # Dial des Bandeintrags für die nächste Aussendung
        #: Messwerte aus der Abfrage (None = unbekannt): S-Meter (dB rel. S9) im Empfang, ALC und SWR beim Senden
        self.s_meter_db: float | None = None
        self.alc: float | None = None
        self.swr: float | None = None
        self._rx_halt = threading.Event()

    def _ereignis(self, text: str, t: float | None = None) -> None:
        self.ereignisse.append((time.time() if t is None else t, text))

    @property
    def faehigkeiten(self) -> Faehigkeiten:
        return Faehigkeiten(empfang=True, senden=True, f_min_hz=30e3, f_max_hz=470e6, raten=(float(RATE),),
                            hinweis="CAT via rigctld; audio via the transceiver's USB sound card (USB-D)")

    # --- Verbindung ----------------------------------------------------------------------------------------------
    def oeffnen(self) -> None:
        """Verbinden (rigctld ggf. selbst starten) und prüfen, dass der Transceiver antwortet. Antwortet er am
        eingestellten Port nicht, werden die anderen USB-Ports nur lesend abgefragt; ein gefundener Port wird genommen
        und in `port_korrigiert` gemeldet (die App speichert ihn). Nichts bleibt hängen: ein selbst gestartetes
        rigctld wird bei einem Fehler wieder beendet."""
        self.rig.gesperrt = False
        if self.rig._sock is not None:
            return
        try:
            self.rig.verbinden()
            selbst = False
        except GeraeteFehler:
            if not int(self.e.get("starten", 1)):
                raise
            self._rigctld_starten(str(self.e.get("port", "")))
            selbst = True
        try:
            self.rig.frequenz()                     # antwortet der Transceiver überhaupt?
            return
        except GeraeteFehler:
            if not selbst:
                self.rig.trennen()
                raise
        port_alt = str(self.e.get("port", ""))
        self._rigctld_beenden()
        neu = port_suchen(int(self.e["modell"]), int(self.e.get("baud", 19200)), ausser=port_alt)
        if neu is None:
            raise GeraeteFehler(f"The transceiver does not answer on {port_alt or '(no port)'} at "
                                f"{self.e.get('baud', 19200)} baud, and on no other USB port either – check cable, "
                                "baud rate and the transceiver's CI-V settings (Settings → Devices → double-click "
                                "the transceiver → “Find port”)")
        log.info("CAT: transceiver found on %s instead of %s", neu, port_alt)
        self.e["port"] = neu
        self.port_korrigiert = neu
        self._rigctld_starten(neu)
        try:
            self.rig.frequenz()
        except GeraeteFehler:
            self._rigctld_beenden()
            raise

    def _rigctld_starten(self, port: str) -> None:
        self._proz = rigctld_starten(int(self.e["modell"]), port, int(self.e.get("baud", 19200)),
                                     str(self.e["rigctld"]))
        try:
            self.rig.verbinden()
        except GeraeteFehler:
            self._rigctld_beenden()
            raise

    def _rigctld_beenden(self) -> None:
        self.rig.trennen()
        if self._proz is not None:
            self._proz.terminate()
            try:
                self._proz.wait(3)
            except subprocess.TimeoutExpired:
                self._proz.kill()
            self._proz = None

    def schliessen(self) -> None:
        try:
            self.stoppe_senden()
            self.stoppe_empfang()
        finally:
            self.rig.gesperrt = True
            self._rigctld_beenden()

    def transverter_fuer(self, hz: float) -> transverter.Transverter | None:
        return next((t for t in self.transverter if t.deckt(hz)), None)

    @staticmethod
    def _kehrlage(t: transverter.Transverter | None) -> bool:
        return t is not None and t.kehrlage

    def _modus_setzen(self, modus: str, breite: int = 0) -> None:
        """Modus am Gerät; hinter einem Transverter in Kehrlage das andere Seitenband."""
        if self._kehrlage(self.tv):
            modus = SEITE_TAUSCHEN.get(modus, modus)
        self.rig.setze_modus(modus, breite)

    def _abstimmen(self, dial_hz: float) -> None:
        """Auf die wahre Frequenz abstimmen; mit passendem Transverter steht das Gerät auf der Zwischenfrequenz."""
        if sicherheit.amateurband(dial_hz) is None:
            raise GeraeteFehler(f"{dial_hz / 1e6:.6f} MHz is outside the amateur bands – not tuning the transceiver")
        t = self.transverter_fuer(dial_hz)
        geraet_hz = dial_hz if t is None else t.zf(dial_hz)
        if sicherheit.amateurband(geraet_hz) is None:
            raise GeraeteFehler(f"Transverter {t.name}: the radio would be set to {geraet_hz / 1e6:.6f} MHz, outside "
                                "the amateur bands")
        f = self.korrigiert(geraet_hz)
        seite_neu = self._kehrlage(self.tv) != self._kehrlage(t)
        with self._abstimm_sperre:
            self.rig.setze_frequenz(f)
            self.tv = t
            self._gesetzt_hz = float(f)
            self._dial = float(dial_hz)
            self.ausserhalb = False
            if seite_neu and self._rx_strom is not None:
                self._modus_setzen(*self.rx_modus)

    def _abfragen(self, halt: threading.Event) -> float | None:
        """Gerätefrequenz lesen und übernehmen; neue wahre Frequenz in Hz oder None (unverändert, Empfang beendet)."""
        with self._abstimm_sperre:
            f = self.rig.frequenz()
            if halt.is_set():                       # inzwischen beendet oder neu gestartet: Antwort verwerfen
                return None
            if self._gesetzt_hz is not None and abs(f - self._gesetzt_hz) < 1.0:
                return None
            self._gesetzt_hz = f
            wahr = f * (1.0 + self.ppm * 1e-6)
            if self.tv is not None:
                if self.tv.deckt_zf(wahr):
                    wahr = self.tv.hf(wahr)
                else:                               # aus dem ZF-Bereich herausgedreht: Gerät arbeitet direkt
                    gekehrt, self.tv = self._kehrlage(self.tv), None
                    if gekehrt:
                        self._modus_setzen(*self.rx_modus)
            self.ausserhalb = sicherheit.amateurband(wahr) is None
            if not self.ausserhalb:
                self._dial = wahr
            return wahr

    def _frequenz_folgen(self, halt: threading.Event) -> None:
        """Während des Empfangs: Frequenz am Gerät abfragen. Hat jemand am Knopf gedreht, die neue Frequenz übernehmen
        und melden; außerhalb der Amateurbänder werden keine Empfangsdaten weitergegeben (Bandregel). `halt` gehört zu
        genau diesem Empfang: nach einem Neustart endet der alte Faden, statt neben dem neuen weiterzulaufen."""
        while not halt.wait(FOLGEN_S):
            if self._sendet:
                continue
            try:
                wahr = self._abfragen(halt)
            except GeraeteFehler as exc:
                if halt.is_set():
                    return
                log.info("CAT: frequency query failed: %s", exc)
                continue
            try:
                self.s_meter_db = self.rig.s_meter_db()
            except GeraeteFehler:
                self.s_meter_db = None
            if halt.is_set():
                return
            if wahr is None:
                continue
            log.info("CAT: transceiver tuned to %.6f MHz%s", wahr / 1e6, " (outside the bands)" if self.ausserhalb else "")
            if self.bei_frequenz is not None:
                try:
                    self.bei_frequenz(wahr)
                except Exception:  # noqa: BLE001 – die Oberfläche darf die Abfrage nicht beenden
                    log.exception("CAT: frequency callback failed")

    # --- Empfang -------------------------------------------------------------------------------------------------
    def starte_empfang(self, mitte_hz: float, rate: float, beim_block: Callable[[IqBlock], None]) -> None:
        if rate and int(rate) != RATE:
            raise GeraeteFehler(f"CAT receive works at {RATE} S/s only")
        self.oeffnen()
        self.stoppe_empfang()
        self._abstimmen(mitte_hz)
        self._modus_setzen(*self.rx_modus)
        sd = _sd()
        geraet = _teil(str(self.e.get("ton_ein", "")), list(sd.query_devices()), "ein")
        wandler = self._rx_wandler()
        zeit = Zeitbezug(RATE)
        zaehler = {"i": 0}

        self.rx_spitze, self.rx_uebersteuert, self.rx_proben = 0.0, 0, 0

        def rueckruf(daten, frames, _zeit, status) -> None:
            x = np.asarray(daten[:, 0], np.float64)
            betrag = np.abs(x)
            self.rx_spitze = max(self.rx_spitze, float(betrag.max(initial=0.0)))
            self.rx_uebersteuert += int(np.count_nonzero(betrag >= UEBERSTEUERT))
            self.rx_proben += frames
            i = zaehler["i"]
            zaehler["i"] += frames
            zeit.melde(zaehler["i"], time.time())
            if self.ausserhalb:                       # Gerät außerhalb der Amateurbänder: nichts weitergeben
                return
            beim_block(IqBlock(wandler(x), i, float(RATE), self._dial or mitte_hz, zeit.utc(i),
                               luecke=bool(status and status.input_overflow)))

        strom = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", device=geraet, blocksize=RATE // 20,
                               callback=rueckruf)
        strom.start()
        self._rx_strom = strom
        self._rx_halt = threading.Event()
        threading.Thread(target=self._frequenz_folgen, args=(self._rx_halt,), name="cat-frequenz",
                         daemon=True).start()

    def _rx_wandler(self):
        """Umwandlung Empfangston → I/Q um die Dial-Frequenz."""
        return Analytisch(RATE)

    def stoppe_empfang(self) -> None:
        self._rx_halt.set()
        s, self._rx_strom = self._rx_strom, None
        if s is not None:
            s.stop()
            s.close()

    def setze_empfangsmodus(self, art: str | None, breite_hz: int = 0) -> None:
        """Empfangsmodus des Transceivers: None = Datenbetrieb (USB-D, HAM Operator Toolbox dekodiert), sonst Hörbetrieb USB, LSB,
        AM oder FM mit Filterbreite – dann demoduliert der Transceiver selbst. Gilt sofort, wenn der Empfang läuft."""
        neu = (DATEN_MODUS, 0) if art is None else (HOER_MODI[art.upper()], int(breite_hz))
        if neu == self.rx_modus:
            return
        self.rx_modus = neu
        if self._rx_strom is not None:
            self._modus_setzen(*neu)

    def setze_frequenz(self, mitte_hz: float) -> None:
        self._abstimmen(mitte_hz)

    @property
    def empfaengt(self) -> bool:
        return self._rx_strom is not None

    # --- Senden --------------------------------------------------------------------------------------------------
    def dial_vorschlagen(self, dial_hz: float) -> None:
        """Dial-Frequenz des Bandeintrags für die nächste Aussendung (Sendewege der App rufen das vor dem Senden)."""
        self._dial_vorschlag = float(dial_hz)

    def sende_dial(self, von_hz: float, bis_hz: float) -> float:
        """Dial-Frequenz für ein Signal von … bis: der Vorschlag (Bandeintrag) oder die aktuelle, wenn das Signal in
        ihren Audiobereich passt, sonst auf 100 Hz gerundet so, dass das Signal bei etwa 1,5 kHz Audio liegt."""
        if bis_hz - von_hz > MAX_BREITE_HZ:
            raise GeraeteFehler(f"Signal too wide for the transceiver's audio path ({(bis_hz - von_hz) / 1e3:.1f} kHz, "
                                f"at most {MAX_BREITE_HZ / 1e3:.1f} kHz)")
        for d in (self._dial_vorschlag, self._dial):
            if d is not None and d + AUDIO_VON_HZ <= von_hz and bis_hz <= d + AUDIO_BIS_HZ:
                return d
        return float(np.floor(((von_hz + bis_hz) / 2 - 1_500.0) / 100.0) * 100.0)

    def starte_senden(self, mitte_hz: float, rate: float, quelle: SendeQuelle,
                      beim_ende: Callable[[], None] | None = None,
                      belegt_hz: tuple[float, float] | None = None, kabeltest: bool = False) -> None:
        t0 = time.time()                 # Probe 0 der Quelle gehört zu diesem Zeitpunkt (wie bei allen Geräten)
        self.ereignisse = []
        self._ereignis("start (Probe 0 der Quelle)", t0)
        von, bis = belegt_hz or (mitte_hz - 1_500.0, mitte_hz + 1_500.0)
        sicherheit.pruefe(mitte_hz, von, bis, durchlass_hz=0.0, kabeltest=kabeltest)
        dial = self.sende_dial(von, bis)
        if sicherheit.amateurband(dial) != sicherheit.amateurband(von):
            raise GeraeteFehler("Transceiver dial would be outside the band of the signal")
        t = self.transverter_fuer(dial)
        leistung = self.e.get("leistung")
        if t is not None:
            if leistung is not None and t.leistung is None:   # sonst ginge die normale Leistung in den Transverter
                raise GeraeteFehler(f"Transverter {t.name}: enter its drive power (Settings → Devices → double-click "
                                    "the transceiver → Transverters), because the program sets the TX power")
            if not t.deckt(von) or not t.deckt(bis) or sicherheit.amateurband(t.zf(von)) is None \
                    or sicherheit.amateurband(t.zf(bis)) is None:
                raise GeraeteFehler(f"Transverter {t.name}: the signal would leave the range of the transverter")
            leistung = t.leistung
        self.oeffnen()
        self.stoppe_empfang()
        self.stoppe_senden()
        self._abstimmen(dial)
        self._ereignis("Frequenz gesetzt")
        self._modus_setzen(DATEN_MODUS)
        self._ereignis("Modus gesetzt")
        if leistung is not None:
            self.rig.setze_leistung(float(leistung))
        sd = _sd()
        geraet = _teil(str(self.e.get("ton_aus", "")), list(sd.query_devices()), "aus")
        pegel = float(self.e.get("pegel", 0.5))
        ablage = mitte_hz - dial                      # Signal liegt im Audio bei ablage + Basisband
        schritt = 2 * np.pi * ablage / RATE
        umtaster = None
        if int(rate) != RATE:
            from hamtoolbox.dsp.kanal import Umtaster
            umtaster = Umtaster(rate, RATE, durchlass_hz=MAX_BREITE_HZ)
        zustand = {"phase": 0.0, "vorlauf": 0, "ende": False, "puffer": np.zeros(0, np.complex64), "pos": 0,
                   "ausgerichtet": False}
        self.ausrichtung_ms = None
        fertig = threading.Event()
        self._tx_halt.clear()

        def holen(n: int) -> np.ndarray | None:
            p = zustand["puffer"]
            while len(p) < n and not zustand["ende"]:
                x = quelle(max(n, RATE // 50) if umtaster is None else int(np.ceil(n * rate / RATE)) + 64)
                if x is None:
                    zustand["ende"] = True
                    break
                x = np.asarray(x, np.complex64)
                p = np.concatenate([p, umtaster(x) if umtaster is not None else x])
            zustand["puffer"] = p[n:]
            zustand["pos"] += min(n, len(p))
            return p[:n]

        def ausrichten(zeit, frames: int) -> None:
            """Beim ersten Puffer: Quelle so verschieben, dass ihre Probe k um t0 + k/RATE an der Buchse liegt.
            Zu spät → führende Proben (Stille vor dem Signal) überspringen, zu früh → Stille voranstellen."""
            zustand["ausgerichtet"] = True
            dac = getattr(zeit, "outputBufferDacTime", None)
            jetzt = getattr(zeit, "currentTime", None)
            self._ereignis(f"erster Puffer (Ausgabeverzug {((dac or 0) - (jetzt or 0)) * 1e3:.0f} ms)")
            if not dac or not jetzt:                 # keine Zeitangabe (Ersatz-Soundkarte): feste kurze Stille
                zustand["vorlauf"] = int(VORLAUF_S * RATE)
                return
            soll = int(round((time.time() + (dac - jetzt) - t0) * RATE))     # diese Probe gehört an die Buchse
            self.ausrichtung_ms = soll / RATE * 1e3
            if soll < 0:
                zustand["vorlauf"] = -soll
            else:                                    # nur Stille verwerfen, nie Signal (PSK, RTTY: erste Zeichen)
                while soll > 0 and not zustand["ende"]:
                    x = holen(min(soll, RATE))
                    if not len(x):
                        break
                    laut = np.flatnonzero(np.abs(x) > 1e-6)
                    if len(laut):                    # Signal beginnt: Rest zurücklegen, ab hier so spät wie nötig
                        zustand["puffer"] = np.concatenate([x[laut[0]:], zustand["puffer"]])
                        zustand["pos"] -= len(x) - laut[0]
                        break
                    soll -= len(x)
            log.info("CAT: audio aligned to the planned time (source start %.0f ms ago)", self.ausrichtung_ms)

        def rueckruf(aus, frames, zeit, _status) -> None:
            aus[:] = 0
            if self._tx_halt.is_set() or fertig.is_set():
                raise _sd().CallbackStop
            if not zustand["ausgerichtet"]:
                ausrichten(zeit, frames)
            dac, jetzt = getattr(zeit, "outputBufferDacTime", None), getattr(zeit, "currentTime", None)
            if dac and jetzt:
                zustand["latenz"] = max(0.0, dac - jetzt)
            if "buchse0" not in zustand:                       # Ausgabezeit des ersten Puffers, danach im Probentakt
                zustand["buchse0"] = time.time() + zustand.get("latenz", 0.0)
                zustand["frames"] = 0
            buchse = zustand["buchse0"] + zustand["frames"] / RATE  # Unix-Zeit, zu der dieser Puffer herauskommt
            zustand["frames"] += frames
            if zustand.get("nachlauf") is not None:          # Signal ist zu Ende: Stille, bis alles draußen ist
                zustand["nachlauf"] -= frames
                if zustand["nachlauf"] <= 0:
                    fertig.set()
                    raise _sd().CallbackStop
                return
            start = 0
            if zustand["vorlauf"] > 0:
                start = min(frames, zustand["vorlauf"])
                zustand["vorlauf"] -= start
            if start < frames:
                x = holen(frames - start)
                if not zustand.get("ptt_geprueft") and zustand.get("latenz") is not None and len(x):
                    # Signal frühestens PTT_MINDEST_S nach der bestätigten PTT an der Buchse (Umschaltzeit des
                    # Transceivers); bei langsamer CAT-Einrichtung beginnt das Signal etwas später, aber vollständig
                    laut = np.flatnonzero(np.abs(x) > 1e-6)
                    if len(laut):
                        zustand["ptt_geprueft"] = True       # einmal, beim ersten Signal
                        frueh = zustand.get("ptt_t", 0.0) + self.ptt_mindest_s - (buchse + (start + laut[0]) / RATE)
                        if frueh > 0.005:
                            p0 = int(laut[0])
                            zustand["puffer"] = np.concatenate([x[p0:], zustand["puffer"]])
                            zustand["pos"] -= len(x) - p0
                            x = x[:p0]
                            zustand["vorlauf"] = max(0, int(frueh * RATE) - (frames - start - p0))
                            self._ereignis(f"Signal um {frueh * 1e3:.0f} ms verschoben (PTT-Vorlauf)")
                k = len(x)
                if k:
                    dreh = np.exp(1j * (zustand["phase"] + schritt * np.arange(k)))
                    zustand["phase"] = float((zustand["phase"] + schritt * k) % (2 * np.pi))
                    aus[start:start + k, 0] = np.clip(self._tx_ton(x * dreh) * pegel, -1.0, 1.0)
                    laut = np.flatnonzero(np.abs(aus[start:start + k, 0]) > 1e-6)
                    if len(laut):
                        if not zustand.get("signal_an"):
                            zustand["signal_an"] = True
                            self._ereignis("Signal beginnt an der Buchse", buchse + (start + laut[0]) / RATE)
                        zustand["signal_aus_t"] = buchse + (start + laut[-1]) / RATE
                if zustand["ende"] and not len(zustand["puffer"]) and k < frames - start:
                    zustand["nachlauf"] = int((zustand.get("latenz", 0.0) + NACHLAUF_S) * RATE)
                    if zustand.get("signal_aus_t"):
                        self._ereignis("Signal endet an der Buchse", zustand["signal_aus_t"])

        gemeldet = threading.Event()

        def nach_ende() -> None:
            """Ausgabe zu Ende (Quelle leer, Halt oder Fehler): PTT los, Ende genau einmal melden – wie die anderen
            Geräte auch nach einem Abbruch, damit wartende Aussendungen sofort weiterkommen."""
            self._ptt_aus()
            self._sendet = False
            if beim_ende is not None and not gemeldet.is_set():
                gemeldet.set()
                beim_ende()

        try:
            self._ereignis("PTT ein (Befehl)")
            self.rig.ptt(True)
            self._ereignis("PTT ein (bestätigt von rigctld)")
            zustand["ptt_t"] = time.time()
            self._ptt = True
            threading.Thread(target=self._ptt_halten, name="cat-ptt-halten", daemon=True).start()
            strom = sd.OutputStream(samplerate=RATE, channels=1, dtype="float32", device=geraet,
                                    blocksize=RATE // 50, callback=rueckruf, finished_callback=nach_ende)
            self._sendet = True
            self._ereignis("Soundkarte geöffnet")
            strom.start()
            self._ereignis("Soundkarte gestartet")
        except Exception:
            self._ptt_aus()
            self._sendet = False
            raise
        self._tx_strom = strom
        log.info("CAT: transmitting, dial %.6f MHz, audio %.0f … %.0f Hz", dial / 1e6, von - dial, bis - dial)

    def _tx_ton(self, x: np.ndarray) -> np.ndarray:
        """Sendesignal um die Dial-Frequenz → Ton für die Soundkarte."""
        return np.real(x)

    def _ptt_halten(self) -> None:
        """Solange die PTT gedrückt ist: Sendezustand abfragen (hält den Transceiver auf Sendung, meldet Abbrüche)."""
        gemeldet = False
        while self._ptt and not self._tx_halt.wait(PTT_HALTEN_S):
            if not self._ptt:
                break
            try:
                sendet = self.rig.ptt_an()
            except GeraeteFehler as exc:
                self._ereignis(f"Sendezustand nicht abfragbar: {exc}")
                continue
            for name in ("ALC", "SWR"):
                try:
                    setattr(self, name.lower(), self.rig.messwert(name))
                except GeraeteFehler:
                    setattr(self, name.lower(), None)
            if not sendet and self._ptt and not gemeldet:
                gemeldet = True
                self._ereignis("Transceiver hat die Sendung von sich aus beendet")
                log.warning("CAT: the transceiver stopped transmitting while PTT was on")

    def _ptt_aus(self) -> None:
        if self._ptt:
            self._ptt = False
            self._ereignis("PTT aus (Befehl)")
            try:
                self.rig.ptt(False)
                self._ereignis("PTT aus (bestätigt von rigctld)")
            except GeraeteFehler:
                log.exception("CAT: PTT could not be released")

    def stoppe_senden(self) -> None:
        self._tx_halt.set()
        s, self._tx_strom = self._tx_strom, None
        if s is not None:
            try:
                s.stop()
                s.close()
            except Exception:  # noqa: BLE001 – Soundkarte weg: PTT trotzdem lösen
                log.exception("CAT: stopping the sound output failed")
        self._ptt_aus()
        self._sendet = False

    @property
    def sendet(self) -> bool:
        return self._sendet
