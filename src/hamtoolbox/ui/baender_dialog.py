"""Einstellungen → Bänder und Betriebsarten: Einträge der Bandtabelle hinzufügen, ändern, entfernen.

Jeder Eintrag wird geprüft: Betriebsart bekannt, Dial und belegter Audiobereich ganz in einem Amateurfunkband
(sonst nicht speicherbar), dazu Bandplan und Genehmigungsklasse (wie in der Bandauswahl: „nicht angeboten“ bzw.
„nur Empfang“). Gespeichert wird in die Benutzertabelle `baender.toml` (mit Sicherung `.bak`); gelöschte
Einträge der Vorlage werden gemerkt und kommen mit einer neueren Vorlage nicht zurück."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from hamtoolbox.dienste import baender as bd
from hamtoolbox.dienste.baender import Band

FARBE = {"fehler": "#b00020", "aus": "#9e9e9e", "empfang": "#e65100", "ok": ""}
TEXT = {"fehler": "Fehler", "aus": "nicht angeboten", "empfang": "nur Empfang", "ok": "Senden möglich"}


def _mhz_feld(wert_hz: int, maximum: float = 100_000.0) -> QDoubleSpinBox:
    f = QDoubleSpinBox()
    f.setDecimals(6)
    f.setRange(0.0, maximum)
    f.setSingleStep(0.001)
    f.setSuffix(" MHz")
    f.setValue(wert_hz / 1e6)
    return f


class EintragDialog(QDialog):
    """Einen Eintrag bearbeiten; die Bewertung erscheint sofort."""

    def __init__(self, b: Band | None, namen: list[str], modi: list[str], vergeben: set[str], klasse: str,
                 contest: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Eintrag der Bandtabelle")
        self.vergeben, self.klasse, self.contest = vergeben, klasse, contest
        b = b or Band("20 m", "FT8", 14_074_000)
        f = QFormLayout(self)
        self.name = QComboBox()
        self.name.setEditable(True)
        self.name.addItems(namen)
        self.name.setCurrentText(b.name)
        self.modus = QComboBox()
        self.modus.setEditable(True)
        self.modus.addItems(modi)
        self.modus.setCurrentText(b.modus)
        self.dial = _mhz_feld(b.dial_hz)
        self.experimentell = QCheckBox("experimentell (Hinweis vor dem Senden)")
        self.experimentell.setChecked(b.experimentell)
        self.lo = _mhz_feld(b.lo_hz)
        self.lo.setSpecialValueText("kein Konverter")
        self.versatz = _mhz_feld(b.sende_versatz_hz)
        self.versatz.setSpecialValueText("keiner")
        self.bake = _mhz_feld(b.bake_hz)
        self.bake.setSpecialValueText("keine")
        self.hinweis = QLineEdit(b.hinweis)
        self.laender = QLineEdit(" ".join(b.laender))
        self.laender.setPlaceholderText("leer = international; sonst z. B. DL LX oder EU (Präfix laut Rufzeichen, Kontinent)")
        self.ausnahme = QLineEdit(b.bandplan_ausnahme)
        self.ausnahme.setPlaceholderText("nur bei etablierter Nutzung außerhalb des Bandplans (Begründung)")
        f.addRow("Band", self.name)
        f.addRow("Betriebsart", self.modus)
        f.addRow("Dial (USB)", self.dial)
        f.addRow("", self.experimentell)
        f.addRow("Konverter-Oszillator", self.lo)
        f.addRow("Sendeversatz (Satellit)", self.versatz)
        f.addRow("Bake zur Nachführung", self.bake)
        f.addRow("Hinweis", self.hinweis)
        f.addRow("Nur in Ländern", self.laender)
        f.addRow("Bandplan-Ausnahme", self.ausnahme)
        self.bewertung = QLabel("")
        self.bewertung.setWordWrap(True)
        f.addRow("Prüfung", self.bewertung)
        self.knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.knoepfe.accepted.connect(self.accept)
        self.knoepfe.rejected.connect(self.reject)
        f.addRow(self.knoepfe)
        for w in (self.name, self.modus):
            w.currentTextChanged.connect(self._pruefen)
        for w in (self.dial, self.lo, self.versatz, self.bake):
            w.valueChanged.connect(self._pruefen)
        self.ausnahme.textChanged.connect(self._pruefen)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)
        self._pruefen()

    def band(self) -> Band:
        modus = self.modus.currentText().strip().upper()
        return Band(self.name.currentText().strip(), modus, int(round(self.dial.value() * 1e6)),
                    self.experimentell.isChecked(), int(round(self.lo.value() * 1e6)), self.hinweis.text().strip(),
                    int(round(self.versatz.value() * 1e6)), int(round(self.bake.value() * 1e6)),
                    self.ausnahme.text().strip(),
                    tuple(x.strip().upper() for x in self.laender.text().replace(",", " ").split() if x.strip()))

    def _pruefen(self) -> None:
        b = self.band()
        if not b.name:
            stufe, grund = "fehler", "Bandname fehlt"
        elif b.schluessel in self.vergeben:
            stufe, grund = "fehler", f"{b.name} {b.modus} gibt es schon"
        else:
            stufe, grund = bd.pruefen(b, self.klasse, self.contest)
        self.bewertung.setText(TEXT[stufe] + (f": {grund}" if grund else ""))
        self.bewertung.setStyleSheet(f"color:{FARBE[stufe]}" if FARBE[stufe] else "")
        self.knoepfe.button(QDialogButtonBox.StandardButton.Ok).setEnabled(stufe != "fehler")


class BaenderDialog(QDialog):
    def __init__(self, baender: list[Band], klasse: str = "A", contest: bool = False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bänder und Betriebsarten")
        self.resize(980, 600)
        self.klasse, self.contest = klasse, contest
        self.baender = list(baender)
        self.entfernt: list[str] = []
        self.geaendert = False
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        oben.addWidget(QLabel("Betriebsart"))
        self.filter = QComboBox()
        self.filter.currentIndexChanged.connect(self._fuellen)
        oben.addWidget(self.filter)
        oben.addStretch(1)
        self.zahl = QLabel("")
        oben.addWidget(self.zahl)
        lay.addLayout(oben)
        self.tabelle = QTableWidget(0, 6)
        self.tabelle.setHorizontalHeaderLabels(["Band", "Betriebsart", "Dial MHz", "Länder",
                                                f"Prüfung (Klasse {klasse})", "Hinweis"])
        self.tabelle.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.tabelle.verticalHeader().hide()
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.cellDoubleClicked.connect(lambda *_: self._aendern())
        lay.addWidget(self.tabelle, 1)
        knoepfe = QHBoxLayout()
        for text, fn in (("Hinzufügen …", self._hinzufuegen), ("Ändern …", self._aendern),
                         ("Kopieren …", self._kopieren), ("Entfernen", self._entfernen),
                         ("Vorlage wiederherstellen …", self._vorlage)):
            k = QPushButton(text)
            k.clicked.connect(fn)
            knoepfe.addWidget(k)
        knoepfe.addStretch(1)
        lay.addLayout(knoepfe)
        hinweis = QLabel("Gespeichert wird in die eigene Bandtabelle (baender.toml im Konfigurationsordner, vorher "
                         "Sicherung baender.toml.bak). Eigene Kommentare in der Datei gehen dabei verloren.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._speichern)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._filter_fuellen()

    # ------------------------------------------------------------------------------------------- Anzeige
    def _filter_fuellen(self) -> None:
        from hamtoolbox.ui.kopfleiste import familie
        alt = self.filter.currentText()
        self.filter.blockSignals(True)
        self.filter.clear()
        self.filter.addItem("alle")
        self.filter.addItems(sorted({familie(b.modus) for b in self.baender}))
        i = self.filter.findText(alt)
        self.filter.setCurrentIndex(i if i >= 0 else 0)
        self.filter.blockSignals(False)
        self._fuellen()

    def _fuellen(self) -> None:
        from hamtoolbox.ui.kopfleiste import familie
        fam = self.filter.currentText()
        self.tabelle.setRowCount(0)
        for i, b in sorted(enumerate(self.baender), key=lambda x: (x[1].dial_hz, x[1].name)):
            if fam not in ("", "alle") and familie(b.modus) != fam:
                continue
            stufe, grund = bd.pruefen(b, self.klasse, self.contest)
            r = self.tabelle.rowCount()
            self.tabelle.insertRow(r)
            werte = (b.name, b.modus, f"{b.dial_hz / 1e6:.6f}", " ".join(b.laender) or "international",
                     TEXT[stufe] + (f" – {grund}" if grund else ""), b.hinweis)
            for k, w in enumerate(werte):
                z = QTableWidgetItem(w)
                z.setData(Qt.ItemDataRole.UserRole, i)
                if k == 4 and FARBE[stufe]:
                    z.setForeground(QColor(FARBE[stufe]))
                if k == 2:
                    z.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tabelle.setItem(r, k, z)
        self.tabelle.resizeColumnsToContents()
        self.zahl.setText(f"{self.tabelle.rowCount()} von {len(self.baender)} Einträgen")

    def _gewaehlt(self) -> list[int]:
        return sorted({self.tabelle.item(x.row(), 0).data(Qt.ItemDataRole.UserRole)
                       for x in self.tabelle.selectedIndexes()})

    # ----------------------------------------------------------------------------------------- Bearbeiten
    def _dialog(self, b: Band | None, ausser: str = "") -> Band | None:
        namen = list(dict.fromkeys(x.name for x in self.baender))
        modi = sorted({x.modus for x in self.baender} | {"JS8", "FT8", "FT4", "PSK31", "RTTY", "CW"})
        vergeben = {x.schluessel for x in self.baender} - {ausser}
        d = EintragDialog(b, namen, modi, vergeben, self.klasse, self.contest, self)
        return d.band() if d.exec() else None

    def _einordnen(self, neu: Band) -> None:
        """Hinter den letzten Eintrag desselben Bands, sonst ans Ende."""
        pos = max((i for i, x in enumerate(self.baender) if x.name == neu.name), default=len(self.baender) - 1)
        self.baender.insert(pos + 1, neu)

    def _hinzufuegen(self) -> None:
        g = self._gewaehlt()
        vorlage = replace(self.baender[g[0]], hinweis="", bandplan_ausnahme="") if g else None
        neu = self._dialog(vorlage)
        if neu:
            self._einordnen(neu)
            self.geaendert = True
            self._filter_fuellen()

    def _kopieren(self) -> None:
        g = self._gewaehlt()
        if g:
            neu = self._dialog(self.baender[g[0]])
            if neu:
                self._einordnen(neu)
                self.geaendert = True
                self._filter_fuellen()

    def _aendern(self) -> None:
        g = self._gewaehlt()
        if not g:
            return
        alt = self.baender[g[0]]
        neu = self._dialog(alt, ausser=alt.schluessel)
        if neu:
            self.baender[g[0]] = neu
            if neu.schluessel != alt.schluessel:
                self.entfernt.append(alt.schluessel)
            self.geaendert = True
            self._filter_fuellen()

    def _entfernen(self) -> None:
        g = self._gewaehlt()
        if not g:
            return
        if len(g) >= len(self.baender):
            QMessageBox.information(self, "Bänder", "Mindestens ein Eintrag muss bleiben.")
            return
        for i in reversed(g):
            self.entfernt.append(self.baender.pop(i).schluessel)
        self.geaendert = True
        self._filter_fuellen()

    def _vorlage(self) -> None:
        """Fehlende Einträge der Vorlage wieder aufnehmen oder ganz auf die Vorlage zurücksetzen."""
        vorlage = bd.lade_text(bd.vorlage_text())
        da = {b.schluessel for b in self.baender}
        fehlend = [b for b in vorlage if b.schluessel not in da]
        box = QMessageBox(self)
        box.setWindowTitle("Vorlage wiederherstellen")
        box.setText(f"{len(fehlend)} Einträge der Vorlage fehlen in der eigenen Tabelle.")
        ergaenzen = box.addButton("Fehlende ergänzen", QMessageBox.ButtonRole.AcceptRole)
        alles = box.addButton("Alles auf die Vorlage zurücksetzen", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is ergaenzen:
            for b in fehlend:
                self._einordnen(b)
        elif box.clickedButton() is alles:
            self.baender = vorlage
        else:
            return
        self.entfernt = []
        self.geaendert = True
        self._filter_fuellen()

    def _speichern(self) -> None:
        if not self.geaendert:
            self.accept()
            return
        try:
            bd.speichern(self.baender, self.entfernt)
        except (OSError, bd.BandFehler) as exc:
            QMessageBox.warning(self, "Bänder", f"Speichern nicht möglich: {exc}")
            return
        self.accept()
