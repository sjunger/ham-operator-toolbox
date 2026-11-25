"""JS8-Varicode: Rahmen packen und entpacken – Python-Übertragung von `varicode.cpp`, `jsc.cpp` und
`decodedtext.cpp` aus JS8Call (Jordan Sherer KN4CRD u. a., GPL-3.0), Stand a7ff1be.

Ein Rahmen sind 12 Zeichen aus `ALPHABET72` (72 Bit) plus 3 Bit Übertragungsart (`JS8_ERSTER`, `JS8_LETZTER`,
`JS8_DATEN`). Rahmenarten (oberste 3 Bit): Heartbeat/CQ (000), Compound (001), Compound gerichtet (010),
gerichtet (011), Daten (1xx: Huffman oder JSC-Wörterbuchkompression).

Verhalten bewusst wie im Original, auch Eigenheiten (QMap-Reihenfolge der Schlüssel, Länge 7 bei „@ALLCALL“ im
Wörterbuch, Abschneiden nicht kodierbarer Wortreste). Einzige Abweichung: `rahmen_bauen` bricht ab, wenn ein
Rest nicht kodierbar ist – das Original liefe dann endlos. Geprüft gegen das Original (tests/test_js8.py,
Referenzdaten aus werkzeuge/js8_referenz).
"""

from __future__ import annotations

import gzip
import json
import re
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-./?"        # Basis 41 (Prüfsummen)
ALPHABET72 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-+/?."
ALPHANUMERISCH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ /@"

# Übertragungsart (3 Bit neben dem Rahmen)
JS8_NORMAL, JS8_ERSTER, JS8_LETZTER, JS8_DATEN = 0, 1, 2, 4
# Submodus-Kennungen wie Varicode::SubmodeType
SUBMODUS_KENNUNG = {"Normal": 0, "Fast": 1, "Turbo": 2, "Slow": 4}
# Rahmenarten
RAHMEN_UNBEKANNT, RAHMEN_HB, RAHMEN_COMPOUND, RAHMEN_COMPOUND_GERICHTET, RAHMEN_GERICHTET = 255, 0, 1, 2, 3
RAHMEN_DATEN, RAHMEN_DATEN_KOMPRIMIERT = 4, 6

_A = re.ASCII
GRID_MUSTER = r"(?P<grid>[A-X]{2}[0-9]{2}(?:[A-X]{2}(?:[0-9]{2})?)*)+"
BASIS_RUF_MUSTER = (r"(?P<callsign>\b(?P<base>([0-9A-Z])?([0-9A-Z])([0-9])([A-Z])?([A-Z])?([A-Z])?)"
                    r"(?P<portable>[/][P])?\b)")
COMPOUND_RUF_MUSTER = (r"(?P<callsign>(?:[@]?|\b)(?P<extended>[A-Z0-9\/@][A-Z0-9\/]{0,2}[\/]?[A-Z0-9\/]{0,3}"
                       r"[\/]?[A-Z0-9\/]{0,3})\b)")
_PACK_RUF = re.compile(r"([0-9A-Z ])([0-9A-Z])([0-9])([A-Z ])([A-Z ])([A-Z ])", _A)

#: Befehle (QMap: Schlüssel sortiert; `_befehl_name` liefert wie QMap::key den ersten passenden Schlüssel)
BEFEHLE = {
    " HEARTBEAT": -1, " HB": -1, " CQ": -1, " SNR?": 0, "?": 0, " DIT DIT": 1, " HEARING?": 3, " GRID?": 4,
    ">": 5, " STATUS?": 6, " STATUS": 7, " HEARING": 8, " MSG": 9, " MSG TO:": 10, " QUERY": 11,
    " QUERY MSGS": 12, " QUERY MSGS?": 12, " QUERY CALL": 13, " GRID": 15, " INFO?": 16, " INFO": 17,
    " FB": 18, " HW CPY?": 19, " SK": 20, " RR": 21, " QSL?": 22, " QSL": 23, " CMD": 24, " SNR": 25,
    " NO": 26, " YES": 27, " 73": 28, " NACK": 2, " ACK": 14, " HEARTBEAT SNR": 29, " AGN?": 30, "  ": 31,
    " ": 31,
}
ERLAUBT = set(range(-1, 32))
AUTOANTWORT = {0, 2, 3, 4, 6, 9, 10, 11, 12, 13, 14, 16, 30}
GEPUFFERT = {5, 9, 10, 11, 12, 13, 15, 24}
SNR_BEFEHLE = {25, 29}
PRUEFSUMME = {5: 16, 9: 16, 10: 16, 11: 16, 12: 16, 13: 16, 15: 0, 24: 16}

_RUF = r"(?P<callsign>[@]?[A-Z0-9/]+)"
_BEFEHL = (r"(?P<cmd>\s?(?:AGN[?]|QSL[?]|HW CPY[?]|MSG TO[:]|SNR[?]|INFO[?]|GRID[?]|STATUS[?]|QUERY MSGS[?]|"
           r"HEARING[?]|(?:(?:STATUS|HEARING|QUERY CALL|QUERY MSGS|QUERY|CMD|MSG|NACK|ACK|73|YES|NO|HEARTBEAT SNR|"
           r"SNR|QSL|RR|SK|FB|INFO|GRID|DIT DIT)(?=[ ]|$))|[?> ]))?")
_GRID_OPT = r"(?P<grid>\s?[A-R]{2}[0-9]{2})?"
_NUM_OPT = r"(?P<num>(?<=SNR)\s?[-+]?(?:3[01]|[0-2]?[0-9]))?"
GERICHTET_RE = re.compile("^" + _RUF + _BEFEHL + _NUM_OPT, _A)
HB_RE = re.compile(r"^\s*(?P<callsign>[@](?:ALLCALL|HB)\s+)?(?P<type>CQ CQ CQ|CQ DX|CQ QRP|CQ CONTEST|CQ FIELD|"
                   r"CQ FD|CQ CQ|CQ|HB|HEARTBEAT(?!\s+SNR))(?:\s(?P<grid>[A-R]{2}[0-9]{2}))?\b", _A)
