"""Empfangsmeldungen an PSK Reporter senden (übernommen aus dem Nachbarprojekt FTx-Decoder, GPLv3).

`PSK Reporter <https://pskreporter.info>`_ sammelt weltweit, wer wen wann auf
welcher Frequenz gehört hat, und macht daraus Ausbreitungskarten. Wer
mithört, kann seine Dekodierungen dorthin melden und trägt damit zum Bild
bei -- gerade ein Standort, von dem sonst niemand meldet, ist wertvoll.

Das Protokoll ist IPFIX (RFC 5101) über UDP, wie es WSJT-X verwendet: ein
Nachrichtenkopf, dann Datensätze. Zwei Schablonen legen deren Aufbau fest --
eine für die gehörten Stationen, eine für den Empfänger selbst. Die
Schablonen müssen von Zeit zu Zeit mitgeschickt werden, damit die Gegenseite
die Datensätze überhaupt deuten kann.

Zur Rücksicht auf den Dienst: Meldungen werden gesammelt und höchstens alle
zwei Minuten abgeschickt, dieselbe Station wird innerhalb von fünf Minuten
nicht doppelt gemeldet, und die Pakete bleiben unter der Grenze, ab der
UDP-Pakete unterwegs zerteilt würden.

**Nichts wird ohne ausdrückliche Freigabe gesendet.** Ein frisch angelegter
:class:`Reporter` schreibt nur mit; erst ``dry_run=False`` schickt Pakete
wirklich auf die Reise.
"""

from __future__ import annotations

import re
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Optional

#: Sammelstelle des Dienstes.
HOST = "report.pskreporter.info"
PORT = 4739
#: Getrennter Eingang zum Ausprobieren; Meldungen dorthin erscheinen nicht
#: in der Auswertung.
TEST_PORT = 14739

#: Herstellerkennung von PSK Reporter im IPFIX-Register.
PEN = 30351
SENDER_TEMPLATE = 0x50E3
RECEIVER_TEMPLATE = 0x50E2

#: UDP-Pakete bleiben darunter, damit sie unterwegs nicht zerteilt werden.
MAX_PAYLOAD = 1000 - 40 - 8

#: Kürzungsgrenzen der Textfelder, wie sie der Dienst erwartet.
LIMITS = {"callsign": 32, "locator": 16, "mode": 16,
          "program": 80, "antenna": 128, "rig": 128}

MIN_SEND_INTERVAL = 120.0
CACHE_TIMEOUT = 300.0


class ReportError(RuntimeError):
    """Die Meldung ließ sich nicht zusammenstellen oder nicht senden."""


#: Maidenhead-Locator, vier- oder sechsstellig.
LOCATOR_RE = re.compile(r"[A-R]{2}[0-9]{2}([A-X]{2})?\Z")


def check_locator(locator: str) -> str:
    """Prüft einen Locator, bevor er in die öffentliche Karte wandert.

    Ein Tippfehler hier bliebe unbemerkt und würde die Auswertung
    verfälschen -- Meldungen aus einem Planquadrat, in dem niemand sitzt,
    sind schlimmer als gar keine.
    """
    value = (locator or "").strip().upper()
    if not LOCATOR_RE.match(value):
        raise ReportError(
            "%r ist kein gültiger Locator; erwartet werden vier oder sechs "
            "Stellen nach dem Muster JO62 oder JO62QM" % (locator,))
    return value


@dataclass
class Receiver:
    """Wer meldet -- diese Angaben stehen später öffentlich in der Karte."""

    callsign: str
    locator: str
    program: str = "HAM Operator Toolbox"
    antenna: str = ""
    rig: str = ""


@dataclass
class Spot:
    """Eine gehörte Station."""

    callsign: str
    snr: int
    #: Sendefrequenz in Hz, also Trägerfrequenz plus Audiofrequenz.
    frequency_hz: int
    mode: str
    #: Zeitpunkt als Unix-Sekunde.
    when: float
    locator: str = ""


# --- Bausteine des IPFIX-Formats -------------------------------------------


def _string(value: str, limit: int) -> bytes:
    """Text mit vorangestellter Längenangabe, auf ``limit`` Bytes gekürzt."""
    raw = (value or "").encode("utf-8")[:limit]
    # Nicht mitten in einem Mehrbytezeichen abschneiden.
    while raw and (raw[-1] & 0xC0) == 0x80:
        raw = raw[:-1]
    return bytes([len(raw)]) + raw


def _pad(block: bytes) -> bytes:
    """Füllt auf ein Vielfaches von vier Bytes auf."""
    return block + b"\x00" * ((4 - len(block) % 4) % 4)


