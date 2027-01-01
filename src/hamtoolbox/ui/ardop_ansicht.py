"""Arbeitsplatz „ARDOP“: Verbindung zu einer Gegenstation (ARQ) mit Textaustausch, Rundruf ohne Verbindung (FEC),
Ping, gehörte Stationen und die Schnittstelle für andere Programme (Winlink mit Pat). Die Station meldet aus Fäden;
die Ansicht holt die Meldungen per Signal in den GUI-Faden."""

from __future__ import annotations

import html
import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QVBoxLayout, QWidget)

from hamtoolbox.modi.ardop.modem import BANDBREITEN, FEC_MODI

ZUSTAND = {"DISC": "Not connected", "ISS": "Connected – sending", "IRS": "Connected – receiving",
           "IDLE": "Connected – idle", "IRSTOISS": "Connected – changing over", "FECSEND": "Sending a broadcast",
           "FECRCV": "Receiving a broadcast", "OFFLINE": "Offline"}


class ArdopAnsicht(QWidget):
    ereignis_sig = Signal(str, object)
    freigabe_geaendert = Signal(bool)
    bandbreite_geaendert = Signal(int)
    schnittstelle_geaendert = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.station = None
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Choose a band with mode ARDOP")
        lay.addWidget(self.kopf)
        oben = QHBoxLayout()
        self.freigabe = QCheckBox("Enable TX")
        self.freigabe.setToolTip("Only then the station transmits – including automatic replies to calls and pings")
        self.freigabe.toggled.connect(self.freigabe_geaendert)
        oben.addWidget(self.freigabe)
        oben.addWidget(QLabel("Callsign"))
        self.ziel = QLineEdit()
        self.ziel.setPlaceholderText("DX station")
        self.ziel.setMaximumWidth(140)
        self.ziel.returnPressed.connect(self._verbinden)
        oben.addWidget(self.ziel)
        self.verbinden = QPushButton("Connect")
        self.verbinden.clicked.connect(self._verbinden)
        self.trennen = QPushButton("Disconnect")
        self.trennen.clicked.connect(lambda: self.station and self.station.trennen())
        self.abbrechen = QPushButton("Abort")
        self.abbrechen.setToolTip("Ends the connection at once, without telling the DX station")
        self.abbrechen.clicked.connect(lambda: self.station and self.station.abbrechen())
        self.ping = QPushButton("Ping")
        self.ping.clicked.connect(self._ping)
        for w in (self.verbinden, self.trennen, self.abbrechen, self.ping):
            oben.addWidget(w)
        oben.addWidget(QLabel("Bandwidth"))
        self.bandbreite = QComboBox()
        for b in BANDBREITEN:
            self.bandbreite.addItem(f"{b} Hz", b)
        self.bandbreite.setCurrentIndex(1)
        self.bandbreite.setToolTip("Largest bandwidth for connections; both stations agree on the smaller one")
        self.bandbreite.currentIndexChanged.connect(
            lambda: self.bandbreite_geaendert.emit(self.bandbreite.currentData()))
        oben.addWidget(self.bandbreite)
        oben.addStretch(1)
        lay.addLayout(oben)
        self.zustand = QLabel(ZUSTAND["DISC"])
        self.zustand.setWordWrap(True)
        lay.addWidget(self.zustand)

        mitte = QHBoxLayout()
        lay.addLayout(mitte, 1)
        links = QGroupBox("Heard stations")
        lv = QVBoxLayout(links)
        self.stationen = QTableWidget(0, 4)
        self.stationen.setHorizontalHeaderLabels(["Callsign", "Locator", "Type", "UTC"])
        self.stationen.verticalHeader().hide()
        self.stationen.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.stationen.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.stationen.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.stationen.cellClicked.connect(lambda r, _c: self.ziel.setText(self.stationen.item(r, 0).text()))
        lv.addWidget(self.stationen)
        mitte.addWidget(links, 2)
        rechts = QGroupBox("Text")
        rv = QVBoxLayout(rechts)
        self.verlauf = QTextBrowser()
        self.verlauf.document().setMaximumBlockCount(2000)
        rv.addWidget(self.verlauf, 1)
        zeile = QHBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText("Text, Enter sends")
        self.text.returnPressed.connect(self._senden)
        self.senden = QPushButton("Send")
        self.senden.clicked.connect(self._senden)
        zeile.addWidget(self.text, 1)
        zeile.addWidget(self.senden)
        rv.addLayout(zeile)
        mitte.addWidget(rechts, 4)

        unten = QGridLayout()
        self.rundruf = QCheckBox("Broadcast to all (FEC), mode")
        self.rundruf.setToolTip("Sends the text once without a connection; nobody confirms it")
        self.fec_modus = QComboBox()
        self.fec_modus.addItems(FEC_MODI)
        self.fec_modus.setCurrentText("4FSK.500.100")
        self.wiederholen = QSpinBox()
        self.wiederholen.setRange(0, 5)
        self.wiederholen.setPrefix("repeat ")
        self.wiederholen.setSuffix(" ×")
        self.schnittstelle = QCheckBox("Let other programs on this computer use the modem (Winlink with Pat), port")
        self.schnittstelle.setToolTip("Same interface as ardopcf: commands on this port, data on the next one.\n"
                                      "Reachable from this computer only.")
        self.port = QSpinBox()
        self.port.setRange(1024, 65534)
        self.port.setValue(8515)
        self.schnittstelle.toggled.connect(lambda _an: self.schnittstelle_geaendert.emit())
        self.port.editingFinished.connect(self.schnittstelle_geaendert)
        unten.addWidget(self.rundruf, 0, 0)
        unten.addWidget(self.fec_modus, 0, 1)
        unten.addWidget(self.wiederholen, 0, 2)
        unten.addWidget(self.schnittstelle, 1, 0)
        unten.addWidget(self.port, 1, 1)
        unten.setColumnStretch(3, 1)
        lay.addLayout(unten)
        self.ereignis_sig.connect(self._ereignis)

    def melden(self, art: str, daten: dict) -> None:
        """Rückruf für die Station (beliebiger Faden)."""
        self.ereignis_sig.emit(art, daten)

    def setze_station(self, st) -> None:
        self.station = st
        self.zustand.setText(ZUSTAND["DISC"])

    def _zeigen(self, wer: str, text: str, farbe: str = "") -> None:
        zeit = time.strftime("%H:%M", time.gmtime())
        stil = f" style='color:{farbe}'" if farbe else ""
        self.verlauf.append(f"<span{stil}>{zeit} <b>{html.escape(wer)}</b> {html.escape(text)}</span>")

    def _ereignis(self, art: str, d: dict) -> None:
        if art == "zustand":
            self.zustand.setText(ZUSTAND.get(d["zustand"], d["zustand"]) + self._gegen())
        elif art == "verbunden":
            self._zeigen("***", f"Connected with {d['ruf']}" + (f", {d['bandbreite']} Hz" if d["bandbreite"] else ""),
                         "#4caf50")
            self._gehoert({"ruf": d["ruf"], "art": "ARQ"})
        elif art == "getrennt":
            self._zeigen("***", f"Disconnected{' from ' + d['ruf'] if d['ruf'] else ''}", "#c98a2b")
            self.zustand.setText(ZUSTAND["DISC"])
        elif art == "text":
            self._zeigen(d["ruf"] or d["art"], d["text"])
        elif art == "gehoert":
            self._gehoert(d)
        elif art == "daten_offen":
            z = self.station.modemzustand if self.station else "DISC"
            self.zustand.setText(ZUSTAND.get(z, z) + self._gegen()
                                 + (f", {d['bytes']} bytes waiting" if d["bytes"] else ""))
        elif art == "ping":
            self._zeigen("***", d["text"], "gray")
        elif art == "programm":
            self._zeigen("***", "Another program uses the modem" if d["an"] else "The other program has disconnected",
                         "gray")
        elif art == "fehler":
            self.zustand.setText(d.get("text", ""))

    def _gegen(self) -> str:
        return f" ({self.station.gegenstation})" if self.station and self.station.gegenstation else ""

    def _gehoert(self, d: dict) -> None:
        for r in range(self.stationen.rowCount()):
            if self.stationen.item(r, 0).text() == d["ruf"]:
                break
        else:
            r = self.stationen.rowCount()
            self.stationen.insertRow(r)
        alt = self.stationen.item(r, 1)
        for c, w in enumerate((d["ruf"], d.get("locator") or (alt.text() if alt else ""), d["art"],
                               time.strftime("%H:%M:%S", time.gmtime()))):
            self.stationen.setItem(r, c, QTableWidgetItem(w))

    def _bereit(self) -> bool:
        if not self.station:
            return False
        if not self.freigabe.isChecked():
            self.zustand.setText("“Enable TX” first")
            return False
        return True

    def _verbinden(self) -> None:
        if self._bereit():
            ruf = self.ziel.text().strip().upper()
            if not ruf:
                self.zustand.setText("Enter the callsign of the DX station first")
                return
            self._zeigen("***", f"Calling {ruf} …", "gray")
            self.station.anrufen(ruf)

    def _ping(self) -> None:
        if self._bereit() and self.ziel.text().strip():
            self.station.ping(self.ziel.text().strip())

    def _senden(self) -> None:
        t = self.text.text().strip()
        if not t or not self._bereit():
            return
        if self.station.gegenstation:
            self.station.text(t)
        elif self.rundruf.isChecked():
            self.station.rundruf(t, self.fec_modus.currentText(), self.wiederholen.value())
        else:
            self.zustand.setText("Connect to a station first, or tick “Broadcast to all”")
            return
        self._zeigen(self.station.ruf, t, "#4fa3d1")
        self.text.clear()
