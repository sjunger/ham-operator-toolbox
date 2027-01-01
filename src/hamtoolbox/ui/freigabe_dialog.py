"""Einstellungen → Geräte → Release: Freigabe je Band mit Messprotokoll (Prüfplatz oder eigene Messung von Hand).
Die App bewertet das Protokoll gegen die Grenzwerte; freigeben kann der Nutzer nur mit Messwerten, und bei
überschrittenen Grenzwerten erst nach ausdrücklicher Bestätigung (Verantwortung beim Inhaber der Genehmigung)."""

from __future__ import annotations

import copy
import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from hamtoolbox.geraete import freigabe, sicherheit


def _einstellung_text(v: dict) -> str:
    return ", ".join(f"{k}={w}" for k, w in v.items())


def _einstellung_aus(text: str) -> dict:
    aus = {}
    for teil in text.split(","):
        if "=" in teil:
            k, w = (x.strip() for x in teil.split("=", 1))
            try:
                aus[k] = int(w)
            except ValueError:
                try:
                    aus[k] = float(w)
                except ValueError:
                    pass
    return aus


class ProtokollDialog(QDialog):
    """Messprotokoll eines Bands ansehen oder von Hand eintragen; Bewertung gegen die Grenzwerte läuft mit."""

    def __init__(self, band: str, protokoll: dict, parent=None):
        super().__init__(parent)
        self.band = band
        self.setWindowTitle(f"Measurement report – {band}")
        p = protokoll
        self._quelle, self._datum, self._rest = p.get("quelle", "manual"), p.get("datum"), p
        self._bereit = False
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.pep = QDoubleSpinBox()
        self.pep.setRange(-40.0, 63.0)
        self.pep.setDecimals(1)
        self.pep.setSuffix(" dBm")
        self.pep.setValue(float(p.get("pep_dbm", 10.0)))
        self.pep.setToolTip("Output power (PEP) at the antenna connector, with filter and accessories")
        form.addRow("Output power (PEP)", self.pep)
        self.einstellung = QLineEdit(_einstellung_text(p.get("einstellung", {})))
        self.einstellung.setPlaceholderText("e.g. txvga=20")
        self.einstellung.setToolTip("Transmit gain at the measurement. On air it may not be higher.")
        form.addRow("Transmit setting", self.einstellung)
        self.filter = QLineEdit(p.get("filter", ""))
        form.addRow("Filter / accessories", self.filter)
        self.empfaenger = QLineEdit(p.get("messempfaenger", ""))
        self.empfaenger.setPlaceholderText("e.g. spectrum analyzer, second HackRF")
        form.addRow("Measuring instrument", self.empfaenger)
        self.bemerkung = QLineEdit(p.get("bemerkung", ""))
        form.addRow("Remark", self.bemerkung)
        quelle = p.get("quelle", "manual")
        form.addRow("Source", QLabel(f"{'test bench' if quelle == 'test bench' else 'entered by hand'}, "
                                     f"{p.get('datum', datetime.date.today().isoformat())}"))
        lay.addLayout(form)

        self.tabelle = QTableWidget(0, 7)
        self.tabelle.setHorizontalHeaderLabels(["Unwanted emission", "Frequency [MHz]", "Level [dBc]",
                                                "Below meas. limit", "Limit [dBm]", "Margin [dB]", "Result"])
        self.tabelle.verticalHeader().hide()
        self.tabelle.setWordWrap(False)
        for i in range(7):
            self.tabelle.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.tabelle.horizontalHeader().setStretchLastSection(True)
        for a in p.get("anteile", []):
            self._zeile(a)
        self.tabelle.itemChanged.connect(lambda _i: self._bewerten())
        self.pep.valueChanged.connect(lambda _v: self._bewerten())
        lay.addWidget(self.tabelle, 1)
        if p.get("nicht_gemessen"):
            lay.addWidget(QLabel("Not measured (beyond the measuring receiver): " + ", ".join(p["nicht_gemessen"])))
        if p.get("ruhe"):
            bew = freigabe.bewerte_ruhe(p)
            zu_hoch = [b for b in bew if not b.eingehalten]
            ruhe = QLabel("Receive and standby: " + (
                "\n".join(f"{'NOT PROVEN' if b.messgrenze else 'EXCEEDED'} – {b.name}, {b.f_hz / 1e6:.3f} MHz, "
                          f"{b.pegel_dbm:+.1f} dBm (limit {b.grenze_dbm:+.1f} dBm)"
                          for b in zu_hoch) if zu_hoch else
                "no limit on record" if all(b.grenze_dbm is None for b in bew) else "OK"))
            ruhe.setWordWrap(True)
            if zu_hoch:
                ruhe.setStyleSheet("color:#b00020")
            lay.addWidget(ruhe)
        zeile = QHBoxLayout()
        neu = QPushButton("Add emission")
        neu.clicked.connect(lambda: self._zeile({"name": "Harmonic 2f", "f_hz": 0.0, "dbc": -60.0}))
        weg = QPushButton("Remove emission")
        weg.clicked.connect(lambda: self.tabelle.removeRow(self.tabelle.currentRow()) or self._bewerten())
        zeile.addWidget(neu)
        zeile.addWidget(weg)
        zeile.addStretch(1)
        zeile.addWidget(QLabel(f"Limits: {freigabe.REGELWERK_NAME[freigabe.regelwerk()]}"))
        lay.addLayout(zeile)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self._bereit = True
        self._bewerten()
        self.resize(860, 480)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def _zeile(self, a: dict) -> None:
        self.tabelle.blockSignals(True)
        r = self.tabelle.rowCount()
        self.tabelle.insertRow(r)
        self.tabelle.setItem(r, 0, QTableWidgetItem(str(a.get("name", ""))))
        self.tabelle.setItem(r, 1, QTableWidgetItem(f"{float(a.get('f_hz', 0.0)) / 1e6:.6f}"))
        self.tabelle.setItem(r, 2, QTableWidgetItem(f"{float(a.get('dbc', 0.0)):.1f}"))
        grenze = QTableWidgetItem()
        grenze.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        grenze.setCheckState(Qt.CheckState.Checked if a.get("messgrenze") else Qt.CheckState.Unchecked)
        self.tabelle.setItem(r, 3, grenze)
        for i in (4, 5, 6):
            item = QTableWidgetItem("")
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tabelle.setItem(r, i, item)
        self.tabelle.blockSignals(False)
        self._bewerten()

    def anteile(self) -> list[dict]:
        aus = []
        for r in range(self.tabelle.rowCount()):
            try:
                f = float(self.tabelle.item(r, 1).text()) * 1e6
                dbc = float(self.tabelle.item(r, 2).text())
            except (ValueError, AttributeError):
                continue
            aus.append({"name": self.tabelle.item(r, 0).text().strip(), "f_hz": round(f), "dbc": dbc,
                        "messgrenze": self.tabelle.item(r, 3).checkState() == Qt.CheckState.Checked})
        return aus

    def _bewerten(self) -> None:
        if not self._bereit:
            return
        p = self.protokoll()
        bew = {(b.name, round(b.f_hz)): b for b in freigabe.bewerte(p, self.band)}
        self.tabelle.blockSignals(True)
        for r in range(self.tabelle.rowCount()):
            try:
                key = (self.tabelle.item(r, 0).text().strip(), round(float(self.tabelle.item(r, 1).text()) * 1e6))
            except (ValueError, AttributeError):
                key = None
            b = bew.get(key)
            texte = ("", "", "invalid") if b is None else (
                "–" if b.grenze_dbm is None else f"{b.grenze_dbm:+.1f}",
                "–" if b.reserve_db is None else f"{b.reserve_db:+.1f}", "OK" if b.eingehalten else "EXCEEDED")
            for i, t in zip((4, 5, 6), texte, strict=True):
                self.tabelle.item(r, i).setText(t)
                self.tabelle.item(r, i).setForeground(Qt.GlobalColor.red if t in ("EXCEEDED", "invalid")
                                                      else self.palette().text().color())
        self.tabelle.blockSignals(False)

    def protokoll(self) -> dict:
        p = {k: v for k, v in self._rest.items() if k not in ("anteile",)}
        p.update({"pep_dbm": float(self.pep.value()), "einstellung": _einstellung_aus(self.einstellung.text()),
                  "filter": self.filter.text().strip(), "messempfaenger": self.empfaenger.text().strip(),
                  "bemerkung": self.bemerkung.text().strip(), "anteile": self.anteile(), "quelle": self._quelle,
                  "datum": self._datum or datetime.date.today().isoformat()})
        p.setdefault("f_hz", round(freigabe.sendefrequenz(self.band)))
        return p


