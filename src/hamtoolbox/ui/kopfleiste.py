"""Kopfleiste: Empfänger, Sender, Band (mit Kennzeichnung „experimentell“), Dial-Frequenz,
UTC-Uhr mit Periodenanzeige und Zustand der Zeitsynchronisation."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QWidget)

from hamtoolbox.dienste.baender import Band
from hamtoolbox.dienste.zeit import Zeitpruefung, slot


class Kopfleiste(QWidget):
    empfaenger_gewaehlt = Signal(str)
    band_gewaehlt = Signal(object)        # Band
    dial_geaendert = Signal(float)        # Hz
    empfang_umschalten = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.addWidget(QLabel("Empfänger"))
        self.empfaenger = QComboBox()
        self.empfaenger.setMinimumWidth(220)
        lay.addWidget(self.empfaenger)
        self.start = QPushButton("Empfang starten")
        self.start.setCheckable(True)
        self.start.toggled.connect(self._start)
        lay.addWidget(self.start)
        lay.addWidget(QLabel("Sender"))
        self.sender = QComboBox()
        self.sender.setMinimumWidth(180)
        lay.addWidget(self.sender)
        lay.addSpacing(12)
        lay.addWidget(QLabel("Band"))
        self.band = QComboBox()
        self.band.setMinimumWidth(200)
        lay.addWidget(self.band)
        self.dial = QDoubleSpinBox()
        self.dial.setDecimals(6)
        self.dial.setRange(0.1, 20000.0)
        self.dial.setSuffix(" MHz")
        self.dial.setMinimumWidth(150)
        self.dial.setKeyboardTracking(False)
        lay.addWidget(self.dial)
        self.experimentell = QLabel("EXPERIMENTELL")
        self.experimentell.setStyleSheet("background:#a05a00; color:white; padding:2px 6px; border-radius:3px")
        self.experimentell.hide()
        lay.addWidget(self.experimentell)
        lay.addStretch(1)
        self.uhr = QLabel("--:--:-- UTC")
        schrift = self.uhr.font()
        schrift.setPointSize(schrift.pointSize() + 4)
        schrift.setBold(True)
        self.uhr.setFont(schrift)
        lay.addWidget(self.uhr)
        self.periode = QProgressBar()
        self.periode.setMinimumWidth(150)
        self.periode.setMaximumWidth(170)
        self.periode.setTextVisible(True)
        lay.addWidget(self.periode)
        self.zeitsync = QLabel("Zeit: ?")
        lay.addWidget(self.zeitsync)
        self._baender: list[Band] = []
        self.band.currentIndexChanged.connect(self._band)
        self.empfaenger.currentIndexChanged.connect(
            lambda i: self.empfaenger_gewaehlt.emit(self.empfaenger.itemData(i) or ""))
        self.dial.valueChanged.connect(lambda v: self.dial_geaendert.emit(v * 1e6))

    def _start(self, an: bool) -> None:
        self.start.setText("Empfang stoppen" if an else "Empfang starten")
        self.empfang_umschalten.emit(an)

    def setze_baender(self, baender: list[Band], aktiv: str, nur_empfang: dict[str, str] | None = None) -> None:
        """`nur_empfang`: Schlüssel → Grund für Einträge, auf denen nicht gesendet werden darf."""
        nur_empfang = nur_empfang or {}
        self._baender = baender
        self.band.blockSignals(True)
        self.band.clear()
        for b in baender:
            grund = nur_empfang.get(b.schluessel)
            self.band.addItem(b.anzeige + (" – nur Empfang" if grund else ""), b.schluessel)
            tipp = "\n".join(t for t in (grund, ("Experimentell: " + (b.hinweis or "")) if b.experimentell else "") if t)
            if tipp:
                self.band.setItemData(self.band.count() - 1, tipp, Qt.ItemDataRole.ToolTipRole)
        i = max(0, self.band.findData(aktiv))
        self.band.setCurrentIndex(i)
        self.band.blockSignals(False)
        self._band(i)

    def _band(self, i: int) -> None:
        if not 0 <= i < len(self._baender):
            return
        b = self._baender[i]
        self.experimentell.setVisible(b.experimentell)
        self.experimentell.setToolTip(b.hinweis)
        self.dial.blockSignals(True)
        self.dial.setValue(b.dial_hz / 1e6)
        self.dial.blockSignals(False)
        self.band_gewaehlt.emit(b)

    @property
    def aktuelles_band(self) -> Band | None:
        i = self.band.currentIndex()
        return self._baender[i] if 0 <= i < len(self._baender) else None

    def setze_geraete(self, eintraege: list[tuple[str, str]], aktiv: str) -> None:
        self.empfaenger.blockSignals(True)
        self.empfaenger.clear()
        for kennung, name in eintraege:
            self.empfaenger.addItem(name, kennung)
        i = self.empfaenger.findData(aktiv)
        self.empfaenger.setCurrentIndex(i if i >= 0 else 0)
        self.empfaenger.blockSignals(False)

    def setze_sender(self, eintraege: list[tuple[str, str]], aktiv: str) -> None:
        self.sender.blockSignals(True)
        self.sender.clear()
        self.sender.addItem("– keiner –", "")
        for kennung, name in eintraege:
            self.sender.addItem(name, kennung)
        i = self.sender.findData(aktiv)
        self.sender.setCurrentIndex(i if i >= 0 else 0)
        self.sender.blockSignals(False)

    def takt(self, periode_s: float) -> None:
        t = time.time()
        self.uhr.setText(time.strftime("%H:%M:%S UTC", time.gmtime(t)))
        s = slot(t, periode_s)
        self.periode.setMaximum(int(periode_s * 10))
        self.periode.setValue(int(s.sekunde * 10))
        self.periode.setFormat(f"{'even' if s.gerade else 'odd'}  {s.sekunde:4.1f} s")

    def zeige_zeitpruefung(self, z: Zeitpruefung) -> None:
        farben = {"ok": "#2e7d32", "warnung": "#a05a00", "falsch": "#b00020", "unbekannt": "#666"}
        if z.abweichung_s is None:
            text = f"Zeit: unbekannt ({z.fehler})"
        else:
            text = f"Zeit: {z.abweichung_s * 1000:+.0f} ms"
        self.zeitsync.setText(text)
        self.zeitsync.setToolTip(f"NTP-Server {z.server}")
        self.zeitsync.setStyleSheet(f"color:white; background:{farben[z.zustand]}; padding:2px 6px; border-radius:3px")
