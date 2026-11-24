"""DVB-S2 (ETSI EN 302 307-1) – Modulator für DATV (gegengeprüft mit SDRangel/leansdr): CCM, ein Transportstrom, QPSK/8PSK, Kurz-/Normalrahmen.

Kette je BBFRAME:
1. Modusanpassung: Sync-Byte jedes TS-Pakets wird durch die CRC-8 (Polynom 0xD5) des vorigen Pakets ersetzt;
   BBHEADER (MATYPE, UPL = 1504, DFL, SYNC = 0x47, SYNCD, CRC-8), Datenfeld bis Kbch.
2. BB-Verwürfelung: PRBS 1 + x^14 + x^15, Startwert 100101010000000, je Rahmen neu.
3. BCH (äußerer Code, t = 12/10/8), Produkt der Polynome aus Tabelle 6a/6b.
4. LDPC (innerer Code) über die Adresstabellen aus Anhang B/C (`data/dvbs2_ldpc.json.gz`, aus GNU Radio
   gr-dtv übernommen, GPL-3.0-or-later) mit anschließender Akkumulation der Paritätsbits.
5. Bitverschachtelung (nur 8PSK: spaltenweise schreiben, zeilenweise lesen; Rate 3/5 mit Spaltenfolge 210).
6. Abbildung QPSK/8PSK (Bild 9/10), PL-Rahmen: SOF + PLS-Code (π/2-BPSK, 90 Symbole), optional Piloten
   (36 Symbole nach je 16 Slots), PL-Verwürfelung mit Gold-Folge n = 0, RRC-Filter.
"""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import numpy as np

from hamtoolbox.modi.datv.dvbs import TS, Pulsformer, rrc

# Rahmengrößen: (Kbch, Nbch = Kldpc, t) je Coderate
NORMAL = {"1/4": (16008, 16200, 12), "1/3": (21408, 21600, 12), "2/5": (25728, 25920, 12),
          "1/2": (32208, 32400, 12), "3/5": (38688, 38880, 12), "2/3": (43040, 43200, 10),
          "3/4": (48408, 48600, 12), "4/5": (51648, 51840, 12), "5/6": (53840, 54000, 10),
          "8/9": (57472, 57600, 8), "9/10": (58192, 58320, 8)}
KURZ = {"1/4": (3072, 3240, 12), "1/3": (5232, 5400, 12), "2/5": (6312, 6480, 12), "1/2": (7032, 7200, 12),
        "3/5": (9552, 9720, 12), "2/3": (10632, 10800, 12), "3/4": (11712, 11880, 12),
        "4/5": (12432, 12600, 12), "5/6": (13152, 13320, 12), "8/9": (14232, 14400, 12)}
MODCOD = {("QPSK", r): i + 1 for i, r in enumerate(["1/4", "1/3", "2/5", "1/2", "3/5", "2/3", "3/4", "4/5", "5/6",
                                                     "8/9", "9/10"])}
MODCOD.update({("8PSK", r): 12 + i for i, r in enumerate(["3/5", "2/3", "3/4", "5/6", "8/9", "9/10"])})

# BCH-Polynome (Koeffizient i = x^i), Tabelle 6a (Normal, Grad 16) und 6b (Kurz, Grad 14)
_POLY_N = ["10110100000000001", "11001110100000001", "10111101111100001", "10101010010110101",
           "11110100111110001", "10101101111011111", "10100110111101011", "11100110110011101",
           "10000101011100001", "11100101101011101", "10110100010111001", "11000111010110001"]
_POLY_K = ["110101000000001", "100000101001001", "111000100110001", "100010011010101", "101010101101011",
           "100100011100011", "101001110011011", "100001001111001", "111100000110001", "100100100101101",
           "100010000001101", "111101111010011"]

SOF = [0, 1, 1, 0, 0, 0, 1, 1, 0, 1, 0, 0, 1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0, 0, 1, 0]
_PLS_G = [0x90AC2DDD, 0x55555555, 0x33333333, 0x0F0F0F0F, 0x00FF00FF, 0x0000FFFF, 0xFFFFFFFF]
_PLS_SCRAM = [0, 1, 1, 1, 0, 0, 0, 1, 1, 0, 0, 1, 1, 1, 0, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 1, 0, 0, 1,
              0, 1, 0, 1, 0, 0, 1, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0, 1, 1, 1, 1, 1, 1, 0, 1, 0]