COMPOUND_RE = re.compile(r"^\s*[`]" + _RUF + "(?P<extra>" + _GRID_OPT + _BEFEHL + _NUM_OPT + ")", _A)

HUFFMAN = {
    " ": "01", "E": "100", "T": "1101", "A": "0011", "O": "11111", "I": "11100", "N": "10111", "S": "10100",
    "H": "00011", "R": "00000", "D": "111011", "L": "110011", "C": "110001", "U": "101101", "M": "101011",
    "W": "001011", "F": "001001", "G": "000101", "Y": "000011", "P": "1111011", "B": "1111001", ".": "1110100",
    "V": "1100101", "K": "1100100", "-": "1100001", "+": "1100000", "?": "1011001", "!": "1011000",
    '"': "1010101", "X": "1010100", "0": "0010101", "J": "0010100", "1": "0010001", "Q": "0010000",
    "2": "0001001", "Z": "0001000", "3": "0000101", "5": "0000100", "4": "11110101", "9": "11110100",
    "8": "11110001", "6": "11110000", "7": "11101011", "/": "11101010",
}
_HUFF_SORTIERT = sorted(HUFFMAN)                    # QMap-Reihenfolge (Entpacken)
_HUFF_SUCHE = sorted(HUFFMAN, reverse=True)         # Packen: länger zuerst, gleich lang absteigend (alle 1 Zeichen)

NBASISRUF = 37 * 36 * 10 * 27 * 27 * 27
NBASISGRID = 180 * 180
NNUTZERGRID = NBASISGRID + 10
NMAXGRID = (1 << 15) - 1

_GRUPPEN = ["<....>", "@ALLCALL", "@JS8NET", "@DX/NA", "@DX/SA", "@DX/EU", "@DX/AS", "@DX/AF", "@DX/OC", "@DX/AN",
            "@REGION/1", "@REGION/2", "@REGION/3"] + [f"@GROUP/{i}" for i in range(10)] + [
    "@COMMAND", "@CONTROL", "@NET", "@NTS"] + [f"@RESERVE/{i}" for i in range(5)] + [
    "@APRSIS", "@RAGCHEW", "@JS8", "@EMCOMM", "@ARES", "@MARS", "@AMRRON", "@RACES", "@RAYNET", "@RADAR",
    "@SKYWARN", "@CQ", "@HB", "@QSO", "@QSOPARTY", "@CONTEST", "@FIELDDAY", "@SOTA", "@IOTA", "@POTA", "@QRP",
    "@QRO"]
BASISRUFE = {name: NBASISRUF + i + 1 for i, name in enumerate(_GRUPPEN)}
_BASISRUF_WERT = {v: k for k, v in BASISRUFE.items()}
GESPERRTE_GRUPPEN = {"@APRSIS", "@JS8NET"}

CQS = {0: "CQ CQ CQ", 1: "CQ DX", 2: "CQ QRP", 3: "CQ CONTEST", 4: "CQ FIELD", 5: "CQ FD", 6: "CQ CQ", 7: "CQ"}
HBS = {i: "HB" for i in range(8)}

_M64 = (1 << 64) - 1


# ---------------------------------------------------------------------------------------------- Hilfsfunktionen
def _befehl_name(wert: int) -> str:
    """QMap::key(wert): erster Schlüssel (sortiert) mit diesem Wert, sonst ""."""
    for k in sorted(BEFEHLE):
        if BEFEHLE[k] == wert:
            return k
    return ""


def _schluessel(tabelle: dict[int, str], text: str, vorgabe: int = 0) -> int:
    for k in sorted(tabelle):
        if tabelle[k] == text:
            return k
    return vorgabe


def bits_aus_int(wert: int, anzahl: int = 0) -> list[int]:
    bits = []
    while wert:
        bits.insert(0, wert & 1)
        wert >>= 1
    if anzahl and len(bits) < anzahl:
        bits = [0] * (anzahl - len(bits)) + bits
    return bits


def int_aus_bits(bits) -> int:
    v = 0
    for b in bits:
        v = ((v << 1) + int(b)) & _M64
    return v


def _index(alphabet: str, zeichen: str) -> int:
    return alphabet.find(zeichen)


def pack16(wert: int) -> str:
    n = len(ALPHABET)
    a = wert // (n * n)
    b = (wert - a * n * n) // n
    return ALPHABET[a] + ALPHABET[b] + ALPHABET[wert % n]


def unpack16(text: str) -> int:
    n = len(ALPHABET)
    a, b, c = (_index(ALPHABET, text[i]) for i in range(3))
    wert = n * n * a + n * b + c
    return 0 if wert > 0xFFFF else wert & 0xFFFF


def pack32(wert: int) -> str:
    return pack16((wert >> 16) & 0xFFFF) + pack16(wert & 0xFFFF)


def unpack32(text: str) -> int:
    return (unpack16(text[:3]) << 16) | unpack16(text[-3:])


def pack72(wert: int, rest: int) -> str:
    rest_hoch = ((wert & 0xF) << 2) | (rest >> 6)
    rest_tief = rest & 0x3F
    wert >>= 4
    z = [""] * 12
    z[11] = ALPHABET72[rest_tief]
    z[10] = ALPHABET72[rest_hoch]
    for i in range(10):
        z[9 - i] = ALPHABET72[wert & 0x3F]
        wert >>= 6
    return "".join(z)


