"""DVB-S (ETSI EN 300 421) – Kanalkodierung und Modulation für DATV (Phase 8).

Kette je MPEG-TS-Paket (188 Byte):
1. Energieverwischung: PRBS 1 + X^14 + X^15, Startwert 100101010000000, neu alle 8 Pakete; das erste
   Sync-Byte der Gruppe wird invertiert (0x47 → 0xB8), Sync-Bytes werden nicht verwürfelt.
2. Reed-Solomon RS(204,188, t = 8), verkürzt aus RS(255,239), GF(256) mit p(x) = x^8+x^4+x^3+x^2+1,
   Generator g(x) = Π (x − α^i), i = 0 … 15.
3. Faltungsverschachtelung (Forney) I = 12, M = 17: Zweig j verzögert um j·17 Byte.
4. Faltungscode K = 7, G1 = 171 (X), G2 = 133 (Y) oktal, Punktierung 1/2, 2/3, 3/4, 5/6, 7/8.
5. QPSK (Gray): I = 1 − 2·X, Q = 1 − 2·Y, Wurzel-Kosinus-Filter α = 0,35.

Zum Prüfen gibt es den Rückweg (Viterbi mit harten Entscheidungen, Entschachtelung, RS-Syndrom,
Entwürfelung) – die Gegenprobe mit einem unabhängigen Empfänger ist im Messprotokoll beschrieben.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

TS = 188
RS_N = 204
I_VERSCH = 12
M_VERSCH = 17
SYNC = 0x47

# --- GF(256) --------------------------------------------------------------------------------------
_EXP = np.zeros(512, np.int32)
_LOG = np.zeros(256, np.int32)
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
_EXP[255:510] = _EXP[:255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return int(_EXP[_LOG[a] + _LOG[b]])


def _generator() -> list[int]:
    g = [1]
    for i in range(16):
        # g(x) · (x − α^i), Koeffizienten von der höchsten Potenz an
        a = int(_EXP[i])
        neu = g + [0]
        for j in range(len(g)):
            neu[j + 1] ^= _gf_mul(g[j], a)
        g = neu
    return g


_G = _generator()


def rs_kodieren(paket: bytes) -> bytes:
    """188 Byte → 204 Byte (16 Prüfbytes angehängt); C-Kern, sonst Python."""
    from hamtoolbox.modi.datv import nativ
    if nativ.verfuegbar():
        return nativ.rs_kodieren(bytes(paket))
    return _rs_kodieren_python(paket)


def _rs_kodieren_python(paket: bytes) -> bytes:
    rest = [0] * 16
    for byte in paket:
        f = byte ^ rest[0]
        rest = rest[1:] + [0]
        if f:
            for j in range(16):
                rest[j] ^= _gf_mul(_G[j + 1], f)
    return bytes(paket) + bytes(rest)


def rs_syndrom_null(block: bytes) -> bool:
    """True, wenn das 204-Byte-Wort fehlerfrei ist (alle 16 Syndrome null)."""
    for i in range(16):
        s = 0
        a = int(_EXP[i])
        for byte in block:
            s = _gf_mul(s, a) ^ byte
        if s:
            return False
    return True


def rs_dekodieren(block: bytes) -> bytes | None:
    """204-Byte-Wort korrigieren (bis 8 Bytefehler, C-Kern); ohne C-Kern nur fehlerfreie Wörter.
    Liefert die 188 Nutzbytes oder None."""
    from hamtoolbox.modi.datv import nativ
    if nativ.verfuegbar():
        w, _ = nativ.rs_dekodieren(block)
        return w[:TS] if w is not None else None
    return bytes(block[:TS]) if rs_syndrom_null(block) else None


# --- Energieverwischung ---------------------------------------------------------------------------
def _prbs_folge(n_bytes: int) -> np.ndarray:
    reg = [1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0]
    aus = np.zeros(n_bytes, np.uint8)
    for k in range(n_bytes):
        v = 0
        for _ in range(8):
            bit = reg[13] ^ reg[14]
            reg = [bit] + reg[:-1]
            v = (v << 1) | bit
        aus[k] = v
    return aus


# Für eine Gruppe aus 8 Paketen: PRBS läuft über 8·188 − 1 Bytes (ab dem Byte nach dem ersten Sync)
_PRBS = _prbs_folge(8 * TS - 1)


def verwuerfeln(pakete: list[bytes]) -> list[bytes]:
    """Energieverwischung je Gruppe von 8 Paketen (ein Aufruf mit 8·n Paketen)."""
    aus = []
    for g in range(0, len(pakete), 8):
        gruppe = bytearray(b"".join(pakete[g:g + 8]))
        if len(gruppe) != 8 * TS:
            raise ValueError("DVB-S: Anzahl der TS-Pakete muss durch 8 teilbar sein")
        maske = np.concatenate([[0], _PRBS]).astype(np.uint8)
        for p in range(8):
            maske[p * TS] = 0                       # Sync-Bytes nicht verwürfeln (PRBS läuft weiter)
        daten = np.frombuffer(bytes(gruppe), np.uint8) ^ maske
        daten = daten.copy()
        daten[0] = 0xB8                              # invertierter Sync am Gruppenanfang
        for p in range(1, 8):
            daten[p * TS] = SYNC
        aus += [bytes(daten[p * TS:(p + 1) * TS]) for p in range(8)]
    return aus


def entwuerfeln(pakete: list[bytes]) -> list[bytes]:
    aus = []
    for g in range(0, len(pakete), 8):
        daten = np.frombuffer(b"".join(pakete[g:g + 8]), np.uint8).copy()
        maske = np.concatenate([[0], _PRBS]).astype(np.uint8)
        for p in range(8):
            maske[p * TS] = 0
        daten ^= maske
        daten[0] = SYNC
        aus += [bytes(daten[p * TS:(p + 1) * TS]) for p in range(8)]
    return aus


# --- Verschachtelung ------------------------------------------------------------------------------
class Verschachteler:
    """Forney-Verschachteler I = 12, M = 17 (Zweig j: Verzögerung j·M Byte), stetig über Aufrufe.
    Vektorisiert: Byte n stammt von n − d(n mod 12)·12·17 mit d(j) = j (bzw. 11 − j beim Entschachteln),
    davor Nullen."""

    _GESCHICHTE = (I_VERSCH - 1) * M_VERSCH * I_VERSCH

    def __init__(self, entschachteln: bool = False):
        self.entschachteln = entschachteln
        self._hist = np.zeros(0, np.uint8)
        self._n = 0

    def __call__(self, daten: bytes) -> bytes:
        neu = np.frombuffer(bytes(daten), np.uint8)
        buf = np.concatenate([self._hist, neu])
        idx = self._n + np.arange(len(neu))
        j = idx % I_VERSCH
        d = (I_VERSCH - 1 - j) if self.entschachteln else j
        quelle = idx - d * M_VERSCH * I_VERSCH
        rel = quelle - (self._n - len(self._hist))
        aus = np.where(quelle >= 0, buf[np.clip(rel, 0, None)], 0).astype(np.uint8)
        self._n += len(neu)
        self._hist = buf[-self._GESCHICHTE:]
        return aus.tobytes()


class Pulsformer:
    """Wurzel-Kosinus-Formung mit sps Samples je Symbol, stetig über Aufrufe – polyphas (upfirdn), ohne die
    nullgefüllten Zwischenwerte zu rechnen; gleich der Faltung der nullgefüllten Folge."""

    def __init__(self, h: np.ndarray, sps: int):
        from scipy import signal as _signal
        self._upfirdn = _signal.upfirdn
        self.h, self.sps = np.asarray(h, np.float64), sps
        self._nsym = -(-(len(h) - 1) // sps)
        self._hist = np.zeros(self._nsym, np.complex128)

    def __call__(self, s: np.ndarray) -> np.ndarray:
        x = np.concatenate([self._hist, s])
        y = self._upfirdn(self.h, x, up=self.sps)
        a = self._nsym * self.sps
        self._hist = x[-self._nsym:]
        return y[a:a + len(s) * self.sps]


# --- Faltungscode und Punktierung -----------------------------------------------------------------
G1, G2 = 0o171, 0o133
PUNKTIERUNG = {  # (X-Muster, Y-Muster)
    "1/2": ("1", "1"), "2/3": ("10", "11"), "3/4": ("101", "110"),
    "5/6": ("10101", "11010"), "7/8": ("1000101", "1111010"),
}


def _paritaet(x: np.ndarray) -> np.ndarray:
    x = x ^ (x >> 4)
    x = x ^ (x >> 2)
    x = x ^ (x >> 1)
    return x & 1


class Faltungskodierer:
    def __init__(self, rate: str = "1/2"):
        if rate not in PUNKTIERUNG:
            raise ValueError(f"DVB-S: Coderate {rate!r} unbekannt")
        self.rate = rate
        self._zustand = 0
        self._k = 0
        self._uebrig = np.zeros(0, np.uint8)   # ungerades Bit bis zum nächsten Aufruf (5/6, 7/8)

    def __call__(self, bits: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Bits → (I-Bits, Q-Bits) nach Punktierung."""
        n = len(bits)
        # Schieberegister vektorisiert: Fenster der letzten 7 Bits (neuestes Bit = höchstwertiger Abgriff)
        vorher = np.array([(self._zustand >> (5 - j)) & 1 for j in range(6)], np.uint8)
        b = np.concatenate([vorher, np.asarray(bits, np.uint8)])
        self._zustand = int(np.packbits(np.concatenate([np.zeros(2, np.uint8), b[-6:]]))[0])
        fenster = np.lib.stride_tricks.sliding_window_view(b, 7)[:, ::-1]   # [neu … alt]
        gew1 = np.array([(G1 >> (6 - s)) & 1 for s in range(7)], np.uint8)
        gew2 = np.array([(G2 >> (6 - s)) & 1 for s in range(7)], np.uint8)
        x = (fenster @ gew1 % 2).astype(np.uint8)
        y = (fenster @ gew2 % 2).astype(np.uint8)
        px, py = PUNKTIERUNG[self.rate]
        p = len(px)
        pos = (self._k + np.arange(n)) % p
        self._k = (self._k + n) % p
        mx = np.array([c == "1" for c in px])[pos]
        my = np.array([c == "1" for c in py])[pos]
        # serialisieren in der Reihenfolge X1 Y1 X2 Y2 … (nur gesendete), dann paarweise auf I/Q
        folge = np.empty(2 * n, np.uint8)
        folge[0::2], folge[1::2] = x, y
        maske = np.empty(2 * n, bool)
        maske[0::2], maske[1::2] = mx, my
        s = np.concatenate([self._uebrig, folge[maske]])
        gerade = len(s) // 2 * 2
        self._uebrig = s[gerade:]
        s = s[:gerade]
        return s[0::2], s[1::2]