_R = 1 / np.sqrt(2)
QPSK = np.array([1 + 1j, 1 - 1j, -1 + 1j, -1 - 1j]) * _R
PSK8 = np.exp(1j * np.pi / 4 * np.array([1, 0, 4, 5, 2, 7, 3, 6]))
BPSK = {0: {0: (1 + 1j) * _R, 1: (-1 - 1j) * _R}, 1: {0: (-1 + 1j) * _R, 1: (1 - 1j) * _R}}


def _crc8(daten: np.ndarray) -> int:
    """CRC-8, Polynom x^8+x^7+x^6+x^4+x^2+1 (0xD5), Startwert 0, MSB zuerst. C-Kern, sonst Python."""
    from hamtoolbox.modi.datv import nativ
    if nativ.verfuegbar():
        return nativ.crc8(np.asarray(daten, np.uint8))
    return _crc8_python(daten)


def _crc8_python(daten: np.ndarray) -> int:
    c = 0
    for b in daten:
        c ^= int(b)
        for _ in range(8):
            c = ((c << 1) ^ 0xD5) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


@lru_cache(maxsize=None)
def _prbs(n: int) -> np.ndarray:
    reg = [1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0]
    aus = np.zeros(n, np.uint8)
    for i in range(n):
        bit = reg[13] ^ reg[14]
        reg = [bit] + reg[:-1]
        aus[i] = bit
    return aus


def _poly_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (np.convolve(a, b) % 2).astype(np.uint8)


@lru_cache(maxsize=None)
def bch_generator(kurz: bool, t: int) -> np.ndarray:
    """Generatorpolynom als Koeffizienten [x^0 … x^grad]."""
    polys = _POLY_K if kurz else _POLY_N
    g = np.array([1], np.uint8)
    for p in polys[:t]:
        g = _poly_mul(g, np.array([int(c) for c in p], np.uint8))
    return g


def bch_kodieren(nachricht: np.ndarray, kurz: bool, t: int) -> np.ndarray:
    """Systematisch: Nachricht (Bits, höchster Grad zuerst) + Rest von m(x)·x^r mod g(x). C-Kern, sonst Python."""
    from hamtoolbox.modi.datv import nativ
    g = bch_generator(kurz, t)
    if nativ.verfuegbar() and len(g) - 1 <= 256:
        return np.concatenate([nachricht, nativ.bch_kodieren(nachricht, g[::-1])])
    return _bch_python(nachricht, g)


def _bch_python(nachricht: np.ndarray, g: np.ndarray) -> np.ndarray:
    r = len(g) - 1
    g_hoch = g[::-1].astype(bool)              # höchster Grad zuerst
    reg = np.zeros(r, bool)
    for b in nachricht.astype(bool):
        rueck = b ^ reg[0]
        reg[:-1] = reg[1:]
        reg[-1] = False
        if rueck:
            reg ^= g_hoch[1:]
    return np.concatenate([nachricht, reg.astype(np.uint8)])


@lru_cache(maxsize=None)
def _ldpc_tabellen() -> dict:
    roh = resources.files("hamtoolbox.data").joinpath("dvbs2_ldpc.json.gz").read_bytes()
    return json.loads(gzip.decompress(roh))["tabellen"]


@lru_cache(maxsize=None)
def _ldpc_adressen(rate: str, kurz: bool) -> tuple[np.ndarray, np.ndarray, int]:
    """(Infobit-Index, Paritätsadresse) für alle Einträge – für die vektorisierte Berechnung."""
    n = 16200 if kurz else 64800
    k = (KURZ if kurz else NORMAL)[rate][1]
    name = rate.replace("/", "_") + ("S" if kurz else "N")
    tabellen = _ldpc_tabellen()
    tab = tabellen.get(name + "_DVBS2") or tabellen[name]     # gr-dtv: eigene Tabelle, wo DVB-T2 abweicht
    q = (n - k) // 360
    bits, adr = [], []
    for gruppe, zeile in enumerate(tab):
        for x in zeile:
            m = gruppe * 360 + np.arange(360)
            bits.append(m)
            adr.append((x + (m % 360) * q) % (n - k))
    return np.concatenate(bits), np.concatenate(adr), n - k


