"""Arbeitsplatz M17: Empfang (Rufzeichen der Gegenstation, Ziel, Zustand, Lautstärke, gehörte Stationen) und
Senden (Ziel, Quelle Mikrofon oder Audiodatei, Sprechtaste)."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QSlider, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)


class M17Ansicht(QWidget):
    ptt = Signal(bool)                       # Sprechtaste gedrückt/losgelassen

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Choose a band with mode M17 (2 m 145.375 MHz or 70 cm 433.450 MHz, FM)")
        lay.addWidget(self.kopf)
        spalten = QHBoxLayout()
        lay.addLayout(spalten, 1)

        empfang = QGroupBox("Receive")
        ev = QVBoxLayout(empfang)
        f = QFormLayout()
        self.stand = QLabel("○ no signal")
        f.addRow("Status", self.stand)
        self.gegen = QLabel("–")
        schrift = self.gegen.font()
        schrift.setPointSize(schrift.pointSize() + 6)
        schrift.setBold(True)
        self.gegen.setFont(schrift)
        f.addRow("Station", self.gegen)
        self.lautstaerke = QSlider(Qt.Orientation.Horizontal)
        self.lautstaerke.setRange(0, 100)
        self.lautstaerke.setValue(70)
        f.addRow("Volume", self.lautstaerke)
        ev.addLayout(f)
        self.liste = QTableWidget(0, 4)
        self.liste.setHorizontalHeaderLabels(["UTC", "From", "To", "Duration"])
        self.liste.verticalHeader().hide()
        self.liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.liste.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        ev.addWidget(self.liste, 1)
        spalten.addWidget(empfang, 1)

        senden = QGroupBox("Transmit")
        sv = QVBoxLayout(senden)
        g = QFormLayout()
        self.ziel = QLineEdit("@ALL")
        self.ziel.setToolTip("Destination: @ALL (to all), a callsign or e.g. a reflector module")
        g.addRow("Destination", self.ziel)
        quelle = QHBoxLayout()
        self.quelle = QComboBox()
        self.quelle.addItems(["Microphone", "Audio file"])
        quelle.addWidget(self.quelle)
        knopf = QPushButton("File …")
        knopf.clicked.connect(self._waehlen)
        quelle.addWidget(knopf)
        self.datei_text = QLabel("")
        quelle.addWidget(self.datei_text, 1)
        g.addRow("Source", quelle)
        sv.addLayout(g)
        z = QHBoxLayout()
        self.senden = QPushButton("Transmit (PTT)")
        self.senden.setCheckable(True)
        self.senden.setMinimumHeight(36)
        self.senden.setToolTip("Press once: transmit; again: end frame and receive. At most 10 minutes.")
        self.senden.toggled.connect(self.ptt)
        z.addWidget(self.senden)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        z.addWidget(self.zustand, 1)
        sv.addLayout(z)
        sv.addStretch(1)
        spalten.addWidget(senden, 1)
        self.datei: Path | None = None
        self._laufend: tuple[str, float] | None = None

    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Choose audio file", str(Path.home()),
                                              "Audio (*.wav *.mp3 *.m4a *.aiff *.flac *.ogg);;All files (*)")
        if pfad:
            self.datei = Path(pfad)
            self.datei_text.setText(self.datei.name)
            self.quelle.setCurrentIndex(1)

    def ptt_loesen(self) -> None:
        self.senden.blockSignals(True)
        self.senden.setChecked(False)
        self.senden.blockSignals(False)

    def zeige_stand(self, st) -> None:
        """Stand des Empfängers (m17.M17Stand)."""
        if st.sync:
            self.stand.setText(f"● receiving, frames {st.rahmen}, error metric {st.fehler:.2f}")
            self.gegen.setText(f"{st.quelle or '?'} → {st.ziel or '?'}")
            if st.quelle and (self._laufend is None or self._laufend[0] != st.quelle):
                self._laufend = (st.quelle, time.time())
                z = self.liste.rowCount()
                self.liste.insertRow(z)
                for i, w in enumerate((time.strftime("%H:%M:%S", time.gmtime()), st.quelle, st.ziel, "")):
                    self.liste.setItem(z, i, QTableWidgetItem(w))
                self.liste.scrollToBottom()
        else:
            self.stand.setText("○ no signal" + (" (end received)" if st.ende else ""))
            if self._laufend is not None and self.liste.rowCount():
                self.liste.setItem(self.liste.rowCount() - 1, 3,
                                   QTableWidgetItem(f"{time.time() - self._laufend[1]:.0f} s"))
                self._laufend = None
