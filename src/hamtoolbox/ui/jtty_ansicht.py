"""Reiter „JTTY“: Empfangstext (Nachrichten werden fortgeschrieben, bis das Ende-Bit kommt),
Sendezeile, Funktionstasten F1–F8 wie in WSJT-X, Gegenstation und Austausch."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from hamtoolbox.dienste import makros as makrodienst
from hamtoolbox.ui.makros import MakroDialog
from hamtoolbox.modi import jtty


class JttyAnsicht(QWidget):
    senden = Signal(str)          # fertiger Text
    stopp = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        hinweis = QLabel("JTTY (WSJT-X 3.2.0-rc1): ohne UTC-Raster; ein Rahmen dauert 1,9 s. Release-Kandidat – "
                         "das Format kann sich noch ändern.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        self.liste = QTableWidget(0, 4)
        self.liste.setHorizontalHeaderLabels(["UTC", "Freq", "", "Text"])
        self.liste.verticalHeader().hide()
        self.liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.liste.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        k = self.liste.horizontalHeader()
        for i in range(3):
            k.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        k.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        schrift = self.liste.font()
        schrift.setFamily("Menlo")
        self.liste.setFont(schrift)
        self.liste.cellDoubleClicked.connect(self._doppelklick)
        lay.addWidget(self.liste, 1)

        felder = QHBoxLayout()
        felder.addWidget(QLabel("Gegenstation"))
        self.gegen = QLineEdit()
        self.gegen.setMaximumWidth(120)
        felder.addWidget(self.gegen)
        felder.addWidget(QLabel("Austausch"))
        self.austausch = QLineEdit("599 001")
        self.austausch.setMaximumWidth(120)
        felder.addWidget(self.austausch)
        felder.addStretch(1)
        lay.addLayout(felder)

        self.makros = makrodienst.lade("jtty")
        fk = QGridLayout()
        self.f_tasten: list[QPushButton] = []
        for i in range(makrodienst.ANZAHL):
            b = QPushButton()
            b.clicked.connect(lambda _=False, i=i: self._vorlage(self.makros[i][1]))
            fk.addWidget(b, i // 4, i % 4)
            self.f_tasten.append(b)
            QShortcut(QKeySequence(f"F{i + 1}"), self, activated=lambda i=i: self._vorlage(self.makros[i][1]))
        bearbeiten = QPushButton("Makros …")
        bearbeiten.clicked.connect(self._makros_bearbeiten)
        fk.addWidget(bearbeiten, 2, 3)
        self._tasten_beschriften()
        lay.addLayout(fk)

        zeile = QHBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText("Text eingeben, Eingabetaste sendet (höchstens 80 Zeichen)")
        self.text.setMaxLength(80)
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
        self._zeilen: dict[int, int] = {}     # Nachrichtenkennung → Tabellenzeile

    def _tasten_beschriften(self) -> None:
        for i, (name, text) in enumerate(self.makros):
            self.f_tasten[i].setText(f"F{i + 1}  {name}")
            self.f_tasten[i].setToolTip(text)

    def _makros_bearbeiten(self) -> None:
        d = MakroDialog("jtty", self.makros, self)
        if d.exec():
            self.makros = d.ergebnis()
            makrodienst.speichere("jtty", self.makros)
            self._tasten_beschriften()

    def _vorlage(self, vorlage: str) -> None:
        text = jtty.vorlage_fuellen(vorlage, self.eigen, self.gegen.text(), self.austausch.text(),
                                    locator=self.locator)
        if "%" in vorlage and (("%H" in vorlage or "%Q" in vorlage) and not self.gegen.text().strip()):
            self.zustand.setText("Gegenstation fehlt")
            return
        self.senden.emit(text)

    def _senden(self) -> None:
        t = self.text.text().strip()
        if t:
            self.senden.emit(t)
            self.text.clear()

    def _doppelklick(self, zeile: int, _spalte: int) -> None:
        text = self.liste.item(zeile, 3).text() if self.liste.item(zeile, 3) else ""
        for wort in text.split():
            w = wort.strip("?")
            if w != self.eigen.upper() and any(c.isdigit() for c in w) and any(c.isalpha() for c in w) \
                    and 3 <= len(w) <= 11 and w not in ("599", "5NN") and not w.isdigit():
                self.gegen.setText(w)
                return

    def meldung(self, m: jtty.JttyMeldung, eigene: bool = False) -> None:
        """Empfangene Nachricht anzeigen bzw. fortschreiben (gleiche Kennung = gleiche Zeile)."""
        utc = time.strftime("%H%M%S", time.gmtime(m.t_utc or time.time()))
        if m.kennung in self._zeilen and not eigene:
            r = self._zeilen[m.kennung]
        else:
            r = self.liste.rowCount()
            self.liste.insertRow(r)
            if not eigene:
                self._zeilen[m.kennung] = r
        for i, wert in enumerate((utc, f"{m.freq_hz:.0f}", "✓" if m.fertig else "…", m.text)):
            item = QTableWidgetItem(wert)
            if eigene:
                item.setForeground(Qt.GlobalColor.red)
            elif self.eigen and self.eigen.upper() in m.text.upper().split():
                item.setBackground(Qt.GlobalColor.darkRed)
            self.liste.setItem(r, i, item)
        self.liste.scrollToBottom()
