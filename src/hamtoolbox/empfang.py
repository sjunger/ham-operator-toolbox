"""Empfangskette ohne Oberfläche: Gerät → Spektrum (Breitband) und Kanal (Dial → 12 kS/s).

Wählt die Mittenfrequenz so, dass die Dial-Frequenz neben dem Gleichanteil und bekannten Störlinien
liegt, und meldet bekannte Störlinien für die Anzeige.
"""

from __future__ import annotations

import logging

from hamtoolbox import geraete
from hamtoolbox.dienste.konfiguration import Geraet as GeraetEinstellung
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.dsp.spektrum import Spektrum
from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.basis import IqBlock, RxQuelle

log = logging.getLogger(__name__)

#: (Abtastrate, Abstand Dial → Mitte) je Geräteart. Die Mitte liegt ÜBER der Dial-Frequenz: so bleibt am
#: unteren Bandrand (13 cm: 2320,0xx MHz) auch die Empfängerabstimmung im Band – eine Gegenstation muss
#: nie unterhalb der Bandkante senden, damit wir sie empfangen. Der Gleichanteil liegt abseits des Signals.
ABSTIMMUNG = {"hackrf": (2_000_000.0, 300_000.0), "esp32c5": (250_000.0, 25_000.0), "espdr-c5": (250_000.0, 25_000.0),
              "ht": (48_000.0, 0.0),       # Handfunkgerät am Tonadapter
              "cat": (48_000.0, 0.0)}      # Transceiver: USB-Audio als analytisches Signal, Mitte = Dial
#: Taktquellen, deren Oberwellen als Störlinien auftreten (Phase 0: 2320,000 MHz = 58 × 40 MHz)
TAKTE_HZ = {"hackrf": (40e6,), "esp32c5": (40e6, 48e6), "espdr-c5": (40e6, 48e6)}


def stoerlinien(art: str, von_hz: float, bis_hz: float) -> list[float]:
    linien = []
    for takt in TAKTE_HZ.get(art, ()):
        n0 = int(von_hz // takt) + 1
        for n in range(n0, int(bis_hz // takt) + 1):
            linien.append(n * takt)
    return sorted(set(linien))


class Empfang:
    def __init__(self, fft: int = 4096):
        self.spektrum = Spektrum(fft=fft)
        self.kanal = Kanal(0.0)
        self.geraet: RxQuelle | None = None
        self.art = ""
        self.mitte_hz = 0.0
        self.rate = 0.0
        self.bloecke = 0
        self.luecken = 0
        #: weitere Abnehmer der IQ-Blöcke (z. B. Bakennachführung); laufen im Empfangsthread
        self.beobachter: list = []
        self.pausiert = False             # Halbduplex: Gerät sendet gerade

    def _block(self, b: IqBlock) -> None:
        self.bloecke += 1
        self.luecken += b.luecke
        self.spektrum.verarbeite(b)
        self.kanal.verarbeite(b)
        for f in list(self.beobachter):
            try:
                f(b)
            except Exception:  # ein Beobachter darf den Empfang nicht stören
                log.exception("Beobachter des Empfangs fehlgeschlagen")

    def starte(self, einstellung: GeraetEinstellung, dial_hz: float) -> None:
        self.stoppe()
        self.art = einstellung.kennung.split(":", 1)[0]
        d = geraete.erzeuge(einstellung.kennung, einstellung.ppm, einstellung.verstaerkung)
        if not isinstance(d, RxQuelle):
            raise geraete.GeraeteFehler(f"{einstellung.kennung} cannot receive")
        try:
            d.oeffnen()
            rate, abstand = ABSTIMMUNG.get(self.art, (0.0, 0.0))
            if self.art == "datei":
                rate, mitte = d.rate, d.mitte_hz
            else:
                mitte = sicherheit.empfangsmitte(dial_hz, abstand)
            self.kanal.setze_dial(dial_hz)
            self.spektrum.zuruecksetzen()
            self.bloecke = self.luecken = 0
            d.starte_empfang(mitte, rate, self._block)
        except Exception:
            # nicht offen liegen lassen: sonst hielte z. B. ein verwaistes rigctld den USB-Port des Transceivers
            try:
                d.schliessen()
            except Exception:  # noqa: BLE001 – der erste Fehler zählt
                log.exception("Error while closing the receiver")
            raise
        self.geraet, self.mitte_hz, self.rate = d, mitte, rate

    def pausieren(self) -> None:
        """Halbduplex: Empfang anhalten, Gerät bleibt offen (es sendet gleich)."""
        if self.geraet and not self.pausiert:
            self.geraet.stoppe_empfang()
            self.pausiert = True

    def fortsetzen(self) -> None:
        """Halbduplex: nach dem Senden auf derselben Mitte weiter empfangen; der Kanal setzt neu auf (die
        Blockzählung des Geräts beginnt von vorn)."""
        if self.geraet and self.pausiert:
            self.kanal.setze_dial(self.kanal.dial_hz)
            self.geraet.starte_empfang(self.mitte_hz, self.rate, self._block)
            self.pausiert = False

    def setze_dial(self, dial_hz: float) -> None:
        if self.geraet and self.art != "datei":
            abstand = ABSTIMMUNG.get(self.art, (0, 0))[1]
            self.mitte_hz = sicherheit.empfangsmitte(dial_hz, abstand)
            if not self.pausiert:              # während des Sendens nicht umstimmen; fortsetzen nimmt die neue Mitte
                self.geraet.setze_frequenz(self.mitte_hz)
        self.kanal.setze_dial(dial_hz)

    def stoerlinien(self) -> list[float]:
        if not self.rate:
            return []
        return stoerlinien(self.art, self.mitte_hz - self.rate / 2, self.mitte_hz + self.rate / 2)

    def stoppe(self) -> None:
        if self.geraet:
            try:
                if getattr(self.geraet, "sendet", False):      # Halbduplex: erst das Senden beenden
                    self.geraet.stoppe_senden()
                self.geraet.stoppe_empfang()
                self.geraet.schliessen()
            except Exception:
                log.exception("Error while stopping the reception")
            self.geraet = None
        self.pausiert = False

    @property
    def laeuft(self) -> bool:
        return self.geraet is not None
