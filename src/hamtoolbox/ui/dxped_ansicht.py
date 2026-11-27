"""Fenster DXpeditionen: Kalender aus NG3K ADXO und DX-World mit Zustand (QRV, kommend, angekündigt), Suche und den
abweichenden Frequenzen der gewählten Expedition als Knöpfe – ein Klick stellt Betriebsart, Band und Dial ein."""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from hamtoolbox.ui import Teiler
from hamtoolbox.dienste.dxpeditionen import DXpedition, Kalender

SPALTEN = ("Zustand", "Rufzeichen", "Gebiet", "Beginn", "Ende", "QSL", "Frequenzen", "Quelle")
FARBE = {"QRV": QColor("#1f5f2a"), "kommend": QColor("#2a3f8f"), "angekündigt": QColor("#4a4a4a")}


class DXpeditionFenster(QWidget):
    abstimmen = Signal(str, float)        # Betriebsart (Familie), Dial in Hz
    neu_laden = Signal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("DXpeditionen")
        self.resize(1100, 640)
        self._kalender = Kalender()
        self._modi: set[str] = set()
        self._gearbeitet: set[str] = set()
        lay = QVBoxLayout(self)
        leiste = QHBoxLayout()
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suche: Rufzeichen, Gebiet, Betriebsart …")
        self.suche.setClearButtonEnabled(True)
        self.nur_qrv = QCheckBox("nur QRV")
        self.laden = QPushButton("Neu laden")
        self.laden.setToolTip("NG3K ADXO und DX-World neu abrufen (sonst einmal täglich)")
        self.stand = QLabel("")
        self.stand.setStyleSheet("color: gray")
        for w in (self.suche, self.nur_qrv, self.laden):
            leiste.addWidget(w)
        leiste.addWidget(self.stand, 1)
        lay.addLayout(leiste)

        teiler = Teiler(Qt.Orientation.Vertical)
        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.verticalHeader().hide()
        self.tabelle.setSortingEnabled(True)
        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        teiler.addWidget(self.tabelle)

        unten = QWidget()
        ul = QVBoxLayout(unten)
        ul.setContentsMargins(0, 0, 0, 0)
        self.titel = QLabel("")
        self.titel.setStyleSheet("font-weight: bold")
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.knoepfe = QHBoxLayout()
        self.links = QLabel("")
        self.links.setOpenExternalLinks(False)
        self.links.linkActivated.connect(lambda u: QDesktopServices.openUrl(QUrl(u)))
        for w in (self.titel, self.info):
            ul.addWidget(w)
        ul.addLayout(self.knoepfe)
        ul.addWidget(self.links)
        ul.addStretch(1)
        teiler.addWidget(unten)
        teiler.setStretchFactor(0, 3)
        teiler.setStretchFactor(1, 1)
        lay.addWidget(teiler, 1)
        hinweis = QLabel("Quellen: NG3K ADXO (ng3k.com) und DX-World (dx-world.net). Frequenzen stammen aus den "
                         "Ankündigungen; ein Klick stellt Betriebsart, Band und Dial ein. Gesendet wird nur, wo "
                         "Bandplan und Klasse es erlauben.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)

        self.suche.textChanged.connect(self._fuellen)
        self.nur_qrv.toggled.connect(self._fuellen)
        self.laden.clicked.connect(self._laden)
        self.tabelle.itemSelectionChanged.connect(self._auswahl)
        self.menue_zusatz = None                     # (Menü, Rufzeichen, Locator) → weitere Einträge (Rotor)
        from hamtoolbox.ui import tabellen_menue
        tabellen_menue(self.tabelle, self, self._eintrag)

    # --- Daten ---------------------------------------------------------------------------------
    def setze_kalender(self, k: Kalender, modi: set[str], gearbeitet: set[str] | None = None) -> None:
        """`modi`: Betriebsarten (Familien) mit Bandeinträgen; `gearbeitet`: Rufzeichen aus dem Log."""
        self._kalender, self._modi = k, modi
        self._gearbeitet = gearbeitet or set()
        self.laden.setEnabled(True)
        if k.stand:
            zeit = dt.datetime.fromtimestamp(k.stand, dt.timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
            self.stand.setText(f"{len(k.eintraege)} Einträge, Stand {zeit}")
        else:
            self.stand.setText("keine Daten (offline?)")
        self._fuellen()

    def _laden(self) -> None:
        self.laden.setEnabled(False)
        self.stand.setText("lädt …")
        self.neu_laden.emit()

    def _heute(self) -> dt.date:
        return dt.datetime.now(dt.timezone.utc).date()

    def _sichtbar(self) -> list[DXpedition]:
        heute = self._heute()
        such = self.suche.text().strip().lower()
        aus = []
        for d in self._kalender.aktuell(heute):
            if self.nur_qrv.isChecked() and not d.aktiv(heute):
                continue
            text = " ".join([d.anzeige_ruf, d.gebiet, d.info, d.qsl]).lower()
            if such and such not in text:
                continue
            aus.append(d)
        return aus

    def _fuellen(self) -> None:
        heute = self._heute()
        self.tabelle.setSortingEnabled(False)
        self.tabelle.setRowCount(0)
        for d in self._sichtbar():
            r = self.tabelle.rowCount()
            self.tabelle.insertRow(r)
            zustand = d.zustand(heute)
            gearbeitet = any(x in self._gearbeitet for x in d.rufzeichen)
            werte = (zustand, d.anzeige_ruf + ("  ✓" if gearbeitet else ""), d.gebiet, d.beginn or "–",
                     d.ende or "–", d.qsl, ", ".join(f"{f.khz:g}" for f in d.frequenzen), " + ".join(d.quellen))
            for i, w in enumerate(werte):
                item = QTableWidgetItem(w)
                if i == 0:
                    item.setData(Qt.ItemDataRole.UserRole, d)
                    if zustand in FARBE:
                        item.setBackground(FARBE[zustand])
                if gearbeitet:
                    item.setToolTip("schon im Log")
                self.tabelle.setItem(r, i, item)
        self.tabelle.setSortingEnabled(True)
        self._auswahl()

    def _eintrag(self, zeile: int):
        it = self.tabelle.item(zeile, 0)
        d = it.data(Qt.ItemDataRole.UserRole) if it else None
        return (d.rufzeichen[0], "") if d and d.rufzeichen else None

    def _gewaehlt(self) -> DXpedition | None:
        zeilen = self.tabelle.selectionModel().selectedRows()
        if not zeilen:
            return None
        return self.tabelle.item(zeilen[0].row(), 0).data(Qt.ItemDataRole.UserRole)

    def _auswahl(self) -> None:
        while self.knoepfe.count():
            w = self.knoepfe.takeAt(0).widget()
            if w:
                w.deleteLater()
        d = self._gewaehlt()
        if d is None:
            self.titel.setText("")
            self.info.setText("Eine Zeile wählen, um Hinweise und abweichende Frequenzen zu sehen.")
            self.links.setText("")
            return
        zeit = f"{d.beginn} bis {d.ende}" if d.beginn else (f"gemeldet {d.gemeldet}" if d.gemeldet else "")
        self.titel.setText(f"{d.anzeige_ruf} – {d.gebiet}  ({zeit})")
        self.info.setText(d.info or "–")
        for f in d.frequenzen:
            fam = f.modus if f.modus in self._modi else ""
            text = f"{f.khz:g} kHz {f.modus}".strip() + (f" ({f.hinweis})" if f.hinweis else "")
            k = QPushButton(text)
            if fam:
                k.setToolTip(f"{fam} auf Dial {f.khz:g} kHz einstellen")
                k.clicked.connect(lambda _=False, m=fam, hz=f.dial_hz: self.abstimmen.emit(m, hz))
            else:
                k.setEnabled(False)
                k.setToolTip("Betriebsart in HAM Operator Toolbox nicht vorhanden" if f.modus else "Betriebsart nicht genannt")
            self.knoepfe.addWidget(k)
        if not d.frequenzen:
            self.knoepfe.addWidget(QLabel("keine abweichenden Frequenzen angegeben – übliche Frequenzen nutzen"))
        self.knoepfe.addStretch(1)
        self.links.setText(" · ".join(f'<a href="{u}">{u}</a>' for u in d.links))
