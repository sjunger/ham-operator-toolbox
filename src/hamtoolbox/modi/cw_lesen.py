"""CW lesen: Morse an der RX-Frequenz dekodieren (Kern aus dem Projekt KV4P-HT, kv4p_desk/modi/cw_empfang.py,
dort am Relais erprobt; gleiches Verhalten).

Eingang ist das USB-Audio (Realteil des Basisbands, 12 kS/s). Kette:

1. Ton: fest (RX-Frequenz) oder automatisch (FFT über die letzte Sekunde, stärkster Ton zwischen 300 und 1500 Hz,
   der deutlich über dem Rest des Spektrums liegt).
2. Tonerkennung: Goertzel über 10 ms, alle 5 ms, auf dem Ton und auf Vergleichsfrequenzen daneben; entscheidend ist
   der Abstand zum Rauschen daneben. Hysterese, Wechsel erst nach zwei gleichen Messungen.
3. Tempo: Punktlänge aus den Tonlängen, erst nach einer Einlernphase (10 Töne) ausgewertet; Zeichenlücke ebenso aus
   den Pausen (auch Farnsworth). Wortgrenze bei 5/3 der Zeichenlücke.
4. Zeichen mit Betriebszeichen (<SK>, <KA>, <SN>, <SOS>, Irrung <HH>).

Anders als in KV4P: Abtastrate 12 kS/s, und Stille gibt es am SDR nicht (keine Rauschsperre), die Pegeluntergrenze
liegt deshalb sehr tief.
"""

from __future__ import annotations

import logging

import numpy as np

from hamtoolbox.modi.cw import MORSE

log = logging.getLogger(__name__)

RATE = 12_000
SCHRITT = RATE // 200  # 5 ms
FENSTER = 2 * SCHRITT  # 10 ms → Filterbreite ≈ 100 Hz
TON_MIN, TON_MAX = 300.0, 1500.0
SUCHE_S = 1.0  # FFT-Länge der Tonsuche
SUCHE_ALLE_S = 0.5
NACHAUSWERTUNG_S = 2.5  # so viel wird beim Tonwechsel nachträglich ausgewertet (V bei 12 WpM ≈ 0,9 s)
SUCHE_ABSTAND_DB = 16.0  # Ton muss so weit über dem Median des Suchbereichs liegen (KV4P, am Gerät gemessen)
AN_DB, AUS_DB = 9.0, 5.0  # Mindestabstand zum Rauschen: Ton an ab 9 dB, aus unter 5 dB
AN_ANTEIL, AUS_ANTEIL = 0.6, 0.4  # bezogen auf den eigenen Spitzenpegel
SPITZE_ABKLINGEN = 0.998  # je 5 ms in den Pausen: halbiert in ≈ 1,7 s
# Rauschen neben dem Ton, außerhalb der Hauptkeule des 10-ms-Hann-Fensters (±200 Hz)
VERGLEICH_HZ = (-600.0, -500.0, -400.0, -300.0, 300.0, 400.0, 500.0, 600.0)
RAUSCHEN_ALPHA = 0.05
MIN_PEGEL = 1e-9  # SDR: keine Rauschsperre, also praktisch nie „Stille“
PUNKT_START_MS = 60.0  # 20 WpM, bis genug Töne da sind
PUNKT_MIN_MS, PUNKT_MAX_MS = 1200 / 45, 1200 / 4
REINHEIT_SPRACHE = 0.75
EINLERNEN_TOENE = 10
MIN_TOENE = 4  # kürzere Aussendungen verwerfen (einzelnes Pfeifen gab sonst „E“)
DAUERTRAEGER_MS = 1000.0  # längere Töne: Träger (Bake, Tune), kein Zeichen – Ergänzung gegenüber KV4P
ENDE_S = 1.5  # so lange still: Aussendung zu Ende, letztes Zeichen und Leerzeichen ausgeben

