"""Arbeitsplatz Hören (nur Empfang): Demodulation USB/LSB/AM/FM, Filterbreite, Lautstärke, Rauschsperre mit
Pegelanzeige und AGC. Abgestimmt wird mit dem Dial oben oder per Klick in den Wasserfall; der Dial bleibt im
Amateurband."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QProgressBar,
                               QSlider, QVBoxLayout, QWidget)

from hamtoolbox.dsp import hoeren


class HoerAnsicht(QWidget):
    filter_geaendert = Signal(str, int)          # Demodulation, Breite in Hz

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Band mit Betriebsart USB, LSB, AM oder FM wählen – nur Empfang")
        lay.addWidget(self.kopf)
        kasten = QGroupBox("Empfang")
        f = QFormLayout(kasten)
        self.art = QComboBox()
        self.art.addItems(hoeren.ARTEN)
        self.art.setEnabled(False)
        self.art.setToolTip("Demodulation aus der Betriebsart des Bandes (oben wählen)")
        f.addRow("Demodulation", self.art)
        self.breite = QComboBox()
        f.addRow("Filterbreite", self.breite)
        self.lautstaerke = QSlider(Qt.Orientation.Horizontal)
        self.lautstaerke.setRange(0, 100)
        self.lautstaerke.setValue(60)
        f.addRow("Lautstärke", self.lautstaerke)
        sperre = QHBoxLayout()
        self.sperre = QSlider(Qt.Orientation.Horizontal)
        self.sperre.setRange(-140, -20)
        self.sperre.setValue(-140)
        self.sperre.setToolTip("Ganz links: Rauschsperre offen")
        sperre.addWidget(self.sperre, 1)
        self.sperre_text = QLabel("offen")
        self.sperre_text.setMinimumWidth(70)
        sperre.addWidget(self.sperre_text)
        f.addRow("Rauschsperre", sperre)
        pegel = QHBoxLayout()
        self.pegel = QProgressBar()
        self.pegel.setRange(-140, -20)
        self.pegel.setTextVisible(False)
        pegel.addWidget(self.pegel, 1)
        self.pegel_text = QLabel("–")
        self.pegel_text.setMinimumWidth(70)
        pegel.addWidget(self.pegel_text)
        f.addRow("Pegel im Filter", pegel)
        self.agc = QCheckBox("AGC (automatische Lautstärke)")
        self.agc.setChecked(True)
        f.addRow("", self.agc)
        lay.addWidget(kasten)
        hinweis = QLabel("Nur Empfang: In dieser Betriebsart sendet HAM Operator Toolbox nicht. Der Dial bleibt so im "
                         "Amateurband, dass auch das Filter nicht darüber hinausragt.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        lay.addStretch(1)
        self.breite.currentIndexChanged.connect(self._breite_gewaehlt)
        self.sperre.valueChanged.connect(self._sperre_anzeigen)
        self.setze_art("USB")

    def setze_art(self, art: str) -> None:
        art = art.upper()
        if art not in hoeren.ARTEN:
            return
        self.art.setCurrentText(art)
        self.breite.blockSignals(True)
        self.breite.clear()
        for b in hoeren.BREITEN[art]:
            self.breite.addItem(f"{b / 1000:.1f} kHz".replace(".", ","), b)
        self.breite.setCurrentIndex(self.breite.findData(hoeren.STANDARD_BREITE[art]))
        self.breite.blockSignals(False)

    @property
    def breite_hz(self) -> int:
        return int(self.breite.currentData() or hoeren.STANDARD_BREITE[self.art.currentText()])

    @property
    def sperre_db(self) -> float | None:
        v = self.sperre.value()
        return None if v <= self.sperre.minimum() else float(v)

    def zeige_pegel(self, db: float) -> None:
        self.pegel.setValue(int(max(self.pegel.minimum(), min(self.pegel.maximum(), db))))
        self.pegel_text.setText(f"{db:.0f} dB")

    def _breite_gewaehlt(self, _i: int) -> None:
        self.filter_geaendert.emit(self.art.currentText(), self.breite_hz)

    def _sperre_anzeigen(self, v: int) -> None:
        self.sperre_text.setText("offen" if v <= self.sperre.minimum() else f"{v} dB")
