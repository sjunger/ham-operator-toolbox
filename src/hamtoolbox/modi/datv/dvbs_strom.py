"""DVB-S-Empfang fortlaufend: IQ-Blöcke beliebiger Länge hinein, MPEG-TS-Pakete (188 Byte) heraus.

Ablauf je Block (Zustand bleibt über Blockgrenzen erhalten):
1. Mischen (stetiger Oszillator), rational auf 4 Samples je Symbol umtasten, RRC-Filter.
2. Grobe Trägerablage aus der 4. Potenz (nur bei deutlicher Linie, nach jeder gescheiterten Akquise neu),
   danach entscheidungsgestützte PLL (C-Kern).
3. Symboltakt: je 2048 Symbole die beste Abtastphase in der Nähe der bisherigen (±1 Sample) –
   die Lage wird absolut weitergeführt, so geht bei Taktablage kein Symbol verloren.
4. Akquise: alle 8 Phasenlagen und Punktierungsphasen mit Viterbi probieren, bis alle 204 Byte ein
   Sync-Byte erscheint; danach nur noch die gefundene Lage (Viterbi fortlaufend, Tiefe 256).
5. Entschachtelung, RS-Korrektur (bis 8 Byte), Entwürfelung in Gruppen zu 8 Paketen.
   Nicht korrigierbare Pakete werden mit gesetztem Fehlerbit (TEI) weitergegeben.
6. Nach 64 Paketen ohne gültiges Sync-Byte in Folge: neue Akquise.

Braucht den C-Kern (native/bauen.sh): Viterbi fortlaufend und RS-Korrektur.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from scipy import signal

from hamtoolbox.modi.datv import nativ
from hamtoolbox.modi.datv.dvbs import (I_VERSCH, M_VERSCH, PUNKTIERUNG, RS_N, SYNC, TS, _PRBS, _entpunktieren,
                                    ausgabetabelle, rrc, viterbi)
from hamtoolbox.modi.datv.empfang import _sync_suchen, qpsk_pll

SPS = 4
_ABSCHNITT = 2048                 # Symbole je Taktentscheidung
_PROBE = 24_000                   # Symbole für die Akquise
_VERLUST = 64                     # Pakete ohne Sync in Folge → neue Akquise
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
class DvbsStand:
    sync: bool = False
    mer_db: float = 0.0
    ablage_hz: float = 0.0
    pakete: int = 0
    fehlerhaft: int = 0
    korrigiert: int = 0           # korrigierte Bytes insgesamt
    akquisen: int = 0


class DvbsStrom:
    def __init__(self, rate: float, symbolrate: float, ablage_hz: float = 0.0, rate_code: str = "1/2"):
        self.rate, self.symbolrate, self.ablage, self.rate_code = rate, symbolrate, ablage_hz, rate_code
        fr = Fraction(SPS * symbolrate / rate).limit_denominator(1000)
        self._umt = Umtaster(fr.numerator, fr.denominator)
        self._fs = rate * fr.numerator / fr.denominator          # tatsächliche Rate nach dem Umtasten
        self._h = rrc(0.35, SPS)
        self._zi = np.zeros(len(self._h) - 1, np.complex128)
        self._n_ein = 0
        self.stand = DvbsStand()
        self._ausg = ausgabetabelle()
        px, py = PUNKTIERUNG[rate_code]
        self._je_block = sum(c == "1" for c in px + py)
        self._zuruecksetzen()

    # --- Zustand der Rückgewinnung (bei Synchronverlust neu) --------------------------------------
    def _zuruecksetzen(self) -> None:
        self._z = np.zeros(0, np.complex128)
        self._pos = None                  # Abtastlage des nächsten Symbols in _z
        self._df = None                   # grobe Ablage (Hz) bei 4·SR
        self._nco = 0                     # Samplezähler für die grobe Korrektur
        self._pll = [0.0, 0.0]
        self._sym = []                    # Symbole während der Akquise
        self._lage = None                 # (spiegel, dreh, o_bit, bv, o_byte)
        self._seriell = np.zeros(0, np.uint8)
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
        self.stand.sync = False

    def __call__(self, iq: np.ndarray) -> list[bytes]:
        n = np.arange(len(iq)) + self._n_ein
        self._n_ein += len(iq)
        z = np.asarray(iq, np.complex128) * np.exp(-2j * np.pi * self.ablage * n / self.rate)
        z = self._umt(z)
        z, self._zi = signal.lfilter(self._h, 1.0, z, zi=self._zi)
        self._z = np.concatenate([self._z, z])
        return self._symbole()

    # --- Symbole ----------------------------------------------------------------------------------
    def _ablage_schaetzen(self) -> bool:
        """Grobe Trägerablage aus der Linie der 4. Potenz; False, wenn zu wenig Daten vorliegen."""
        while self._df is None:
            if len(self._z) < 1 << 16:
                return False
            blk = self._z[: 1 << 16]
            blk = blk / (np.sqrt(np.mean(np.abs(blk) ** 2)) + 1e-12)
            s4 = np.abs(np.fft.fft(blk ** 4)) ** 2
            spitze = int(np.argmax(s4))
            if s4[spitze] < _LINIE * np.mean(s4):
                self._z = self._z[1 << 15:]                 # keine Trägerlinie (nur Rauschen): weiterschieben
                self._nco += 1 << 15
                continue
            f = np.fft.fftfreq(len(blk), 1 / self._fs)
            self._df = float(f[spitze] / 4)
        return True

    def _symbole(self) -> list[bytes]:
        aus: list[bytes] = []
        lang = _ABSCHNITT * SPS
        while self._ablage_schaetzen():
            pos = self._pos if self._pos is not None else 1
            if len(self._z) < pos + lang + 2:
                break
            if self._pos is None:
                e = [np.mean(np.abs(self._z[p:p + lang:SPS]) ** 2) for p in range(SPS)]
                pos = int(np.argmax(e)) + SPS
            else:
                e = [np.mean(np.abs(self._z[pos + d:pos + d + lang:SPS]) ** 2) for d in (-1, 0, 1)]
                pos += int(np.argmax(e)) - 1
            s = self._z[pos:pos + lang:SPS]
            k = self._nco + SPS * np.arange(len(s)) + pos
            s = s * np.exp(-2j * np.pi * self._df * k / self._fs)
            s = s / (np.sqrt(np.mean(np.abs(s) ** 2)) + 1e-12)
            s = qpsk_pll(s, self._pll)
            ideal = (np.sign(s.real) + 1j * np.sign(s.imag)) / np.sqrt(2)
            st = s / (np.mean(np.abs(s)) + 1e-12)
            mer = float(10 * np.log10(1 / (np.mean(np.abs(st - ideal) ** 2) + 1e-12)))
            self.stand.mer_db = mer if self.stand.mer_db == 0 else 0.8 * self.stand.mer_db + 0.2 * mer
            self.stand.ablage_hz = self.ablage + self._df + self._pll[1] * self.symbolrate / (2 * np.pi)
            weiter = pos + lang - 1                         # ein Sample Vorlauf für den Vergleich mit −1
            self._nco += weiter
            self._z = self._z[weiter:]
            self._pos = 1
            aus += self._verarbeiten(s)
        return aus

    def _verarbeiten(self, s: np.ndarray) -> list[bytes]:
        if self._lage is None:
            self._sym.append(s)
            if sum(len(x) for x in self._sym) < _PROBE:
                return []
            alle = np.concatenate(self._sym)
            self._sym = []
            if not self._akquise(alle[-_PROBE:]):
                self._df, self._pll = None, [0.0, 0.0]       # Ablage auf frischen Daten neu schätzen
                return []
            return self._laufen(alle[-_PROBE:])
        return self._laufen(s)

    def _harte_bits(self, s: np.ndarray, spiegel: bool, dreh: int) -> np.ndarray:
        v = (np.conj(s) if spiegel else s) * (1j ** dreh)
        b = np.empty(2 * len(v), np.uint8)
        b[0::2], b[1::2] = v.real < 0, v.imag < 0
        return b

    def _akquise(self, s: np.ndarray) -> bool:
        for spiegel in (False, True):
            for dreh in range(4):
                ser = self._harte_bits(s, spiegel, dreh)
                for o in range(self._je_block):
                    r = ser[o:]
                    r = r[: len(r) // 2 * 2]
                    bits = viterbi(r[0::2], r[1::2], self.rate_code)
                    for bv in range(8):
                        daten = np.packbits(bits[bv:][: (len(bits) - bv) // 8 * 8]).tobytes()
                        ob = _sync_suchen(daten)
                        if ob is not None:
                            # 180° invertiert alle Bits (Code mit ungerader Abgriffzahl) – 0x47 wird zu 0xB8;
                            # richtig gepolt ist nur jedes 8. Sync-Byte 0xB8
                            if daten[ob::RS_N].count(0xB8) > daten[ob::RS_N].count(SYNC):
                                dreh = (dreh + 2) % 4
                            self._lage = (spiegel, dreh, o, bv, ob)
                            self._seriell = np.zeros(0, np.uint8)
                            self._vit = nativ.ViterbiStrom(self._ausg, 256)
                            self._ueberspringen = o
                            self._bits_weg = bv + 8 * ob
                            self._entsch = Entschachteler()
                            self.stand.akquisen += 1
                            self.stand.sync = True
                            return True
        return False

    def _laufen(self, s: np.ndarray) -> list[bytes]:
        spiegel, dreh, _, _, _ = self._lage
        ser = np.concatenate([self._seriell, self._harte_bits(s, spiegel, dreh)])
        if self._ueberspringen:
            weg = min(self._ueberspringen, len(ser))
            ser, self._ueberspringen = ser[weg:], self._ueberspringen - weg
        nutz = len(ser) // (2 * self._je_block) * (2 * self._je_block)
        self._seriell = ser[nutz:]
        ser = ser[:nutz]
        x, y = _entpunktieren(ser[0::2], ser[1::2], self.rate_code)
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
                    self._zuruecksetzen()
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


def rx_rate(symbolrate: float, mindest: float = 2.0e6) -> float:
    """Empfangsrate für den HackRF: ganzzahliges Vielfaches von 4·SR, mindestens `mindest`."""
    k = int(np.ceil(mindest / (SPS * symbolrate)))
    return k * SPS * symbolrate
