"""Dialog für einen CAT-Transceiver (Hamlib rigctld + USB-Soundkarte): Modell, Port, Baudrate, rigctld, Soundkarten,
Audiopegel und Sendeleistung; „Test connection“ liest Frequenz und Modus."""

from __future__ import annotations

import glob

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout)

from hamtoolbox.geraete import cat

BAUD = (4800, 9600, 19200, 38400, 57600, 115200)


def serielle_ports() -> list[str]:
    """Serielle Ports, USB-Ports zuerst (Bluetooth-Geräte wie Lautsprecher zuletzt, interne gar nicht)."""
    ports = [p for p in glob.glob("/dev/cu.*") if "Bluetooth" not in p and "debug-console" not in p]
    return sorted(ports, key=lambda p: (not any(k in p for k in ("usbmodem", "usbserial", "SLAB", "wchusb")), p))


def ist_usb(port: str) -> bool:
    return any(k in port for k in ("usbmodem", "usbserial", "SLAB", "wchusb"))


port_suchen = cat.port_suchen          # zweiter Port von Doppel-Schnittstellen zuerst (X6200: CAT dort)


def soundkarten(richtung: str) -> list[str]:
    try:
        geraete = cat._sd().query_devices()
    except Exception:  # noqa: BLE001 – PortAudio fehlt: Namen von Hand
        return []
    k = "max_input_channels" if richtung == "ein" else "max_output_channels"
    return [d["name"] for d in geraete if d[k] > 0]


def _usb_karte(namen: list[str]) -> str:
    """Vorschlag: die erste Soundkarte mit „USB“ oder „CODEC“ im Namen (eingebaute Mikrofone/Lautsprecher nicht)."""
    return next((n for n in namen if "usb" in n.lower() or "codec" in n.lower()), "")


