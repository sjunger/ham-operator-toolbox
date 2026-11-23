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
from hamtoolbox.modi.datv.dvbs import I_VERSCH, M_VERSCH, RS_N, TS, Verschachteler, entwuerfeln, rs_syndrom_null, viterbi
from hamtoolbox.modi.datv.empfang import _sync_suchen


@dataclass
class DvbtErgebnis:
    pakete: list[bytes]
    traeger_hz: float
    mer_db: float
    symbole: int


def _symbolbeginn(z: np.ndarray, n: int, g: int) -> tuple[int, float]:
    """Beginn eines Symbols (Index des Präfixes) und Phase der Präfix-Korrelation."""
    lang = n + g
    m = min(len(z) - lang - n, 40 * lang)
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
    return beginn, phase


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
    k = np.arange(dvbt.K_MAX + 1)
    bins = (k - dvbt.K_MAX // 2) % n
    w = 4 / 3 * 2 * (0.5 - dvbt.pilotfolge().astype(float))
    cp = np.array(dvbt.CPILOTEN)
    hilfs = dvbt.DvbtModulator(par)
    punkte = dvbt.konstellation(par.modulation)
    h = dvbt.symbol_permutation()
    v = par.v
    perm = [((i % v) // (v // 2)) + 2 * (i % (v // 2)) for i in range(v)]
    bits, fehler, leistung = [], [], []
    s0 = beginn + g                                # Beginn der Nutzzeit des ersten Symbols
    n_sym = (len(y) - s0 - n) // lang
    for s in range(n_sym):
        a = s0 + s * lang
        spek = np.fft.fft(y[a:a + n]) / np.sqrt(n)
        tr = spek[bins] / 0.3
        # Lage im Streupilotmuster
        werte = [np.abs(np.sum(tr[3 * l4::12] * w[3 * l4::12])) for l4 in range(4)]
        l4 = int(np.argmax(werte))
        sp = np.arange(3 * l4, dvbt.K_MAX + 1, 12)
        pil = np.union1d(sp, cp)
        hk = tr[pil] / w[pil]
        kanal = np.interp(k, pil, hk.real) + 1j * np.interp(k, pil, hk.imag)
        gl = tr / kanal
        zellen = gl[hilfs._daten_traeger[l4]]
        idx = np.argmin(np.abs(zellen[:, None] - punkte[None, :]), axis=1)
        fehler.append(np.mean(np.abs(zellen - punkte[idx]) ** 2))
        leistung.append(np.mean(np.abs(punkte[idx]) ** 2))
        # Parität des Symbols aus l mod 4 (l gerade ⇔ l4 gerade)
        if l4 % 2 == 0:
            xw = idx[h]
        else:
            xw = np.empty_like(idx)
            xw[h] = idx
        for blk in range(dvbt.DATEN_JE_SYMBOL // 126):
            ww = xw[blk * 126:(blk + 1) * 126]
            b = np.zeros((v, 126), np.uint8)
            for e in range(v):
                b[e][(np.arange(126) + dvbt._BIT_VERSATZ[e]) % 126] = (ww >> (v - 1 - e)) & 1
            gg = np.zeros((126, v), np.uint8)
            for kk in range(v):
                gg[:, kk] = b[perm[kk]]
            bits.append(gg.ravel())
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
                pakete.append(blk[:TS] if rs_syndrom_null(blk) else None)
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
