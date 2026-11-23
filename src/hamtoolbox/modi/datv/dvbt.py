"""DVB-T (ETSI EN 300 744) – Modulator für DATV, 2k-Modus, nicht hierarchisch.

Kette: Energieverwischung, RS(204,188), Forney-Verschachtelung und Faltungscode mit Punktierung wie DVB-S
(`dvbs`), dann
1. innerer Bitverschachteler: Demultiplexer auf v Ströme (QPSK 2, 16QAM 4, 64QAM 6), je Strom Blöcke von
   126 Bit mit H_e(w) = (w + {0, 63, 105, 42, 21, 84}[e]) mod 126,
2. Symbolverschachteler über die 1512 Datenzellen (Permutation H(q) aus einem 10-Bit-Register mit
   Bitvertauschung 4 3 9 6 2 8 1 5 7 0; gerade Symbole y_H(q) = y'_q, ungerade y_q = y'_H(q)),
3. Abbildung QPSK/16QAM/64QAM (Gray, Bild 9 der Norm),
4. OFDM-Rahmen: 1705 Träger (2048-Punkt-FFT), Streupiloten k = 3·(l mod 4) + 12p, 45 feste Piloten,
   17 TPS-Träger (DBPSK, 68 Bit je Rahmen mit BCH(67,53)), Pilotamplitude 4/3, Pilotfolge w_k aus
   x^11 + x^2 + 1; Schutzintervall als zyklisches Präfix.
Abtastrate = 8/7 · Kanalbandbreite (8 MHz → 9,142857 MS/s; 2 MHz → 2,285714 MS/s).
Konstanten mit GNU Radio gr-dtv (dvbt) abgeglichen.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from hamtoolbox.modi.datv.dvbs import PUNKTIERUNG, RS_N, TS, Faltungskodierer, Verschachteler, rs_kodieren, verwuerfeln

N_FFT = 2048
K_MAX = 1704
DATEN_JE_SYMBOL = 1512
SYMBOLE_JE_RAHMEN = 68
CPILOTEN = (0, 48, 54, 87, 141, 156, 192, 201, 255, 279, 282, 333, 432, 450, 483, 525, 531, 618, 636, 714, 759,
            765, 780, 804, 873, 888, 918, 939, 942, 969, 984, 1050, 1101, 1107, 1110, 1137, 1140, 1146, 1206, 1269,
            1323, 1377, 1491, 1683, 1704)
TPS_TRAEGER = (34, 50, 209, 346, 413, 569, 595, 688, 790, 901, 1073, 1219, 1262, 1286, 1469, 1594, 1687)
_BIT_PERM_2K = (4, 3, 9, 6, 2, 8, 1, 5, 7, 0)
_BIT_VERSATZ = (0, 63, 105, 42, 21, 84)
MODULATION = {"QPSK": 2, "16QAM": 4, "64QAM": 6}
_TPS_MOD = {"QPSK": 0, "16QAM": 1, "64QAM": 2}
_TPS_RATE = {"1/2": 0, "2/3": 1, "3/4": 2, "5/6": 3, "7/8": 4}
SCHUTZ = {"1/32": 0, "1/16": 1, "1/8": 2, "1/4": 3}


@dataclass
class DvbtParameter:
    kanal_hz: float = 2_000_000.0        # Kanalbandbreite (Amateurfunk: 1, 2 … 8 MHz)
    modulation: str = "QPSK"
    coderate: str = "1/2"
    schutz: str = "1/4"

    @property
    def rate(self) -> float:
        return self.kanal_hz * 8 / 7

    @property
    def v(self) -> int:
        return MODULATION[self.modulation]

    @property
    def symboldauer(self) -> float:
        z, n = (int(x) for x in self.schutz.split("/"))
        return N_FFT * (1 + z / n) / self.rate

    @property
    def bandbreite(self) -> float:
        return (K_MAX + 1) * self.rate / N_FFT

    @property
    def nutzrate(self) -> float:
        z, n = (int(x) for x in self.coderate.split("/"))
        return DATEN_JE_SYMBOL * self.v * z / n * TS / RS_N / self.symboldauer

    @property
    def symbolrate(self) -> float:      # für die gemeinsame Senderlogik (Abtastrate über `rate`)
        return self.rate


@lru_cache(maxsize=None)
def pilotfolge() -> np.ndarray:
    reg = (1 << 11) - 1
    w = np.zeros(K_MAX + 1, np.uint8)
    for k in range(K_MAX + 1):
        w[k] = reg & 1
        neu = ((reg >> 2) ^ reg) & 1
        reg = (reg >> 1) | (neu << 10)
    return w


@lru_cache(maxsize=None)
def symbol_permutation() -> np.ndarray:
    nr = 11
    h = []
    for i in range(N_FFT):
        if i < 2:
            reg = 0
        elif i == 2:
            reg = 1
        else:
            neu = (reg ^ (reg >> 3)) & 1
            reg = ((reg >> 1) | (neu << (nr - 2))) & ((1 << nr) - 1)
        r = 0
        for k in range(nr - 1):
            r |= ((reg >> k) & 1) << _BIT_PERM_2K[k]
        wert = ((i % 2) << (nr - 1)) + r
        if wert < DATEN_JE_SYMBOL:
            h.append(wert)
    return np.array(h, np.int64)


@lru_cache(maxsize=None)
def konstellation(modulation: str) -> np.ndarray:
    groesse = 1 << MODULATION[modulation]
    je_achse = MODULATION[modulation] // 2
    stufen = int(np.sqrt(groesse)) // 2 - 1
    norm = {"QPSK": 1 / np.sqrt(2), "16QAM": 1 / np.sqrt(10), "64QAM": 1 / np.sqrt(42)}[modulation]
    punkte = np.zeros(groesse, complex)
    for i in range(groesse):
        q = (i >> (2 * (je_achse - 1))) & 3
        s0 = -1 if q >> 1 else 1
        s1 = -1 if q & 1 else 1
        x = (i >> (je_achse - 1)) & ((1 << (je_achse - 1)) - 1)
        y = i & ((1 << (je_achse - 1)) - 1)
        xw = 1 + (stufen - x) * 2
        yw = 1 + (stufen - y) * 2
        val = (((x >> 1) ^ x) << (je_achse - 1)) + ((y >> 1) ^ y)
        x2 = y2 = 0
        for j in range(je_achse - 1):
            x2 += ((val >> (1 + 2 * j)) & 1) << j
            y2 += ((val >> (2 * j)) & 1) << j
        val = (q << 2 * (je_achse - 1)) + (x2 << (je_achse - 1)) + y2
        punkte[val] = norm * complex(s0 * xw, s1 * yw)
    return punkte


def _tps_bits(par: DvbtParameter, rahmen: int) -> np.ndarray:
    d = np.zeros(68, np.uint8)

    def setze(von: int, bis: int, wert: int) -> None:
        for i in range(von, bis - 1, -1):
            d[i] = wert & 1
            wert >>= 1
    setze(0, 0, int(pilotfolge()[0]))
    setze(16, 1, 0xCA11 if rahmen % 2 else 0x35EE)
    setze(22, 17, 0x17)
    setze(24, 23, rahmen)
    setze(26, 25, _TPS_MOD[par.modulation])
    setze(29, 27, 0)
    setze(32, 30, _TPS_RATE[par.coderate])
    setze(35, 33, _TPS_RATE[par.coderate])
    setze(37, 36, SCHUTZ[par.schutz])
    setze(39, 38, 0)                       # 2k
    setze(53, 40, 0)
    daten = np.concatenate([np.zeros(60, np.uint8), d[1:54]])
    reg = 0
    for b in daten:
        rueck = int(b) ^ (reg & 1)
        reg >>= 1
        reg |= rueck << 13
        if rueck:
            reg ^= (1 << 12) | (1 << 11) | (1 << 9) | (1 << 8) | (1 << 7) | (1 << 5) | (1 << 4)
    for i in range(14):
        d[54 + i] = (reg >> i) & 1
    return d


class DvbtModulator:
    def __init__(self, par: DvbtParameter):
        if par.coderate not in PUNKTIERUNG:
            raise ValueError(f"DVB-T: Coderate {par.coderate} unbekannt")
        self.par = par
        self._versch = Verschachteler()
        self._falt = Faltungskodierer(par.coderate)
        self._bits = np.zeros(0, np.uint8)
        self._wartend: list[bytes] = []
        self._symbol = 0                     # Index im Rahmen (0 … 67)
        self._rahmen = 0                     # 0 … 3
        self._tps_wert = np.zeros(len(TPS_TRAEGER))
        self._tps = _tps_bits(par, 0)
        self._w = 4 / 3 * 2 * (0.5 - pilotfolge().astype(float))
        self._daten_traeger = {l4: self._datentraeger(l4) for l4 in range(4)}

    def _datentraeger(self, l4: int) -> np.ndarray:
        belegt = np.zeros(K_MAX + 1, bool)
        belegt[list(CPILOTEN)] = True
        belegt[list(TPS_TRAEGER)] = True
        belegt[3 * l4::12] = True
        k = np.flatnonzero(~belegt)
        assert len(k) == DATEN_JE_SYMBOL, len(k)
        return k

    def _zellen(self, bits: np.ndarray) -> np.ndarray:
        """1512·v Bits → 1512 Datenzellen (Bit- und Symbolverschachtelung, Abbildung)."""
        v = self.par.v
        gruppen = bits.reshape(-1, v)                   # je Zelle v Bits (x0 … x_{v-1})
        perm = [((i % v) // (v // 2)) + 2 * (i % (v // 2)) for i in range(v)]
        werte = np.zeros(DATEN_JE_SYMBOL, np.int64)
        for blk in range(DATEN_JE_SYMBOL // 126):
            g = gruppen[blk * 126:(blk + 1) * 126]
            b = np.zeros((v, 126), np.uint8)
            for k in range(v):
                b[perm[k]] = g[:, k]
            w = np.arange(126)
            wert = np.zeros(126, np.int64)
            for e in range(v):
                wert = (wert << 1) | b[e][(w + _BIT_VERSATZ[e]) % 126]
            werte[blk * 126:(blk + 1) * 126] = wert
        h = symbol_permutation()
        y = np.empty_like(werte)
        if self._symbol % 2 == 0:
            y[h] = werte
        else:
            y = werte[h]
        return konstellation(self.par.modulation)[y]

    def _ofdm_symbol(self, zellen: np.ndarray) -> np.ndarray:
        l4 = self._symbol % 4
        traeger = np.zeros(K_MAX + 1, complex)
        traeger[list(CPILOTEN)] = self._w[list(CPILOTEN)]
        sp = np.arange(3 * l4, K_MAX + 1, 12)
        traeger[sp] = self._w[sp]
        if self._symbol == 0:
            self._tps = _tps_bits(self.par, self._rahmen)
            self._tps_wert = 2 * (0.5 - pilotfolge()[list(TPS_TRAEGER)].astype(float))
        elif self._tps[self._symbol]:
            self._tps_wert = -self._tps_wert
        traeger[list(TPS_TRAEGER)] = self._tps_wert
        traeger[self._daten_traeger[l4]] = zellen
        spek = np.zeros(N_FFT, complex)
        k = np.arange(K_MAX + 1)
        spek[(k - K_MAX // 2) % N_FFT] = traeger
        t = np.fft.ifft(spek) * np.sqrt(N_FFT)
        z, n = (int(x) for x in self.par.schutz.split("/"))
        g = N_FFT * z // n
        self._symbol += 1
        if self._symbol == SYMBOLE_JE_RAHMEN:
            self._symbol = 0
            self._rahmen = (self._rahmen + 1) % 4
        return np.concatenate([t[-g:], t])

    def basisband(self, pakete: list[bytes]) -> np.ndarray:
        alle = self._wartend + list(pakete)
        n8 = len(alle) // 8 * 8
        self._wartend = alle[n8:]
        if n8:
            bloecke = b"".join(rs_kodieren(p) for p in verwuerfeln(alle[:n8]))
            i, q = self._falt(np.unpackbits(np.frombuffer(self._versch(bloecke), np.uint8)))
            seriell = np.empty(2 * len(i), np.uint8)
            seriell[0::2], seriell[1::2] = i, q
            self._bits = np.concatenate([self._bits, seriell])
        je = DATEN_JE_SYMBOL * self.par.v
        teile = []
        while len(self._bits) >= je:
            teile.append(self._ofdm_symbol(self._zellen(self._bits[:je])))
            self._bits = self._bits[je:]
        y = np.concatenate(teile) if teile else np.zeros(0, complex)
        return (y * 0.3).astype(np.complex64)


def zurueck(y: np.ndarray, par: DvbtParameter) -> list[bytes]:
    """Rückweg zum Prüfen (Abtastung ab Symbolbeginn, ohne Kanal): OFDM → Zellen → Bits → Pakete."""
    from hamtoolbox.modi.datv.dvbs import I_VERSCH, M_VERSCH, entwuerfeln, rs_syndrom_null, viterbi
    z, n = (int(x) for x in par.schutz.split("/"))
    lang = N_FFT + N_FFT * z // n
    v = par.v
    punkte = konstellation(par.modulation)
    h = symbol_permutation()
    perm = [((i % v) // (v // 2)) + 2 * (i % (v // 2)) for i in range(v)]
    hilfs = DvbtModulator(par)
    k = np.arange(K_MAX + 1)
    bits = []
    for s in range(len(y) // lang):
        t = y[s * lang + N_FFT * z // n:(s + 1) * lang] / 0.3
        spek = np.fft.fft(t) / np.sqrt(N_FFT)
        traeger = spek[(k - K_MAX // 2) % N_FFT]
        zellen = traeger[hilfs._daten_traeger[s % 4]]
        werte = np.argmin(np.abs(zellen[:, None] - punkte[None, :]), axis=1)
        x = werte[h] if s % 2 == 0 else np.empty_like(werte)
        if s % 2:
            x[h] = werte
        for blk in range(DATEN_JE_SYMBOL // 126):
            w = x[blk * 126:(blk + 1) * 126]
            b = np.zeros((v, 126), np.uint8)
            for e in range(v):
                b[e][(np.arange(126) + _BIT_VERSATZ[e]) % 126] = (w >> (v - 1 - e)) & 1
            g = np.zeros((126, v), np.uint8)
            for kk in range(v):
                g[:, kk] = b[perm[kk]]
            bits.append(g.ravel())
    s = np.concatenate(bits)
    daten = viterbi(s[0::2], s[1::2], par.coderate)
    bytes_ = np.packbits(daten[: len(daten) // 8 * 8]).tobytes()
    ent = Verschachteler(entschachteln=True)(bytes_)[(I_VERSCH - 1) * M_VERSCH * I_VERSCH:]
    pakete = []
    for i in range(len(ent) // RS_N):
        blk = ent[i * RS_N:(i + 1) * RS_N]
        if not rs_syndrom_null(blk):
            break
        pakete.append(blk[:TS])
    return entwuerfeln(pakete[: len(pakete) // 8 * 8])
