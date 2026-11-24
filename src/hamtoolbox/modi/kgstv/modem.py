"""KG-STV-Modem: phasenstetige FSK mit 1200 Baud um 1500 Hz.

MSK: Bit 0 = 1200 Hz, Bit 1 = 1800 Hz. 4-FSK: Bitpaar (höherwertiges zuerst) 00 = 1200, 01 = 1400,
10 = 1600, 11 = 1800 Hz; ungerade Bitzahl mit 0 aufgefüllt. Die Phase läuft über alle Abschnitte stetig
(wie im Original: Frequenz = 1500 + Stufe · 300 Hz, Stufe ±1 bzw. ±1, ±⅓).

Empfang: Mischen auf 1500 Hz, Tiefpass, Phasendifferenz über genau ein Symbol (10 Abtastwerte bei
12 kS/s). Bei phasenstetiger FSK ist sie an den Symbolgrenzen genau die gesendete Stufe:
MSK ±90°, 4-FSK ±30°/±90°. Sync-Suche über die Korrelation mit der Sync-Folge, Frequenzablage aus den
bekannten Bits von Sync und Kopf, dann Kopf (Viterbi, CRC) und Datenteil.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy import signal

from hamtoolbox.modi.kgstv import protokoll as p

RATE = 12_000
BAUD = 1200
SPS = RATE // BAUD          # 10 Abtastwerte je Symbol
MITTE = 1500.0
HUB = 300.0


def fsk4_stufen(bits: np.ndarray) -> np.ndarray:
    b = np.asarray(bits, np.uint8)
    if len(b) % 2:
        b = np.concatenate([b, [0]])
    return (2 * b[0::2] + b[1::2]).astype(np.uint8)


_STUFEN = np.array([-3.0, -1.0, 1.0, 3.0])          # Stufe 0 … 3 in Einheiten von 30° Phasendrehung


def fsk4_weich(x: np.ndarray) -> np.ndarray:
    """Phasendrehung je Symbol (Einheiten von 30°) → weiche Bits (positiv = 1), höherwertiges zuerst.
    Binäre Zuordnung wie im Original: 00 → −3, 01 → −1, 10 → +1, 11 → +3 (Abstand zur nächsten Stufe)."""
    d = np.abs(np.asarray(x, float)[:, None] - _STUFEN[None, :])
    hoch = np.min(d[:, [0, 1]], axis=1) - np.min(d[:, [2, 3]], axis=1)
    tief = np.min(d[:, [0, 2]], axis=1) - np.min(d[:, [1, 3]], axis=1)
    weich = np.empty(2 * len(x))
    weich[0::2] = hoch
    weich[1::2] = tief
    return weich


def _toene(hz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return (np.exp(-2j * np.pi * hz[:, None] * np.arange(SPS)[None, :] / RATE), 2 * np.pi * hz * SPS / RATE)


_FSK4_HZ = HUB * (2.0 * np.arange(4) / 3.0 - 1.0)                       # −300, −100, +100, +300 Hz
_DREH4, _SCHRITT4 = _toene(_FSK4_HZ)


def _kohaerent(z: np.ndarray, start: int, nsym: int, ablage_rad: float, dreh: np.ndarray, schritt: np.ndarray,
               pll: float = 0.15) -> np.ndarray:
    """Kohärente Entscheidung je Symbol mit Phasennachführung aus den entschiedenen Symbolen (alle Abtastwerte
    eines Symbols). Rückgabe: Metrik je Symbol und Ton (nsym, Töne), auf die stärkste Korrelation bezogen."""
    korrektur = np.exp(-1j * ablage_rad * np.arange(SPS) / SPS)
    theta = float(np.angle(z[start]))
    met = np.empty((nsym, len(schritt)))
    for k in range(nsym):
        c = (dreh @ (z[start + k * SPS:start + k * SPS + SPS] * korrektur)) * np.exp(-1j * theta)
        m = c.real / (np.abs(c).max() + 1e-12)
        met[k] = m
        ton = int(np.argmax(m))
        theta += pll * float(np.angle(c[ton])) + schritt[ton] + ablage_rad
    return met


def fsk4_kohaerent(z: np.ndarray, start: int, nsym: int, ablage_rad: float) -> tuple[np.ndarray, float]:
    """4-FSK kohärent → weiche Bits (positiv = 1, höherwertiges zuerst) und Gesamtmetrik."""
    met = _kohaerent(z, start, nsym, ablage_rad, _DREH4, _SCHRITT4)
    weich = np.empty(2 * nsym)
    weich[0::2] = np.maximum(met[:, 2], met[:, 3]) - np.maximum(met[:, 0], met[:, 1])
    weich[1::2] = np.maximum(met[:, 1], met[:, 3]) - np.maximum(met[:, 0], met[:, 2])
    return weich, float(met.max(axis=1).sum())


class Synthese:
    """Phasenstetige Tonfolge bei 12 kS/s; `phase()` liefert den Phasenverlauf (absolut, Ton in Hz)."""

    def __init__(self) -> None:
        self._freq: list[np.ndarray] = []

    def msk(self, bits: np.ndarray) -> None:
        self._freq.append(MITTE + HUB * (2.0 * np.asarray(bits, float) - 1.0))

    def fsk4(self, stufen: np.ndarray) -> None:
        self._freq.append(MITTE + HUB * (2.0 * np.asarray(stufen, float) / 3.0 - 1.0))

    def phase(self) -> np.ndarray:
        f = np.repeat(np.concatenate(self._freq), SPS) if self._freq else np.zeros(0)
        return 2 * np.pi * np.cumsum(f) / RATE


def sitzung(rahmen: list[tuple[p.Kopf, np.ndarray]]) -> np.ndarray:
    """(Kopf, Datenbits) … → Phasenverlauf der ganzen Aussendung (Vorspann, Rahmen, dreimal Ende)."""
    s = Synthese()
    s.msk(p.VORSPANN)
    for kopf, daten in rahmen:
        s.msk(p.SYNC)
        s.msk(p.kopf_kanal(kopf))
        if kopf.hat_daten:
            kanal = p.daten_kanal(daten, bool(kopf.c))
            s.fsk4(fsk4_stufen(kanal)) if kopf.m else s.msk(kanal)
    for _ in range(3):
        s.msk(p.SYNC)
        s.msk(p.kopf_kanal(p.Kopf(com=p.ENDE, sc=0)))
    return s.phase()


@dataclass
class Rahmen:
    kopf: p.Kopf
    daten: np.ndarray | None          # None: Daten fehlerhaft (CRC)
    daten_ok: bool
    ablage_hz: float
    metrik: float


_SYNC_PM = 2.0 * p.SYNC.astype(float) - 1.0


class Empfaenger:
    """Fortlaufender KG-STV-Empfang aus reellem 12-kS/s-Audio; jeder erkannte Rahmen über `melden(Rahmen)`."""

    MAX_PUFFER_S = 8.0

    def __init__(self, melden: Callable[[Rahmen], None], sync_schwelle: float = 0.55):
        self.melden = melden
        self.schwelle = sync_schwelle
        self._h = signal.firwin(41, 1100.0, fs=RATE)
        self._zi = np.zeros(len(self._h) - 1, complex)
        self._t = 0
        self._z = np.zeros(0, complex)          # gefiltertes Basisband (Puffer)
        self._pos = 0                            # nächste Suchstelle im Puffer
        self.ablage_hz = 0.0

    def zufuehren(self, a: np.ndarray) -> None:
        if not len(a):
            return
        n = np.arange(self._t, self._t + len(a))
        self._t += len(a)
        z = np.asarray(a, float) * np.exp(-2j * np.pi * MITTE * n / RATE)
        y, self._zi = signal.lfilter(self._h, 1.0, z, zi=self._zi)
        self._z = np.concatenate([self._z, y])
        self._verarbeiten()
        # Puffer begrenzen (unverarbeiteter Rest bleibt)
        ueber = len(self._z) - int(self.MAX_PUFFER_S * RATE)
        if ueber > 0 and self._pos > ueber:
            self._z = self._z[ueber:]
            self._pos -= ueber

    def _dphase(self, start: int, anzahl: int) -> np.ndarray:
        """Phasendifferenz je Symbol ab `start` (Symbolgrenzen), `anzahl` Symbole."""
        i = start + SPS * np.arange(anzahl + 1)
        z = self._z[i]
        return np.angle(z[1:] * np.conj(z[:-1]))

    def _verarbeiten(self) -> None:
        bedarf_kopf = (63 + 108) * SPS + SPS
        while True:
            ende = len(self._z) - bedarf_kopf
            if ende <= self._pos + SPS:
                return
            # Sync suchen: Phasendifferenz über ein Symbol an jeder Abtaststelle
            z = self._z[self._pos:ende + 63 * SPS + SPS]
            d = np.sin(np.angle(z[SPS:] * np.conj(z[:-SPS])))
            m = len(d) - 62 * SPS
            if m <= 0:
                return
            korr = np.zeros(m)
            for k in range(63):
                korr += _SYNC_PM[k] * d[k * SPS:k * SPS + m]
            korr /= 63
            treffer = np.nonzero(korr >= self.schwelle)[0]
            if not len(treffer):
                self._pos = self._pos + m - SPS
                return
            # lokales Maximum in der Umgebung des ersten Treffers
            a = int(treffer[0])
            b = a + int(np.argmax(korr[a:a + SPS]))
            n0 = self._pos + b
            if not self._rahmen(n0):
                return
            # _rahmen hat _pos weitergesetzt oder wartet auf mehr Daten

    def _rahmen(self, n0: int) -> bool:
        """Rahmen ab Sync-Beginn n0 lesen. False: zu wenig Daten (später erneut)."""
        kopf_start = n0 + 63 * SPS
        dp = self._dphase(n0, 63 + 108)
        # Frequenzablage aus der Sync-Folge (bekannte Bits): Mittel von (gemessen − soll)
        soll = _SYNC_PM * np.pi / 2
        ablage = float(np.angle(np.mean(np.exp(1j * (dp[:63] - soll)))))
        dk = dp[63:] - ablage
        kopf, ok, metrik = p.kopf_lesen(np.sin(dk))
        if not ok:
            self._pos = n0 + SPS
            return True
        self.ablage_hz = ablage / (2 * np.pi) * BAUD
        daten_start = kopf_start + 108 * SPS
        if not kopf.hat_daten:
            self.melden(Rahmen(kopf, None, True, self.ablage_hz, metrik))
            self._pos = daten_start
            return True
        nbits = kopf.kanalbits
        nsym = (nbits + 1) // 2 if kopf.m else nbits
        if daten_start + (nsym + 1) * SPS >= len(self._z):
            self._pos = n0               # warten, bis der Datenteil vollständig ist
            return False
        if kopf.m:
            # 4-FSK kohärent (alle Abtastwerte je Symbol); Zeitlage kurz nachsuchen, zuletzt die
            # Phasendifferenz an den Symbolgrenzen
            daten, dok = None, False
            for versatz in (0, 1, 2, -1, 3):
                if daten_start + versatz + (nsym + 1) * SPS >= len(self._z):
                    continue
                weich, _ = fsk4_kohaerent(self._z, daten_start + versatz, nsym, ablage)
                daten, dok = p.daten_lesen(weich[:nbits], kopf)
                if dok:
                    break
            if not dok:
                dd = self._dphase(daten_start, nsym) - ablage
                daten, dok = p.daten_lesen(fsk4_weich(dd / (np.pi / 6))[:nbits], kopf)
        else:
            daten, dok = p.daten_lesen(np.sin(self._dphase(daten_start, nsym) - ablage), kopf)
        self.melden(Rahmen(kopf, daten if dok else None, dok, self.ablage_hz, metrik))
        self._pos = daten_start + nsym * SPS
        return True


def empfangen(a: np.ndarray, rate: float = RATE) -> list[Rahmen]:
    """Ganze Aufnahme → Rahmen (für Tests und Prüfungen)."""
    if rate != RATE:
        from fractions import Fraction
        fr = Fraction(RATE, int(rate)).limit_denominator(1000)
        a = signal.resample_poly(a, fr.numerator, fr.denominator)
    aus: list[Rahmen] = []
    e = Empfaenger(aus.append)
    for i in range(0, len(a), 2400):
        e.zufuehren(a[i:i + 2400])
    return aus