def unpack72(text: str) -> tuple[int, int]:
    wert = 0
    for i in range(10):
        wert |= (_index(ALPHABET72, text[i]) & _M64) << (58 - 6 * i)
    wert &= _M64
    hoch = _index(ALPHABET72, text[10]) & 0xFF
    wert |= hoch >> 2
    tief = _index(ALPHABET72, text[11]) & 0xFF
    return wert, (((hoch & 3) << 6) | tief) & 0xFF


def _crc(daten: bytes, breite: int, poly: int, init: int, refin: bool, xorout: int) -> int:
    top, maske, crc = 1 << (breite - 1), (1 << breite) - 1, init
    for byte in daten:
        if refin:
            byte = int(f"{byte:08b}"[::-1], 2)
        crc ^= byte << (breite - 8)
        for _ in range(8):
            crc = ((crc << 1) ^ poly) if crc & top else (crc << 1)
            crc &= maske
    if refin:
        crc = int(f"{crc:0{breite}b}"[::-1], 2)
    return crc ^ xorout


def pruefsumme16(text: str) -> str:
    """CRC-16/KERMIT über den Text (UTF-8), Basis 41 in drei Zeichen."""
    s = pack16(_crc(text.encode("utf-8"), 16, 0x1021, 0, True, 0))
    return s + " " * (3 - len(s))


def pruefsumme16_gueltig(pruefsumme: str, text: str) -> bool:
    return pack16(_crc(text.encode("utf-8"), 16, 0x1021, 0, True, 0)) == pruefsumme


def pruefsumme32(text: str) -> str:
    s = pack32(_crc(text.encode("utf-8"), 32, 0x04C11DB7, 0xFFFFFFFF, False, 0xFFFFFFFF))
    return s + " " * (6 - len(s))


def pruefsumme32_gueltig(pruefsumme: str, text: str) -> bool:
    return pack32(_crc(text.encode("utf-8"), 32, 0x04C11DB7, 0xFFFFFFFF, False, 0xFFFFFFFF)) == pruefsumme


def snr_text(snr: int) -> str:
    if snr < -60 or snr > 60:
        return ""
    return f"+{snr:02d}" if snr >= 0 else f"{snr:03d}"


def mit_cq_beginn(text: str) -> bool:
    return any(text.startswith(cq) for cq in CQS.values())


def mit_hb_beginn(text: str) -> bool:
    return any(text.startswith(hb) for hb in HBS.values())


# ------------------------------------------------------------------------------------------ Rufzeichen, Locator
def ist_compound_gueltig(ruf: str) -> bool:
    if len(ruf) - ruf.count("/") > 9:
        return False
    i = ruf.find("/")
    if i != -1:
        return ruf[:i] not in BASISRUFE
    if ruf.startswith("@"):
        return True
    return len(ruf) > 2 and re.search(r"[0-9][A-Z]|[A-Z][0-9]", ruf, _A) is not None


def ist_rufzeichen(ruf: str) -> tuple[bool, bool]:
    """(gültig, compound) wie Varicode::isValidCallsign."""
    if ruf in BASISRUFE:
        return True, False
    m = re.search(BASIS_RUF_MUSTER, ruf, _A)
    if m and len(m.group(0)) == len(ruf):
        return len(ruf) > 2 and re.search(r"[0-9][A-Z]|[A-Z][0-9]", ruf, _A) is not None, False
    m = re.search("^" + COMPOUND_RUF_MUSTER, ruf, _A)
    if m and len(m.group(0)) == len(ruf):
        g = ist_compound_gueltig(m.group(0))
        return g, g
    return False, False


def ist_compound(ruf: str) -> bool:
    if ruf in BASISRUFE and not ruf.startswith("@"):
        return False
    m = re.search(BASIS_RUF_MUSTER, ruf, _A)
    if m and len(m.group(0)) == len(ruf):
        return False
    m = re.search("^" + COMPOUND_RUF_MUSTER, ruf, _A)
    if not m or len(m.group(0)) != len(ruf):
        return False
    return ist_compound_gueltig(m.group(0))


def rufzeichen_finden(text: str) -> list[str]:
    aus = []
    for m in re.finditer(COMPOUND_RUF_MUSTER, text, _A):
        ruf = m.group("callsign").strip()
        if not ist_rufzeichen(ruf)[0]:
            continue
        if re.search(GRID_MUSTER, ruf, _A):
            continue
        aus.append(ruf)
    return aus


def pack_alnum50(wert: str) -> int:
    w = re.sub(r"[^A-Z0-9 /@]", "", wert)
    if len(w) > 3 and w[3] != "/":
        w = w[:3] + " " + w[3:]
    if len(w) > 7 and w[7] != "/":
        w = w[:7] + " " + w[7:]
    w = w + " " * (11 - len(w))
    i = lambda k: _index(ALPHANUMERISCH, w[k])  # noqa: E731
    v = (38 * 38 * 38 * 2 * 38 * 38 * 38 * 2 * 38 * 38 * i(0) + 38 * 38 * 38 * 2 * 38 * 38 * 38 * 2 * 38 * i(1)
         + 38 * 38 * 38 * 2 * 38 * 38 * 38 * 2 * i(2) + 38 * 38 * 38 * 2 * 38 * 38 * 38 * int(w[3] == "/")
         + 38 * 38 * 38 * 2 * 38 * 38 * i(4) + 38 * 38 * 38 * 2 * 38 * i(5) + 38 * 38 * 38 * 2 * i(6)
         + 38 * 38 * 38 * int(w[7] == "/") + 38 * 38 * i(8) + 38 * i(9) + i(10))
    return v & _M64