_ZURUECK = {muster: zeichen for zeichen, muster in MORSE.items()}
_ZURUECK.update({"...---...": "<SOS>", "...-.-": "<SK>", "...-.": "<SN>", "-.-.-": "<KA>",
                 ".-.-": "Ä", "---.": "Ö", "..--": "Ü", "---...": ":", ".----.": "'", "-.--.": "(",
                 "-.--.-": ")", ".--.-.": "@"})
IRRUNG_PUNKTE = 8


def zeichen_aus(muster: str) -> str:
    if muster in _ZURUECK:
        return _ZURUECK[muster]
    if len(muster) >= IRRUNG_PUNKTE and set(muster) == {"."}:
        return "<HH>"
    return "*"


def _goertzel_matrix(ton: float) -> np.ndarray:
    """Zeilen: Ton, dann die Vergleichsfrequenzen; Leistung = |Matrix · Block|²."""
    n = np.arange(FENSTER)
    # Nicht unter 150 Hz: dort spiegelt sich bei tiefem Ton der Ton selbst (negative Frequenz)
    f = np.array([ton, *(ton + d for d in VERGLEICH_HZ if 150 <= ton + d <= 3500)])
    return np.exp(-2j * np.pi * f[:, None] * n / RATE) / FENSTER


class CwDekoderKern:
    """Ohne Threads: samples() füttern, Text kommt als Rückgabe."""

    def __init__(self, ton_hz: float | None = None) -> None:
        self.fester_ton = ton_hz  # None = automatisch suchen
        self.reinheit_min = 0.0  # > 0: unreine Töne (Sprache) verwerfen, siehe REINHEIT_SPRACHE
        self._reinheiten: list[float] = []  # je Messung: Anteil der Blockenergie im Ton
        self._offene_pause = 0.0  # Pause (ms) seit dem letzten gültigen Ton, verworfene Töne eingerechnet
        self.suche_db = 0.0  # letzte Tonsuche: Abstand der Spitze zum Median (Diagnose)
        self.suche_hz = 0.0
        self.ton_hz: float | None = ton_hz
        self.an = False
        self.abstand_db = 0.0
        self.punkt_ms = PUNKT_START_MS
        self._zeichenluecke_ms = 3 * PUNKT_START_MS
        self._fenster = np.hanning(FENSTER)
        # |X/N|² · Faktor = Energie eines Sinus dieser Amplitude im gefensterten Block
        self._reinheit_faktor = 2 * FENSTER ** 2 * float(np.sum(self._fenster ** 2)) / float(np.sum(self._fenster)) ** 2
        self._matrix: np.ndarray | None = None
        self._matrix_ton: float | None = None
        self._ton_glatt = 0.0
        self._rauschen = None  # gemittelter Rauschbezug
        self._spitze = 0.0  # Spitzenpegel des Tons
        self._rest = np.zeros(0, np.float32)
        self._verlauf = np.zeros(0, np.float32)  # für die Tonsuche
        self._seit_suche = 0
        self._roh_an = False
        self._gleich = 0  # wie viele Messungen der neue Zustand schon anliegt
        self._dauer = 0  # Schritte im aktuellen Zustand
        self._muster = ""
        self._wort_offen = False
        self._zeichen_im_wort = 0  # schon ausgegebene Zeichen des laufenden Worts
        self._toene: list[float] = []  # letzte Tonlängen (ms) für die Punktschätzung
        self._ereignisse: list[tuple[bool, float]] = []  # (Ton?, ms), noch nicht ausgewertet
        self._innen: list[float] = []  # letzte Lücken im Zeichen (ms), für die Tempoanzeige
        self._eingelernt = False

    @property
    def wpm(self) -> float:
        """Angezeigtes Tempo aus Punkt plus Lücke im Zeichen: Die Schwellen machen Töne etwas
        kürzer und Lücken um genau so viel länger, die Summe bleibt richtig."""
        punkte = [d for d in self._toene if d <= 2 * self.punkt_ms]
        if len(punkte) >= 3 and len(self._innen) >= 3:
            return 2400.0 / (float(np.median(punkte)) + float(np.median(self._innen)))
        return 1200.0 / self.punkt_ms

    def zuruecksetzen(self) -> str:
        """Eigenes Senden, Moduswechsel: angefangenes Zeichen ausgeben, Zustand leeren."""
        text = self._abarbeiten(ende=True) if self._ereignisse else ""
        text += self._zeichen_fertig(wort=True)
        self._eingelernt = False
        self._rest = np.zeros(0, np.float32)
        self._roh_an = self.an = False
        self._gleich = self._dauer = 0
        return text

    # --- Eingang ------------------------------------------------------------

    def samples(self, x: np.ndarray) -> str:
        self._verlauf = np.concatenate([self._verlauf, x])[-int(RATE * NACHAUSWERTUNG_S):]
        self._seit_suche += len(x)
        if self.fester_ton is not None:
            self.ton_hz = self.fester_ton
            self._rest = np.concatenate([self._rest, x])
        else:
            vorher = self.ton_hz
            if self._seit_suche >= RATE * (SUCHE_ALLE_S if vorher else 0.1):
                self._seit_suche = 0
                self._ton_suchen()
            if self.ton_hz is not None and self.ton_hz != vorher:
                # Neuer Ton (auch der erste): die letzte Sekunde mit ihm nachträglich auswerten,
                # sonst fehlte der Anfang, etwa der erste Punkt einer Relaiskennung
                self._messung_zuruecksetzen()
                self._rest = self._verlauf.copy()
            elif self.ton_hz is not None:
                self._rest = np.concatenate([self._rest, x])
        text = ""
        while len(self._rest) >= FENSTER:
            block = self._rest[:FENSTER] * self._fenster
            self._rest = self._rest[SCHRITT:]
            text += self._messung(block)
        return text

    def _ton_suchen(self) -> None:
        x = self._verlauf[-int(RATE * SUCHE_S):]
        if len(x) < RATE * 0.3 or np.max(np.abs(x)) < 10 * MIN_PEGEL:
            return
        spektrum = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        f = np.fft.rfftfreq(len(x), 1 / RATE)
        bereich = (f >= TON_MIN) & (f <= TON_MAX)
        s, fb = spektrum[bereich], f[bereich]
        spitze = int(np.argmax(s))
        self.suche_db = 10 * np.log10(s[spitze] / max(np.median(s), 1e-20))
        self.suche_hz = float(fb[spitze])
        if self.suche_db < SUCHE_ABSTAND_DB:
            return  # kein Ton erkennbar: alten behalten
        neu = float(fb[spitze])
        # Nur wechseln, wenn nichts Angefangenes da ist: mitten in einer Aussendung bräche sonst
        # das Zeichen ab, und die nachträgliche Auswertung gäbe Text doppelt aus
        if (self.ton_hz is None or abs(neu - self.ton_hz) > 15) and self._ruhig():
            log.debug("CW-Ton: %.0f Hz (%.0f dB)", neu, self.suche_db)
            self.ton_hz = neu

    @property
    def ruhend(self) -> bool:
        """Aussendung abgeschlossen: nichts Angefangenes, nichts gesammelt."""
        return self._ruhig() and not self._wort_offen and not self._eingelernt

    def _ruhig(self) -> bool:
        return not self.an and not self._roh_an and not self._ereignisse and not self._muster

    def _messung_zuruecksetzen(self) -> None:
        self._rest = np.zeros(0, np.float32)
        self._offene_pause = 0.0
        self._rauschen = None
        self._spitze = self._ton_glatt = 0.0
        self._roh_an = self.an = False
        self._gleich = 0
        self._dauer = int(RATE * NACHAUSWERTUNG_S) // SCHRITT  # davor: lange Pause

    # --- Tonerkennung -------------------------------------------------------

    def _messung(self, block: np.ndarray) -> str:
        if self.ton_hz is None:
            return self._schritt(False)
        if self._matrix_ton != self.ton_hz:
            self._matrix, self._matrix_ton = _goertzel_matrix(self.ton_hz), self.ton_hz
        leistung = np.abs(self._matrix @ block) ** 2
        ton, rauschen = float(leistung[0]), float(leistung[1:].mean())
        # Reinheit: Energie der Sinusschwingung mit dieser Amplitude / Energie des Blocks
        energie = float(np.sum(block ** 2))
        self._reinheiten = (self._reinheiten + [min(1.0, ton * self._reinheit_faktor / energie)
                                                if energie > 1e-12 else 0.0])[-400:]
        if np.mean(block ** 2) < MIN_PEGEL ** 2:
            self.abstand_db = 0.0
            self._ton_glatt = 0.0
            return self._schritt(False)
        # Rauschbezug langsam, Ton passend zum Tempo glätten (≈ ¼ Punkt): Einzelmessungen über
        # 10 ms schwanken bei reinem Rauschen so stark, dass sonst Fehltöne entstehen
        if self._rauschen is None:
            self._rauschen = rauschen
        elif not self._roh_an:  # nur in den Pausen nachführen
            self._rauschen = (1 - RAUSCHEN_ALPHA) * self._rauschen + RAUSCHEN_ALPHA * rauschen
        alpha = min(1.0, 4 * 1000 * SCHRITT / RATE / self.punkt_ms)
        self._ton_glatt = (1 - alpha) * self._ton_glatt + alpha * ton
        glatt = self._ton_glatt
        self.abstand_db = 10 * np.log10(max(glatt, 1e-20) / max(self._rauschen, 1e-20))
        if glatt > self._spitze and self.abstand_db > AN_DB:
            self._spitze = glatt  # schnell nach oben
        elif self._roh_an:
            self._spitze = 0.95 * self._spitze + 0.05 * glatt  # folgt einem leiser werdenden Signal
        else:
            self._spitze *= SPITZE_ABKLINGEN
        if self._roh_an:
            roh = self.abstand_db > AUS_DB and glatt > AUS_ANTEIL * self._spitze
        else:
            roh = self.abstand_db > AN_DB and glatt > AN_ANTEIL * self._spitze
        return self._schritt(roh)

    def _schritt(self, roh: bool) -> str:
        """Entprellen: Zustand wechselt erst nach zwei gleichen Messungen."""
        text = ""
        if roh != self.an:
            self._gleich += 1
            if self._gleich >= 2:
                dauer_ms = (self._dauer - self._gleich + 1) * 1000 * SCHRITT / RATE
                text = self._wechsel(dauer_ms)
                self.an = roh
                self._dauer = self._gleich - 1  # +1 unten: die beiden bestätigenden Messungen
                self._gleich = 0
        else:
            self._gleich = 0
        self._roh_an = roh
        self._dauer += 1
        if not self.an:
            text += self._pause_pruefen(self._dauer * 1000 * SCHRITT / RATE)
        return text

    # --- Zeitmaß ------------------------------------------------------------
    #
    # Die ersten Töne und Pausen werden gesammelt, bis das Zeitmaß sicher ist (EINLERNEN_TOENE
    # oder Ende der Aussendung), dann mit diesem Zeitmaß ausgewertet. Mit dem Startwert von
    # 20 WpM wurden bei 30–40 WpM sonst die ersten Striche zu Punkten und bei 5–12 WpM fehlten
    # die ersten Wortabstände.

    def _wechsel(self, dauer_ms: float) -> str:
        """Ende eines Zustands (self.an ist noch der alte) mit seiner Dauer."""
        if not self.an:
            # Pause zu Ende: erst mit dem Ende des nächsten Tons steht fest, ob er gilt
            self._offene_pause += dauer_ms
            return ""
        n = max(1, int(dauer_ms * RATE / 1000 / SCHRITT))
        unrein = self.reinheit_min > 0 and float(np.median(self._reinheiten[-n:] or [0.0])) < self.reinheit_min
        traeger = dauer_ms > max(DAUERTRAEGER_MS, 8 * self.punkt_ms)
        if dauer_ms < max(12.0, 0.3 * self.punkt_ms) or unrein or traeger:
            # HAM Operator Toolbox: Dauerträger (Bake, Tune) ist kein Strich und darf das Tempo nicht verstellen
            # Störspitze oder Sprache: zählt zur Pause, sonst zerrisse sie eine Wortlücke
            self._offene_pause += dauer_ms
            return ""
        if self._ereignisse or self._eingelernt and (self._muster or self._wort_offen):
            self._ereignisse.append((False, self._offene_pause))  # Pausen vor dem ersten Ton zählen nicht
        self._offene_pause = 0.0
        self._ereignisse.append((True, dauer_ms))
        return self._abarbeiten()

    def _abarbeiten(self, ende: bool = False) -> str:
        if not self._eingelernt:
            toene = sum(1 for an, _ in self._ereignisse if an)
            if ende and toene < MIN_TOENE:
                self._ereignisse = []
                return ""
            if toene < EINLERNEN_TOENE and not ende:
                return ""
            self._einlernen()
        text = ""
        for an, dauer in self._ereignisse:
            text += self._ton(dauer) if an else self._pause(dauer)
        self._ereignisse = []
        return text

    def _pause_pruefen(self, dauer_ms: float) -> str:
        """In der Stille: Ende der Aussendung erkennen, ohne auf den nächsten Ton zu warten."""
        dauer_ms += self._offene_pause
        if dauer_ms <= max(ENDE_S * 1000, 3 * self._zeichenluecke_ms):
            return ""
        if not (self._ereignisse or self._muster or self._wort_offen):
            return ""
        text = self._abarbeiten(ende=True) if self._ereignisse else ""
        if len(self._muster) == 1 and not self._zeichen_im_wort:
            # Ein einzelner Ton als letztes Wort ist ein Quittungston (Roger-Piep eines
            # Relais), kein Text: am Gerät kam nach „DB0SJ“ sonst ein „T“ (01.11.2026)
            log.debug("Quittungston verworfen (%s)", self._muster)
            self._muster = ""
        text += self._zeichen_fertig(wort=True)
        # Nächste Aussendung (andere Station, anderes Tempo) neu einlernen
        self._eingelernt = False
        self._offene_pause = 0.0
        return text

    def _einlernen(self) -> None:
        toene = np.array([d for an, d in self._ereignisse if an])
        punkt = _punkt_aus(toene, self.punkt_ms)
        if punkt is not None:
            self.punkt_ms = punkt
        luecken = np.array([d for an, d in self._ereignisse if not an and d > 2 * self.punkt_ms])
        if len(luecken):
            kurz, lang = _zwei_gruppen(luecken, faktor=1.5)
            # Zwei Gruppen: Zeichen- und Wortlücken; eine: es waren nur Zeichenlücken
            self._zeichenluecke_ms = float(np.median(kurz if len(kurz) else lang))
        else:
            self._zeichenluecke_ms = 3 * self.punkt_ms
        self._zeichenluecke_ms = max(self._zeichenluecke_ms, 2.5 * self.punkt_ms)
        self._toene = list(toene[-24:])
        self._eingelernt = True
        log.debug("CW eingelernt: Punkt %.0f ms (%.0f WpM), Zeichenlücke %.0f ms",
                  self.punkt_ms, self.wpm, self._zeichenluecke_ms)

    def _ton(self, dauer_ms: float) -> str:
        self._muster += "-" if dauer_ms > 2 * self.punkt_ms else "."
        self._toene = (self._toene + [dauer_ms])[-24:]
        punkt = _punkt_aus(np.array(self._toene), self.punkt_ms)
        if punkt is not None:
            # Zeichenlücke mitziehen, wenn sich das Tempo ändert
            neu = 0.7 * self.punkt_ms + 0.3 * punkt
            self._zeichenluecke_ms *= neu / self.punkt_ms
            self.punkt_ms = neu
            self._zeichenluecke_ms = max(self._zeichenluecke_ms, 2.5 * self.punkt_ms)
        return ""

    def _pause(self, dauer_ms: float) -> str:
        if dauer_ms <= 2 * self.punkt_ms:
            self._innen = (self._innen + [dauer_ms])[-24:]
            return ""  # Lücke im Zeichen
        wort = dauer_ms > self._zeichenluecke_ms * 5 / 3
        if self._muster:
            g = dauer_ms * 3 / 7 if wort else dauer_ms
            self._zeichenluecke_ms = max(0.8 * self._zeichenluecke_ms + 0.2 * g, 2.5 * self.punkt_ms)
        return self._zeichen_fertig(wort)

    def _zeichen_fertig(self, wort: bool) -> str:
        text = ""
        if self._muster:
            text = zeichen_aus(self._muster)
            self._muster = ""
            self._wort_offen = True
            self._zeichen_im_wort += 1
        if wort:
            self._zeichen_im_wort = 0
            if self._wort_offen:
                text += " "
                self._wort_offen = False
        return text


