"""Olivia (MFSK mit Walsh-Hadamard-Code, SP9VRC/Pawel Jalocha): Tastatur-zu-Tastatur ohne Zeitraster.

Kodierung wie in fldigi (`pj_mfsk.h`, GPL): Ein Block trägt so viele 7-Bit-Zeichen, wie ein Symbol Bits hat
(log2 Töne). Jedes Zeichen wird zu einer Walsh-Funktion der Länge 64 (inverse Hadamard-Transformation eines
Einheitsimpulses ±1), mit dem Code 0xE257E6D0291574EC verwürfelt (Versatz 13 je Zeichen) und über die 64
Symbole des Blocks verteilt (Bit des Zeichens i im Symbol t: (i + t) mod Bits). Der Symbolwert wird
Gray-kodiert und als Ton gesendet.

Modulation: Symbollänge N = 2^(Bits + 7 − log2(B/125)) Abtastwerte bei 8 kS/s, Symbolabstand N/2 (halbe
Überlappung), Fenster 1 − cos(2πt/N), Tonabstand 2·fs/N, zufälliger Phasensprung ±90° je Symbol. Die Töne
liegen symmetrisch um die Mittenfrequenz (fldigi: erster Träger aus `FirstCarrierMultiplier`).

Empfang: FFT (Fenster wie beim Sender) im Raster N/4, Tonenergien je Symbol, weiche Bits (Gray rückwärts,
Max-Log), Entwürfeln, Hadamard-Transformation → Zeichen mit größtem Betrag. Blocklage (2 Lagen je Symbol ×
64 Symbole) und Frequenzablage (±8 FFT-Bins = ±4 Tonabstände) werden wie bei fldigi über mehrere Blöcke
gemittelt gesucht; ausgegeben wird nur bei deutlicher Synchronisation (beste Lage ≥ 10 Standardabweichungen
über dem Median aller Lagen; Rauschen allein erreicht ≈ 7).

Modusnamen: „OLIVIA-8-250“, „OLIVIA-16-500“, „OLIVIA-32-1000“ … (Töne 2…256, Bandbreite 125…2000 Hz).
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

RATE = 12_000
REF_RATE = 8_000
VERWUERFELUNG = 0xE257E6D0291574EC
VERSATZ = 13
BLOCK = 64                 # Symbole je Block
ZEICHEN_BITS = 7
MITTE_HZ = 1500.0          # Vorgabe der Mittenfrequenz im Audio
VORSPANN_BLOECKE = 3        # Leerblöcke vor dem Text (fldigi rastet erst nach 2–3 Blöcken ein)
NACHSPANN_BLOECKE = 2       # Leerblöcke danach (fldigi gibt einen Block erst mit dem folgenden aus)
RAND = 8                   # Suchbereich der Frequenzablage in FFT-Bins (wie fldigi SyncMargin)


def _gray(b: int) -> int:
    return b ^ (b >> 1)


def _binaer(g: np.ndarray) -> np.ndarray:
    g = g.copy()
    for s in (8, 4, 2, 1):
        g ^= g >> s
    return g


def _hadamard(n: int) -> np.ndarray:
    """Matrix der Vorwärts-FHT von fldigi (y = H @ x)."""
    h = np.eye(n)
    step = 1
    while step < n:
        neu = h.copy()
        for p in range(0, n, 2 * step):
            for q in range(p, p + step):
                a, b = h[q].copy(), h[q + step].copy()
                neu[q] = b + a
                neu[q + step] = b - a
        h = neu
        step *= 2
    return h


def _ifht(x: np.ndarray) -> np.ndarray:
    """Inverse FHT wie in fldigi (`pj_fht.h`)."""
    x = x.astype(float).copy()
    n = len(x)
    step = n // 2
    while step:
        for p in range(0, n, 2 * step):
            a = x[p:p + step].copy()
            b = x[p + step:p + 2 * step].copy()
            x[p:p + step] = a - b
            x[p + step:p + 2 * step] = a + b
        step //= 2
    return x


_H = _hadamard(BLOCK)
_CODE = np.array([(VERWUERFELUNG >> k) & 1 for k in range(BLOCK)], bool)


def _verwuerfelung(zeichen_index: int) -> np.ndarray:
    """Vorzeichen (±1) je Zeitbit für das Zeichen an Stelle `zeichen_index` im Block."""
    bits = (zeichen_index * VERSATZ + np.arange(BLOCK)) & (BLOCK - 1)
    return np.where(_CODE[bits], -1.0, 1.0)


@dataclass(frozen=True)
class OliviaModus:
    name: str
    toene: int
    bandbreite: float

    @property
    def bits(self) -> int:
        return int(np.log2(self.toene))

    @property
    def n_ref(self) -> int:
        """Symbollänge bei 8 kS/s (fldigi)."""
        return 1 << (self.bits + 7 - int(np.log2(self.bandbreite / 125)))

    @property
    def n(self) -> int:
        """Symbollänge (Fensterlänge) bei 12 kS/s."""
        return self.n_ref * 3 // 2

    @property
    def abstand(self) -> int:
        """Symbolabstand (Abtastwerte bei 12 kS/s)."""
        return self.n // 2

    @property
    def tonabstand(self) -> float:
        return 2 * REF_RATE / self.n_ref

    @property
    def baud(self) -> float:
        return RATE / self.abstand

    def erster_bin(self, mitte_hz: float = MITTE_HZ) -> int:
        """Erster Träger in FFT-Bins (Bin = fs/N) wie fldigi: (N/16)·(Mitte − Versatz)/500 + 1."""
        versatz = self.bandbreite * (1.0 - 0.5 / self.toene) / 2.0
        return int((self.n_ref / 16) * (mitte_hz - versatz) / 500.0) + 1

    def ton_hz(self, k: int, mitte_hz: float = MITTE_HZ) -> float:
        return (self.erster_bin(mitte_hz) + 2 * k) * REF_RATE / self.n_ref


def ist_olivia(modus: str) -> bool:
    return modus.upper().startswith("OLIVIA")


def modus_aus_name(name: str) -> OliviaModus:
    teile = name.upper().split("-")
    try:
        if teile[0] != "OLIVIA" or len(teile) != 3:
            raise ValueError
        t, b = int(teile[1]), int(teile[2])
    except ValueError:
        raise ValueError(f"unbekannter Olivia-Modus: {name}") from None
    if t not in (2, 4, 8, 16, 32, 64, 128, 256) or b not in (125, 250, 500, 1000, 2000):
        raise ValueError(f"unbekannter Olivia-Modus: {name}")
    return OliviaModus(name.upper(), t, float(b))


def normalisieren(text: str) -> str:
    return "".join(c for c in text.replace("\r\n", "\n") if c in "\n\t" or 32 <= ord(c) < 127)


def block_kodieren(zeichen: list[int], modus: OliviaModus) -> np.ndarray:
    """`bits` Zeichen → 64 Symbolwerte (vor der Gray-Kodierung), wie `MFSK_Encoder::EncodeBlock`."""
    bps = modus.bits
    aus = np.zeros(BLOCK, np.int64)
    for i in range(bps):
        c = zeichen[i] & 0x7F
        x = np.zeros(BLOCK)
        if c < BLOCK:
            x[c] = 1
        else:
            x[c - BLOCK] = -1
        x = _ifht(x) * _verwuerfelung(i)
        t = np.arange(BLOCK)
        bit = (i + t) % bps
        aus |= np.where(x < 0, 1 << bit, 0)
    return aus


def symbole(text: str, modus: OliviaModus) -> np.ndarray:
    """Text → Tonindizes (Gray-kodiert): Leerblöcke (NUL) vorweg, damit auch fldigi einrastet (es braucht
    mehrere Blöcke), Text, zwei Leerblöcke danach."""
    bps = modus.bits
    codes = [ord(c) for c in normalisieren(text).replace("\n", "\r\n")]
    codes += [0] * (-len(codes) % bps)
    codes = [0] * (VORSPANN_BLOECKE * bps) + codes + [0] * (NACHSPANN_BLOECKE * bps)
    werte = np.concatenate([block_kodieren(codes[i:i + bps], modus) for i in range(0, len(codes), bps)])
    return werte ^ (werte >> 1)            # Gray-Kodierung des Symbolwerts → Ton


def audio(text: str, modus: OliviaModus, mitte_hz: float = MITTE_HZ, seed: int = 0) -> np.ndarray:
    """Reelles Audio bei 12 kS/s."""
    return np.real(basisband(text, modus, mitte_hz, seed))


def basisband(text: str, modus: OliviaModus, f_bezug: float = MITTE_HZ, seed: int = 0,
              mitte_hz: float = MITTE_HZ) -> np.ndarray:
    """Komplexes Signal bei 12 kS/s, verschoben so, dass `mitte_hz` bei `f_bezug` liegt."""
    toene = symbole(text, modus)
    n, s = modus.n, modus.abstand
    rng = np.random.default_rng(seed)
    y = np.zeros(s * (len(toene) + 1), complex)
    t = np.arange(n)
    fenster = (1 - np.cos(2 * np.pi * t / n)) / 2
    phase = 0.0
    for k, ton in enumerate(toene):
        f = modus.ton_hz(int(ton), mitte_hz) - mitte_hz + f_bezug
        y[k * s:k * s + n] += fenster * np.exp(1j * (phase + 2 * np.pi * f * t / RATE))
        phase += 2 * np.pi * f * s / RATE + (np.pi / 2 if rng.random() < 0.5 else -np.pi / 2)
    return y


def phase_und_huelle(text: str, modus: OliviaModus) -> tuple[np.ndarray, np.ndarray]:
    """Für den Sender: Phase (Mitte bei 0 Hz) und Amplitude bei 12 kS/s."""
    z = basisband(text, modus, 0.0)
    return np.unwrap(np.angle(z)), np.abs(z)


@dataclass
class OliviaZustand:
    freq_hz: float
    qualitaet: float      # Synchronisation: Abstand der besten Lage in Standardabweichungen
    offen: bool


class OliviaEmpfaenger:
    """Fortlaufender Olivia-Empfang aus reellem 12-kS/s-Audio; Zeichen über `melden(text)`."""

    LAGEN_JE_SYMBOL = 2

    def __init__(self, melden: Callable[[str], None], modus: OliviaModus, f0: float = MITTE_HZ,
                 sperre: float = 11.0, mittelung: int = 4):
        self.melden = melden
        self.modus = modus
        self.f0 = float(f0)
        self.sperre = sperre
        self.gewicht = 1.0 / mittelung
        n = modus.n
        self.hop = n // 4                                  # zwei FFT-Lagen je Symbol
        self._fenster = (1 - np.cos(2 * np.pi * np.arange(n) / n)) / 2
        self._puffer = np.zeros(0)
        self._spektren: list[np.ndarray] = []              # Leistung der benötigten Bins je FFT-Lage
        self._lagen = self.LAGEN_JE_SYMBOL * BLOCK
        self._sync = np.zeros((self._lagen, 2 * RAND + 1))
        self._zaehler = 0
        self._bereit = False
        self._verlauf: deque = deque(maxlen=2 * BLOCK * 2 + 2)   # (Zähler, Lage, Zeichen, Güte) je FFT-Lage
        self._letzte = -10 ** 9                            # Lage der letzten Ausgabe
        self._binaer = _binaer(np.arange(modus.toene))
        self._bitmasken = np.array([(self._binaer >> b) & 1 for b in range(modus.bits)], bool)
        self._vorzeichen = np.array([_verwuerfelung(i) for i in range(modus.bits)])
        self._bins()
        self.zustand = OliviaZustand(self.f0, 0.0, False)

    def _bins(self) -> None:
        m = self.modus
        erster = m.erster_bin(self.f0)
        offs = np.arange(-RAND, RAND + 1)
        self._binidx = (erster + offs[:, None] + 2 * np.arange(m.toene)[None, :]) % m.n    # (Ablagen, Töne)

    def setze_frequenz(self, f: float) -> None:
        self.f0 = float(f)
        self._bins()
        self._spektren.clear()
        self._sync[:] = 0

    def zufuehren(self, a: np.ndarray) -> None:
        self._puffer = np.concatenate([self._puffer, np.asarray(a, float)])
        n = self.modus.n
        while len(self._puffer) >= n:
            spek = np.fft.fft(self._puffer[:n] * self._fenster)
            # Bin k bei 12 kS/s und N12 = 1,5·N8 entspricht derselben Frequenz wie Bin k bei 8 kS/s
            self._spektren.append(np.abs(spek[self._binidx]) ** 2)
            self._puffer = self._puffer[self.hop:]
            self._lage()

    def _lage(self) -> None:
        """Block, der mit der jüngsten FFT-Lage endet, für alle Frequenzablagen bewerten."""
        schritt = 2 * self.LAGEN_JE_SYMBOL // 2 * 1        # FFT-Lagen je Symbolabstand = 2
        noetig = (BLOCK - 1) * schritt + 1
        if len(self._spektren) > noetig + 4 * schritt:
            del self._spektren[0]
        if len(self._spektren) < noetig:
            self._zaehler += 1
            return
        e = np.array(self._spektren[-noetig::schritt])     # (64, Ablagen, Töne)
        zeichen, wert, guete = self._dekodieren(e)
        lage = self._zaehler % self._lagen
        self._zaehler += 1
        if self._zaehler <= noetig + self._lagen:          # erste Messung je Lage direkt übernehmen
            self._sync[lage] = guete
        else:
            self._sync[lage] = (1 - self.gewicht) * self._sync[lage] + self.gewicht * guete
        beste_lage, beste_ablage = np.unravel_index(np.argmax(self._sync), self._sync.shape)
        # Abstand der besten Lage vom Rest in Standardabweichungen (Rauschen allein: bis ≈ 7)
        snr = float((self._sync[beste_lage, beste_ablage] - np.median(self._sync)) / (np.std(self._sync) + 1e-9))
        f = self.f0 + (int(beste_ablage) - RAND) * REF_RATE / self.modus.n_ref
        # erst bewerten, wenn alle Blocklagen mindestens einmal gemessen sind (sonst täuscht die erste Lage)
        bereit = self._zaehler >= noetig + self._lagen
        self._verlauf.append((self._zaehler, lage, zeichen, guete))
        if bereit and not self._bereit:
            # fldigi beginnt sofort mit Text: den Block der besten Lage, der vor der Bereitschaft lag, nachholen
            self._bereit = True
            if snr >= self.sperre:
                for z, lg, zch, gt in list(self._verlauf)[:-1]:
                    if lg == beste_lage and gt[beste_ablage] >= 0.6 * self._sync[beste_lage, beste_ablage] \
                            and z - self._letzte >= self._lagen // 2:
                        self._letzte = z
                        self._ausgeben(zch[beste_ablage])
        offen = bereit and snr >= self.sperre
        self.zustand = OliviaZustand(f, snr if bereit else 0.0, offen)
        # der aktuelle Block muss selbst deutlich sein (nach dem Ende der Aussendung bleibt das Mittel noch hoch)
        # Nachbarlagen (halbes Symbol daneben) dekodieren fast ebenso gut: je Block nur einmal ausgeben
        # Die beste Lage pendelt oft zwischen Nachbarlagen (halbes Symbol daneben). Deshalb erst eine Lage
        # später entscheiden und aus beste−1 … beste+1 den Block mit der höchsten Güte ausgeben.
        if offen and (lage - beste_lage) % self._lagen == 1 and self._zaehler - self._letzte >= self._lagen // 2:
            kandidaten = [v for v in list(self._verlauf)[-3:]
                          if (v[1] - beste_lage) % self._lagen in (0, 1, self._lagen - 1)]
            z, _, zch, gt = max(kandidaten, key=lambda v: v[3][beste_ablage])
            if gt[beste_ablage] >= 0.6 * self._sync[beste_lage, beste_ablage]:
                self._letzte = z
                self._ausgeben(zch[beste_ablage])

    def _ausgeben(self, zeichen) -> None:
        for c in zeichen:
            if c and (c in (9, 10) or 32 <= c < 127):
                self.melden(chr(int(c)))

    def _dekodieren(self, e: np.ndarray):
        """Energien (64 Symbole, Ablagen, Töne) → Zeichen je Ablage (Ablagen, Bits) und Güte je Ablage."""
        e = e / (np.mean(e, axis=2, keepdims=True) + 1e-12)
        # weiche Bits (Max-Log): je Symbol und Bit des Binärwerts
        weich = np.empty(e.shape[:2] + (self.modus.bits,))
        for b in range(self.modus.bits):
            eins = np.max(np.where(self._bitmasken[b], e, -np.inf), axis=2)
            null = np.max(np.where(~self._bitmasken[b], e, -np.inf), axis=2)
            weich[:, :, b] = eins - null
        bps = self.modus.bits
        t = np.arange(BLOCK)
        zeichen = np.zeros((e.shape[1], bps), np.int64)
        werte = np.zeros((e.shape[1], bps))
        for i in range(bps):
            bit = (i + t) % bps
            x = -weich[t, :, bit] * self._vorzeichen[i][:, None]     # Bit 1 ⇔ FHT-Wert < 0
            y = _H @ x                                                # (64, Ablagen)
            spitze = np.argmax(np.abs(y), axis=0)
            w = y[spitze, np.arange(y.shape[1])]
            zeichen[:, i] = np.where(w < 0, spitze + BLOCK, spitze)
            werte[:, i] = np.abs(w) / (np.sqrt(np.mean(y ** 2, axis=0)) + 1e-12)
        return zeichen, werte, np.mean(werte, axis=1)


def dekodiere(a: np.ndarray, modus: OliviaModus, f0: float = MITTE_HZ, sperre: float = 11.0) -> str:
    aus: list[str] = []
    e = OliviaEmpfaenger(aus.append, modus, f0, sperre)
    for i in range(0, len(a), 1200):
        e.zufuehren(a[i:i + 1200])
    return "".join(aus)