def unpack_alnum50(v: int) -> str:
    w = [""] * 11
    for pos, basis in ((10, 38), (9, 38), (8, 38), (7, 2), (6, 38), (5, 38), (4, 38), (3, 2), (2, 38), (1, 38),
                       (0, 39)):
        t = v % basis
        v //= basis
        w[pos] = ("/" if t else " ") if basis == 2 else ALPHANUMERISCH[t]
    return "".join(w).replace(" ", "")


def pack_rufzeichen(wert: str) -> tuple[int, bool]:
    """Rufzeichen → 28 Bit, portabel (/P)."""
    ruf = wert.upper().strip()
    if ruf in BASISRUFE:
        return BASISRUFE[ruf], False
    portabel = False
    if ruf.endswith("/P"):
        ruf = ruf[:-2]
        portabel = True
    if ruf.startswith("3DA0"):
        ruf = "3D0" + ruf[4:]
    if ruf.startswith("3X") and len(ruf) > 2 and "A" <= ruf[2] <= "Z":
        ruf = "Q" + ruf[2:]
    n = len(ruf)
    if n < 2 or n > 6:
        return 0, portabel
    var = [ruf]
    if n == 2:
        var.append(" " + ruf + "   ")
    if n == 3:
        var += [" " + ruf + "  ", ruf + "   "]
    if n == 4:
        var += [" " + ruf + " ", ruf + "  "]
    if n == 5:
        var += [" " + ruf, ruf + " "]
    treffer = ""
    for v in var:
        m = _PACK_RUF.search(v)
        if m:
            treffer = m.group(0)
    if len(treffer) < 6:
        return 0, portabel
    a = ALPHANUMERISCH.find
    p = a(treffer[0])
    p = 36 * p + a(treffer[1])
    p = 10 * p + a(treffer[2])
    p = 27 * p + a(treffer[3]) - 10
    p = 27 * p + a(treffer[4]) - 10
    p = 27 * p + a(treffer[5]) - 10
    return p & 0xFFFFFFFF, portabel


def unpack_rufzeichen(wert: int, portabel: bool) -> str:
    if wert in _BASISRUF_WERT:
        return _BASISRUF_WERT[wert]
    w = [""] * 6
    for pos, basis, versatz in ((5, 27, 10), (4, 27, 10), (3, 27, 10), (2, 10, 0), (1, 36, 0)):
        w[pos] = ALPHANUMERISCH[wert % basis + versatz]
        wert //= basis
    w[0] = ALPHANUMERISCH[wert] if wert < len(ALPHANUMERISCH) else "?"
    ruf = "".join(w)
    if ruf.startswith("3D0"):
        ruf = "3DA0" + ruf[3:]
    if ruf.startswith("Q") and len(ruf) > 1 and "A" <= ruf[1] <= "Z":
        ruf = "3X" + ruf[1:]
    if portabel:
        ruf = ruf.strip() + "/P"
    return ruf.strip()


def grad_zu_grid(laenge: float, breite: float) -> str:
    if laenge < -180:
        laenge += 360
    if laenge > 180:
        laenge -= 360
    nlong = int(60.0 * (180.0 - laenge) / 5)
    n1, n2 = nlong // 240, (nlong - 240 * (nlong // 240)) // 24
    n3 = nlong - 240 * n1 - 24 * n2
    nlat = int(60.0 * (breite + 90) / 2.5)
    m1, m2 = nlat // 240, (nlat - 240 * (nlat // 240)) // 24
    m3 = nlat - 240 * m1 - 24 * m2
    return chr(65 + n1) + chr(65 + m1) + chr(48 + n2) + chr(48 + m2) + chr(97 + n3) + chr(97 + m3)


def grid_zu_grad(grid: str) -> tuple[float, float]:
    g = grid if len(grid) >= 6 else grid[:4] + "mm"
    g = g[:4].upper() + g[-2:].lower()
    nlong = 180 - 20 * (ord(g[0]) - 65)
    n20d = 2 * (ord(g[2]) - 48)
    xminlong = 5 * (ord(g[4]) - 97 + 0.5)
    nlat = -90 + 10 * (ord(g[1]) - 65) + ord(g[3]) - 48
    xminlat = 2.5 * (ord(g[5]) - 97 + 0.5)
    return nlong - n20d - xminlong / 60.0, nlat + xminlat / 60.0


