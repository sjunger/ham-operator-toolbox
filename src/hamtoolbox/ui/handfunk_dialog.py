"""Dialog für ein FM-Handfunkgerät am Tonadapter (DigiRig, AIOC): Adapter, Port der Sendetaste, Soundkarten, Pegel."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from hamtoolbox.geraete import handfunk
from hamtoolbox.geraete.basis import GeraeteFehler
from hamtoolbox.ui.cat_dialog import _usb_karte, serielle_ports, soundkarten

AUTO = "find automatically"


class HandfunkDialog(QDialog):
    def __init__(self, name: str = "", werte: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("FM handheld (DigiRig, AIOC)")
        w = {**handfunk.VORGABE, **(werte or {})}
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.name = QLineEdit(name or "FM handheld")
        f.addRow("Name", self.name)
        self.adapter = QComboBox()
        for art, text in handfunk.ADAPTER.items():
            self.adapter.addItem(text, art)
        self.adapter.setCurrentIndex(max(0, self.adapter.findData(w["ptt"])))
        self.adapter.setToolTip("How the adapter keys the radio")
        f.addRow("Adapter", self.adapter)
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.setMinimumContentsLength(28)
        f.addRow("PTT port", self.port)
        self.ton_ein, self.ton_aus = QComboBox(), QComboBox()
        for feld, richtung, schluessel, text in ((self.ton_ein, "ein", "ton_ein", "Sound input (RX)"),
                                                 (self.ton_aus, "aus", "ton_aus", "Sound output (TX)")):
            karten = soundkarten(richtung)
            feld.setEditable(True)
            feld.addItems(karten)
            feld.setEditText(str(w.get(schluessel, "")) or _usb_karte(karten))
            f.addRow(text, feld)
        self.pegel = QSpinBox()
        self.pegel.setRange(1, 100)
        self.pegel.setSuffix(" %")
        self.pegel.setValue(int(round(float(w["pegel"]) * 100)))
        self.pegel.setToolTip("Audio level to the microphone input. Too much makes the signal wide and hard to decode: "
                              "start low and raise it until other stations decode you reliably")
        f.addRow("TX audio level", self.pegel)
        self.vorlauf = QSpinBox()
        self.vorlauf.setRange(0, 2000)
        self.vorlauf.setSingleStep(50)
        self.vorlauf.setSuffix(" ms")
        self.vorlauf.setValue(int(w["vorlauf_ms"]))
        self.vorlauf.setToolTip("Time between PTT and the first tone; raise it if the beginning is cut off")
        f.addRow("Delay after PTT", self.vorlauf)
        lay.addLayout(f)
        hinweis = QLabel("There is no CAT: set frequency and FM at the radio yourself – the program shows the frequency it "
                         "expects. Switch off power saving, tone squelch and VOX at the radio, open the squelch, and set "
                         "the volume to about half. For Packet 1200 Bd and APRS, SSTV and listening; not for "
                         "9600 Bd and M17.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        zt = QHBoxLayout()
        self.pruefen = QPushButton("Check adapter")
        self.pruefen.setToolTip("Opens the PTT port without transmitting")
        self.pruefen.clicked.connect(lambda: self._testen(False))
        self.taste = QPushButton("Test PTT …")
        self.taste.setToolTip("Keys the radio for one second")
        self.taste.clicked.connect(lambda: self._testen(True))
        zt.addWidget(self.pruefen)
        zt.addWidget(self.taste)
        zt.addStretch(1)
        lay.addLayout(zt)
        self.ergebnis = QLabel("")
        self.ergebnis.setWordWrap(True)
        lay.addWidget(self.ergebnis)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._ports_zeigen(str(w["port"]))
        self.adapter.currentIndexChanged.connect(lambda _i: self._ports_zeigen(""))
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def _ports_zeigen(self, port: str) -> None:
        art = self.adapter.currentData()
        self.port.clear()
        self.port.addItem(AUTO)
        self.port.addItems(handfunk.hid_geraete() if art == "cm108" else serielle_ports())
        self.port.setEditText(port or AUTO)

    def kennung(self) -> str:
        return "ht:" + (self.name.text().strip() or "FM handheld").replace(",", " ")

    def werte(self) -> dict:
        port = self.port.currentText().strip()
        return {"ptt": self.adapter.currentData(), "port": "" if port == AUTO else port,
                "ton_ein": self.ton_ein.currentText().strip(), "ton_aus": self.ton_aus.currentText().strip(),
                "pegel": round(self.pegel.value() / 100, 2), "vorlauf_ms": self.vorlauf.value()}

    def _melden(self, text: str, gut: bool) -> None:
        self.ergebnis.setText(("✓ " if gut else "✗ ") + text)
        self.ergebnis.setStyleSheet("color: #2e7d32" if gut else "color: #b00020")

    def _testen(self, senden: bool) -> None:
        if senden and QMessageBox.question(
                self, "Test PTT", "The radio will transmit for one second on the frequency set at the radio.\n\n"
                "Use a dummy load or a free frequency within your licence. Transmit now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        w = self.werte()
        taste = handfunk.Sendetaste(w["ptt"], w["port"])
        try:
            taste.verbinden()
            if not senden:
                self._melden("Adapter found. Use “Test PTT …” to see whether the radio transmits.", True)
                taste.trennen()
                return
            taste.ptt(True)
        except GeraeteFehler as exc:
            self._melden(str(exc), False)
            taste.trennen()
            return
        self.taste.setEnabled(False)

        def los():
            taste.trennen()
            self.taste.setEnabled(True)
            self._melden("PTT was on for one second. Did the radio show that it transmits?", True)
        QTimer.singleShot(1000, self, los)
        self._taste_offen = taste                    # Dialog vorher geschlossen: done() löst die Taste

    def done(self, r: int) -> None:
        taste = getattr(self, "_taste_offen", None)
        if taste is not None:
            taste.trennen()
        super().done(r)
