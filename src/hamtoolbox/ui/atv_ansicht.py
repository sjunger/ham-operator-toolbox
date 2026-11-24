"""Reiter „ATV“: analoges Fernsehen senden und empfangen – AM-ATV (PAL B/G, Restseitenband, 70 cm/23 cm) und
FM-ATV (13 cm/23 cm). Quelle: Testbild, Standbild oder Video mit eingeblendetem Rufzeichen; Empfang in Farbe
(PAL) mit Ton über das Empfangsgerät der Kopfleiste."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QSlider,
                               QPushButton, QVBoxLayout, QWidget)

from hamtoolbox.modi.atv.modulation import AM, FM, AtvParameter

#: übliche Frequenzen (Bildträger bzw. Mitte, MHz) je Art
VORGABEN = {AM: (434.25, "70 cm: Bildträger 434,250 MHz (Ton 439,750 MHz)"),
            FM: (2340.0, "13 cm: 2322–2355 / 2370–2392 MHz; 23 cm: 1272–1291 MHz")}


class AtvAnsicht(QWidget):
    starten = Signal(object, object, float)     # AtvParameter, Bild-/Videodatei oder None, Träger (Hz)
    stoppen = Signal()
    empfangen = Signal(object, float)           # AtvParameter, Träger (Hz)
    empfang_stoppen = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        aussen = QHBoxLayout(self)
        lay = QVBoxLayout()
        aussen.addLayout(lay, 2)
        hinweis = QLabel("AM-ATV: PAL B/G in Farbe, Negativmodulation mit Restseitenband, FM-Ton 5,5 MHz. "
                         "FM-ATV: PAL-FBAS mit Preemphase CCIR 405 und Ton-Unterträger 6,5 MHz. Ton: aus der "
                         "Videodatei, bei Testbild und Standbild ein 1-kHz-Ton. Das Rufzeichen steht im Bild. "
                         "Gesendet wird nur, wo Klasse, AFuV und Bandplan es zulassen, oder im Labor-Modus über Kabel.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.art = QComboBox()
        self.art.addItems([AM, FM])
        self.art.currentTextChanged.connect(self._art_gewechselt)
        f.addRow("Art", self.art)
        self.frequenz = QDoubleSpinBox()
        self.frequenz.setDecimals(3)
        self.frequenz.setRange(1.0, 6000.0)
        self.frequenz.setSuffix(" MHz")
        f.addRow("Träger", self.frequenz)
        self.frequenz_info = QLabel("")
        self.frequenz_info.setStyleSheet("color: gray")
        f.addRow("", self.frequenz_info)
        self.ton = QCheckBox("Tonträger (Ton der Videodatei, sonst 1-kHz-Ton)")
        self.ton.setChecked(True)
        f.addRow("", self.ton)
        self.preemphase = QCheckBox("Preemphase CCIR 405 (FM-ATV)")
        self.preemphase.setChecked(True)
        self.preemphase.setToolTip("Video-Preemphase nach CCIR-Empfehlung 405-1 (625 Zeilen); der Empfang macht die "
                                   "passende Deemphase. Ausschalten für Empfänger ohne Deemphase.")
        f.addRow("", self.preemphase)
        zeile = QHBoxLayout()
        self.quelle_text = QLabel("Testbild")
        zeile.addWidget(self.quelle_text, 1)
        wahl = QPushButton("Bild/Video …")
        wahl.clicked.connect(self._waehlen)
        zeile.addWidget(wahl)
        testbild = QPushButton("Testbild")
        testbild.clicked.connect(lambda: self._setze_datei(None))
        zeile.addWidget(testbild)
        f.addRow("Quelle", zeile)
        lay.addLayout(f)
        knoepfe = QHBoxLayout()
        self.senden = QPushButton("Senden")
        self.senden.clicked.connect(lambda: self.starten.emit(self.parameter(), self._datei,
                                                              self.frequenz.value() * 1e6))
        knoepfe.addWidget(self.senden)
        stopp = QPushButton("Stopp")
        stopp.clicked.connect(self.stoppen.emit)
        knoepfe.addWidget(stopp)
        lay.addLayout(knoepfe)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        lay.addWidget(self.zustand)
        lay.addStretch(1)
        self._datei: Path | None = None
        self._art_gewechselt(AM)

        rx = QVBoxLayout()
        aussen.addLayout(rx, 3)
        knoepfe = QHBoxLayout()
        self.rx_start = QPushButton("Empfangen")
        self.rx_start.clicked.connect(lambda: self.empfangen.emit(self.parameter(), self.frequenz.value() * 1e6))
        knoepfe.addWidget(self.rx_start)
        rx_stopp = QPushButton("Empfang stoppen")
        rx_stopp.clicked.connect(self.empfang_stoppen.emit)
        knoepfe.addWidget(rx_stopp)
        self.rx_farbe = QCheckBox("Farbe")
        self.rx_farbe.setChecked(True)
        self.rx_farbe.setToolTip("PAL-Farbdekodierung (ohne erkennbaren Burst bleibt das Bild schwarzweiß)")
        knoepfe.addWidget(self.rx_farbe)
        self.rx_ton = QCheckBox("Ton")
        self.rx_ton.setChecked(True)
        self.rx_ton.setToolTip("Tonträger (AM-ATV 5,5 MHz) bzw. Ton-Unterträger (FM-ATV 6,5 MHz) wiedergeben")
        knoepfe.addWidget(self.rx_ton)
        self.lautstaerke = QSlider(Qt.Orientation.Horizontal)
        self.lautstaerke.setRange(0, 100)
        self.lautstaerke.setValue(60)
        self.lautstaerke.setMaximumWidth(120)
        self.lautstaerke.setToolTip("Lautstärke")
        knoepfe.addWidget(self.lautstaerke)
        rx.addLayout(knoepfe)
        self.rx_bild = QLabel("kein Bild")
        self.rx_bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rx_bild.setMinimumSize(384, 288)
        self.rx_bild.setStyleSheet("background:#111; color:#888")
        rx.addWidget(self.rx_bild, 1)
        self.rx_werte = QLabel("")
        self.rx_werte.setWordWrap(True)
        rx.addWidget(self.rx_werte)

    def _art_gewechselt(self, art: str) -> None:
        mhz, text = VORGABEN[art]
        self.frequenz.setValue(mhz)
        self.frequenz_info.setText(text)

    def parameter(self) -> AtvParameter:
        return AtvParameter(self.art.currentText(), self.ton.isChecked(), self.preemphase.isChecked())

    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Bild oder Video wählen", str(Path.home()),
                                              "Bilder und Videos (*.png *.jpg *.jpeg *.bmp *.gif *.mp4 *.mov *.mkv "
                                              "*.avi *.ts);;Alle Dateien (*)")
        if pfad:
            self._setze_datei(Path(pfad))

    def _setze_datei(self, p: Path | None) -> None:
        self._datei = p
        self.quelle_text.setText(p.name if p else "Testbild")

    def zeige_bild(self, bild: np.ndarray) -> None:
        """Bild 576 × Breite (× 3 für RGB); Anzeige im Seitenverhältnis 4:3."""
        bild = np.ascontiguousarray(bild)
        h, w = bild.shape[:2]
        if bild.ndim == 3:
            q = QImage(bild.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        else:
            q = QImage(bild.data, w, h, w, QImage.Format.Format_Grayscale8).copy()
        ziel = self.rx_bild.size()
        breite = min(ziel.width(), int(ziel.height() * 4 / 3))
        self.rx_bild.setPixmap(QPixmap.fromImage(q).scaled(breite, int(breite * 3 / 4),
                                                           Qt.AspectRatioMode.IgnoreAspectRatio,
                                                           Qt.TransformationMode.SmoothTransformation))

    def empfang_beendet(self, text: str = "Empfang gestoppt") -> None:
        self.rx_start.setEnabled(True)
        self.rx_werte.setText(text)
