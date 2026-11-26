"""Profile bearbeiten: Konfigurationen (Benutzer + Station + Ausrüstung), Benutzer, Stationen und Ausrüstungen – jede
Liste mit Neu, Kopieren, Umbenennen, Löschen und allen Feldern zum Bearbeiten. Bearbeitet wird eine Kopie:
„Speichern“ übernimmt alles (der Dialog bleibt offen), „Abbrechen“ verwirft alles seit dem letzten Speichern."""

from __future__ import annotations

import copy
from dataclasses import replace

from PySide6.QtCore import Qt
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
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste.setTextElideMode(Qt.TextElideMode.ElideRight)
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
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addLayout(self.form)
        rl.addStretch(1)
        if art != "konfiguration":                                 # Eintrag speichern bzw. verwerfen
            unten = QHBoxLayout()
            unten.addStretch(1)
            self.abbrechen_knopf = QPushButton("Abbrechen")
            self.abbrechen_knopf.setToolTip("Eingaben verwerfen (zurück zum zuletzt gespeicherten Stand)")
            self.speichern_knopf = QPushButton("Speichern")
            self.speichern_knopf.setToolTip("Eingaben dieses Eintrags dauerhaft speichern")
            self.abbrechen_knopf.clicked.connect(lambda _c=False: self.verwerfen())
            self.speichern_knopf.clicked.connect(lambda _c=False: self.sichern())
            unten.addWidget(self.abbrechen_knopf)
            unten.addWidget(self.speichern_knopf)
            rl.addLayout(unten)
        lay.addWidget(rechts, 3)
        self._aktuell = None
        self._stand = None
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
        if not self._laedt and self._aktuell is not None:
            self.d.markieren()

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
        self._stand = copy.deepcopy(self._aktuell)
        if self._aktuell is not None:
            self._laedt = True
            try:
                self.laden(self._aktuell)
            finally:
                self._laedt = False

    def _neu_laden(self) -> None:
        self._laedt = True
        try:
            self.laden(self._aktuell)
        finally:
            self._laedt = False

    def sichern(self) -> None:
        """Knopf „Speichern“: Eintrag übernehmen und dauerhaft speichern."""
        if self._aktuell is None:
            return
        self.uebernehmen()
        self._stand = copy.deepcopy(self._aktuell)
        self.d.speichern_eintrag()

    def verwerfen(self) -> None:
        """Knopf „Abbrechen“: Eingaben verwerfen, zuletzt gespeicherten Stand des Eintrags wieder zeigen."""
        if self._aktuell is None or self._stand is None:
            return
        for feld, wert in vars(self._stand).items():
            if feld != "name":
                setattr(self._aktuell, feld, copy.deepcopy(wert))
        self._neu_laden()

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
        self.d.markieren()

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
            self.d.markieren()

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
        self.d.markieren()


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
        self.liste.itemDoubleClicked.connect(self._doppelklick)

    def _doppelklick(self, eintrag) -> None:
        self.liste.setCurrentItem(eintrag)                         # immer die doppelt angeklickte Konfiguration
        self._aktivieren()

        for c in (self.benutzer, self.station, self.ausruestung):
            c.activated.connect(lambda _i: self._info())

    def fuellen(self, waehlen=None) -> None:
        super().fuellen(waehlen)
        e = self.d.e
        for i, k in enumerate(e.konfigurationen):                 # aktive Konfiguration fett
            it = self.liste.item(i)
            f = QFont(it.font())
            f.setBold(k.name == e.konfig_aktiv)
            it.setFont(f)

    def eintraege(self):
        return self.d.e.konfigurationen

    def combos_fuellen(self) -> None:
        for c, liste in ((self.benutzer, self.d.e.benutzer), (self.station, self.d.e.stationen),
                         (self.ausruestung, self.d.e.ausruestungsprofile)):
            alt = c.currentData()
            c.blockSignals(True)
            c.clear()
            for p in liste:
                c.addItem(p.name, p.name)
            c.setCurrentIndex(max(0, c.findData(alt)))
            c.blockSignals(False)

    @staticmethod
    def _setze(c, name) -> None:
        c.setCurrentIndex(max(0, c.findData(name)))

    def neu_eintrag(self, name, vorlage=None):
        e = self.d.e
        v = vorlage or pm.Konfiguration(name, e.benutzer[0].name, e.stationen[0].name, e.ausruestungsprofile[0].name)
        e.konfigurationen.append(replace(v, name=name))

    def laden(self, p):
        self.combos_fuellen()
        self._setze(self.benutzer, p.benutzer)
        self._setze(self.station, p.station)
        self._setze(self.ausruestung, p.ausruestung)
        self._info()

    def speichern(self, p):
        p.benutzer, p.station, p.ausruestung = (self.benutzer.currentData(), self.station.currentData(),
                                                self.ausruestung.currentData())

    def _info(self) -> None:
        e = self.d.e
        b, st = pm.benutzer(e, self.benutzer.currentData()), pm.station(e, self.station.currentData())
        if b is None or st is None:
            return
        kl = pm.engere_klasse(b.klasse, st.klasse)
        self.info.setText(f"Sendet als {st.rufzeichen or '–'}" + (f", Operator {b.rufzeichen}" if b.rufzeichen and
                                                                   b.rufzeichen != st.rufzeichen else "")
                          + f"; Sendeprüfung mit Klasse {kl} (engere von Benutzer {b.klasse} und Station "
                            f"{st.klasse}); Log {st.logdatei or 'hamtoolbox_log.adi'}"
                          + (" – aktiv" if self._aktuell is not None and self._aktuell.name == e.konfig_aktiv else
                             " – nicht aktiv (Doppelklick oder „Diese Konfiguration verwenden“)"))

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
                         "ist. Beim Umbenennen bleibt die Logdatei.")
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


