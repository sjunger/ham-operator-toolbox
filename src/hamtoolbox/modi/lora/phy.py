"""LoRa-Rahmen ↔ Symbolfolge (ohne Präambel): Kopf, Nutzlast, CRC, Kodierung, Verschachtelung, Gray.

Aufbau nach [S24]/[R18] (docs/reference/lora_notizen.md):
- Kopf-Block (explizit): SF−2 Codewörter (5 Kopf-Nibbles + SF−7 Nutzlast-Nibbles), alle CR 4,
  reduzierte Rate → 8 Symbole
- danach Blöcke zu SF (bzw. SF−2 bei LDRO) Codewörtern mit CR → je 4+CR Symbole
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hamtoolbox.modi.lora import coding
from hamtoolbox.modi.lora import conventions as conv


@dataclass(frozen=True)
class LoraParams:
    sf: int
    bandwidth: float
    cr: int = 1  # 1…4 (= 4/5 … 4/8)
    crc: bool = True
    explicit: bool = True
    ldro: bool | None = None  # None = nach Symboldauer
    sync_word: int = 0x12
    preamble: int = 8

    @property
    def n(self) -> int:
        return 1 << self.sf

    @property
    def symbol_s(self) -> float:
        return self.n / self.bandwidth

    @property
    def low_data_rate(self) -> bool:
        return self.ldro if self.ldro is not None else self.symbol_s > conv.LDRO_SYMBOL_S


def _nibbles(data: bytes) -> list[int]:
    out = []
    for b in data:
        lo, hi = b & 0xF, b >> 4
        out += [lo, hi] if conv.PAYLOAD_LOW_NIBBLE_FIRST else [hi, lo]
    return out


def _bytes(nibbles: list[int]) -> bytes:
    out = bytearray()
    for i in range(0, len(nibbles) - 1, 2):
        a, b = nibbles[i], nibbles[i + 1]
        out.append((b << 4) | a if conv.PAYLOAD_LOW_NIBBLE_FIRST else (a << 4) | b)
    return bytes(out)


def _crc_bytes(crc: int) -> bytes:
    return bytes([crc & 0xFF, crc >> 8]) if conv.CRC_LOW_BYTE_FIRST else bytes([crc >> 8, crc & 0xFF])


def _block_symbols(codewords: list[int], rows: int, cw_bits: int, reduced: bool) -> list[int]:
    chips = coding.interleave(codewords, rows, cw_bits)
    return [coding.gray_inverse(c) << 2 if reduced else coding.gray_inverse(c) for c in chips]


def encode(payload: bytes, p: LoraParams) -> list[int]:
    if len(payload) > 255:
        raise ValueError("LoRa-Nutzlast höchstens 255 Byte")
    data_nibbles = _nibbles(coding.whiten(payload))
    if p.crc:
        data_nibbles += _nibbles(_crc_bytes(coding.payload_crc(payload)))
    symbols: list[int] = []
    if p.explicit:
        rows = p.sf - 2
        first = coding.header_nibbles(len(payload), p.cr, p.crc) + data_nibbles[: rows - 5]
        data_nibbles = data_nibbles[rows - 5:]
        first += [0] * (rows - len(first))
        symbols += _block_symbols([coding.hamming_encode(x, 4) for x in first], rows, 8, True)
    rows = p.sf - 2 if p.low_data_rate else p.sf
    reduced = p.low_data_rate
    cw_bits = 4 + p.cr
    for i in range(0, len(data_nibbles), rows):
        block = data_nibbles[i:i + rows]
        block += [0] * (rows - len(block))  # Füllnibbles
        symbols += _block_symbols([coding.hamming_encode(x, p.cr) for x in block], rows, cw_bits, reduced)
    return symbols


@dataclass
class Decoded:
    payload: bytes
    header: coding.Header | None
    crc_ok: bool | None
    corrected: int = 0
    symbols_used: int = 0
    notes: list[str] = field(default_factory=list)


def _block_codewords(symbols: list[int], rows: int, cw_bits: int, reduced: bool, n: int) -> list[int]:
    chips = []
    for s in symbols:
        v = int(round(s / 4.0)) % (n >> 2) if reduced else s % n
        chips.append(coding.gray(v) & ((1 << rows) - 1))
    return coding.deinterleave(chips, rows, cw_bits)


def header_symbols_needed(p: LoraParams) -> int:
    return 8 if p.explicit else 0


def decode_header(symbols: list[int], p: LoraParams) -> tuple[coding.Header, list[int]]:
    rows = p.sf - 2
    cws = _block_codewords(symbols[:8], rows, 8, True, p.n)
    nibbles = [coding.hamming_decode(c, 4)[0] for c in cws]
    return coding.parse_header(nibbles[:5]), nibbles[5:]


def symbols_for(length: int, p: LoraParams) -> int:
    """Gesamtzahl Datensymbole (ohne Präambel) für eine Nutzlastlänge."""
    nibbles = 2 * length + (4 if p.crc else 0)
    total = 0
    if p.explicit:
        nibbles -= p.sf - 7
        total += 8
    rows = p.sf - 2 if p.low_data_rate else p.sf
    blocks = max(0, -(-nibbles // rows))
    return total + blocks * (4 + p.cr)


def decode(symbols: list[int], p: LoraParams, length: int | None = None) -> Decoded:
    """Symbolfolge → Rahmen. Explizit: Länge/CR/CRC aus dem Kopf; implizit: aus ``p`` und ``length``."""
    notes: list[str] = []
    header = None
    nibbles: list[int] = []
    pos = 0
    cr, crc = p.cr, p.crc
    if p.explicit:
        header, rest = decode_header(symbols, p)
        if not header.ok:
            return Decoded(b"", header, None, notes=["Kopfprüfsumme falsch"])
        nibbles += rest
        pos = 8
        length, cr, crc = header.length, header.cr, header.crc
    if length is None:
        raise ValueError("Implizite Kopfzeile braucht die Nutzlastlänge")
    q = LoraParams(p.sf, p.bandwidth, cr, crc, p.explicit, p.ldro, p.sync_word, p.preamble)
    rows = p.sf - 2 if q.low_data_rate else p.sf
    reduced = q.low_data_rate
    cw_bits = 4 + cr
    need = 2 * length + (4 if crc else 0)
    corrected = 0
    while len(nibbles) < need and pos + cw_bits <= len(symbols):
        for cw in _block_codewords(symbols[pos:pos + cw_bits], rows, cw_bits, reduced, p.n):
            nib, ok = coding.hamming_decode(cw, cr)
            if cw != coding.hamming_encode(nib, cr):
                corrected += 1
            nibbles.append(nib)
        pos += cw_bits
    if len(nibbles) < need:
        return Decoded(b"", header, None, corrected, pos, ["Rahmen unvollständig"])
    payload = coding.whiten(_bytes(nibbles[: 2 * length]))
    crc_ok = None
    if crc:
        got = _bytes(nibbles[2 * length: 2 * length + 4])
        crc_ok = got == _crc_bytes(coding.payload_crc(payload))
    return Decoded(payload, header, crc_ok, corrected, pos, notes)
