"""Reiter „SSTV“: Empfangsbild mit Live-Aufbau, Galerie der empfangenen Bilder, Senden eines Bildes."""

from __future__ import annotations

import time
from pathlib import Path

from PIL import Image
from PIL.ImageQt import ImageQt
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from hamtoolbox.dienste import pfade
from hamtoolbox.modi.sstv import modi, sender


def sstv_ordner() -> Path:
    p = pfade.aufnahmen_dir() / "sstv"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _pixmap(bild: Image.Image, breite: int) -> QPixmap:
    pm = QPixmap.fromImage(ImageQt(bild.convert("RGB")))
    return pm.scaledToWidth(breite, Qt.TransformationMode.SmoothTransformation)


class SstvAnsicht(QWidget):
    senden = Signal(object, str)      # vorbereitetes PIL-Bild, Modusname
    stopp = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.eigen = ""
        lay = QHBoxLayout(self)
        # Empfang
        rx = QVBoxLayout()
        self.rx_titel = QLabel("Empfang: wartet auf VIS …")
        rx.addWidget(self.rx_titel)
        self.rx_bild = QLabel()
        self.rx_bild.setMinimumSize(320, 256)
        self.rx_bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rx_bild.setStyleSheet("background:#111")
        rx.addWidget(self.rx_bild, 1)
        self.galerie = QListWidget()
        self.galerie.setViewMode(QListWidget.ViewMode.IconMode)
        self.galerie.setIconSize(QPixmap(96, 72).size())
        self.galerie.setMaximumHeight(110)
        self.galerie.itemDoubleClicked.connect(lambda it: self._zeigen(Path(it.data(Qt.ItemDataRole.UserRole))))
        rx.addWidget(self.galerie)
        lay.addLayout(rx, 3)
        # Senden
        tx = QVBoxLayout()
        tx.addWidget(QLabel("Senden"))
        self.modus = QComboBox()
        self.modus.addItems(sender.SENDEMODI)
        self.modus.setCurrentText("Martin M1")
        self.modus.currentTextChanged.connect(lambda _: self._vorschau_neu())
        tx.addWidget(self.modus)
        self.text = QLineEdit("")
        self.text.setPlaceholderText("Text im Bild (z. B. Rapport, Locator)")
        self.text.editingFinished.connect(self._vorschau_neu)
        tx.addWidget(self.text)
        wahl = QPushButton("Bild wählen …")
        wahl.clicked.connect(self._waehlen)
        tx.addWidget(wahl)
        self.tx_bild = QLabel("kein Bild")
        self.tx_bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tx_bild.setMinimumSize(240, 192)
        tx.addWidget(self.tx_bild)
        knoepfe = QHBoxLayout()
        self.senden_knopf = QPushButton("Senden")
        self.senden_knopf.setEnabled(False)
        self.senden_knopf.clicked.connect(self._senden)
        stopp = QPushButton("Stopp")
        stopp.clicked.connect(self.stopp.emit)
        knoepfe.addWidget(self.senden_knopf)
        knoepfe.addWidget(stopp)
        tx.addLayout(knoepfe)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        tx.addWidget(self.zustand)
        tx.addStretch(1)
        lay.addLayout(tx, 2)
        self._quelle: Image.Image | None = None
        self._vorbereitet: Image.Image | None = None
        self._galerie_laden()

    # --- Senden ------------------------------------------------------------------------------
    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Bild für SSTV", str(Path.home()),
                                              "Bilder (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if pfad:
            self.bild_setzen(Image.open(pfad))

    def bild_setzen(self, bild: Image.Image) -> None:
        self._quelle = bild
        self._vorschau_neu()

    def _vorschau_neu(self) -> None:
        if self._quelle is None:
            return
        m = modi.NACH_NAME[self.modus.currentText()]
        self._vorbereitet = sender.bild_vorbereiten(self._quelle, m, self.eigen, self.text.text().strip())
        self.tx_bild.setPixmap(_pixmap(self._vorbereitet, 240))
        self.senden_knopf.setEnabled(bool(self.eigen))
        self.zustand.setText(f"{m.name}: {sender.dauer_s(m.name):.0f} s" if self.eigen
                             else "Rufzeichen in den Einstellungen fehlt")

    def _senden(self) -> None:
        if self._vorbereitet is not None:
            self.senden.emit(self._vorbereitet, self.modus.currentText())

    # --- Empfang -----------------------------------------------------------------------------
    def bild_beginn(self, name: str) -> None:
        self.rx_titel.setText(f"Empfang: {name} – {time.strftime('%H:%M:%S', time.gmtime())} UTC")

    def bild_zeigen(self, bild: Image.Image) -> None:
        self.rx_bild.setPixmap(_pixmap(bild, max(320, min(self.rx_bild.width(), 640))))

    def bild_fertig(self, bild: Image.Image, name: str, vollstaendig: bool) -> Path:
        self.bild_zeigen(bild)
        pfad = sstv_ordner() / f"{time.strftime('%Y%m%d_%H%M%S', time.gmtime())}_{name.replace(' ', '')}.png"
        bild.save(pfad)
        self.rx_titel.setText(f"{name} {'vollständig' if vollstaendig else 'unvollständig'} – gespeichert: {pfad.name}")
        self._galerie_eintrag(pfad, oben=True)
        return pfad

    def _galerie_laden(self) -> None:
        for p in sorted(sstv_ordner().glob("*.png"), reverse=True)[:30]:
            self._galerie_eintrag(p)

    def _galerie_eintrag(self, p: Path, oben: bool = False) -> None:
        try:
            it = QListWidgetItem(_pixmap(Image.open(p), 96), "")
        except OSError:
            return
        it.setData(Qt.ItemDataRole.UserRole, str(p))
        it.setToolTip(p.name)
        if oben:
            self.galerie.insertItem(0, it)
        else:
            self.galerie.addItem(it)

    def _zeigen(self, p: Path) -> None:
        self.bild_zeigen(Image.open(p))
        self.rx_titel.setText(p.name)
