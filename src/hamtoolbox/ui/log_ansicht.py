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

SPALTEN = ("Datum", "UTC", "Rufzeichen", "Band", "Betriebsart", "Frequenz", "gesendet", "empfangen", "Locator",
           "QRZ", "Club Log", "eQSL", "LoTW", "DCL", "Kommentar")
STATUS = (("qrz", 9), ("clublog", 10), ("eqsl", 11), ("lotw", 12), ("dcl", 13))
NAMEN = {"qrz": "QRZ.com", "clublog": "Club Log", "eqsl": "eQSL", "lotw": "LoTW (TQSL)",
         "udp_wsjtx": "Lokal: WSJT-X-UDP", "udp_adif": "Lokal: ADIF-UDP"}


class LogFenster(QWidget):
    """Eigenes Fenster (aus dem Menü), damit das Log in jeder Betriebsart erreichbar ist."""

    zugaenge_geaendert = Signal()
    _fertig = Signal(str, object, object)          # Dienst, Indizes, Ergebnisse

    def __init__(self, buch: logbuch.Logbuch, zugaenge: logserver.Zugaenge, rufzeichen: str = "", parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Logbuch")
        self.resize(1100, 600)
        self.buch, self.z, self.rufzeichen = buch, zugaenge, rufzeichen
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen: Rufzeichen, Band, Betriebsart, Locator, Datum …")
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
        knoepfe = QHBoxLayout()
        export = QPushButton("ADIF exportieren …")
        export.clicked.connect(self._exportieren)
        knoepfe.addWidget(export)
        imp = QPushButton("ADIF importieren …")
        imp.clicked.connect(self._importieren)
        knoepfe.addWidget(imp)
        loeschen = QPushButton("Löschen")
        loeschen.setShortcut(QKeySequence.StandardKey.Delete)
        loeschen.clicked.connect(self._loeschen)
        knoepfe.addWidget(loeschen)
        knoepfe.addSpacing(16)
        self.hoch = QPushButton("Hochladen ▾")
        self._hoch_menue = QMenu(self)
        self.hoch.setMenu(self._hoch_menue)
        self._hoch_menue.aboutToShow.connect(self._menue_fuellen)
        knoepfe.addWidget(self.hoch)
        dcl = QPushButton("DCL-Datei …")
        dcl.setToolTip("DCL (DARC) hat keine Upload-Schnittstelle: noch nicht gemeldete QSOs als ADIF speichern, auf "
                       "dcl.darc.de hochladen und danach als gemeldet markieren")
        dcl.clicked.connect(self._dcl)
        knoepfe.addWidget(dcl)
        knoepfe.addStretch(1)
        zug = QPushButton("Zugänge …")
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
        self.anzahl.setText(f"{sichtbar} von {len(self._saetze)} QSOs")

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
        pfad, _ = QFileDialog.getSaveFileName(self, "ADIF exportieren", vorschlag, "ADIF (*.adi *.adif)")
        if pfad:
            n = self.buch.exportieren(Path(pfad), self._auswahl())
            self.zustand.setText(f"{n} QSOs {'(Auswahl) ' if markiert else ''}exportiert: {pfad}")

    def _importieren(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "ADIF importieren", str(Path.home()), "ADIF (*.adi *.adif);;"
                                              "Alle Dateien (*)")
        if pfad:
            neu, doppelt = self.buch.importieren(Path(pfad))
            self.neu_laden()
            self.zustand.setText(f"{neu} QSOs übernommen, {doppelt} schon vorhanden")

    def _loeschen(self) -> None:
        idx = sorted({self.tabelle.item(i.row(), 0).data(Qt.ItemDataRole.UserRole)
                      for i in self.tabelle.selectedIndexes()})
        if not idx:
            return
        if QMessageBox.question(self, "Löschen", f"{len(idx)} QSO(s) endgültig aus dem Logbuch löschen?") != \
                QMessageBox.StandardButton.Yes:
            return
        self.buch.loeschen(idx)
        self.neu_laden()
        self.zustand.setText(f"{len(idx)} QSO(s) gelöscht")

    # --- Hochladen -----------------------------------------------------------------------------
    def _menue_fuellen(self) -> None:
        self._hoch_menue.clear()
        for d in ("qrz", "clublog", "eqsl", "lotw", "udp_wsjtx", "udp_adif"):
            a = self._hoch_menue.addAction(f"{NAMEN[d]}: Auswahl bzw. sichtbare")
            a.setEnabled(logserver.eingerichtet(d, self.z))
            a.triggered.connect(lambda _=False, d=d: self.hochladen(d, self._auswahl()))
            if d in logbuch.DIENSTE:
                b = self._hoch_menue.addAction(f"{NAMEN[d]}: alle noch nicht hochgeladenen")
                b.setEnabled(logserver.eingerichtet(d, self.z))
                b.triggered.connect(lambda _=False, d=d: self.hochladen(d, self.buch.offen(d)))
            self._hoch_menue.addSeparator()

    def hochladen(self, dienst: str, idx: list[int]) -> None:
        if not idx:
            self.zustand.setText("Nichts hochzuladen")
            return
        saetze = self.buch.lesen()
        auswahl = [saetze[i] for i in idx if 0 <= i < len(saetze)]
        self.zustand.setText(f"{NAMEN[dienst]}: lade {len(auswahl)} QSO(s) hoch …")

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
        self.zustand.setText(f"{NAMEN[dienst]}: {sum(e.ok for e in erg)} von {len(erg)} erfolgreich"
                             + (f" – {fehler[0].meldung}" if fehler else (f" – {erg[0].meldung}" if erg else "")))

    def _dcl(self) -> None:
        offen = self.buch.offen("dcl")
        if not offen:
            self.zustand.setText("DCL: alle QSOs sind schon gemeldet")
            return
        pfad, _ = QFileDialog.getSaveFileName(self, "ADIF für DCL speichern",
                                              str(Path.home() / f"dcl_{time.strftime('%Y%m%d')}.adi"), "ADIF (*.adi)")
        if not pfad:
            return
        n = self.buch.exportieren(Path(pfad), offen)
        if QMessageBox.question(self, "DCL", f"{n} QSOs gespeichert: {pfad}\n\nDatei jetzt auf dcl.darc.de hochladen "
                                "(Weboberfläche). Nach erfolgreichem Upload als gemeldet markieren?") == \
                QMessageBox.StandardButton.Yes:
            self.buch.status_setzen(offen, "dcl")
            self.neu_laden()

    def _zugaenge(self) -> None:
        d = ZugaengeDialog(self.z, self)
        if d.exec():
            d.uebernehmen()
            self.zugaenge_geaendert.emit()


class ZugaengeDialog(QDialog):
    """Zugangsdaten der Logserver und lokale Weitergabe; „automatisch“ lädt jedes neue QSO sofort hoch."""

    def __init__(self, z: logserver.Zugaenge, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Logserver und lokale Logprogramme")
        self.z = z
        lay = QVBoxLayout(self)
        hinweis = QLabel("Die Zugangsdaten stehen in der Einstellungsdatei (nur für dich lesbar). Club Log braucht "
                         "zusätzlich einen Anwendungsschlüssel, den Club Log auf Anfrage vergibt; QRZ.com setzt ein "
                         "Abonnement voraus. LoTW lädt über das installierte TQSL mit deinem Zertifikat hoch.")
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
        f.addRow("API-Schlüssel", self.qrz)
        self.qrz_auto = QCheckBox("jedes neue QSO sofort hochladen")
        self.qrz_auto.setChecked(z.qrz_auto)
        f.addRow("", self.qrz_auto)
        f = gruppe("Club Log")
        self.cl_mail, self.cl_pw, self.cl_api = feld(z.clublog_email), feld(z.clublog_passwort, True), \
            feld(z.clublog_api, True)
        f.addRow("E-Mail", self.cl_mail)
        f.addRow("Passwort (Anwendungspasswort)", self.cl_pw)
        f.addRow("Anwendungsschlüssel", self.cl_api)
        self.cl_auto = QCheckBox("jedes neue QSO sofort hochladen")
        self.cl_auto.setChecked(z.clublog_auto)
        f.addRow("", self.cl_auto)
        f = gruppe("eQSL")
        self.eq_user, self.eq_pw, self.eq_qth = feld(z.eqsl_benutzer), feld(z.eqsl_passwort, True), feld(z.eqsl_qth)
        f.addRow("Benutzer", self.eq_user)
        f.addRow("Passwort", self.eq_pw)
        f.addRow("QTH-Spitzname (optional)", self.eq_qth)
        self.eq_auto = QCheckBox("jedes neue QSO sofort hochladen")
        self.eq_auto.setChecked(z.eqsl_auto)
        f.addRow("", self.eq_auto)
        f = gruppe("LoTW über TQSL")
        self.tqsl, self.lotw_ort = feld(z.tqsl_pfad), feld(z.lotw_standort)
        f.addRow("TQSL", self.tqsl)
        f.addRow("Station Location", self.lotw_ort)
        self.lotw_auto = QCheckBox("jedes neue QSO sofort hochladen")
        self.lotw_auto.setChecked(z.lotw_auto)
        f.addRow("", self.lotw_auto)
        f = gruppe("Lokale Logprogramme (UDP)")
        self.wsjtx = QCheckBox("WSJT-X-Protokoll (Log4OM, N1MM, GridTracker, JTAlert → HRD, DXKeeper …)")
        self.wsjtx.setChecked(z.udp_wsjtx)
        self.wsjtx_ziel = feld(z.udp_wsjtx_ziel)
        f.addRow(self.wsjtx)
        f.addRow("Ziel", self.wsjtx_ziel)
        self.adifudp = QCheckBox("ADIF über UDP (z. B. QSO-Weiterleitung des HRD Logbook)")
        self.adifudp.setChecked(z.udp_adif)
        self.adifudp_ziel = feld(z.udp_adif_ziel)
        f.addRow(self.adifudp)
        f.addRow("Ziel", self.adifudp_ziel)
        if z.gesperrt:
            frei = QPushButton(f"Abgeschaltet nach Anmeldefehler: {', '.join(z.gesperrt)} – wieder einschalten")
            frei.clicked.connect(lambda: (z.gesperrt.clear(), frei.setEnabled(False)))
            lay.addWidget(frei)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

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