def _entpunktieren(i_bits: np.ndarray, q_bits: np.ndarray, rate: str, leer: int = -1
                   ) -> tuple[np.ndarray, np.ndarray]:
    """I/Q-Bits (oder weiche Werte) → X/Y-Folgen des Faltungscodes, ausgelassene Stellen = `leer`
    (−1 für harte Bits, 0 für weiche Werte)."""
    px, py = PUNKTIERUNG[rate]
    p = len(px)
    gesendet = []
    for k in range(p):
        if px[k] == "1":
            gesendet.append((k, 0))
        if py[k] == "1":
            gesendet.append((k, 1))
    s = np.empty(2 * len(i_bits), np.int8)
    s[0::2], s[1::2] = i_bits, q_bits
    je_block = len(gesendet)
    n_bloecke = len(s) // je_block
    n = n_bloecke * p
    x = np.full(n, leer, np.int8)
    y = np.full(n, leer, np.int8)
    for idx, (k, xy) in enumerate(gesendet):
        werte = s[idx::je_block][:n_bloecke]
        (x if xy == 0 else y)[k::p][:n_bloecke] = werte
    return x, y


def ausgabetabelle() -> np.ndarray:
    """(Zustand, Bit) → (X, Y); Zustand = letzte 6 Bits."""
    ausg = np.zeros((64, 2, 2), np.int8)
    for st in range(64):
        for b in range(2):
            reg = ((st << 1) | b) & 0x7F
            rev = 0
            for sbit in range(7):
                rev |= ((reg >> sbit) & 1) << (6 - sbit)
            ausg[st, b] = (_paritaet(np.array([rev & G1]))[0], _paritaet(np.array([rev & G2]))[0])
    return ausg


