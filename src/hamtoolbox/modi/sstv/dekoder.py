"""SSTV-Empfang (übernommen aus KV4P Desk): VIS erkennen, Bild zeilenweise dekodieren, Schrägkorrektur.

Ablauf: Augenblicksfrequenz (Mischen auf 1900 Hz, Tiefpass, Phasendifferenz) →
VIS-Suche auf einem 1-ms-Raster → nach dem VIS Zeile für Zeile dekodieren, sobald
die Samples da sind (Live-Aufbau). Jeder gefundene Synchronimpuls geht in eine
robuste Geradenanpassung ein; am Ende wird das Bild mit dieser Zeitachse neu
dekodiert, das gleicht Taktabweichungen zwischen Sender und Empfänger aus (Slant).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from PIL import Image
from scipy import signal

from .modi import F_SCHWARZ, F_SYNC, F_VIS_LEADER, F_WEISS, MODI, SstvModus

log = logging.getLogger("hamtoolbox.sstv")

SYNC_SUCHE_MS = 6.0  # so weit darf ein Sync vom Zeitmodell abweichen
# Frequenzablage (SSB-Verstimmung, Drift): am VIS-Vorspann gemessen und für das Bild abgezogen
MAX_ABLAGE_HZ = 250.0
# Solange noch kein Sync gefunden ist, breiter suchen: Viele Sender (MMSSTV u. a.)
# setzen bei Scottie nach dem VIS einen zusätzlichen Start-Sync von 9 ms, PySSTV nicht.
SYNC_SUCHE_ANFANG_MS = 30.0
OHNE_SYNC_ENDE = 12  # so viele Perioden ohne Sync in Folge: Sendung vorbei


class Frequenzschaetzer:
    """Audio → Augenblicksfrequenz in Hz (zustandsbehaftet, blockweise)."""

    def __init__(self, rate: int) -> None:
        self.rate = rate
        self._tp = signal.butter(4, 900 / (rate / 2), output="sos")
        self._zi = np.zeros((self._tp.shape[0], 2), complex)
        self._n = 0
        self._letzter = 1 + 0j

    def __call__(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, np.float64)
        t = (self._n + np.arange(len(x))) / self.rate
        self._n += len(x)
        z = x * np.exp(-2j * np.pi * F_VIS_LEADER * t)
        z, self._zi = signal.sosfilt(self._tp, z, zi=self._zi)
        vorher = np.concatenate([[self._letzter], z[:-1]])
        if len(z):
            self._letzter = z[-1]
        return F_VIS_LEADER + np.angle(z * np.conj(vorher)) * self.rate / (2 * np.pi)


@dataclass
class Bild:
    modus: SstvModus
    beginn: float  # time.time() beim VIS
    pixel: np.ndarray  # hoehe × breite × 3, Kanäle je nach modus.farbe
    zeilen: int = 0  # so viele sind dekodiert (Live-Aufbau)
    vollstaendig: bool = False
    syncs: list[tuple[int, float]] = field(default_factory=list)

    def als_rgb(self) -> Image.Image:
        bild = Image.fromarray(self.pixel.astype(np.uint8), self.modus.farbe)
        return bild.convert("RGB")


class SstvDekoder:
    """Samples einspeisen; Rückrufe für neues Bild, neue Zeilen und fertiges Bild."""

    def __init__(self, rate: int = 16000, uhr: Callable[[], float] = time.time) -> None:
        self.rate = rate
        self._uhr = uhr
        self._f = Frequenzschaetzer(rate)
        self._frequenz = np.zeros(0, np.float32)  # seit _basis
        self._basis = 0  # Sampleindex von _frequenz[0]
        self._ms_ab = 0  # bis hierher (Sample) ist die VIS-Suche gelaufen
        self.bild: Bild | None = None
        self._t0 = 0.0  # Ende des VIS (Sampleindex, absolut)
        self._a = self._b = 0.0  # Zeitmodell: Sync der Periode k bei a + b·k (Samples)
        self._ohne_sync = 0
        self.ablage_hz = 0.0  # gemessene Verstimmung des laufenden Bildes
        self.bei_beginn: Callable[[Bild], None] = lambda b: None
        self.bei_zeilen: Callable[[Bild], None] = lambda b: None
        self.bei_fertig: Callable[[Bild], None] = lambda b: None

    # --- Eingang ------------------------------------------------------------

    def verarbeiten(self, x: np.ndarray) -> None:
        f = self._f(x).astype(np.float32)
        if self.bild is not None and self.ablage_hz:
            f -= np.float32(self.ablage_hz)
        self._frequenz = np.concatenate([self._frequenz, f])
        if self.bild is None:
            self._vis_suchen()
        if self.bild is not None:
            self._zeilen_dekodieren()
        self._kuerzen()

    def abbrechen(self) -> None:
        """Laufendes Bild mit dem bisher Empfangenen abschließen."""
        if self.bild is not None:
            self._abschliessen()

    # --- VIS ----------------------------------------------------------------

    def _vis_suchen(self) -> None:
        ms = self.rate // 1000
        f = self._frequenz
        anfang = max(0, (self._ms_ab - self._basis) // ms)
        n = len(f) // ms
        if n < 650:
            return
        fms = f[: n * ms].reshape(n, ms).mean(axis=1)
        # Startbit (1200 Hz, 30 ms) nach mindestens 150 ms Vorspann (1900 Hz), dann 8 Bits + Stopbit
        for i in range(max(anfang, 160), n - 300):
            # Flanke Vorspann → Startbit (700 Hz tiefer); sie kann auf zwei Millisekunden-Fenster fallen
            if not (fms[i - 1] - fms[i] > 400 or (fms[i - 2] - fms[i] > 400 and fms[i - 1] - fms[i] > 100)):
                continue
            vorspann = fms[i - 150 : i - 5]
            ablage = float(np.median(vorspann)) - F_VIS_LEADER
            if abs(ablage) > MAX_ABLAGE_HZ or np.mean(np.abs(vorspann - F_VIS_LEADER - ablage) < 100) < 0.8:
                continue
            if abs(np.median(fms[i + 5 : i + 25]) - ablage - F_SYNC) > 60:
                continue
            bits = [np.median(fms[i + 30 * (k + 1) + 5 : i + 30 * (k + 2) - 5]) - ablage for k in range(8)]
            if any(abs(b - 1200) > 200 for b in bits):
                continue
            werte = [1 if b < 1200 else 0 for b in bits]
            vis = sum(w << k for k, w in enumerate(werte[:7]))
            if sum(werte) % 2:
                log.debug("VIS 0x%02X: Paritätsfehler", vis)
                continue
            modus = MODI.get(vis)
            if modus is None:
                log.info("SSTV: VIS 0x%02X – Modus nicht unterstützt", vis)
                continue
            # genaue Flanke im Sample-Raster
            s = i * ms
            ab = max(0, s - ms)
            flanke = ab + int(np.argmax(f[ab : s + 2 * ms] - ablage < 1550))
            # Ablage aus dem ganzen Vorspann und Bild abziehen (gepuffert ab der Flanke)
            self.ablage_hz = ablage
            self._frequenz[ab:] -= np.float32(ablage)
            if abs(ablage) > 20:
                log.info("SSTV: Frequenzablage %+.0f Hz ausgeglichen", ablage)
            self._starten(modus, self._basis + flanke + int(0.3 * self.rate))
            return
        self._ms_ab = self._basis + max(0, (n - 300)) * ms

    def _starten(self, modus: SstvModus, t0: float) -> None:
        h, w = modus.hoehe, modus.breite
        pixel = np.zeros((h, w, 3), np.float32)
        if modus.farbe == "YCbCr":
            pixel[..., 1:] = 128
        self.bild = Bild(modus, self._uhr(), pixel)
        self._t0 = t0
        self._b = modus.periode_ms * self.rate / 1000
        self._a = t0 + modus.erster_sync_ms * self.rate / 1000
        self._ohne_sync = 0
        log.info("SSTV: %s erkannt", modus.name)
        self.bei_beginn(self.bild)

    # --- Bild ---------------------------------------------------------------

    def _ende_periode(self, k: int) -> float:
        m = self.bild.modus
        letztes = max(s.start_ms + s.dauer_ms for s in m.segmente)
        return self._a + self._b * k + (letztes + 2) * self.rate / 1000

    def _zeilen_dekodieren(self) -> None:
        b = self.bild
        m = b.modus
        verfuegbar = self._basis + len(self._frequenz)
        while b.zeilen < m.hoehe:
            k = b.zeilen // m.zeilen_je_periode
            if self._ende_periode(k) > verfuegbar:
                return
            gefunden = self._sync_finden(k)
            if gefunden is not None:
                b.syncs.append((k, gefunden))
                self._ohne_sync = 0
                self._modell_anpassen()
            else:
                self._ohne_sync += 1
                if self._ohne_sync >= OHNE_SYNC_ENDE:
                    log.info("SSTV: Signal verloren nach %d Zeilen", b.zeilen)
                    self._abschliessen()
                    return
            self._periode_dekodieren(k, self._a + self._b * k)
            b.zeilen = min(m.hoehe, (k + 1) * m.zeilen_je_periode)
            self.bei_zeilen(b)
        self._abschliessen()

    def _sync_finden(self, k: int) -> float | None:
        """Beginn des Synchronimpulses der Periode k nahe dem Zeitmodell, sonst None."""
        m = self.bild.modus
        erwartet = self._a + self._b * k
        zurueck = SYNC_SUCHE_MS * self.rate / 1000
        # erster Sync: nur nach vorn breiter (Start-Sync verschiebt nach hinten; davor liegt das
        # VIS-Stoppbit mit ebenfalls 1200 Hz)
        vor = (SYNC_SUCHE_MS if self.bild.syncs else SYNC_SUCHE_ANFANG_MS) * self.rate / 1000
        laenge = int(m.sync_ms * self.rate / 1000)
        von = int(erwartet - zurueck) - self._basis
        bis = int(erwartet + vor) - self._basis + laenge
        if von < 1 or bis > len(self._frequenz):
            return None
        f = self._frequenz[von:bis]
        unten = (f < 1350).astype(np.float32)
        # Fenster der Sync-Länge mit dem höchsten Anteil 1200 Hz
        fenster = np.convolve(unten, np.ones(laenge), "valid") / laenge
        i = int(np.argmax(fenster))
        if fenster[i] < 0.7:
            return None
        # bei längerem 1200-Hz-Block (Stoppbit + Sync) das Ende als Bezug: letzte Lage mit Höchstwert
        while i + 1 < len(fenster) and fenster[i + 1] >= fenster[i] - 1e-6:
            i += 1
        return self._basis + von + i

    def _modell_anpassen(self) -> None:
        """Robuste Gerade durch die Syncs: Taktabweichung (Slant) und Lage."""
        syncs = self.bild.syncs
        if len(syncs) < 3:
            k, t = syncs[-1]
            self._a = t - self._b * k
            return
        k = np.array([s[0] for s in syncs], float)
        t = np.array([s[1] for s in syncs], float)
        b, a = np.polyfit(k, t, 1)
        rest = np.abs(t - (a + b * k))
        gut = rest < max(2.0, np.median(rest) * 3) * self.rate / 1000
        if gut.sum() >= 3:
            b, a = np.polyfit(k[gut], t[gut], 1)
        nominal = self.bild.modus.periode_ms * self.rate / 1000
        if abs(b / nominal - 1) < 0.01:  # mehr als 1 % Taktfehler ist kein Slant mehr
            self._a, self._b = a, b

    def _periode_dekodieren(self, k: int, sync: float) -> None:
        b = self.bild
        m = b.modus
        ms = self.rate / 1000
        zeile0 = k * m.zeilen_je_periode
        cr_cb = None
        if m.trenner_ms is not None:  # Robot36: Trennerfrequenz sagt, ob Cr oder Cb folgt
            t = int(sync + (m.trenner_ms + 1) * ms) - self._basis
            trenner = float(np.median(self._frequenz[max(0, t) : max(0, t) + int(2.5 * ms)]))
            cr_cb = 1 if trenner > 1900 else 2  # Index in YCbCr: 1 = Cb, 2 = Cr
        for seg in m.segmente:
            werte = self._pixel(sync + seg.start_ms * ms, seg.dauer_ms * ms, m.breite)
            zeile = zeile0 + seg.zeile
            if zeile >= m.hoehe:
                continue
            if seg.kanal == "C":
                b.pixel[zeile, :, cr_cb] = werte
                # Robot36 überträgt Farbe nur jede zweite Zeile: für das Zeilenpaar übernehmen
                partner = zeile + 1 if zeile % 2 == 0 else zeile - 1
                if 0 <= partner < m.hoehe:
                    b.pixel[partner, :, cr_cb] = werte
            else:
                kanal = {"Y": 0, "Cb": 1, "Cr": 2, "R": 0, "G": 1, "B": 2}[seg.kanal]
                if m.farbe == "YCbCr" and seg.kanal in ("Cr", "Cb"):
                    b.pixel[zeile0 : zeile0 + m.zeilen_je_periode, :, kanal] = werte
                else:
                    b.pixel[zeile, :, kanal] = werte

    def _pixel(self, start: float, dauer: float, n: int) -> np.ndarray:
        """Mittlere Frequenz je Pixelintervall → 0…255."""
        grenzen = start + dauer * np.arange(n + 1) / n - self._basis
        # nur den Ausschnitt des Segments aufsummieren (sonst wächst der Aufwand mit dem Bild)
        von = int(max(0, np.floor(grenzen[0]) - 1))
        bis = int(min(len(self._frequenz), np.ceil(grenzen[-1]) + 1))
        f = self._frequenz[von:bis]
        summe = np.concatenate([[0.0], np.cumsum(f, dtype=np.float64)])
        g = np.clip(grenzen - von, 0, len(f))
        werte = np.interp(g, np.arange(len(summe)), summe)
        breite = np.maximum(np.diff(g), 1e-9)
        mittel = np.diff(werte) / breite
        return np.clip((mittel - F_SCHWARZ) / (F_WEISS - F_SCHWARZ) * 255, 0, 255)

    def _abschliessen(self) -> None:
        b = self.bild
        m = b.modus
        if len(b.syncs) >= 3:  # Schrägkorrektur: alles mit der angepassten Zeitachse neu
            perioden = (b.zeilen + m.zeilen_je_periode - 1) // m.zeilen_je_periode
            for k in range(perioden):
                if self._ende_periode(k) - self._basis <= len(self._frequenz):
                    self._periode_dekodieren(k, self._a + self._b * k)
        b.vollstaendig = b.zeilen >= m.hoehe
        log.info("SSTV: %s %s (%d von %d Zeilen, %d Syncs)", m.name,
                 "vollständig" if b.vollstaendig else "abgebrochen", b.zeilen, m.hoehe, len(b.syncs))
        self._ms_ab = int(self._ende_periode(max(0, b.zeilen // m.zeilen_je_periode - 1)))
        self.bild = None
        self.ablage_hz = 0.0
        self.bei_fertig(b)

    def _kuerzen(self) -> None:
        """Alte Samples verwerfen: bei der Suche nur ~1 s, während eines Bildes ab dessen Beginn."""
        if self.bild is None:
            behalten = self.rate
            weg = len(self._frequenz) - behalten
        else:
            weg = int(self._t0 - 2 * self.rate) - self._basis
        if weg > 0:
            self._frequenz = self._frequenz[weg:]
            self._basis += weg
