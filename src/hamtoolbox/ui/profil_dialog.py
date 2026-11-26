"""Profile verwalten: Stationsprofile (Rufzeichen, eigenes Log) umbenennen und löschen; Ausrüstungsprofile (Anlage,
Antenne, Leistung, Sendegerät) bearbeiten, umbenennen und löschen. Gewechselt wird im Menü Profile."""

from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGroupBox, QHBoxLayout,
                               QInputDialog, QLineEdit, QListWidget, QMessageBox, QPushButton, QVBoxLayout, QFormLayout,
                               QLabel)

from hamtoolbox.dienste import profile as pm


class ProfilDialog(QDialog):
    def __init__(self, e, sender: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.e = e
        self.setWindowTitle("Profile verwalten")
        self.resize(760, 520)
        lay = QHBoxLayout(self)

        g1 = QGroupBox("Stationsprofile (Rufzeichen, eigenes Log)")
        l1 = QVBoxLayout(g1)
        self.stationen = QListWidget()
        l1.addWidget(self.stationen)
        self.station_info = QLabel("")
        self.station_info.setWordWrap(True)
        self.station_info.setStyleSheet("color: gray")
        l1.addWidget(self.station_info)
        k1 = QHBoxLayout()
        for text, fn in (("Umbenennen …", self._station_umbenennen), ("Löschen", self._station_loeschen)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            k1.addWidget(b)
        l1.addLayout(k1)
        lay.addWidget(g1, 1)

        g2 = QGroupBox("Ausrüstungsprofile")
        l2 = QVBoxLayout(g2)
        self.ausruestung = QListWidget()
        l2.addWidget(self.ausruestung)
        f = QFormLayout()
        self.anlage = QLineEdit()
        self.antenne = QLineEdit()
        self.leistung = QDoubleSpinBox()
        self.leistung.setRange(0, 1500)
        self.leistung.setSuffix(" W")
        self.sender = QComboBox()
        self.sender.addItem("– unverändert –", "")
        for kennung, name in sender:
            self.sender.addItem(name, kennung)
        f.addRow("Anlage (MY_RIG)", self.anlage)
        f.addRow("Antenne (MY_ANTENNA)", self.antenne)
        f.addRow("Leistung (TX_PWR)", self.leistung)
        f.addRow("Sendegerät", self.sender)
        l2.addLayout(f)
        k2 = QHBoxLayout()
        for text, fn in (("Neu", self._ausruestung_neu), ("Umbenennen …", self._ausruestung_umbenennen),
                         ("Löschen", self._ausruestung_loeschen)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            k2.addWidget(b)
        l2.addLayout(k2)
        lay.addWidget(g2, 1)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        rechts = QVBoxLayout()
        rechts.addStretch(1)
        rechts.addWidget(bb)
        lay.addLayout(rechts)

        self._gewaehlt = None
        self.stationen.currentRowChanged.connect(self._station_zeigen)
        self.ausruestung.currentRowChanged.connect(self._ausruestung_zeigen)
        self._fuellen()
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def _fuellen(self) -> None:
        self.stationen.clear()
        for p in self.e.stationsprofile:
            ruf = p.station.get("rufzeichen", "") if p.station else ""
            self.stationen.addItem(p.name + (f" – {ruf}" if ruf else "") + ("  (aktiv)" if p.name == self.e.station_aktiv
                                                                             else ""))
        self.ausruestung.clear()
        for p in self.e.ausruestungsprofile:
            self.ausruestung.addItem(p.name + ("  (aktiv)" if p.name == self.e.ausruestung_aktiv else ""))
        self.stationen.setCurrentRow(0)
        self.ausruestung.setCurrentRow(0)

    def _station_zeigen(self, i: int) -> None:
        if not 0 <= i < len(self.e.stationsprofile):
            return
        p = self.e.stationsprofile[i]
        st = p.station or {}
        self.station_info.setText(f"Rufzeichen {st.get('rufzeichen') or '–'}, Locator {st.get('locator') or '–'}, "
                                  f"Klasse {st.get('klasse') or 'A'}, Log {p.logdatei or 'hamtoolbox_log.adi'}")

    def _uebernehmen(self) -> None:
        """Felder ins zuletzt angezeigte Ausrüstungsprofil schreiben."""
        p = self._gewaehlt
        if p is None:
            return
        p.anlage, p.antenne = self.anlage.text().strip(), self.antenne.text().strip()
        p.leistung_w, p.sender = self.leistung.value(), self.sender.currentData() or ""

    def _ausruestung_zeigen(self, i: int) -> None:
        self._uebernehmen()
        if not 0 <= i < len(self.e.ausruestungsprofile):
            self._gewaehlt = None
            return
        p = self._gewaehlt = self.e.ausruestungsprofile[i]
        self.anlage.setText(p.anlage)
        self.antenne.setText(p.antenne)
        self.leistung.setValue(p.leistung_w)
        self.sender.setCurrentIndex(max(0, self.sender.findData(p.sender)))

    def _name(self, titel: str, alt: str = "") -> str:
        name, ok = QInputDialog.getText(self, titel, "Name:", text=alt)
        return name.strip() if ok else ""

    def _station_umbenennen(self) -> None:
        i = self.stationen.currentRow()
        alt = self.e.stationsprofile[i].name
        neu = self._name("Stationsprofil umbenennen", alt)
        if neu and neu != alt:
            try:
                pm.umbenennen(self.e.stationsprofile, alt, neu)
                if self.e.station_aktiv == alt:
                    self.e.station_aktiv = neu
            except ValueError as exc:
                QMessageBox.warning(self, "Profile", str(exc))
            self._fuellen()

    def _station_loeschen(self) -> None:
        p = self.e.stationsprofile[self.stationen.currentRow()]
        if QMessageBox.question(self, "Profile", f"Stationsprofil „{p.name}“ löschen? Die Logdatei "
                                f"{p.logdatei or 'hamtoolbox_log.adi'} bleibt erhalten.") != QMessageBox.StandardButton.Yes:
            return
        try:
            pm.station_loeschen(self.e, p.name)
        except ValueError as exc:
            QMessageBox.warning(self, "Profile", str(exc))
        self._fuellen()

    def _ausruestung_neu(self) -> None:
        self._uebernehmen()
        name = self._name("Neues Ausrüstungsprofil")
        if not name:
            return
        if pm.ausruestung_profil(self.e, name) is not None:
            QMessageBox.warning(self, "Profile", f"Profil „{name}“ gibt es schon")
            return
        self.e.ausruestungsprofile.append(pm.Ausruestungsprofil(name))
        self._gewaehlt = None
        self._fuellen()
        self.ausruestung.setCurrentRow(len(self.e.ausruestungsprofile) - 1)

    def _ausruestung_umbenennen(self) -> None:
        self._uebernehmen()
        i = self.ausruestung.currentRow()
        alt = self.e.ausruestungsprofile[i].name
        neu = self._name("Ausrüstungsprofil umbenennen", alt)
        if neu and neu != alt:
            try:
                pm.umbenennen(self.e.ausruestungsprofile, alt, neu)
                if self.e.ausruestung_aktiv == alt:
                    self.e.ausruestung_aktiv = neu
            except ValueError as exc:
                QMessageBox.warning(self, "Profile", str(exc))
            self._gewaehlt = None
            self._fuellen()

    def _ausruestung_loeschen(self) -> None:
        p = self.e.ausruestungsprofile[self.ausruestung.currentRow()]
        try:
            pm.ausruestung_loeschen(self.e, p.name)
        except ValueError as exc:
            QMessageBox.warning(self, "Profile", str(exc))
        self._gewaehlt = None
        self._fuellen()

    def _ok(self) -> None:
        self._uebernehmen()
        self.accept()
