"""FreeDATA-Rahmen (Protokoll 0.18): Kodierung von Rufzeichen (6 Byte, 6 Bit je Zeichen + SSID), Locator (4 Byte),
Prüfsummen (CRC-24 OpenPGP für Zielrufzeichen, CRC-32 für Daten), S/N (1 Byte, ×10) und Flaggen; Aufbau und
Zerlegung der Rahmen nach den Vorlagen von FreeDATA `data_frame_factory.py` (GPL-3.0, DJ2LS, DB1UJ und
Mitwirkende), Feldreihenfolge und Längen unverändert.

Rahmen: 1 Byte Typ + Felder, aufgefüllt auf die Nutzlänge des Modems; die 2 Byte CRC16 hängt das Modem an. Die
Burst-Bestätigung (ARQ_BURST_ACK) hat kein Typbyte und läuft im Modus „signalling_ack“ (DATAC14).
"""

from __future__ import annotations

import random
from enum import IntEnum

from hamtoolbox.modi.freedata import modem
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE


class FT(IntEnum):
    ARQ_STOP = 10
    ARQ_STOP_ACK = 11
    ARQ_SESSION_OPEN = 12
    ARQ_SESSION_OPEN_ACK = 13
    ARQ_SESSION_INFO = 14
    ARQ_SESSION_INFO_ACK = 15
    ARQ_BURST_FRAME = 20
    ARQ_BURST_ACK = 21
    P2P_CONNECTION_CONNECT = 30
    P2P_CONNECTION_CONNECT_ACK = 31
    P2P_CONNECTION_HEARTBEAT = 32
    P2P_CONNECTION_HEARTBEAT_ACK = 33
    P2P_CONNECTION_PAYLOAD = 34
    P2P_CONNECTION_PAYLOAD_ACK = 35
    P2P_CONNECTION_DISCONNECT = 36
    P2P_CONNECTION_DISCONNECT_ACK = 37
    NORM_DATA = 100
    NORM_NACK = 101
    NORM_REPAIR = 102
    NORM_CMD = 103
    CQ = 200
    QRV = 201
    PING = 210
    PING_ACK = 211
    BEACON = 250
    IDENT = 254
    TEST_FRAME = 255


ARQ_PROTOCOL_VERSION = 1
SIG0 = 14
ACK = 3
ARQ_FLAGS = {"FINAL": 0, "ABORT": 1, "CHECKSUM": 2}
BEACON_FLAGS = {"AWAY_FROM_KEY": 0}


# --- Prüfsummen ----------------------------------------------------------------------------------
def _b(d) -> bytes:
    return d if isinstance(d, (bytes, bytearray)) else str(d).encode("utf-8")


def crc24(data) -> bytes:
    """CRC-24 OpenPGP (FreeDATA `get_crc_24`)."""
    crc = 0xB704CE
    for byte in _b(data):
        crc ^= byte << 16
        for _ in range(8):
            crc = ((crc << 1) ^ 0x864CFB) if crc & 0x800000 else (crc << 1)
            crc &= 0xFFFFFF
    return crc.to_bytes(3, "big")


def crc32(data) -> bytes:
    """CRC-32 Ethernet (FreeDATA `get_crc_32`, gleich zlib.crc32), big-endian."""
    import zlib
    return zlib.crc32(_b(data)).to_bytes(4, "big")


# --- Rufzeichen, Locator, S/N ------------------------------------------------------------------------
def voll(ruf: str) -> str:
    """Rufzeichen mit SSID wie in FreeDATA (DL1ABC → DL1ABC-0)."""
    r = ruf.strip().upper()
    return r if "-" in r else f"{r}-0"


def encode_call(call: str) -> bytes:
    """DB1UJ: 6 Bit je Zeichen (ab „0“), letztes Zeichen = SSID binär."""
    wort = 0
    call = call.upper()
    for ch in call:
        wort = (wort << 6) | ((ord(ch) - 48) & 0b111111)
    wort = (wort >> 6) << 6
    wort |= ord(call[-1]) & 0b111111
    return wort.to_bytes(6, "big")