class ProfilEditor(QWidget):
    """Profilansicht mit den Reitern Konfigurationen, Benutzer, Stationen, Ausrüstung auf einer Kopie der Profile
    (`self.e`). Wird im Profile-Dialog und in Einstellungen → Station verwendet; `geaendert` meldet die erste
    Änderung."""

    def __init__(self, e, sender: list[tuple[str, str]], reiter: int = 0, geaendert=None, speichern=None):
        super().__init__()
        self._speichern_fn = speichern
        pm.sichern(e)
        self.e = copy.deepcopy(e)
        self.start_station = pm.station(self.e)      # beim Öffnen aktiv (bleibt dasselbe Objekt beim Umbenennen)
        self.sender = sender
        self._geaendert_fn = geaendert
        self.geaendert = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.reiter = QTabWidget()
        self.seiten = [_Konfigurationen(self), _Benutzer(self), _Stationen(self), _Ausruestung(self)]
        for s, t in zip(self.seiten, ("Konfigurationen", "Benutzer", "Stationen", "Ausrüstung")):
            self.reiter.addTab(s, t)
        lay.addWidget(self.reiter, 1)
        self.reiter.currentChanged.connect(lambda _i: self._reiter_gewechselt())
        self.alle_fuellen()
        self.reiter.setCurrentIndex(reiter)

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

    def markieren(self) -> None:
        if not self.geaendert:
            self.geaendert = True
            if self._geaendert_fn is not None:
                self._geaendert_fn()

    def aktivieren(self, name: str) -> None:
        """Konfiguration in der Kopie aktivieren; gilt mit „Speichern“ bzw. „OK“."""
        self.alle_uebernehmen()
        if name != self.e.konfig_aktiv:
            pm.wechseln(self.e, name)
            self.markieren()
        self.alle_fuellen()

    def speichern_eintrag(self) -> None:
        """„Speichern“ in Benutzer, Stationen, Ausrüstung: alle Profile dauerhaft übernehmen."""
        if self._speichern_fn is not None:
            self._speichern_fn()

    def ergebnis(self):
        """Bearbeitete Profile (Kopie) zum Übernehmen."""
        self.alle_uebernehmen()
        return copy.deepcopy(self.e)


class ProfilDialog(QDialog):
    """Profilansicht als eigenes Fenster. „Speichern“ gibt die Kopie an `speichern` (Hauptfenster: anwenden und
    dauerhaft speichern) und lässt den Dialog offen; „Abbrechen“ verwirft alles seit dem letzten Speichern."""

    def __init__(self, e, sender: list[tuple[str, str]], parent=None, reiter: int = 0, speichern=None):
        super().__init__(parent)
        self.resize(980, 540)
        self._speichern_fn = speichern
        lay = QVBoxLayout(self)
        self.editor = ProfilEditor(e, sender, reiter, geaendert=self._zustand, speichern=self.speichern)
        lay.addWidget(self.editor, 1)
        hinweis = QLabel("„Speichern“ übernimmt die Änderungen, „Abbrechen“ verwirft sie. Doppelklick auf eine "
                         "Konfiguration aktiviert sie.")
        hinweis.setStyleSheet("color: gray")
        self.knoepfe = QDialogButtonBox()
        self.abbrechen = self.knoepfe.addButton("Schließen", QDialogButtonBox.ButtonRole.RejectRole)
        self.speichern_knopf = self.knoepfe.addButton("Speichern", QDialogButtonBox.ButtonRole.ApplyRole)
        self.speichern_knopf.setDefault(True)
        self.abbrechen.clicked.connect(lambda _c=False: self.reject())
        self.speichern_knopf.clicked.connect(lambda _c=False: self.speichern())
        unten = QHBoxLayout()
        unten.addWidget(hinweis, 1)
        unten.addWidget(self.knoepfe)
        lay.addLayout(unten)
        self._zustand()
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    # Zugriff wie auf den Editor
    @property
    def e(self):
        return self.editor.e

    @property
    def seiten(self):
        return self.editor.seiten

    @property
    def reiter(self):
        return self.editor.reiter

    @property
    def geaendert(self) -> bool:
        return self.editor.geaendert

    def aktivieren(self, name: str) -> None:
        self.editor.aktivieren(name)

    def _zustand(self) -> None:
        g = self.editor.geaendert
        self.setWindowTitle("Profile – nicht gespeichert" if g else "Profile")
        self.abbrechen.setText("Abbrechen" if g else "Schließen")
        self.speichern_knopf.setEnabled(g)

    def speichern(self) -> None:
        neu = self.editor.ergebnis()
        if self._speichern_fn is not None:
            self._speichern_fn(neu)
        self.editor.geaendert = False
        self._zustand()
        self.editor.alle_fuellen()

    def closeEvent(self, ereignis) -> None:
        """Fenster per Schließfeld: bei ungespeicherten Änderungen nachfragen."""
        self.editor.alle_uebernehmen()
        if self.editor.geaendert:
            k = QMessageBox.question(self, "Profile", "Änderungen speichern?",
                                     QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                     | QMessageBox.StandardButton.Cancel)
            if k == QMessageBox.StandardButton.Cancel:
                ereignis.ignore()
                return
            if k == QMessageBox.StandardButton.Save:
                self.speichern()
        super().closeEvent(ereignis)
