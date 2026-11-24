"""DVB-S2-Empfang einer Aufnahme (offline, CCM, ein bekannter MODCOD) – Prüfempfänger für die Senderkette.

1. Mischen, auf 4 Samples je Symbol umtasten, RRC-Filter, Abtastphase je Abschnitt (größte Energie).
2. Rahmensuche: differentielle Korrelation mit dem bekannten PL-Kopf (SOF + PLS, π/2-BPSK) – unabhängig
   von der Trägerablage; die Rahmenlänge ist aus dem MODCOD bekannt.
3. Je Rahmen: Phase aus PL-Kopf und Pilotblöcken (lineare Interpolation), Gold-Entwürfelung, Piloten weg.
4. Weiche Entscheidungen (QPSK/8PSK, Max-Log), 8PSK-Bitentschachtelung rückgängig.
5. LDPC: normalisiertes Min-Sum (Flooding) über die Paritätsmatrix aus den Tabellen der Norm.
6. BCH nur geprüft (Divisionsrest), BB-Entwürfelung, BBHEADER-CRC, Nutzerpakete über SYNCD und die CRC-8
   jedes Pakets zurückgewinnen.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy import signal

from hamtoolbox.modi.datv import dvbs2 as s2
from hamtoolbox.modi.datv.dvbs import TS, rrc


@dataclass
class Dvbs2Ergebnis:
    pakete: list[bytes]
    rahmen: int
    rahmen_ok: int
    traeger_hz: float
    mer_db: float


@lru_cache(maxsize=None)
def _paritaetsmatrix(rate: str, kurz: bool) -> tuple[np.ndarray, np.ndarray, int, int]:
    """Kanten (Prüfknoten, Variable) der Paritätsmatrix: Informationsteil aus der Tabelle,
    Paritätsteil zweifach diagonal (Akkumulator)."""
    idx, adr, n_par = s2._ldpc_adressen(rate, kurz)
    n = 16200 if kurz else 64800
    k = n - n_par
    j = np.arange(n_par)
    pruef = np.concatenate([adr, j, j[1:]])
    var = np.concatenate([idx, k + j, k + j[1:] - 1])
    ordnung = np.argsort(pruef, kind="stable")
    return pruef[ordnung], var[ordnung], n, n_par


@lru_cache(maxsize=None)
def _kanten_c(rate: str, kurz: bool) -> tuple[np.ndarray, np.ndarray, int, int]:
    """Kanten für den C-Kern: Beginn je Prüfknoten (mit Endmarke) und Variable je Kante (int32)."""
    pruef, var, n, n_par = _paritaetsmatrix(rate, kurz)
    start = np.flatnonzero(np.r_[True, pruef[1:] != pruef[:-1]])
    return np.r_[start, len(pruef)].astype(np.int32), var.astype(np.int32), n, len(start)


def ldpc_dekodieren(llr: np.ndarray, rate: str, kurz: bool, iterationen: int = 40,
                    faktor: float = 0.75) -> tuple[np.ndarray, bool]:
    """Normalisiertes Min-Sum. llr > 0 ⇒ Bit 0. Liefert (harte Bits, Syndrom null). C-Kern, sonst Python."""
    from hamtoolbox.modi.datv import nativ
    if nativ.verfuegbar():
        start, var, n, n_pruef = _kanten_c(rate, kurz)
        return nativ.ldpc(llr, start, var, n_pruef, iterationen, faktor)
    return _ldpc_python(llr, rate, kurz, iterationen, faktor)


def _ldpc_python(llr: np.ndarray, rate: str, kurz: bool, iterationen: int = 40,
                 faktor: float = 0.75) -> tuple[np.ndarray, bool]:
    pruef, var, n, n_par = _paritaetsmatrix(rate, kurz)
    starts = np.flatnonzero(np.r_[True, pruef[1:] != pruef[:-1]])
    m_vc = llr[var].astype(np.float64)
    m_cv = np.zeros_like(m_vc)
    for _ in range(iterationen):
        # Prüfknoten: Vorzeichenprodukt und kleinstes/zweitkleinstes |m|
        a = np.abs(m_vc)
        sgn = np.where(m_vc < 0, -1.0, 1.0)
        prod = np.multiply.reduceat(sgn, starts)
        min1 = np.minimum.reduceat(a, starts)
        grp = np.repeat(np.arange(len(starts)), np.diff(np.r_[starts, len(a)]))
        ist_min = a == min1[grp]
        # zweitkleinstes: Minimum über die Gruppe ohne (erstes) Minimum
        a2 = np.where(ist_min, np.inf, a)
        min2 = np.minimum.reduceat(a2, starts)
        mehrfach = np.add.reduceat(ist_min.astype(np.int64), starts) > 1
        min2 = np.where(mehrfach, min1, min2)
        betrag = np.where(ist_min, min2[grp], min1[grp])
        m_cv = faktor * prod[grp] * sgn * betrag
        # Variablenknoten
        summe = llr.astype(np.float64).copy()
        np.add.at(summe, var, m_cv)
        hart = (summe < 0).astype(np.uint8)
        # Syndrom
        s = np.bitwise_xor.reduceat(hart[var], starts)
        if not s.any():
            return hart, True
        m_vc = summe[var] - m_cv
    return hart, False


def _kopf(par: s2.Dvbs2Parameter) -> np.ndarray:
    return s2.Dvbs2Modulator(par)._kopf


def _llr(sym: np.ndarray, modulation: str, sigma2: float) -> np.ndarray:
    if modulation == "QPSK":
        # QPSK: Bit0 → Vorzeichen I, Bit1 → Vorzeichen Q (0 ⇒ positiv)
        l = np.empty(2 * len(sym))
        l[0::2] = 2 * np.sqrt(2) * sym.real / sigma2
        l[1::2] = 2 * np.sqrt(2) * sym.imag / sigma2
        return l
    pkt = s2.PSK8
    d = np.abs(sym[:, None] - pkt[None, :]) ** 2 / sigma2
    l = np.empty((len(sym), 3))
    for b in range(3):
        maske = ((np.arange(8) >> (2 - b)) & 1).astype(bool)
        l[:, b] = np.min(d[:, maske], axis=1) - np.min(d[:, ~maske], axis=1)
    return l.ravel()


def _crc8_bits(bits: np.ndarray) -> int:
    return s2._crc8(np.packbits(bits))


def rahmen_dekodieren(r: np.ndarray, par: s2.Dvbs2Parameter) -> tuple[np.ndarray | None, float, float]:
    """Ein PL-Rahmen (Symbole ab Kopfbeginn, grob frequenzkorrigiert) → (BB-Rahmen-Bits nach Entwürfelung
    oder None, Rauschleistung σ², Phase des Kopfs). Phase aus Kopf und Pilotblöcken (linear interpoliert)."""
    lang = par.symbole_je_rahmen
    kopf = _kopf(par)
    n_daten = (16200 if par.kurz else 64800) // par.bits_je_symbol
    slots = n_daten // 90
    gold = s2._gold()
    kbch, nbch, tt = (s2.KURZ if par.kurz else s2.NORMAL)[par.coderate]
    pilot = (1 + 1j) / np.sqrt(2)
    kopfphase = float(np.angle(np.sum(r[:90] * np.conj(kopf))))
    stuetz_pos, stuetz_phase = [45.0], [kopfphase]
    daten = []
    pos = 90
    roh = r[90:lang] * np.conj(1j ** gold[:lang - 90])
    for j in range(slots):
        daten.append(np.arange(pos, pos + 90))
        pos += 90
        if par.piloten and (j + 1) % 16 == 0 and j < slots - 1:
            p = roh[pos - 90:pos - 90 + 36]
            stuetz_pos.append(pos + 18.0)
            stuetz_phase.append(np.angle(np.sum(p * np.conj(pilot))))
            pos += 36
    ph = np.unwrap(np.array(stuetz_phase))
    idx = np.concatenate(daten)
    phase = np.interp(idx, stuetz_pos, ph) if len(ph) > 1 else np.full(len(idx), ph[0])
    y = roh[idx - 90] * np.exp(-1j * phase)
    konst = s2.QPSK if par.modulation == "QPSK" else s2.PSK8
    naechst = konst[np.argmin(np.abs(y[:, None] - konst[None, :]), axis=1)]
    sigma2 = float(np.mean(np.abs(y - naechst) ** 2)) + 1e-6
    llr = _llr(y, par.modulation, sigma2)
    if par.modulation == "8PSK":
        zeilen = len(llr) // 3
        m = llr.reshape(zeilen, 3)
        if par.coderate == "3/5":
            m = m[:, ::-1]
        llr = m.T.ravel()
    hart, gut = ldpc_dekodieren(llr, par.coderate, par.kurz)
    if not gut:
        return None, sigma2, kopfphase
    return hart[:kbch] ^ s2._prbs(kbch), sigma2, kopfphase


def bb_pakete(bb: np.ndarray | None, rest: np.ndarray | None) -> tuple[list[bytes], np.ndarray | None]:
    """BB-Rahmen → TS-Pakete (über SYNCD); `rest` = angefangenes Paket aus dem vorigen Rahmen."""
    if bb is None:
        return [], None
    kopfb = np.packbits(bb[:80])
    if s2._crc8(kopfb[:9]) != kopfb[9]:
        return [], None
    dfl = int(kopfb[4]) << 8 | int(kopfb[5])
    syncd = int(kopfb[7]) << 8 | int(kopfb[8])
    feld = bb[80:80 + dfl]
    strom = feld[syncd:] if rest is None else np.concatenate([rest, feld])
    upl = TS * 8
    n_up = len(strom) // upl
    pakete = []
    for i in range(n_up):
        daten = np.packbits(strom[i * upl:(i + 1) * upl])
        daten[0] = 0x47                       # Byte 0 trägt die CRC-8 des vorigen Pakets
        pakete.append(bytes(daten))
    return pakete, strom[n_up * upl:]


def rahmen_suchen(s: np.ndarray, par: s2.Dvbs2Parameter, max_rahmen: int = 60
                  ) -> tuple[list[int], float] | None:
    """Rahmenbeginne (Symbolindex) und Trägerablage (Hz) in den Symbolen s; None, wenn s zu kurz ist."""
    kopf = _kopf(par)
    # differentielle Korrelation (frequenzunabhängig)
    d = s[1:] * np.conj(s[:-1])
    dk = kopf[1:] * np.conj(kopf[:-1])
    korr = np.abs(np.correlate(d, dk, mode="valid")) / len(dk)
    lang = par.symbole_je_rahmen
    if len(korr) < 2 * lang:
        return None
    k = len(korr) // lang
    gefaltet = korr[:k * lang].reshape(k, lang).sum(axis=0)
    start = int(np.argmax(gefaltet))
    # jeden Rahmenbeginn einzeln in ±4 Symbolen um die erwartete Lage suchen (Symbolschlupf durch
    # Taktunterschied zwischen Sender und Empfänger)
    rahmen_beginn = []
    b = start
    while b + lang < len(s) and len(rahmen_beginn) < max_rahmen:
        lo, hi = max(0, b - 4), min(len(korr), b + 5)
        b = lo + int(np.argmax(korr[lo:hi]))
        rahmen_beginn.append(b)
        b += lang
    # grobe Trägerablage: Phase der differentiellen Kopf-Korrelation (Drehung je Symbol, eindeutig bis ±SR/2)
    w = np.sum([np.sum(d[b:b + 89] * np.conj(dk)) for b in rahmen_beginn])
    df = float(np.angle(w)) / (2 * np.pi) * par.symbolrate
    # mittel: Phasendrehung zwischen aufeinanderfolgenden Pilotblöcken (Abstand 1476 Symbole)
    n_daten0 = (16200 if par.kurz else 64800) // par.bits_je_symbol
    if par.piloten and n_daten0 // 90 > 16:
        gold0 = s2._gold()
        pilot0 = (1 + 1j) / np.sqrt(2)
        diffs = []
        for b in rahmen_beginn[:20]:
            r0 = s[b:b + lang] * np.exp(-2j * np.pi * df * (np.arange(lang) + b) / par.symbolrate)
            roh0 = r0[90:] * np.conj(1j ** gold0[:lang - 90])
            phs, pos = [], 0
            for j in range(n_daten0 // 90):
                pos += 90
                if (j + 1) % 16 == 0 and j < n_daten0 // 90 - 1:
                    phs.append(np.sum(roh0[pos:pos + 36] * np.conj(pilot0)))
                    pos += 36
            diffs += [phs[i + 1] * np.conj(phs[i]) for i in range(len(phs) - 1)]
        if diffs:
            df += float(np.angle(np.sum(diffs))) / (2 * np.pi * (16 * 90 + 36)) * par.symbolrate
    # fein: Phasendrehung des Kopfs von Rahmen zu Rahmen nach der Grobkorrektur
    phasen = np.array([np.angle(np.sum(s[b:b + 90] * np.exp(-2j * np.pi * df * (np.arange(90) + b)
                                                            / par.symbolrate) * np.conj(kopf)))
                       for b in rahmen_beginn])
    if len(phasen) > 1:
        df += np.angle(np.mean(np.exp(1j * np.diff(phasen)))) / (2 * np.pi * lang) * par.symbolrate
    return rahmen_beginn, float(df)


def empfangen(x: np.ndarray, rate: float, ablage_hz: float, par: s2.Dvbs2Parameter,
              max_rahmen: int = 60) -> Dvbs2Ergebnis | None:
    sps = 4
    t = np.arange(len(x)) / rate
    z = x * np.exp(-2j * np.pi * ablage_hz * t)
    from fractions import Fraction
    fr = Fraction(sps * par.symbolrate / rate).limit_denominator(2000)
    z = signal.resample_poly(z, fr.numerator, fr.denominator)
    z = np.convolve(z, rrc(par.alpha, sps), mode="same")
    z = z / (np.sqrt(np.mean(np.abs(z) ** 2)) + 1e-12)
    abschnitt = 2048 * sps
    sym = []
    for a in range(0, len(z) - abschnitt, abschnitt):
        blk = z[a:a + abschnitt]
        e = [np.mean(np.abs(blk[p::sps]) ** 2) for p in range(sps)]
        sym.append(blk[int(np.argmax(e))::sps])
    s = np.concatenate(sym)
    gefunden = rahmen_suchen(s, par, max_rahmen)
    if gefunden is None:
        return None
    rahmen_beginn, df = gefunden
    lang = par.symbole_je_rahmen
    bitstrom = []
    fehler_mer, ok = [], 0
    for b in rahmen_beginn:
        r = s[b:b + lang] * np.exp(-2j * np.pi * df * (np.arange(lang) + b) / par.symbolrate)
        bb, sigma2, _ = rahmen_dekodieren(r, par)
        fehler_mer.append(sigma2)
        ok += bb is not None
        bitstrom.append(bb)
    pakete: list[bytes] = []
    rest = None
    for bb in bitstrom:
        neu, rest = bb_pakete(bb, rest)
        pakete += neu
    sigma = np.mean(fehler_mer) if fehler_mer else 1.0
    return Dvbs2Ergebnis(pakete, len(rahmen_beginn), ok, df, float(10 * np.log10(1 / sigma)))
