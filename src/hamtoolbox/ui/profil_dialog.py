"""Profile bearbeiten: Konfigurationen (Benutzer + Station + Ausrüstung), Benutzer, Stationen und Ausrüstungen – jede
Liste mit Neu, Kopieren, Umbenennen, Löschen und allen Feldern zum Bearbeiten. Jeder Reiter hat unter dem Formular
„Abbrechen“ (Eingaben verwerfen) und „Speichern“ (Eintrag dauerhaft speichern); Neu, Kopieren, Umbenennen, Löschen
und das Aktivieren einer Konfiguration gelten sofort. Ungespeicherte Eingaben werden vor dem Wechsel erfragt."""

from __future__ import annotations

import copy
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from hamtoolbox.dienste import profile as pm

REGIONEN = [(0, "Automatic (from the callsign)"), (1, "Region 1"), (2, "Region 2"), (3, "Region 3")]


def heimat(ruf: str) -> str:
    """DXCC-Hauptpräfix des Heimatlands zum Rufzeichen (ohne Gastland-Präfix); unbekannt → DL."""
    global _cty
    from hamtoolbox.dienste import baender, laender
    if _cty is None:
        try:
            _cty = laender.laden(netz=False)
        except Exception:                                # noqa: BLE001 – Datei fehlt oder ist kaputt: Ersatztabelle
            _cty = False
    return baender.orte(pm.grundrufzeichen(ruf), _cty or None)[0] or "DL"


_cty = None


