"""Fenster „Rotor“: Antenne über Hamlib rotctld drehen – Kompassrose mit Ist- und Zielrichtung (Klick setzt das Ziel),
Azimut/Elevation eingeben, zur Gegenstation (kurzer oder langer Weg aus den Locatoren), Stopp und Parken.

Der Rotor wird in einem eigenen Faden alle 2 s abgefragt und angesteuert; die Oberfläche wartet nie auf rotctld.
"""

from __future__ import annotations

import math
import queue
import threading

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from hamtoolbox.geraete.rotor import Rotor, RotorFehler

ABFRAGE_S = 2.0


def peilung(eigen_loc: str, dx_loc: str) -> tuple[float, float, float] | None:
    """(kurzer Weg °, langer Weg °, Entfernung km) vom eigenen zum DX-Locator, sonst None."""
    from hamtoolbox.himmel.flugscatter import entfernung_m, richtung
    from hamtoolbox.modi.packet.aprs import locator_mitte
    try:
        la1, lo1 = locator_mitte(eigen_loc)
        la2, lo2 = locator_mitte(dx_loc)
    except (ValueError, IndexError):
        return None
    kurz = richtung(la1, lo1, la2, lo2)
    return kurz, (kurz + 180) % 360, entfernung_m(la1, lo1, la2, lo2) / 1000


class Kompassrose(QWidget):
    """Rose mit Nordrichtung oben: grün = Rotor, gelb gestrichelt = Ziel, blau = Gegenstation (kurzer Weg)."""
    gewaehlt = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self.ist: float | None = None
        self.ziel: float | None = None
        self.dx: float | None = None
        self.setToolTip("Klick: Zielrichtung wählen")

    def _geometrie(self) -> tuple[QPointF, float]:
        r = min(self.width(), self.height()) / 2 - 22
        return QPointF(self.width() / 2, self.height() / 2), r

    def _punkt(self, m: QPointF, r: float, az: float) -> QPointF:
        w = math.radians(az)
        return QPointF(m.x() + r * math.sin(w), m.y() - r * math.cos(w))

    def paintEvent(self, _e) -> None:  # noqa: N802 (Qt-API)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m, r = self._geometrie()
        p.setPen(QPen(self.palette().mid().color(), 1.5))
        p.drawEllipse(m, r, r)
        p.setPen(QPen(self.palette().text().color(), 1))
        schrift = QFont(self.font())
        schrift.setBold(True)
        p.setFont(schrift)
        for az in range(0, 360, 10):
            lang = 10 if az % 30 == 0 else 4
            p.drawLine(self._punkt(m, r, az), self._punkt(m, r - lang, az))
        for az, t in ((0, "N"), (90, "O"), (180, "S"), (270, "W")):
            q = self._punkt(m, r + 12, az)
            p.drawText(QRectF(q.x() - 10, q.y() - 9, 20, 18), Qt.AlignmentFlag.AlignCenter, t)
        if self.dx is not None:
            p.setPen(QPen(QColor("#1e88e5"), 2))
            p.drawLine(self._punkt(m, r - 14, self.dx), self._punkt(m, r, self.dx))
        if self.ziel is not None:
            p.setPen(QPen(QColor("#f9a825"), 2, Qt.PenStyle.DashLine))
            p.drawLine(m, self._punkt(m, r - 4, self.ziel))
        if self.ist is not None:
            stift = QPen(QColor("#2e7d32"), 4)
            stift.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(stift)
            p.drawLine(m, self._punkt(m, r - 8, self.ist))
        p.end()

    def mousePressEvent(self, e) -> None:  # noqa: N802 (Qt-API)
        m, _r = self._geometrie()
        dx, dy = e.position().x() - m.x(), e.position().y() - m.y()
        if dx or dy:
            self.gewaehlt.emit(round((math.degrees(math.atan2(dx, -dy)) + 360) % 360))


