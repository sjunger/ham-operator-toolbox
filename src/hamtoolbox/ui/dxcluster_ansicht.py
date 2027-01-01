"""Fenster DX-Cluster: Spots (neueste oben) mit Land, Bewertung (Wish-List, DXpedition, neues DXCC, gearbeitet) und
Filtern; Doppelklick stellt Betriebsart, Band und Frequenz ein."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from hamtoolbox.ui.umbruch import platz_fuer_hinweis

SPALTEN = ["UTC", "kHz", "DX", "Country", "Mode", "Spotter", "Comment"]
FARBEN = {"wunsch": "#2e7d32", "dxped": "#7b1fa2", "neu": "#1565c0", "gearbeitet": "#9e9e9e"}
HOECHSTENS = 500


class DXClusterFenster(QWidget):
    abstimmen = Signal(object)            # dxcluster.Spot

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("DX-Cluster")
        self.resize(1000, 600)
        lay = QVBoxLayout(self)
        leiste = QHBoxLayout()
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Search: callsign, country, mode …")
        self.suche.setClearButtonEnabled(True)
        platz_fuer_hinweis(self.suche)
        self.nur_band = QCheckBox("current band only")
        self.nur_besondere = QCheckBox("only Wish List, DXpedition, new DXCC")
        self.zustand = QLabel("Off – Settings → Services → DX-Cluster")
        self.zustand.setStyleSheet("color: gray")
        for w in (self.suche, self.nur_band, self.nur_besondere):
            leiste.addWidget(w)
        leiste.addWidget(self.zustand, 1)
        lay.addLayout(leiste)
        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.verticalHeader().hide()
        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)
        self.tabelle.cellDoubleClicked.connect(self._doppelklick)
        self.menue_zusatz = None                     # (Menü, Rufzeichen, Locator) → weitere Einträge (Rotor)
        from hamtoolbox.ui import tabellen_menue
        tabellen_menue(self.tabelle, self, self._eintrag,
                       vorne=lambda m, z: m.addAction("Tune (like double-click)", lambda: self._doppelklick(z, 0)))
        lay.addWidget(self.tabelle, 1)
        hinweis = QLabel("Green: Wish List · violet: DXpedition · blue: new DXCC · gray: already worked. "
                         "Double-click sets mode, band and frequency; transmission only where band plan and "
                         "class allow it.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        self._spots: list[tuple[object, str, str, str]] = []      # (Spot, Land, Bewertung, Grund)
        self.aktuelles_band = ""                                  # ADIF-Schreibweise, z. B. „20m“
        for w in (self.suche, ):
            w.textChanged.connect(self._fuellen)
        for w in (self.nur_band, self.nur_besondere):
            w.toggled.connect(self._fuellen)

    def setze_zustand(self, text: str) -> None:
        self.zustand.setText(text)

    def spot(self, sp, land: str, art: str, grund: str) -> None:
        """Neuen Spot vorn einfügen (gleicher DX auf ±1 kHz ersetzt den alten)."""
        self._spots = [x for x in self._spots if not (x[0].dx == sp.dx and abs(x[0].freq_hz - sp.freq_hz) < 1000)]
        self._spots.insert(0, (sp, land, art, grund))
        del self._spots[HOECHSTENS:]
        if self.isVisible():
            self._fuellen()

    def _sichtbar(self) -> list:
        from hamtoolbox.dienste import adif
        such = self.suche.text().strip().upper()
        aus = []
        for sp, land, art, grund in self._spots:
            if self.nur_band.isChecked() and self.aktuelles_band and adif.band(sp.freq_hz) != self.aktuelles_band:
                continue
            if self.nur_besondere.isChecked() and art not in ("wunsch", "dxped", "neu"):
                continue
            if such and such not in f"{sp.dx} {land} {sp.betriebsart} {sp.kommentar} {sp.spotter}".upper():
                continue
            aus.append((sp, land, art, grund))
        return aus

    def _fuellen(self) -> None:
        zeilen = self._sichtbar()
        self.tabelle.setRowCount(len(zeilen))
        for z, (sp, land, art, grund) in enumerate(zeilen):
            werte = (sp.zeit, f"{sp.freq_hz / 1e3:.1f}", sp.dx, land, sp.betriebsart, sp.spotter, sp.kommentar)
            for s, w in enumerate(werte):
                it = QTableWidgetItem(w)
                if art in FARBEN:
                    it.setForeground(QColor(FARBEN[art]))
                if grund:
                    it.setToolTip(grund)
                self.tabelle.setItem(z, s, it)
        self._zeilen = zeilen

    def showEvent(self, e) -> None:  # noqa: N802 (Qt-API)
        super().showEvent(e)
        self._fuellen()

    def _eintrag(self, zeile: int):
        if 0 <= zeile < len(getattr(self, "_zeilen", [])):
            # Der Locator am Ende der Spot-Zeile gehört dem Spotter, nicht der DX-Station
            return self._zeilen[zeile][0].dx, ""
        return None

    def _doppelklick(self, zeile: int, _spalte: int) -> None:
        if 0 <= zeile < len(getattr(self, "_zeilen", [])):
            self.abstimmen.emit(self._zeilen[zeile][0])
