"""Reiter „FreeDV“: digitale Sprache 700D/700E/1600 empfangen (Wiedergabe, Sync, SNR, Textkanal) und senden
(Sprechtaste; Mikrofon oder Audiodatei; wahlweise Testrahmen zur Bitfehlermessung)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QPushButton, QSlider, QVBoxLayout, QWidget)

MODI = ("700D", "700E", "1600")


class FreedvAnsicht(QWidget):
    modus_geaendert = Signal()
    ptt = Signal(bool)                    # Sprechtaste gedrückt/losgelassen

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Band mit Betriebsart FREEDV wählen (z. B. 20 m 14,236 MHz USB)")
        lay.addWidget(self.kopf)
        spalten = QHBoxLayout()
        lay.addLayout(spalten)

        # Empfang links
        empfang = QGroupBox("Empfang")
        ev = QVBoxLayout(empfang)
        f = QFormLayout()
        self.modus = QComboBox()
        self.modus.addItems(MODI)
        self.modus.setToolTip("700D: robust auf KW (OFDM, LDPC); 700E: schneller Schwund; 1600: ältester Modus, "
                              "bessere Sprache bei gutem Signal")
        self.modus.currentIndexChanged.connect(self.modus_geaendert)
        self.sperre = QCheckBox("Rauschsperre")
        self.sperre.setChecked(True)
        self.sperre.toggled.connect(self.modus_geaendert)
        self.lautstaerke = QSlider(Qt.Orientation.Horizontal)
        self.lautstaerke.setRange(0, 100)
        self.lautstaerke.setValue(70)
        zeile = QHBoxLayout()
        zeile.addWidget(self.modus)
        zeile.addWidget(self.sperre)
        zeile.addWidget(QLabel("Lautstärke"))
        zeile.addWidget(self.lautstaerke, 1)
        f.addRow("Modus", zeile)
        self.stand = QLabel("○ keine Synchronisation")
        f.addRow("Zustand", self.stand)
        ev.addLayout(f)
        self.text_rx = QPlainTextEdit()
        self.text_rx.setReadOnly(True)
        self.text_rx.setMaximumHeight(70)
        self.text_rx.setPlaceholderText("Textkanal der Gegenstation (Rufzeichen)")
        ev.addWidget(self.text_rx)
        spalten.addWidget(empfang, 1)

        # Senden rechts
        senden = QGroupBox("Senden")
        sv = QVBoxLayout(senden)
        g = QFormLayout()
        self.text_tx = QLineEdit()
        self.text_tx.setToolTip("Wird während der Aussendung im Textkanal wiederholt")
        g.addRow("Eigener Text", self.text_tx)
        quelle = QHBoxLayout()
        self.quelle = QComboBox()
        self.quelle.addItems(["Mikrofon", "Audiodatei"])
        quelle.addWidget(self.quelle)
        self.datei_knopf = QPushButton("Datei …")
        self.datei_knopf.clicked.connect(self._waehlen)
        quelle.addWidget(self.datei_knopf)
        self.datei_text = QLabel("")
        quelle.addWidget(self.datei_text, 1)
        g.addRow("Quelle", quelle)
        self.testrahmen = QCheckBox("Testrahmen statt Sprache (Bitfehlermessung)")
        g.addRow("", self.testrahmen)
        sv.addLayout(g)
        knoepfe = QHBoxLayout()
        self.senden = QPushButton("Senden (Sprechtaste)")
        self.senden.setCheckable(True)
        self.senden.setMinimumHeight(36)
        self.senden.setToolTip("Einmal drücken: senden; nochmals: Empfang. Höchstens 10 Minuten am Stück.")
        self.senden.toggled.connect(self.ptt)
        knoepfe.addWidget(self.senden)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        knoepfe.addWidget(self.zustand, 1)
        sv.addLayout(knoepfe)
        sv.addStretch(1)
        spalten.addWidget(senden, 1)
        self.datei: Path | None = None

    def modus_name(self) -> str:
        return "FREEDV-" + self.modus.currentText()

    def _waehlen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Audiodatei wählen", str(Path.home()),
                                              "Audio (*.wav *.mp3 *.m4a *.aiff *.flac *.ogg);;Alle Dateien (*)")
        if pfad:
            self.datei = Path(pfad)
            self.datei_text.setText(self.datei.name)
            self.quelle.setCurrentIndex(1)

    def ptt_loesen(self) -> None:
        """Sprechtaste ohne erneutes Signal zurücksetzen (nach Stopp oder Fehler)."""
        self.senden.blockSignals(True)
        self.senden.setChecked(False)
        self.senden.blockSignals(False)

    def zeige_stand(self, sync: bool, snr: float, text: str, bits: int, fehler: int) -> None:
        teile = [("● Synchron" if sync else "○ keine Synchronisation") + (f", SNR {snr:.1f} dB" if sync else "")]
        if bits:
            teile.append(f"Bitfehler {fehler}/{bits} ({fehler / bits:.2%})")
        self.stand.setText(" · ".join(teile))
        if text and text != self.text_rx.toPlainText():
            self.text_rx.setPlainText(text)
            self.text_rx.verticalScrollBar().setValue(self.text_rx.verticalScrollBar().maximum())
