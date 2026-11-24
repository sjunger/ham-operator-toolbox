"""PAL-FBAS-Signal (625 Zeilen, 25 Bilder/s, Zeilensprung) aus RGB-Bildern und Rasterung zurück zum Bild.

Pegel in Volt wie am Videoausgang: Synchronboden −0,3 V, Austast-/Schwarzwert 0 V, Weiß 0,7 V. Farbe nach
PAL (U/V auf 4,43361875 MHz, V-Schalter zeilenweise, Burst 10 Schwingungen bei ±135°). Die Phase des
Farbträgers folgt dem absoluten Sample-Index, damit die Bildfolge lückenlos ist.

Vertikal nach ITU-R BT.470 (625 Zeilen): Vor- und Nachtrabanten (je 5 Halbzeilen, 2,35 µs) und
5 Halbzeilen Bildsynchronimpuls (27,3 µs) je Halbbild; aktive Zeilen 23–310 (erstes) und 336–623 (zweites
Halbbild), aktiver Zeileninhalt 10,5 … 62,5 µs nach der Vorderflanke des Zeilensynchronimpulses.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal as sp

ZEILEN = 625
ZEILENFREQUENZ = 15_625.0
BILDRATE = 25.0
FSC = 4_433_618.75                 # Farbträger
AKTIV_ZEILEN = 576
SYNC_V, WEISS_V = -0.3, 0.7
H_SYNC_US, EQ_US, BREIT_US = 4.7, 2.35, 27.3
AKTIV_BEGINN_US, AKTIV_US = 10.5, 52.0
BURST_BEGINN_US, BURST_US, BURST_V = 5.6, 2.25, 0.15


def zeilenlaenge(rate: float) -> int:
    n = rate / ZEILENFREQUENZ
    if abs(n - round(n)) > 1e-6:
        raise ValueError(f"Abtastrate {rate} ist kein Vielfaches der Zeilenfrequenz")
    return int(round(n))


def aktiv_breite(rate: float) -> int:
    """Samples des aktiven Zeileninhalts = Bildbreite in Pixeln für die Quelle (10 MS/s: 520)."""
    return int(round(AKTIV_US * 1e-6 * rate))


def _halbzeilen_art() -> np.ndarray:
    """Art jeder der 1250 Halbzeilen: 0 = nichts, 1 = Zeilensync, 2 = Trabant, 3 = Bildsync."""
    art = np.zeros(2 * ZEILEN, np.int8)
    art[0::2] = 1

    def setze(zeile: int, haelfte: int, wert: int) -> None:
        art[2 * (zeile - 1) + haelfte] = wert

    for z in (1, 2):
        setze(z, 0, 3), setze(z, 1, 3)
    setze(3, 0, 3)
    for z, h in ((3, 1), (4, 0), (4, 1), (5, 0), (5, 1), (623, 1), (624, 0), (624, 1), (625, 0), (625, 1),
                 (311, 0), (311, 1), (312, 0), (312, 1), (313, 0), (316, 0), (316, 1), (317, 0), (317, 1),
                 (318, 0)):
        setze(z, h, 2)
    setze(313, 1, 3)
    for z in (314, 315):
        setze(z, 0, 3), setze(z, 1, 3)
    setze(318, 1, 0)
    return art


_HALBZEILEN = _halbzeilen_art()
_BURST_ZEILEN = np.zeros(ZEILEN, bool)
_BURST_ZEILEN[6:310] = True        # Zeilen 7–310
_BURST_ZEILEN[319:622] = True      # Zeilen 320–622


def aktive_zeilen() -> np.ndarray:
    """Zeilennummer (0-basiert) jeder Bildzeile 0 … 575 im Vollbild (Halbbild 1 gerade, 2 ungerade Zeilen)."""
    z = np.empty(AKTIV_ZEILEN, int)
    z[0::2] = np.arange(22, 310)       # Zeilen 23–310
    z[1::2] = np.arange(335, 623)      # Zeilen 336–623
    return z


@dataclass
class FbasErzeuger:
    """Erzeugt fortlaufend FBAS-Vollbilder bei `rate` (Vielfaches von 15625 Hz, z. B. 10 oder 20 MS/s)."""
    rate: float
    farbe: bool = True

    def __post_init__(self) -> None:
        self.n_zeile = zeilenlaenge(self.rate)
        self.breite = aktiv_breite(self.rate)
        us = self.rate * 1e-6
        n, halb = self.n_zeile, self.n_zeile // 2
        # Synchrongerüst eines Vollbilds (ohne Bildinhalt und Burst)
        gr = np.zeros((2 * ZEILEN, halb))
        breite = {1: H_SYNC_US, 2: EQ_US, 3: BREIT_US}
        for a, d in breite.items():
            gr[_HALBZEILEN == a, :int(round(d * us))] = SYNC_V
        self._geruest = gr.reshape(ZEILEN, n).astype(np.float32)
        self._a0 = int(round(AKTIV_BEGINN_US * us))
        self._b0, self._b1 = int(round(BURST_BEGINN_US * us)), int(round((BURST_BEGINN_US + BURST_US) * us))
        self._zeilen = aktive_zeilen()
        self._k = 0                      # absoluter Sample-Index (Farbträgerphase)
        self._zeile_abs = 0              # absolute Zeilennummer (V-Schalter)
        # Flanken weich (≈ 200 ns), damit das Signal nicht unnötig breit wird
        self._glatt = np.hanning(max(3, int(round(0.25 * us)) | 1))
        self._glatt /= self._glatt.sum()
        tief = 1.3e6 / (self.rate / 2)
        self._uv_tief = sp.firwin(31, min(0.99, tief))

    def vollbild(self, rgb: np.ndarray) -> np.ndarray:
        """RGB-Bild (576 × breite × 3, uint8) → FBAS eines Vollbilds (625 · n_zeile Samples, Volt)."""
        if rgb.shape[:2] != (AKTIV_ZEILEN, self.breite):
            raise ValueError(f"Bild muss {AKTIV_ZEILEN} × {self.breite} sein, nicht {rgb.shape[:2]}")
        f = rgb.astype(np.float32) / 255.0
        y = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
        v = self._geruest.astype(np.float32)
        sp_a = slice(self._a0, self._a0 + self.breite)
        v[self._zeilen, sp_a] = WEISS_V * y
        if self.farbe:
            u_s = WEISS_V * 0.493 * (f[..., 2] - y)
            v_s = WEISS_V * 0.877 * (f[..., 0] - y)
            u_s = sp.oaconvolve(u_s, self._uv_tief[None, :], mode="same", axes=1)
            v_s = sp.oaconvolve(v_s, self._uv_tief[None, :], mode="same", axes=1)
            s_a, vc_a, burst = self._traeger()
            v[self._zeilen, sp_a] += u_s * s_a + v_s * vc_a
            v[_BURST_ZEILEN, self._b0:self._b1] += burst
        self._k += ZEILEN * self.n_zeile
        self._zeile_abs += ZEILEN
        x = v.ravel()
        return sp.oaconvolve(x, self._glatt.astype(np.float32), mode="same").astype(np.float32)


    def _traeger(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Farbträger im aktiven Bereich (sin, ±cos mit V-Schalter) und Burst für das nächste Vollbild.
        Die PAL-Phasenfolge wiederholt sich nach 4 Vollbildern; sie wird nur einmal je Lage berechnet."""
        if not hasattr(self, "_cache"):
            self._cache: dict[tuple[int, int], tuple] = {}
        schluessel = (self._k % (4 * ZEILEN * self.n_zeile) if abs(FSC / self.rate * 4 * ZEILEN * self.n_zeile
                                                                  % 1.0) < 1e-6 else self._k, self._zeile_abs % 2)
        if schluessel not in self._cache:
            k = self._k + np.arange(ZEILEN * self.n_zeile, dtype=np.float64).reshape(ZEILEN, self.n_zeile)
            ph = 2 * np.pi * ((FSC / self.rate * k) % 1.0)
            schalter = np.where((self._zeile_abs + np.arange(ZEILEN)) % 2 == 0, 1.0, -1.0)
            s, c = np.sin(ph), np.cos(ph)
            zs, sp_a, b, bz = self._zeilen, slice(self._a0, self._a0 + self.breite), slice(self._b0, self._b1), _BURST_ZEILEN
            eintrag = (s[zs, sp_a].astype(np.float32), (schalter[zs, None] * c[zs, sp_a]).astype(np.float32),
                       (BURST_V * (-0.7071 * s[bz, b] + schalter[bz, None] * 0.7071 * c[bz, b])).astype(np.float32))
            if len(self._cache) >= 8:
                self._cache.clear()
            self._cache[schluessel] = eintrag
        return self._cache[schluessel]


