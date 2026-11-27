"""Gemeinsame Rotorverbindung (Hamlib rotctld) für die ganze App: ein Faden fragt den Rotor alle 2 s ab und führt
Aufträge aus (drehen, anhalten, parken). Rotorfenster, EME, Airplane Scatter, Meteor/Es und die Rechtsklickmenüs
benutzen dieselbe Verbindung; die Oberfläche wartet nie auf rotctld.

Eingerichtet wird der Rotor in Einstellungen → Geräte („Rotor vorhanden“); ohne das ist der Dienst getrennt und die
Rotorfunktionen der App bleiben ausgeblendet.
"""

from __future__ import annotations

import queue
import threading

from PySide6.QtCore import QObject, Signal

from hamtoolbox.geraete.rotor import Rotor, RotorFehler

ABFRAGE_S = 2.0


class RotorDienst(QObject):
    stand = Signal(object, object, str)       # Azimut, Elevation (None bei Fehler), Zustandstext

    def __init__(self, parent=None):
        super().__init__(parent)
        self.host, self.port = "127.0.0.1", 4533
        self.az: float | None = None
        self.el: float | None = None
        self.text = "nicht verbunden"
        self._auftraege: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._faden: threading.Thread | None = None
        self.stand.connect(self._merken)

    @property
    def verbunden(self) -> bool:
        return self._faden is not None

    def verbinden(self, host: str, port: int) -> None:
        if self.verbunden and (host, port) == (self.host, self.port):
            return
        self.trennen()
        self.host, self.port = host or "127.0.0.1", int(port)
        self._stop = threading.Event()
        self._auftraege = queue.Queue()
        self._faden = threading.Thread(target=self._lauf, args=(Rotor(self.host, self.port), self._stop,
                                                                self._auftraege), daemon=True, name="rotor")
        self._faden.start()
        self.text = f"Verbinde mit {self.host}:{self.port} …"

    def trennen(self) -> None:
        self._stop.set()
        self._faden = None
        self.az = self.el = None
        self.text = "nicht verbunden"

    # --- Aufträge (kehren sofort zurück) -----------------------------------------------------------------------
    def fahren(self, az: float, el: float = 0.0, wer: str = "") -> bool:
        if not self.verbunden:
            return False
        self._auftraege.put(("setze", az % 360, max(0.0, min(90.0, el)), wer))
        return True

    def setze(self, az: float, el: float = 0.0) -> None:
        """Wie `Rotor.setze` (für EME, Airplane Scatter, Meteor/Es), aber ohne zu warten."""
        self.fahren(az, el)

    def stopp(self) -> None:
        if self.verbunden:
            self._auftraege.put(("stopp",))

    def parken(self, az: float = 0.0, el: float = 0.0) -> None:
        if self.verbunden:
            self._auftraege.put(("parken", az, el))

    # --- Faden ---------------------------------------------------------------------------------------------------
    def _lauf(self, rotor: Rotor, stop: threading.Event, auftraege: queue.Queue) -> None:
        while not stop.is_set():
            text = ""
            try:
                a = auftraege.get(timeout=ABFRAGE_S)
            except queue.Empty:
                a = None
            try:
                if a and a[0] == "setze":
                    rotor.setze(a[1], a[2])
                    text = f"dreht auf Az {a[1]:.0f}° El {a[2]:.0f}°" + (f" ({a[3]})" if a[3] else "")
                elif a and a[0] == "stopp":
                    rotor.stopp()
                    text = "angehalten"
                elif a and a[0] == "parken":
                    try:
                        rotor.parken()
                    except RotorFehler:           # nicht jeder Rotor kennt „K“: dann Parkrichtung anfahren
                        rotor.setze(a[1], a[2])
                    text = "parkt"
                az, el = rotor.lese()
            except RotorFehler as exc:
                if not stop.is_set():
                    self.stand.emit(None, None, str(exc))
                continue
            if not stop.is_set():
                self.stand.emit(az, el, text)

    def _merken(self, az, el, text: str) -> None:
        if not self.verbunden:
            return
        if az is None:
            self.text = f"⚠ {text}"
            return
        self.az, self.el = az, el
        self.text = f"verbunden mit {self.host}:{self.port}" + (f" – {text}" if text else "")
