"""Reiter „DATV“: DVB-S/S2/T senden (Testbild mit Rufzeichen oder Videodatei), DVB-S empfangen mit Bild,
Kenndaten des Kanals."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from hamtoolbox.modi.datv.dvbs import PUNKTIERUNG, DvbsParameter
from hamtoolbox.modi.datv.dvbs2 import KURZ, MODCOD, NORMAL, Dvbs2Parameter
from hamtoolbox.modi.datv.dvbt import MODULATION, SCHUTZ, DvbtParameter

SYMBOLRATEN = (125_000, 250_000, 333_000, 500_000, 1_000_000, 1_500_000, 2_000_000)


class DatvAnsicht(QWidget):
    starten = Signal(object, object, float)     # DvbsParameter, Videodatei oder None, Signalmitte (Hz)
    stoppen = Signal()
    empfangen = Signal(object, float, bool)     # DvbsParameter, Signalmitte (Hz), Transportstrom mitschneiden
    empfang_stoppen = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        aussen = QHBoxLayout(self)
        lay = QVBoxLayout()
        aussen.addLayout(lay, 2)
        hinweis = QLabel("Senden: DVB-S, DVB-S2 und DVB-T über das Sendegerät; Rufzeichen und Locator stehen im Bild "
                         "und als Dienstname. Senden nur im Rahmen der eigenen Genehmigung oder über Kabel mit "
                         "Dämpfung. Empfangen: DVB-S über das Empfangsgerät der Kopfleiste.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.frequenz = QDoubleSpinBox()
        self.frequenz.setDecimals(3)
        self.frequenz.setRange(1.0, 6000.0)
        self.frequenz.setSuffix(" MHz")
        self.frequenz.setValue(2350.0)
        self.symbolrate = QComboBox()
        for sr in SYMBOLRATEN:
            self.symbolrate.addItem(f"{sr / 1000:g} kS/s", sr)
        self.symbolrate.setCurrentIndex(2)
        self.norm = QComboBox()
        self.norm.addItems(["DVB-S", "DVB-S2 QPSK", "DVB-S2 8PSK", "DVB-T 2 MHz"])
        self.norm.setToolTip("DVB-S/S2 mit SDRangel, DVB-T mit GNU Radio (gr-dtv) gegengeprüft")
        self.rahmen = QComboBox()
        self.rahmen.addItems(["kurz (16200)", "normal (64800)"])
        self.piloten = QComboBox()
        self.piloten.addItems(["Piloten an", "Piloten aus"])
        self.t_mod = QComboBox()
        self.t_mod.addItems(list(MODULATION))
        self.t_schutz = QComboBox()
        self.t_schutz.addItems(list(SCHUTZ))
        self.t_schutz.setCurrentText("1/4")
        self.fec = QComboBox()
        self.norm.currentIndexChanged.connect(lambda _: self._fec_liste())
        self.rahmen.currentIndexChanged.connect(lambda _: self._fec_liste())
        self.quelle = QLabel("Testbild")
        wahl = QPushButton("Videodatei …")
        wahl.clicked.connect(self._waehlen)
        test = QPushButton("Testbild")
        test.clicked.connect(lambda: self._setze_datei(None))
        q = QHBoxLayout()
        q.addWidget(self.quelle, 1)
        q.addWidget(wahl)
        q.addWidget(test)
        f.addRow("Signalmitte", self.frequenz)
        f.addRow("Symbolrate", self.symbolrate)
        f.addRow("Norm", self.norm)
        f.addRow("Coderate", self.fec)
        f.addRow("Rahmen (S2)", self.rahmen)
        f.addRow("", self.piloten)
        f.addRow("Modulation (T)", self.t_mod)
        f.addRow("Schutzintervall (T)", self.t_schutz)
        f.addRow("Quelle", q)
        lay.addLayout(f)
        self.kenndaten = QLabel("")
        lay.addWidget(self.kenndaten)
        knoepfe = QHBoxLayout()
        self.start = QPushButton("Senden")
        self.start.setStyleSheet("QPushButton { background:#b00020; color:white; }")
        self.stopp = QPushButton("Stopp")
        self.start.clicked.connect(lambda: self.starten.emit(self.parameter(), self._datei,
                                                             self.frequenz.value() * 1e6))
        self.stopp.clicked.connect(self.stoppen.emit)
        knoepfe.addWidget(self.start)
        knoepfe.addWidget(self.stopp)
        knoepfe.addStretch(1)
        lay.addLayout(knoepfe)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        lay.addWidget(self.zustand)
        lay.addStretch(1)
        self._empfangsteil(aussen)
        self._datei: Path | None = None
        self._fec_liste()
        for w in (self.symbolrate, self.fec, self.norm, self.rahmen, self.piloten, self.t_mod, self.t_schutz):
            w.currentIndexChanged.connect(lambda _: self._kenndaten())
        self._kenndaten()

    def _fec_liste(self) -> None:
        alt = self.fec.currentText()
        self.fec.blockSignals(True)
        self.fec.clear()
        if self.norm.currentIndex() in (0, 3):
            self.fec.addItems(list(PUNKTIERUNG))
        else:
            mod = "QPSK" if self.norm.currentIndex() == 1 else "8PSK"
            tab = KURZ if self.rahmen.currentIndex() == 0 else NORMAL
            self.fec.addItems([r for (m, r) in MODCOD if m == mod and r in tab])
        i = self.fec.findText(alt)
        self.fec.setCurrentIndex(max(0, i))
        self.fec.blockSignals(False)
        s2 = self.norm.currentIndex() in (1, 2)
        t = self.norm.currentIndex() == 3
        self.rahmen.setEnabled(s2)
        self.piloten.setEnabled(s2)
        self.t_mod.setEnabled(t)
        self.t_schutz.setEnabled(t)
        self.symbolrate.setEnabled(not t)

    def parameter(self) -> DvbsParameter | Dvbs2Parameter | DvbtParameter:
        sr = float(self.symbolrate.currentData())
        if self.norm.currentIndex() == 0:
            return DvbsParameter(sr, self.fec.currentText())
        if self.norm.currentIndex() == 3:
            return DvbtParameter(2_000_000.0, self.t_mod.currentText(), self.fec.currentText(),
                                 self.t_schutz.currentText())
        return Dvbs2Parameter(sr, "QPSK" if self.norm.currentIndex() == 1 else "8PSK", self.fec.currentText(),
                              self.rahmen.currentIndex() == 0, self.piloten.currentIndex() == 0)

    def _kenndaten(self) -> None:
        p = self.parameter()
        self.kenndaten.setText(f"Belegte Bandbreite {p.bandbreite / 1e3:.0f} kHz, Nutzrate {p.nutzrate / 1e3:.0f} kbit/s")

    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Video für DATV", str(Path.home()),
                                              "Video (*.mp4 *.mov *.mkv *.ts *.avi)")
        if pfad:
            self._setze_datei(Path(pfad))

    def _setze_datei(self, p: Path | None) -> None:
        self._datei = p
        self.quelle.setText(p.name if p else "Testbild")

    # --- Empfang --------------------------------------------------------------------------------
    def _empfangsteil(self, aussen: QHBoxLayout) -> None:
        rx = QVBoxLayout()
        self.rx_bild = QLabel("kein Bild")
        self.rx_bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rx_bild.setMinimumSize(480, 270)
        self.rx_bild.setStyleSheet("background:#111; color:gray")
        rx.addWidget(self.rx_bild, 1)
        self.rx_werte = QLabel("")
        self.rx_werte.setWordWrap(True)
        self.rx_werte.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rx.addWidget(self.rx_werte)
        knoepfe = QHBoxLayout()
        self.rx_start = QPushButton("Empfangen")
        self.rx_start.setToolTip("DVB-S mit Signalmitte, Symbolrate und Coderate von links")
        self.rx_stopp = QPushButton("Stopp")
        self.rx_ts = QCheckBox("Transportstrom mitschneiden")
        self.rx_ts.setToolTip("Schreibt den empfangenen Transportstrom als .ts in den Aufnahmeordner (datv)")
        self.rx_start.clicked.connect(self._empfang_anstossen)
        self.rx_stopp.clicked.connect(self.empfang_stoppen.emit)
        knoepfe.addWidget(self.rx_start)
        knoepfe.addWidget(self.rx_stopp)
        knoepfe.addWidget(self.rx_ts)
        knoepfe.addStretch(1)
        rx.addLayout(knoepfe)
        aussen.addLayout(rx, 3)

    def _empfang_anstossen(self) -> None:
        if self.norm.currentIndex() != 0:
            self.rx_werte.setText("Empfang derzeit nur DVB-S – Norm links auf DVB-S stellen")
            return
        self.empfangen.emit(self.parameter(), self.frequenz.value() * 1e6, self.rx_ts.isChecked())

    def zeige_bild(self, bild: np.ndarray) -> None:
        h, w, _ = bild.shape
        img = QImage(bild.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self.rx_bild.setPixmap(QPixmap.fromImage(img).scaled(
            self.rx_bild.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def empfang_beendet(self, text: str = "Empfang gestoppt") -> None:
        self.rx_werte.setText(text)
        self.rx_start.setEnabled(True)