def viterbi(i_bits: np.ndarray, q_bits: np.ndarray, rate: str = "1/2") -> np.ndarray:
    """Harte Viterbi-Dekodierung (64 Zustände) inkl. Entpunktierung; liefert die Datenbits.
    Nutzt den C-Kern (native/datv), sonst die Python-Fassung."""
    from hamtoolbox.modi.datv import nativ
    x, y = _entpunktieren(i_bits, q_bits, rate)
    if nativ.verfuegbar():
        return nativ.viterbi_block(weich(x), weich(y), ausgabetabelle())
    return _viterbi_python(x, y)


def weich(b: np.ndarray) -> np.ndarray:
    """Harte Bits (0/1, −1 = ausgelassen) → weiche Werte für den C-Kern (+127 / −127, 0 = ausgelassen)."""
    b = np.asarray(b, np.int16)
    return np.where(b < 0, 0, 127 - 254 * b).astype(np.int8)


def _viterbi_python(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    n = len(x)
    ausg = ausgabetabelle()
    zust = np.arange(64)
    folge_zust = ((zust[:, None] << 1) | np.arange(2)[None, :]) & 0x3F
    ziel = folge_zust.ravel()
    alt = np.repeat(zust, 2)
    bit = np.tile([0, 1], 64)
    metrik = np.full(64, 1e9)
    metrik[0] = 0.0
    weg = np.zeros((n, 64), np.uint8)
    vorg = np.zeros((n, 64), np.uint8)
    for t in range(n):
        kosten = np.zeros((64, 2))
        if x[t] >= 0:
            kosten += (ausg[:, :, 0] != x[t])
        if y[t] >= 0:
            kosten += (ausg[:, :, 1] != y[t])
        werte = (metrik[:, None] + kosten).ravel()       # [alt, bit]
        neu = np.full(64, 1e9)
        best_alt = np.zeros(64, np.uint8)
        best_bit = np.zeros(64, np.uint8)
        ordnung = np.argsort(werte, kind="stable")[::-1]  # kleinste zuletzt schreiben
        neu[ziel[ordnung]] = werte[ordnung]
        best_alt[ziel[ordnung]] = alt[ordnung]
        best_bit[ziel[ordnung]] = bit[ordnung]
        metrik = neu - neu.min()
        vorg[t], weg[t] = best_alt, best_bit
    st = int(np.argmin(metrik))
    bits = np.zeros(n, np.uint8)
    for t in range(n - 1, -1, -1):
        bits[t] = weg[t, st]
        st = int(vorg[t, st])
    return bits


# --- Modulation -----------------------------------------------------------------------------------
def rrc(alpha: float, sps: int, spannen: int = 10) -> np.ndarray:
    t = np.arange(-spannen * sps, spannen * sps + 1) / sps
    h = np.zeros_like(t)
    for i, ti in enumerate(t):
        if abs(ti) < 1e-12:
            h[i] = 1 - alpha + 4 * alpha / np.pi
        elif abs(abs(ti) - 1 / (4 * alpha)) < 1e-9:
            h[i] = alpha / np.sqrt(2) * ((1 + 2 / np.pi) * np.sin(np.pi / (4 * alpha))
                                         + (1 - 2 / np.pi) * np.cos(np.pi / (4 * alpha)))
        else:
            h[i] = (np.sin(np.pi * ti * (1 - alpha)) + 4 * alpha * ti * np.cos(np.pi * ti * (1 + alpha))) / \
                   (np.pi * ti * (1 - (4 * alpha * ti) ** 2))
    return h / np.sqrt(np.sum(h ** 2))


@dataclass
class DvbsParameter:
    symbolrate: float = 333_000.0
    coderate: str = "1/2"
    alpha: float = 0.35

    @property
    def bandbreite(self) -> float:
        return self.symbolrate * (1 + self.alpha)

    @property
    def nutzrate(self) -> float:
        """Nutzbitrate des Transportstroms (bit/s): 2 · SR · Coderate · 188/204."""
        z, n = (int(x) for x in self.coderate.split("/"))
        return 2 * self.symbolrate * z / n * TS / RS_N


class DvbsModulator:
    """MPEG-TS-Pakete → QPSK-Symbole → Basisband bei `sps` Samples je Symbol (stetig über Aufrufe)."""

    def __init__(self, par: DvbsParameter, sps: int = 4):
        self.par = par
        self.sps = sps
        self._versch = Verschachteler()
        self._falt = Faltungskodierer(par.coderate)
        self._h = rrc(par.alpha, sps)
        self._form = Pulsformer(self._h, sps)
        self._wartend: list[bytes] = []      # Pakete bis zur nächsten vollen Achtergruppe

    def symbole(self, pakete: list[bytes]) -> np.ndarray:
        alle = self._wartend + list(pakete)
        n8 = len(alle) // 8 * 8
        self._wartend = alle[n8:]
        if not n8:
            return np.zeros(0, np.complex128)
        bloecke = b"".join(rs_kodieren(p) for p in verwuerfeln(alle[:n8]))
        bits = np.unpackbits(np.frombuffer(self._versch(bloecke), np.uint8))
        i, q = self._falt(bits)
        return ((1 - 2 * i.astype(np.float64)) + 1j * (1 - 2 * q.astype(np.float64))) / np.sqrt(2)

    def basisband(self, pakete: list[bytes]) -> np.ndarray:
        y = self._form(self.symbole(pakete))
        return (y * np.sqrt(self.sps)).astype(np.complex64)


def zurueck(symbole: np.ndarray, rate: str) -> list[bytes]:
    """Rückweg zum Prüfen: harte QPSK-Entscheidung → Viterbi → Entschachtelung → RS-Prüfung → Entwürfelung.
    Erwartet Symbole ab Beginn des Stroms (ohne Synchronisation); liefert nur fehlerfreie Pakete."""
    i = (symbole.real < 0).astype(np.uint8)
    q = (symbole.imag < 0).astype(np.uint8)
    bits = viterbi(i, q, rate)
    daten = np.packbits(bits[: len(bits) // 8 * 8]).tobytes()
    ent = Verschachteler(entschachteln=True)(daten)
    # die Entschachtelung verzögert um (I−1)·M·I Byte
    verz = (I_VERSCH - 1) * M_VERSCH * I_VERSCH
    ent = ent[verz:]
    pakete = []
    for k in range(len(ent) // RS_N):
        blk = ent[k * RS_N:(k + 1) * RS_N]
        if not rs_syndrom_null(blk):
            break
        pakete.append(blk[:TS])
    n8 = len(pakete) // 8 * 8
    return entwuerfeln(pakete[:n8])
