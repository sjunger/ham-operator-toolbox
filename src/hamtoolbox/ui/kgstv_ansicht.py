"""Reiter „KG-STV“: Empfangsbild Kachel für Kachel, Rufzeichen und Kurznachrichten; Senden von Bild oder Text
(MSK oder 4-FSK, mit oder ohne Faltungscode, Bildqualität über die Skala des Originals)."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from PIL.ImageQt import ImageQt
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from hamtoolbox.dienste import pfade
from hamtoolbox.modi.kgstv import kachel


def kgstv_ordner() -> Path:
    p = pfade.aufnahmen_dir() / "kgstv"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _pixmap(bild: Image.Image, breite: int) -> QPixmap:
    return QPixmap.fromImage(ImageQt(bild.convert("RGB"))).scaledToWidth(
        breite, Qt.TransformationMode.SmoothTransformation)


def bild_mit_kennung(quelle: Image.Image, rufzeichen: str, text: str = "") -> np.ndarray:
    """Auf 320 × 240 bringen, Rufzeichen und Text einblenden (wie beim SSTV-Senden)."""
    from hamtoolbox.modi.sstv.sender import _schrift
    bild = Image.fromarray(kachel.bild_vorbereiten(quelle))
    z = ImageDraw.Draw(bild)
    if rufzeichen:
        z.text((6, 4), rufzeichen.upper(), font=_schrift(30), fill="white", stroke_width=3, stroke_fill="black")
    if text:
        f = _schrift(17)
        h = z.textbbox((0, 0), text, font=f, stroke_width=2)[3]
        z.text((6, kachel.HOEHE - h - 6), text, font=f, fill="yellow", stroke_width=2, stroke_fill="black")
    return np.asarray(bild)


class KgstvAnsicht(QWidget):
    bild_senden = Signal(object, int, bool, bool)     # 320×240-Bild, sc, 4-FSK, Faltungscode
    text_senden = Signal(str, bool, bool)             # Text, 4-FSK, Faltungscode
    stopp = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.eigen = ""
        self._quelle: Image.Image | None = None
        self._tx: np.ndarray | None = None
        lay = QHBoxLayout(self)
        rx = QVBoxLayout()
        self.rx_titel = QLabel("Receive: waiting for signal …")
        rx.addWidget(self.rx_titel)
        self.rx_bild = QLabel()
        self.rx_bild.setMinimumSize(320, 240)
        self.rx_bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rx_bild.setStyleSheet("background:#111")
        rx.addWidget(self.rx_bild, 1)
        self.texte = QPlainTextEdit()
        self.texte.setReadOnly(True)
        self.texte.setMaximumHeight(90)
        self.texte.setPlaceholderText("Short messages")
        rx.addWidget(self.texte)
        lay.addLayout(rx, 3)

        tx = QVBoxLayout()
        tx.addWidget(QLabel("Transmit"))
        zeile = QHBoxLayout()
        self.modulation = QComboBox()
        self.modulation.addItems(["MSK", "4-FSK"])
        self.modulation.setToolTip("4-FSK transmits twice as fast but needs about 6 dB more signal")
        zeile.addWidget(self.modulation)
        self.faltung = QCheckBox("CONV")
        self.faltung.setToolTip("Convolutional code (K = 7): double duration, about 5 dB more robust")
        zeile.addWidget(self.faltung)
        self.skala = QComboBox()
        for i, s in enumerate(kachel.SKALEN):
            self.skala.addItem(f"Scale {s:g}", i)
        self.skala.setCurrentIndex(10)
        self.skala.setToolTip("Image quality as in the original: smaller scale = finer, but longer")
        zeile.addWidget(self.skala)
        tx.addLayout(zeile)
        self.text = QLineEdit("")
        self.text.setPlaceholderText("Text in the image or short message")
        self.text.editingFinished.connect(self._vorschau_neu)
        tx.addWidget(self.text)
        wahl = QPushButton("Choose image …")
        wahl.clicked.connect(self._waehlen)
        tx.addWidget(wahl)
        self.tx_bild = QLabel("no picture")
        self.tx_bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tx_bild.setMinimumSize(240, 180)
        tx.addWidget(self.tx_bild)
        knoepfe = QHBoxLayout()
        self.senden_knopf = QPushButton("Send image")
        self.senden_knopf.setEnabled(False)
        self.senden_knopf.clicked.connect(self._senden)
        knoepfe.addWidget(self.senden_knopf)
        txt = QPushButton("Send text")
        txt.clicked.connect(lambda: self.text.text().strip() and self.text_senden.emit(
            self.text.text().strip(), self.modulation.currentIndex() == 1, self.faltung.isChecked()))
        knoepfe.addWidget(txt)
        stopp = QPushButton("Stop")
        stopp.clicked.connect(self.stopp.emit)
        knoepfe.addWidget(stopp)
        tx.addLayout(knoepfe)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        tx.addWidget(self.zustand)
        tx.addStretch(1)
        lay.addLayout(tx, 2)

    # --- Senden ---------------------------------------------------------------------------------
    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Choose image", str(Path.home()),
                                              "Images (*.png *.jpg *.jpeg *.bmp *.gif)")
        if pfad:
            self.setze_quelle(Image.open(pfad))

    def setze_quelle(self, bild: Image.Image) -> None:
        self._quelle = bild
        self._vorschau_neu()

    def _vorschau_neu(self) -> None:
        if self._quelle is None:
            return
        self._tx = bild_mit_kennung(self._quelle, self.eigen, self.text.text().strip())
        self.tx_bild.setPixmap(_pixmap(Image.fromarray(self._tx), 240))
        self.senden_knopf.setEnabled(True)

    def _senden(self) -> None:
        if self._tx is not None:
            self._vorschau_neu()
            self.bild_senden.emit(self._tx, int(self.skala.currentData()), self.modulation.currentIndex() == 1,
                                  self.faltung.isChecked())

    # --- Empfang --------------------------------------------------------------------------------
    def kachel(self, b) -> None:
        self.rx_titel.setText(f"Receive: {b.rufzeichen or '?'} – {b.kacheln}/300 tiles, {b.modulation}, "
                              f"scale {kachel.SKALEN[b.sc]:g}" + (f", {b.fehlerhaft} with errors" if b.fehlerhaft else ""))
        self.rx_bild.setPixmap(_pixmap(Image.fromarray(b.bild), max(320, self.rx_bild.width() - 8)))

    def nachricht(self, text: str) -> None:
        self.texte.appendPlainText(f"{time.strftime('%H:%M:%S', time.gmtime())}  {text}")

    def fertig(self, b) -> Path:
        name = time.strftime("%Y%m%d_%H%M%S", time.gmtime()) + f"_{(b.rufzeichen or 'unknown').replace('/', '-')}.png"
        pfad = kgstv_ordner() / name
        Image.fromarray(b.bild).save(pfad)
        self.rx_titel.setText(self.rx_titel.text() + f" – saved: {pfad.name}")
        return pfad