class _Seite(QWidget):
    """Liste links, Formular rechts; Knöpfe Neu, Kopieren, Umbenennen, Löschen."""

    def __init__(self, dialog: "ProfilDialog", art: str, titel: str):
        super().__init__()
        self.d, self.art = dialog, art
        self._gewollt = "A"                              # zuletzt geladene oder gewählte Klasse
        lay = QHBoxLayout(self)
        links = QVBoxLayout()
        self.liste = QListWidget()
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste.setTextElideMode(Qt.TextElideMode.ElideRight)
        links.addWidget(QLabel(titel))
        links.addWidget(self.liste, 1)
        k = QHBoxLayout()
        for text, fn in (("New …", self._neu), ("Copy …", self._kopieren), ("Rename …", self._umbenennen),
                         ("Delete", self._loeschen)):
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
        unten = QHBoxLayout()                                      # Eintrag speichern bzw. verwerfen
        unten.addStretch(1)
        self.abbrechen_knopf = QPushButton("Cancel")
        self.abbrechen_knopf.setToolTip("Discard input (back to the last saved state)")
        self.speichern_knopf = QPushButton("Save")
        self.speichern_knopf.setToolTip("Save the input of this entry permanently")
        self.abbrechen_knopf.clicked.connect(lambda _c=False: self.verwerfen())
        self.speichern_knopf.clicked.connect(lambda _c=False: self.sichern())
        unten.addWidget(self.abbrechen_knopf)
        unten.addWidget(self.speichern_knopf)
        rl.addLayout(unten)
        lay.addWidget(rechts, 3)
        self._aktuell = None
        self._stand = None
        self.offen = False                                         # ungespeicherte Eingaben im Formular
        self._laedt = False
        self.liste.currentRowChanged.connect(self._zeigen)

    def _klassen(self, wert: str | None = None) -> None:
        """Auswahl der Genehmigungsklassen passend zum Land des Rufzeichens füllen."""
        from hamtoolbox.geraete import landesklassen
        if wert is not None:
            self._gewollt = wert                         # bleibt beim Tippen eines anderen Rufzeichens gemerkt
        land = heimat(self.ruf.text())
        wert = landesklassen.passend(land, self._gewollt)
        self.klasse.clear()
        for k, text in landesklassen.auswahl(land):
            self.klasse.addItem(text, k)
        self.klasse.setCurrentIndex(max(0, self.klasse.findData(wert)))

    def _klasse_gewaehlt(self) -> None:
        self._gewollt = self.klasse.currentData()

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
            self.offen = True
            self._knoepfe()

    def _knoepfe(self) -> None:
        self.abbrechen_knopf.setEnabled(self.offen)
        self.speichern_knopf.setEnabled(self.offen)

    def pruefen(self) -> bool:
        """Vor einem Wechsel: ungespeicherte Eingaben speichern oder verwerfen (False: Wechsel abbrechen)."""
        if not self.offen or self._aktuell is None:
            return True
        k = QMessageBox.question(self, "Profiles", f"Save changes to “{self._aktuell.name}”?",
                                 QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                 | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if k == QMessageBox.StandardButton.Save:
            self.sichern()
        elif k == QMessageBox.StandardButton.Discard:
            self.verwerfen()
        else:
            return False
        return True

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
        """Liste und Formular neu aus den (gespeicherten) Daten laden; vorher `pruefen`."""
        self._aktuell = None
        self.offen = False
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
        if not self.pruefen():                                     # Wechsel abgebrochen: Auswahl zurück
            alt = self.eintraege().index(self._aktuell) if self._aktuell in self.eintraege() else 0
            self.liste.blockSignals(True)
            self.liste.setCurrentRow(alt)
            self.liste.blockSignals(False)
            return
        e = self.eintraege()
        self._aktuell = e[i] if 0 <= i < len(e) else None
        self._stand = copy.deepcopy(self._aktuell)
        self.offen = False
        if self._aktuell is not None:
            self._neu_laden()
        self._knoepfe()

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
        self.offen = False
        self._knoepfe()
        self.d.speichern_eintrag()

    def verwerfen(self) -> None:
        """Knopf „Abbrechen“: Eingaben verwerfen, zuletzt gespeicherten Stand des Eintrags wieder zeigen."""
        if self._aktuell is None or self._stand is None:
            return
        for feld, wert in vars(self._stand).items():
            if feld != "name":
                setattr(self._aktuell, feld, copy.deepcopy(wert))
        self.offen = False
        self._neu_laden()
        self._knoepfe()

    def _name(self, titel: str, alt: str = "") -> str:
        name, ok = QInputDialog.getText(self, titel, "Name:", text=alt)
        return name.strip() if ok else ""

    def _neu(self, vorlage=None) -> None:
        if not self.d.alle_pruefen():
            return
        name = self._name("New" if vorlage is None else "Copy", "" if vorlage is None else vorlage.name + " (copy)")
        if not name:
            return
        if any(p.name == name for p in self.eintraege()):
            QMessageBox.warning(self, "Profiles", f"“{name}” already exists")
            return
        self.neu_eintrag(name, vorlage)
        self.d.alle_fuellen({self.art: name})
        self.d.speichern_eintrag()

    def _kopieren(self) -> None:
        if self._aktuell is not None:
            self._neu(self._aktuell)

    def _umbenennen(self) -> None:
        if self._aktuell is None or not self.d.alle_pruefen():
            return
        alt = self._aktuell.name
        neu = self._name("Rename", alt)
        if neu and neu != alt:
            try:
                pm.umbenennen(self.d.e, self.art, alt, neu)
            except ValueError as exc:
                QMessageBox.warning(self, "Profiles", str(exc))
                return
            self.d.alle_fuellen({self.art: neu})
            self.d.speichern_eintrag()

    def _loeschen(self) -> None:
        if self._aktuell is None or not self.d.alle_pruefen():
            return
        name = self._aktuell.name
        if QMessageBox.question(self, "Profiles", f"Delete “{name}”?") != QMessageBox.StandardButton.Yes:
            return
        try:
            pm.loeschen(self.d.e, self.art, name)
        except ValueError as exc:
            QMessageBox.warning(self, "Profiles", str(exc))
            return
        self.d.alle_fuellen({self.art: ""})
        self.d.speichern_eintrag()


class _Konfigurationen(_Seite):
    def __init__(self, d):
        super().__init__(d, "konfiguration", "Configurations (operator + station + equipment)")
        self.benutzer, self.station, self.ausruestung = QComboBox(), QComboBox(), QComboBox()
        self.form.addRow("Operator", self.benutzer)
        self.form.addRow("Station", self.station)
        self.form.addRow("Equipment", self.ausruestung)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: gray")
        self.form.addRow(self.info)
        self.speichern_knopf.setToolTip("Save selection and use this configuration")
        for c in (self.benutzer, self.station, self.ausruestung):
            c.currentIndexChanged.connect(self._info)
        self.beobachten(self.benutzer, self.station, self.ausruestung)
        self.liste.itemDoubleClicked.connect(self._doppelklick)

        for c in (self.benutzer, self.station, self.ausruestung):
            c.activated.connect(lambda _i: self._info())

    def _doppelklick(self, eintrag) -> None:
        self.liste.setCurrentItem(eintrag)                         # immer die doppelt angeklickte Konfiguration
        if self.liste.currentItem() is eintrag:
            self._aktivieren()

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
        from hamtoolbox.geraete.landesklassen import anzeige
        kl = pm.engere_klasse(b.klasse, st.klasse)
        self.info.setText(f"Transmits as {st.rufzeichen or '–'}" + (f", operator {b.rufzeichen}" if b.rufzeichen and
                                                                   b.rufzeichen != st.rufzeichen else "")
                          + f"; TX check with {anzeige(kl)} (stricter of operator {anzeige(b.klasse)} and "
                            f"station {anzeige(st.klasse)}); Log {st.logdatei or 'hamtoolbox_log.adi'}"
                          + (" – active" if self._aktuell is not None and self._aktuell.name == e.konfig_aktiv else
                             " – not active (“Save” or double-click activates it)"))


    def _aktivieren(self) -> None:
        """Doppelklick: aktivieren und sofort speichern (offene Auswahl vorher speichern oder verwerfen)."""
        if self._aktuell is not None and self.pruefen():
            self.d.aktivieren(self._aktuell.name)

    def _knoepfe(self) -> None:
        """„Speichern“ heißt hier: Auswahl speichern und verwenden – auch ohne Änderung, solange nicht aktiv."""
        aktiv = self._aktuell is not None and self._aktuell.name == self.d.e.konfig_aktiv
        self.abbrechen_knopf.setEnabled(self.offen)
        self.speichern_knopf.setEnabled(self.offen or (self._aktuell is not None and not aktiv))

    def sichern(self) -> None:
        if self._aktuell is None:
            return
        self.uebernehmen()
        self._stand = copy.deepcopy(self._aktuell)
        self.offen = False
        self.d.aktivieren(self._aktuell.name)              # speichert und aktiviert
        self._knoepfe()


class _Benutzer(_Seite):
    def __init__(self, d):
        super().__init__(d, "benutzer", "Operator")
        self.ruf, self.person, self.dok = QLineEdit(), QLineEdit(), QLineEdit()
        self.klasse = QComboBox()
        self.ruf.setPlaceholderText("own callsign without prefix/suffix, e.g. DO6SJR")
        self.ruf.setToolTip("Callsign of the operator (ADIF OPERATOR). Guest country prefix (ON/…) and suffixes (/P) belong "
                            "to the station.")
        self.form.addRow("Callsign", self.ruf)
        self.form.addRow("Name", self.person)
        self.form.addRow("Class", self.klasse)
        self.form.addRow("DOK", self.dok)
        self.ruf.textEdited.connect(lambda _t: self._klassen())
        self.klasse.activated.connect(lambda _i: self._klasse_gewaehlt())
        self._klassen()
        self.beobachten(self.ruf, self.person, self.klasse, self.dok)

    def eintraege(self):
        return self.d.e.benutzer

    def neu_eintrag(self, name, vorlage=None):
        self.d.e.benutzer.append(replace(vorlage, name=name) if vorlage else pm.Benutzer(name))

    def laden(self, p):
        self.ruf.setText(p.rufzeichen)
        self.person.setText(p.person)
        self.dok.setText(p.dok)
        self._klassen(p.klasse)

    def speichern(self, p):
        p.rufzeichen, p.person = self.ruf.text().strip().upper(), self.person.text().strip()
        p.dok, p.klasse = self.dok.text().strip().upper(), self.klasse.currentData()


class _Stationen(_Seite):
    def __init__(self, d):
        super().__init__(d, "station", "Stations (own or club)")
        self.ruf, self.standort, self.dok = QLineEdit(), QLineEdit(), QLineEdit()
        self.standort.setPlaceholderText("Locator, coordinates or city")
        self.standort_info = QLabel("")
        self.klasse, self.region = QComboBox(), QComboBox()
        for r, t in REGIONEN:
            self.region.addItem(t, r)
        self.log = QLabel("")
        self.ruf.setPlaceholderText("as transmitted, e.g. DO6SJR, ON/DO6SJR, DL0ABC")
        self.form.addRow("Station callsign", self.ruf)
        self.form.addRow("Location", self.standort)
        self.form.addRow("", self.standort_info)
        self.form.addRow("Class of the station", self.klasse)
        self.form.addRow("IARU region", self.region)
        self.form.addRow("DOK of the station", self.dok)
        self.form.addRow("Log file", self.log)
        hinweis = QLabel("Log service accounts (QRZ, LoTW …) of this station: Log → Accounts when the station is active. "
                         "Renaming keeps the log file.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        self.form.addRow(hinweis)
        self.standort.textChanged.connect(self._standort)
        self.ruf.textEdited.connect(lambda _t: self._klassen())
        self.klasse.activated.connect(lambda _i: self._klasse_gewaehlt())
        self._klassen()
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
        self._klassen(p.klasse)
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
        super().__init__(d, "ausruestung", "Equipment")
        self.anlage, self.antenne = QLineEdit(), QLineEdit()
        self.leistung = QDoubleSpinBox()
        self.leistung.setRange(0, 1500)
        self.leistung.setSuffix(" W")
        self.sender = QComboBox()
        self.sender.addItem("– unchanged –", "")
        for kennung, name in d.sender:
            self.sender.addItem(name, kennung)
        self.form.addRow("Rig (MY_RIG)", self.anlage)
        self.form.addRow("Antenna (MY_ANTENNA)", self.antenne)
        self.form.addRow("Power (TX_PWR)", self.leistung)
        self.form.addRow("Transmitter", self.sender)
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
    (`self.e`, nur gespeicherte Stände). Wird im Profile-Dialog und in Einstellungen → Station verwendet; jedes
    Speichern gibt die Kopie an `speichern`."""

    def __init__(self, e, sender: list[tuple[str, str]], reiter: int = 0, speichern=None):
        super().__init__()
        self._speichern_fn = speichern
        pm.sichern(e)
        self.e = copy.deepcopy(e)
        self.start_station = pm.station(self.e)      # beim Öffnen aktiv (bleibt dasselbe Objekt beim Umbenennen)
        self.sender = sender
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.reiter = QTabWidget()
        self.seiten = [_Konfigurationen(self), _Benutzer(self), _Stationen(self), _Ausruestung(self)]
        for s, t in zip(self.seiten, ("Configurations", "Operators", "Stations", "Equipment")):
            self.reiter.addTab(s, t)
        lay.addWidget(self.reiter, 1)
        self.alle_fuellen()
        self.reiter.setCurrentIndex(reiter)
        self._reiter_vorher = reiter
        self.reiter.currentChanged.connect(self._reiter_gewechselt)

    @property
    def offen(self) -> bool:
        return any(s.offen for s in self.seiten)

    def alle_pruefen(self) -> bool:
        """Ungespeicherte Eingaben aller Reiter erfragen (False: abgebrochen)."""
        return all(s.pruefen() for s in self.seiten)

    def alle_fuellen(self, waehlen: dict[str, str] | None = None) -> None:
        """Alle Reiter neu laden (Auswahl bleibt, außer `waehlen` gibt je Art einen Namen vor)."""
        for s in self.seiten:
            name = s._aktuell.name if s._aktuell is not None else (self.e.konfig_aktiv if s.art == "konfiguration"
                                                                   else None)
            if waehlen and s.art in waehlen:
                name = waehlen[s.art]
            s.fuellen(name)

    def _reiter_gewechselt(self, i: int) -> None:
        if not self.seiten[self._reiter_vorher].pruefen():
            self.reiter.blockSignals(True)
            self.reiter.setCurrentIndex(self._reiter_vorher)
            self.reiter.blockSignals(False)
            return
        self._reiter_vorher = i
        self.alle_fuellen()

    def aktivieren(self, name: str) -> None:
        """Konfiguration aktivieren und sofort speichern."""
        if not self.alle_pruefen():
            return
        if name != self.e.konfig_aktiv:
            pm.wechseln(self.e, name)
        self.alle_fuellen()
        self.speichern_eintrag()

    def speichern_eintrag(self) -> None:
        if self._speichern_fn is not None:
            self._speichern_fn(self.ergebnis())

    def ergebnis(self):
        """Gespeicherte Profile (Kopie) zum Übernehmen."""
        return copy.deepcopy(self.e)


class ProfilDialog(QDialog):
    """Profilansicht als eigenes Fenster; gespeichert wird in den Reitern, unten nur „Schließen“."""

    def __init__(self, e, sender: list[tuple[str, str]], parent=None, reiter: int = 0, speichern=None):
        super().__init__(parent)
        self.setWindowTitle("Profiles")
        self.resize(980, 540)
        lay = QVBoxLayout(self)
        self.editor = ProfilEditor(e, sender, reiter, speichern=speichern)
        lay.addWidget(self.editor, 1)
        knoepfe = QDialogButtonBox()
        self.schliessen = knoepfe.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        self.schliessen.clicked.connect(lambda _c=False: self.reject())
        lay.addWidget(knoepfe)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    @property
    def e(self):
        return self.editor.e

    @property
    def seiten(self):
        return self.editor.seiten

    @property
    def reiter(self):
        return self.editor.reiter

    def aktivieren(self, name: str) -> None:
        self.editor.aktivieren(name)

    def reject(self) -> None:
        if self.editor.alle_pruefen():
            super().reject()

    def closeEvent(self, ereignis) -> None:
        if not self.editor.alle_pruefen():
            ereignis.ignore()
            return
        super().closeEvent(ereignis)
