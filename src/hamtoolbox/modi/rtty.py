"""RTTY (Baudot/ITA2, FSK): Tastatur-zu-Tastatur ohne Zeitraster.

Standard im Amateurfunk: 45,45 Baud, 170 Hz Shift, Zeichen = 1 Startbit (Space), 5 Datenbits (zuerst das
niederwertigste, 1 = Mark), 1,5 Stoppbits (Mark). Mark liegt auf der höheren HF-Frequenz – in USB also auf
dem höheren Ton. Die Frequenzangabe (RX/TX) ist die Mitte zwischen Mark und Space. Zwei Zeichensätze
(Buchstaben/Ziffern) mit Umschaltzeichen LTRS/FIGS; beim Empfang schaltet ein Leerzeichen auf Buchstaben
zurück (Unshift on Space), der Sender wiederholt FIGS danach bei Bedarf.

Senden: phasenstetige FSK, Frequenzwechsel weich (Hann über ein Drittel Bit) für ein schmales Spektrum.
Empfang: Mischen auf Mark und Space, Tiefpass, Hüllkurven vergleichen (normiert, wie ATC), UART mit
Startbitsuche und Stoppbitprüfung; Rauschsperre aus der Deutlichkeit der Entscheidungen.

Modusnamen: „RTTY“ (45,45 Bd, 170 Hz), „RTTY-50“, „RTTY-75“, optional mit Shift „RTTY-50-425“.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy import signal

RATE = 12_000

LTRS, FIGS = 0x1F, 0x1B
BUCHSTABEN = "\0E\nA SIU\rDRJNFCKTZLWHYPQOBG\x00MXV\x00"
ZIFFERN = "\x003\n- '87\r\x054\x07,!:(5+)2#6019?&\x00./=\x00"
_AUS_BUCHSTABE = {c: i for i, c in enumerate(BUCHSTABEN) if c not in "\0"}
_AUS_ZIFFER = {c: i for i, c in enumerate(ZIFFERN) if c not in "\0\x05\x07"}

VORSPANN_S = 1.0     # Mark-Leerlauf vor dem Text
NACHSPANN_S = 0.2
AFC_BEREICH_HZ = 100.0   # Suchbereich der AFC um die eingestellte Frequenz


@dataclass(frozen=True)
class RttyModus:
    name: str
    baud: float = 45.45
    shift: float = 170.0
    stopbits: float = 1.5

    @property
    def bit_samples(self) -> float:
        return RATE / self.baud

    @property
    def bandbreite(self) -> float:
        return self.shift + 2 * self.baud


def ist_rtty(modus: str) -> bool:
    return modus.upper().startswith("RTTY")


def modus_aus_name(name: str) -> RttyModus:
    teile = name.upper().split("-")
    if teile[0] != "RTTY" or len(teile) > 3:
        raise ValueError(f"unbekannter RTTY-Modus: {name}")
    try:
        baud = 45.45 if len(teile) < 2 or teile[1] in ("45", "45.45") else float(teile[1])
        shift = float(teile[2]) if len(teile) == 3 else 170.0
    except ValueError:
        raise ValueError(f"unbekannter RTTY-Modus: {name}") from None
    if not (20 <= baud <= 300 and 50 <= shift <= 1000):
        raise ValueError(f"unbekannter RTTY-Modus: {name}")
    return RttyModus(name.upper(), baud, shift)


def normalisieren(text: str) -> str:
    t = text.upper().replace("\r\n", "\n")
    return "".join(c for c in t if c in _AUS_BUCHSTABE or c in _AUS_ZIFFER)


def codes(text: str) -> list[int]:
    """Text → Baudot-Codes mit Umschaltung (beginnt mit LTRS, Zeilen mit CR LF)."""
    aus = [LTRS] * 4                              # Vorspann: Takt und Sperre rasten ein
    ziffern = False
    for c in normalisieren(text):
        if c == "\n":
            aus += [_AUS_BUCHSTABE["\r"], _AUS_BUCHSTABE["\n"]]
            continue
        if c == " ":
            aus.append(_AUS_BUCHSTABE[" "])
            ziffern = False                       # Gegenstelle schaltet bei Leerzeichen zurück
            continue
        if c in _AUS_BUCHSTABE:
            if ziffern:
                aus.append(LTRS)
                ziffern = False
            aus.append(_AUS_BUCHSTABE[c])
        else:
            if not ziffern:
                aus.append(FIGS)
                ziffern = True
            aus.append(_AUS_ZIFFER[c])
    return aus


def bitfolge(text: str, modus: RttyModus) -> np.ndarray:
    """Ein Wert je 12-kS/s-Sample: +1 = Mark, −1 = Space (mit Vor- und Nachspann in Mark)."""
    teile = [np.ones(int(VORSPANN_S * RATE))]
    t = 0.0
    grenzen = []
    for c in codes(text):
        bits = [0] + [(c >> i) & 1 for i in range(5)]
        for b in bits:
            grenzen.append((t, t + 1, b))
            t += 1
        grenzen.append((t, t + modus.stopbits, 1))
        t += modus.stopbits
    n = int(round(t * modus.bit_samples))
    x = np.ones(n)
    for a, e, b in grenzen:
        if not b:
            x[int(round(a * modus.bit_samples)):int(round(e * modus.bit_samples))] = -1.0
    teile += [x, np.ones(int(NACHSPANN_S * RATE))]
    return np.concatenate(teile)


def phase(text: str, modus: RttyModus, umgekehrt: bool = False) -> np.ndarray:
    """Phasenverlauf bei 12 kS/s relativ zur Mitte zwischen Mark und Space."""
    x = bitfolge(text, modus) * (-1 if umgekehrt else 1)
    fenster = np.hanning(max(3, int(modus.bit_samples / 3)))
    x = np.convolve(x, fenster / fenster.sum(), mode="same")
    return 2 * np.pi * np.cumsum(x * modus.shift / 2) / RATE


def audio(text: str, modus: RttyModus, f0: float = 1500.0) -> np.ndarray:
    ph = phase(text, modus)
    return np.cos(ph + 2 * np.pi * f0 * np.arange(len(ph)) / RATE)


@dataclass
class RttyZustand:
    freq_hz: float
    qualitaet: float
    offen: bool


class RttyEmpfaenger:
    """Fortlaufender RTTY-Empfang. Zeichen über `melden(text)`."""

    DEZIMATION = 12          # 1 kS/s

    def __init__(self, melden: Callable[[str], None], modus: RttyModus, f0: float = 1500.0,
                 umgekehrt: bool = False, sperre: float = 0.55, afc: bool = True,
                 unshift_on_space: bool = True):
        self.melden = melden
        self.modus = modus
        self.f0 = float(f0)
        self.umgekehrt = umgekehrt
        # Unshift on Space: nach einem Leerzeichen auf Buchstaben zurück (Standard bei fldigi/MMTTY). Aus für
        # Sender, die nach einem Leerzeichen kein neues FIGS senden (z. B. SDRangel).
        self.unshift_on_space = unshift_on_space
        self.sperre = sperre
        self.rate = RATE / self.DEZIMATION
        self.bit = self.rate / modus.baud            # Werte je Bit (≈ 22)
        self._h = signal.firwin(int(RATE / modus.baud) | 1, modus.baud * 0.75, fs=RATE)
        self._zi = [np.zeros(len(self._h) - 1, complex) for _ in range(2)]
        self._phase = 0.0
        self._k = 0
        self._ausw = 0
        self._d = np.zeros(0)                         # Entscheidungswerte (+ Mark, − Space)
        self._spitze = [1e-9, 1e-9]
        self._a = np.zeros(0)                         # Pegel bezogen auf die Spitze (0 … 1)
        self._pegel_spitze = 1e-9
        self._ziffern = False
        self._q = 0.0
        self._vorher = 1.0
        self.zustand = RttyZustand(self.f0, 0.0, False)
        # AFC: Spektrum um eine feste Bezugsfrequenz, Tonpaar im Abstand der Shift suchen
        self.afc = afc
        self._hs = signal.firwin(255, modus.shift / 2 + AFC_BEREICH_HZ + 2 * modus.baud, fs=RATE)
        self._zis = np.zeros(len(self._hs) - 1, complex)
        self._f_ref = self.f0
        self._phase_ref = 0.0
        self._such = np.zeros(0, complex)
        self._such_n = int(self.rate)                   # 1 s
        self._dreh = [0j, 0j]
        self._such_takt = 0

    def setze_frequenz(self, f: float) -> None:
        self.f0 = float(f)
        self._neu_bezug()

    def _neu_bezug(self) -> None:
        self._f_ref = self.f0
        self._such = np.zeros(0, complex)
        self._dreh = [0j, 0j]

    def _feinnachfuehren(self, ym, ys, m_, s_) -> None:
        """Ablage aus der Phasendrehung der Ton-Filter, jeweils nur solange der Ton deutlich überwiegt;
        Mittel aus Mark und Space (unabhängig von der Shift)."""
        for y, eigen, fremd, k in ((ym, m_, s_, 0), (ys, s_, m_, 1)):
            drehung = y[1:] * np.conj(y[:-1])
            maske = (eigen[1:] > 3 * fremd[1:]) & (eigen[:-1] > 3 * fremd[:-1])
            if maske.sum() >= 5:
                self._dreh[k] = 0.7 * self._dreh[k] + 0.3 * np.sum(drehung[maske]) / (np.abs(drehung[maske]).sum() + 1e-12)
        if abs(self._dreh[0]) > 0.5 and abs(self._dreh[1]) > 0.5:
            fehler = (np.angle(self._dreh[0]) + np.angle(self._dreh[1])) / 2 * self.rate / (2 * np.pi)
            self.f0 += 0.3 * fehler

    def _fangen(self) -> None:
        """Mark und Space als Tonpaar (Abstand = Shift) im Spektrum finden; beide müssen deutlich sein."""
        n = 4 * self._such_n
        spek = np.abs(np.fft.fftshift(np.fft.fft(self._such * np.hanning(len(self._such)), n))) ** 2
        f = np.fft.fftshift(np.fft.fftfreq(n, 1 / self.rate))
        df = f[1] - f[0]
        breite = max(1, int(self.modus.baud / df))
        glatt = np.convolve(spek, np.ones(breite) / breite, mode="same")
        h = int(round(self.modus.shift / 2 / df))
        mitte = len(f) // 2
        bereich = int(AFC_BEREICH_HZ / df)
        idx = np.arange(mitte - bereich, mitte + bereich + 1)
        wert = np.minimum(glatt[idx + h], glatt[idx - h])
        j = int(np.argmax(wert))
        # beide Töne deutlich über dem Rauschen und vergleichbar stark (nur Mark im Leerlauf: nicht nachführen)
        if wert[j] < 8 * np.median(glatt) or wert[j] < 0.1 * glatt.max():
            return
        ziel = self._f_ref + f[idx[j]]
        # mit 1 s nur grob (große Ablagen schnell fangen), fein erst mit vollen 2 s
        if abs(ziel - self.f0) > 15.0:                 # fein führt _feinnachfuehren nach
            self.f0 = ziel
            self._neu_bezug()
        elif abs(self.f0 - self._f_ref) > AFC_BEREICH_HZ / 4:
            self._neu_bezug()

    def zufuehren(self, a: np.ndarray) -> None:
        if not len(a):
            return
        n = np.arange(len(a))
        w = 2 * np.pi * self.f0 / RATE
        ph = self._phase + w * n
        self._phase = (self._phase + w * len(a)) % (2 * np.pi)
        tonversatz = 2 * np.pi * self.modus.shift / 2 / RATE
        kk = self._k + n
        self._k += len(a)
        start = (-self._ausw) % self.DEZIMATION        # Abtastraster über Blockgrenzen fortführen
        self._ausw = (self._ausw + len(a)) % self.DEZIMATION
        komplex = []
        for i, vz in enumerate((+1, -1)):              # Mark (oben), Space (unten)
            z = a * np.exp(-1j * (ph + vz * tonversatz * kk))
            y, self._zi[i] = signal.lfilter(self._h, 1.0, z, zi=self._zi[i])
            komplex.append(y[start::self.DEZIMATION])
        m_, s_ = np.abs(komplex[0]), np.abs(komplex[1])
        if self.afc and len(m_) > 1 and self._q >= 0.55:   # nur mit erkanntem Signal
            self._feinnachfuehren(komplex[0], komplex[1], m_, s_)
        if self.afc:
            wr = 2 * np.pi * self._f_ref / RATE
            zr = a * np.exp(-1j * (self._phase_ref + wr * n))
            self._phase_ref = (self._phase_ref + wr * len(a)) % (2 * np.pi)
            ys, self._zis = signal.lfilter(self._hs, 1.0, zr, zi=self._zis)
            self._such = np.concatenate([self._such, ys[start::self.DEZIMATION]])[-self._such_n:]
            self._such_takt += len(a)
            if self._such_takt >= RATE // 4 and len(self._such) == self._such_n:
                self._such_takt = 0
                self._fangen()
        if self.umgekehrt:
            m_, s_ = s_, m_
        # ATC: jede Hüllkurve auf ihre gleitende Spitze beziehen (selektiver Schwund)
        d = np.empty(len(m_))
        pegel = np.empty(len(m_))
        for i in range(len(m_)):
            p = max(m_[i], s_[i])
            self._pegel_spitze = max(p, 0.9995 * self._pegel_spitze)
            pegel[i] = p / self._pegel_spitze
            self._spitze[0] = max(m_[i], 0.999 * self._spitze[0])
            self._spitze[1] = max(s_[i], 0.999 * self._spitze[1])
            mm, ss = m_[i] / self._spitze[0], s_[i] / self._spitze[1]
            d[i] = (mm - ss) / (mm + ss + 1e-9)
        self._d = np.concatenate([self._d, d])
        self._a = np.concatenate([self._a, pegel])
        self._uart()

    def _uart(self) -> None:
        d = self._d
        b = self.bit
        laenge = int((6 + self.modus.stopbits) * b) + 2
        i = 0
        while i + laenge < len(d):
            if not (d[i] < 0 <= self._vorher):        # Flanke Mark → Space
                self._vorher = d[i]
                i += 1
                continue
            mitte = lambda k: d[int(i + (k + 0.5) * b) - int(b / 4):int(i + (k + 0.5) * b) + int(b / 4) + 1].mean()
            werte = [mitte(k) for k in range(7)]
            if werte[0] >= 0 or werte[6] <= 0:        # Startbit kein Space / Stoppbit kein Mark
                self._vorher = d[i]
                i += 1
                continue
            q = float(np.mean(np.abs(werte)))
            self._q = 0.8 * self._q + 0.2 * q
            # Sperre je Zeichen: deutliche Entscheidungen und Pegel nahe dem zuletzt gesehenen Signal
            # (fällt das Signal weg, schließt sie sofort, auch wenn die ATC-Spitzen noch hoch sind)
            pegel = float(np.mean(self._a[i:i + int(7 * b)]))
            code = sum(1 << k for k in range(5) if werte[k + 1] > 0)
            self._zeichen(code, q >= self.sperre and pegel >= 0.4)
            i += int((6 + self.modus.stopbits * 0.5) * b)
            self._vorher = d[i - 1]
        self._d = d[i:]
        self._a = self._a[i:]
        self.zustand = RttyZustand(self.f0, self._q, self._q >= self.sperre)

    def _zeichen(self, code: int, offen: bool = True) -> None:
        if code == LTRS:
            self._ziffern = False
            return
        if code == FIGS:
            self._ziffern = True
            return
        c = (ZIFFERN if self._ziffern else BUCHSTABEN)[code]
        if c == " " and self.unshift_on_space:
            self._ziffern = False
        if c in "\0\r\x05\x07" or not offen:
            return
        self.melden(c)


def dekodiere(a: np.ndarray, modus: RttyModus, f0: float = 1500.0, sperre: float = 0.0) -> str:
    aus: list[str] = []
    e = RttyEmpfaenger(aus.append, modus, f0, sperre=sperre)
    for i in range(0, len(a), 1200):
        e.zufuehren(a[i:i + 1200])
    return "".join(aus)
