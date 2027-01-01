"""Transverter eines CAT-Transceivers bearbeiten: je Zeile ein Frequenzbereich mit Zwischenfrequenz."""

from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QTableWidget, QVBoxLayout)

from hamtoolbox.geraete import transverter as tv

SPALTEN = ("RF from", "RF to", "Radio from (IF)", "LO offset", "Drive power", "LO above RF")


def _feld(wert: float, von: float, bis: float, stellen: int, einheit: str) -> QDoubleSpinBox:
    f = QDoubleSpinBox()
    f.setRange(von, bis)
    f.setDecimals(stellen)
    f.setSuffix(f" {einheit}")
    f.setValue(wert)
    return f


class TransverterDialog(QDialog):
    def __init__(self, liste: list[tv.Transverter], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Transverters")
        lay = QVBoxLayout(self)
        text = QLabel("One line per transverter. Example 2 m with 28 MHz IF: RF from 144, RF to 146, radio from 28 – "
                      "for 144.174 MHz the radio is then set to 28.174 MHz. The program uses the line that matches "
                      "the selected band; display, log and spots show the real frequency.")
        text.setWordWrap(True)
        lay.addWidget(text)
        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.tabelle, 1)
        z = QHBoxLayout()
        self.vorlage = QComboBox()
        for name, von, bis, zf in tv.VORLAGEN:
            self.vorlage.addItem(f"{name} (IF {zf:g} MHz)", (von, bis, zf))
        z.addWidget(self.vorlage)
        dazu = QPushButton("Add")
        dazu.clicked.connect(self._dazu)
        z.addWidget(dazu)
        weg = QPushButton("Remove")
        weg.clicked.connect(self._weg)
        z.addWidget(weg)
        z.addStretch(1)
        lay.addLayout(z)
        warnung = QLabel("Caution: too much drive power destroys a transverter. Set the permitted power on the radio, "
                         "or enter it under “Drive power” if the radio accepts it via CAT. LO offset: how far the "
                         "transverter's oscillator is off (+ = too high). Tick “LO above RF” only if the oscillator is above "
                         "the band: the radio frequency then falls when the band frequency rises, and the program "
                         "swaps USB and LSB on the radio.")
        warnung.setWordWrap(True)
        lay.addWidget(warnung)
        self.meldung = QLabel("")
        self.meldung.setWordWrap(True)
        self.meldung.setStyleSheet("color: #b00020")
        lay.addWidget(self.meldung)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        for t in liste:
            self._zeile(t)
        kopf = self.tabelle.horizontalHeader()
        self.resize(max(640, kopf.length() + 60), 420)

    def _zeile(self, t: tv.Transverter) -> None:
        r = self.tabelle.rowCount()
        self.tabelle.insertRow(r)
        leistung = _feld(-1 if t.leistung is None else t.leistung * 100, -1, 100, 0, "%")
        leistung.setSpecialValueText("set on the radio")
        # Qt rechnet den Sondertext nicht überall in die Breite ein: selbst Platz für Text und Pfeile lassen
        leistung.setMinimumWidth(leistung.fontMetrics().horizontalAdvance("set on the radio") + 56)
        for s, f in enumerate((_feld(t.hf_von_hz / 1e6, 0, 250_000, 6, "MHz"),
                               _feld(t.hf_bis_hz / 1e6, 0, 250_000, 6, "MHz"),
                               _feld(t.zf_von_hz / 1e6, 0, 3_000, 6, "MHz"),
                               _feld(t.korrektur_hz, -500_000, 500_000, 0, "Hz"), leistung)):
            self.tabelle.setCellWidget(r, s, f)
        kehr = QCheckBox("inverted")
        kehr.setChecked(t.kehrlage)
        self.tabelle.setCellWidget(r, 5, kehr)
        self.tabelle.resizeColumnsToContents()
        self.tabelle.resizeRowsToContents()

    def _dazu(self) -> None:
        von, bis, zf = self.vorlage.currentData()
        self._zeile(tv.Transverter(von * 1e6, bis * 1e6, zf * 1e6))

    def _weg(self) -> None:
        r = self.tabelle.currentRow()
        if r < 0:
            r = self.tabelle.rowCount() - 1
        if r >= 0:
            self.tabelle.removeRow(r)

    def liste(self) -> list[tv.Transverter]:
        aus = []
        for r in range(self.tabelle.rowCount()):
            von, bis, zf, korr, p = (self.tabelle.cellWidget(r, s).value() for s in range(5))
            aus.append(tv.Transverter(round(von * 1e6), round(bis * 1e6), round(zf * 1e6), korr,
                                      None if p < 0 else round(p / 100, 3),
                                      self.tabelle.cellWidget(r, 5).isChecked()))
        return aus

    def _ok(self) -> None:
        m = tv.fehler(self.liste())
        if m is None:
            self.accept()
        else:
            self.meldung.setText(m)