class CatDialog(QDialog):
    def __init__(self, name: str = "X6200", werte: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CAT transceiver")
        w = {**cat.VORGABE, **(werte or {})}
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.name = QLineEdit(name)
        f.addRow("Name", self.name)
        self.modell = QComboBox()
        self.modell.setEditable(True)
        for nr, text in cat.MODELLE.items():
            self.modell.addItem(f"{nr} – {text}", nr)
        i = self.modell.findData(int(w["modell"]))
        if i >= 0:
            self.modell.setCurrentIndex(i)
        else:
            self.modell.setEditText(str(w["modell"]))
        self.modell.setToolTip("Hamlib model number (list: rigctl -l)")
        f.addRow("Hamlib model", self.modell)
        self.starten = QCheckBox("HAM Operator Toolbox starts rigctld")
        self.starten.setChecked(bool(int(w.get("starten", 1))))
        f.addRow(self.starten)
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.addItems(serielle_ports())
        self.port.setEditText(str(w.get("port", "")))
        zp = QHBoxLayout()
        zp.addWidget(self.port, 1)
        suchen = QPushButton("Find port")
        suchen.setToolTip("Asks every USB port for the frequency (read only) and takes the first that answers")
        suchen.clicked.connect(self._port_suchen)
        zp.addWidget(suchen)
        f.addRow("Serial port", zp)
        self.baud = QComboBox()
        for b in BAUD:
            self.baud.addItem(str(b), b)
        self.baud.setCurrentIndex(max(0, self.baud.findData(int(w.get("baud", 19200)))))
        f.addRow("Baud rate", self.baud)
        self.rigctld = QLineEdit(str(w["rigctld"]))
        f.addRow("rigctld", self.rigctld)
        self.ton_ein = QComboBox()
        self.ton_ein.setEditable(True)
        self.ton_ein.addItems(soundkarten("ein"))
        self.ton_ein.setEditText(str(w.get("ton_ein", "")) or _usb_karte(soundkarten("ein")))
        f.addRow("Sound input (RX)", self.ton_ein)
        self.ton_aus = QComboBox()
        self.ton_aus.setEditable(True)
        self.ton_aus.addItems(soundkarten("aus"))
        self.ton_aus.setEditText(str(w.get("ton_aus", "")) or _usb_karte(soundkarten("aus")))
        f.addRow("Sound output (TX)", self.ton_aus)
        self.pegel = QSpinBox()
        self.pegel.setRange(1, 100)
        self.pegel.setSuffix(" %")
        self.pegel.setValue(int(round(float(w.get("pegel", 0.5)) * 100)))
        self.pegel.setToolTip("Audio level to the transceiver; set it so that the ALC barely moves")
        f.addRow("TX audio level", self.pegel)
        self.verzug = QSpinBox()
        self.verzug.setRange(0, 3000)
        self.verzug.setSingleStep(50)
        self.verzug.setSuffix(" ms")
        self.verzug.setValue(int(w.get("tx_verzug_ms", 0)))
        self.verzug.setToolTip("Remaining delay between sound card and antenna; FT8 and other timed modes start this "
                               "much earlier. HAM Operator Toolbox already times the audio itself. Check: DT of your signal at "
                               "the other station ≈ 0")
        f.addRow("TX delay", self.verzug)
        zl = QHBoxLayout()
        self.leistung_an = QCheckBox("set before each transmission")
        self.leistung = QDoubleSpinBox()
        self.leistung.setRange(0, 100)
        self.leistung.setDecimals(0)
        self.leistung.setSuffix(" %")
        self.leistung_an.setChecked("leistung" in w)
        self.leistung.setValue(float(w.get("leistung", 0.1)) * 100)
        self.leistung.setEnabled(self.leistung_an.isChecked())
        self.leistung_an.toggled.connect(self.leistung.setEnabled)
        zl.addWidget(self.leistung)
        zl.addWidget(self.leistung_an, 1)
        f.addRow("TX power", zl)
        lay.addLayout(f)
        hinweis = QLabel("The transceiver works in USB-D (data); HAM Operator Toolbox switches frequency, mode and PTT via CAT "
                         "and sends and receives audio through its USB sound card. Narrow modes only (up to 2.8 kHz). "
                         "Sound card: part of the name is enough.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        zt = QHBoxLayout()
        self.test = QPushButton("Test connection")
        self.test.clicked.connect(self._testen)
        self.ergebnis = QLabel("")
        self.ergebnis.setWordWrap(True)
        zt.addWidget(self.test)
        zt.addWidget(self.ergebnis, 1)
        lay.addLayout(zt)
        # Neues Gerät ohne Port: im Hintergrund selbst suchen (nur lesend), statt einen ungeprüften Port vorzuschlagen
        self._suche: dict = {}
        if not str(w.get("port", "")):
            self._hintergrund_suchen()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def kennung(self) -> str:
        return "cat:" + (self.name.text().strip() or "Transceiver").replace(",", " ")

    def werte(self) -> dict:
        modell = self.modell.currentData()
        if modell is None or self.modell.currentText() != self.modell.itemText(self.modell.currentIndex()):
            text = self.modell.currentText().split("–")[0].strip()
            modell = int(text) if text.isdigit() else cat.VORGABE["modell"]
        w = {"modell": int(modell), "port": self.port.currentText().strip(), "baud": int(self.baud.currentData()),
             "rigctld": self.rigctld.text().strip() or cat.VORGABE["rigctld"], "starten": int(self.starten.isChecked()),
             "ton_ein": self.ton_ein.currentText().strip(), "ton_aus": self.ton_aus.currentText().strip(),
             "pegel": round(self.pegel.value() / 100, 2), "tx_verzug_ms": self.verzug.value()}
        if self.leistung_an.isChecked():
            w["leistung"] = round(self.leistung.value() / 100, 3)
        return w

    def _hintergrund_suchen(self) -> None:
        import threading

        from PySide6.QtCore import QTimer
        self.ergebnis.setText("Searching for the transceiver on the USB ports …")
        self.ergebnis.setStyleSheet("")
        modell, baud = self.werte()["modell"], int(self.baud.currentData())
        self._suche = {"fertig": False, "port": None}

        def suchen():
            self._suche["port"] = port_suchen(modell, baud)
            self._suche["fertig"] = True
        threading.Thread(target=suchen, daemon=True, name="cat-portsuche").start()
        self._suche_takt = QTimer(self)
        self._suche_takt.timeout.connect(self._suche_pruefen)
        self._suche_takt.start(200)

    def _suche_pruefen(self) -> None:
        if not self._suche.get("fertig"):
            return
        self._suche_takt.stop()
        port = self._suche.get("port")
        if port and not self.port.currentText().strip():          # nichts überschreiben, was jemand eingetragen hat
            self.port.setEditText(port)
            self.ergebnis.setText(f"✓ Transceiver answers on {port}")
            self.ergebnis.setStyleSheet("color: #2e7d32")
        elif not port:
            self.ergebnis.setText("No transceiver found on the USB ports – switch it on, check the cable and baud rate, "
                                  "then “Find port”")
            self.ergebnis.setStyleSheet("color: #b00020")

    def _port_suchen(self) -> None:
        self.ergebnis.setText("Searching …")
        self.ergebnis.setStyleSheet("")
        self.repaint()
        port = port_suchen(self.werte()["modell"], int(self.baud.currentData()))
        if port:
            self.port.setEditText(port)
            self.ergebnis.setText(f"✓ Transceiver answers on {port}")
            self.ergebnis.setStyleSheet("color: #2e7d32")
        else:
            self.ergebnis.setText("✗ No USB port answers (model, baud rate, cable, CI-V settings?)")
            self.ergebnis.setStyleSheet("color: #b00020")

    def _testen(self) -> None:
        d = cat.CatTransceiver(self.kennung(), 0.0, self.werte())
        try:
            d.oeffnen()
            f = d.rig.frequenz()
            m, b = d.rig.modus()
            self.ergebnis.setText(f"✓ {f / 1e6:.6f} MHz, {m} {b} Hz")
            self.ergebnis.setStyleSheet("color: #2e7d32")
        except Exception as exc:  # noqa: BLE001 – verständlich anzeigen
            self.ergebnis.setText(f"✗ {exc}")
            self.ergebnis.setStyleSheet("color: #b00020")
        finally:
            d.schliessen()
