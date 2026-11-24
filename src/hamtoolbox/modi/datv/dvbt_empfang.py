"""DVB-T-Empfang einer Aufnahme (offline, 2k, nicht hierarchisch) – Prüfempfänger für die Senderkette.

1. Mischen, auf 8/7 · Kanal umtasten.
2. Symbolbeginn und Bruchteil der Frequenzablage aus der Korrelation des Schutzintervalls (zyklisches Präfix).
3. FFT je Symbol; Lage im Streupilotmuster (l mod 4) aus der Korrelation mit der Pilotfolge w_k.
4. Kanalschätzung aus Dauer- und Streupiloten (lineare Interpolation über die Träger), Entzerrung.
5. Datenzellen → Symbolentschachtelung → harte Entscheidung → Bitentschachtelung → Viterbi →
   Forney-Entschachtelung → RS-Prüfung → Entwürfelung (Suche wie beim DVB-S-Prüfempfänger).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

from hamtoolbox.modi.datv import dvbt
from hamtoolbox.modi.datv.dvbs import I_VERSCH, M_VERSCH, RS_N, Verschachteler, entwuerfeln, rs_dekodieren, viterbi
from hamtoolbox.modi.datv.empfang import _sync_suchen


@dataclass
class DvbtErgebnis:
    pakete: list[bytes]
    traeger_hz: float
    mer_db: float
    symbole: int


def _symbolbeginn(z: np.ndarray, n: int, g: int) -> tuple[int, float]:
    """Beginn eines Symbols (Index des Präfixes) und Phase der Präfix-Korrelation."""
    beginn, phase, _ = symbolbeginn(z, n, g)
    return beginn, phase


def symbolbeginn(z: np.ndarray, n: int, g: int, max_symbole: int = 40) -> tuple[int, float, float]:
    """Wie `_symbolbeginn`, dazu die Güte (mittlere normierte Präfix-Korrelation, 0 … 1)."""
    lang = n + g
    m = min(len(z) - lang - n, max_symbole * lang)
    prod = z[:m + g] * np.conj(z[n:n + m + g])
    kum = np.concatenate([[0], np.cumsum(prod)])
    korr = kum[g:g + m] - kum[:m]
    energie = np.concatenate([[0], np.cumsum(np.abs(z[:m + n + g]) ** 2)])
    norm = (energie[g:g + m] - energie[:m] + energie[n + g:n + g + m] - energie[n:n + m]) / 2 + 1e-12
    metrik = np.abs(korr) / norm
    # über mehrere Symbole falten (Periode = Symbollänge)
    k = m // lang
    gefaltet = metrik[:k * lang].reshape(k, lang).sum(axis=0)
    beginn = int(np.argmax(gefaltet))
    phase = float(np.angle(np.sum(korr[beginn::lang][:k])))
    return beginn, phase, float(gefaltet[beginn] / k)


class SymbolAuswertung:
    """Ein OFDM-Symbol (n Samples Nutzzeit, frequenzkorrigiert) → Kanalbits (seriell, vor dem Viterbi),
    dazu Fehler- und Signalleistung der Zellen für die MER.

    `weich=True`: statt harter Bits weiche Werte (int8, positiv = Bit 0) aus Max-Log-LLR je Bit, gewichtet mit
    |H|² des Trägers (Kanalgüte), mit gleitender Skala auf mittleren Betrag ≈ 32 gebracht."""

    def __init__(self, par: dvbt.DvbtParameter, weich: bool = False):
        self.weich = weich
        self._skala: float | None = None
        self.n = dvbt.N_FFT
        self.k = np.arange(dvbt.K_MAX + 1)
        self.bins = (self.k - dvbt.K_MAX // 2) % self.n
        self.w = 4 / 3 * 2 * (0.5 - dvbt.pilotfolge().astype(float))
        self.cp = np.array(dvbt.CPILOTEN)
        self.hilfs = dvbt.DvbtModulator(par)
        self.punkte = dvbt.konstellation(par.modulation)
        self.h = dvbt.symbol_permutation()
        self.v = v = par.v
        self.perm = [((i % v) // (v // 2)) + 2 * (i % (v // 2)) for i in range(v)]
        # Bitentschachtelung vorberechnet: Ausgang (Block, j, kk) = Bit (v−1−perm[kk]) der Zelle
        # (j − Versatz[perm[kk]]) mod 126 desselben Blocks
        j = np.arange(126)
        self._bit_idx = np.array([(j - dvbt._BIT_VERSATZ[self.perm[kk]]) % 126 for kk in range(v)])
        self._bit_shift = np.array([v - 1 - self.perm[kk] for kk in range(v)])[:, None]
        self._perm_spalte = np.array(self.perm)[:, None]
        i = np.arange(len(self.punkte))
        self._eins = [((i >> (v - 1 - e)) & 1).astype(bool) for e in range(v)]   # Bit e (MSB zuerst) = 1
        self._achsen = self._achsen_trennen()
        self._c = self._c_tabellen() if weich else None

    def lage(self, tr: np.ndarray) -> np.ndarray:
        """Maß je Lage im Streupilotmuster (l mod 4): differentielle Korrelation benachbarter Streupiloten –
        unempfindlich gegen Kanal- und Zeitversatzphase (die direkte Summe löscht sich dabei teilweise aus)."""
        werte = np.zeros(4)
        for l4 in range(4):
            p = tr[3 * l4::12] * self.w[3 * l4::12]
            werte[l4] = np.abs(np.sum(p[1:] * np.conj(p[:-1])))
        return werte

    def _achsen_trennen(self) -> list | None:
        """Je Bit: (Achse 0 = I / 1 = Q, Stufen, Maske „Bit = 1“ je Stufe), wenn das Bit nur von einer Achse
        abhängt (quadratisches QAM mit Gray je Achse, wie bei DVB-T); sonst None (dann über alle Punkte)."""
        aus = []
        for eins in self._eins:
            for achse, koord in ((0, self.punkte.real), (1, self.punkte.imag)):
                stufen = np.unique(np.round(koord, 9))
                werte = [set(eins[np.isclose(koord, s)]) for s in stufen]
                if all(len(w) == 1 for w in werte):
                    aus.append((achse, stufen, np.array([w.pop() for w in werte])))
                    break
            else:
                return None
        return aus

    def _c_tabellen(self) -> dict | None:
        """Tabellen für die Zellauswertung im C-Kern (nur bei trennbaren Achsen und vorhandenem Kern)."""
        from hamtoolbox.modi.datv import nativ
        if self._achsen is None or not nativ.verfuegbar():
            return None
        v, nlev = self.v, max(len(s) for _, s, _ in self._achsen)
        stufen = np.zeros((v, nlev), np.float32)
        eins = np.zeros((v, nlev), np.uint8)
        for e, (_, s, m) in enumerate(self._achsen):
            stufen[e, :len(s)], eins[e, :len(s)] = s, m
            stufen[e, len(s):] = s[-1]                      # Auffüllen mit einer vorhandenen Stufe
            eins[e, len(s):] = m[-1]
        nc = dvbt.DATEN_JE_SYMBOL
        return dict(achse=np.array([a for a, _, _ in self._achsen], np.int8), stufen=stufen.ravel(),
                    eins=eins.ravel(), nlev=nlev, h=np.ascontiguousarray(self.h, np.int32),
                    bit_idx=np.ascontiguousarray(self._bit_idx, np.int32).ravel(),
                    perm=np.array(self.perm, np.int32), llr=np.zeros(nc * v, np.float32),
                    lw=np.zeros(nc * v, np.float32), aus=np.zeros(nc * v, np.float32))

    def _weich_c(self, zellen: np.ndarray, gewicht: np.ndarray, l4: int) -> tuple[np.ndarray, float, float]:
        from hamtoolbox.modi.datv import nativ
        c = self._c
        f, l = nativ.dvbt_weich(zellen, gewicht, self.v, c, l4 % 2)
        w = c["aus"]
        m = float(np.mean(np.abs(w))) + 1e-12
        self._skala = m if self._skala is None else 0.9 * self._skala + 0.1 * m
        return np.clip(np.round(w * (32 / self._skala)), -127, 127).astype(np.int8), f, l

    def _weich(self, zellen: np.ndarray, gewicht: np.ndarray, l4: int) -> np.ndarray:
        """Max-Log-LLR je Bit, |H|²-gewichtet, entschachtelt und auf int8 gebracht."""
        llr = np.empty((len(zellen), self.v))
        if self._achsen is not None:
            koord = (zellen.real, zellen.imag)
            for e, (achse, stufen, eins) in enumerate(self._achsen):
                d2 = (koord[achse][:, None] - stufen[None, :]) ** 2
                llr[:, e] = d2[:, eins].min(axis=1) - d2[:, ~eins].min(axis=1)
        else:
            d2 = np.abs(zellen[:, None] - self.punkte[None, :]) ** 2
            for e, eins in enumerate(self._eins):
                llr[:, e] = d2[:, eins].min(axis=1) - d2[:, ~eins].min(axis=1)
        llr *= gewicht[:, None]
        if l4 % 2 == 0:
            lw = llr[self.h]
        else:
            lw = np.empty_like(llr)
            lw[self.h] = llr
        sel = lw.reshape(-1, 126, self.v)[:, self._bit_idx, self._perm_spalte]     # (Block, kk, j)
        w = sel.transpose(0, 2, 1).ravel()
        m = float(np.mean(np.abs(w))) + 1e-12
        self._skala = m if self._skala is None else 0.9 * self._skala + 0.1 * m
        return np.clip(np.round(w * (32 / self._skala)), -127, 127).astype(np.int8)

    def __call__(self, nutz: np.ndarray, erwartet: int | None = None) -> tuple[np.ndarray, float, float]:
        """`erwartet`: vorhergesagte Lage im Streupilotmuster; gilt, solange ihr Maß nicht deutlich (< ½)
        hinter dem besten zurückbleibt."""
        k, w, v, perm = self.k, self.w, self.v, self.perm
        spek = np.fft.fft(nutz) / np.sqrt(self.n)
        tr = spek[self.bins] / 0.3
        werte = self.lage(tr)
        l4 = int(np.argmax(werte))
        if erwartet is not None and werte[erwartet] >= 0.5 * werte[l4]:
            l4 = erwartet
        self.l4 = l4
        sp = np.arange(3 * l4, dvbt.K_MAX + 1, 12)
        pil = np.union1d(sp, self.cp)
        hk = tr[pil] / w[pil]
        kanal = np.interp(k, pil, hk.real) + 1j * np.interp(k, pil, hk.imag)
        gl = tr / kanal
        zellen = gl[self.hilfs._daten_traeger[l4]]
        if self.weich and self._c is not None:
            return self._weich_c(zellen, np.abs(kanal[self.hilfs._daten_traeger[l4]]) ** 2, l4)
        punkte = self.punkte
        idx = np.argmin(np.abs(zellen[:, None] - punkte[None, :]), axis=1)
        fehler = float(np.mean(np.abs(zellen - punkte[idx]) ** 2))
        leistung = float(np.mean(np.abs(punkte[idx]) ** 2))
        # Parität des Symbols aus l mod 4 (l gerade ⇔ l4 gerade)
        if l4 % 2 == 0:
            xw = idx[self.h]
        else:
            xw = np.empty_like(idx)
            xw[self.h] = idx
        if self.weich:
            return self._weich(zellen, np.abs(kanal[self.hilfs._daten_traeger[l4]]) ** 2, l4), fehler, leistung
        w126 = xw.reshape(-1, 126)
        sel = (w126[:, self._bit_idx] >> self._bit_shift) & 1          # (Block, kk, j)
        bits = sel.transpose(0, 2, 1).astype(np.uint8).ravel()
        return bits, fehler, leistung


def empfangen(x: np.ndarray, rate: float, signal_hz_rel: float, par: dvbt.DvbtParameter) -> DvbtErgebnis | None:
    n = dvbt.N_FFT
    z_, n_ = (int(v) for v in par.schutz.split("/"))
    g = n * z_ // n_
    lang = n + g
    fs = par.rate
    t = np.arange(len(x)) / rate
    y = x * np.exp(-2j * np.pi * signal_hz_rel * t)
    from fractions import Fraction
    fr = Fraction(fs / rate).limit_denominator(1000)
    y = signal.resample_poly(y, fr.numerator, fr.denominator)
    beginn, phase = _symbolbeginn(y, n, g)
    df = -phase * fs / (2 * np.pi * n)            # Bruchteil der Trägerablage
    y = y * np.exp(-2j * np.pi * df * np.arange(len(y)) / fs)
    sa = SymbolAuswertung(par)
    bits, fehler, leistung = [], [], []
    s0 = beginn + g                                # Beginn der Nutzzeit des ersten Symbols
    n_sym = (len(y) - s0 - n) // lang
    for s in range(n_sym):
        a = s0 + s * lang
        b, f, l = sa(y[a:a + n])
        bits.append(b)
        fehler.append(f)
        leistung.append(l)
    if not bits:
        return None
    mer = float(10 * np.log10(np.median(leistung) / (np.median(fehler) + 1e-12)))   # Median: Ausreißer-Symbole
    strom = np.concatenate(bits)
    # Lage im Punktierungsmuster und Bitversatz unbekannt: ausprobieren
    from hamtoolbox.modi.datv.dvbs import PUNKTIERUNG
    px, py = PUNKTIERUNG[par.coderate]
    periode = sum(c == "1" for c in px + py)
    for o in range(periode):
        probe = strom[o:o + 40_000]
        probe = probe[: len(probe) // 2 * 2]
        dek = viterbi(probe[0::2], probe[1::2], par.coderate)
        for bv in range(8):
            daten = np.packbits(dek[bv:][: (len(dek) - bv) // 8 * 8]).tobytes()
            off = _sync_suchen(daten)
            if off is None:
                continue
            rest = strom[o:]
            rest = rest[: len(rest) // 2 * 2]
            dek = viterbi(rest[0::2], rest[1::2], par.coderate)
            daten = np.packbits(dek[bv:][: (len(dek) - bv) // 8 * 8]).tobytes()[off:]
            ent = Verschachteler(entschachteln=True)(daten)[(I_VERSCH - 1) * M_VERSCH * I_VERSCH:]
            pakete = []
            for i in range(len(ent) // RS_N):
                blk = ent[i * RS_N:(i + 1) * RS_N]
                pakete.append(rs_dekodieren(blk))
            start = next((i for i, p in enumerate(pakete) if p is not None and p[0] == 0xB8), None)
            if start is None:
                continue
            gut = []
            for gi in range(start, len(pakete) - 7, 8):
                gruppe = pakete[gi:gi + 8]
                if all(p is not None for p in gruppe):
                    gut += entwuerfeln(gruppe)
            return DvbtErgebnis(gut, df, mer, n_sym)
    return DvbtErgebnis([], df, mer, n_sym)
