"""QSO-Bereich für die Klartext-Arbeitsplätze (PSK, RTTY, Olivia, HELL): Gegenstation, Name, QTH, Locator, Rapporte,
Beginn, „Loggen …“ und „Neu“ – dazu die früheren QSOs mit der Gegenstation aus dem Logbuch („bereits gearbeitet“).
Name und QTH werden aus dem letzten QSO mit derselben Station vorgeschlagen."""

from __future__ import annotations

import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from hamtoolbox.modi.qso import QsoDaten

SPALTEN = [("QSO_DATE", "Datum"), ("TIME_ON", "UTC"), ("BAND", "Band"), ("MODE", "Betriebsart"),
           ("RST_SENT", "gesendet"), ("RST_RCVD", "empfangen"), ("NAME", "Name")]


def _datum(r: dict) -> str:
    d = r.get("QSO_DATE", "")
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else d


class QsoBereich(QWidget):
    loggen = Signal()

    def __init__(self, rapport: str = "599", parent=None):
        super().__init__(parent)
        self.logbuch_fn = None                  # liefert die Logsätze (list[dict]); vom Hauptfenster gesetzt
        self.beginn = 0.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        g = QGridLayout()
        self.gegen, self.name, self.qth, self.loc = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.rapport, self.empfangen = QLineEdit(rapport), QLineEdit(rapport)
        for w, breite in ((self.gegen, 110), (self.loc, 80), (self.rapport, 50), (self.empfangen, 50)):
            w.setMaximumWidth(breite)
        self.loc.setPlaceholderText("JO31jf")
        felder = (("Gegenstation", self.gegen), ("Name", self.name), ("QTH", self.qth), ("Locator", self.loc),
                  ("gesendet", self.rapport), ("empfangen", self.empfangen))
        for i, (text, w) in enumerate(felder):
            g.addWidget(QLabel(text), 0, i)
            g.addWidget(w, 1, i)
        self.beginn_text = QLabel("")
        g.addWidget(self.beginn_text, 0, len(felder))
        log = QPushButton("Loggen …")
        log.clicked.connect(lambda _c=False: self.loggen.emit())
        neu = QPushButton("Neu")
        neu.setToolTip("Felder leeren für das nächste QSO")
        neu.clicked.connect(lambda _c=False: self.neu())
        g.addWidget(log, 1, len(felder))
        g.addWidget(neu, 1, len(felder) + 1)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(2, 1)
        lay.addLayout(g)
        self.frueher_text = QLabel("")
        self.frueher_text.setStyleSheet("color: gray")
        lay.addWidget(self.frueher_text)
        self.frueher = QTableWidget(0, len(SPALTEN))
        self.frueher.setHorizontalHeaderLabels([t for _, t in SPALTEN])
        self.frueher.verticalHeader().hide()
        self.frueher.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.frueher.horizontalHeader().setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)
        self.frueher.setMaximumHeight(110)
        self.frueher.hide()
        lay.addWidget(self.frueher)
        self.gegen.textChanged.connect(self._gegen_geaendert)

    def _gegen_geaendert(self, text: str) -> None:
        ruf = text.strip().upper()
        if ruf and not self.beginn:
            self.beginn = time.time()
        if not ruf:
            self.beginn = 0.0
        self.beginn_text.setText(time.strftime("Beginn %H:%M UTC", time.gmtime(self.beginn)) if self.beginn else "")
        self.frueher_zeigen()

    def frueher_zeigen(self) -> None:
        """Frühere QSOs mit der Gegenstation; Name und QTH aus dem letzten übernehmen, wenn leer."""
        ruf = self.gegen.text().strip().upper()
        saetze = []
        if len(ruf) >= 3 and self.logbuch_fn is not None:
            try:
                saetze = [r for r in self.logbuch_fn() if r.get("CALL", "").upper() == ruf]
            except OSError:
                saetze = []
        saetze.sort(key=lambda r: (r.get("QSO_DATE", ""), r.get("TIME_ON", "")), reverse=True)
        self.frueher.setRowCount(len(saetze))
        for z, r in enumerate(saetze):
            for s, (feld, _) in enumerate(SPALTEN):
                wert = _datum(r) if feld == "QSO_DATE" else r.get(feld, "")
                if feld == "TIME_ON":
                    wert = wert[:2] + ":" + wert[2:4] if len(wert) >= 4 else wert
                if feld == "MODE" and r.get("SUBMODE"):
                    wert = r["SUBMODE"]
                self.frueher.setItem(z, s, QTableWidgetItem(wert))
        self.frueher.setVisible(bool(saetze))
        if not ruf or len(ruf) < 3:
            self.frueher_text.setText("")
        elif saetze:
            self.frueher_text.setText(f"{ruf} bereits {len(saetze)}× gearbeitet, zuletzt {_datum(saetze[0])}")
            letzte = saetze[0]
            if not self.name.text().strip() and letzte.get("NAME"):
                self.name.setText(letzte["NAME"])
            if not self.qth.text().strip() and letzte.get("QTH"):
                self.qth.setText(letzte["QTH"])
            if not self.loc.text().strip() and letzte.get("GRIDSQUARE"):
                self.loc.setText(letzte["GRIDSQUARE"])
        else:
            self.frueher_text.setText(f"{ruf}: noch nicht gearbeitet")

    def daten(self, freq_hz: float = 0.0) -> QsoDaten:
        return QsoDaten(dx=self.gegen.text().strip().upper(), dx_locator=self.loc.text().strip(),
                        rst_gesendet=self.rapport.text().strip(), rst_empfangen=self.empfangen.text().strip(),
                        beginn=self.beginn or time.time(), freq_hz=freq_hz)

    def neu(self) -> None:
        for w in (self.gegen, self.name, self.qth, self.loc):
            w.clear()
        self.beginn = 0.0
        self._gegen_geaendert("")
