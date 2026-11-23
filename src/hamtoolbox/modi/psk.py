"""PSK31, PSK63 und PSK125 (BPSK nach G3PLX): Tastatur-zu-Tastatur ohne Zeitraster.

Signal: differenzielle BPSK, eine 0 ist ein Phasensprung um 180°, eine 1 keiner. Bei einem Sprung folgt
die Amplitude über das ganze Symbol einem Kosinus (durch null), sonst bleibt sie konstant – so bleibt das
Spektrum schmal (PSK31: ≈ 60 Hz). Zeichen im Varicode (Fano-ähnlich, ohne „00“), getrennt durch „00“.
Leerlauf = fortlaufende Phasensprünge (Nullen), Abschluss = unmodulierter Träger.

Empfang aus reellem 12-kS/s-Audio: Mischen auf die RX-Frequenz, Tiefpass, 16 Werte je Symbol,
Symboltakt aus dem Amplitudenmaximum (Symbolgrenzen), differenzielle Entscheidung, AFC aus dem
quadrierten Differenzwert (entfernt die Modulation), Rauschsperre aus dessen Gleichmäßigkeit.

Varicode-Tabelle aus SDRangel (`sdrbase/util/psk31.cpp`, GPL-3.0, nach G3PLX).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy import signal

RATE = 12_000

# Index = ASCII-Code; erstes Zeichen der Zeichenkette = erstes gesendetes Bit
VARICODE = (
    "1010101011", "1011011011", "1011101101", "1101110111", "1011101011", "1101011111", "1011101111",
    "1011111101", "1011111111", "11101111", "11101", "1101101111", "1011011101", "11111", "1101110101",
    "1110101011", "1011110111", "1011110101", "1110101101", "1110101111", "1101011011", "1101101011",
    "1101101101", "1101010111", "1101111011", "1101111101", "1110110111", "1101010101", "1101011101",
    "1110111011", "1011111011", "1101111111", "1", "111111111", "101011111", "111110101", "111011011",
    "1011010101", "1010111011", "101111111", "11111011", "11110111", "101101111", "111011111", "1110101",
    "110101", "1010111", "110101111", "10110111", "10111101", "11101101", "11111111", "101110111",
    "101011011", "101101011", "110101101", "110101011", "110110111", "11110101", "110111101", "111101101",
    "1010101", "111010111", "1010101111", "1010111101", "1111101", "11101011", "10101101", "10110101",
    "1110111", "11011011", "11111101", "101010101", "1111111", "111111101", "101111101", "11010111",
    "10111011", "11011101", "10101011", "11010101", "111011101", "10101111", "1101111", "1101101",
    "101010111", "110110101", "101011101", "101110101", "101111011", "1010101101", "111110111",
    "111101111", "111111011", "1010111111", "101101101", "1011011111", "1011", "1011111", "101111",
    "101101", "11", "111101", "1011011", "101011", "1101", "111101011", "10111111", "11011", "111011",
    "1111", "111", "111111", "110111111", "10101", "10111", "101", "110111", "1111011", "1101011",
    "11011111", "1011101", "111010101", "1010110111", "110111011", "1010110101", "1011010111",
    "1110110101",
)
_ZEICHEN = {c: chr(i) for i, c in enumerate(VARICODE)}

SUCHBEREICH_HZ = 50.0   # AFC-Fang mindestens ± so viel (HackRF: Abstimmstufen TX + RX bis ±30 Hz) (und ± 0,75 Baud, damit Fehlrasten bei ±Baud/2 erkannt wird)
VORSPANN_S = 1.5     # Leerlauf (Phasensprünge) vor dem Text – Takt, AFC und Sperre rasten ein
NACHSPANN_S = 0.5    # Träger am Ende


@dataclass(frozen=True)
class PskModus:
    name: str
    baud: float

    @property
    def symbol_samples(self) -> int:
        return int(round(RATE / self.baud))

    @property
    def bandbreite(self) -> float:
        return 2 * self.baud


MODI = {"PSK31": PskModus("PSK31", 31.25), "PSK63": PskModus("PSK63", 62.5),
        "PSK125": PskModus("PSK125", 125.0)}


def ist_psk(modus: str) -> bool:
    return modus.upper() in MODI


def modus_aus_name(name: str) -> PskModus:
    try:
        return MODI[name.upper()]
    except KeyError:
        raise ValueError(f"unbekannter PSK-Modus: {name}") from None


def normalisieren(text: str) -> str:
    """Nur druckbares ASCII, Zeilenumbruch und Tab."""
    return "".join(c for c in text if c in "\n\t" or 32 <= ord(c) < 127)


def bits(text: str, modus: PskModus) -> np.ndarray:
    """Vorspann (Nullen), Zeichen mit „00“ als Trenner, Nachspann (Einsen)."""
    vor = int(VORSPANN_S * modus.baud)
    nach = int(NACHSPANN_S * modus.baud)
    teile = ["0" * vor] + [VARICODE[ord(c)] + "00" for c in normalisieren(text).replace("\n", "\r\n")]
    teile.append("1" * nach)
    return np.frombuffer("".join(teile).encode(), np.uint8) - ord("0")


def huellkurve(text: str, modus: PskModus) -> np.ndarray:
    """Vorzeichenbehaftete Amplitude bei 12 kS/s (BPSK: reelles Basisband, Phase bleibt 0)."""
    b = bits(text, modus)
    n = modus.symbol_samples
    vorzeichen = np.cumprod(np.where(b == 0, -1.0, 1.0))     # Wert am Ende jedes Symbols
    vorher = np.concatenate([[1.0], vorzeichen[:-1]])
    t = np.arange(n) / n
    kos = np.cos(np.pi * t)
    # Sprung: vorher·cos(πt/T) (über null), sonst konstant
    werte = np.where((b == 0)[:, None], vorher[:, None] * kos[None, :], vorher[:, None] * np.ones(n)[None, :])
    return werte.ravel()


def audio(text: str, modus: PskModus, f0: float = 1000.0) -> np.ndarray:
    a = huellkurve(text, modus)
    return a * np.cos(2 * np.pi * f0 * np.arange(len(a)) / RATE)


@dataclass
class PskZustand:
    freq_hz: float
    qualitaet: float      # 0 … 1 (Gleichmäßigkeit der Phasenlage)
    offen: bool           # Rauschsperre offen


class PskEmpfaenger:
    """Fortlaufender PSK-Empfang an einer Frequenz. `zufuehren()` liefert Zeichen über `melden(text)`."""

    UNTERTEILUNG = 16

    def __init__(self, melden: Callable[[str], None], modus: PskModus, f0: float = 1000.0,
                 afc: bool = True, sperre: float = 0.4):
        self.melden = melden
        self.modus = modus
        self.f0 = float(f0)
        self.afc = afc
        self.sperre = sperre
        self.dezimation = int(round(RATE / (modus.baud * self.UNTERTEILUNG)))
        self._h = signal.firwin(4 * modus.symbol_samples + 1, modus.baud * 1.1, fs=RATE)
        self._zi = np.zeros(len(self._h) - 1, complex)
        # breiter Zweig für den Fang (Frequenzsuche)
        self.suchbereich = max(SUCHBEREICH_HZ, 0.75 * modus.baud)
        self._hb = signal.firwin(4 * modus.symbol_samples + 1, modus.baud + self.suchbereich, fs=RATE)
        self._zib = np.zeros(len(self._hb) - 1, complex)
        self._such_rate = RATE / self.dezimation
        self._such = np.zeros(0, complex)
        self._such_n = int(self._such_rate / 2)        # 0,5 s
        self._such_takt = 0
        self._f_ref = self.f0          # Suchzweig mischt mit fester Bezugsfrequenz (unabhängig von der AFC)
        self._phase_ref = 0.0
        self._phase = 0.0
        self._ausw = 0
        self._takt = np.zeros(self.UNTERTEILUNG)   # gemittelte Amplitude je Lage im Symbol
        self._zaehler = 0
        self._lage = 0
        self._seit = 0
        self._vorher: complex = 0j
        self._q = 0j
        self._spitze = 1e-12
        self._pegel = 0.0
        self._code = ""
        self._null = False
        self.zustand = PskZustand(self.f0, 0.0, False)

    def setze_frequenz(self, f: float) -> None:
        self.f0 = float(f)
        self._neu_bezug()

    def _neu_bezug(self) -> None:
        self._f_ref = self.f0
        self._such = np.zeros(0, complex)
        self._q = 0j

    def zufuehren(self, a: np.ndarray) -> None:
        if not len(a):
            return
        n = np.arange(len(a))
        w = 2 * np.pi * self.f0 / RATE
        z = a * np.exp(-1j * (self._phase + w * n))
        self._phase = (self._phase + w * len(a)) % (2 * np.pi)
        y, self._zi = signal.lfilter(self._h, 1.0, z, zi=self._zi)
        wr = 2 * np.pi * self._f_ref / RATE
        zr = a * np.exp(-1j * (self._phase_ref + wr * n))
        self._phase_ref = (self._phase_ref + wr * len(a)) % (2 * np.pi)
        yb, self._zib = signal.lfilter(self._hb, 1.0, zr, zi=self._zib)
        start = (-self._ausw) % self.dezimation        # Abtastraster über Blockgrenzen fortführen
        self._ausw = (self._ausw + len(a)) % self.dezimation
        self._such = np.concatenate([self._such, yb[start::self.dezimation]])[-self._such_n:]
        for wert in y[start::self.dezimation]:
            self._wert(wert)
        self._such_takt += len(a)
        if self.afc and self._such_takt >= RATE // 4:
            self._such_takt = 0
            # auch bei offener Sperre: die Nachführung rastet sonst bei ±Baud/2 falsch ein (Phase
            # dreht dann je Symbol um 180°, das Quadrat ist ebenso gleichmäßig wie bei richtiger Lage)
            if len(self._such) == self._such_n:
                self._fangen()

    def _fangen(self) -> None:
        """BPSK quadriert → Linie bei 2·Ablage; im Suchbereich die stärkste nehmen, wenn sie deutlich ist."""
        n = 4 * self._such_n
        spek = np.abs(np.fft.fft(self._such ** 2 * np.hanning(self._such_n), n)) ** 2
        f = np.fft.fftfreq(n, 1 / self._such_rate)
        innen = np.abs(f) <= 2 * self.suchbereich
        i = int(np.argmax(np.where(innen, spek, 0)))
        if spek[i] < 30 * np.median(spek[innen]):
            return
        ziel = self._f_ref + f[i] / 2
        if abs(ziel - self.f0) > (1.0 if not self.zustand.offen else 0.15 * self.modus.baud):
            self.f0 = ziel
            self._neu_bezug()
        elif abs(self.f0 - self._f_ref) > 0.25 * self.suchbereich:
            self._neu_bezug()                           # Bezug der AFC folgen lassen

    def _wert(self, z: complex) -> None:
        i = self._zaehler % self.UNTERTEILUNG
        # Symboltakt: ohne Signal schnell (≈ 10 Symbole), eingerastet langsam (≈ 50 Symbole) nachführen
        g = 0.02 if self.zustand.offen else 0.1
        self._takt[i] = (1 - g) * self._takt[i] + g * abs(z)
        self._zaehler += 1
        self._seit += 1
        if i == self.UNTERTEILUNG - 1:
            # Lage mit größter Amplitude = Symbolgrenze; nur bei deutlichem Unterschied wechseln
            beste = int(np.argmax(self._takt))
            if self._takt[beste] > 1.05 * self._takt[self._lage]:
                self._lage = beste
        # je Symbol genau eine Entscheidung (ein Lagewechsel darf keine doppelte erzeugen)
        if i != self._lage or self._seit < self.UNTERTEILUNG // 2:
            return
        self._seit = 0
        d = z * np.conj(self._vorher)
        self._vorher = z
        if d == 0:
            return
        u2 = (d / abs(d)) ** 2                      # nur die Phase zählt (robust gegen Spitzen)
        self._q = 0.97 * self._q + 0.03 * u2
        q = abs(self._q)
        # Pegelsperre: Amplitude an der Symbolgrenze gegen die zuletzt gesehene Spitze – schließt sofort,
        # wenn das Signal endet (die Phasengüte braucht dafür rund eine Sekunde)
        self._spitze = max(abs(z), 0.99 * self._spitze)
        self._pegel = 0.7 * self._pegel + 0.3 * abs(z)
        offen = q >= self.sperre and (self.sperre == 0 or self._pegel >= 0.4 * self._spitze)
        if self.afc and offen:
            fehler = np.angle(self._q) / 2 / (2 * np.pi) * self.modus.baud   # Hz
            self.f0 += 0.05 * fehler
        self.zustand = PskZustand(self.f0, q, offen)
        self._bit(1 if d.real > 0 else 0, offen)

    def _bit(self, b: int, offen: bool) -> None:
        if b == 0:
            if self._null:
                if self._code and offen:
                    c = _ZEICHEN.get(self._code)
                    if c is not None and c != "\r":
                        self.melden(c)
                self._code = ""
            self._null = True
            return
        if self._null and self._code:
            self._code += "0"
        self._null = False
        self._code += "1"
        if len(self._code) > 12:
            self._code = ""


def dekodiere(a: np.ndarray, modus: PskModus, f0: float = 1000.0, sperre: float = 0.0) -> str:
    """Ganze Aufnahme dekodieren (Tests, Messwerkzeuge)."""
    aus: list[str] = []
    e = PskEmpfaenger(aus.append, modus, f0, sperre=sperre)
    for i in range(0, len(a), 1200):
        e.zufuehren(a[i:i + 1200])
    return "".join(aus)