def decode_call(b: bytes) -> str:
    wort = int.from_bytes(b, "big")
    ssid = chr(wort & 0b111111)
    call = ""
    while wort:
        call = chr((wort & 0b111111) + 48) + call
        wort >>= 6
    return call[:-1] + ssid


def ruf_zu_bytes(ruf: str) -> bytes:
    teile = voll(ruf).split("-")
    return encode_call(teile[0] + chr(int(teile[1] or 0)))


def bytes_zu_ruf(b: bytes) -> str:
    d = decode_call(b)
    return f"{d[:-1]}-{ord(d[-1])}"


def voller_locator(loc: str, zufall: random.Random | None = None) -> str:
    """Wie FreeDATA `generate_full_maidenhead`: fehlende Stellen zufällig ergänzen."""
    z = zufall or random
    g = (loc or "JJ00").strip().upper()[:6]
    if len(g) < 4:
        g = g[:2] + f"{z.randint(0, 9)}{z.randint(0, 9)}"
    if len(g) < 6:
        g += chr(65 + z.randint(0, 23)) + chr(65 + z.randint(0, 23))
    return g


def encode_grid(grid: str) -> bytes:
    """DB1UJ (FreeDATA `encode_grid`), Schiebeweiten unverändert übernommen."""
    g = grid.upper()
    wort = ((ord(g[0]) - 65) * 18 + (ord(g[1]) - 65)) & 0b111111111
    wort <<= 9
    wort |= int(g[2:4]) & 0b1111111
    wort <<= 7
    wort |= (ord(g[4]) - 65) & 0b11111
    wort <<= 5
    wort |= (ord(g[5]) - 65) & 0b11111
    return wort.to_bytes(4, "big")


def decode_grid(b: bytes) -> str:
    w = int.from_bytes(b, "big")
    grid = chr((w & 0b11111) + 65)
    w >>= 5
    grid = chr((w & 0b11111) + 65) + grid
    w >>= 7
    grid = f"{w & 0b1111111:02d}" + grid
    w >>= 9
    a, b2 = divmod(w & 0b111111111, 18)
    return chr(a + 65) + chr(b2 + 65) + grid


def snr_zu_byte(snr: float) -> bytes:
    return int(max(-127, min(127, snr * 10))).to_bytes(1, "big", signed=True)


def snr_aus_byte(b: bytes) -> float:
    return int.from_bytes(b, "big", signed=True) / 10


def flaggen(werte: dict[str, bool], tabelle: dict[str, int]) -> bytes:
    f = 0
    for name, an in werte.items():
        if an:
            f |= 1 << tabelle[name]
    return bytes([f])


# --- Vorlagen ----------------------------------------------------------------------------------------
VORLAGEN: dict[int, dict] = {
    FT.CQ: {"frame_length": SIG0, "origin": 6, "gridsquare": 4},
    FT.QRV: {"frame_length": SIG0, "origin": 6, "gridsquare": 4, "snr": 1},
    FT.BEACON: {"frame_length": SIG0, "origin": 6, "gridsquare": 4, "flag": 1},
    FT.PING: {"frame_length": SIG0, "destination_crc": 3, "origin_crc": 3, "origin": 6},
    FT.PING_ACK: {"frame_length": SIG0, "destination_crc": 3, "origin_crc": 3, "gridsquare": 4, "snr": 1},
    FT.ARQ_SESSION_OPEN: {"frame_length": SIG0, "destination_crc": 3, "origin": 6, "session_id": 1,
                          "maximum_bandwidth": 2, "protocol_version": 1},
    FT.ARQ_SESSION_OPEN_ACK: {"frame_length": SIG0, "session_id": 1, "origin": 6, "destination_crc": 3,
                              "version": 1, "snr": 1, "flag": 1},
    FT.ARQ_SESSION_INFO: {"frame_length": SIG0, "session_id": 1, "total_length": 4, "total_crc": 4, "snr": 1,
                          "flag": 1, "type": 1},
    FT.ARQ_SESSION_INFO_ACK: {"frame_length": SIG0, "session_id": 1, "offset": 4, "snr": 1, "speed_level": 1,
                              "frames_per_burst": 1, "flag": 1},
    FT.ARQ_STOP: {"frame_length": SIG0, "session_id": 1},
    FT.ARQ_STOP_ACK: {"frame_length": SIG0, "session_id": 1},
    FT.ARQ_BURST_FRAME: {"frame_length": None, "session_id": 1, "speed_level": 1, "offset": 4, "data": "dynamic"},
    FT.ARQ_BURST_ACK: {"frame_length": ACK, "session_id": 1, "speed_level": 1, "flag": 1},
}
_ZAHL = {"session_id", "speed_level", "frames_per_burst", "version", "offset", "total_length", "state", "type",
         "maximum_bandwidth", "protocol_version", "burst_info", "timestamp", "payload_size"}


