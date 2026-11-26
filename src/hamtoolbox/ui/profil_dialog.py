"""Profile bearbeiten: Konfigurationen (Benutzer + Station + Ausrüstung), Benutzer, Stationen und Ausrüstungen – jede
Liste mit Neu, Kopieren, Umbenennen, Löschen und allen Feldern zum Bearbeiten. Jede Änderung gilt sofort und wird
gespeichert; der Dialog bleibt offen. Doppelklick auf eine Konfiguration aktiviert sie."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from hamtoolbox.dienste import profile as pm

KLASSEN = [("A", "Klasse A"), ("E", "Klasse E"), ("N", "Klasse N")]
REGIONEN = [(0, "Automatisch (aus dem Rufzeichen)"), (1, "Region 1"), (2, "Region 2"), (3, "Region 3")]


class _Seite(QWidget):
    """Liste links, Formular rechts; Knöpfe Neu, Kopieren, Umbenennen, Löschen."""

    def __init__(self, dialog: "ProfilDialog", art: str, titel: str):
        super().__init__()
        self.d, self.art = dialog, art
        lay = QHBoxLayout(self)
        links = QVBoxLayout()
        self.liste = QListWidget()
        links.addWidget(QLabel(titel))
        links.addWidget(self.liste, 1)
        k = QHBoxLayout()
        for text, fn in (("Neu …", self._neu), ("Kopieren …", self._kopieren), ("Umbenennen …", self._umbenennen),
                         ("Löschen", self._loeschen)):
            b = QPushButton(text)
            b.clicked.connect(lambda _geklickt=False, f=fn: f())       # clicked liefert sonst „checked“ als Argument
            k.addWidget(b)
        links.addLayout(k)
        lay.addLayout(links, 2)
        self.form = QFormLayout()
        rechts = QWidget()
        rechts.setLayout(self.form)
        lay.addWidget(rechts, 3)
        self._aktuell = None
        self._laedt = False
        self.liste.currentRowChanged.connect(self._zeigen)

    def beobachten(self, *felder) -> None:
        """Eingaben sofort übernehmen (nur Änderungen von Hand, nicht beim Laden)."""
        for w in felder:
            if isinstance(w, QLineEdit):
                w.textEdited.connect(lambda _t: self._geaendert())
            elif isinstance(w, QComboBox):
                w.activated.connect(lambda _i: self._geaendert())
            else:
                w.valueChanged.connect(lambda _v: self._geaendert())

    def _geaendert(self) -> None:
        if self._laedt or self._aktuell is None:
            return
        self.uebernehmen()
        self.d.melden()

    # von den Unterklassen
    def eintraege(self) -> list:
        raise NotImplementedError

    def neu_eintrag(self, name: str):
        raise NotImplementedError

    def laden(self, p) -> None:
        raise NotImplementedError

    def speichern(self, p) -> None:
        raise NotImplementedError

    def fuellen(self, waehlen: str | None = None) -> None:
        """Liste und Formular neu aus den Daten laden – ohne das Formular vorher zurückzuschreiben (das macht
        `ProfilDialog.alle_uebernehmen` vor jeder Änderung an den Daten)."""
        self._aktuell = None
        namen = [p.name for p in self.eintraege()]
        i = namen.index(waehlen) if waehlen in namen else 0
        self.liste.blockSignals(True)
        self.liste.clear()
        self.liste.addItems(namen)
        self.liste.setCurrentRow(i)
        self.liste.blockSignals(False)
        self._zeigen(i)

    def uebernehmen(self) -> None:
        if self._aktuell is not None:
            self.speichern(self._aktuell)

    def _zeigen(self, i: int) -> None:
        self.uebernehmen()
        e = self.eintraege()
        self._aktuell = e[i] if 0 <= i < len(e) else None
        if self._aktuell is not None:
            self._laedt = True
            try:
                self.laden(self._aktuell)
            finally:
                self._laedt = False

    def _name(self, titel: str, alt: str = "") -> str:
        name, ok = QInputDialog.getText(self, titel, "Name:", text=alt)
        return name.strip() if ok else ""

    def _neu(self, vorlage=None) -> None:
        self.d.alle_uebernehmen()
        name = self._name("Neu" if vorlage is None else "Kopieren", "" if vorlage is None else vorlage.name + " (Kopie)")
        if not name:
            return
        if any(p.name == name for p in self.eintraege()):
            QMessageBox.warning(self, "Profile", f"„{name}“ gibt es schon")
            return
        self.neu_eintrag(name, vorlage)
        self.d.alle_fuellen({self.art: name})
        self.d.melden()

    def _kopieren(self) -> None:
        if self._aktuell is not None:
            self._neu(self._aktuell)

    def _umbenennen(self) -> None:
        if self._aktuell is None:
            return
        self.d.alle_uebernehmen()
        alt = self._aktuell.name
        neu = self._name("Umbenennen", alt)
        if neu and neu != alt:
            try:
                pm.umbenennen(self.d.e, self.art, alt, neu)
            except ValueError as exc:
                QMessageBox.warning(self, "Profile", str(exc))
                return
            self.d.alle_fuellen({self.art: neu})
            self.d.melden()

    def _loeschen(self) -> None:
        if self._aktuell is None:
            return
        self.d.alle_uebernehmen()
        name = self._aktuell.name
        if QMessageBox.question(self, "Profile", f"„{name}“ löschen?") != QMessageBox.StandardButton.Yes:
            return
        try:
            pm.loeschen(self.d.e, self.art, name)
        except ValueError as exc:
            QMessageBox.warning(self, "Profile", str(exc))
            return
        self.d.alle_fuellen({self.art: ""})
        self.d.melden()


class _Konfigurationen(_Seite):
    def __init__(self, d):
        super().__init__(d, "konfiguration", "Konfigurationen (Benutzer + Station + Ausrüstung)")
        self.benutzer, self.station, self.ausruestung = QComboBox(), QComboBox(), QComboBox()
        self.form.addRow("Benutzer (Operator)", self.benutzer)
        self.form.addRow("Station", self.station)
        self.form.addRow("Ausrüstung", self.ausruestung)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: gray")
        self.form.addRow(self.info)
        aktiv = QPushButton("Diese Konfiguration verwenden")
        aktiv.clicked.connect(lambda _c=False: self._aktivieren())
        self.form.addRow(aktiv)
        for c in (self.benutzer, self.station, self.ausruestung):
            c.currentIndexChanged.connect(self._info)
        self.beobachten(self.benutzer, self.station, self.ausruestung)
        self.liste.itemDoubleClicked.connect(lambda _i: self._aktivieren())

    def fuellen(self, waehlen=None) -> None:
        super().fuellen(waehlen)
        for i in range(self.liste.count()):                       # aktive Konfiguration fett
            it = self.liste.item(i)
            f = QFont(it.font())
            f.setBold(it.text() == self.d.e.konfig_aktiv)
            it.setFont(f)

    def eintraege(self):
        return self.d.e.konfigurationen

    def combos_fuellen(self) -> None:
        for c, liste in ((self.benutzer, self.d.e.benutzer), (self.station, self.d.e.stationen),
                         (self.ausruestung, self.d.e.ausruestungsprofile)):
            alt = c.currentText()
            c.blockSignals(True)
            c.clear()
            c.addItems([p.name for p in liste])
            c.setCurrentText(alt)
            c.blockSignals(False)

    def neu_eintrag(self, name, vorlage=None):
        e = self.d.e
        v = vorlage or pm.Konfiguration(name, e.benutzer[0].name, e.stationen[0].name, e.ausruestungsprofile[0].name)
        e.konfigurationen.append(replace(v, name=name))

    def laden(self, p):
        self.combos_fuellen()
        self.benutzer.setCurrentText(p.benutzer)
        self.station.setCurrentText(p.station)
        self.ausruestung.setCurrentText(p.ausruestung)
        self._info()

    def speichern(self, p):
        p.benutzer, p.station, p.ausruestung = (self.benutzer.currentText(), self.station.currentText(),
                                                self.ausruestung.currentText())

    def _info(self) -> None:
        e = self.d.e
        b, st = pm.benutzer(e, self.benutzer.currentText()), pm.station(e, self.station.currentText())
        if b is None or st is None:
            return
        kl = pm.engere_klasse(b.klasse, st.klasse)
        self.info.setText(f"Sendet als {st.rufzeichen or '–'}" + (f", Operator {b.rufzeichen}" if b.rufzeichen and
                                                                   b.rufzeichen != st.rufzeichen else "")
                          + f"; Sendeprüfung mit Klasse {kl} (engere von Benutzer {b.klasse} und Station "
                            f"{st.klasse}); Log {st.logdatei or 'hamtoolbox_log.adi'}"
                          + (" – aktiv" if self._aktuell is not None and self._aktuell.name == e.konfig_aktiv else ""))

    def _aktivieren(self) -> None:
        if self._aktuell is not None:
            self.d.aktivieren(self._aktuell.name)


class _Benutzer(_Seite):
    def __init__(self, d):
        super().__init__(d, "benutzer", "Benutzer (Operator)")
        self.ruf, self.person, self.dok = QLineEdit(), QLineEdit(), QLineEdit()
        self.klasse = QComboBox()
        for k, t in KLASSEN:
            self.klasse.addItem(t, k)
        self.ruf.setPlaceholderText("eigenes Rufzeichen ohne Präfix/Zusatz, z. B. DO6SJR")
        self.ruf.setToolTip("Rufzeichen des Operators (ADIF OPERATOR). Gastland-Präfix (ON/…) und Zusätze (/P) gehören "
                            "zur Station.")
        self.form.addRow("Rufzeichen", self.ruf)
        self.form.addRow("Name", self.person)
        self.form.addRow("Klasse", self.klasse)
        self.form.addRow("DOK", self.dok)
        self.beobachten(self.ruf, self.person, self.klasse, self.dok)

    def eintraege(self):
        return self.d.e.benutzer

    def neu_eintrag(self, name, vorlage=None):
        self.d.e.benutzer.append(replace(vorlage, name=name) if vorlage else pm.Benutzer(name))

    def laden(self, p):
        self.ruf.setText(p.rufzeichen)
        self.person.setText(p.person)
        self.dok.setText(p.dok)
        self.klasse.setCurrentIndex(max(0, self.klasse.findData(p.klasse)))

    def speichern(self, p):
        p.rufzeichen, p.person = self.ruf.text().strip().upper(), self.person.text().strip()
        p.dok, p.klasse = self.dok.text().strip().upper(), self.klasse.currentData()


class _Stationen(_Seite):
    def __init__(self, d):
        super().__init__(d, "station", "Stationen (eigene oder Club)")
        self.ruf, self.standort, self.dok = QLineEdit(), QLineEdit(), QLineEdit()
        self.standort.setPlaceholderText("Locator, Koordinaten oder Stadt")
        self.standort_info = QLabel("")
        self.klasse, self.region = QComboBox(), QComboBox()
        for k, t in KLASSEN:
            self.klasse.addItem(t, k)
        for r, t in REGIONEN:
            self.region.addItem(t, r)
        self.log = QLabel("")
        self.ruf.setPlaceholderText("so wie gesendet, z. B. DO6SJR, ON/DO6SJR, DL0ABC")
        self.form.addRow("Stationsrufzeichen", self.ruf)
        self.form.addRow("Standort", self.standort)
        self.form.addRow("", self.standort_info)
        self.form.addRow("Klasse der Station", self.klasse)
        self.form.addRow("IARU-Region", self.region)
        self.form.addRow("DOK der Station", self.dok)
        self.form.addRow("Logdatei", self.log)
        hinweis = QLabel("Logserver-Zugänge (QRZ, LoTW …) dieser Station: Logbuch → Zugänge, wenn die Station aktiv "
                         "ist.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        self.form.addRow(hinweis)
        self.standort.textChanged.connect(self._standort)
        self.beobachten(self.ruf, self.standort, self.klasse, self.region, self.dok)

    def eintraege(self):
        return self.d.e.stationen

    def neu_eintrag(self, name, vorlage=None):
        pm.neue_station(self.d.e, name, vorlage)

    def _standort(self) -> None:
        from hamtoolbox.dienste.standort import parse_location
        try:
            ort = parse_location(self.standort.text())
            self.standort_info.setText(f"Locator {ort.locator}")
            self.standort_info.setStyleSheet("")
        except ValueError as exc:
            self.standort_info.setText(str(exc) if self.standort.text().strip() else "")
            self.standort_info.setStyleSheet("color: #b00020")

    def laden(self, p):
        self.ruf.setText(p.rufzeichen)
        self.standort.setText(p.standort_text or p.locator)
        self.dok.setText(p.dok)
        self.klasse.setCurrentIndex(max(0, self.klasse.findData(p.klasse)))
        self.region.setCurrentIndex(max(0, self.region.findData(p.region)))
        self.log.setText(p.logdatei or "hamtoolbox_log.adi")

    def speichern(self, p):
        from hamtoolbox.dienste.standort import parse_location
        p.rufzeichen, p.standort_text = self.ruf.text().strip().upper(), self.standort.text().strip()
        try:
            p.locator = parse_location(p.standort_text).locator
        except ValueError:
            pass
        p.dok, p.klasse, p.region = self.dok.text().strip().upper(), self.klasse.currentData(), \
            int(self.region.currentData())


class _Ausruestung(_Seite):
    def __init__(self, d):
        super().__init__(d, "ausruestung", "Ausrüstung")
        self.anlage, self.antenne = QLineEdit(), QLineEdit()
        self.leistung = QDoubleSpinBox()
        self.leistung.setRange(0, 1500)
        self.leistung.setSuffix(" W")
        self.sender = QComboBox()
        self.sender.addItem("– unverändert –", "")
        for kennung, name in d.sender:
            self.sender.addItem(name, kennung)
        self.form.addRow("Anlage (MY_RIG)", self.anlage)
        self.form.addRow("Antenne (MY_ANTENNA)", self.antenne)
        self.form.addRow("Leistung (TX_PWR)", self.leistung)
        self.form.addRow("Sendegerät", self.sender)
        self.beobachten(self.anlage, self.antenne, self.leistung, self.sender)

    def eintraege(self):
        return self.d.e.ausruestungsprofile

    def neu_eintrag(self, name, vorlage=None):
        self.d.e.ausruestungsprofile.append(replace(vorlage, name=name) if vorlage else pm.Ausruestungsprofil(name))

    def laden(self, p):
        self.anlage.setText(p.anlage)
        self.antenne.setText(p.antenne)
        self.leistung.setValue(p.leistung_w)
        self.sender.setCurrentIndex(max(0, self.sender.findData(p.sender)))

    def speichern(self, p):
        p.anlage, p.antenne = self.anlage.text().strip(), self.antenne.text().strip()
        p.leistung_w, p.sender = self.leistung.value(), self.sender.currentData() or ""


class ProfilDialog(QDialog):
    """Bearbeitet die Profile direkt; jede Änderung meldet `geaendert` (kurz verzögert, beim Schließen sofort),
    damit das Hauptfenster sie anwendet und speichert."""

    def __init__(self, e, sender: list[tuple[str, str]], parent=None, reiter: int = 0, geaendert=None):
        super().__init__(parent)
        self.setWindowTitle("Profile")
        self.resize(900, 520)
        pm.sichern(e)
        self.e = e
        self.sender = sender
        self._geaendert_fn = geaendert
        self._offen = False
        self._zeitgeber = QTimer(self)
        self._zeitgeber.setSingleShot(True)
        self._zeitgeber.setInterval(400)
        self._zeitgeber.timeout.connect(self.jetzt_melden)
        lay = QVBoxLayout(self)
        self.reiter = QTabWidget()
        self.seiten = [_Konfigurationen(self), _Benutzer(self), _Stationen(self), _Ausruestung(self)]
        for s, t in zip(self.seiten, ("Konfigurationen", "Benutzer", "Stationen", "Ausrüstung")):
            self.reiter.addTab(s, t)
        lay.addWidget(self.reiter, 1)
        self.reiter.currentChanged.connect(lambda _i: self._reiter_gewechselt())
        hinweis = QLabel("Änderungen gelten sofort und werden gespeichert. Doppelklick auf eine Konfiguration "
                         "aktiviert sie.")
        hinweis.setStyleSheet("color: gray")
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        unten = QHBoxLayout()
        unten.addWidget(hinweis, 1)
        unten.addWidget(bb)
        lay.addLayout(unten)
        self.alle_fuellen()
        self.reiter.setCurrentIndex(reiter)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def alle_uebernehmen(self) -> None:
        """Alle Formulare in ihre Einträge zurückschreiben – vor jeder Änderung an den Listen."""
        for s in self.seiten:
            s.uebernehmen()

    def alle_fuellen(self, waehlen: dict[str, str] | None = None) -> None:
        """Alle Reiter neu laden (Auswahl bleibt, außer `waehlen` gibt je Art einen Namen vor)."""
        for s in self.seiten:
            name = s._aktuell.name if s._aktuell is not None else (self.e.konfig_aktiv if s.art == "konfiguration"
                                                                   else None)
            if waehlen and s.art in waehlen:
                name = waehlen[s.art]
            s.fuellen(name)

    def _reiter_gewechselt(self) -> None:
        self.alle_uebernehmen()
        self.alle_fuellen()

    def melden(self) -> None:
        self._offen = True
        self._zeitgeber.start()

    def jetzt_melden(self) -> None:
        self._zeitgeber.stop()
        if self._offen:
            self._offen = False
            if self._geaendert_fn is not None:
                self._geaendert_fn()

    def aktivieren(self, name: str) -> None:
        """Konfiguration sofort aktivieren (Zugänge und Zähler der bisherigen Station bleiben erhalten)."""
        self.alle_uebernehmen()
        if name != self.e.konfig_aktiv:
            pm.wechseln(self.e, name)
        self._offen = True
        self.jetzt_melden()
        self.alle_fuellen()

    def done(self, r: int) -> None:
        self.alle_uebernehmen()
        self.jetzt_melden()
        super().done(r)