def _zwei_gruppen(d: np.ndarray, faktor: float = 1.8) -> tuple[np.ndarray, np.ndarray]:
    """Kurze und lange Werte trennen (2-Means im Logarithmus); liegen sie nicht deutlich
    auseinander (unter `faktor`), ist alles eine Gruppe (kurz). Töne: Strich/Punkt = 3,
    Faktor 1,8; Lücken: Wort/Zeichen = 7/3, Faktor 1,5 (mit ±20 % Schwankung kamen 1,79 vor)."""
    if len(d) < 2:
        return d, d[:0]
    grenze = float(np.sqrt(d.min() * d.max()))
    for _ in range(8):
        kurz, lang = d[d <= grenze], d[d > grenze]
        if not len(kurz) or not len(lang):
            break
        grenze = float(np.sqrt(np.median(kurz) * np.median(lang)))
    kurz, lang = d[d <= grenze], d[d > grenze]
    if not len(kurz) or not len(lang) or np.median(lang) / np.median(kurz) < faktor:
        return d, d[:0]
    return kurz, lang


def _punkt_aus(toene: np.ndarray, bisher: float) -> float | None:
    """Punktlänge aus Tonlängen: Mittel aus Punkten und Strichen/3. Nur eine Gruppe: nach der
    bisherigen Schätzung entscheiden, ob es Punkte oder Striche sind."""
    if not len(toene):
        return None
    kurz, lang = _zwei_gruppen(toene)
    if len(lang):
        punkt = (np.median(kurz) + np.median(lang) / 3) / 2
    else:
        m = float(np.median(kurz))
        punkt = m / 3 if m > 2 * bisher else m
    return float(np.clip(punkt, PUNKT_MIN_MS, PUNKT_MAX_MS))


class CwLeser:
    """Für die App: komplexes Basisband (12 kS/s) → USB-Audio → `CwDekoderKern`. Die ersten 0,1 s nach dem Anlegen
    werden verworfen: Das Einschwingen des USB-Filters gab sonst ein falsches „E“ oder „T“ vor dem ersten Zeichen."""

    ANLAUF = RATE // 10

    def __init__(self, ton_hz: float | None = None):
        from hamtoolbox.dsp.kanal import UsbDemodulator
        self.kern = CwDekoderKern(ton_hz)
        self._usb = UsbDemodulator()
        self._anlauf = self.ANLAUF

    def setze_ton(self, ton_hz: float | None) -> None:
        self.kern.fester_ton = ton_hz
        if ton_hz is not None:
            self.kern.ton_hz = ton_hz

    def zufuehren(self, z: np.ndarray) -> str:
        a = self._usb(z).astype(np.float32)
        if self._anlauf:
            weg = min(self._anlauf, len(a))
            self._anlauf -= weg
            a = a[weg:]
        return self.kern.samples(a) if len(a) else ""
