"""Reiter „DATV“: DVB-S senden (Testbild mit Rufzeichen oder Videodatei), Kenndaten des Kanals."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from hamtoolbox.modi.datv.dvbs import PUNKTIERUNG, DvbsParameter

SYMBOLRATEN = (125_000, 250_000, 333_000, 500_000, 1_000_000, 1_500_000, 2_000_000)


class DatvAnsicht(QWidget):
    starten = Signal(object, object, float)     # DvbsParameter, Videodatei oder None, Signalmitte (Hz)
    stoppen = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        hinweis = QLabel("DVB-S (EN 300 421) über das Sendegerät. Rufzeichen und Locator stehen im Bild und als "
                         "Dienstname. Senden nur im Rahmen der Genehmigung (13 cm) oder über Kabel mit Dämpfung.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.frequenz = QDoubleSpinBox()
        self.frequenz.setDecimals(3)
        self.frequenz.setRange(1.0, 6000.0)
        self.frequenz.setSuffix(" MHz")
        self.frequenz.setValue(2350.0)
        self.symbolrate = QComboBox()
        for sr in SYMBOLRATEN:
            self.symbolrate.addItem(f"{sr / 1000:g} kS/s", sr)
        self.symbolrate.setCurrentIndex(2)
        self.fec = QComboBox()
        self.fec.addItems(list(PUNKTIERUNG))
        self.quelle = QLabel("Testbild")
        wahl = QPushButton("Videodatei …")
        wahl.clicked.connect(self._waehlen)
        test = QPushButton("Testbild")
        test.clicked.connect(lambda: self._setze_datei(None))
        q = QHBoxLayout()
        q.addWidget(self.quelle, 1)
        q.addWidget(wahl)
        q.addWidget(test)
        f.addRow("Signalmitte", self.frequenz)
        f.addRow("Symbolrate", self.symbolrate)
        f.addRow("Coderate", self.fec)
        f.addRow("Quelle", q)
        lay.addLayout(f)
        self.kenndaten = QLabel("")
        lay.addWidget(self.kenndaten)
        knoepfe = QHBoxLayout()
        self.start = QPushButton("Senden")
        self.start.setStyleSheet("QPushButton { background:#b00020; color:white; }")
        self.stopp = QPushButton("Stopp")
        self.start.clicked.connect(lambda: self.starten.emit(self.parameter(), self._datei,
                                                             self.frequenz.value() * 1e6))
        self.stopp.clicked.connect(self.stoppen.emit)
        knoepfe.addWidget(self.start)
        knoepfe.addWidget(self.stopp)
        knoepfe.addStretch(1)
        lay.addLayout(knoepfe)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        lay.addWidget(self.zustand)
        lay.addStretch(1)
        self._datei: Path | None = None
        for w in (self.symbolrate, self.fec):
            w.currentIndexChanged.connect(lambda _: self._kenndaten())
        self._kenndaten()

    def parameter(self) -> DvbsParameter:
        return DvbsParameter(float(self.symbolrate.currentData()), self.fec.currentText())

    def _kenndaten(self) -> None:
        p = self.parameter()
        self.kenndaten.setText(f"Belegte Bandbreite {p.bandbreite / 1e3:.0f} kHz, Nutzrate {p.nutzrate / 1e3:.0f} kbit/s")

    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Video für DATV", str(Path.home()),
                                              "Video (*.mp4 *.mov *.mkv *.ts *.avi)")
        if pfad:
            self._setze_datei(Path(pfad))

    def _setze_datei(self, p: Path | None) -> None:
        self._datei = p
        self.quelle.setText(p.name if p else "Testbild")
