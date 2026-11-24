"""KG-STV-Protokoll (JJ0OBZ, Systemcode 0): Rahmen, Kopf, Prüfsumme, Verwürfelung, Faltungscode.

Grundlage: readme.txt des Originalprogramms (KG-STV 1.0.1) in der Übersetzung und Nachprüfung des Projekts
multiplatform-KGSTV (G0ORX u. a.); eigene Umsetzung.

Aussendung: Vorspann 256 Bit „01…“ (einmal), danach je Rahmen: Sync-Folge (63 Bit, nicht verwürfelt) +
Kopf (54 Bit → Faltungscode → 108 Bit → verwürfelt) + Daten (Bits + CRC-16 → bei c = 1 Faltungscode →
verwürfelt). Kopf, Sync und Vorspann immer MSK; die Daten MSK oder 4-FSK (Feld m). Ende: dreimal Rahmen
„Ende“ ohne Daten.

- Kopf: sys 4 | com 4 | c 1 | m 1 | x 6 | y 6 | sc 4 | size 12 (Datenbits) | CRC 16, höchstwertiges Bit zuerst.
- CRC-16/AUG-CCITT (Polynom 0x1021, Start 0x1D0F, ohne Spiegelung und Schluss-XOR), bitweise.
- Verwürfelung: 127-Bit-M-Folge, für Kopf und Daten jeweils ab Stelle 0.
- Faltungscode K = 7, Rate 1/2, Polynome 171/133 (oktal), Ausgabe je Eingangsbit (G133, G171), ohne Nachlauf.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SYNC = np.array([int(c) for c in "000011100001001000110110010110101110111100110001010100111111010"], np.uint8)
VERWUERFELUNG = np.array([int(c) for c in (
    "1110110011000100100111001111100100000100011010101001101101001010"
    "000101100001100101111111010110111011110001110100010101110000001")], np.uint8)
VORSPANN = np.array([i % 2 for i in range(256)], np.uint8)
KOPF_BITS = 54

TEXT, BILD, BSR_ANTWORT, ENDE, BSR_ANFRAGE, ABBRUCH, RUFZEICHEN = range(7)
OHNE_DATEN = (ENDE, BSR_ANFRAGE, ABBRUCH)


def crc16(bits: np.ndarray) -> int:
    reg = 0x1D0F
    for b in bits:
        oben = ((reg >> 15) & 1) ^ int(b)
        reg = (reg << 1) & 0xFFFF
        if oben:
            reg ^= 0x1021
    return reg


def verwuerfeln(bits: np.ndarray) -> np.ndarray:
    w = np.resize(VERWUERFELUNG, len(bits))
    return (np.asarray(bits, np.uint8) ^ w).astype(np.uint8)


def zahl_bits(wert: int, breite: int) -> np.ndarray:
    return np.array([(wert >> (breite - 1 - i)) & 1 for i in range(breite)], np.uint8)


def bits_zahl(bits) -> int:
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def bytes_bits(daten: bytes) -> np.ndarray:
    return np.unpackbits(np.frombuffer(daten, np.uint8)) if daten else np.zeros(0, np.uint8)


def bits_bytes(bits: np.ndarray) -> bytes:
    n = len(bits) // 8 * 8
    return np.packbits(np.asarray(bits[:n], np.uint8)).tobytes()


# --- Faltungscode K = 7 -------------------------------------------------------------------------------------
_G171, _G133 = 0o171, 0o133
_ZUSTAENDE = 64


def _paritaet(x: np.ndarray) -> np.ndarray:
    x = x ^ (x >> 4)
    x = x ^ (x >> 2)
    x = x ^ (x >> 1)
    return x & 1


# Register r = (Eingangsbit << 6) | Zustand; Zustand = die letzten 6 Bits, jüngstes Bit im höchstwertigen Platz
_REG = np.arange(128)
_AUS133 = _paritaet(_REG & _G133).astype(np.uint8)
_AUS171 = _paritaet(_REG & _G171).astype(np.uint8)


def falten(bits: np.ndarray) -> np.ndarray:
    zustand = 0
    aus = np.empty(2 * len(bits), np.uint8)
    for i, b in enumerate(bits):
        r = (int(b) << 6) | zustand
        aus[2 * i] = _AUS133[r]
        aus[2 * i + 1] = _AUS171[r]
        zustand = r >> 1
    return aus


def viterbi(weich: np.ndarray, n: int) -> tuple[np.ndarray, float]:
    """Weiche Werte (2n, positiv = Bit 1) → n Bits, Startzustand 0, Ende frei. Rückgabe (Bits, Metrik)."""
    w = np.asarray(weich, float).reshape(n, 2)
    zustaende = np.arange(_ZUSTAENDE)
    # Übergang: aus Zustand s mit Eingangsbit b → r = (b<<6)|s, neuer Zustand r >> 1
    vorg = np.empty((2, _ZUSTAENDE), int)        # Vorgängerzustand je (Bit, neuer Zustand)
    for b in (0, 1):
        for s in zustaende:
            vorg[b, ((b << 6) | s) >> 1] = s
    # neuer Zustand t entsteht aus Bit b = t >> 5 und Vorgänger s = ((t << 1) & 63) | x, x ∈ {0, 1}
    bit_von = zustaende >> 5
    v0 = ((zustaende << 1) & 63)
    v1 = v0 | 1
    r0 = (bit_von << 6) | v0
    r1 = (bit_von << 6) | v1
    s0 = (2.0 * _AUS133[r0] - 1, 2.0 * _AUS171[r0] - 1)
    s1 = (2.0 * _AUS133[r1] - 1, 2.0 * _AUS171[r1] - 1)
    pm = np.full(_ZUSTAENDE, -1e18)
    pm[0] = 0.0
    wahl = np.empty((n, _ZUSTAENDE), bool)
    for i in range(n):
        a, b = w[i]
        m0 = pm[v0] + s0[0] * a + s0[1] * b
        m1 = pm[v1] + s1[0] * a + s1[1] * b
        wahl[i] = m1 > m0
        pm = np.where(wahl[i], m1, m0)
    t = int(np.argmax(pm))
    bits = np.empty(n, np.uint8)
    for i in range(n - 1, -1, -1):
        bits[i] = t >> 5
        t = ((t << 1) & 63) | int(wahl[i, t])
    return bits, float(pm.max())


# --- Kopf -------------------------------------------------------------------------------------------------
@dataclass
class Kopf:
    com: int
    c: int = 0            # 1 = Daten mit Faltungscode
    m: int = 0            # 1 = Daten in 4-FSK
    x: int = 0
    y: int = 0
    sc: int = 10          # Index in die Skalenliste (Bildqualität)
    size: int = 0         # Datenbits (ohne CRC)
    sys: int = 0

    def bits(self) -> np.ndarray:
        b = np.concatenate([zahl_bits(self.sys, 4), zahl_bits(self.com, 4), [self.c, self.m],
                            zahl_bits(self.x, 6), zahl_bits(self.y, 6), zahl_bits(self.sc, 4),
                            zahl_bits(self.size, 12)]).astype(np.uint8)
        return np.concatenate([b, zahl_bits(crc16(b), 16)])

    @staticmethod
    def aus_bits(b: np.ndarray) -> tuple["Kopf", bool]:
        k = Kopf(com=bits_zahl(b[4:8]), c=int(b[8]), m=int(b[9]), x=bits_zahl(b[10:16]), y=bits_zahl(b[16:22]),
                 sc=bits_zahl(b[22:26]), size=bits_zahl(b[26:38]), sys=bits_zahl(b[0:4]))
        return k, crc16(b[:38]) == bits_zahl(b[38:54])

    @property
    def hat_daten(self) -> bool:
        return self.com not in OHNE_DATEN

    @property
    def kanalbits(self) -> int:
        """Länge des Datenteils auf dem Kanal (Bits)."""
        if not self.hat_daten:
            return 0
        n = self.size + 16
        return 2 * n if self.c else n


def kopf_kanal(k: Kopf) -> np.ndarray:
    return verwuerfeln(falten(k.bits()))


def kopf_lesen(weich108: np.ndarray) -> tuple[Kopf, bool, float]:
    """Weiche Werte des Kopfs (positiv = Bit 1, wie empfangen) → Kopf, CRC in Ordnung, Viterbi-Metrik."""
    w = np.asarray(weich108, float) * np.where(np.resize(VERWUERFELUNG, len(weich108)) == 1, -1.0, 1.0)
    bits, metrik = viterbi(w, KOPF_BITS)
    k, ok = Kopf.aus_bits(bits)
    return k, ok, metrik


def daten_kanal(daten: np.ndarray, faltung: bool) -> np.ndarray:
    b = np.concatenate([np.asarray(daten, np.uint8), zahl_bits(crc16(daten), 16)])
    return verwuerfeln(falten(b) if faltung else b)


def daten_lesen(weich: np.ndarray, k: Kopf) -> tuple[np.ndarray, bool]:
    w = np.asarray(weich, float) * np.where(np.resize(VERWUERFELUNG, len(weich)) == 1, -1.0, 1.0)
    n = k.size + 16
    bits = viterbi(w, n)[0] if k.c else (w > 0).astype(np.uint8)[:n]
    daten = bits[:k.size]
    return daten, crc16(daten) == bits_zahl(bits[k.size:n])
