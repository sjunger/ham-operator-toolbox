"""DVB-S-Empfang einer Aufnahme (offline): Synchronisation und Rückweg bis zum Transportstrom.

Für Prüfungen der Senderkette über Hardware (HackRF → Kabel → HackRF). Ablauf:
1. Mischen, auf 4 Samples je Symbol umtasten, signalangepasstes RRC-Filter.
2. Grobe Trägerablage aus der 4. Potenz (QPSK-Modulation verschwindet, Linie bei 4·Δf).
3. Symboltakt: je Abschnitt die Abtastphase mit der größten Energie (kurze Aufnahmen, kleine Taktablage).
4. Feine Trägernachführung: entscheidungsgestützte PLL 2. Ordnung.
5. Phasen-Mehrdeutigkeit (4 Drehungen, Spiegelung): Viterbi + Suche nach dem Sync-Muster im
   verschachtelten Strom (Sync-Bytes laufen unverzögert durch Zweig 0, also alle 204 Byte), dann
   Entschachtelung, RS-Prüfung und Entwürfelung.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

from hamtoolbox.modi.datv.dvbs import (I_VERSCH, M_VERSCH, RS_N, TS, Verschachteler, entwuerfeln, rrc,
                                    rs_dekodieren, viterbi)


@dataclass
class DvbsErgebnis:
    pakete: list[bytes]
    traeger_hz: float
    drehung: int
    gespiegelt: bool
    mer_db: float


def qpsk_pll(s: np.ndarray, zustand: list[float] | None = None) -> np.ndarray:
    """Entscheidungsgestützte PLL 2. Ordnung (C-Kern, sonst Python); `zustand` = [Phase, Frequenz]."""
    from hamtoolbox.modi.datv import nativ
    zustand = [0.0, 0.0] if zustand is None else zustand
    if nativ.verfuegbar():
        return nativ.qpsk_pll(s, zustand)
    phase, freq = zustand
    aus = np.empty(len(s), np.complex128)
    for i, v in enumerate(s):
        w = v * np.exp(-1j * phase)
        aus[i] = w
        d = (np.sign(w.real) + 1j * np.sign(w.imag)) / np.sqrt(2)
        fehler = np.angle(w * np.conj(d))
        freq += 1e-4 * fehler
        phase += freq + 0.02 * fehler
    zustand[0], zustand[1] = phase, freq
    return aus


def _sync_suchen(daten: bytes) -> int | None:
    """Byteversatz, ab dem jedes 204. Byte ein Sync-Byte (0x47/0xB8) ist (mindestens 8-mal, alle)."""
    for o in range(RS_N):
        werte = daten[o::RS_N][:40]
        if len(werte) >= 8 and all(b in (0x47, 0xB8) for b in werte):
            return o
    return None


def empfangen(x: np.ndarray, rate: float, symbolrate: float, ablage_hz: float, rate_code: str = "1/2",
              max_symbole: int = 120_000) -> DvbsErgebnis | None:
    t = np.arange(len(x)) / rate
    z = x * np.exp(-2j * np.pi * ablage_hz * t)
    sps = 4
    n_neu = int(round(len(z) * sps * symbolrate / rate))
    z = signal.resample(z, n_neu) if len(z) < 4_000_000 else signal.resample_poly(z, int(sps * symbolrate),
                                                                                    int(rate))
    h = rrc(0.35, sps)
    z = np.convolve(z, h, mode="same")
    z = z / (np.sqrt(np.mean(np.abs(z) ** 2)) + 1e-12)
    # grobe Trägerablage aus z^4
    n = 1 << int(np.log2(min(len(z), 1 << 20)))
    s4 = np.abs(np.fft.fft(z[:n] ** 4)) ** 2
    f = np.fft.fftfreq(n, 1 / (sps * symbolrate))
    df = f[int(np.argmax(s4))] / 4
    z = z * np.exp(-2j * np.pi * df * np.arange(len(z)) / (sps * symbolrate))
    # Symboltakt abschnittsweise
    abschnitt = 2048 * sps
    sym = []
    for a in range(0, len(z) - abschnitt, abschnitt):
        blk = z[a:a + abschnitt]
        e = [np.mean(np.abs(blk[p::sps]) ** 2) for p in range(sps)]
        sym.append(blk[int(np.argmax(e))::sps])
    s = np.concatenate(sym)[:max_symbole]
    # feine Trägernachführung (PLL)
    aus = qpsk_pll(s)
    s = aus / (np.mean(np.abs(aus)) + 1e-12)
    ideal = (np.sign(s.real) + 1j * np.sign(s.imag)) / np.sqrt(2)
    mer = float(10 * np.log10(np.mean(np.abs(ideal) ** 2) / (np.mean(np.abs(s - ideal) ** 2) + 1e-12)))
    for spiegel in (False, True):
        for dreh in range(4):
            v = (np.conj(s) if spiegel else s) * (1j ** dreh)
            i_b = (v.real < 0).astype(np.uint8)
            q_b = (v.imag < 0).astype(np.uint8)
            probe = 20_000
            bits = viterbi(i_b[:probe], q_b[:probe], rate_code)
            for bv in range(8):
                daten = np.packbits(bits[bv:][: (len(bits) - bv) // 8 * 8]).tobytes()
                o = _sync_suchen(daten)
                if o is None:
                    continue
                # gefunden: ganze Aufnahme dekodieren
                bits = viterbi(i_b, q_b, rate_code)
                daten = np.packbits(bits[bv:][: (len(bits) - bv) // 8 * 8]).tobytes()[o:]
                ent = Verschachteler(entschachteln=True)(daten)[(I_VERSCH - 1) * M_VERSCH * I_VERSCH:]
                pakete = []
                for k in range(len(ent) // RS_N):
                    blk = ent[k * RS_N:(k + 1) * RS_N]
                    pakete.append(rs_dekodieren(blk))
                # Gruppenanfang (invertierter Sync 0xB8) suchen, dann entwürfeln
                start = next((k for k, p in enumerate(pakete) if p is not None and p[0] == 0xB8), None)
                if start is None:
                    continue
                gut = []
                for g in range(start, len(pakete) - 7, 8):
                    gruppe = pakete[g:g + 8]
                    if all(p is not None for p in gruppe):
                        gut += entwuerfeln(gruppe)
                return DvbsErgebnis(gut, df, dreh, spiegel, mer)
    return None
