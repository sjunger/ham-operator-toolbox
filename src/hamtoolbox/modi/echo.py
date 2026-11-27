"""EME-Echotest (wie WSJT-X „Echo“): einen Ton senden, auf Empfang gehen und das eigene Echo nach der Laufzeit
(2,4 … 2,7 s) aufnehmen; die Spektren mehrerer Zyklen mitteln. Ergebnis je Zyklus und gemittelt: Pegel über dem
Rauschen, Ablage gegenüber der erwarteten Frequenz (Ton + Echo-Doppler) und Breite des Echos (Libration).

Zeitplan: Sendedauer höchstens `TX_MAX_S`, bei Halbduplex an einem Gerät zusätzlich so kurz, dass Senden und
Umschalten vor dem Eintreffen des Echos fertig sind (Laufzeit − Umschaltzeit). Das Empfangsfenster beginnt bei
Sendebeginn + Laufzeit und ist so lang wie die Aussendung. Prüfbetrieb über Kabel: Laufzeit 0, Fenster während der
Aussendung (getrennte Sende- und Empfangsgeräte).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

import numpy as np

RATE = 12_000
TX_MAX_S = 2.304            # wie WSJT-X
ZYKLUS_S = 6.0
NFFT = 32_768               # 0,37 Hz je Bin bei 12 kS/s
SUCHE_HZ = 300.0            # ausgewerteter Bereich um die erwartete Frequenz
RAND_S = 0.1                # Fensterränder auslassen (Ein-/Ausschwingen)


@dataclass
class Plan:
    tx_von: float
    tx_bis: float
    rx_von: float
    rx_bis: float

    @property
    def tx_dauer(self) -> float:
        return self.tx_bis - self.tx_von


def plan(t0: float, laufzeit_s: float, umschalten_s: float = 0.0, kabel: bool = False) -> Plan:
    """Zeitplan eines Zyklus ab Sendebeginn t0."""
    if kabel:
        dauer = TX_MAX_S
        return Plan(t0, t0 + dauer, t0 + 0.3, t0 + dauer - 0.2)
    dauer = min(TX_MAX_S, laufzeit_s - umschalten_s)
    if dauer < 0.5:
        raise ValueError(f"Switching time {umschalten_s:.2f} s too long for the delay {laufzeit_s:.2f} s")
    return Plan(t0, t0 + dauer, t0 + laufzeit_s + RAND_S, t0 + laufzeit_s + dauer - RAND_S)


class Sammler:
    """Nimmt Basisband-Stücke (UTC des ersten Samples, 12 kS/s komplex) und schneidet das Fenster [von, bis) aus."""

    def __init__(self, von: float, bis: float):
        self.von, self.bis = von, bis
        self.n = int(round((bis - von) * RATE))
        self.daten = np.zeros(self.n, np.complex64)
        self.gefuellt = 0
        self._lock = threading.Lock()

    def fuettern(self, t0: float | None, y: np.ndarray) -> None:
        if t0 is None or not len(y):
            return
        a = int(round((t0 - self.von) * RATE))
        lo, hi = max(0, a), min(self.n, a + len(y))
        if hi <= lo:
            return
        with self._lock:
            self.daten[lo:hi] = y[lo - a:hi - a]
            self.gefuellt += hi - lo

    @property
    def fertig(self) -> bool:
        return self.gefuellt >= 0.9 * self.n


@dataclass
class Ergebnis:
    zyklus: int
    snr_db: float          # Spitze über Rauschen im 0,37-Hz-Bin (geglättet)
    snr_2500_db: float     # auf 2500 Hz Rauschbandbreite umgerechnet (Vergleich mit Q65/JT65)
    df_hz: float           # Ablage gegenüber der erwarteten Frequenz
    breite_hz: float       # −3-dB-Breite des Echos
    erkannt: bool


@dataclass
class Auswertung:
    zyklen: int = 0
    summe: np.ndarray | None = None
    letzte: list[Ergebnis] = field(default_factory=list)
    frequenzen: np.ndarray | None = None
    letztes: np.ndarray | None = None

    def _spektrum(self, x: np.ndarray, f_erwartet: float) -> tuple[np.ndarray, np.ndarray]:
        x = x - np.mean(x)
        w = np.hanning(len(x)).astype(np.float32)
        s = np.abs(np.fft.fftshift(np.fft.fft(x * w, NFFT))) ** 2
        f = np.fft.fftshift(np.fft.fftfreq(NFFT, 1 / RATE))
        m = np.abs(f - f_erwartet) <= SUCHE_HZ
        return f[m] - f_erwartet, s[m]

    @staticmethod
    def bewerten(rel_f: np.ndarray, s: np.ndarray, zyklus: int, n_mittel: int = 1) -> Ergebnis:
        """Spitze, Rauschen (Mittel außerhalb der Spitze), Ablage, −3-dB-Breite und S/N in 2500 Hz eines
        (gemittelten) Spektrums."""
        bin_hz = RATE / NFFT
        g = np.convolve(s, np.ones(5) / 5, mode="same")             # ≈ 1,8 Hz glätten
        i = int(np.argmax(g))
        aussen = np.abs(rel_f - rel_f[i]) > 25.0
        rausch = max(float(np.mean(s[aussen])) if np.any(aussen) else float(np.mean(s)), 1e-30)
        snr = 10 * np.log10(g[i] / rausch)
        halb = (g[i] + rausch) / 2
        lo = i
        while lo > 0 and g[lo] > halb:
            lo -= 1
        hi = i
        while hi < len(g) - 1 and g[hi] > halb:
            hi += 1
        breite = max(bin_hz, float(rel_f[hi] - rel_f[lo]) - 4 * bin_hz)   # Glättung (5 Bins) abziehen
        # Signalleistung: Summe über die Spitze abzüglich Rauschen. Nach Parseval ist die Summe über die Bins
        # NFFT·A²·Σw² und das Rauschen je Bin σ²·Σw², also S/N(2500 Hz) = Summe / (Rauschen je Bin · 2500/Bin)
        spitze = np.abs(rel_f - rel_f[i]) <= max(3.0, breite)
        signal = max(float(np.sum(s[spitze] - rausch)), 1e-30)
        snr_2500 = 10 * np.log10(signal / (rausch * 2500.0 / bin_hz))
        # erkannt: Spitze deutlich über den Schwankungen des Rauschens (Mittelung senkt sie)
        schwelle = 10 * np.log10(1 + 4.0 / np.sqrt(5 * max(1, n_mittel)))
        return Ergebnis(zyklus, float(snr), float(snr_2500), float(rel_f[i]), breite, bool(snr > schwelle + 3))

    def zufuegen(self, x: np.ndarray, f_erwartet: float) -> tuple[Ergebnis, Ergebnis]:
        """Ein Zyklus: (Ergebnis dieses Zyklus, gemitteltes Ergebnis)."""
        rel, s = self._spektrum(x, f_erwartet)
        self.zyklen += 1
        self.frequenzen = rel
        self.summe = s if self.summe is None else self.summe + s
        self.letztes = s
        einzel = self.bewerten(rel, s, self.zyklen)
        mittel = self.bewerten(rel, self.summe / self.zyklen, self.zyklen, self.zyklen)
        self.letzte.append(einzel)
        return einzel, mittel

    @property
    def mittel(self) -> np.ndarray | None:
        return None if self.summe is None else self.summe / self.zyklen


def ton(f_hz: float, dauer_s: float, rate: int = 8_000, pegel: float = 0.5) -> np.ndarray:
    """Sendeton (int16) mit 10 ms weichen Flanken."""
    n = int(round(dauer_s * rate))
    t = np.arange(n) / rate
    a = np.sin(2 * np.pi * f_hz * t)
    k = int(0.01 * rate)
    huell = np.ones(n)
    huell[:k] = 0.5 - 0.5 * np.cos(np.pi * np.arange(k) / k)
    huell[-k:] = huell[:k][::-1]
    return (pegel * 32767 * a * huell).astype(np.int16)


class Ablauf:
    """Zyklen des Echotests, unabhängig von der Oberfläche.

    `senden(audio8k, dauer_s)` sendet den Ton und kehrt nach dem Ende zurück (Halbduplex: Empfang danach wieder an);
    `sammler_setzen(Sammler | None)` meldet der Empfangsseite das aktuelle Fenster; `mond(t)` liefert
    (Laufzeit s, Echo-Doppler Hz auf der Signalfrequenz, erwartete Breite Hz) zur Zeit t; `rx_versatz()` die schon
    im Kanal angebrachte Doppler-Nachführung; `melden(art, daten)` geht an die Anzeige ("zustand", "ergebnis",
    "ende")."""

    def __init__(self, senden, sammler_setzen, mond, melden, ton_hz: float = 1500.0, umschalten_s: float = 0.05,
                 kabel: bool = False, rx_versatz=lambda: 0.0, zyklus_s: float = ZYKLUS_S, vorlauf_s: float = 0.5):
        self.senden, self.sammler_setzen, self.mond, self.melden = senden, sammler_setzen, mond, melden
        self.ton_hz, self.umschalten_s, self.kabel = ton_hz, umschalten_s, kabel
        self.rx_versatz, self.zyklus_s, self.vorlauf_s = rx_versatz, zyklus_s, vorlauf_s
        self.auswertung = Auswertung()

    def zyklus(self, stopp: threading.Event) -> bool:
        """Ein Zyklus; False, wenn abgebrochen."""
        import time
        aus = self.auswertung
        t0 = time.time() + self.vorlauf_s
        laufzeit, _, breite = self.mond(t0)
        if self.kabel:
            laufzeit, breite = 0.0, 0.0
        p = plan(t0, laufzeit, self.umschalten_s, self.kabel)
        doppler = 0.0 if self.kabel else self.mond((p.rx_von + p.rx_bis) / 2)[1]
        f_erw = self.ton_hz + doppler - self.rx_versatz()
        sammler = Sammler(p.rx_von, p.rx_bis)
        self.sammler_setzen(sammler)
        audio = ton(self.ton_hz, p.tx_dauer)
        warten = t0 - time.time()
        if warten > 0 and stopp.wait(warten):
            return False
        self.melden("zustand", f"Cycle {aus.zyklen + 1}: transmitting {p.tx_dauer:.2f} s tone {self.ton_hz:.0f} Hz, "
                               f"Laufzeit {laufzeit:.3f} s, erwarte {f_erw:.1f} Hz (Doppler {doppler:+.1f} Hz)")
        self.senden(audio, p.tx_dauer)
        rest = p.rx_bis + 0.4 - time.time()
        if rest > 0 and stopp.wait(rest):
            return False
        self.sammler_setzen(None)
        if not sammler.fertig:
            self.melden("zustand", f"Cycle {aus.zyklen + 1}: receive window incomplete "
                                   f"({sammler.gefuellt / max(1, sammler.n):.0%}) – switching too slow?")
        else:
            einzel, mittel = aus.zufuegen(sammler.daten, f_erw)
            self.melden("ergebnis", {"einzel": einzel, "mittel": mittel, "f": aus.frequenzen,
                                     "mittel_spektrum": aus.mittel, "einzel_spektrum": aus.letztes,
                                     "erwartet_breite": breite})
        ende = t0 + self.zyklus_s - time.time()
        return not (ende > 0 and stopp.wait(ende))

    def lauf(self, stopp: threading.Event) -> None:
        try:
            while not stopp.is_set() and self.zyklus(stopp):
                pass
            self.melden("ende", f"Echo test finished after {self.auswertung.zyklen} cycles.")
        finally:
            self.sammler_setzen(None)