class FreigabeDialog(QDialog):
    """Freigabe je Band eines Geräts: Messprotokoll, Bewertung, Haken „Released“."""

    def __init__(self, name: str, freigaben: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Release for normal operation – {name}")
        self.freigaben = copy.deepcopy(freigaben)
        lay = QVBoxLayout(self)
        hinweis = QLabel("Without a release this device transmits in lab mode via cable only. A release needs a "
                         "measurement report (Lab → Test bench, or your own measurement entered by hand). You are "
                         "responsible as the license holder; HAM Operator Toolbox only shows whether the limits are met.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        self.tabelle = QTableWidget(0, 5)
        self.tabelle.setHorizontalHeaderLabels(["Band", "Measured", "Limits", "Released", "Report"])
        self.tabelle.verticalHeader().hide()
        self.tabelle.setWordWrap(False)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        for i in range(5):
            self.tabelle.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.tabelle.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.tabelle, 1)
        zeile = QHBoxLayout()
        self.neues_band = QComboBox()
        zeile.addWidget(QLabel("Enter a measurement by hand for"))
        zeile.addWidget(self.neues_band)
        neu = QPushButton("Add …")
        neu.clicked.connect(self._neu)
        zeile.addWidget(neu)
        zeile.addStretch(1)
        lay.addLayout(zeile)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self._fuellen()
        self.resize(640, 420)

    def _baender(self) -> list[str]:
        return [n for _a, _b, n in sicherheit.baender_der_region()]

    def _fuellen(self) -> None:
        reihenfolge = self._baender()
        self.tabelle.setRowCount(0)
        for band in sorted(self.freigaben, key=lambda b: reihenfolge.index(b) if b in reihenfolge else 99):
            p = self.freigaben[band]
            r = self.tabelle.rowCount()
            self.tabelle.insertRow(r)
            self.tabelle.setItem(r, 0, QTableWidgetItem(band))
            quelle = "test bench" if p.get("quelle") == "test bench" else "by hand"
            self.tabelle.setItem(r, 1, QTableWidgetItem(f"{p.get('datum', '')}, {quelle}"))
            ok = freigabe.eingehalten(p, band)
            grenzen = QTableWidgetItem("met" if ok else ("no values" if not p.get("anteile") else "EXCEEDED"))
            if not ok:
                grenzen.setForeground(Qt.GlobalColor.red)
            self.tabelle.setItem(r, 2, grenzen)
            haken = QCheckBox()
            haken.setChecked(bool(p.get("freigegeben")))
            haken.setEnabled(bool(p.get("anteile")))
            haken.toggled.connect(lambda an, b=band, h=haken: self._freigeben(b, an, h))
            self.tabelle.setCellWidget(r, 3, haken)
            knopf = QToolButton()
            knopf.setText("Show / edit …")
            knopf.clicked.connect(lambda _=False, b=band: self._bearbeiten(b))
            self.tabelle.setCellWidget(r, 4, knopf)
        self.neues_band.clear()
        self.neues_band.addItems([b for b in reihenfolge if b not in self.freigaben])

    def _freigeben(self, band: str, an: bool, haken: QCheckBox) -> None:
        p = self.freigaben[band]
        if an and not freigabe.eingehalten(p, band):
            antwort = QMessageBox.warning(
                self, "Release",
                f"<b>The measured values on {band} exceed the limits for unwanted emissions.</b><br><br>"
                "Release anyway? You are responsible as the license holder.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if antwort != QMessageBox.StandardButton.Yes:
                haken.blockSignals(True)
                haken.setChecked(False)
                haken.blockSignals(False)
                return
        p["freigegeben"] = an
        if an:
            p["freigegeben_am"] = datetime.date.today().isoformat()

    def _bearbeiten(self, band: str) -> None:
        d = ProtokollDialog(band, self.freigaben[band], self)
        if d.exec():
            neu = d.protokoll()
            neu["freigegeben"] = False          # geänderte Messwerte: neu freigeben
            self.freigaben[band] = neu
            self._fuellen()

    def _neu(self) -> None:
        band = self.neues_band.currentText()
        if not band:
            return
        d = ProtokollDialog(band, {"quelle": "manual", "f_hz": round(freigabe.sendefrequenz(band)), "anteile": [
            {"name": "Harmonic 2f", "f_hz": 0.0, "dbc": -60.0}]}, self)
        if d.exec():
            p = d.protokoll()
            p["freigegeben"] = False
            self.freigaben[band] = p
            self._fuellen()


class FreigabeZelle(QWidget):
    """Zelle „Release“ der Gerätetabelle: freigegebene Bänder und Knopf zum Dialog."""

    def __init__(self, name: str, freigaben: dict, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.name = name
        self.freigaben = copy.deepcopy(freigaben or {})
        self.knopf = QToolButton()
        self.knopf.clicked.connect(self._oeffnen)
        lay.addWidget(self.knopf)
        self._beschriften()

    def freigegeben(self) -> list[str]:
        return [b for b, p in self.freigaben.items() if p.get("freigegeben")]

    def _beschriften(self) -> None:
        f = self.freigegeben()
        self.knopf.setText(", ".join(f) if 0 < len(f) <= 2 else (f"{len(f)} bands" if f else "lab only …"))
        self.knopf.setToolTip("Released for normal operation: " + (", ".join(f) if f else "no band – lab mode only"))

    def _oeffnen(self) -> None:
        d = FreigabeDialog(self.name, self.freigaben, self)
        if d.exec():
            self.freigaben = d.freigaben
            self._beschriften()