def pack_grid(wert: str) -> int:
    g = wert.strip()
    if len(g) < 4:
        return NMAXGRID
    lon, lat = grid_zu_grad(g[:4])
    ilong, ilat = int(lon), int(lat + 90)
    return (((ilong + 180) // 2) * 180 + ilat) & 0xFFFF


def unpack_grid(wert: int) -> str:
    if wert > NBASISGRID:
        return ""
    breite = wert % 180 - 90
    laenge = wert // 180 * 2 - 180 + 2
    return grad_zu_grid(laenge, breite)[:4]


def _zahl(text: str) -> int | None:
    t = text.strip()
    if not re.fullmatch(r"[+-]?\d+", t, _A):
        return None
    return int(t)


def pack_zahl(text: str) -> tuple[int, bool]:
    if not text:
        return 0, False
    z = _zahl(text)
    ok = z is not None
    return max(-30, min(z if ok else 0, 31)) + 31, ok


def ist_snr_befehl(b: str) -> bool:
    return b in BEFEHLE and BEFEHLE[b] in SNR_BEFEHLE


def befehl_erlaubt(b: str) -> bool:
    return b in BEFEHLE and BEFEHLE[b] in ERLAUBT


def befehl_gepuffert(b: str) -> bool:
    return b in BEFEHLE and (" " in b or BEFEHLE[b] in GEPUFFERT)


def befehl_pruefsumme(b: str) -> int:
    if b not in BEFEHLE or BEFEHLE[b] not in PRUEFSUMME:
        return 0
    return PRUEFSUMME[BEFEHLE[b]]


def befehl_autoantwort(b: str) -> bool:
    return b in BEFEHLE and BEFEHLE[b] in AUTOANTWORT


def pack_befehl(befehl: int, zahl: int) -> int:
    name = _befehl_name(befehl)
    if ist_snr_befehl(name):
        return ((((1 << 1) | int(name == " HEARTBEAT SNR")) << 6) + (zahl & 0x3F)) & 0xFF
    return befehl & 0x7F


def unpack_befehl(wert: int) -> tuple[int, int]:
    if wert & 0x80:
        return (BEFEHLE[" HEARTBEAT SNR"] if wert & 0x40 else BEFEHLE[" SNR"]), wert & 0x3F
    return wert & 0x7F, 0


# -------------------------------------------------------------------------------------------------- Rahmenarten
def pack_compound_rahmen(ruf: str, art: int, zahl: int, bits3: int) -> str:
    if art in (RAHMEN_DATEN, RAHMEN_GERICHTET):
        return ""
    p_ruf = pack_alnum50(ruf)
    if p_ruf == 0:
        return ""
    p11 = ((zahl & (((1 << 11) - 1) << 5)) >> 5) & 0xFFFF
    p8 = (((zahl & 0x1F) << 3) | bits3) & 0xFF
    bits = bits_aus_int(art, 3) + bits_aus_int(p_ruf, 50) + bits_aus_int(p11, 11)
    return pack72(int_aus_bits(bits), p8)


def unpack_compound_rahmen(text: str) -> tuple[list[str], int, int, int] | None:
    """→ ([rufzeichen, ""], art, zahl, bits3) oder None."""
    if len(text) < 12 or " " in text:
        return None
    wert, p8 = unpack72(text)
    bits = bits_aus_int(wert, 64)
    art = int_aus_bits(bits[0:3])
    if art in (RAHMEN_DATEN, RAHMEN_GERICHTET):
        return None
    ruf = unpack_alnum50(int_aus_bits(bits[3:53]))
    p11 = int_aus_bits(bits[53:64])
    return [ruf, ""], art, ((p11 << 5) | (p8 >> 3)) & 0xFFFF, p8 & 7


def pack_hb(text: str, rufzeichen: str) -> tuple[str, int]:
    m = HB_RE.search(text)
    if not m:
        return "", 0
    extra = m.group("grid") or ""
    art = m.group("type")
    alt = art.startswith("CQ")
    if not rufzeichen:
        return "", 0
    p_extra = NMAXGRID
    if len(extra) == 4 and re.search(GRID_MUSTER, extra, _A):
        p_extra = pack_grid(extra)
    nummer = _schluessel(HBS, art, 0)
    if alt:
        p_extra |= 1 << 15
        nummer = _schluessel(CQS, art, 0)
    rahmen = pack_compound_rahmen(rufzeichen, RAHMEN_HB, p_extra, nummer)
    return (rahmen, len(m.group(0))) if rahmen else ("", 0)


def unpack_hb(text: str) -> tuple[list[str], int, bool, int] | None:
    r = unpack_compound_rahmen(text)
    if r is None or r[1] != RAHMEN_HB:
        return None
    teile, art, zahl, bits3 = r
    return teile + [unpack_grid(zahl & 0x7FFF)], art, bool(zahl & (1 << 15)), bits3


def pack_compound(text: str) -> tuple[str, int]:
    m = COMPOUND_RE.search(text)
    if not m:
        return "", 0
    ruf = m.group("callsign") or ""
    grid = m.group("grid") or ""
    befehl = m.group("cmd") or ""
    zahl = (m.group("num") or "").strip()
    if not ruf:
        return "", 0
    art, extra = RAHMEN_COMPOUND, NMAXGRID
    if befehl and befehl in BEFEHLE and befehl_erlaubt(befehl):
        inum, _ = pack_zahl(zahl)
        extra = NNUTZERGRID + pack_befehl(BEFEHLE[befehl], inum)
        art = RAHMEN_COMPOUND_GERICHTET
    elif grid:
        extra = pack_grid(grid)
    return pack_compound_rahmen(ruf, art, extra, 0), len(m.group(0))


def unpack_compound(text: str) -> tuple[list[str], int, int] | None:
    r = unpack_compound_rahmen(text)
    if r is None or r[1] not in (RAHMEN_COMPOUND, RAHMEN_COMPOUND_GERICHTET):
        return None
    teile, art, extra, bits3 = r
    if extra <= NBASISGRID:
        teile.append(" " + unpack_grid(extra))
    elif NNUTZERGRID <= extra < NMAXGRID:
        befehl, zahl = unpack_befehl((extra - NNUTZERGRID) & 0xFF)
        name = _befehl_name(befehl)
        teile.append(name)
        if ist_snr_befehl(name):
            teile.append(snr_text(zahl - 31))
    return teile, art, bits3


@dataclass
class Gerichtet:
    rahmen: str = ""
    n: int = 0
    an: str = ""
    an_compound: bool = False
    befehl: str = ""
    zahl: str = ""


def pack_gerichtet(text: str, eigenes: str) -> Gerichtet:
    m = GERICHTET_RE.search(text)
    if not m:
        return Gerichtet()
    von = "<....>" if ist_compound(eigenes) else eigenes
    an = m.group("callsign") or ""
    befehl = m.group("cmd") or ""
    zahl = m.group("num") or ""
    if not befehl:
        return Gerichtet()
    gueltig, an_compound = ist_rufzeichen(an)
    if an == eigenes or not gueltig:
        return Gerichtet()
    erg = Gerichtet(an=an, an_compound=an_compound)
    if an_compound:
        an = "<....>"
    if not befehl_erlaubt(befehl) and not befehl_erlaubt(befehl.strip()):
        return Gerichtet(an=erg.an, an_compound=erg.an_compound)
    inum, ok = pack_zahl(zahl.strip())
    if ok:
        erg.zahl = zahl
    p_von, port_von = pack_rufzeichen(von)
    p_an, port_an = pack_rufzeichen(an)
    if p_von == 0 or p_an == 0:
        return Gerichtet(an=erg.an, an_compound=erg.an_compound, zahl=erg.zahl)
    aus, p_befehl = "", 0
    if befehl in BEFEHLE:
        aus, p_befehl = befehl, BEFEHLE[befehl]
    if befehl.strip() in BEFEHLE:
        aus, p_befehl = befehl.strip(), BEFEHLE[befehl.strip()]
    extra = ((int(port_von) << 7) + (int(port_an) << 6) + inum) & 0xFF
    bits = (bits_aus_int(RAHMEN_GERICHTET, 3) + bits_aus_int(p_von, 28) + bits_aus_int(p_an, 28)
            + bits_aus_int(p_befehl % 32, 5))
    erg.rahmen = pack72(int_aus_bits(bits), extra)
    erg.befehl = aus
    erg.n = len(m.group(0))
    return erg


def unpack_gerichtet(text: str) -> list[str] | None:
    if len(text) < 12 or " " in text:
        return None
    wert, extra = unpack72(text)
    bits = bits_aus_int(wert, 64)
    if int_aus_bits(bits[0:3]) != RAHMEN_GERICHTET:
        return None
    p_von, p_an, p_befehl = int_aus_bits(bits[3:31]), int_aus_bits(bits[31:59]), int_aus_bits(bits[59:64])
    port_von, port_an = bool((extra >> 7) & 1), bool((extra >> 6) & 1)
    extra %= 64
    befehl = _befehl_name(p_befehl % 32)
    teile = [unpack_rufzeichen(p_von, port_von), unpack_rufzeichen(p_an, port_an), befehl]
    if extra != 0:
        teile.append(snr_text(extra - 31) if ist_snr_befehl(befehl) else str(extra - 31))
    return teile


# ------------------------------------------------------------------------------------------- Daten (Huffman, JSC)
def huffman_kodieren(text: str) -> list[tuple[int, list[int]]]:
    aus, i = [], 0
    while i < len(text):
        for k in _HUFF_SUCHE:
            if text.startswith(k, i):
                aus.append((len(k), [int(c) for c in HUFFMAN[k]]))
                i += len(k)
                break
        else:
            i += 1
    return aus


def huffman_dekodieren(bits: list[int]) -> str:
    text = []
    rest = "".join("1" if b else "0" for b in bits)
    while rest:
        gefunden = False
        for k in _HUFF_SORTIERT:
            if rest.startswith(HUFFMAN[k]):
                text.append(k)
                rest = rest[len(HUFFMAN[k]):]
                gefunden = True
        if not gefunden:
            break
    return "".join(text)



class _Jsc:
    """JSC-Wörterbuchkompression (jsc.cpp) mit den Tabellen aus data/js8_jsc.json.gz."""
    B, S = 4, 7
    C = 2 ** 4 - 7

    def __init__(self):
        pfad = Path(__file__).resolve().parents[2] / "data" / "js8_jsc.json.gz"
        with gzip.open(pfad, "rt", encoding="utf-8") as f:
            d = json.load(f)
        self.karte = d["map"]                     # [wort, länge]
        self.liste = d["list"]                    # [index, länge]
        self.praefix = d["prefix"]                # [zeichen, anzahl, start]
        self.groesse = len(self.karte)
        self.cache: dict[str, tuple[int, bool]] = {}

    def _suche(self, w: str) -> tuple[int, bool]:
        b = w.encode("latin-1", errors="replace").decode("latin-1")
        if not b:
            return 0, False
        for s, anzahl, start in self.praefix:
            if b[0] != s[0]:
                continue
            if anzahl == 1:
                return self.liste[start][0], True
            for i in range(start, start + anzahl):
                idx, laenge = self.liste[i]
                if _strncmp_gleich(b, self.karte[idx][0], laenge):
                    return idx, True
            return 0, False
        return 0, False

    def suche(self, w: str) -> tuple[int, bool]:
        if w in self.cache:
            return self.cache[w]
        r = self._suche(w)
        if r[1]:
            self.cache[w] = r
        return r

    def codewort(self, index: int, trenner: bool) -> list[int]:
        teile = [bits_aus_int(((index % self.S) << 1) + int(trenner), self.B + 1)]
        x = index // self.S
        while x > 0:
            x -= 1
            teile.insert(0, bits_aus_int((x % self.C) + self.S, self.B))
            x //= self.C
        return [b for t in teile for b in t]

    def komprimieren(self, text: str) -> list[tuple[list[int], int]]:
        aus = []
        woerter = text.split(" ")
        for i, w in enumerate(woerter):
            letztes = i == len(woerter) - 1
            leer = False
            if not w and not letztes:
                w, leer = " ", True
            while w:
                index, ok = self.suche(w)
                if not ok:
                    break
                w = w[self.karte[index][1]:]
                anhaengen = (not w) and not leer and not letztes
                aus.append((self.codewort(index, anhaengen), self.karte[index][1] + (1 if anhaengen else 0)))
        return aus

    def entpacken(self, bits: list[int]) -> str:
        s, c = self.S, self.C
        basis = [0, s]
        for k in range(2, 8):
            basis.append(basis[-1] + s * c ** (k - 1))
        werte, trenner = [], []
        i, n = 0, len(bits)
        while i < n:
            b = bits[i:i + 4]
            if len(b) != 4:
                break
            w = int_aus_bits(b)
            werte.append(w)
            i += 4
            if w < s:
                if n - i > 0 and bits[i]:
                    trenner.append(len(werte) - 1)
                i += 1
        aus, start = [], 0
        while start < len(werte):
            k = j = 0
            while start + k < len(werte) and werte[start + k] >= s:
                j = j * c + (werte[start + k] - s)
                k += 1
            if j >= self.groesse or start + k >= len(werte):
                break
            j = j * s + werte[start + k] + basis[k]
            if j >= self.groesse:
                break
            aus.append(self.karte[j][0])
            if trenner and trenner[0] == start + k:
                aus.append(" ")
                trenner.pop(0)
            start += k + 1
        return "".join(aus)


def _strncmp_gleich(a: str, b: str, n: int) -> bool:
    for k in range(n):
        ca = a[k] if k < len(a) else "\0"
        cb = b[k] if k < len(b) else "\0"
        if ca != cb:
            return False
        if ca == "\0":
            return True
    return True


_jsc: _Jsc | None = None
_jsc_lock = threading.Lock()


def jsc() -> _Jsc:
    global _jsc
    with _jsc_lock:
        if _jsc is None:
            _jsc = _Jsc()
        return _jsc


def _auffuellen(bits: list[int], groesse: int = 72) -> list[int]:
    pad = groesse - len(bits)
    return bits + [0 if i == 0 else 1 for i in range(pad)] if pad > 0 else bits


def _pack_huff(text: str, praefix: list[int]) -> tuple[str, int]:
    bits = list(praefix)
    if any(ch.upper() not in HUFFMAN for ch in text):
        return "", 0
    i = 0
    for n, cb in huffman_kodieren(text):
        if len(bits) + len(cb) < 72:
            bits += cb
            i += n
            continue
        break
    bits = _auffuellen(bits)
    return pack72(int_aus_bits(bits[:64]), int_aus_bits(bits[64:72])), i


def _pack_jsc(text: str, praefix: list[int]) -> tuple[str, int]:
    bits = list(praefix)
    i = 0
    for cb, n in jsc().komprimieren(text):
        if len(bits) + len(cb) < 72:
            bits += cb
            i += n
            continue
        break
    bits = _auffuellen(bits)
    return pack72(int_aus_bits(bits[:64]), int_aus_bits(bits[64:72])), i


def pack_daten(text: str) -> tuple[str, int]:
    """Datenrahmen für Normal (Präfix 10 Huffman / 11 JSC, das Bessere)."""
    hf, hn = _pack_huff(text, [1, 0])
    jf, jn = _pack_jsc(text, [1, 1])
    return (hf, hn) if hn > jn else (jf, jn)


def pack_schnelle_daten(text: str) -> tuple[str, int]:
    """Datenrahmen für Fast/Turbo/Slow (volle 72 Bit JSC, gekennzeichnet über JS8_DATEN)."""
    return _pack_jsc(text, [])


def _letzte_null(bits: list[int]) -> int:
    for k in range(len(bits) - 1, -1, -1):
        if bits[k] == 0:
            return k
    return -1


def _mitte(bits: list[int], pos: int, laenge: int) -> list[int]:
    """QVector::mid: negative Länge → bis zum Ende."""
    if laenge < 0 or pos + laenge > len(bits):
        return bits[pos:]
    return bits[pos:pos + laenge]


def unpack_daten(text: str) -> str:
    if len(text) < 12 or " " in text:
        return ""
    wert, rest = unpack72(text)
    bits = bits_aus_int(wert, 64) + bits_aus_int(rest, 8)
    if not bits[0]:
        return ""
    bits = bits[1:]
    komprimiert = bits[0]
    n = _letzte_null(bits)
    bits = _mitte(bits, 1, n - 1)
    return jsc().entpacken(bits) if komprimiert else huffman_dekodieren(bits)


def unpack_schnelle_daten(text: str) -> str:
    if len(text) < 12 or " " in text:
        return ""
    wert, rest = unpack72(text)
    bits = bits_aus_int(wert, 64) + bits_aus_int(rest, 8)
    n = _letzte_null(bits)
    return jsc().entpacken(_mitte(bits, 0, n))


# ------------------------------------------------------------------------------------------------- Rahmen bauen
@dataclass
class Rahmen:
    text: str                 # 12 Zeichen
    art: int                  # JS8_ERSTER | JS8_LETZTER | JS8_DATEN


@dataclass
class Aufbau:
    rahmen: list[Rahmen] = field(default_factory=list)
    an: str = ""
    befehl: str = ""
    zahl: str = ""


def rahmen_bauen(eigenes: str, eigener_grid: str, gewaehlt: str, text: str, identifizieren: bool = False,
                 nur_daten: bool = False, submodus: str = "Normal") -> Aufbau:
    """Text → Rahmen wie Varicode::buildMessageFrames (eine Zeile)."""
    sm = SUBMODUS_KENNUNG[submodus]
    eigen_compound = ist_compound(eigenes)
    erg = Aufbau()
    zeile = text
    rahmen: list[Rahmen] = []
    hat_gerichtet = False
    hat_daten = False
    if nur_daten:
        identifizieren = False
        hat_daten = True
    if zeile.startswith(eigenes + ":") or zeile.startswith(eigenes + " "):
        zeile = zeile[len(eigenes) + 1:].lstrip()
    if gewaehlt and not zeile.startswith(gewaehlt) and not zeile.startswith("`") and not nur_daten:
        basis = zeile.startswith("@ALLCALL") or mit_cq_beginn(zeile) or mit_hb_beginn(zeile)
        rufe = rufzeichen_finden(zeile)
        standard = bool(rufe) and zeile.startswith(rufe[0]) and len(rufe[0]) > 3
        if not (basis or standard):
            zeile = f"{gewaehlt}{'' if zeile.startswith(' ') else ' '}{zeile}"
    while zeile:
        vorher = zeile
        hb_rahmen, l = pack_hb(zeile, eigenes)
        cmp_rahmen, o = pack_compound(zeile)
        g = pack_gerichtet(zeile, eigenes)
        n = g.n
        if identifizieren and not rahmen and not gewaehlt and not g.an and l == 0 and o == 0 \
                and eigenes not in zeile:
            zeile = f"{eigenes}: {zeile}"
        if sm == 0:
            dat_rahmen, m = pack_daten(zeile)
            schnell = False
        else:
            dat_rahmen, m = pack_schnelle_daten(zeile)
            schnell = True
        if not hat_gerichtet and not hat_daten and l > 0:
            rahmen.append(Rahmen(hb_rahmen, JS8_NORMAL))
            zeile = zeile[l:]
        elif not hat_gerichtet and not hat_daten and o > 0:
            rahmen.append(Rahmen(cmp_rahmen, JS8_NORMAL))
            zeile = zeile[o:]
        elif not hat_gerichtet and not hat_daten and n > 0:
            hat_gerichtet = True
            if eigen_compound or g.an_compound:
                de, _ = pack_compound(f"`{eigenes} {eigener_grid}")
                if de:
                    rahmen.append(Rahmen(de, JS8_NORMAL))
                an, _ = pack_compound(f"`{g.an}{g.befehl}{g.zahl}")
                if an:
                    rahmen.append(Rahmen(an, JS8_NORMAL))
            else:
                rahmen.append(Rahmen(g.rahmen, JS8_NORMAL))
            zeile = zeile[n:]
            if befehl_gepuffert(g.befehl) and zeile:
                zeile = zeile.lstrip()
                groesse = befehl_pruefsumme(g.befehl)
                if groesse == 32:
                    zeile = zeile + " " + pruefsumme32(zeile)
                elif groesse == 16:
                    zeile = zeile + " " + pruefsumme16(zeile)
            erg.befehl, erg.an, erg.zahl = g.befehl, g.an, g.zahl
        elif m > 0:
            hat_daten = True
            rahmen.append(Rahmen(dat_rahmen, JS8_DATEN if schnell else JS8_NORMAL))
            zeile = zeile[m:]
        if zeile == vorher:
            break             # nicht kodierbarer Rest (Original: Endlosschleife)
    if rahmen:
        rahmen[0].art |= JS8_ERSTER
        rahmen[-1].art |= JS8_LETZTER
    erg.rahmen = rahmen
    return erg


# --------------------------------------------------------------------------------------------- Rahmen entpacken
@dataclass
class Entpackt:
    rahmen: str
    bits: int
    rahmenart: int = RAHMEN_UNBEKANNT
    heartbeat: bool = False
    alt: bool = False
    compound: str = ""
    gerichtet: list[str] = field(default_factory=list)
    extra: str = ""
    text: str = ""

    @property
    def ist_gerichtet(self) -> bool:
        return len(self.gerichtet) > 2

    @property
    def erster(self) -> bool:
        return bool(self.bits & JS8_ERSTER)

    @property
    def letzter(self) -> bool:
        return bool(self.bits & JS8_LETZTER)


def _compound_bauen(teile: list[str]) -> str:
    return "/".join(t for t in teile[:2] if t)


def entpacken(rahmen: str, bits: int) -> Entpackt:
    """Rahmen → Text wie DecodedText (Reihenfolge: schnelle Daten, Daten, HB, Compound, gerichtet)."""
    e = Entpackt(rahmen, bits, text=rahmen)
    m = rahmen.strip()
    if len(m) < 12 or " " in m:
        return e
    daten = bool(bits & JS8_DATEN)
    if daten:
        d = unpack_schnelle_daten(m)
        if d:
            e.text, e.rahmenart = d, RAHMEN_DATEN
            return e
    else:
        d = unpack_daten(m)
        if d:
            e.text, e.rahmenart = d, RAHMEN_DATEN
            return e
        hb = unpack_hb(m)
        if hb is not None and len(hb[0]) >= 2:
            teile, art, alt, bits3 = hb
            e.rahmenart, e.heartbeat, e.alt = art, True, alt
            e.extra = teile[2] if len(teile) > 2 else ""
            e.compound = _compound_bauen(teile)
            text = e.compound + ": "
            if alt:
                text += "@ALLCALL " + CQS.get(bits3, "")
            else:
                s = HBS.get(bits3, "")
                text += "@HB " + ("HEARTBEAT" if s == "HB" else s)
            e.text = text + " " + e.extra + " "
            return e
    cp = unpack_compound(m)
    if cp is not None and len(cp[0]) >= 2 and not daten:
        teile, art, _ = cp
        e.rahmenart = art
        e.extra = " ".join(teile[2:])
        e.compound = _compound_bauen(teile)
        if art == RAHMEN_COMPOUND:
            e.text = e.compound + ": "
        elif art == RAHMEN_COMPOUND_GERICHTET:
            e.text = e.compound + e.extra + " "
            e.gerichtet = ["<....>", e.compound] + teile[2:]
        return e
    if daten:
        return e
    g = unpack_gerichtet(m)
    if g:
        if len(g) in (3, 4):
            e.text = g[0] + ": " + g[1] + " ".join(g[2:]) + " "
        else:
            e.text = "".join(g)
        e.gerichtet, e.rahmenart = g, RAHMEN_GERICHTET
    return e


@lru_cache(maxsize=1)
def erweiterte_zeichen() -> str:
    return "".join(s[0] for s, n, _ in jsc().praefix if n == 1)
