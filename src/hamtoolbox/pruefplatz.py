"""Prüfplatz im Labormodus: ein Sender (Prüfling) sendet je Band einen Dauerton über Kabel mit Dämpfung, ein zweites
SDR (Messempfänger, ohne AGC) misst Signal, LO-Rest, Spiegel und Oberwellen relativ zum Signal. Für den HackRF werden
I/Q- und LO-Korrektur je Band eingemessen. Ergebnis ist ein Messprotokoll je Band (Format: geraete/freigabe.py), aus
dem der Funkamateur die Freigabe für den normalen Funkbetrieb erteilt.

Grundlage: werkzeuge/messung/spiegel_zwei_hackrf.py (V36). Der Empfänger wird in Amateurbändern abgestimmt (Nutzer:
keine Abstimmung außerhalb der Bänder). Einzige Ausnahme (Nutzer 05.12.2026): am Prüfplatz darf der Messempfänger für
Oberwellen außerhalb der Bänder abstimmen – nur Empfang, über Kabel, der Sender bleibt im Band. Oberwellen jenseits des
Empfangsbereichs des Messempfängers werden im Protokoll als nicht gemessen vermerkt. Jeder Anteil wird gemessen, ohne dass der Gleichanteil oder die eigenen Spiegel des Empfängers
darauf fallen; Anteile unter dem Rauschen des Empfängers gehen als obere Schranke (Messgrenze) ins Protokoll.
"""

from __future__ import annotations

import collections
import datetime
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from hamtoolbox.geraete import sicherheit

SETZEN_S = 0.6            # Umstimmen des Empfängers bzw. neue Korrektur im Sendepuffer
UEBERSTEUERT = 0.95
UEBER_RAUSCHEN_DB = 10.0  # so weit muss eine Linie über dem Rauschen liegen, sonst gilt der Wert als Messgrenze
OBERWELLEN = (2, 3, 4, 5)
TON_HZ = 1_500.0

#: Dial-Frequenz je Band (Ton 1500 Hz darüber); sonst ein Drittel ins Band
DIAL = {"160 m": 1_840_000, "80 m": 3_573_000, "60 m": 5_357_000, "40 m": 7_074_000, "30 m": 10_136_000,
        "20 m": 14_074_000, "17 m": 18_100_000, "15 m": 21_074_000, "12 m": 24_915_000, "10 m": 28_074_000,
        "6 m": 50_313_000, "4 m": 70_154_000, "2 m": 144_174_000, "70 cm": 432_174_000, "23 cm": 1_296_174_000,
        "13 cm": 2_320_174_000, "9 cm": 3_400_174_000, "6 cm": 5_760_174_000, "3 cm": 10_368_174_000}


class Abbruch(Exception):
    pass


class Uebersteuert(Exception):
    pass


def dial_fuer(band: str) -> float:
    if band in DIAL:
        return float(DIAL[band])
    for a, b, n in sicherheit.baender_der_region():
        if n == band:
            return float(a + (b - a) / 3)
    raise ValueError(f"Unknown band {band}")


def schaetzen(messen: Callable[[complex], float], start: complex = 0j, schritte=(0.05, None, None),
              melde: Callable[[str], None] = print) -> complex:
    """Korrekturwert c aus Leistungen allein: P(c) = G·|b − c|². Aus P(c), P(c ± r), P(c ± jr) folgen G und b ohne
    Bezug auf das Signal. `messen(c)` setzt c und misst den Anteil in dB; jeder Schritt verfeinert um die letzte
    Schätzung (r None: ein Drittel von |c|, mindestens 0,005). Gilt für I/Q-Korrektur (Spiegel) und LO-Korrektur."""
    c = start
    for r in schritte:
        r = r or max(0.005, abs(c) / 3)
        lin = {d: 10 ** (messen(c + d) / 10) for d in (0, r, -r, 1j * r, -1j * r)}
        g = (lin[r] + lin[-r] + lin[1j * r] + lin[-1j * r] - 4 * lin[0]) / (4 * r * r)
        if g <= 0:
            melde("Estimate not usable (noise too high)")
            break
        c = c + ((lin[-r] - lin[r]) + 1j * (lin[-1j * r] - lin[1j * r])) / (4 * g * r)
        melde(f"  r {r:.3f}: {c.real:+.4f}{c.imag:+.4f}j")
    return c


