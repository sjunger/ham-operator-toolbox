"""Dialoge für Phase 3: Logeintrag (ADIF) und Testgenerator."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLabel, QLineEdit, QSpinBox, QVBoxLayout)

from hamtoolbox.dienste import adif
from hamtoolbox.modi.qso import QsoDaten


class LogDialog(QDialog):
    """„Log QSO“ wie bei WSJT-X: Angaben prüfen und ins ADIF-Log schreiben."""

    def __init__(self, qso: QsoDaten, modus: str, eigen: str, eigen_loc: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("QSO ins Log eintragen")
        f = QFormLayout(self)
        self.ruf = QLineEdit(qso.dx)
        self.loc = QLineEdit(qso.dx_locator)
        self.gesendet = QLineEdit(qso.rst_gesendet)
        self.empfangen = QLineEdit(qso.rst_empfangen)
        self.modus = QLineEdit(modus)
        self.freq = QDoubleSpinBox()
        self.freq.setDecimals(6)
        self.freq.setRange(0.1, 30000)
        self.freq.setSuffix(" MHz")
        self.freq.setValue(qso.freq_hz / 1e6)
        self.leistung = QDoubleSpinBox()
        self.leistung.setRange(0, 1000)
        self.leistung.setSuffix(" W")
        self.kommentar = QLineEdit("")
        self.beginn = qso.beginn or time.time()
        self.ende = time.time()
        for name, w in (("Rufzeichen", self.ruf), ("Locator", self.loc), ("Rapport gesendet", self.gesendet),
                        ("Rapport empfangen", self.empfangen), ("Betriebsart", self.modus), ("Frequenz", self.freq),
                        ("Leistung", self.leistung), ("Kommentar", self.kommentar)):
            f.addRow(name, w)
        f.addRow("Zeit (UTC)", QLabel(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(self.beginn)) + " – "
                                      + time.strftime("%H:%M:%S", time.gmtime(self.ende))))
        f.addRow("Logdatei", QLabel(str(adif.datei())))
        self.eigen, self.eigen_loc = eigen, eigen_loc
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def qso(self) -> adif.Qso:
        return adif.Qso(self.ruf.text().strip().upper(), self.modus.text().strip().upper(), self.freq.value() * 1e6,
                        self.beginn, self.ende, self.gesendet.text().strip(), self.empfangen.text().strip(),
                        self.loc.text().strip(), self.eigen, self.eigen_loc, self.kommentar.text().strip(),
                        self.leistung.value() or None)


class BakeDialog(QDialog):
    """CW-Bake: Kennung in Morse, danach Dauerträger; wiederholt bis „Halt Tx“ (z. B. Antennen ausrichten)."""

    def __init__(self, eigen: str, locator: str, audio_hz: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CW-Bake")
        self.eigen = eigen.upper()
        lay = QVBoxLayout(self)
        hinweis = QLabel("Sendet über das gewählte Sendegerät. Nur über Kabel mit Dämpfung oder im Rahmen der eigenen "
                         "Genehmigung; die Kennung muss das eigene Rufzeichen enthalten. Dauerbetrieb einer Bake im "
                         "Bakensegment nur mit Koordinierung – zum Ausrichten kurz und außerhalb des Bakensegments.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.text = QLineEdit(f"VVV DE {self.eigen} {self.eigen} {locator[:6].upper()}".strip())
        self.wpm = QSpinBox()
        self.wpm.setRange(5, 40)
        self.wpm.setValue(12)
        self.wpm.setSuffix(" WpM")
        self.traeger = QSpinBox()
        self.traeger.setRange(0, 600)
        self.traeger.setValue(20)
        self.traeger.setSuffix(" s Träger")
        self.audio = QSpinBox()
        self.audio.setRange(200, 3000)
        self.audio.setSuffix(" Hz")
        self.audio.setValue(audio_hz)
        self.anzahl = QSpinBox()
        self.anzahl.setRange(0, 1000)
        self.anzahl.setSpecialValueText("endlos (bis Halt Tx)")
        self.anzahl.setValue(0)
        for name, w in (("Kennung", self.text), ("Tempo", self.wpm), ("Danach", self.traeger),
                        ("Audiofrequenz", self.audio), ("Durchgänge", self.anzahl)):
            f.addRow(name, w)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Bake starten")
        bb.accepted.connect(self._pruefen)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.fehler = QLabel("")
        self.fehler.setStyleSheet("color:#b00020")
        lay.addWidget(self.fehler)

    @property
    def modus(self) -> str:
        return f"CW-{self.wpm.value()}-{self.traeger.value()}"

    def _pruefen(self) -> None:
        from hamtoolbox.modi import cw
        t = self.text.text().strip().upper()
        if not self.eigen or self.eigen not in t.split():
            self.fehler.setText("Die Kennung muss das eigene Rufzeichen enthalten.")
            return
        try:
            cw.tastung(t, cw.modus_aus_name(self.modus))
        except ValueError as exc:
            self.fehler.setText(str(exc))
            return
        self.accept()


class TestgeneratorDialog(QDialog):
    """FT8/FT4/Q65/JT65/JT4-Testaussendung mit Frequenzversatz, Drift und S/N (zum Messen von Dekodierschwelle und Drifttoleranz)."""

    def __init__(self, eigen: str, locator: str, audio_hz: int, modus: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Testgenerator")
        lay = QVBoxLayout(self)
        hinweis = QLabel("Sendet über das gewählte Sendegerät. Nur über Kabel mit Dämpfung oder im Rahmen der eigenen "
                         "Genehmigung, mit Rufzeichen in der Nachricht.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.text = QLineEdit(f"CQ {eigen} {locator[:4]}".strip())
        self.modus = QComboBox()
        self.modus.addItems(["FT8", "FT4", "FT2", "Q65-15A", "Q65-30A", "Q65-30B", "Q65-30C", "Q65-60C", "Q65-60D",
                             "JT65B", "JT65C", "JT4F", "JT4G", "MSK144", "MSK144-30"])
        if self.modus.findText(modus) < 0:
            self.modus.addItem(modus)
        self.modus.setCurrentText(modus)
        self.audio = QSpinBox()
        self.audio.setRange(200, 4000)
        self.audio.setSuffix(" Hz")
        self.audio.setValue(audio_hz)
        self.versatz = QSpinBox()
        self.versatz.setRange(-50_000, 50_000)
        self.versatz.setSuffix(" Hz")
        self.drift = QDoubleSpinBox()
        self.drift.setRange(-50, 50)
        self.drift.setDecimals(1)
        self.drift.setSuffix(" Hz/s")
        self.snr_an = QCheckBox("Rauschen zufügen")
        self.snr = QSpinBox()
        self.snr.setRange(-30, 30)
        self.snr.setValue(-15)
        self.snr.setSuffix(" dB (2500 Hz)")
        self.anzahl = QSpinBox()
        self.anzahl.setRange(1, 40)
        self.anzahl.setValue(1)
        self.gerade = QComboBox()
        self.gerade.addItems(["even/1st", "odd/2nd", "jeder Slot"])
        for name, w in (("Nachricht", self.text), ("Betriebsart", self.modus), ("Audiofrequenz", self.audio),
                        ("Frequenzversatz", self.versatz), ("Drift", self.drift), ("", self.snr_an), ("S/N", self.snr),
                        ("Aussendungen", self.anzahl), ("Slots", self.gerade)):
            f.addRow(name, w)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Senden")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.setWindowModality(Qt.WindowModality.WindowModal)
