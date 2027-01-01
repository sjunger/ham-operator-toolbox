"""Reiter „DATV“: DVB-S/S2/T senden (Testbild mit Rufzeichen oder Videodatei) und empfangen mit Bild,
Kenndaten des Kanals."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from hamtoolbox.modi.datv import leistung
from hamtoolbox.modi.datv.dvbs import PUNKTIERUNG, DvbsParameter
from hamtoolbox.modi.datv.dvbs2 import KURZ, MODCOD, NORMAL, Dvbs2Parameter
from hamtoolbox.modi.datv.dvbt import MODULATION, SCHUTZ, DvbtParameter
from hamtoolbox.ui.kopfleiste import LeistungsMarke

SYMBOLRATEN = (125_000, 250_000, 333_000, 500_000, 1_000_000, 1_500_000, 2_000_000)


class DatvAnsicht(QWidget):
    starten = Signal(object, object, float)     # DvbsParameter, Videodatei oder None, Signalmitte (Hz)
    stoppen = Signal()
    empfangen = Signal(object, float, bool)     # Parameter der Norm, Signalmitte (Hz), Transportstrom mitschneiden
    empfang_stoppen = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        aussen = QHBoxLayout(self)
        lay = QVBoxLayout()
        aussen.addLayout(lay, 2)
        hinweis = QLabel("Transmit: DVB-S, DVB-S2 and DVB-T via the transmitter; callsign and locator are in the picture "
                         "and the service name. Transmit only within your own license or via cable with "
                         "attenuation. Receive: the same settings via the receiver of the header.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        self._profil = leistung.profil()
        self._rx_laeuft = False
        if self._profil.eingeschraenkt:
            hinweis.setText(hinweis.text() + f" Grayed out: {self._profil.grund()}.")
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
        self.norm.setToolTip("DVB-S/S2 cross-checked with SDRangel, DVB-T with GNU Radio (gr-dtv)")
        self.rahmen = QComboBox()
        self.rahmen.addItems(["short (16200)", "normal (64800)"])
        self.piloten = QComboBox()
        self.piloten.addItems(["pilots on", "pilots off"])
        self.t_mod = QComboBox()
        self.t_mod.addItems(list(MODULATION))
        self.t_schutz = QComboBox()
        self.t_schutz.addItems(list(SCHUTZ))
        self.t_schutz.setCurrentText("1/4")
        self.fec = QComboBox()
        self.norm.currentIndexChanged.connect(lambda _: self._fec_liste())
        self.rahmen.currentIndexChanged.connect(lambda _: self._fec_liste())
        self.quelle = QLabel("Test pattern")
        wahl = QPushButton("Video file …")
        wahl.clicked.connect(self._waehlen)
        test = QPushButton("Test pattern")
        test.clicked.connect(lambda: self._setze_datei(None))
        q = QHBoxLayout()
        q.addWidget(self.quelle, 1)
        q.addWidget(wahl)
        q.addWidget(test)
        fz = QHBoxLayout()
        fz.addWidget(self.frequenz)
        self.leistung = LeistungsMarke()
        fz.addWidget(self.leistung)
        fz.addStretch(1)
        f.addRow("Signal center", fz)
        f.addRow("Symbol rate", self.symbolrate)
        f.addRow("Standard", self.norm)
        f.addRow("Code rate", self.fec)
        f.addRow("Frame (S2)", self.rahmen)
        f.addRow("", self.piloten)
        f.addRow("Modulation (T)", self.t_mod)
        f.addRow("Guard interval (T)", self.t_schutz)
        f.addRow("Source", q)
        lay.addLayout(f)
        self.kenndaten = QLabel("")
        lay.addWidget(self.kenndaten)
        knoepfe = QHBoxLayout()
        self.start = QPushButton("Transmit")
        self.start.setStyleSheet("QPushButton { background:#b00020; color:white; }")
        self.stopp = QPushButton("Stop")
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
            w.currentIndexChanged.connect(lambda _: self._grenzen())
        self._kenndaten()
        self._grenzen()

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
        self.kenndaten.setText(f"Occupied bandwidth {p.bandbreite / 1e3:.0f} kHz, net rate {p.nutzrate / 1e3:.0f} kbit/s")

    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Video for DATV", str(Path.home()),
                                              "Video (*.mp4 *.mov *.mkv *.ts *.avi)")
        if pfad:
            self._setze_datei(Path(pfad))

    def _setze_datei(self, p: Path | None) -> None:
        self._datei = p
        self.quelle.setText(p.name if p else "Test pattern")

    # --- Empfang --------------------------------------------------------------------------------
    def _empfangsteil(self, aussen: QHBoxLayout) -> None:
        rx = QVBoxLayout()
        self.rx_bild = QLabel("no picture")
        self.rx_bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rx_bild.setMinimumSize(480, 270)
        self.rx_bild.setStyleSheet("background:#111; color:gray")
        rx.addWidget(self.rx_bild, 1)
        self.rx_werte = QLabel("")
        self.rx_werte.setWordWrap(True)
        self.rx_werte.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rx.addWidget(self.rx_werte)
        knoepfe = QHBoxLayout()
        self.rx_start = QPushButton("Receive")
        self.rx_start.setToolTip("Standard, signal center, symbol rate, code rate etc. as set on the left")
        self.rx_stopp = QPushButton("Stop")
        self.rx_ts = QCheckBox("Record transport stream")
        self.rx_ts.setToolTip("Writes the received transport stream as .ts into the recordings folder (datv)")
        self.rx_start.clicked.connect(self._empfang_anstossen)
        self.rx_stopp.clicked.connect(self.empfang_stoppen.emit)
        knoepfe.addWidget(self.rx_start)
        knoepfe.addWidget(self.rx_stopp)
        knoepfe.addWidget(self.rx_ts)
        knoepfe.addStretch(1)
        rx.addLayout(knoepfe)
        aussen.addLayout(rx, 3)

    # --- Grenzen des Rechners (Raspberry Pi) ---------------------------------------------------------
    @staticmethod
    def _eintrag(box: QComboBox, i: int, an: bool, grund: str) -> None:
        item = box.model().item(i)
        item.setEnabled(an)
        item.setToolTip("" if an else grund)

    def _grenzen(self) -> None:
        """Was dieser Rechner nicht in Echtzeit schafft, ausgrauen (Senden: Auswahl; Empfang: Knopf)."""
        p, grund = self._profil, self._profil.grund()
        norm = self.norm.currentIndex()
        for w in (self.norm, self.symbolrate, self.t_mod):
            w.blockSignals(True)
        self._eintrag(self.norm, 3, bool(p.t_senden), grund)
        if norm == 3 and not p.t_senden:
            self.norm.setCurrentIndex(0)
            norm = 0
        schluessel = "DVB-S" if norm == 0 else "DVB-S2"
        erlaubt = []
        for i in range(self.symbolrate.count()):
            an = norm == 3 or p.kann_senden(leistung.beispiel(schluessel, float(self.symbolrate.itemData(i))))
            self._eintrag(self.symbolrate, i, an, grund)
            if an:
                erlaubt.append(i)
        if erlaubt and self.symbolrate.currentIndex() not in erlaubt:
            self.symbolrate.setCurrentIndex(max(i for i in erlaubt if i < self.symbolrate.currentIndex())
                                            if any(i < self.symbolrate.currentIndex() for i in erlaubt) else erlaubt[0])
        for i in range(self.t_mod.count()):
            self._eintrag(self.t_mod, i, self.t_mod.itemText(i) in p.t_senden or not p.eingeschraenkt, grund)
        if p.eingeschraenkt and p.t_senden and self.t_mod.currentText() not in p.t_senden:
            self.t_mod.setCurrentText(p.t_senden[0])
        for w in (self.norm, self.symbolrate, self.t_mod):
            w.blockSignals(False)
        self._fec_liste()
        self._kenndaten()
        par = self.parameter()
        rx = p.kann_empfangen(par)
        self.rx_start.setEnabled(rx and not self._rx_laeuft)
        self.rx_start.setToolTip("Standard, signal center, symbol rate, code rate etc. as set on the left" if rx
                                 else f"Receiving with this setting {grund}")
        self.start.setEnabled(p.kann_senden(par))

    def empfang_gestartet(self) -> None:
        self._rx_laeuft = True
        self.rx_start.setEnabled(False)

    def _empfang_anstossen(self) -> None:
        self.empfangen.emit(self.parameter(), self.frequenz.value() * 1e6, self.rx_ts.isChecked())

    def zeige_bild(self, bild: np.ndarray) -> None:
        h, w, _ = bild.shape
        img = QImage(bild.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self.rx_bild.setPixmap(QPixmap.fromImage(img).scaled(
            self.rx_bild.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def empfang_beendet(self, text: str = "Receive stopped") -> None:
        self.rx_werte.setText(text)
        self._rx_laeuft = False
        self._grenzen()
