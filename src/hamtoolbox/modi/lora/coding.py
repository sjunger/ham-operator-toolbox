"""LoRa-Kanalkodierung: Weißung, Hamming (CR 1–4), Verschachtelung, Gray, Kopf, CRC.

Matrizen aus [S24] (Sensors 2024, Gl. 6–12), Verschachtelung aus [R18] Bild 2; Unbelegtes in
``conventions.py``. Konvention der Codewörter: Bit k = Spalte k der Generatormatrix,
Datenbits in Bit 0–3 (bestätigt durch [R18] Bild 7).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from hamtoolbox.modi.lora import conventions as conv

# Generatormatrizen [S24] (6)–(9): Zeile d = Datenbit d (Bit d des Nibbles), Spalten = Codewortbits
GENERATOR = {
    1: ("10001", "01001", "00101", "00011"),
    2: ("100010", "010011", "001011", "000101"),
    3: ("1000101", "0100111", "0010110", "0001011"),
    4: ("10001011", "01001110", "00101101", "00010111"),
}
# Kopfprüfsumme [S24] (12): Zeile = Prüfbit 0…4, Spalten = 12 Kopfbits
HEADER_CHECK = ("100001001111", "010010111111", "001010100101", "000101111000", "111100000000")


def _gen_rows(cr: int) -> list[int]:
    """Je Datenbit die Maske der Codewortbits (Spalte k → Bit k)."""
    return [sum(1 << k for k, c in enumerate(row) if c == "1") for row in GENERATOR[cr]]


def hamming_encode(nibble: int, cr: int) -> int:
    word = 0
    for d, mask in enumerate(_gen_rows(cr)):
        if (nibble >> d) & 1:
            word ^= mask
    return word


_CODEBOOK = {cr: [hamming_encode(v, cr) for v in range(16)] for cr in GENERATOR}


def hamming_decode(word: int, cr: int) -> tuple[int, bool]:
    """(Nibble, korrigiert/plausibel). Nächstes Codewort; CR 1/2 erkennen nur, CR 3/4 korrigieren 1 Bit."""
    book = _CODEBOOK[cr]
    dists = [bin(word ^ c).count("1") for c in book]
    best = int(np.argmin(dists))
    ok = dists[best] == 0 or (cr >= 3 and dists[best] == 1)
    return (best if cr >= 3 else word & 0xF), ok


# --- Gray ------------------------------------------------------------------------------

def gray(v: int) -> int:
    return v ^ (v >> 1)


def gray_inverse(g: int) -> int:
    v = 0
    while g:
        v ^= g
        g >>= 1
    return v


# --- Weißung -----------------------------------------------------------------------

def whitening(length: int) -> bytes:
    reg = conv.WHITENING_SEED
    out = bytearray()
    for _ in range(length):
        out.append(reg)
        fb = 0
        for t in conv.WHITENING_TAPS:
            fb ^= (reg >> t) & 1
        reg = ((reg << 1) | fb) & 0xFF
    return bytes(out)


def whiten(data: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(data, whitening(len(data))))


# --- Verschachtelung -----------------------------------------------------------------

def interleave(codewords: list[int], rows: int, cw_bits: int) -> list[int]:
    """``rows`` Codewörter → ``cw_bits`` Chipwerte zu je ``rows`` Bit ([R18] Bild 2)."""
    chips = [0] * cw_bits
    for i, cw in enumerate(codewords):
        for j in range(cw_bits):
            if (cw >> j) & 1:
                chips[j] |= 1 << ((i - j) % rows)
    return chips


def deinterleave(chips: list[int], rows: int, cw_bits: int) -> list[int]:
    codewords = [0] * rows
    for i in range(rows):
        for j in range(cw_bits):
            if (chips[j] >> ((i - j) % rows)) & 1:
                codewords[i] |= 1 << j
    return codewords


# --- Kopf und CRC ---------------------------------------------------------------------

def _header_bits(length: int, cr: int, crc: bool) -> list[int]:
    nibbles = [(length >> 4) & 0xF, length & 0xF, ((cr & 0x7) << 1) | int(crc)]
    bits = []
    for n in nibbles:
        order = range(3, -1, -1) if conv.HEADER_BITS_MSB_FIRST else range(4)
        bits += [(n >> b) & 1 for b in order]
    return bits


def header_checksum(length: int, cr: int, crc: bool) -> int:
    h = _header_bits(length, cr, crc)
    value = 0
    for k, row in enumerate(HEADER_CHECK):
        bit = 0
        for c, x in zip(row, h):
            bit ^= int(c) & x
        value |= bit << (4 - k) if conv.HEADER_BITS_MSB_FIRST else bit << k
    return value


def header_nibbles(length: int, cr: int, crc: bool) -> list[int]:
    chk = header_checksum(length, cr, crc)
    return [(length >> 4) & 0xF, length & 0xF, ((cr & 0x7) << 1) | int(crc), (chk >> 4) & 0x1, chk & 0xF]


def payload_crc(data: bytes) -> int:
    """[S24]: CRC-16 0x1021, Startwert = erstes Byte (bei weniger als 2 Byte 0), über die übrigen Bytes."""
    if not data:
        return 0
    reg = 0
    for byte in data:
        for b in range(8):  # Polynomdivision ohne Multiplikation mit x¹⁶ (Rest direkt)
            top = (reg >> 15) & 1
            reg = ((reg << 1) | ((byte >> (7 - b)) & 1)) & 0xFFFF
            if top:
                reg ^= 0x1021
    return reg


@dataclass(frozen=True)
class Header:
    length: int
    cr: int
    crc: bool
    ok: bool


def parse_header(nibbles: list[int]) -> Header:
    length = (nibbles[0] << 4) | nibbles[1]
    cr = (nibbles[2] >> 1) & 0x7
    crc = bool(nibbles[2] & 1)
    chk = ((nibbles[3] & 1) << 4) | nibbles[4]
    ok = 1 <= cr <= 4 and chk == header_checksum(length, cr, crc)
    return Header(length, cr, crc, ok)