def bauen(typ: FT, inhalt: dict, rahmenlaenge: int = SIG0) -> bytes:
    """FreeDATA `construct`: Typbyte (außer ARQ_BURST_ACK) und Felder in Vorlagenreihenfolge."""
    v = VORLAGEN[typ]
    laenge = v["frame_length"] if isinstance(v["frame_length"], int) else rahmenlaenge - 2
    r = bytearray(laenge)
    pos = 0
    if typ != FT.ARQ_BURST_ACK:
        r[0] = int(typ)
        pos = 1
    for k, n in v.items():
        if k == "frame_length":
            continue
        wert = inhalt[k]
        n = n if isinstance(n, int) else len(wert)
        if pos + n > laenge:
            raise OverflowError(f"Rahmen zu lang: {pos + n} von {laenge}")
        r[pos:pos + n] = wert
        pos += n
    return bytes(r)


def zerlegen(rahmen: bytes, mode: FREEDV_MODE | None = None) -> dict | None:
    """FreeDATA `deconstruct`; `rahmen` einschließlich CRC16 am Ende. None bei unbekanntem Typ."""
    if mode == FREEDV_MODE.signalling_ack and rahmen[0] != FT.P2P_CONNECTION_PAYLOAD_ACK:
        typ = int(FT.ARQ_BURST_ACK)
        rahmen = bytes([typ]) + rahmen
    else:
        typ = rahmen[0]
    if typ not in VORLAGEN:
        return None
    aus: dict = {"frame_type": FT(typ).name, "frame_type_int": typ}
    pos = 1
    for k, n in VORLAGEN[typ].items():
        if k == "frame_length":
            continue
        if n == "dynamic":
            d = rahmen[pos:-2]
            n = len(d)
        else:
            d = rahmen[pos:pos + n]
        if k in ("origin", "destination", "domain"):
            aus[k] = bytes_zu_ruf(d)
        elif k in ("origin_crc", "destination_crc", "total_crc", "checksum"):
            aus[k] = d.hex()
        elif k == "gridsquare":
            aus[k] = decode_grid(d)
        elif k in _ZAHL:
            aus[k] = int.from_bytes(d, "big")
        elif k == "snr":
            aus[k] = snr_aus_byte(d)
        elif k == "flag":
            f = d[0] if d else 0
            tab = ARQ_FLAGS if typ in (FT.ARQ_SESSION_OPEN_ACK, FT.ARQ_SESSION_INFO_ACK, FT.ARQ_BURST_ACK) else \
                BEACON_FLAGS if typ == FT.BEACON else {}
            aus[k] = {name: bool(f >> bit & 1) for name, bit in tab.items()}
        else:
            aus[k] = d
        pos += n
    return aus


