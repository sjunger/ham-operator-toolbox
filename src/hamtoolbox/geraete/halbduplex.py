"""Halbduplex an einem Gerät: ein Gerät empfängt und sendet abwechselnd (HackRF kann beides, aber nicht
gleichzeitig). Die Hülle sieht für die Sendewege der App wie ein eigenes Sendegerät aus: vor `starte_senden`
pausiert sie den laufenden Empfang, nach `stoppe_senden` setzt sie ihn auf derselben Frequenz fort.

Alle Sendewege (Aussendung mit Zeitraster, Bake, Tune, Packet, KG-STV, SSTV, FreeDV, FreeDATA, DATV, ATV) holen
ihr Gerät über `Hauptfenster._sendegeraet` und rufen `starte_senden` und `stoppe_senden` – damit gilt die
Umschaltung überall.
"""

from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger(__name__)

#: Ausschwingen nach dem Senden, bevor der Empfang wieder anläuft (Puffer des Geräts leeren)
NACHLAUF_S = 0.05


class Halbduplex:
    def __init__(self, empfang):
        self.empfang = empfang
        self.geraet = empfang.geraet
        self._lock = threading.Lock()
        self.umschaltungen = 0
        self._aktiv = False

    def __getattr__(self, name):
        # alles Übrige (setze_verstaerkung, name, korrigiert …) geht an das Gerät
        return getattr(self.__dict__["geraet"], name)

    def starte_senden(self, mitte_hz: float, rate: float, quelle, beim_ende=None, belegt_hz=None,
                      kabeltest: bool = False) -> None:
        with self._lock:
            self.empfang.pausieren()
            self._umschalten()
            try:
                self.geraet.starte_senden(mitte_hz, rate, quelle, beim_ende=beim_ende, belegt_hz=belegt_hz,
                                          kabeltest=kabeltest)
            except Exception:
                self.empfang.fortsetzen()
                raise
            self.umschaltungen += 1
            self._aktiv = True

    def stoppe_senden(self) -> None:
        with self._lock:
            if not self._aktiv:
                self.geraet.stoppe_senden()
                return
            self._aktiv = False
            try:
                self.geraet.stoppe_senden()
                self._umschalten()
            finally:
                time.sleep(NACHLAUF_S)
                try:
                    self.empfang.fortsetzen()
                except Exception:  # Empfang lässt sich nicht fortsetzen: melden, Senden war trotzdem beendet
                    log.exception("Empfang nach dem Senden nicht fortgesetzt")

    def _umschalten(self) -> None:
        """Gerät sauber zwischen den Richtungen wechseln (HackRF: Ströme beenden, warten, schließen)."""
        umschalten = getattr(self.geraet, "umschalten", None)
        if umschalten:
            umschalten()

    @property
    def sendet(self) -> bool:
        return self.geraet.sendet

    def schliessen(self) -> None:
        """Das Gerät gehört dem Empfang – hier nur ein laufendes Senden beenden."""
        if self._aktiv:
            self.stoppe_senden()