@dataclass
class Einstellung:
    baender: list[str]
    pep_dbm: float                   # Ausgangsleistung des Prüflings (PEP), vom Nutzer gemessen oder Datenblatt
    filter: str = ""                 # verwendetes Filter/Zubehör (Messung am Antennenanschluss mit Zubehör)
    einmessen: bool = True           # HackRF: I/Q- und LO-Korrektur je Band einmessen
    dauer_s: float = 60.0            # Höchstdauer der Aussendung je Band
    suche_ppm: float = 40.0
    ruhe: bool = True                # danach Aussendungen im Empfang und in Bereitschaft messen


@dataclass
class Ergebnis:
    band: str
    protokoll: dict = field(default_factory=dict)
    korrektur: dict = field(default_factory=dict)     # {"iq": [re, im], "lo": [re, im]}
    fehler: str = ""


#: Anfang der Meldung, wenn der Messempfänger außerhalb der Amateurbänder abgestimmt wird (Dialog zeigt Warnung)
WARNUNG_AUSSERHALB = "WARNING: measuring receiver tuned outside the amateur bands"
#: Meldung, wenn er wieder in einem Band abgestimmt ist
WIEDER_IM_BAND = "Measuring receiver back inside an amateur band"


class Pruefplatz:
    """Führt die Messung durch. `tx`, `rx` sind geöffnete Geräte (geraete.erzeuge); `melde` bekommt Fortschritt."""

    def __init__(self, tx, rx, tx_kennung: str, rx_kennung: str, melde: Callable[[str], None] = print,
                 abbruch: threading.Event | None = None):
        from hamtoolbox.modi import sender as sendemodul
        self.tx, self.rx = tx, rx
        self.tx_kennung, self.rx_kennung = tx_kennung, rx_kennung
        self.melde = melde
        self.abbruch = abbruch or threading.Event()
        art = tx_kennung.split(":", 1)[0]
        self.rate_tx = sendemodul.RATE_SENDEN.get(art, 2_000_000.0)
        self.ablage_hz = sendemodul.ABLAGE_HZ.get(art, 0.0)
        self.durchlass_hz = sendemodul.DURCHLASS_HZ.get(art, 0.0)
        faehig = rx.faehigkeiten                      # Eigenschaft der Geräte
        raten = tuple(faehig.raten) or (2_000_000.0,)
        self.f_min_hz = float(getattr(faehig, "f_min_hz", 0.0))
        self.f_max_hz = float(getattr(faehig, "f_max_hz", 1e12))
        self.rate_rx = 2_000_000.0 if 2_000_000.0 in raten else float(max(raten))
        self.nfft = 1 << int(np.ceil(np.log2(self.rate_rx * 0.25)))
        self.schutz_hz = self.rate_rx * 0.005
        self.gleich_hz = self.rate_rx * 0.025
        self.versatz_mitte_hz = self.rate_rx * 0.03       # zweite Aufnahme der Ruhemessung, siehe `_doppelt`
        self.abstaende = [s * self.rate_rx * f for f in (0.15, 0.2, 0.125, 0.25, 0.1, 0.3) for s in (-1, 1)]
        self._bloecke: collections.deque = collections.deque(maxlen=64)
        self.korrigierbar = hasattr(tx, "iq_k") and hasattr(tx, "lo_d")
        self.draussen = False             # Messempfänger gerade außerhalb der Amateurbänder abgestimmt

    # --- Empfang ---------------------------------------------------------------------------
    def _pruefen_abbruch(self) -> None:
        if self.abbruch.is_set():
            raise Abbruch("Stopped")

    def empfaengermitte(self, ziel: float, andere: list[float], ausserhalb: bool = False) -> float | None:
        """Empfängermitte im Amateurband des Ziels, Ziel abseits des Gleichanteils, kein anderer Anteil (auch nicht
        als Empfängerspiegel) näher als schutz_hz. `ausserhalb=True` (nur für Oberwellen am Prüfplatz): liegt das Ziel
        außerhalb der Bänder, darf auch die Mitte dort liegen. None: keine zulässige Mitte bzw. außerhalb des
        Empfangsbereichs des Messempfängers."""
        band = sicherheit.amateurband(ziel)
        if band is None:
            if not ausserhalb:
                return None
            band = (self.f_min_hz, self.f_max_hz, "")      # Bandgrenzen durch den Empfangsbereich ersetzen
        if not self.f_min_hz <= ziel <= self.f_max_hz:
            return None
        for abstand in self.abstaende:
            mitte = ziel - abstand
            if not (band[0] <= mitte <= band[1] and self.f_min_hz <= mitte <= self.f_max_hz):
                continue
            o = ziel - mitte
            if abs(o) < self.gleich_hz:
                continue
            if all(abs((x - mitte) - o) >= self.schutz_hz and abs(-(x - mitte) - o) >= self.schutz_hz for x in andere):
                return mitte
        if band[0] <= ziel <= band[1]:          # schmales Band: Mitte mit kleinstem zulässigem Abstand
            for mitte in (ziel - self.gleich_hz * 1.2, ziel + self.gleich_hz * 1.2):
                if band[0] <= mitte <= band[1]:
                    return mitte
        return None

    def _block(self, b) -> None:
        self._bloecke.append((time.time(), b.samples))

    def aufnehmen(self, mitte: float) -> np.ndarray:
        if self.rx.empfaengt:
            self.rx.setze_frequenz(mitte)
        else:
            self.rx.starte_empfang(mitte, self.rate_rx, self._block)
        time.sleep(SETZEN_S)
        t0 = time.time()
        while sum(len(x) for t, x in self._bloecke if t >= t0) < self.nfft:
            self._pruefen_abbruch()
            if time.time() - t0 > 5.0:
                raise RuntimeError("Measuring receiver delivers no data")
            time.sleep(0.02)
        z = np.concatenate([x for t, x in self._bloecke if t >= t0])[-self.nfft:]
        if float(np.max(np.abs(z))) >= UEBERSTEUERT:
            raise Uebersteuert("Measuring receiver overloaded – lower its gain (Settings → Devices → Gain) "
                               "or add attenuation")
        return z

    def linie(self, z: np.ndarray, erwartet_hz: float, fenster_hz: float) -> tuple[float, float, float]:
        """(Pegel der stärksten Linie in dB, ihr Offset, Rauschpegel in dB derselben Breite) im Bereich erwartet ±
        fenster, Offset relativ zur Empfängermitte."""
        n = len(z)
        s = np.abs(np.fft.fft(z * np.hanning(n))) ** 2
        f = np.fft.fftfreq(n, 1 / self.rate_rx)
        m = np.flatnonzero((np.abs(f - erwartet_hz) <= fenster_hz) & (np.abs(f) >= self.gleich_hz / 2))
        if not len(m):
            return -300.0, erwartet_hz, -300.0
        i = m[np.argmax(s[m])]
        p = 10 * np.log10(s[max(0, i - 3): i + 4].sum() + 1e-30)
        umgebung = np.flatnonzero((np.abs(f - erwartet_hz) <= max(fenster_hz, 20_000.0)) & (np.abs(f) >= self.gleich_hz / 2))
        rauschen = 10 * np.log10(np.median(s[umgebung]) * 7 + 1e-30)
        return float(p), float(f[i]), float(rauschen)

    # --- Empfang und Bereitschaft ------------------------------------------------------------
    def _spektrum(self, mitte: float) -> tuple[np.ndarray, np.ndarray]:
        """(absolute Frequenzen, Linienleistung je Rasterpunkt) im ebenen Teil des Empfängers, ohne Gleichanteil."""
        z = self.aufnehmen(mitte)
        n = len(z)
        s = np.fft.fftshift(np.abs(np.fft.fft(z * np.hanning(n))) ** 2)
        s = np.convolve(s, np.ones(7), "same")               # wie `linie`: eine Linie über 7 Rasterpunkte
        f = np.fft.fftshift(np.fft.fftfreq(n, 1 / self.rate_rx))
        s[np.abs(f) < self.gleich_hz / 2] = np.nan
        innen = np.abs(f) <= 0.375 * self.rate_rx            # Empfangsfilter der Geräte: 0,75 × Rate
        return f[innen] + mitte, s[innen]

    def _doppelt(self, mitte: float) -> tuple[np.ndarray, np.ndarray]:
        """Zwei Aufnahmen mit versetzter Mitte, je Frequenz der kleinere Wert: Linien und Spiegel, die der Messempfänger
        selbst relativ zu seiner Mitte erzeugt, wandern mit und fallen heraus; eine echte Linie bleibt stehen. Wo eine
        Aufnahme ihren Gleichanteil hat, zählt die andere allein."""
        from scipy.ndimage import maximum_filter1d
        raster = self.rate_rx / self.nfft
        schritt = round(self.versatz_mitte_hz / raster)
        f1, s1 = self._spektrum(mitte)
        _f2, s2 = self._spektrum(mitte + schritt * raster)
        # Spiel für die Drift zwischen beiden Aufnahmen – eine echte Linie darf nicht herausfallen
        spiel = 2 * round(max(50.0, 0.2e-6 * mitte) / raster) + 1
        breit = maximum_filter1d(np.nan_to_num(s2, nan=-1.0), spiel)
        breit[np.isnan(s2)] = np.nan
        f, s = f1[schritt:], np.fmin(s1[schritt:], breit[:len(f1) - schritt])
        ok = np.isfinite(s) & (s >= 0)
        return f[ok], s[ok]

    def _ruhepegel(self, mitte: float, von: float, bis: float) -> tuple[float, float, float] | None:
        """(Pegel in dB, Frequenz, Rauschpegel in dB) der stärksten stehenden Linie zwischen `von` und `bis`."""
        self._pruefen_abbruch()
        self._warnen(mitte)
        f, s = self._doppelt(mitte)
        m = np.flatnonzero((f >= von) & (f <= bis))
        if not len(m):
            return None
        i = m[np.argmax(s[m])]
        return float(10 * np.log10(s[i] + 1e-30)), float(f[i]), float(10 * np.log10(np.median(s[m]) + 1e-30))

    def _ruhemitte(self, ziel: float, fenster_hz: float, von: float, bis: float) -> float | None:
        """Mitte für `_doppelt`, beide Abstimmungen in von … bis, Zielbereich im ausgewerteten Teil und frei vom
        Gleichanteil der ersten Aufnahme."""
        r, v = self.rate_rx, self.versatz_mitte_hz
        for anteil in (-0.15, 0.2, -0.08, 0.1, -0.04, 0.06):
            o = anteil * r
            mitte = ziel - o
            if von <= mitte and mitte + v <= bis and abs(o) - fenster_hz >= self.gleich_hz / 2 \
                    and -0.375 * r + v <= o - fenster_hz and o + fenster_hz <= 0.375 * r:
                return mitte
        return None

    def ruhemessung(self, lo: float, versatz_hz: float, p_sig_db: float, pep_dbm: float) -> dict:
        """Aussendungen des Prüflings am Antennenanschluss, wenn er nicht sendet: im Empfang (abgestimmt auf `lo`) und in
        Bereitschaft. Gesucht wird auf der LO-Frequenz und ihren Vielfachen und im Amateurband ringsum (wenige MHz). Maßstab
        ist der eben gemessene Sendeton: `p_sig_db` entspricht `pep_dbm`. Das übrige Spektrum wird nicht abgesucht."""
        band = sicherheit.amateurband(lo)
        lo_ist = lo + versatz_hz                            # so zeigt es der Messempfänger an
        zeilen, fehlt = [], []
        breite = 0.6 * self.rate_rx
        mitten = [m for k in range(-3, 4) if (m := lo_ist + (k + 0.25) * breite) >= band[0]
                  and m + self.versatz_mitte_hz <= band[1]]
        if not mitten and band[1] - band[0] > self.versatz_mitte_hz:     # schmales Band: ein Ausschnitt in der Mitte
            mitten = [(band[0] + band[1] - self.versatz_mitte_hz) / 2]

        def eintragen(zustand: str, name: str, r: tuple[float, float, float] | None) -> None:
            if r is None:
                fehlt.append(f"{zustand.capitalize()}: {name}")
                self.melde(f"{zustand.capitalize()}, {name}: not measured")
                return
            pegel, f, rauschen = r
            am_rauschen = pegel < rauschen + UEBER_RAUSCHEN_DB
            dbm = round((rauschen + UEBER_RAUSCHEN_DB if am_rauschen else pegel) - p_sig_db + pep_dbm, 1)
            zeilen.append({"zustand": zustand, "name": name, "f_hz": round(f * lo / lo_ist), "dbm": dbm,
                           "messgrenze": am_rauschen})
            self.melde(f"{zustand.capitalize()}, {name}, {f / 1e6:.3f} MHz: {'<' if am_rauschen else ''}{dbm:+.1f} dBm")

        def messen(zustand: str) -> None:
            funde = [r for m in mitten if (r := self._ruhepegel(m, band[0], band[1]))]
            eintragen(zustand, "strongest line in the band", max(funde, default=None))
            for n in (1, *OBERWELLEN):
                ziel = n * lo_ist
                fenster = max(5_000.0, ziel * 5e-6)         # Ablage ist schon bekannt: schmal suchen
                grenzen = band[:2] if n == 1 else (self.f_min_hz, self.f_max_hz)
                mitte = self._ruhemitte(ziel, fenster, *grenzen)
                eintragen(zustand, "LO frequency" if n == 1 else f"LO harmonic {n}f",
                          None if mitte is None else self._ruhepegel(mitte, ziel - fenster, ziel + fenster))

        self._umschalten()
        if hasattr(self.tx, "starte_empfang"):
            self.melde("Device under test in receive mode")
            raten = tuple(self.tx.faehigkeiten.raten) or (2_000_000.0,)
            self.tx.starte_empfang(lo, 2_000_000.0 if 2_000_000.0 in raten else float(max(raten)), lambda _b: None)
            try:
                time.sleep(SETZEN_S)
                messen("receive")
            finally:
                self.tx.stoppe_empfang()
        else:
            fehlt.append("Receive")
        self.melde("Device under test in standby")
        time.sleep(SETZEN_S)
        messen("standby")
        return {"ruhe": zeilen, "ruhe_nicht_gemessen": fehlt}

    def _umschalten(self) -> None:
        """Halbduplex-Geräte wechseln zwischen Senden und Empfangen nur über das geschlossene Gerät."""
        if hasattr(self.tx, "umschalten"):
            self.tx.umschalten()

    def _warnen(self, mitte: float) -> None:
        """Meldung, sobald der Messempfänger die Amateurbänder verlässt oder wieder im Band ist."""
        draussen = sicherheit.amateurband(mitte) is None
        if draussen != self.draussen:
            self.draussen = draussen
            self.melde(f"{WARNUNG_AUSSERHALB} ({mitte / 1e6:.3f} MHz) – receive only, via cable" if draussen
                       else WIEDER_IM_BAND)

    # --- Messung je Band -------------------------------------------------------------------
    def band(self, band: str, e: Einstellung) -> Ergebnis:
        from hamtoolbox.geraete import freigabe
        erg = Ergebnis(band)
        dial = dial_fuer(band)
        signal = dial + TON_HZ
        von, bis = signal - 50, signal + 50
        if self.ablage_hz:
            lo = sicherheit.sendemitte(von, bis, signal - self.ablage_hz, self.durchlass_hz, kabeltest=True,
                                       bandfilter=True)
        else:
            lo = signal - 10_000.0 if sicherheit.amateurband(signal - 10_000.0) else signal + 10_000.0
        spiegel = 2 * lo - signal
        ablage = signal - lo
        self.melde(f"== {band}: tone {signal / 1e6:.6f} MHz, LO {lo / 1e6:.6f} MHz, image {spiegel / 1e6:.6f} MHz")
        stand = {"n": 0, "stop": False}
        t_ende = time.time() + e.dauer_s
        rate_tx = self.rate_tx

        def quelle(n):
            if stand["stop"] or time.time() > t_ende:
                return None
            k = stand["n"] + np.arange(n)
            stand["n"] += n
            return (0.9 * np.exp(2j * np.pi * ablage / rate_tx * k)).astype(np.complex64)

        versatz = {"hz": 0.0}

        def messen(ziel: float, fenster_hz: float = 2_000.0, andere: tuple = (),
                   ausserhalb: bool = False) -> tuple[float, float] | None:
            """(Pegel, Rauschen) des Anteils bei ziel, None wenn keine zulässige Empfängermitte."""
            self._pruefen_abbruch()
            alle = [x + versatz["hz"] for x in (signal, lo, spiegel, *andere) if x != ziel]
            mitte = self.empfaengermitte(ziel + versatz["hz"], alle, ausserhalb)
            if mitte is None:
                return None
            self._warnen(mitte)
            z = self.aufnehmen(mitte)
            p, gefunden, rauschen = self.linie(z, ziel + versatz["hz"] - mitte, fenster_hz)
            if ziel == signal and fenster_hz > 5_000:
                versatz["hz"] += gefunden - (ziel + versatz["hz"] - mitte)
            return p, rauschen

        if self.korrigierbar:
            self.tx.iq_k, self.tx.lo_d = 0j, 0j
            self.tx.iq_baender, self.tx.lo_baender = {}, {}
        try:
            self.tx.starte_senden(lo, rate_tx, quelle, belegt_hz=(von, bis), kabeltest=True)
            time.sleep(0.5)
            messen(signal, max(5_000.0, signal * e.suche_ppm * 1e-6))
            self.melde(f"Frequency offset transmitter/receiver: {versatz['hz']:+.0f} Hz")
            if self.korrigierbar and e.einmessen and self.ablage_hz:
                def mit_k(k):
                    self.tx.iq_k = k
                    return messen(spiegel)[0]

                def mit_d(d):
                    self.tx.lo_d = d
                    return messen(lo)[0]
                self.melde("I/Q correction:")
                k = schaetzen(mit_k, 0j, (0.05, None, None), self.melde)
                self.tx.iq_k = k
                self.melde("LO correction:")
                d = schaetzen(mit_d, 0j, (0.02, None, None), self.melde)
                # Korrektur nur übernehmen, wenn sie den Anteil wirklich verringert
                self.tx.iq_k, self.tx.lo_d = 0j, 0j
                sp0, lo0 = messen(spiegel)[0], messen(lo)[0]
                self.tx.iq_k, self.tx.lo_d = k, d
                sp1, lo1 = messen(spiegel)[0], messen(lo)[0]
                self.melde(f"Image {sp0 - sp1:+.1f} dB, LO leakage {lo0 - lo1:+.1f} dB lower with the corrections")
                if sp1 < sp0 - 1:
                    erg.korrektur["iq"] = [round(k.real, 5), round(k.imag, 5)]
                else:
                    self.tx.iq_k = 0j
                if lo1 < lo0 - 1:
                    erg.korrektur["lo"] = [round(d.real, 5), round(d.imag, 5)]
                else:
                    self.tx.lo_d = 0j
            # Endmessung mit den übernommenen Korrekturen
            p_sig, _ = messen(signal)
            anteile = []
            namen = [("LO leakage", lo), ("Image", spiegel)]
            namen += [(f"Harmonic {n}f", n * signal) for n in OBERWELLEN]
            for name, f in namen:
                oberwelle = name.startswith("Harmonic")
                r = messen(f, max(5_000.0, f * e.suche_ppm * 1e-6) if oberwelle else 2_000.0, ausserhalb=oberwelle)
                if r is None:
                    self.melde(f"{name} {f / 1e6:.3f} MHz: beyond the range of the measuring receiver – not measured")
                    anteile.append({"name": name, "f_hz": round(f), "nicht_gemessen": True})
                    continue
                p, rauschen = r
                grenze = p < rauschen + UEBER_RAUSCHEN_DB
                dbc = round((max(p, rauschen + UEBER_RAUSCHEN_DB) if grenze else p) - p_sig, 1)
                anteile.append({"name": name, "f_hz": round(f), "dbc": dbc, "messgrenze": grenze})
                self.melde(f"{name} {f / 1e6:.3f} MHz: {'<' if grenze else ''}{dbc:+.1f} dBc "
                           f"(line {p - p_sig:+.1f} dBc, noise {rauschen - p_sig:+.1f} dBc)")
        except (Abbruch, Uebersteuert, RuntimeError, sicherheit.SendeSperre) as exc:
            erg.fehler = str(exc)
            self.melde(f"{band}: {exc}")
            return erg
        finally:
            stand["stop"] = True
            try:
                self.tx.stoppe_senden()
            except Exception:                         # noqa: BLE001 – Gerät evtl. schon weg
                pass
        einst = {k: getattr(self.tx, a) for k, a in (("txvga", "txvga"), ("txgain", "txgain"),
                                                     ("txpower_db", "tx_leistung_db")) if hasattr(self.tx, a)}
        erg.protokoll = {
            "datum": datetime.date.today().isoformat(), "pep_dbm": float(e.pep_dbm), "f_hz": round(signal),
            "einstellung": einst, "filter": e.filter, "messempfaenger": self.rx_kennung, "quelle": "test bench",
            "regelwerk": freigabe.regelwerk(), "freigegeben": False,
            "anteile": [a for a in anteile if not a.get("nicht_gemessen")],
            "nicht_gemessen": [a["name"] for a in anteile if a.get("nicht_gemessen")],
            "korrektur": dict(erg.korrektur),
        }
        if e.ruhe:
            try:
                erg.protokoll.update(self.ruhemessung(lo, versatz["hz"], p_sig, float(e.pep_dbm)))
            except (Uebersteuert, RuntimeError) as exc:    # die Sendemessung bleibt gültig
                self.melde(f"{band}: receive/standby not measured: {exc}")
                erg.protokoll["ruhe_nicht_gemessen"] = ["Receive", "Standby"]
            except Abbruch as exc:
                erg.fehler = str(exc)
                self.melde(f"{band}: {exc}")
            finally:
                self._umschalten()                         # bereit für den nächsten Sendeversuch
        return erg

    def alle(self, e: Einstellung) -> list[Ergebnis]:
        aus = []
        try:
            for b in e.baender:
                if self.abbruch.is_set():
                    break
                aus.append(self.band(b, e))
                time.sleep(0.5)
        finally:
            if self.rx.empfaengt:
                self.rx.stoppe_empfang()
            if self.draussen:
                self.draussen = False
                self.melde(WIEDER_IM_BAND)
        return aus