# --- Empfang: FBAS → Bild ------------------------------------------------------------------------
@dataclass
class Halbbild:
    nummer: int                       # 1 oder 2
    zeilen: np.ndarray                # 288 × breite, 0 … 1 (Schwarz … Weiß)


class Rasterung:
    """Sucht im FBAS (Synchronimpulse nach unten) Halbbilder und setzt sie zu Vollbildern zusammen."""

    def __init__(self, rate: float, breite: int = 520, farbfilter: bool = True):
        self.rate = rate
        self.n_zeile = zeilenlaenge(rate)
        self.breite = breite
        self.letzte: dict[int, np.ndarray] = {}
        self.halbbilder = 0
        tief = 3.0e6 / (rate / 2)
        self._tief = sp.firwin(41, min(0.99, tief)) if farbfilter else None

    def halbbilder_suchen(self, v: np.ndarray) -> list[Halbbild]:
        """Alle vollständigen Halbbilder in `v` (FBAS, beliebige Skalierung, Sync unten)."""
        if self._tief is not None:
            v = np.convolve(v, self._tief, mode="same")
        unten, oben = np.percentile(v, [0.5, 99.5])
        if oben - unten <= 0:
            return []
        schwelle = unten + 0.3 * (oben - unten)
        tief = v < schwelle
        d = np.diff(tief.astype(np.int8))
        fallend = np.flatnonzero(d == 1) + 1
        steigend = np.flatnonzero(d == -1) + 1
        if len(fallend) < 10 or len(steigend) < 10:
            return []
        steigend = steigend[np.searchsorted(steigend, fallend[0]):]
        m = min(len(fallend), len(steigend))
        fallend, steigend = fallend[:m], steigend[:m]
        dauer = (steigend - fallend) / self.rate * 1e6
        breit = np.flatnonzero(dauer > 15.0)
        hsync = fallend[(dauer > 3.5) & (dauer < 6.5)]
        if len(breit) == 0 or len(hsync) == 0:
            return []
        # Anfang jeder Folge von Bildsynchronimpulsen
        starts = breit[np.concatenate([[True], np.diff(breit) > 1])]
        ergebnis = []
        for s in starts:
            f0 = fallend[s]
            i = np.searchsorted(hsync, f0) - 1
            if i < 0:
                continue
            abstand = (f0 - hsync[i]) / self.n_zeile
            if abs(abstand - 3.0) < 0.2:
                nummer, zeile1 = 1, f0                         # Bildsync beginnt mit Zeile 1
                erste = zeile1 + 22 * self.n_zeile             # Zeile 23
            elif abs(abstand - 3.5) < 0.2:
                nummer, zeile1 = 2, f0 - self.n_zeile / 2      # Mitte von Zeile 313
                erste = zeile1 + 23 * self.n_zeile             # Zeile 336
            else:
                continue
            letzte_zeile = erste + 288 * self.n_zeile
            if letzte_zeile + self.n_zeile > len(v):
                continue
            zeilen = self._zeilen(v, hsync, schwelle, erste, 288)
            if zeilen is not None:
                ergebnis.append(Halbbild(nummer, zeilen))
        return ergebnis

    def _zeilen(self, v: np.ndarray, hsync: np.ndarray, schwelle: float, erste: float, anzahl: int):
        soll = erste + np.arange(anzahl) * self.n_zeile
        j = np.clip(np.searchsorted(hsync, soll - self.n_zeile // 8), 0, len(hsync) - 1)
        kante = hsync[j].astype(float)
        weg = np.abs(kante - soll) > self.n_zeile // 8
        kante[weg] = soll[weg]                                  # fehlender Impuls: Sollposition
        # Flanke auf Bruchteile eines Samples
        k = kante.astype(int)
        a, b = v[np.clip(k - 1, 0, len(v) - 1)], v[np.clip(k, 0, len(v) - 1)]
        kante = k - 1 + np.clip((a - schwelle) / np.where(a - b == 0, 1, a - b), 0, 1)
        us = self.rate * 1e-6
        # Pegel je Zeile: Synchronboden und Schwarzschulter (hinter dem Burst)
        idx_sync = (kante[:, None] + np.linspace(1.0, 3.5, 8)[None, :] * us).astype(int)
        idx_schw = (kante[:, None] + np.linspace(8.2, 10.2, 10)[None, :] * us).astype(int)
        sync = np.median(v[np.clip(idx_sync, 0, len(v) - 1)])
        schwarz = np.median(v[np.clip(idx_schw, 0, len(v) - 1)])
        hub = (schwarz - sync) / (-SYNC_V) * WEISS_V
        if hub <= 0:
            return None
        pos = kante[:, None] + AKTIV_BEGINN_US * us + (np.arange(self.breite) + 0.5) * (AKTIV_US * us / self.breite)
        werte = np.interp(pos.ravel(), np.arange(len(v)), v).reshape(anzahl, self.breite)
        return np.clip((werte - schwarz) / hub, 0.0, 1.0)

    def einspeisen(self, v: np.ndarray) -> np.ndarray | None:
        """FBAS-Abschnitt verarbeiten; liefert das neueste Vollbild (576 × breite, uint8) oder None."""
        neu = self.halbbilder_suchen(v)
        for h in neu:
            self.letzte[h.nummer] = h.zeilen
            self.halbbilder += 1
        if not neu or 1 not in self.letzte or 2 not in self.letzte:
            return None
        bild = np.empty((AKTIV_ZEILEN, self.breite), np.float32)
        bild[0::2], bild[1::2] = self.letzte[1], self.letzte[2]
        return (bild * 255).astype(np.uint8)
