"""Arbeitsplatz „CW“: CW-Bake senden (Kennung in Morse, danach Dauerträger) und den Pegel an der RX-Frequenz
groß mit Spitzenwert und Verlauf zeigen – zum Ausrichten von Antennen, für Funkfeld- und Kabelmessungen.
Eine CW-Dekodierung gibt es nicht."""

from __future__ import annotations

import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

VERLAUF_S = 300.0


class CwAnsicht(QWidget):
    starten = Signal(str, str, int)      # Kennung, Betriebsartname (CW-<WpM>-<Träger s>), Durchgänge (0 = endlos)
    stopp = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.eigen = ""
        self._verlauf: list[tuple[float, float]] = []
        self._max = float("-inf")
        lay = QHBoxLayout(self)

        # Bake senden
        bake = QGroupBox("CW-Bake senden")
        bv = QVBoxLayout(bake)
        f = QFormLayout()
        self.text = QLineEdit()
        self.text.setToolTip("Muss das eigene Rufzeichen enthalten")
        self.wpm = QSpinBox()
        self.wpm.setRange(5, 40)
        self.wpm.setValue(12)
        self.wpm.setSuffix(" WpM")
        self.traeger = QSpinBox()
        self.traeger.setRange(0, 600)
        self.traeger.setValue(20)
        self.traeger.setSuffix(" s Träger")
        self.anzahl = QSpinBox()
        self.anzahl.setRange(0, 1000)
        self.anzahl.setSpecialValueText("endlos (bis Stopp)")
        self.anzahl.setMaximumWidth(220)
        tempo = QHBoxLayout()
        tempo.addWidget(self.wpm)
        tempo.addWidget(QLabel("danach"))
        tempo.addWidget(self.traeger)
        tempo.addStretch(1)
        f.addRow("Kennung", self.text)
        f.addRow("Tempo", tempo)
        f.addRow("Durchgänge", self.anzahl)
        bv.addLayout(f)
        knoepfe = QHBoxLayout()
        self.start = QPushButton("Bake starten")
        self.start.setMinimumHeight(34)
        self.start.clicked.connect(self._starten)
        self.halt = QPushButton("Stopp")
        self.halt.setMinimumHeight(34)
        self.halt.clicked.connect(self.stopp)
        knoepfe.addWidget(self.start)
        knoepfe.addWidget(self.halt)
        knoepfe.addStretch(1)
        bv.addLayout(knoepfe)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        bv.addWidget(self.zustand)
        hinweis = QLabel("Tonhöhe = TX in der Sendeleiste. Nur über Kabel mit Dämpfung oder im Rahmen der eigenen "
                         "Genehmigung; zum Ausrichten kurz und außerhalb des Bakensegments.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        bv.addWidget(hinweis)
        bv.addStretch(1)
        lay.addWidget(bake, 2)

        # Pegel an RX
        pegel = QGroupBox("Pegel an der RX-Frequenz (50 Hz)")
        pv = QVBoxLayout(pegel)
        zeile = QHBoxLayout()
        self.snr = QLabel("–")
        self.snr.setStyleSheet("font-size: 34px; font-weight: bold")
        self.snr.setToolTip("S/N eines Trägers an der RX-Frequenz in 50 Hz Bandbreite, laufend (0,5 s)")
        zeile.addWidget(self.snr)
        self.werte = QLabel("")
        self.werte.setStyleSheet("color: gray")
        zeile.addWidget(self.werte, 1)
        neu = QPushButton("Maximum zurücksetzen")
        neu.clicked.connect(self.max_zuruecksetzen)
        zeile.addWidget(neu)
        pv.addLayout(zeile)
        self.plot = pg.PlotWidget(background="#101418")
        self.plot.setLabel("bottom", "Sekunden vor jetzt")
        self.plot.setLabel("left", "S/N [dB]")
        self.plot.showGrid(x=True, y=True, alpha=0.2)
        self.plot.setXRange(-VERLAUF_S, 0)
        self.plot.setYRange(-10, 40)
        self.kurve = self.plot.plot(pen=pg.mkPen("#5fd38d", width=2))
        self.max_linie = pg.InfiniteLine(angle=0, pen=pg.mkPen("#ffc94a", style=Qt.PenStyle.DashLine))
        self.max_linie.hide()
        self.plot.addItem(self.max_linie)
        pv.addWidget(self.plot, 1)
        lay.addWidget(pegel, 3)

    def setze_station(self, eigen: str, locator: str) -> None:
        self.eigen = eigen.upper()
        if not self.text.text().strip() or self.eigen not in self.text.text().upper().split():
            self.text.setText(f"VVV DE {self.eigen} {self.eigen} {locator[:6].upper()}".strip())

    @property
    def modus(self) -> str:
        return f"CW-{self.wpm.value()}-{self.traeger.value()}"

    def _starten(self) -> None:
        from hamtoolbox.modi import cw
        t = self.text.text().strip().upper()
        if not self.eigen or self.eigen not in t.split():
            self.zustand.setText("Die Kennung muss das eigene Rufzeichen enthalten.")
            return
        try:
            cw.tastung(t, cw.modus_aus_name(self.modus))
        except ValueError as exc:
            self.zustand.setText(str(exc))
            return
        self.max_zuruecksetzen()
        self.starten.emit(t, self.modus, self.anzahl.value())

    def zeige_zustand(self, text: str) -> None:
        self.zustand.setText(text)

    def max_zuruecksetzen(self) -> None:
        self._max = float("-inf")
        self.max_linie.hide()

    def zeige_pegel(self, pegel_db: float, snr_db: float, t: float | None = None) -> None:
        t = time.time() if t is None else t
        self._max = max(self._max, snr_db)
        self._verlauf = [(a, b) for a, b in self._verlauf if t - a <= VERLAUF_S] + [(t, snr_db)]
        self.snr.setText(f"{snr_db:+.1f} dB")
        self.werte.setText(f"Pegel {pegel_db:.1f} dB · Maximum {self._max:+.1f} dB")
        x = np.array([a - t for a, _ in self._verlauf])
        y = np.array([b for _, b in self._verlauf])
        self.kurve.setData(x, y)
        self.max_linie.setValue(self._max)
        self.max_linie.show()