def ldpc_kodieren(info: np.ndarray, rate: str, kurz: bool) -> np.ndarray:
    idx, adr, n_par = _ldpc_adressen(rate, kurz)
    p = np.bincount(adr[info[idx] == 1], minlength=n_par) % 2
    p = np.cumsum(p) % 2                         # p_j = p_j ⊕ p_{j−1}
    return np.concatenate([info, p.astype(np.uint8)])


def ldpc_pruefen(wort: np.ndarray, rate: str, kurz: bool) -> bool:
    """Paritätsprüfung H·c = 0 in der Akkumulatorform (zum Testen)."""
    idx, adr, n_par = _ldpc_adressen(rate, kurz)
    k = len(wort) - n_par
    info, p = wort[:k], wort[k:].astype(np.int64)
    s = np.bincount(adr[info[idx] == 1], minlength=n_par) % 2
    diff = (p ^ np.concatenate([[0], p[:-1]])) % 2
    return bool(np.all(s == diff))


@dataclass
class Dvbs2Parameter:
    symbolrate: float = 333_000.0
    modulation: str = "QPSK"
    coderate: str = "1/2"
    kurz: bool = True
    piloten: bool = True
    alpha: float = 0.35

    def __post_init__(self):
        if (self.modulation, self.coderate) not in MODCOD:
            raise ValueError(f"DVB-S2: {self.modulation} {self.coderate} nicht vorgesehen")
        if self.coderate not in (KURZ if self.kurz else NORMAL):
            raise ValueError(f"DVB-S2: Rate {self.coderate} gibt es nicht für Kurzrahmen")

    @property
    def bits_je_symbol(self) -> int:
        return 2 if self.modulation == "QPSK" else 3

    @property
    def kbch(self) -> int:
        return (KURZ if self.kurz else NORMAL)[self.coderate][0]

    @property
    def symbole_je_rahmen(self) -> int:
        n = 16200 if self.kurz else 64800
        nutz = n // self.bits_je_symbol
        slots = nutz // 90
        piloten = ((slots - 1) // 16) * 36 if self.piloten else 0
        return 90 + nutz + piloten

    @property
    def bandbreite(self) -> float:
        return self.symbolrate * (1 + self.alpha)

    @property
    def nutzrate(self) -> float:
        return (self.kbch - 80) * self.symbolrate / self.symbole_je_rahmen


def _pls(modcod: int, kurz: bool, piloten: bool) -> np.ndarray:
    code = (modcod << 2) | (int(kurz) << 1) | int(piloten)
    temp = 0
    for i, maske in enumerate((0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02)):
        if code & maske:
            temp ^= _PLS_G[i]
    aus = np.zeros(64, np.uint8)
    for m in range(32):
        aus[2 * m] = (temp >> (31 - m)) & 1
        aus[2 * m + 1] = aus[2 * m] ^ (code & 1)
    return aus ^ np.array(_PLS_SCRAM, np.uint8)


@lru_cache(maxsize=None)
def _gold(n: int = 0, laenge: int = 70_000) -> np.ndarray:
    """Komplexe PL-Verwürfelung: Rn(i) ∈ {0,1,2,3} (Drehung um Rn·90°)."""
    def paritaet(v: int, m: int) -> int:
        return bin(v & m).count("1") & 1
    x, y = 0x00001, 0x3FFFF
    for _ in range(n):
        xb = paritaet(x, 0x0081)
        x = (x >> 1) | (0x20000 if xb else 0)
    aus = np.zeros(laenge, np.uint8)
    for i in range(laenge):
        xa, xb, xc = paritaet(x, 0x8050), paritaet(x, 0x0081), x & 1
        x = (x >> 1) | (0x20000 if xb else 0)
        ya, yb, yc = paritaet(y, 0x04A1), paritaet(y, 0xFF60), y & 1
        y = (y >> 1) | (0x20000 if ya else 0)
        aus[i] = ((xa ^ yb) << 1) + (xc ^ yc)
    return aus


class Dvbs2Modulator:
    """TS-Pakete → PL-Rahmen (Symbole) → Basisband (stetig über Aufrufe, CRC-8-Kette über Paketgrenzen)."""

    def __init__(self, par: Dvbs2Parameter, sps: int = 4):
        self.par = par
        self.sps = sps
        self._bits = np.zeros(0, np.uint8)       # Datenfeld-Bits, die auf den nächsten Rahmen warten
        self._bis_up = 0                         # Bits bis zum Beginn des nächsten Nutzerpakets im Puffer
        self._crc_vorher = 0
        self._h = rrc(par.alpha, sps)
        self._form = Pulsformer(self._h, sps)
        mc = MODCOD[(par.modulation, par.coderate)]
        self._kopf = np.array([BPSK[i & 1][b] for i, b in
                               enumerate(SOF + list(_pls(mc, par.kurz, par.piloten)))])

    def _pakete_anfuegen(self, pakete: list[bytes]) -> None:
        teile = [self._bits]
        for p in pakete:
            a = np.frombuffer(p, np.uint8).copy()
            a[0] = self._crc_vorher                    # Sync-Byte → CRC-8 des vorigen Pakets
            self._crc_vorher = _crc8(np.frombuffer(p, np.uint8)[1:])
            teile.append(np.unpackbits(a))
        self._bits = np.concatenate(teile)

    def _bbframe(self) -> np.ndarray | None:
        dfl = self.par.kbch - 80
        if len(self._bits) < dfl:
            return None
        daten = self._bits[:dfl]
        syncd = self._bis_up
        self._bits = self._bits[dfl:]
        # Abstand bis zum nächsten Paketanfang im folgenden Rahmen
        upl = TS * 8
        self._bis_up = (syncd - dfl) % upl
        ro = {0.35: 0, 0.25: 1, 0.20: 2}.get(round(self.par.alpha, 2), 0)
        kopf = np.array([0xF0 | ro, 0x00, upl >> 8, upl & 0xFF, dfl >> 8, dfl & 0xFF, 0x47,
                         syncd >> 8, syncd & 0xFF], np.uint8)
        kopf = np.concatenate([kopf, [_crc8(kopf)]]).astype(np.uint8)
        rahmen = np.concatenate([np.unpackbits(kopf), daten])
        return rahmen ^ _prbs(self.par.kbch)

    def _plrahmen(self, bb: np.ndarray) -> np.ndarray:
        p = self.par
        kbch, nbch, t = (KURZ if p.kurz else NORMAL)[p.coderate]
        wort = ldpc_kodieren(bch_kodieren(bb, p.kurz, t), p.coderate, p.kurz)
        if p.modulation == "QPSK":
            s = QPSK[wort[0::2] * 2 + wort[1::2]]
        else:
            zeilen = len(wort) // 3
            spalten = wort.reshape(3, zeilen).T          # spaltenweise geschrieben
            if p.coderate == "3/5":
                spalten = spalten[:, ::-1]
            s = PSK8[spalten[:, 0] * 4 + spalten[:, 1] * 2 + spalten[:, 2]]
        # Slots mit Piloten
        teile = []
        for j in range(len(s) // 90):
            teile.append(s[j * 90:(j + 1) * 90])
            if p.piloten and (j + 1) % 16 == 0 and j < len(s) // 90 - 1:
                teile.append(np.full(36, (1 + 1j) * _R))
        nutz = np.concatenate(teile)
        r = _gold()[:len(nutz)]
        nutz = nutz * (1j ** r)
        return np.concatenate([self._kopf, nutz])

    def symbole(self, pakete: list[bytes]) -> np.ndarray:
        self._pakete_anfuegen(pakete)
        rahmen = []
        while (bb := self._bbframe()) is not None:
            rahmen.append(self._plrahmen(bb))
        return np.concatenate(rahmen) if rahmen else np.zeros(0, np.complex128)

    def basisband(self, pakete: list[bytes]) -> np.ndarray:
        y = self._form(self.symbole(pakete))
        return (y * np.sqrt(self.sps)).astype(np.complex64)
