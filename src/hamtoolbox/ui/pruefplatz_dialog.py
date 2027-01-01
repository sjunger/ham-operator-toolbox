"""Prüfplatz im Labormodus: Prüfling und Messempfänger wählen, je Band messen, Protokolle und Korrekturen speichern.
Die Freigabe für den normalen Funkbetrieb erteilt der Nutzer danach unter Einstellungen → Geräte → Release."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from hamtoolbox import geraete
from hamtoolbox.dienste.konfiguration import Einstellungen
from hamtoolbox.geraete import freigabe, sicherheit

#: Frequenzbereich der Geräte (für die Bandauswahl), sonst alle Bänder
BEREICH_HZ = {"hackrf": (1e6, 6e9), "esp32c5": (2.4e9, 5.9e9), "espdr-c5": (2.4e9, 5.9e9)}


class _Bote(QObject):
    meldung = Signal(str)
    fertig = Signal(object)


def ergebnis_zeilen(band: str, protokoll: dict, werk: str) -> list[list[str]]:
    """Zeilen für die Ergebnistabelle: Band, Anteil, Frequenz, dBc, Pegel, Grenze, Reserve, Bewertung."""
    zeilen = []
    for b in freigabe.bewerte(protokoll, band, werk):
        zeilen.append([band, b.name, f"{b.f_hz / 1e6:.3f}", f"{'<' if b.messgrenze else ''}{b.dbc:+.1f}",
                       f"{b.pegel_dbm:+.1f}", "–" if b.grenze_dbm is None else f"{b.grenze_dbm:+.1f}",
                       "–" if b.reserve_db is None else f"{b.reserve_db:+.1f}",
                       ("OK" if b.eingehalten else "EXCEEDED")
                       + (" (receiver tuned outside the bands)" if sicherheit.amateurband(b.f_hz) is None else "")])
    for name in protokoll.get("nicht_gemessen", []):
        zeilen.append([band, name, "", "", "", "", "", "not measured (beyond the measuring receiver)"])
    for b in freigabe.bewerte_ruhe(protokoll, werk):
        zeilen.append([band, b.name, f"{b.f_hz / 1e6:.3f}", "–", f"{'<' if b.messgrenze else ''}{b.pegel_dbm:+.1f}",
                       "–" if b.grenze_dbm is None else f"{b.grenze_dbm:+.1f}",
                       "–" if b.reserve_db is None else f"{b.reserve_db:+.1f}", ruhe_ergebnis(b)])
    for name in protokoll.get("ruhe_nicht_gemessen", []):
        zeilen.append([band, name, "", "", "", "", "", "not measured"])
    return zeilen


def ruhe_ergebnis(b) -> str:
    """Bewertung einer Zeile aus Empfang oder Bereitschaft."""
    if b.grenze_dbm is None:
        return "no limit on record"
    if b.eingehalten:
        return "OK"
    return "NOT PROVEN (receiver not sensitive enough)" if b.messgrenze else "EXCEEDED"


class PruefplatzDialog(QDialog):
    def __init__(self, e: Einstellungen, speichern=None, parent=None):
        super().__init__(parent)
        self.e = e
        self._speichern = speichern
        self.ergebnisse = []
        self._faden: threading.Thread | None = None
        self._abbruch = threading.Event()
        self._bote = _Bote()
        self._bote.meldung.connect(self._melden)
        self._bote.fertig.connect(self._fertig)
        self.setWindowTitle("Test bench (lab mode)")
        lay = QVBoxLayout(self)
        warnung = QLabel("<b>Transmit via cable with attenuation into the measuring receiver only – no antenna.</b> "
                         "The receiver must not overload: start with enough attenuation (e.g. 30 dB) and low gain.")
        warnung.setWordWrap(True)
        warnung.setStyleSheet("color:#b00020")
        lay.addWidget(warnung)
        self.ausserhalb = QLabel("")
        self.ausserhalb.setWordWrap(True)
        self.ausserhalb.setStyleSheet("color:black; background:#ffb300; font-weight:bold; padding:4px")
        self.ausserhalb.setVisible(False)
        lay.addWidget(self.ausserhalb)

        form = QFormLayout()
        self.sender = QComboBox()
        self.empfaenger = QComboBox()
        for g in e.geraete:
            art = g.kennung.split(":", 1)[0]
            if art not in BEREICH_HZ:          # SDR, die senden und als Messempfänger dienen können
                continue
            self.sender.addItem(f"{g.name or art} – {g.kennung}", g.kennung)
            self.empfaenger.addItem(f"{g.name or art} – {g.kennung}", g.kennung)
        if self.empfaenger.count() > 1:
            self.empfaenger.setCurrentIndex(1)
        form.addRow("Device under test (transmitter)", self.sender)
        form.addRow("Measuring receiver", self.empfaenger)
        self.pep = QDoubleSpinBox()
        self.pep.setRange(-40.0, 63.0)
        self.pep.setDecimals(1)
        self.pep.setSuffix(" dBm")
        self.pep.setValue(10.0)
        self.pep.setToolTip("Output power (PEP) of the device under test at its antenna connector, with the filter "
                            "and accessories used on air – measure it with a power meter. For low power the absolute "
                            "limits apply (e.g. −36 dBm in Germany), so the power must be known.")
        form.addRow("Output power (PEP)", self.pep)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("e.g. 2 m band pass, low pass 30 MHz – empty: none")
        form.addRow("Filter / accessories", self.filter)
        self.einmessen = QCheckBox("Calibrate I/Q and LO correction per band (HackRF)")
        self.einmessen.setChecked(True)
        form.addRow("", self.einmessen)
        self.ruhe = QCheckBox("Also measure receive and standby (transmitter off)")
        self.ruhe.setChecked(True)
        self.ruhe.setToolTip("Measures what the device under test emits at its antenna connector while it receives and while "
                             "it is idle: at the LO frequency, its harmonics and nearby in the band. Other frequencies are "
                             "not searched.")
        form.addRow("", self.ruhe)
        lay.addLayout(form)

        lay.addWidget(QLabel("Bands"))
        self.baender = QListWidget()
        self.baender.setMaximumHeight(62)
        self.baender.setFlow(QListWidget.Flow.LeftToRight)
        self.baender.setWrapping(True)
        lay.addWidget(self.baender)
        self.sender.currentIndexChanged.connect(self._baender_fuellen)
        self._baender_fuellen()

        knoepfe = QHBoxLayout()
        self.start = QPushButton("Start measurement")
        self.start.clicked.connect(self._starten)
        self.stopp = QPushButton("Stop")
        self.stopp.setEnabled(False)
        self.stopp.clicked.connect(self._abbruch.set)
        self.sichern = QPushButton("Save results to the device")
        self.sichern.setEnabled(False)
        self.sichern.setToolTip("Stores the measurement report per band and the calibrated corrections. "
                                "Release the bands afterwards under Settings → Devices → Release.")
        self.sichern.clicked.connect(self._sichern)
        schliessen = QPushButton("Close")
        schliessen.clicked.connect(self.reject)
        for k in (self.start, self.stopp, self.sichern):
            knoepfe.addWidget(k)
        knoepfe.addStretch(1)
        knoepfe.addWidget(schliessen)
        lay.addLayout(knoepfe)

        self.tabelle = QTableWidget(0, 8)
        self.tabelle.setHorizontalHeaderLabels(["Band", "Unwanted emission", "Frequency [MHz]", "Level [dBc]",
                                                "Level [dBm]", "Limit [dBm]", "Margin [dB]", "Result"])
        self.tabelle.verticalHeader().hide()
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setWordWrap(False)
        for i in range(8):
            self.tabelle.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.tabelle.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.tabelle, 1)
        self.verlauf = QPlainTextEdit()
        self.verlauf.setReadOnly(True)
        self.verlauf.setMaximumHeight(110)
        lay.addWidget(self.verlauf)
        self.regel = QLabel(f"Limits: {freigabe.REGELWERK_NAME[freigabe.regelwerk()]} "
                            "(see docs/grenzwerte-nebenaussendungen.md)")
        lay.addWidget(self.regel)
        self.resize(1000, 760)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def _baender_fuellen(self) -> None:
        self.baender.clear()
        kennung = self.sender.currentData() or ""
        von, bis = BEREICH_HZ.get(kennung.split(":", 1)[0], (0.0, 1e12))
        for a, b, n in sicherheit.baender_der_region():
            if a >= von and b <= bis:
                item = QListWidgetItem(n)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
                self.baender.addItem(item)

    def gewaehlte_baender(self) -> list[str]:
        return [self.baender.item(i).text() for i in range(self.baender.count())
                if self.baender.item(i).checkState() == Qt.CheckState.Checked]

    def _melden(self, text: str) -> None:
        from hamtoolbox import pruefplatz
        self.verlauf.appendPlainText(text)
        if text.startswith(pruefplatz.WARNUNG_AUSSERHALB):
            import re
            f = re.search(r"\(([^)]*MHz)\)", text)
            self.ausserhalb.setText(f"⚠ Measuring receiver tuned outside the amateur bands{f' (' + f.group(1) + ')' if f else ''} "
                                    "to measure a harmonic – receive only, via cable. The transmitter stays inside the band.")
            self.ausserhalb.setVisible(True)
        elif text == pruefplatz.WIEDER_IM_BAND:
            self.ausserhalb.setVisible(False)

    def _starten(self) -> None:
        from hamtoolbox import pruefplatz
        tx_k, rx_k = self.sender.currentData(), self.empfaenger.currentData()
        baender = self.gewaehlte_baender()
        if not tx_k or not rx_k or tx_k == rx_k:
            QMessageBox.warning(self, "Test bench", "Choose a device under test and a different measuring receiver.")
            return
        if not baender:
            QMessageBox.warning(self, "Test bench", "Choose at least one band.")
            return
        if not sicherheit.FREIGABE.labor:
            QMessageBox.warning(self, "Test bench", "The test bench works in lab mode only.")
            return
        antwort = QMessageBox.question(
            self, "Test bench",
            f"Transmit a continuous tone on {', '.join(baender)} (at most 60 s per band)?<br><br>"
            "Confirm: the transmitter is connected <b>via cable with attenuation</b> to the measuring receiver, "
            "no antenna is connected.<br><br>"
            "<b>Warning:</b> to measure harmonics, the measuring receiver is also tuned <b>outside the amateur "
            "bands</b> (receive only). The transmitter stays inside the band.")
        if antwort != QMessageBox.StandardButton.Yes:
            return
        einst_tx, einst_rx = self.e.geraet(tx_k), self.e.geraet(rx_k)
        try:
            tx = geraete.erzeuge(tx_k, einst_tx.ppm, dict(einst_tx.verstaerkung))
            rx = geraete.erzeuge(rx_k, einst_rx.ppm, dict(einst_rx.verstaerkung))
        except Exception as exc:                   # noqa: BLE001
            QMessageBox.warning(self, "Test bench", f"Devices could not be opened: {exc}")
            return
        e = pruefplatz.Einstellung(baender, float(self.pep.value()), self.filter.text().strip(),
                                   self.einmessen.isChecked(), ruhe=self.ruhe.isChecked())
        self._abbruch.clear()
        self.ergebnisse = []
        self.tabelle.setRowCount(0)
        self.start.setEnabled(False)
        self.sichern.setEnabled(False)
        self.stopp.setEnabled(True)
        self._tx_kennung = tx_k
        platz = pruefplatz.Pruefplatz(tx, rx, tx_k, rx_k, melde=self._bote.meldung.emit, abbruch=self._abbruch)

        def lauf():
            erg = []
            try:
                erg = platz.alle(e)
            except Exception as exc:               # noqa: BLE001 – im Dialog melden
                self._bote.meldung.emit(f"Error: {exc}")
            finally:
                for d in (tx, rx):
                    try:
                        d.schliessen()
                    except Exception:              # noqa: BLE001
                        pass
                self._bote.fertig.emit(erg)

        self._faden = threading.Thread(target=lauf, daemon=True)
        self._faden.start()

    def _fertig(self, erg) -> None:
        self.ergebnisse = [x for x in erg if not x.fehler]
        self.start.setEnabled(True)
        self.stopp.setEnabled(False)
        self.sichern.setEnabled(bool(self.ergebnisse))
        self.ausserhalb.setVisible(False)
        self.zeige(erg)
        self._melden("Done." if self.ergebnisse else "No usable result.")

    def zeige(self, erg) -> None:
        werk = freigabe.regelwerk()
        for x in erg:
            zeilen = ergebnis_zeilen(x.band, x.protokoll, werk) if not x.fehler else \
                [[x.band, "", "", "", "", "", "", f"ERROR: {x.fehler}"]]
            for z in zeilen:
                r = self.tabelle.rowCount()
                self.tabelle.insertRow(r)
                for i, t in enumerate(z):
                    item = QTableWidgetItem(t)
                    if i == 7 and (t.startswith(("EXCEEDED", "NOT PROVEN", "ERROR"))):
                        item.setForeground(Qt.GlobalColor.red)
                    self.tabelle.setItem(r, i, item)

    def uebernehmen(self) -> None:
        """Protokolle und Korrekturen in den Geräteeintrag schreiben (eine neue Messung hebt die Freigabe auf)."""
        g = self.e.geraet(self._tx_kennung)
        for x in self.ergebnisse:
            g.freigabe[x.band] = dict(x.protokoll, freigegeben=False)
            for schluessel, wert in (("iq_baender", x.korrektur.get("iq")), ("lo_baender", x.korrektur.get("lo"))):
                baender = dict(g.verstaerkung.get(schluessel, {}))
                if wert:
                    baender[x.band] = wert
                else:
                    baender.pop(x.band, None)
                if baender:
                    g.verstaerkung[schluessel] = baender
                else:
                    g.verstaerkung.pop(schluessel, None)

    def _sichern(self) -> None:
        self.uebernehmen()
        if self._speichern:
            self._speichern()
        self.sichern.setEnabled(False)
        QMessageBox.information(self, "Test bench",
                                "Saved. Release the bands for normal operation under Settings → Devices → Release.")

    def reject(self) -> None:
        self._abbruch.set()
        if self._faden and self._faden.is_alive():
            self._faden.join(timeout=5)
        super().reject()
