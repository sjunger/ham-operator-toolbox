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
from hamtoolbox.ui.kopfleiste import LeistungsMarke

#: übliche Frequenzen (Bildträger bzw. Mitte, MHz) je Art
VORGABEN = {AM: (434.25, "70 cm: video carrier 434.250 MHz (sound 439.750 MHz)"),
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
        hinweis = QLabel("AM-ATV: PAL B/G in color, negative modulation with vestigial sideband, FM sound 5.5 MHz. "
                         "FM-ATV: PAL CVBS with pre-emphasis CCIR 405 and sound subcarrier 6.5 MHz. Sound: from the "
                         "video file, with test pattern and still image a 1 kHz tone. The callsign is in the picture. "
                         "Transmission only where class, regulations and band plan allow it, or in lab mode via cable.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.art = QComboBox()
        self.art.addItems([AM, FM])
        self.art.currentTextChanged.connect(self._art_gewechselt)
        f.addRow("Type", self.art)
        self.frequenz = QDoubleSpinBox()
        self.frequenz.setDecimals(3)
        self.frequenz.setRange(1.0, 6000.0)
        self.frequenz.setSuffix(" MHz")
        fz = QHBoxLayout()
        fz.addWidget(self.frequenz)
        self.leistung = LeistungsMarke()
        fz.addWidget(self.leistung)
        fz.addStretch(1)
        f.addRow("Carrier", fz)
        self.frequenz_info = QLabel("")
        self.frequenz_info.setStyleSheet("color: gray")
        f.addRow("", self.frequenz_info)
        self.ton = QCheckBox("Sound carrier (sound of the video file, otherwise 1 kHz tone)")
        self.ton.setChecked(True)
        f.addRow("", self.ton)
        self.preemphase = QCheckBox("Pre-emphasis CCIR 405 (FM-ATV)")
        self.preemphase.setChecked(True)
        self.preemphase.setToolTip("Video pre-emphasis per CCIR recommendation 405-1 (625 lines); the receiver applies the "
                                   "matching de-emphasis. Switch off for receivers without de-emphasis.")
        f.addRow("", self.preemphase)
        zeile = QHBoxLayout()
        self.quelle_text = QLabel("Test pattern")
        zeile.addWidget(self.quelle_text, 1)
        wahl = QPushButton("Image/video …")
        wahl.clicked.connect(self._waehlen)
        zeile.addWidget(wahl)
        testbild = QPushButton("Test pattern")
        testbild.clicked.connect(lambda: self._setze_datei(None))
        zeile.addWidget(testbild)
        f.addRow("Source", zeile)
        lay.addLayout(f)
        knoepfe = QHBoxLayout()
        self.senden = QPushButton("Transmit")
        self.senden.clicked.connect(lambda: self.starten.emit(self.parameter(), self._datei,
                                                              self.frequenz.value() * 1e6))
        knoepfe.addWidget(self.senden)
        stopp = QPushButton("Stop")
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
        self.rx_start = QPushButton("Receive")
        self.rx_start.clicked.connect(lambda: self.empfangen.emit(self.parameter(), self.frequenz.value() * 1e6))
        knoepfe.addWidget(self.rx_start)
        rx_stopp = QPushButton("Stop RX")
        rx_stopp.clicked.connect(self.empfang_stoppen.emit)
        knoepfe.addWidget(rx_stopp)
        self.rx_farbe = QCheckBox("Color")
        self.rx_farbe.setChecked(True)
        self.rx_farbe.setToolTip("PAL color decoding (without a detectable burst the picture stays black and white)")
        knoepfe.addWidget(self.rx_farbe)
        self.rx_ton = QCheckBox("Sound")
        self.rx_ton.setChecked(True)
        self.rx_ton.setToolTip("Play sound carrier (AM-ATV 5.5 MHz) or sound subcarrier (FM-ATV 6.5 MHz)")
        knoepfe.addWidget(self.rx_ton)
        self.lautstaerke = QSlider(Qt.Orientation.Horizontal)
        self.lautstaerke.setRange(0, 100)
        self.lautstaerke.setValue(60)
        self.lautstaerke.setMaximumWidth(120)
        self.lautstaerke.setToolTip("Volume")
        knoepfe.addWidget(self.lautstaerke)
        rx.addLayout(knoepfe)
        self.rx_bild = QLabel("no picture")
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
        pfad, _ = QFileDialog.getOpenFileName(self, "Choose image or video", str(Path.home()),
                                              "Images and videos (*.png *.jpg *.jpeg *.bmp *.gif *.mp4 *.mov *.mkv "
                                              "*.avi *.ts);;All files (*)")
        if pfad:
            self._setze_datei(Path(pfad))

    def _setze_datei(self, p: Path | None) -> None:
        self._datei = p
        self.quelle_text.setText(p.name if p else "Test pattern")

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

    def empfang_beendet(self, text: str = "Receive stopped") -> None:
        self.rx_start.setEnabled(True)
        self.rx_werte.setText(text)
