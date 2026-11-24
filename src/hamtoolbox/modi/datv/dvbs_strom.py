"""DVB-S-Empfang fortlaufend: IQ-Blöcke beliebiger Länge hinein, MPEG-TS-Pakete (188 Byte) heraus.
Dazu die gemeinsamen Bausteine für DVB-S2 und DVB-T (Umtaster, Symbolvorstufe, FEC-Rückweg).

Ablauf je Block (Zustand bleibt über Blockgrenzen erhalten):
1. Symbolvorstufe: Mischen (stetiger Oszillator), rational auf 4 Samples je Symbol umtasten, RRC-Filter,
   Symboltakt je 2048 Symbole über die beste Abtastphase in der Nähe der bisherigen (±1 Sample) –
   die Lage wird absolut weitergeführt, so geht bei Taktablage kein Symbol verloren.
2. Grobe Trägerablage aus der 4. Potenz der Symbole (nur bei deutlicher Linie, nach jeder gescheiterten
   Akquise neu), danach entscheidungsgestützte PLL (C-Kern).
3. FEC-Rückweg (auch für DVB-T):
   Akquise: alle 8 Phasenlagen und Punktierungsphasen mit Viterbi probieren, bis alle 204 Byte ein
   Sync-Byte erscheint; danach nur noch die gefundene Lage (Viterbi fortlaufend, Tiefe 256).
   Entschachtelung, RS-Korrektur (bis 8 Byte), Entwürfelung in Gruppen zu 8 Paketen.
   Nicht korrigierbare Pakete werden mit gesetztem Fehlerbit (TEI) weitergegeben.
   Nach 64 Paketen ohne gültiges Sync-Byte in Folge: neue Akquise.

Braucht den C-Kern (native/bauen.sh): Viterbi fortlaufend und RS-Korrektur.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from scipy import signal

from hamtoolbox.modi.datv import nativ
from hamtoolbox.modi.datv.dvbs import (I_VERSCH, M_VERSCH, PUNKTIERUNG, RS_N, SYNC, TS, _PRBS, _entpunktieren,
                                    ausgabetabelle, rrc)
from hamtoolbox.modi.datv.empfang import _sync_suchen, qpsk_pll

SPS = 4
_ABSCHNITT = 2048                 # Symbole je Taktentscheidung
_PROBE = 24_000                   # Symbole für die Akquise (QPSK: 48 000 Kanalbits)
_LINIE_SYM = 1 << 14              # Symbole für die Schätzung der Trägerablage
_VERLUST = 64                     # Pakete ohne Sync in Folge → neue Akquise
_SKALA_QPSK = 64                  # weiche Werte: |I| = 1/√2 → ≈ 45
_LINIE = 50                       # Trägerlinie der 4. Potenz: Spitze / Mittel des Spektrums mindestens

_MASKE = np.concatenate([[0], _PRBS]).astype(np.uint8)
_MASKE[::TS] = 0


class Umtaster:
    """Rationales Umtasten (L/M) mit Polyphasen-FIR, stetig über Blockgrenzen."""

    def __init__(self, l: int, m: int):
        self.l, self.m = l, m
        n = 24 * max(l, m) + 1
        self.h = signal.firwin(n, 0.9 / max(l, m)) * l
        self._x = np.zeros(0, np.complex128)
        self._b0 = 0                  # absoluter Index von _x[0] (Vielfaches von m)
        self._t = 0                   # nächster Ausgabeindex in der hochgetasteten Zeitachse

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if self.l == 1 and self.m == 1:
            return np.asarray(x, np.complex128)
        self._x = np.concatenate([self._x, x])
        y = signal.upfirdn(self.h, self._x, self.l, self.m)
        basis = self._b0 * self.l
        ende = (self._b0 + len(self._x)) * self.l           # erster nicht mehr berechenbarer Index
        n = len(self.h)
        start = max(self._t, basis + n - 1)
        start = -(-start // self.m) * self.m
        letzte = ende - 1
        if letzte < start:
            return np.zeros(0, np.complex128)
        i0 = (start - basis) // self.m
        i1 = (letzte - basis) // self.m + 1
        aus = y[i0:i1]
        self._t = basis + i1 * self.m
        # Vorrat behalten: ab dem Index, den der nächste Ausgabewert noch braucht (auf Vielfaches von m)
        brauche = (self._t - n + 1) // self.l
        neu_b0 = max(self._b0, brauche // self.m * self.m)
        self._x = self._x[neu_b0 - self._b0:]
        self._b0 = neu_b0
        return aus


class Gleichanteil:
    """Gleichanteil-Sperre vor dem Mischer (y[n] = x[n] − x[n−1] + r·y[n−1], Kerbe ≈ ±100 Hz um 0 Hz):
    der Gleichanteil des Empfängers liegt sonst nach dem Mischen als starke Linie neben dem Signal."""

    def __init__(self, rate: float, eck_hz: float = 100.0):
        self._r = 1.0 - 2 * np.pi * eck_hz / rate
        self._zi = np.zeros(1, np.complex128)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        y, self._zi = signal.lfilter([1.0, -1.0], [1.0, -self._r], np.asarray(x, np.complex128), zi=self._zi)
        return y


class Oszillator:
    """exp(−2πj·f·n/rate) fortlaufend. Ist f/rate ein Bruch mit kurzer Periode (ganzzahlige Ablage), aus einer
    Tabelle – deutlich schneller als exp je Sample –, sonst gerechnet."""

    def __init__(self, f: float, rate: float):
        self.f, self.rate = f, rate
        self._n = 0
        self._tab = None
        if float(f).is_integer() and float(rate).is_integer():
            periode = Fraction(int(f), int(rate)).denominator
            if periode <= 1 << 20:
                self._tab = np.exp(-2j * np.pi * f * np.arange(periode) / rate)

    def __call__(self, n: int) -> np.ndarray:
        k = self._n + np.arange(n)
        self._n += n
        if self._tab is not None:
            return self._tab[k % len(self._tab)]
        return np.exp(-2j * np.pi * self.f * k / self.rate)


class Entschachteler:
    """Forney-Entschachtelung I = 12, M = 17, vektorisiert: Byte n stammt von n − (11 − n mod 12)·204."""

    _VERZ = (I_VERSCH - 1) * M_VERSCH * I_VERSCH

    def __init__(self):
        self._hist = np.zeros(0, np.uint8)
        self._n = 0

    def __call__(self, daten: np.ndarray) -> np.ndarray:
        buf = np.concatenate([self._hist, daten])
        idx = self._n + np.arange(len(daten))
        quelle = idx - (I_VERSCH - 1 - idx % I_VERSCH) * M_VERSCH * I_VERSCH
        rel = quelle - (self._n - len(self._hist))
        aus = np.where(quelle >= 0, buf[np.clip(rel, 0, None)], 0).astype(np.uint8)
        self._n += len(daten)
        self._hist = buf[-self._VERZ:]
        return aus


@dataclass
class DatvStand:
    """Kennzahlen eines laufenden Empfangs (von der Oberfläche gelesen)."""
    sync: bool = False
    mer_db: float = 0.0
    ablage_hz: float = 0.0
    pakete: int = 0
    fehlerhaft: int = 0
    korrigiert: int = 0           # korrigierte Bytes insgesamt (RS)
    akquisen: int = 0
    rahmen: int = 0               # DVB-S2: Rahmen, DVB-T: OFDM-Symbole
    rahmen_ok: int = 0            # DVB-S2: LDPC fehlerfrei

    def mer(self, wert: float) -> None:
        self.mer_db = wert if self.mer_db == 0 else 0.8 * self.mer_db + 0.2 * wert


DvbsStand = DatvStand


def c_vorstufe(rate: float, ziel: float, ablage_hz: float, fir: np.ndarray | None = None) -> nativ.Vorstufe:
    """Gleichanteil-Sperre, Mischen, Umtasten rate → ziel (rational) und optional FIR – im C-Kern."""
    fr = Fraction(ziel / rate).limit_denominator(1000)
    h = Umtaster(fr.numerator, fr.denominator).h if (fr.numerator, fr.denominator) != (1, 1) else np.ones(1)
    return nativ.Vorstufe(fr.numerator, fr.denominator, h, fir, 1.0 - 2 * np.pi * 100.0 / rate, ablage_hz, rate)


class Symbolvorstufe:
    """Mischen, Umtasten auf SPS, RRC (C-Kern), Symboltakt. Liefert Abschnitte zu 2048 Symbolen
    (ohne Trägerkorrektur)."""

    def __init__(self, rate: float, symbolrate: float, ablage_hz: float, alpha: float = 0.35):
        self.rate, self.ablage = rate, ablage_hz
        self._c = c_vorstufe(rate, SPS * symbolrate, ablage_hz, rrc(alpha, SPS))
        self.neu()

    def neu(self) -> None:
        """Taktlage vergessen (nach Synchronverlust); Filterzustände bleiben."""
        self._z = np.zeros(0, np.complex128)
        self._pos = None

    def __call__(self, iq: np.ndarray) -> Iterator[np.ndarray]:
        self._z = np.concatenate([self._z, self._c(iq)])
        lang = _ABSCHNITT * SPS
        while True:
            pos = self._pos if self._pos is not None else 1
            if len(self._z) < pos + lang + 2 + (SPS if self._pos is None else 0):
                return
            if self._pos is None:
                e = [np.mean(np.abs(self._z[p:p + lang:SPS]) ** 2) for p in range(SPS)]
                pos = int(np.argmax(e)) + SPS
            else:
                e = [np.mean(np.abs(self._z[pos + d:pos + d + lang:SPS]) ** 2) for d in (-1, 0, 1)]
                pos += int(np.argmax(e)) - 1
            s = self._z[pos:pos + lang:SPS]
            weiter = pos + lang - 1                         # ein Sample Vorlauf für den Vergleich mit −1
            self._z = self._z[weiter:]
            self._pos = 1
            yield s


class FecRueckweg:
    """Äußerer Teil von DVB-S und DVB-T: weiche Kanalwerte (int8 seriell, X/Y punktiert, positiv = Bit 0)
    → TS-Pakete.

    `akquise` probiert Kandidaten (z. B. Phasenlagen) samt Punktierungs-, Bit- und Bytelage; danach
    verarbeitet der Aufruf fortlaufend Bits der gefundenen Lage. `verloren` meldet Synchronverlust."""

    def __init__(self, rate_code: str, stand: DatvStand):
        self.rate_code, self.stand = rate_code, stand
        self._ausg = ausgabetabelle()
        px, py = PUNKTIERUNG[rate_code]
        self._je_block = sum(c == "1" for c in px + py)
        self.neu()

    def neu(self) -> None:
        self.schluessel = None
        self.verloren = False
        self._invert = 0
        self._seriell = np.zeros(0, np.int8)
        self._vit = None
        self._bits = np.zeros(0, np.uint8)
        self._ueberspringen = 0
        self._bits_weg = 0
        self._entsch = None
        self._roh = np.zeros(0, np.uint8)
        self._verz = Entschachteler._VERZ
        self._gruppe: list[tuple[np.ndarray, bool]] = []
        self._gruppe_lage = None
        self._ohne_sync = 0

    def akquise(self, kandidaten: Iterable[tuple[object, np.ndarray]]) -> bool:
        """Kandidaten (Schlüssel, weiche Werte ab Probenbeginn); bei Erfolg ist `schluessel` gesetzt und der
        Rückweg erwartet als Nächstes dieselben Werte ab Probenbeginn."""
        for schluessel, ser in kandidaten:
            for o in range(self._je_block):
                r = ser[o:]
                r = r[: len(r) // 2 * 2]
                x, y = _entpunktieren(r[0::2], r[1::2], self.rate_code, leer=0)
                bits = nativ.viterbi_block(x, y, self._ausg)
                for bv in range(8):
                    daten = np.packbits(bits[bv:][: (len(bits) - bv) // 8 * 8]).tobytes()
                    ob = _sync_suchen(daten)
                    if ob is None:
                        continue
                    self.neu()
                    # 180° invertiert alle Bits (Code mit ungerader Abgriffzahl) – 0x47 wird zu 0xB8;
                    # richtig gepolt ist nur jedes 8. Sync-Byte 0xB8
                    self._invert = int(daten[ob::RS_N].count(0xB8) > daten[ob::RS_N].count(SYNC))
                    self.schluessel = schluessel
                    self._vit = nativ.ViterbiStrom(self._ausg, 256)
                    self._ueberspringen = o
                    self._bits_weg = bv + 8 * ob
                    self._entsch = Entschachteler()
                    self.stand.akquisen += 1
                    self.stand.sync = True
                    return True
        return False

    def __call__(self, ser_neu: np.ndarray) -> list[bytes]:
        ser = np.concatenate([self._seriell, ser_neu])
        if self._ueberspringen:
            weg = min(self._ueberspringen, len(ser))
            ser, self._ueberspringen = ser[weg:], self._ueberspringen - weg
        nutz = len(ser) // (2 * self._je_block) * (2 * self._je_block)
        self._seriell = ser[nutz:]
        ser = -ser[:nutz] if self._invert else ser[:nutz]
        x, y = _entpunktieren(ser[0::2], ser[1::2], self.rate_code, leer=0)
        bits = np.concatenate([self._bits, self._vit(x, y)])
        if self._bits_weg:
            weg = min(self._bits_weg, len(bits))
            bits, self._bits_weg = bits[weg:], self._bits_weg - weg
        n8 = len(bits) // 8 * 8
        self._bits = bits[n8:]
        daten = self._entsch(np.packbits(bits[:n8]))
        if self._verz:
            weg = min(self._verz, len(daten))
            daten, self._verz = daten[weg:], self._verz - weg
        self._roh = np.concatenate([self._roh, daten])
        n = len(self._roh) // RS_N
        bloecke, self._roh = self._roh[: n * RS_N].reshape(n, RS_N), self._roh[n * RS_N:]
        return self._pakete(bloecke)

    def _pakete(self, bloecke: np.ndarray) -> list[bytes]:
        aus: list[bytes] = []
        for blk in bloecke:
            roh = blk.tobytes()
            w, k = nativ.rs_dekodieren(roh)
            ok = w is not None
            p = np.frombuffer((w if ok else roh)[:TS], np.uint8).copy()
            self.stand.pakete += 1
            if ok:
                self.stand.korrigiert += k
            else:
                self.stand.fehlerhaft += 1
            if ok and p[0] in (SYNC, 0xB8):
                self._ohne_sync = 0
                if p[0] == 0xB8:
                    self._gruppe_lage = 0
            else:
                self._ohne_sync += 1
                if self._ohne_sync >= _VERLUST:
                    self.verloren = True
                    self.stand.sync = False
                    return aus
            if self._gruppe_lage is None:
                continue                                    # Gruppenanfang noch nicht gesehen
            if self._gruppe_lage == 0 and self._gruppe:
                aus += self._gruppe_ausgeben()
            self._gruppe.append((p, ok))
            self._gruppe_lage = (self._gruppe_lage + 1) % 8
            if len(self._gruppe) == 8:
                aus += self._gruppe_ausgeben()
        return aus

    def _gruppe_ausgeben(self) -> list[bytes]:
        aus = []
        for i, (p, ok) in enumerate(self._gruppe):
            q = p ^ _MASKE[i * TS:(i + 1) * TS]
            q[0] = SYNC
            if not ok:
                q[1] |= 0x80                                # transport_error_indicator
            aus.append(q.tobytes())
        self._gruppe = []
        return aus


def ablage_aus_linie(s: np.ndarray, rate: float, potenz: int) -> float | None:
    """Trägerablage aus der Spektrallinie von s^potenz; None ohne deutliche Linie (nur Rauschen)."""
    blk = s / (np.sqrt(np.mean(np.abs(s) ** 2)) + 1e-12)
    sp = np.abs(np.fft.fft(blk ** potenz)) ** 2
    spitze = int(np.argmax(sp))
    if sp[spitze] < _LINIE * np.mean(sp):
        return None
    return float(np.fft.fftfreq(len(blk), 1 / rate)[spitze] / potenz)


class DvbsStrom:
    def __init__(self, rate: float, symbolrate: float, ablage_hz: float = 0.0, rate_code: str = "1/2"):
        self.rate, self.symbolrate, self.ablage, self.rate_code = rate, symbolrate, ablage_hz, rate_code
        self.stand = DatvStand()
        self._vor = Symbolvorstufe(rate, symbolrate, ablage_hz)
        self._fec = FecRueckweg(rate_code, self.stand)
        self._zuruecksetzen()

    def _zuruecksetzen(self) -> None:
        self._vor.neu()
        self._fec.neu()
        self._vorrat: list[np.ndarray] = []   # Symbole vor der Ablageschätzung
        self._df = None                       # grobe Ablage (Hz)
        self._n = 0                           # Symbolzähler für die grobe Korrektur
        self._pll = [0.0, 0.0]
        self._sym: list[np.ndarray] = []      # Symbole während der Akquise
        self.stand.sync = False

    def __call__(self, iq: np.ndarray) -> list[bytes]:
        aus: list[bytes] = []
        for s in self._vor(iq):
            if self._df is None:
                self._vorrat.append(s)
                if sum(len(v) for v in self._vorrat) < _LINIE_SYM:
                    continue
                alle = np.concatenate(self._vorrat)
                self._vorrat = []
                self._df = ablage_aus_linie(alle[-_LINIE_SYM:], self.symbolrate, 4)
                if self._df is None:
                    continue                                # nur Rauschen: weiter sammeln
                teile = [alle[i:i + _ABSCHNITT] for i in range(0, len(alle), _ABSCHNITT)]
            else:
                teile = [s]
            for b in teile:
                aus += self._abschnitt(b)
        return aus

    def _abschnitt(self, s: np.ndarray) -> list[bytes]:
        k = self._n + np.arange(len(s))
        self._n += len(s)
        s = s * np.exp(-2j * np.pi * self._df * k / self.symbolrate)
        s = s / (np.sqrt(np.mean(np.abs(s) ** 2)) + 1e-12)
        s = qpsk_pll(s, self._pll)
        ideal = (np.sign(s.real) + 1j * np.sign(s.imag)) / np.sqrt(2)
        st = s / (np.mean(np.abs(s)) + 1e-12)
        self.stand.mer(float(10 * np.log10(1 / (np.mean(np.abs(st - ideal) ** 2) + 1e-12))))
        self.stand.ablage_hz = self.ablage + self._df + self._pll[1] * self.symbolrate / (2 * np.pi)
        if self._fec.schluessel is None:
            self._sym.append(s)
            if sum(len(x) for x in self._sym) < _PROBE:
                return []
            probe = np.concatenate(self._sym)[-_PROBE:]
            self._sym = []
            if not self._fec.akquise((((sp, dr), _weich(probe, sp, dr))
                                      for sp in (False, True) for dr in range(4))):
                self._df, self._pll = None, [0.0, 0.0]      # Ablage auf frischen Daten neu schätzen
                return []
            s = probe
        sp, dr = self._fec.schluessel
        aus = self._fec(_weich(s, sp, dr))
        if self._fec.verloren:
            self._zuruecksetzen()
        return aus


def _weich(s: np.ndarray, spiegel: bool, dreh: int) -> np.ndarray:
    """QPSK-Symbole (Effektivwert 1) → weiche Werte I, Q, I, Q … (positiv = Bit 0), ±127 begrenzt."""
    v = (np.conj(s) if spiegel else s) * (1j ** dreh)
    w = np.empty(2 * len(v))
    w[0::2], w[1::2] = v.real, v.imag
    return np.clip(np.round(w * _SKALA_QPSK), -127, 127).astype(np.int8)
