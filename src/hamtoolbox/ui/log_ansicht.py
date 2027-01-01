"""Logbuch-Fenster: alle QSOs mit Upload-Status, Suche, ADIF-Export/-Import, Löschen, Hochladen an QRZ.com,
Club Log, eQSL, LoTW (TQSL), lokale Logprogramme (UDP) und DCL-Exportdatei; Dialog für die Zugänge."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from hamtoolbox.dienste import logbuch, logserver
from hamtoolbox.ui import festbreit

SPALTEN = ("Date", "UTC", "Callsign", "Band", "Mode", "Frequency", "sent", "rcvd", "Locator",
           "QRZ", "Club Log", "eQSL", "LoTW", "DCL", "Comment")
STATUS = (("qrz", 9), ("clublog", 10), ("eqsl", 11), ("lotw", 12), ("dcl", 13))
NAMEN = {"qrz": "QRZ.com", "clublog": "Club Log", "eqsl": "eQSL", "lotw": "LoTW (TQSL)",
         "udp_wsjtx": "Local: WSJT-X UDP", "udp_adif": "Local: ADIF UDP"}


class LogFenster(QWidget):
    """Eigenes Fenster (aus dem Menü), damit das Log in jeder Betriebsart erreichbar ist."""

    zugaenge_geaendert = Signal()
    _fertig = Signal(str, object, object)          # Dienst, Indizes, Ergebnisse

    def __init__(self, buch: logbuch.Logbuch, zugaenge: logserver.Zugaenge, rufzeichen: str = "", parent=None,
                 locator: str = "", cabrillo_vorgabe=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Log")
        self.resize(1100, 600)
        self.buch, self.z, self.rufzeichen = buch, zugaenge, rufzeichen
        self.locator = locator
        from hamtoolbox.dienste.cabrillo import CabrilloVorgabe
        self.cabrillo_vorgabe = cabrillo_vorgabe if cabrillo_vorgabe is not None else CabrilloVorgabe()
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Search: callsign, band, mode, locator, date …")
        self.suche.textChanged.connect(self._filtern)
        oben.addWidget(self.suche, 1)
        self.anzahl = QLabel("")
        oben.addWidget(self.anzahl)
        lay.addLayout(oben)
        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        self.tabelle.verticalHeader().hide()
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setSortingEnabled(True)
        k = self.tabelle.horizontalHeader()
        for i in range(len(SPALTEN) - 1):
            k.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        k.setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.tabelle, 1)
        self.menue_zusatz = None                     # (Menü, Rufzeichen, Locator) → weitere Einträge (Rotor)
        from hamtoolbox.ui import tabellen_menue
        tabellen_menue(self.tabelle, self, lambda z: (self.tabelle.item(z, 2).text(), self.tabelle.item(z, 8).text())
                       if self.tabelle.item(z, 2) and self.tabelle.item(z, 8) else None)
        knoepfe = QHBoxLayout()
        export = QPushButton("Export ADIF …")
        export.clicked.connect(self._exportieren)
        knoepfe.addWidget(export)
        imp = QPushButton("Import ADIF …")
        imp.clicked.connect(self._importieren)
        knoepfe.addWidget(imp)
        loeschen = QPushButton("Delete")
        loeschen.setShortcut(QKeySequence.StandardKey.Delete)
        loeschen.clicked.connect(self._loeschen)
        knoepfe.addWidget(loeschen)
        knoepfe.addSpacing(16)
        self.hoch = QPushButton("Upload ▾")
        self._hoch_menue = QMenu(self)
        self.hoch.setMenu(self._hoch_menue)
        self._hoch_menue.aboutToShow.connect(self._menue_fuellen)
        knoepfe.addWidget(self.hoch)
        dcl = QPushButton("DCL file …")
        dcl.setToolTip("DCL (DARC) has no upload interface: save QSOs not yet reported as ADIF, upload them to "
                       "dcl.darc.de and then mark them as reported")
        dcl.clicked.connect(self._dcl)
        knoepfe.addWidget(dcl)
        cab = QPushButton("Cabrillo …")
        cab.setToolTip("Contest log in Cabrillo format 3.0 (period or selected QSOs)")
        cab.clicked.connect(self._cabrillo)
        knoepfe.addWidget(cab)
        knoepfe.addStretch(1)
        zug = QPushButton("Accounts …")
        zug.clicked.connect(self._zugaenge)
        knoepfe.addWidget(zug)
        lay.addLayout(knoepfe)
        self.zustand = QLabel("")
        self.zustand.setWordWrap(True)
        lay.addWidget(self.zustand)
        self._fertig.connect(self._upload_fertig)
        self._saetze: list[dict] = []
        self.neu_laden()

    # --- Tabelle -------------------------------------------------------------------------------
    def neu_laden(self) -> None:
        self._saetze = self.buch.lesen()
        self.tabelle.setSortingEnabled(False)
        self.tabelle.setRowCount(len(self._saetze))
        for z, r in enumerate(self._saetze):
            d = r.get("QSO_DATE", "")
            werte = [f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else d, r.get("TIME_ON", "")[:4],
                     r.get("CALL", ""), r.get("BAND", ""), r.get("SUBMODE") or r.get("MODE", ""), r.get("FREQ", ""),
                     r.get("RST_SENT", ""), r.get("RST_RCVD", ""), r.get("GRIDSQUARE", "")]
            werte += ["✓" if r.get(logbuch.DIENSTE[d_][1], "").upper() == "Y" else "" for d_, _ in STATUS]
            werte.append(r.get("COMMENT", ""))
            for s, w in enumerate(werte):
                item = QTableWidgetItem(w)
                if s == 0:
                    item.setData(Qt.ItemDataRole.UserRole, z)
                if 9 <= s <= 13 and w:
                    item.setForeground(QColor("#2e7d32"))
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabelle.setItem(z, s, item)
        self.tabelle.setSortingEnabled(True)
        self.tabelle.sortItems(0, Qt.SortOrder.DescendingOrder)
        self._filtern(self.suche.text())

    def _filtern(self, text: str) -> None:
        t = text.strip().lower()
        sichtbar = 0
        for z in range(self.tabelle.rowCount()):
            zeile = " ".join((self.tabelle.item(z, s).text() if self.tabelle.item(z, s) else "")
                             for s in range(len(SPALTEN))).lower()
            ok = not t or all(teil in zeile for teil in t.split())
            self.tabelle.setRowHidden(z, not ok)
            sichtbar += ok
        self.anzahl.setText(f"{sichtbar} of {len(self._saetze)} QSOs")

    def _auswahl(self) -> list[int]:
        """Indizes (im Logbuch) der markierten Zeilen; ohne Markierung die sichtbaren."""
        zeilen = {i.row() for i in self.tabelle.selectedIndexes()}
        if not zeilen:
            zeilen = {z for z in range(self.tabelle.rowCount()) if not self.tabelle.isRowHidden(z)}
        return sorted(self.tabelle.item(z, 0).data(Qt.ItemDataRole.UserRole) for z in zeilen)

    # --- Datei ---------------------------------------------------------------------------------
    def _exportieren(self) -> None:
        markiert = bool(self.tabelle.selectedIndexes())
        vorschlag = str(Path.home() / f"hamtoolbox_{time.strftime('%Y%m%d')}.adi")
        pfad, _ = QFileDialog.getSaveFileName(self, "Export ADIF", vorschlag, "ADIF (*.adi *.adif)")
        if pfad:
            n = self.buch.exportieren(Path(pfad), self._auswahl())
            self.zustand.setText(f"{n} QSOs {'(selection) ' if markiert else ''}exported: {pfad}")

    def _importieren(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Import ADIF", str(Path.home()), "ADIF (*.adi *.adif);;"
                                              "All files (*)")
        if pfad:
            neu, doppelt = self.buch.importieren(Path(pfad))
            self.neu_laden()
            self.zustand.setText(f"{neu} QSOs imported, {doppelt} already present")

    def _loeschen(self) -> None:
        idx = sorted({self.tabelle.item(i.row(), 0).data(Qt.ItemDataRole.UserRole)
                      for i in self.tabelle.selectedIndexes()})
        if not idx:
            return
        if QMessageBox.question(self, "Delete", f"Permanently delete {len(idx)} QSO(s) from the log?") != \
                QMessageBox.StandardButton.Yes:
            return
        self.buch.loeschen(idx)
        self.neu_laden()
        self.zustand.setText(f"{len(idx)} QSO(s) deleted")

    # --- Hochladen -----------------------------------------------------------------------------
    def _menue_fuellen(self) -> None:
        self._hoch_menue.clear()
        for d in ("qrz", "clublog", "eqsl", "lotw", "udp_wsjtx", "udp_adif"):
            a = self._hoch_menue.addAction(f"{NAMEN[d]}: selection or visible")
            a.setEnabled(logserver.eingerichtet(d, self.z))
            a.triggered.connect(lambda _=False, d=d: self.hochladen(d, self._auswahl()))
            if d in logbuch.DIENSTE:
                b = self._hoch_menue.addAction(f"{NAMEN[d]}: all not yet uploaded")
                b.setEnabled(logserver.eingerichtet(d, self.z))
                b.triggered.connect(lambda _=False, d=d: self.hochladen(d, self.buch.offen(d)))
            self._hoch_menue.addSeparator()

    def hochladen(self, dienst: str, idx: list[int]) -> None:
        if not idx:
            self.zustand.setText("Nothing to upload")
            return
        saetze = self.buch.lesen()
        auswahl = [saetze[i] for i in idx if 0 <= i < len(saetze)]
        self.zustand.setText(f"{NAMEN[dienst]}: uploading {len(auswahl)} QSO(s) …")

        def lauf() -> None:
            erg = logserver.senden(dienst, self.z, auswahl, self.rufzeichen)
            self._fertig.emit(dienst, idx, erg)
        threading.Thread(target=lauf, daemon=True, name=f"upload-{dienst}").start()

    def _upload_fertig(self, dienst: str, idx: list, erg: list) -> None:
        if dienst in logbuch.DIENSTE:
            ok = idx if dienst == "lotw" and erg and erg[0].ok else [i for i, e in zip(idx, erg) if e.ok]
            if ok:
                self.buch.status_setzen(ok, dienst)
        fehler = [e for e in erg if not e.ok]
        if any(e.abschalten for e in erg) and dienst not in self.z.gesperrt:
            self.z.gesperrt.append(dienst)
            self.zugaenge_geaendert.emit()
        self.neu_laden()
        self.zustand.setText(f"{NAMEN[dienst]}: {sum(e.ok for e in erg)} of {len(erg)} successful"
                             + (f" – {fehler[0].meldung}" if fehler else (f" – {erg[0].meldung}" if erg else "")))

    def _dcl(self) -> None:
        offen = self.buch.offen("dcl")
        if not offen:
            self.zustand.setText("DCL: all QSOs have already been reported")
            return
        pfad, _ = QFileDialog.getSaveFileName(self, "Save ADIF for DCL",
                                              str(Path.home() / f"dcl_{time.strftime('%Y%m%d')}.adi"), "ADIF (*.adi)")
        if not pfad:
            return
        n = self.buch.exportieren(Path(pfad), offen)
        if QMessageBox.question(self, "DCL", f"{n} QSOs saved: {pfad}\n\nUpload the file to dcl.darc.de now "
                                "(web interface). Mark as reported after a successful upload?") == \
                QMessageBox.StandardButton.Yes:
            self.buch.status_setzen(offen, "dcl")
            self.neu_laden()

    def _cabrillo(self) -> None:
        alle = self.buch.lesen()
        auswahl = [alle[i] for i in self._auswahl() if 0 <= i < len(alle)] if self.tabelle.selectionModel().hasSelection() \
            else []
        d = CabrilloDialog(alle, auswahl, self.rufzeichen, self.locator, self.cabrillo_vorgabe, self)
        if d.exec():
            self.zustand.setText(f"Cabrillo with {d.ergebnis.qsos} QSOs saved: {d.pfad}")
        self.zugaenge_geaendert.emit()            # Kopfangaben in den Einstellungen sichern

    def _zugaenge(self) -> None:
        d = ZugaengeDialog(self.z, self)
        if d.exec():
            d.uebernehmen()
            self.zugaenge_geaendert.emit()


class ZugaengeDialog(QDialog):
    """Zugangsdaten der Logserver und lokale Weitergabe; „automatisch“ lädt jedes neue QSO sofort hoch."""

    def __init__(self, z: logserver.Zugaenge, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Log services and local logging programs")
        self.z = z
        lay = QVBoxLayout(self)
        hinweis = QLabel("The credentials are stored in the settings file (readable only by you). Club Log additionally "
                         "needs an application key, which Club Log issues on request; QRZ.com requires a "
                         "subscription. LoTW uploads via the installed TQSL with your certificate.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)

        def gruppe(titel: str) -> QFormLayout:
            g = QGroupBox(titel)
            f = QFormLayout(g)
            lay.addWidget(g)
            return f

        def feld(wert: str, geheim: bool = False) -> QLineEdit:
            w = QLineEdit(wert)
            if geheim:
                w.setEchoMode(QLineEdit.EchoMode.Password)
            return w

        f = gruppe("QRZ.com Logbook")
        self.qrz = feld(z.qrz_schluessel, True)
        f.addRow("API key", self.qrz)
        self.qrz_auto = QCheckBox("upload every new QSO immediately")
        self.qrz_auto.setChecked(z.qrz_auto)
        f.addRow("", self.qrz_auto)
        f = gruppe("Club Log")
        self.cl_mail, self.cl_pw, self.cl_api = feld(z.clublog_email), feld(z.clublog_passwort, True), \
            feld(z.clublog_api, True)
        f.addRow("E-Mail", self.cl_mail)
        f.addRow("Password (application password)", self.cl_pw)
        f.addRow("Application key", self.cl_api)
        self.cl_auto = QCheckBox("upload every new QSO immediately")
        self.cl_auto.setChecked(z.clublog_auto)
        f.addRow("", self.cl_auto)
        f = gruppe("eQSL")
        self.eq_user, self.eq_pw, self.eq_qth = feld(z.eqsl_benutzer), feld(z.eqsl_passwort, True), feld(z.eqsl_qth)
        f.addRow("User", self.eq_user)
        f.addRow("Password", self.eq_pw)
        f.addRow("QTH nickname (optional)", self.eq_qth)
        self.eq_auto = QCheckBox("upload every new QSO immediately")
        self.eq_auto.setChecked(z.eqsl_auto)
        f.addRow("", self.eq_auto)
        f = gruppe("LoTW via TQSL")
        self.tqsl, self.lotw_ort = feld(z.tqsl_pfad), feld(z.lotw_standort)
        f.addRow("TQSL", self.tqsl)
        f.addRow("Station Location", self.lotw_ort)
        self.lotw_auto = QCheckBox("upload every new QSO immediately")
        self.lotw_auto.setChecked(z.lotw_auto)
        f.addRow("", self.lotw_auto)
        f = gruppe("Local logging programs (UDP)")
        self.wsjtx = QCheckBox("WSJT-X protocol (Log4OM, N1MM, GridTracker, JTAlert → HRD, DXKeeper …)")
        self.wsjtx.setChecked(z.udp_wsjtx)
        self.wsjtx_ziel = feld(z.udp_wsjtx_ziel)
        f.addRow(self.wsjtx)
        f.addRow("Target", self.wsjtx_ziel)
        self.adifudp = QCheckBox("ADIF via UDP (e.g. QSO forwarding of HRD Logbook)")
        self.adifudp.setChecked(z.udp_adif)
        self.adifudp_ziel = feld(z.udp_adif_ziel)
        f.addRow(self.adifudp)
        f.addRow("Target", self.adifudp_ziel)
        if z.gesperrt:
            frei = QPushButton(f"Disabled after login error: {', '.join(z.gesperrt)} – enable again")
            frei.clicked.connect(lambda: (z.gesperrt.clear(), frei.setEnabled(False)))
            lay.addWidget(frei)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)
        from hamtoolbox.ui.umbruch import hoehe_sichern
        hoehe_sichern(self)

    def uebernehmen(self) -> None:
        z = self.z
        z.qrz_schluessel, z.qrz_auto = self.qrz.text().strip(), self.qrz_auto.isChecked()
        z.clublog_email, z.clublog_passwort = self.cl_mail.text().strip(), self.cl_pw.text()
        z.clublog_api, z.clublog_auto = self.cl_api.text().strip(), self.cl_auto.isChecked()
        z.eqsl_benutzer, z.eqsl_passwort = self.eq_user.text().strip(), self.eq_pw.text()
        z.eqsl_qth, z.eqsl_auto = self.eq_qth.text().strip(), self.eq_auto.isChecked()
        z.tqsl_pfad, z.lotw_standort = self.tqsl.text().strip(), self.lotw_ort.text().strip()
        z.lotw_auto = self.lotw_auto.isChecked()
        z.udp_wsjtx, z.udp_wsjtx_ziel = self.wsjtx.isChecked(), self.wsjtx_ziel.text().strip()
        z.udp_adif, z.udp_adif_ziel = self.adifudp.isChecked(), self.adifudp_ziel.text().strip()


class CabrilloDialog(QDialog):
    """Cabrillo 3.0 für ein Contest-Log: Zeitraum (UTC) oder Auswahl, Contest, Kategorien, Austausch, Angaben zur
    Station; Vorschau und Warnungen (fehlende Nummern, Locator) vor dem Speichern."""

    def __init__(self, saetze_alle: list[dict], saetze_auswahl: list[dict], rufzeichen: str, locator: str, vorgabe,
                 parent=None):
        import datetime as dt

        from PySide6.QtCore import QDateTime, QTimeZone
        from PySide6.QtWidgets import QComboBox, QDateTimeEdit, QPlainTextEdit, QSpinBox

        from hamtoolbox.dienste import cabrillo
        super().__init__(parent)
        self.setWindowTitle("Cabrillo export (contest log)")
        self.resize(980, 760)
        self.alle, self.auswahl, self.ruf, self.loc, self.v = saetze_alle, saetze_auswahl, rufzeichen, locator, vorgabe
        self._c = cabrillo
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        links = QFormLayout()
        self.contest = QComboBox()
        self.contest.setEditable(True)
        self.contest.addItems([vorgabe.contest] if vorgabe.contest else [])
        self.contest.setCurrentText(vorgabe.contest)
        self.contest.setToolTip("Contest ID according to the rules (Cabrillo “CONTEST:”), e.g. WW-DIGI")
        links.addRow("Contest", self.contest)
        utc = QTimeZone.utc()
        heute = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        self.von = QDateTimeEdit(QDateTime.fromSecsSinceEpoch(int(heute.timestamp()), utc))
        self.bis = QDateTimeEdit(QDateTime.fromSecsSinceEpoch(int(time.time()) + 60, utc))
        for w in (self.von, self.bis):
            w.setTimeZone(utc)
            w.setDisplayFormat("yyyy-MM-dd HH:mm 'UTC'")
            w.setCalendarPopup(True)
        zr = QHBoxLayout()
        zr.addWidget(self.von)
        zr.addWidget(QLabel("to"))
        zr.addWidget(self.bis)
        links.addRow("Period", zr)
        self.nur_auswahl = QCheckBox(f"only the selected QSOs ({len(saetze_auswahl)})")
        self.nur_auswahl.setEnabled(bool(saetze_auswahl))
        self.nur_auswahl.setChecked(bool(saetze_auswahl))
        links.addRow("", self.nur_auswahl)
        self.austausch = QComboBox()
        for k, t in cabrillo.AUSTAUSCH.items():
            self.austausch.addItem(t, k)
        self.austausch.setCurrentIndex(max(0, self.austausch.findData(vorgabe.austausch)))
        links.addRow("Exchange", self.austausch)
        self.erste = QSpinBox()
        self.erste.setRange(1, 99999)
        self.erste.setValue(vorgabe.erste_nummer)
        links.addRow("First own number", self.erste)
        self.snr = QCheckBox("S/N reports (dB) of digital modes as 599")
        self.snr.setChecked(vorgabe.snr_als_599)
        links.addRow("", self.snr)

        def wahl(werte, aktuell):
            cb = QComboBox()
            cb.addItems(werte)
            cb.setCurrentText(aktuell)
            return cb
        self.operator = wahl(cabrillo.KAT_OPERATOR, vorgabe.operator)
        self.leistung = wahl(cabrillo.KAT_LEISTUNG, vorgabe.leistung)
        self.assistiert = wahl(cabrillo.KAT_ASSISTIERT, vorgabe.assistiert)
        self.sender = wahl(cabrillo.KAT_SENDER, vorgabe.sender)
        kat = QHBoxLayout()
        for w in (self.operator, self.leistung, self.assistiert, self.sender):
            kat.addWidget(w)
        links.addRow("Category", kat)
        oben.addLayout(links, 3)
        rechts = QFormLayout()
        self.name, self.email, self.location, self.operators = (QLineEdit(x) for x in (
            vorgabe.name, vorgabe.email, vorgabe.location, vorgabe.operators))
        self.location.setPlaceholderText("e.g. DL (depending on the rules)")
        self.operators.setPlaceholderText(rufzeichen)
        self.adresse = QPlainTextEdit(vorgabe.adresse)
        self.adresse.setMaximumHeight(60)
        self.soapbox = QPlainTextEdit(vorgabe.soapbox)
        self.soapbox.setMaximumHeight(50)
        for t, w in (("Name", self.name), ("E-Mail", self.email), ("Address", self.adresse), ("LOCATION", self.location),
                     ("Operators", self.operators), ("Soapbox", self.soapbox)):
            rechts.addRow(t, w)
        oben.addLayout(rechts, 2)
        lay.addLayout(oben)
        self.vorschau = QPlainTextEdit()
        self.vorschau.setReadOnly(True)
        schrift = festbreit(self.vorschau.font())
        self.vorschau.setFont(schrift)
        lay.addWidget(self.vorschau, 2)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color: #f2a54a")
        lay.addWidget(self.warn)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText("Save …")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancel")
        bb.accepted.connect(self._speichern)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        for w in (self.contest.lineEdit(), self.name, self.email, self.location, self.operators):
            w.textChanged.connect(self.aktualisieren)
        for w in (self.austausch, self.operator, self.leistung, self.assistiert, self.sender):
            w.currentIndexChanged.connect(self.aktualisieren)
        for w in (self.von, self.bis):
            w.dateTimeChanged.connect(self.aktualisieren)
        for w in (self.nur_auswahl, self.snr):
            w.toggled.connect(self.aktualisieren)
        self.erste.valueChanged.connect(self.aktualisieren)
        self.adresse.textChanged.connect(self.aktualisieren)
        self.soapbox.textChanged.connect(self.aktualisieren)
        self.ergebnis = None
        self.aktualisieren()
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def _vorgabe(self):
        v = self.v
        v.contest = self.contest.currentText().strip().upper()
        v.austausch = self.austausch.currentData()
        v.operator, v.leistung = self.operator.currentText(), self.leistung.currentText()
        v.assistiert, v.sender = self.assistiert.currentText(), self.sender.currentText()
        v.name, v.email = self.name.text().strip(), self.email.text().strip()
        v.location, v.operators = self.location.text().strip(), self.operators.text().strip().upper()
        v.adresse, v.soapbox = self.adresse.toPlainText().strip(), self.soapbox.toPlainText().strip()
        v.snr_als_599, v.erste_nummer = self.snr.isChecked(), self.erste.value()
        return v

    def saetze(self) -> list[dict]:
        import datetime as dt
        if self.nur_auswahl.isChecked():
            return self.auswahl
        von = dt.datetime.fromtimestamp(self.von.dateTime().toSecsSinceEpoch(), dt.timezone.utc)
        bis = dt.datetime.fromtimestamp(self.bis.dateTime().toSecsSinceEpoch(), dt.timezone.utc)
        return self._c.zeitraum(self.alle, von, bis)

    def aktualisieren(self, *_a) -> None:
        self.ergebnis = self._c.erzeugen(self.saetze(), self.ruf, self.loc, self._vorgabe())
        self.vorschau.setPlainText(self.ergebnis.text.replace("\r\n", "\n"))
        w = self.ergebnis.warnungen
        self.warn.setText(f"{self.ergebnis.qsos} QSOs. " + (f"{len(w)} {'note' if len(w) == 1 else 'notes'}: "
                                                            + "; ".join(w[:6])
                                                            + (" …" if len(w) > 6 else "") if w else "No notes."))

    def _speichern(self) -> None:
        if not self.ergebnis or not self.ergebnis.qsos:
            QMessageBox.information(self, "Cabrillo", "No QSOs in the chosen period.")
            return
        vorschlag = str(Path.home() / f"{(self.ruf or 'log').replace('/', '-')}.log")
        pfad, _ = QFileDialog.getSaveFileName(self, "Save Cabrillo", vorschlag, "Cabrillo (*.log *.cbr)")
        if not pfad:
            return
        Path(pfad).write_text(self.ergebnis.text, encoding="ascii", errors="replace", newline="")
        self.pfad = pfad
        self.accept()