class Fabrik:
    """Rahmen für die eigene Station (FreeDATA `DataFrameFactory`)."""

    def __init__(self, rufzeichen: str, locator: str):
        self.ruf = voll(rufzeichen)
        self.grid = voller_locator(locator)

    def ping(self, ziel: str) -> bytes:
        return bauen(FT.PING, {"destination_crc": crc24(voll(ziel)), "origin_crc": crc24(self.ruf),
                               "origin": ruf_zu_bytes(self.ruf)})

    def ping_ack(self, ziel: str, snr: float) -> bytes:
        return bauen(FT.PING_ACK, {"destination_crc": crc24(voll(ziel)), "origin_crc": crc24(self.ruf),
                                   "gridsquare": encode_grid(self.grid), "snr": snr_zu_byte(snr)})

    def cq(self) -> bytes:
        return bauen(FT.CQ, {"origin": ruf_zu_bytes(self.ruf), "gridsquare": encode_grid(self.grid)})

    def qrv(self, snr: float) -> bytes:
        return bauen(FT.QRV, {"origin": ruf_zu_bytes(self.ruf), "gridsquare": encode_grid(self.grid),
                              "snr": snr_zu_byte(snr)})

    def beacon(self, away_from_key: bool = False) -> bytes:
        return bauen(FT.BEACON, {"origin": ruf_zu_bytes(self.ruf), "gridsquare": encode_grid(self.grid),
                                 "flag": flaggen({"AWAY_FROM_KEY": away_from_key}, BEACON_FLAGS)})

    def arq_open(self, ziel: str, sid: int, max_bw: int) -> bytes:
        return bauen(FT.ARQ_SESSION_OPEN, {"destination_crc": crc24(voll(ziel)), "origin": ruf_zu_bytes(self.ruf),
                                           "session_id": bytes([sid]), "maximum_bandwidth": max_bw.to_bytes(2, "big"),
                                           "protocol_version": bytes([ARQ_PROTOCOL_VERSION])})

    def arq_open_ack(self, sid: int, ziel: str, abbruch: bool = False) -> bytes:
        # FreeDATA sendet hier fest S/N 1 (snr_to_bytes(1))
        return bauen(FT.ARQ_SESSION_OPEN_ACK, {"session_id": bytes([sid]), "origin": ruf_zu_bytes(self.ruf),
                                               "destination_crc": crc24(voll(ziel)),
                                               "version": bytes([ARQ_PROTOCOL_VERSION]), "snr": snr_zu_byte(1),
                                               "flag": flaggen({"ABORT": abbruch}, ARQ_FLAGS)})

    def arq_info(self, sid: int, laenge: int, crc: bytes, typ: int) -> bytes:
        return bauen(FT.ARQ_SESSION_INFO, {"session_id": bytes([sid]), "total_length": laenge.to_bytes(4, "big"),
                                           "total_crc": crc, "snr": snr_zu_byte(1), "flag": b"\x00",
                                           "type": bytes([typ])})

    def arq_info_ack(self, sid: int, offset: int, stufe: int, je_burst: int = 1, final: bool = False,
                     abbruch: bool = False) -> bytes:
        return bauen(FT.ARQ_SESSION_INFO_ACK, {"session_id": bytes([sid]), "offset": offset.to_bytes(4, "big"),
                                               "snr": snr_zu_byte(1), "speed_level": bytes([stufe]),
                                               "frames_per_burst": bytes([je_burst]),
                                               "flag": flaggen({"FINAL": final, "ABORT": abbruch}, ARQ_FLAGS)})

    @staticmethod
    def arq_burst(mode: FREEDV_MODE, sid: int, offset: int, daten: bytes, stufe: int) -> bytes:
        return bauen(FT.ARQ_BURST_FRAME, {"session_id": bytes([sid]), "speed_level": bytes([stufe]),
                                          "offset": offset.to_bytes(4, "big"), "data": daten},
                     modem.bytes_je_rahmen(mode))

    @staticmethod
    def arq_burst_ack(sid: int, stufe: int, final: bool = False, pruefsumme: bool = False,
                      abbruch: bool = False) -> bytes:
        return bauen(FT.ARQ_BURST_ACK, {"session_id": bytes([sid]), "speed_level": bytes([stufe]),
                                        "flag": flaggen({"FINAL": final, "CHECKSUM": pruefsumme, "ABORT": abbruch},
                                                        ARQ_FLAGS)})

    @staticmethod
    def arq_stop(sid: int) -> bytes:
        return bauen(FT.ARQ_STOP, {"session_id": bytes([sid])})

    @staticmethod
    def arq_stop_ack(sid: int) -> bytes:
        return bauen(FT.ARQ_STOP_ACK, {"session_id": bytes([sid])})


def nutzlast_burst(mode: FREEDV_MODE) -> int:
    """Datenbytes je ARQ_BURST_FRAME (FreeDATA `get_available_data_payload_for_mode`)."""
    return modem.bytes_je_rahmen(mode) - 2 - 1 - 1 - 1 - 4
