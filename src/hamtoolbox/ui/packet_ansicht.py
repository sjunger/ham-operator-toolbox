"""Reiter „Packet“: Monitor der empfangenen AX.25-Rahmen mit APRS-Auswertung, Senden von UI-Rahmen (Text,
APRS-Position aus dem Locator, Status, Nachricht) und eine Positionsbake mit festem Abstand."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from hamtoolbox.modi.packet import aprs, ax25

SPALTEN = ("UTC", "Von", "An", "Pfad", "Inhalt", "APRS")


class PacketAnsicht(QWidget):
    senden = Signal(object)              # list[ax25.Rahmen]
    stopp = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.eigen = ""
        self.locator = ""
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Band mit Betriebsart PACKET wählen (2 m: APRS 144,800 MHz, FM, 1200 Bd)")
        lay.addWidget(self.kopf)
        self.liste = QTableWidget(0, len(SPALTEN))
        self.liste.setHorizontalHeaderLabels(SPALTEN)
        self.liste.verticalHeader().hide()
        self.liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.liste.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        k = self.liste.horizontalHeader()
        k.setMinimumSectionSize(70)          # leer nicht zusammenquetschen
        for i in range(4):
            k.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        k.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        k.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.liste.cellDoubleClicked.connect(self._doppelklick)
        lay.addWidget(self.liste, 1)

        # Zeilen: Beschriftung links, Felder wachsen mit der Breite, Knöpfe in natürlicher Breite rechts
        g = QFormLayout()
        g.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        g.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        def zeile(*teile) -> QHBoxLayout:
            h = QHBoxLayout()
            for t in teile:
                if isinstance(t, tuple):
                    h.addWidget(t[0], t[1])
                else:
                    h.addWidget(t)
            return h

        self.ssid = QSpinBox()
        self.ssid.setRange(0, 15)
        self.ssid.setValue(7)
        self.ssid.setToolTip("SSID des eigenen Rufzeichens (APRS: 7 Handfunk, 9 Mobil, 0/10 fest)")
        self.ziel = QLineEdit(aprs.TOCALL)
        self.ziel.setMaximumWidth(110)
        self.pfad = QLineEdit("WIDE1-1,WIDE2-1")
        g.addRow("SSID", zeile(self.ssid, QLabel("Ziel"), self.ziel, QLabel("Pfad"), (self.pfad, 1)))
        self.kommentar = QLineEdit("HAM Operator Toolbox")
        pos = QPushButton("Position senden")
        pos.setToolTip("APRS-Position (Mitte des Locators, Symbol Haus) mit Kommentar")
        pos.clicked.connect(self._position)
        st = QPushButton("Status senden")
        st.clicked.connect(lambda: self._rahmen(aprs.status(self.kommentar.text())))
        g.addRow("Kommentar", zeile((self.kommentar, 1), pos, st))
        self.an = QLineEdit()
        self.an.setMaximumWidth(110)
        self.an.setPlaceholderText("DL1ABC-9")
        self.nachricht = QLineEdit()
        self.nachricht.setMaxLength(67)
        self.nachricht.setPlaceholderText("Nachricht (höchstens 67 Zeichen), Eingabetaste sendet")
        self.nachricht.returnPressed.connect(self._nachricht)
        nb = QPushButton("Nachricht senden")
        nb.clicked.connect(self._nachricht)
        g.addRow("Nachricht an", zeile(self.an, (self.nachricht, 1), nb))
        self.text = QLineEdit()
        self.text.setPlaceholderText("Freier Text als UI-Rahmen, Eingabetaste sendet")
        self.text.returnPressed.connect(self._text)
        tb = QPushButton("Senden")
        tb.clicked.connect(self._text)
        g.addRow("Text (UI)", zeile((self.text, 1), tb))
        lay.addLayout(g)

        unten = QHBoxLayout()
        self.bake = QCheckBox("Positionsbake alle")
        self.bake.toggled.connect(self._bake_umschalten)
        unten.addWidget(self.bake)
        self.bake_min = QSpinBox()
        self.bake_min.setRange(10, 120)
        self.bake_min.setValue(30)
        self.bake_min.setSuffix(" min")
        self.bake_min.setToolTip("APRS-Gepflogenheit: fest nicht öfter als alle 10–30 Minuten")
        unten.addWidget(self.bake_min)
        halt = QPushButton("Stopp")
        halt.clicked.connect(self.stopp)
        unten.addWidget(halt)
        leeren = QPushButton("Leeren")
        leeren.clicked.connect(lambda: self.liste.setRowCount(0))
        unten.addWidget(leeren)
        unten.addStretch(1)
        lay.addLayout(unten)
        self.zustand = QLabel("")
        lay.addWidget(self.zustand)
        self._bake_timer = QTimer(self)
        self._bake_timer.timeout.connect(self._position)
        self._nummer = 0

    # --- Senden ---------------------------------------------------------------------------------
    def quelle(self) -> str:
        n = self.ssid.value()
        return self.eigen.upper() + (f"-{n}" if n else "")

    def _rahmen(self, info: str) -> None:
        if not self.eigen:
            self.zustand.setText("Ohne Rufzeichen wird nicht gesendet (Einstellungen → Station)")
            return
        try:
            r = ax25.ui_rahmen(self.quelle(), self.ziel.text().strip() or aprs.TOCALL, self.pfad.text(), info)
        except ValueError as exc:
            self.zustand.setText(str(exc))
            return
        self.senden.emit([r])

    def _position(self) -> None:
        try:
            lat, lon = aprs.locator_mitte(self.locator)
        except (ValueError, IndexError):
            self.zustand.setText("Locator fehlt (Einstellungen → Station)")
            return
        self._rahmen(aprs.position(lat, lon, self.kommentar.text()))

    def _nachricht(self) -> None:
        an, text = self.an.text().strip().upper(), self.nachricht.text().strip()
        if not an or not text:
            self.zustand.setText("Empfänger und Text angeben")
            return
        self._nummer = self._nummer % 99 + 1
        self._rahmen(aprs.nachricht(an, text, str(self._nummer)))
        self.nachricht.clear()

    def _text(self) -> None:
        t = self.text.text().strip()
        if t:
            self._rahmen(t)
            self.text.clear()

    def _bake_umschalten(self, an: bool) -> None:
        if an:
            self._position()
            self._bake_timer.start(self.bake_min.value() * 60_000)
        else:
            self._bake_timer.stop()

    def bake_stoppen(self) -> None:
        self.bake.setChecked(False)

    # --- Empfang --------------------------------------------------------------------------------
    def rahmen(self, r: ax25.Rahmen, eigene: bool = False) -> aprs.Aprs:
        a = aprs.auswerten(r.info)
        z = self.liste.rowCount()
        self.liste.insertRow(z)
        info = r.info.decode("latin-1").replace("\r", "⏎").replace("\n", "⏎")
        werte = (time.strftime("%H:%M:%S", time.gmtime()), str(r.quelle), str(r.ziel),
                 ",".join(str(p) for p in r.pfad), info, a.kurz())
        an_mich = bool(self.eigen) and a.art in ("Nachricht", "Bestätigung") and \
            a.an.split("-")[0] == self.eigen.upper()
        for i, w in enumerate(werte):
            item = QTableWidgetItem(w)
            if i == 0:
                item.setData(Qt.ItemDataRole.UserRole, r)
            if eigene:
                item.setForeground(QColor("#d32f2f"))
            elif an_mich:
                item.setBackground(QColor("#8b1c1c"))
            self.liste.setItem(z, i, item)
        while self.liste.rowCount() > 2000:
            self.liste.removeRow(0)
        self.liste.scrollToBottom()
        return a

    def _doppelklick(self, zeile: int, _spalte: int) -> None:
        item = self.liste.item(zeile, 1)
        if item:
            self.an.setText(item.text().rstrip("*"))
            self.nachricht.setFocus()