def _set(set_id: int, body: bytes) -> bytes:
    """Ein Datensatz mit Kopf; die Länge schließt die Auffüllung ein."""
    block = _pad(struct.pack(">HH", set_id, 0) + body)
    return block[:2] + struct.pack(">H", len(block)) + block[4:]


def _field(element: int, length: int, enterprise: Optional[int] = PEN) -> bytes:
    if enterprise is None:
        return struct.pack(">HH", element, length)
    return struct.pack(">HHI", element, length, enterprise)


VARIABLE = 0xFFFF


def templates() -> bytes:
    """Die beiden Schablonen, die den Aufbau der Datensätze festlegen."""
    sender = struct.pack(">HH", SENDER_TEMPLATE, 7) + b"".join([
        _field(0x8000 + 1, VARIABLE),    # senderCallsign
        _field(0x8000 + 5, 5),           # frequency, 40 Bit
        _field(0x8000 + 6, 1),           # sNR
        _field(0x8000 + 10, VARIABLE),   # mode
        _field(0x8000 + 3, VARIABLE),    # senderLocator
        _field(0x8000 + 11, 1),          # informationSource
        _field(150, 4, enterprise=None),  # dateTimeSeconds
    ])
    # Die Empfängerschablone ist eine Options-Schablone: das erste Feld ist
    # der Geltungsbereich, auf den sich die übrigen beziehen.
    receiver = struct.pack(">HHH", RECEIVER_TEMPLATE, 5, 1) + b"".join([
        _field(0x8000 + 2, VARIABLE),    # receiverCallsign, Geltungsbereich
        _field(0x8000 + 4, VARIABLE),    # receiverLocator
        _field(0x8000 + 8, VARIABLE),    # decodingSoftware
        _field(0x8000 + 9, VARIABLE),    # antennaInformation
        _field(0x8000 + 13, VARIABLE),   # rigInformation
    ])
    return _set(2, sender) + _set(3, receiver)


def receiver_set(receiver: Receiver) -> bytes:
    return _set(RECEIVER_TEMPLATE,
                _string(receiver.callsign, LIMITS["callsign"])
                + _string(receiver.locator, LIMITS["locator"])
                + _string(receiver.program, LIMITS["program"])
                + _string(receiver.antenna, LIMITS["antenna"])
                + _string(receiver.rig, LIMITS["rig"]))


def spot_record(spot: Spot) -> bytes:
    """Ein Datensatz je gehörter Station, in der Reihenfolge der Schablone."""
    frequency = int(round(spot.frequency_hz))
    if not 0 <= frequency < 1 << 40:
        raise ReportError("Frequenz %d passt nicht in 40 Bit" % frequency)
    snr = max(-128, min(127, int(round(spot.snr))))
    return (_string(spot.callsign, LIMITS["callsign"])
            + struct.pack(">BI", (frequency >> 32) & 0xFF, frequency & 0xFFFFFFFF)
            + struct.pack(">b", snr)
            + _string(spot.mode, LIMITS["mode"])
            + _string(spot.locator, LIMITS["locator"])
            + struct.pack(">B", 1)          # automatisch dekodiert
            + struct.pack(">I", int(spot.when)))


def _message(sets: bytes, sequence: int, observation: int,
             export_time: int) -> bytes:
    block = _pad(struct.pack(">HHIII", 10, 0, export_time, sequence, observation)
                 + sets)
    return block[:2] + struct.pack(">H", len(block)) + block[4:]


def build_packets(receiver: Receiver, spots, include_templates: bool = True,
                  sequence: int = 0, observation: int = 0,
                  export_time: Optional[int] = None,
                  max_payload: int = MAX_PAYLOAD) -> list:
    """Setzt die Meldungen zu sendefertigen Paketen zusammen.

    Passt nicht alles in ein Paket, wird auf mehrere verteilt. Die Schablonen
    stehen nur im ersten -- die Gegenseite merkt sie sich.
    """
    export_time = int(time.time()) if export_time is None else int(export_time)
    base = (templates() if include_templates else b"") + receiver_set(receiver)

    if not spots:
        return [_message(base, sequence, observation, export_time)]

    packets, records, prefix = [], [], base
    for spot in spots:
        record = spot_record(spot)
        candidate = _message(prefix + _set(SENDER_TEMPLATE,
                                           b"".join(records + [record])),
                             sequence, observation, export_time)
        if records and len(candidate) > max_payload:
            packets.append(_message(prefix + _set(SENDER_TEMPLATE, b"".join(records)),
                                    sequence, observation, export_time))
            sequence += len(records)
            records, prefix = [], receiver_set(receiver)
        records.append(record)
    packets.append(_message(prefix + _set(SENDER_TEMPLATE, b"".join(records)),
                            sequence, observation, export_time))
    return packets


