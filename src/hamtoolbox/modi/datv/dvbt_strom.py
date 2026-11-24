"""DVB-T-Empfang fortlaufend (2k, nicht hierarchisch): IQ-Blöcke hinein, TS-Pakete heraus.

1. Gleichanteil des Empfängers sperren, mischen, rational auf 8/7 · Kanal umtasten (stetig über Blockgrenzen).
2. Akquise: Symbolbeginn und Bruchteil der Trägerablage aus der Präfix-Korrelation über 40 Symbole
   (`dvbt_empfang.symbolbeginn`, Güte ≥ 0,7 – sonst Rauschen oder Signalanfang), ganzzahliger Teil (±6 Trägerabstände)
   über die Dauerpiloten zweier aufeinanderfolgender Symbole.
3. Je OFDM-Symbol: Trägerkorrektur mit absolutem Samplezähler, Auswertung wie im Prüfempfänger
   (`SymbolAuswertung`: FFT, Streupilotlage – vorhergesagt, l + 1 mod 4 –, Kanalschätzung, Symbol- und
   Bitentschachtelung). FFT-Fenster 8 Samples früh im Schutzintervall, zyklisch zurückgeschoben.
   Alle 8 Symbole Lage (±8 Samples) und Ablage aus der Präfix-Korrelation der letzten Symbole nachführen.
4. Kanalbits → FEC-Rückweg wie DVB-S (Viterbi, Entschachtelung, RS, Entwürfelung).
5. Nach Synchronverlust im Rückweg (64 Pakete ohne Sync) oder drei vergeblichen FEC-Akquisen: neue Akquise.
"""

from __future__ import annotations

import numpy as np

from hamtoolbox.modi.datv import dvbt
from hamtoolbox.modi.datv.dvbs_strom import DatvStand, FecRueckweg, c_vorstufe
from hamtoolbox.modi.datv.dvbt_empfang import SymbolAuswertung, symbolbeginn

_GUETE = 0.7                      # Präfix-Korrelation für die Akquise mindestens
_FEC_VERSUCHE = 3                 # vergebliche FEC-Akquisen → Symbollage neu suchen
_NACHFUEHREN = 8                  # Symbole je Nachführung von Lage und Ablage
_PROBE_BITS = 40_000              # Kanalbits für die FEC-Akquise
_BUENDEL = 8                      # Symbole je Aufruf des FEC-Rückwegs (weniger Aufrufe)
_VORHALT = 8                      # FFT-Fenster so viele Samples früh (im Schutzintervall): kein Übergriff