class RotorFenster(QWidget):
    _stand = Signal(object, object, str)          # Az, El (oder None), Zustandstext – aus dem Faden

    def __init__(self, einst, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.e = einst                               # konfiguration.RotorEinstellung
        self.setWindowTitle("Rotor")
        self.eigen_loc = ""
        self.dx_ruf = self.dx_loc = ""
        self._auftraege: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._faden: threading.Thread | None = None
        lay = QVBoxLayout(self)

        verbindung = QHBoxLayout()
        verbindung.addWidget(QLabel("rotctld"))
        self.host = QLineEdit(self.e.host)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(self.e.port)
        self.verbinden = QCheckBox("Verbinden")
        self.verbinden.setToolTip("Hamlib rotctld, z. B. „rotctld -m 202 -r /dev/cu.usbserial-…“ (Modell laut rotctl -l)")
        verbindung.addWidget(self.host, 1)
        verbindung.addWidget(self.port)
        verbindung.addWidget(self.verbinden)
        lay.addLayout(verbindung)
        self.zustand = QLabel("nicht verbunden")
        self.zustand.setStyleSheet("color: gray")
        lay.addWidget(self.zustand)

        mitte = QHBoxLayout()
        self.rose = Kompassrose()
        self.rose.gewaehlt.connect(self._rose_gewaehlt)
        mitte.addWidget(self.rose, 3)
        rechts = QVBoxLayout()
        self.anzeige = QLabel("Az –  El –")
        self.anzeige.setStyleSheet("font-size: 28px; font-weight: bold")
        rechts.addWidget(self.anzeige)
        ziel = QGroupBox("Ziel")
        zf = QFormLayout(ziel)
        self.ziel_az = QDoubleSpinBox()
        self.ziel_az.setRange(0, 359.9)
        self.ziel_az.setDecimals(0)
        self.ziel_az.setSuffix("°")
        self.ziel_az.setWrapping(True)
        self.ziel_el = QDoubleSpinBox()
        self.ziel_el.setRange(0, 90)
        self.ziel_el.setDecimals(0)
        self.ziel_el.setSuffix("°")
        zf.addRow("Azimut", self.ziel_az)
        zf.addRow("Elevation", self.ziel_el)
        knoepfe = QHBoxLayout()
        self.drehen = QPushButton("Drehen")
        self.stopp = QPushButton("Stopp")
        self.parken = QPushButton("Parken")
        for k in (self.drehen, self.stopp, self.parken):
            knoepfe.addWidget(k)
        zf.addRow(knoepfe)
        rechts.addWidget(ziel)
        gegen = QGroupBox("Gegenstation")
        gv = QVBoxLayout(gegen)
        self.gegen_text = QLabel("Kein DX-Locator (DX Call und Locator in der Bedienung)")
        self.gegen_text.setWordWrap(True)
        gv.addWidget(self.gegen_text)
        gk = QHBoxLayout()
        self.kurz = QPushButton("Kurzer Weg")
        self.lang = QPushButton("Langer Weg")
        gk.addWidget(self.kurz)
        gk.addWidget(self.lang)
        gv.addLayout(gk)
        rechts.addWidget(gegen)
        rechts.addStretch(1)
        mitte.addLayout(rechts, 2)
        lay.addLayout(mitte, 1)

        self._stand.connect(self._zeige_stand)
        self.verbinden.toggled.connect(self._umschalten)
        self.drehen.clicked.connect(lambda: self._fahren(self.ziel_az.value(), self.ziel_el.value()))
        self.stopp.clicked.connect(lambda: self._auftrag(("stopp",)))
        self.parken.clicked.connect(lambda: self._auftrag(("parken", self.e.park_az, self.e.park_el)))
        self.kurz.clicked.connect(lambda: self._zur_gegenstation(lang=False))
        self.lang.clicked.connect(lambda: self._zur_gegenstation(lang=True))
        self._knoepfe(False)
        self.setze_gegenstation("", "", "")

    # --- Gegenstation ------------------------------------------------------------------------------------------
    def setze_gegenstation(self, eigen_loc: str, dx_ruf: str, dx_loc: str) -> None:
        self.eigen_loc, self.dx_ruf, self.dx_loc = eigen_loc.strip(), dx_ruf.strip().upper(), dx_loc.strip()
        w = peilung(self.eigen_loc, self.dx_loc) if self.eigen_loc and len(self.dx_loc) >= 4 else None
        self.rose.dx = w[0] if w else None
        if w:
            self.gegen_text.setText(f"{self.dx_ruf or 'DX'} {self.dx_loc.upper()} – {w[2]:.0f} km, "
                                    f"kurzer Weg {w[0]:.0f}°, langer Weg {w[1]:.0f}°")
        else:
            self.gegen_text.setText("Kein DX-Locator (DX Call und Locator in der Bedienung)"
                                    if self.eigen_loc else "Eigener Locator fehlt (Einstellungen → Station)")
        self.kurz.setEnabled(bool(w) and self.verbinden.isChecked())
        self.lang.setEnabled(bool(w) and self.verbinden.isChecked())
        self.rose.update()

    def _zur_gegenstation(self, lang: bool) -> None:
        w = peilung(self.eigen_loc, self.dx_loc)
        if w:
            self._fahren(w[1] if lang else w[0], 0.0)

    # --- Befehle -----------------------------------------------------------------------------------------------
    def _rose_gewaehlt(self, az: float) -> None:
        self.ziel_az.setValue(az)
        if self.verbinden.isChecked():
            self._fahren(az, self.ziel_el.value())

    def _fahren(self, az: float, el: float) -> None:
        self.ziel_az.setValue(az % 360)
        self.ziel_el.setValue(el)
        self.rose.ziel = az % 360
        self.rose.update()
        self._auftrag(("setze", az % 360, el))

    def _auftrag(self, a: tuple) -> None:
        if self._faden is not None:
            self._auftraege.put(a)

    def _knoepfe(self, an: bool) -> None:
        for k in (self.drehen, self.stopp, self.parken):
            k.setEnabled(an)
        w = an and peilung(self.eigen_loc, self.dx_loc) is not None
        self.kurz.setEnabled(w)
        self.lang.setEnabled(w)

    def _umschalten(self, an: bool) -> None:
        self.e.host = self.host.text().strip() or "127.0.0.1"
        self.e.port = self.port.value()
        self.e.verbinden = an
        self.trennen()
        if an:
            self._stop = threading.Event()
            self._faden = threading.Thread(target=self._lauf, args=(Rotor(self.e.host, self.e.port), self._stop),
                                           daemon=True, name="rotor")
            self._faden.start()
            self.zustand.setText(f"Verbinde mit {self.e.host}:{self.e.port} …")
        self._knoepfe(an)

    def trennen(self) -> None:
        self._stop.set()
        self._faden = None
        self._auftraege = queue.Queue()
        self.zustand.setText("nicht verbunden")

    def _lauf(self, rotor: Rotor, stop: threading.Event) -> None:
        auftraege = self._auftraege
        while not stop.is_set():
            text = ""
            try:
                a = auftraege.get(timeout=ABFRAGE_S)
            except queue.Empty:
                a = None
            try:
                if a and a[0] == "setze":
                    rotor.setze(a[1], a[2])
                    text = f"dreht auf Az {a[1]:.0f}° El {a[2]:.0f}°"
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
                    self._stand.emit(None, None, str(exc))
                continue
            if not stop.is_set():
                self._stand.emit(az, el, text)

    def _zeige_stand(self, az, el, text: str) -> None:
        if not self.verbinden.isChecked():
            return
        if az is None:
            self.zustand.setText(f"⚠ {text}")
            return
        self.rose.ist = az
        self.rose.update()
        self.anzeige.setText(f"Az {az:.0f}°  El {el:.0f}°")
        self.zustand.setText(f"verbunden mit {self.e.host}:{self.e.port}" + (f" – {text}" if text else ""))

    def closeEvent(self, e) -> None:  # noqa: N802 (Qt-API)
        super().closeEvent(e)              # Verbindung bleibt; Fenster nur ausgeblendet
