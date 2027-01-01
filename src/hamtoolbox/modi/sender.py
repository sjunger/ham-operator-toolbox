"""Aussenden von FT8/FT4: Sendesignal erzeugen und zeitgenau über ein Sendegerät abspielen.

- `Wellenform` liefert das GFSK-Signal blockweise bei beliebiger Geräterate (Phase bei 12 kS/s aus libftx,
  für die Geräterate linear interpoliert – die GFSK-Phase ist glatt), mit weicher Ein-/Ausblendung und
  optionaler Frequenzablage, Drift und Rauschen (Testgenerator).
- `Aussendung` öffnet den Sendestream kurz vor dem Slot, liefert bis zum Sendebeginn Nullen, dann die
  Wellenform, danach Nullen, und schließt den Stream. Der Startzeitpunkt wird aus der Zahl der bereits
  gelieferten Samples bestimmt, nicht aus einem Prozessstart (Phase 0: 0,3–1,8 s Streuung mit
  hackrf_transfer). Ein gerätespezifischer Verzug (`verzug_s`) wird abgezogen.

Lage am HackRF: Wunsch ist Mitte = Signal + 100 kHz (LO-Durchgriff und Spiegel weg vom Signal). Die Mitte
wird aber so weit verschoben, dass der ganze Durchlassbereich des Sendegeräts (HackRF: Basisbandfilter
1,75 MHz, also Mitte ± 875 kHz) im Band liegt – sonst fiele das Breitbandrauschen des Senders unter die
Bandkante. Bei 13 cm FT8/JTTY um 2320,07 MHz liegt die Mitte deshalb bei 2320,9 MHz, das Signal rund
830 kHz darunter.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.basis import TxSenke
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.ftx import RATE

log = logging.getLogger(__name__)

STARTVERSATZ_S = 0.5   # Aussendung beginnt 0,5 s nach Slotbeginn (WSJT-X)
VORLAUF_S = 1.0        # Stream so früh öffnen
RAMPE_S = 0.02
#: Lage des Signals relativ zur Mitte des Sendegeräts (Hz)
#: espdr-c5: polar records reach only ±19 kHz around the carrier, so the signal sits on the centre
ABLAGE_HZ = {"hackrf": -100_000.0, "esp32c5": -30_000.0, "espdr-c5": 0.0, "senke": 0.0, "cat": 0.0, "ht": 0.0}
#: Durchlassbereich des Sendegeräts (Hz), muss ganz im Band liegen
#: cat: Transceiver mit eigenem SSB-Filter, Signal als USB-Audio (Treiber wählt die Dial-Frequenz)
DURCHLASS_HZ = {"hackrf": 1_750_000.0, "esp32c5": 1_100_000.0, "espdr-c5": 1_000_000.0, "senke": 0.0, "cat": 0.0,
                "ht": 0.0}
RATE_SENDEN = {"hackrf": 2_000_000.0, "esp32c5": 125_000.0, "espdr-c5": 62_500.0, "senke": 48_000.0, "cat": 48_000.0,
               "ht": 48_000.0}


@dataclass(frozen=True)
class Auftrag:
    text: str
    modus: str
    dial_hz: float
    audio_hz: float          # Ton 0
    slot_beginn: float       # Unix-Zeit des Slots, in dem gesendet wird
    pegel: float = 0.9       # Amplitude 0 … 1
    # Testgenerator
    versatz_hz: float = 0.0
    drift_hz_s: float = 0.0
    snr_db: float | None = None

    @property
    def signal_hz(self) -> float:
        return self.dial_hz + self.audio_hz + self.versatz_hz

    @property
    def bandbreite_hz(self) -> float:
        return ba.bandbreite(self.modus)


def sendebewertung(band, klasse: str, contest: bool = False) -> tuple[bool, str]:
    """Bandeintrag (dienste.baender.Band) für die Bandliste bewerten: (anbieten, Grund für „nur Empfang“).
    Nicht angeboten wird ein Eintrag, auf dem der Bandplan die Betriebsart nirgends im Audiobereich
    vorsieht; „nur Empfang“, wenn die eigene Genehmigungsklasse dort nicht senden darf."""
    from hamtoolbox.geraete import bandplan, landesklassen
    if ba.ist_hoeren(band.modus):
        return True, "listening mode"
    tx = band.sende_dial_hz(band.dial_hz)
    if sicherheit.amateurband(tx) is None:
        return True, "TX frequency outside the amateur radio bands (converter)"
    try:
        unten, oben = ba.belegt(band.modus)
        bw, art = ba.bandbreite(band.modus), ba.art(band.modus)
    except (KeyError, ValueError):
        return True, ""          # unbekannte Betriebsart: Prüfung beim Senden
    audio = (0.0, 0.0) if ba.feste_audio(band.modus) else (200.0, 3_000.0)
    if not bandplan.freie_audio("A", tx, unten, oben, bw, art, audio, contest=contest):
        ausnahme = getattr(band, "bandplan_ausnahme", "")
        if ausnahme:
            im_contest = not contest and bandplan.freie_audio("A", tx, unten, oben, bw, art, audio, contest=True)
            return True, f"Band plan: {ausnahme} – " + ("transmit only in contest mode" if im_contest else
                                                         "RX only (transmit via cable in lab mode)")
        return False, ""
    if not bandplan.freie_audio(klasse, tx, unten, oben, bw, art, audio, contest=contest):
        return True, f"{landesklassen.anzeige(klasse)} may not transmit here"
    return True, ""


class Wellenform:
    """Liefert das Sendesignal bei `rate` mit Ton 0 bei `f_basis` (Hz, relativ zur Gerätemitte)."""

    def __init__(self, auftrag: Auftrag, rate: float, f_basis: float, seed: int = 0):
        self.a = auftrag
        self.rate = rate
        self.f_basis = f_basis
        self._phase12 = ba.phase12(auftrag.text, auftrag.modus)
        self._huelle12 = ba.huellkurve12(auftrag.text, auftrag.modus)
        rate_ph = ba.phase_rate(auftrag.text, auftrag.modus)       # 12 kS/s, Packet 9600 Bd 48 kS/s
        self.n = int(round(len(self._phase12) / rate_ph * rate))
        self.dauer = self.n / rate
        self._rng = np.random.default_rng(seed)
        self._t12 = np.arange(len(self._phase12)) / rate_ph

    def abschnitt(self, k0: int, n: int) -> np.ndarray:
        """Samples k0 … k0+n der Aussendung (außerhalb: 0)."""
        k = np.arange(k0, k0 + n, dtype=np.float64)
        t = k / self.rate
        innen = (k >= 0) & (k < self.n)
        ph = np.interp(t, self._t12, self._phase12)
        mitte = self.dauer / 2
        ph = ph + 2 * np.pi * self.f_basis * t + np.pi * self.a.drift_hz_s * (t - mitte) ** 2
        rampe = np.clip(np.minimum(t, self.dauer - t) / RAMPE_S, 0, 1)
        if self._huelle12 is not None:
            rampe = rampe * np.interp(t, self._t12, self._huelle12)
        y = (self.a.pegel * rampe * innen) * np.exp(1j * ph)
        if self.a.snr_db is not None:
            # Rauschen bezogen auf 2500 Hz, unabhängig von der Geräterate
            p = self.a.pegel ** 2 * 10 ** (-self.a.snr_db / 10) * (self.rate / 2500)
            y = y + np.sqrt(p / 2) * (self._rng.standard_normal(n) + 1j * self._rng.standard_normal(n)) * innen
            y = y / max(1.0, np.max(np.abs(y)))
        return y.astype(np.complex64)


class Aussendung:
    """Eine geplante Aussendung auf einem Sendegerät. Ablauf in einem eigenen Thread."""

    def __init__(self, geraet: TxSenke, art: str, auftrag: Auftrag, verzug_s: float = 0.0,
                 beim_ende: Callable[["Aussendung"], None] | None = None, kabeltest: bool = False):
        """`kabeltest=True` nur in Messskripten (Aussendung ausschließlich über Kabel mit Dämpfung),
        siehe `sicherheit.pruefe`."""
        kabeltest = kabeltest or sicherheit.FREIGABE.labor   # Labor-Modus: Senden nur über Kabel
        self.kabeltest = kabeltest
        self.geraet = geraet
        self.art = art
        self.auftrag = auftrag
        self.verzug_s = verzug_s
        self.beim_ende = beim_ende
        self.rate = RATE_SENDEN.get(art, 2_000_000.0)
        unten, oben = ba.belegt(auftrag.modus)
        bandbreite = auftrag.bandbreite_hz
        if art == "ht":                                     # FM-Handfunkgerät: auch SSTV belegt einen ganzen FM-Kanal
            from hamtoolbox.geraete import handfunk
            if handfunk.weg(auftrag.modus) is None:
                raise sicherheit.SendeSperre(handfunk.SPERRTEXT.format(auftrag.modus))
            if handfunk.weg(auftrag.modus) == "ton":
                unten, oben, bandbreite = -handfunk.KANAL_HZ, handfunk.KANAL_HZ, 2 * handfunk.KANAL_HZ
        von = auftrag.signal_hz + unten - 50
        bis = auftrag.signal_hz + oben + 50
        self.belegt_hz = (von, bis)
        if not kabeltest:
            sicherheit.betrieb(von, bis, bandbreite, ba.art(auftrag.modus))   # Klasse, Bandplan
        durchlass = DURCHLASS_HZ.get(art, 1_750_000.0)
        bandfilter = bool(getattr(geraet, "bandfilter", False))       # externes Bandfilter am Gerät (Haken)
        self.mitte_hz = sicherheit.sendemitte(von, bis, auftrag.signal_hz - ABLAGE_HZ.get(art, -100_000.0),
                                              durchlass, kabeltest=kabeltest, bandfilter=bandfilter)
        ablage = auftrag.signal_hz - self.mitte_hz
        if abs(ablage) + auftrag.bandbreite_hz > self.rate / 2:
            raise sicherheit.SendeSperre(f"Signal is outside the sampling bandwidth ({ablage / 1e3:.0f} kHz)")
        self.wellenform = Wellenform(auftrag, self.rate, ablage)
        self.abgebrochen = threading.Event()
        self.gestartet_um: float | None = None   # Unix-Zeit des ersten Signalsamples (geplant)
        self.fehler: str = ""
        self._faden: threading.Thread | None = None
        self._k = 0
        self._beginn_k = 0
        sicherheit.pruefe(self.mitte_hz, von, bis, durchlass, kabeltest=kabeltest,   # wirft SendeSperre
                          bandfilter=bandfilter)

    def starte(self) -> None:
        self._faden = threading.Thread(target=self._lauf, name="aussendung", daemon=True)
        self._faden.start()

    def _quelle(self, n: int) -> np.ndarray | None:
        if self.abgebrochen.is_set():
            return None
        k_signal = self._k - self._beginn_k
        if k_signal >= self.wellenform.n + int(0.2 * self.rate):
            return None
        y = self.wellenform.abschnitt(k_signal, n)
        self._k += n
        return y

    def _lauf(self) -> None:
        a = self.auftrag
        beginn = a.slot_beginn + ba.startversatz(a.modus)
        try:
            # Geräte mit langsamer PTT-Umschaltung (CAT-Transceiver) früher öffnen; der Sendeverzug kommt dazu
            vorlauf = VORLAUF_S + float(getattr(self.geraet, "vorlauf_s", 0.0) or 0.0) + max(0.0, self.verzug_s)
            warten = beginn - vorlauf - time.time()
            if warten > 0 and self.abgebrochen.wait(warten):
                return
            jetzt = time.time()
            # bis zum Sendebeginn Nullen: so viele Samples, wie bis dahin vergehen (abzüglich Geräteverzug)
            self._beginn_k = max(0, int(round((beginn - jetzt - self.verzug_s) * self.rate)))
            self._k = 0
            self.gestartet_um = beginn
            fertig = threading.Event()
            vorschlagen = getattr(self.geraet, "dial_vorschlagen", None)   # CAT-Transceiver: Dial des Bandeintrags
            if callable(vorschlagen):
                vorschlagen(a.dial_hz)
            sendeart = getattr(self.geraet, "sendeart", None)              # Handfunkgerät: Ton oder FM
            if callable(sendeart):
                sendeart(a.modus)
            self.geraet.starte_senden(self.mitte_hz, self.rate, self._quelle, fertig.set,
                                      belegt_hz=self.belegt_hz,
                                      **({"kabeltest": True} if self.kabeltest else {}))
            gesamt = (self._beginn_k + self.wellenform.n) / self.rate + 3.0
            fertig.wait(gesamt)
        except Exception as exc:  # Gerät oder Freigabe
            self.fehler = str(exc)
            log.exception("Transmission failed")
        finally:
            try:
                self.geraet.stoppe_senden()
            except Exception:
                log.exception("Stopping the transmitter failed")
            if self.beim_ende:
                self.beim_ende(self)

    def abbrechen(self) -> None:
        self.abgebrochen.set()
        try:
            self.geraet.stoppe_senden()
        except Exception:
            log.exception("Halt Tx: stopping failed")

    @property
    def laeuft(self) -> bool:
        return bool(self._faden and self._faden.is_alive())

    @property
    def sendet(self) -> bool:
        """Sender ist getastet (nicht mehr nur auf den Slot wartend)."""
        return self.laeuft and self.gestartet_um is not None and not self.abgebrochen.is_set()


def naechster_sendeslot(jetzt: float, modus: str, gerade: bool, vorlauf_s: float = VORLAUF_S + 0.3) -> float:
    """Beginn des nächsten Slots mit der gewünschten Parität (even/odd), der noch rechtzeitig erreichbar ist."""
    periode = ba.periode(modus)
    n = int(jetzt // periode) + 1
    while True:
        beginn = n * periode
        if (n % 2 == 0) == gerade and beginn - jetzt >= vorlauf_s - ba.startversatz(modus):
            return beginn
        n += 1


def spaetester_einstieg(jetzt: float, modus: str, gerade: bool) -> float | None:
    """Wie WSJT-X: In einen laufenden eigenen Slot darf noch bis kurz nach Beginn eingestiegen werden.
    Liefert den laufenden Slotbeginn, wenn höchstens 2 s (FT8) bzw. 1 s (FT4) vergangen sind."""
    periode = ba.periode(modus)
    n = int(jetzt // periode)
    grenze = {"FT4": 1.0, "FT2": 0.5}.get(modus, 2.0)
    if (n % 2 == 0) == gerade and jetzt - n * periode <= grenze:
        return n * periode
    return None


__all__ = ["Auftrag", "Wellenform", "Aussendung", "naechster_sendeslot", "DAUER_S"]