class DvbtStrom:
    def __init__(self, rate: float, par: dvbt.DvbtParameter, ablage_hz: float = 0.0):
        self.par, self.rate, self.ablage = par, rate, ablage_hz
        self.stand = DatvStand()
        self.n = dvbt.N_FFT
        z, nn = (int(v) for v in par.schutz.split("/"))
        self.g = self.n * z // nn
        self.lang = self.n + self.g
        self.fs = par.rate
        self._c = c_vorstufe(rate, self.fs, ablage_hz)
        self._sa = SymbolAuswertung(par, weich=True)
        self._fec = FecRueckweg(par.coderate, self.stand)
        self._y = np.zeros(0, np.complex128)
        self._y0 = 0                      # absoluter Sampleindex von _y[0]
        self._drehung: dict = {}
        self._neu()

    def _neu(self) -> None:
        self._pos = None                  # Beginn der Nutzzeit des nächsten Symbols in _y
        self._df = 0.0
        self._seit = 0
        self._l4 = None                   # Lage im Streupilotmuster des vorigen Symbols
        self._probe: list[np.ndarray] = []
        self._buendel: list[np.ndarray] = []
        self._versuche = 0
        self._fehler: list[float] = []
        self._leistung: list[float] = []
        self._fec.neu()
        self.stand.sync = False

    def __call__(self, iq: np.ndarray) -> list[bytes]:
        self._y = np.concatenate([self._y, self._c(iq)])
        if self._pos is None and not self._akquise():
            return []
        aus: list[bytes] = []
        while self._pos is not None and self._pos + self.n + self.lang * _NACHFUEHREN <= len(self._y):
            aus += self._symbol()
        return aus

    def _kuerzen(self, k: int) -> None:
        k = max(0, k)
        self._y = self._y[k:]
        self._y0 += k
        if self._pos is not None:
            self._pos -= k

    def _akquise(self) -> bool:
        if len(self._y) < 42 * self.lang:
            return False
        beginn, phase, guete = symbolbeginn(self._y, self.n, self.g)
        if guete < _GUETE:
            self._kuerzen(len(self._y) - 2 * self.lang)
            return False
        self._df = -phase * self.fs / (2 * np.pi * self.n)
        self._pos = beginn + self.g
        self._df += self._ganzzahlig() * self.fs / self.n
        self.stand.ablage_hz = self.ablage + self._df
        return True

    def _ganzzahlig(self, weite: int = 6) -> int:
        """Ganzzahliger Teil der Ablage (Trägerabstände): Dauerpiloten haben in jedem Symbol dieselbe Phase,
        die Korrelation zweier aufeinanderfolgender Symbole ist nur bei der richtigen Verschiebung groß."""
        n, lang = self.n, self.lang
        bins = (np.array(dvbt.CPILOTEN) - dvbt.K_MAX // 2) % n
        summe = np.zeros(2 * weite + 1)
        for s in range(4):
            a = self._pos + s * lang
            x1 = np.fft.fft(self._korrigiert(a, n))
            x2 = np.fft.fft(self._korrigiert(a + lang, n))
            for i, m in enumerate(range(-weite, weite + 1)):
                idx = (bins + m) % n
                summe[i] += np.abs(np.sum(x2[idx] * np.conj(x1[idx])))
        return int(np.argmax(summe)) - weite

    def _korrigiert(self, a: int, laenge: int) -> np.ndarray:
        """Samples ab a, um die Ablage korrigiert (Phase über den absoluten Index stetig). Der Drehvektor wird
        je (Ablage, Länge) nur einmal berechnet."""
        schluessel = (self._df, laenge)
        vek = self._drehung.get(schluessel)
        if vek is None:
            if len(self._drehung) > 4:
                self._drehung.clear()
            vek = self._drehung[schluessel] = np.exp(-2j * np.pi * self._df * np.arange(laenge) / self.fs)
        start = np.exp(-2j * np.pi * ((self._df * (self._y0 + a) / self.fs) % 1.0))
        return self._y[a:a + laenge] * (start * vek)

    def _nachfuehren(self) -> None:
        """Lage und Ablage aus der Präfix-Korrelation der kommenden Symbole (Lage ±8 Samples)."""
        n, g, lang = self.n, self.g, self.lang
        a0 = self._pos - g - 8
        if a0 < 0:
            return
        y = self._korrigiert(a0, _NACHFUEHREN * lang + n + 16)
        werte = []
        for d in range(17):
            s = 0j
            for m in range(_NACHFUEHREN - 1):
                p = d + m * lang
                s += np.sum(y[p:p + g] * np.conj(y[p + n:p + n + g]))
            werte.append(s)
        beste = int(np.argmax(np.abs(werte)))
        self._pos += beste - 8
        self._df += -0.5 * float(np.angle(werte[beste])) * self.fs / (2 * np.pi * n)
        self.stand.ablage_hz = self.ablage + self._df

    def _symbol(self) -> list[bytes]:
        if self._seit % _NACHFUEHREN == 0:
            self._nachfuehren()
        self._seit += 1
        # zyklisch zurückschieben: gleicher Inhalt wie das ideale Fenster, aber Abstand zum nächsten Symbol
        erwartet = None if self._l4 is None else (self._l4 + 1) % 4
        bits, f, l = self._sa(np.roll(self._korrigiert(self._pos - _VORHALT, self.n), -_VORHALT), erwartet)
        self._l4 = self._sa.l4
        self._pos += self.lang
        self._kuerzen(self._pos - self.lang - 16)
        self.stand.rahmen += 1
        self._fehler.append(f)
        self._leistung.append(l)
        if len(self._fehler) >= 8:
            self.stand.mer(float(10 * np.log10(np.median(self._leistung) / (np.median(self._fehler) + 1e-12))))
            self._fehler, self._leistung = [], []
        if self._fec.schluessel is None:
            self._probe.append(bits)
            alle = np.concatenate(self._probe)
            if len(alle) < _PROBE_BITS:
                return []
            self._probe = []
            if not self._fec.akquise([(0, alle[-_PROBE_BITS:])]):
                self._versuche += 1
                if self._versuche >= _FEC_VERSUCHE:
                    self._neu()                             # Lage oder Ablage falsch: von vorn
                return []
            bits = alle[-_PROBE_BITS:]
        self._buendel.append(bits)
        if len(self._buendel) < _BUENDEL:
            return []
        aus = self._fec(np.concatenate(self._buendel))
        self._buendel = []
        if self._fec.verloren:
            self._neu()
        return aus