# --- Betrieb ----------------------------------------------------------------


class Reporter:
    """Sammelt Dekodierungen und meldet sie in ruhigem Takt.

    ``dry_run`` ist die Voreinstellung und bedeutet: es wird alles
    zusammengestellt, aber nichts verschickt. Erst wer das ausschaltet,
    sendet tatsächlich -- und veröffentlicht damit Rufzeichen und Standort.

    ``enabled`` lässt sich im Betrieb umlegen. Es unterscheidet sich von
    ``dry_run``: dieses ist eine Einstellung beim Start und heißt "bauen,
    aber nicht senden", jenes ein Schalter für zwischendurch und heißt "gar
    nichts tun".
    """

    def __init__(self, receiver: Receiver, host: str = HOST, port: int = PORT,
                 dry_run: bool = True, min_interval: float = MIN_SEND_INTERVAL,
                 cache_timeout: float = CACHE_TIMEOUT,
                 enabled: bool = True):
        if not receiver.callsign:
            raise ReportError("Für eine Meldung braucht es ein Rufzeichen")
        receiver.locator = check_locator(receiver.locator)
        self.receiver = receiver
        self.host = host
        self.port = port
        self.dry_run = dry_run
        self.enabled = bool(enabled)
        self.min_interval = min_interval
        self.cache_timeout = cache_timeout

        self._pending: list = []
        self._recent: dict = {}
        self._sequence = 0
        self._observation = int(time.time()) & 0x7FFFFFFF
        # Die Uhr läuft ab der Erzeugung, nicht ab der Epoche: so wird die
        # erste Meldung gesammelt statt sofort einzeln verschickt. Das spart
        # dem Dienst Pakete und ergibt ein vollständigeres Bild je Meldung.
        self._last_sent = time.time()
        self._templates_due = True
        #: Zum Nachsehen: was zuletzt zusammengestellt wurde.
        self.sent_packets = 0
        self.sent_spots = 0

    def add(self, callsign: str, snr: int, frequency_hz: float, mode: str,
            when: float, locator: str = "") -> bool:
        """Nimmt eine Dekodierung auf. Doppelte werden stillschweigend verworfen.

        Gemerkt wird allein das Rufzeichen, nicht die Frequenz: eine Station,
        die dieselben fünf Minuten über mehrfach zu hören ist, sagt für die
        Ausbreitungskarte nichts Neues, kostet den Dienst aber jedes Mal ein
        Paket. Oberhalb von 49 MHz gilt das nicht -- dort ist jede einzelne
        Öffnung eine Meldung wert.
        """
        if not self.enabled or not callsign or callsign.startswith("<"):
            return False
        # Maßgeblich ist der Empfangszeitpunkt, nicht die Uhr: nur so gilt die
        # Merkzeit auch dann richtig, wenn ein Mitschnitt im Nachhinein
        # ausgewertet wird -- sonst fiele alles in denselben Augenblick.
        self._recent = {k: t for k, t in self._recent.items()
                        if abs(when - t) < self.cache_timeout}
        if frequency_hz <= 49_000_000 and callsign in self._recent:
            return False
        self._recent[callsign] = when
        self._pending.append(Spot(callsign=callsign, snr=snr,
                                  frequency_hz=int(round(frequency_hz)),
                                  mode=mode, when=when, locator=locator))
        return True

    @property
    def pending(self) -> int:
        return len(self._pending)

    def due(self, now: Optional[float] = None) -> bool:
        if not self.enabled:
            return False
        now = time.time() if now is None else now
        return bool(self._pending) and (now - self._last_sent) >= self.min_interval

    def set_enabled(self, on: bool) -> None:
        """Schaltet das Melden um.

        Beim Abschalten wird auch verworfen, was schon gesammelt, aber noch
        nicht abgeschickt wurde. Es später doch noch hinauszuschicken wäre
        das Gegenteil dessen, was jemand mit dem Abschalten bezweckt.
        """
        self.enabled = bool(on)
        if not self.enabled:
            self._pending.clear()

    def flush(self, force: bool = False) -> int:
        """Verschickt, was angefallen ist. Zurück kommt die Zahl der Meldungen."""
        if not self.enabled or not self._pending:
            return 0
        if not force and not self.due():
            return 0
        spots = self._pending
        packets = build_packets(self.receiver, spots,
                                include_templates=self._templates_due,
                                sequence=self._sequence,
                                observation=self._observation)
        if not self.dry_run:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                for packet in packets:
                    sock.sendto(packet, (self.host, self.port))
        self._pending = []
        self._sequence += len(spots)
        self._last_sent = time.time()
        self._templates_due = False
        self.sent_packets += len(packets)
        self.sent_spots += len(spots)
        return len(spots)
