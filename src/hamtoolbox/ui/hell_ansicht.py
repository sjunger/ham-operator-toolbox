"""Reiter „HELL“: laufendes Empfangsbild (jede Spalte doppelt übereinander), Sendezeile, Makros, Stopp.

Hell wird mit dem Auge gelesen: Jede empfangene Spalte (14 Elemente) wird zweimal übereinander gezeichnet,
damit ein Zeichen auch dann ganz zu sehen ist, wenn die Spaltenlage des Empfängers nicht zur Gegenstation
passt. Läuft die Schrift schräg, weicht der Takt der Gegenstation ab."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from hamtoolbox.dienste import makros as makrodienst
from hamtoolbox.modi.hell import ELEMENTE_JE_SPALTE
from hamtoolbox.ui.makros import CqSchleife, MakroDialog

ZEILEN = 2                  # Bildzeilen (jede zeigt die Spalten doppelt)
BREITE = 900                # sichtbare Spalten je Zeile
SKALA = 3                   # Bildpunkte je Element (senkrecht)



class HellAnsicht(QWidget):
    senden = Signal(str)
    stopp = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Band mit Betriebsart HELL wählen")
        lay.addWidget(self.kopf)
        self.bild = QLabel()
        self.bild.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.bild.setStyleSheet("background: white")
        # Das Bild ist breiter als der Bildschirm: in einem Rollbereich, sonst bestimmt es die Fensterbreite
        self.bild_rollen = QScrollArea()
        self.bild_rollen.setWidget(self.bild)
        self.bild_rollen.setWidgetResizable(True)
        lay.addWidget(self.bild_rollen, 1)
        hoehe = 2 * ELEMENTE_JE_SPALTE * SKALA
        self._puffer = np.full((ZEILEN * (hoehe + 6), BREITE), 255, np.uint8)
        self._x = 0
        self._zeile = 0

        felder = QHBoxLayout()
        felder.addWidget(QLabel("Gegenstation"))
        self.gegen = QLineEdit()
        self.gegen.setMaximumWidth(120)
        felder.addWidget(self.gegen)
        felder.addWidget(QLabel("Rapport"))
        self.rapport = QLineEdit("599")
        self.rapport.setMaximumWidth(60)
        felder.addWidget(self.rapport)
        leeren = QPushButton("Leeren")
        leeren.clicked.connect(self.leeren)
        felder.addWidget(leeren)
        felder.addStretch(1)
        lay.addLayout(felder)
        self.makros = makrodienst.lade("hell")
        fk = QGridLayout()
        self.f_tasten: list[QPushButton] = []
        for i in range(makrodienst.ANZAHL):
            b = QPushButton()
            b.clicked.connect(lambda _=False, i=i: self._makro(self.makros[i][1]))
            fk.addWidget(b, i // 4, i % 4)
            self.f_tasten.append(b)
            QShortcut(QKeySequence(f"F{i + 1}"), self, activated=lambda i=i: self._makro(self.makros[i][1]))
        self._tasten_beschriften()
        lay.addLayout(fk)
        schleife = QHBoxLayout()
        # Hell wird mit dem Auge gelesen: keine automatische Erkennung einer Antwort
        self.schleife = CqSchleife(lambda: self.makro_fuellen(self.makros[0][1]), erkennung=False)
        schleife.addWidget(self.schleife, 1)
        bearbeiten = QPushButton("Makros …")
        bearbeiten.clicked.connect(self._makros_bearbeiten)
        schleife.addWidget(bearbeiten)
        lay.addLayout(schleife)

        zeile = QHBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText("Text eingeben, Eingabetaste sendet (Großbuchstaben, Ziffern, . , / ? - = + ' ( ) : !)")
        self.text.returnPressed.connect(self._senden)
        zeile.addWidget(self.text, 1)
        knopf = QPushButton("Senden")
        knopf.clicked.connect(self._senden)
        zeile.addWidget(knopf)
        halt = QPushButton("Stopp")
        halt.clicked.connect(self.stopp)
        zeile.addWidget(halt)
        lay.addLayout(zeile)
        self.zustand = QLabel("")
        lay.addWidget(self.zustand)
        self.eigen = ""
        self.locator = ""
        self._zeigen()

    def _tasten_beschriften(self) -> None:
        for i, (name, text) in enumerate(self.makros):
            self.f_tasten[i].setText(f"F{i + 1}  {name}")
            self.f_tasten[i].setToolTip(text)

    def _makros_bearbeiten(self) -> None:
        d = MakroDialog("hell", self.makros, self)
        if d.exec():
            self.makros = d.ergebnis()
            makrodienst.speichere("hell", self.makros)
            self._tasten_beschriften()

    def makro_fuellen(self, vorlage: str) -> str:
        return (vorlage.replace("%M", self.eigen.upper()).replace("%H", self.gegen.text().strip().upper())
                .replace("%R", self.rapport.text().strip()).replace("%G", self.locator.upper()))

    def _makro(self, vorlage: str) -> None:
        if "%H" in vorlage and not self.gegen.text().strip():
            self.zustand.setText("Gegenstation fehlt")
            return
        self.senden.emit(self.makro_fuellen(vorlage))

    def _senden(self) -> None:
        t = self.text.text().strip()
        if t:
            self.senden.emit(t)
            self.text.clear()

    def leeren(self) -> None:
        self._puffer[:] = 255
        self._x = 0
        self._zeile = 0
        self._zeigen()

    def spalte(self, werte: np.ndarray, zeigen: bool = True) -> None:
        """Eine empfangene Spalte (14 Werte 0 … 1, unten → oben) anhängen."""
        hoehe = 2 * ELEMENTE_JE_SPALTE * SKALA
        if self._x >= BREITE:
            self._x = 0
            self._zeile = (self._zeile + 1) % ZEILEN
            y0 = self._zeile * (hoehe + 6)
            self._puffer[y0:y0 + hoehe + 6] = 255
        grau = (255 * (1 - np.clip(werte, 0, 1))).astype(np.uint8)[::-1]      # oben zuerst, dunkel = Signal
        senkrecht = np.repeat(np.concatenate([grau, grau]), SKALA)
        y0 = self._zeile * (hoehe + 6)
        self._puffer[y0:y0 + hoehe, self._x] = senkrecht
        self._x += 1
        if zeigen:
            self._zeigen()

    def _zeigen(self) -> None:
        h, w = self._puffer.shape
        bild = QImage(self._puffer.data, w, h, w, QImage.Format.Format_Grayscale8).copy()
        self.bild.setPixmap(QPixmap.fromImage(bild).scaled(2 * w, h))
        self.bild_rollen.ensureVisible(2 * self._x, self._zeile * (2 * ELEMENTE_JE_SPALTE * SKALA + 6), 40, 40)
