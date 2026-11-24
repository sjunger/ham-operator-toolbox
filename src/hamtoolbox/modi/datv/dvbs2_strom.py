"""DVB-S2-Empfang fortlaufend (CCM, ein bekannter MODCOD): IQ-Blöcke hinein, TS-Pakete heraus.

1. Symbolvorstufe wie bei DVB-S (Mischen, Umtasten, RRC, Symboltakt ohne Symbolverlust).
2. Akquise: Rahmensuche und Trägerablage wie im Prüfempfänger (`dvbs2_empfang.rahmen_suchen`); gültig erst,
   wenn einer der ersten Rahmen die LDPC-Prüfung besteht (sonst war es Rauschen).
3. Je Rahmen: Beginn in ±4 Symbolen um die erwartete Lage nachsuchen (Taktschlupf), dekodieren
   (`rahmen_dekodieren`: Phase aus Kopf und Piloten, LDPC, BB-Entwürfelung), Ablage über die Drehung des
   Kopfs von Rahmen zu Rahmen nachführen, Nutzerpakete über SYNCD auch über Rahmengrenzen zusammensetzen.
4. Nach 10 Rahmen in Folge ohne LDPC-Erfolg: neue Akquise.
"""

from __future__ import annotations

import numpy as np

from hamtoolbox.modi.datv import dvbs2 as s2
from hamtoolbox.modi.datv.dvbs2_empfang import _kopf, bb_pakete, rahmen_dekodieren, rahmen_suchen
from hamtoolbox.modi.datv.dvbs_strom import DatvStand, Symbolvorstufe

_VERLUST = 10                     # Rahmen ohne LDPC-Erfolg in Folge → neue Akquise
_NACHFUEHRUNG = 0.3               # Schleifenverstärkung der Ablage-Nachführung je Rahmen


class Dvbs2Strom:
    def __init__(self, rate: float, par: s2.Dvbs2Parameter, ablage_hz: float = 0.0):
        self.par, self.ablage = par, ablage_hz
        self.stand = DatvStand()
        self._vor = Symbolvorstufe(rate, par.symbolrate, ablage_hz, par.alpha)
        self.lang = par.symbole_je_rahmen
        kopf = _kopf(par)
        self._dk = kopf[1:] * np.conj(kopf[:-1])
        self._s = np.zeros(0, np.complex128)
        self._s0 = 0                     # absoluter Symbolindex von _s[0]
        self._neu()

    def _neu(self) -> None:
        self._b = None                   # Beginn des nächsten Rahmens in _s
        self._df = 0.0
        self._ph = None                  # (absoluter Beginn, Kopfphase) des vorigen Rahmens
        self._rest = None                # angefangenes Nutzerpaket
        self._fehl = 0
        self.stand.sync = False

    def __call__(self, iq: np.ndarray) -> list[bytes]:
        for blk in self._vor(iq):
            self._s = np.concatenate([self._s, blk])
        if self._b is None and not self._akquise():
            return []
        aus: list[bytes] = []
        while self._b is not None and self._b + self.lang + 8 <= len(self._s):
            aus += self._rahmen()
        return aus

    def _akquise(self) -> bool:
        lang = self.lang
        if len(self._s) < 4 * lang:
            return False
        gefunden = rahmen_suchen(self._s, self.par, max_rahmen=3)
        if gefunden:
            beginne, df = gefunden
            for b in beginne[:2]:
                r = self._s[b:b + lang] * np.exp(-2j * np.pi * df * np.arange(lang) / self.par.symbolrate)
                bb, _, _ = rahmen_dekodieren(r / (np.sqrt(np.mean(np.abs(r) ** 2)) + 1e-12), self.par)
                if bb is not None:
                    self._b, self._df = b, df
                    self.stand.akquisen += 1
                    self.stand.sync = True
                    return True
        self._kuerzen(len(self._s) - (lang + 100))         # Rauschen oder kein Rahmen: weiter sammeln
        return False

    def _rahmen(self) -> list[bytes]:
        lang, sr = self.lang, self.par.symbolrate
        lo = max(0, self._b - 4)
        seg = self._s[lo:self._b + 5 + 90]
        d = seg[1:] * np.conj(seg[:-1])
        b = lo + int(np.argmax(np.abs(np.correlate(d, self._dk, mode="valid"))))
        r = self._s[b:b + lang] * np.exp(-2j * np.pi * self._df * np.arange(lang) / sr)
        r = r / (np.sqrt(np.mean(np.abs(r) ** 2)) + 1e-12)
        bb, sigma2, ph = rahmen_dekodieren(r, self.par)
        b_abs = self._s0 + b
        if self._ph is not None:
            # gemessene Drehung des Kopfs gegen die mit der bisherigen Ablage erwartete
            abstand = b_abs - self._ph[0]
            dreh = float(np.angle(np.exp(1j * (ph - self._ph[1] - 2 * np.pi * self._df * abstand / sr))))
            self._df += _NACHFUEHRUNG * dreh / (2 * np.pi * abstand) * sr
        self._ph = (b_abs, ph)
        self.stand.rahmen += 1
        self.stand.mer(float(10 * np.log10(1 / sigma2)))
        self.stand.ablage_hz = self.ablage + self._df
        self._kuerzen(b + lang - 8)
        self._b = 8
        if bb is None:
            self._rest = None
            self._fehl += 1
            if self._fehl >= _VERLUST:
                self._neu()
            return []
        self._fehl = 0
        self.stand.rahmen_ok += 1
        pakete, self._rest = bb_pakete(bb, self._rest)
        self.stand.pakete += len(pakete)
        return pakete

    def _kuerzen(self, n: int) -> None:
        n = max(0, n)
        self._s = self._s[n:]
        self._s0 += n
