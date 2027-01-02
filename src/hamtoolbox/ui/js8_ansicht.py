"""Arbeitsplatz „JS8“ (wie JS8Call): Bandaktivität je Frequenz, Anrufliste, Verlauf der gerichteten Nachrichten,
Eingabe mit Vorschau der Rahmen, Abfragen an die gewählte Station (SNR?, GRID?, INFO?, STATUS?, HEARING?,
QUERY MSGS, MSG, MSG TO:, Relais), Heartbeat/CQ, AUTO-Antworten und Postfach.

Die Ansicht hält keine Funklogik: Protokoll und Sendefolge (`hamtoolbox.modi.js8.protokoll`) liegen im Hauptfenster;
die Ansicht meldet Wünsche über Signale und zeigt Ereignisse an."""

from __future__ import annotations

import html
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu, QPlainTextEdit,
                               QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser,
                               QVBoxLayout, QWidget)

from hamtoolbox.modi.js8 import protokoll as p
from hamtoolbox.modi.js8.modem import SUBMODI
from hamtoolbox.ui.umbruch import UmbruchZeile, gruppe, hoehe_sichern, platz_fuer_hinweis

_SUBMODUS_TEXT = {k: f"{k} ({s.periode_s} s, {s.bandbreite_hz:.0f} Hz, down to {s.schwelle_db} dB)" for k, s in
                  SUBMODI.items()}


def _zelle(text: str, ausrichtung=None) -> QTableWidgetItem:
    z = QTableWidgetItem(text)
    z.setFlags(z.flags() & ~Qt.ItemFlag.ItemIsEditable)
    if ausrichtung is not None:
        z.setTextAlignment(ausrichtung)
    return z


class Js8Einstellungen(QDialog):
    """Info, Status, Gruppen und Automatik (Sperr-/Nur-Liste, Heartbeat-Intervall)."""

    def __init__(self, e: p.Js8Einstellung, parent=None):
        super().__init__(parent)
        self.setWindowTitle("JS8 – station and automation")
        f = QFormLayout(self)
        self.info = QLineEdit(e.info)
        self.info.setPlaceholderText("e.g. HACKRF 10MW DIPOLE")
        self.status = QLineEdit(e.status)
        self.status.setPlaceholderText("e.g. QRV, IDLE")
        self.gruppen = QLineEdit(" ".join(e.gruppen))
        self.gruppen.setPlaceholderText("@GROUP/1 @NET …")
        for feld in (self.info, self.gruppen):
            platz_fuer_hinweis(feld)
        self.sperr = QLineEdit(" ".join(e.sperrliste))
        self.nur = QLineEdit(" ".join(e.nur_liste))
        self.hb_min = QSpinBox()
        self.hb_min.setRange(0, 120)
        self.hb_min.setSuffix(" min")
        self.hb_min.setSpecialValueText("off")
        self.hb_min.setValue(e.hb_intervall_min)
        self.alter = QSpinBox()
        self.alter.setRange(0, 240)
        self.alter.setSuffix(" min")
        self.alter.setSpecialValueText("unlimited")
        self.alter.setValue(e.alter_min)
        self.relais_aus = QCheckBox("Reject relay (>) and MSG TO:")
        self.relais_aus.setChecked(e.relais_aus)
        self.allcall = QCheckBox("Do not answer @ALLCALL queries")
        self.allcall.setChecked(e.allcall_meiden)
        self.ident = QCheckBox("Prefix own callsign to text without addressee")
        self.ident.setChecked(e.identifizieren)
        self.bestaetigen = QCheckBox("Ask before sending automatic replies")
        self.bestaetigen.setChecked(e.antwort_bestaetigen)
        f.addRow("INFO (reply to INFO?)", self.info)
        f.addRow("STATUS (reply to STATUS?)", self.status)
        f.addRow("Own groups", self.gruppen)
        f.addRow("No automation for", self.sperr)
        f.addRow("Automation only for (empty = all)", self.nur)
        f.addRow("Heartbeat automatically every", self.hb_min)
        f.addRow("HEARING?/QUERY CALL: stations up to", self.alter)
        f.addRow(self.relais_aus)
        f.addRow(self.allcall)
        f.addRow(self.ident)
        f.addRow(self.bestaetigen)
        k = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        k.accepted.connect(self.accept)
        k.rejected.connect(self.reject)
        f.addRow(k)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def uebernehmen(self, e: p.Js8Einstellung) -> None:
        e.info, e.status = self.info.text().strip().upper(), self.status.text().strip().upper()
        e.gruppen = [g if g.startswith("@") else "@" + g for g in self.gruppen.text().upper().split()]
        e.sperrliste = self.sperr.text().upper().split()
        e.nur_liste = self.nur.text().upper().split()
        e.hb_intervall_min = self.hb_min.value()
        e.alter_min = self.alter.value()
        e.relais_aus = self.relais_aus.isChecked()
        e.allcall_meiden = self.allcall.isChecked()
        e.identifizieren = self.ident.isChecked()
        e.antwort_bestaetigen = self.bestaetigen.isChecked()


class PostfachDialog(QDialog):
    def __init__(self, postfach: p.Postfach, parent=None):
        super().__init__(parent)
        self.postfach = postfach
        self.setWindowTitle("JS8 – inbox")
        self.resize(820, 420)
        lay = QVBoxLayout(self)
        self.tabelle = QTableWidget(0, 6)
        self.tabelle.setHorizontalHeaderLabels(["No.", "Type", "UTC", "From", "To", "Text"])
        self.tabelle.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.verticalHeader().hide()
        lay.addWidget(self.tabelle)
        unten = QHBoxLayout()
        self.gelesen = QPushButton("Mark as read")
        self.gelesen.clicked.connect(self._gelesen)
        self.loeschen = QPushButton("Delete")
        self.loeschen.clicked.connect(self._loeschen)
        unten.addWidget(self.gelesen)
        unten.addWidget(self.loeschen)
        unten.addStretch(1)
        zu = QPushButton("Close")
        zu.clicked.connect(self.accept)
        unten.addWidget(zu)
        lay.addLayout(unten)
        self._fuellen()

    ARTEN = {"UNREAD": "unread", "READ": "read", "STORE": "for others", "DELIVERED": "delivered"}

    def _fuellen(self) -> None:
        self.tabelle.setRowCount(0)
        for e in reversed(self.postfach.eintraege):
            r = self.tabelle.rowCount()
            self.tabelle.insertRow(r)
            q = e["params"]
            for i, t in enumerate((str(e["id"]), self.ARTEN.get(e["art"], e["art"]), q.get("UTC", ""),
                                   q.get("FROM", ""), q.get("TO", ""), q.get("TEXT", ""))):
                z = _zelle(t)
                if e["art"] == "UNREAD":
                    f = z.font()
                    f.setBold(True)
                    z.setFont(f)
                self.tabelle.setItem(r, i, z)
        self.tabelle.resizeColumnsToContents()

    def _gewaehlt(self) -> list[int]:
        return sorted({int(self.tabelle.item(i.row(), 0).text()) for i in self.tabelle.selectedIndexes()})

    def _gelesen(self) -> None:
        for nr in self._gewaehlt():
            self.postfach.gelesen(nr)
        self._fuellen()

    def _loeschen(self) -> None:
        for nr in self._gewaehlt():
            self.postfach.loeschen(nr)
        self._fuellen()


class Js8Ansicht(QWidget):
    senden = Signal(str, str)                # Text, gewählte Station
    abbrechen = Signal()
    heartbeat = Signal()
    cq = Signal()
    submodus_geaendert = Signal(str)
    einstellung_geaendert = Signal()
    freigabe_geaendert = Signal(bool)
    station_gewaehlt = Signal(str)
    loggen = Signal(str)                     # QSO mit der gewählten Station ins Logbuch
    offset_gewaehlt = Signal(int)            # Klick in die Bandaktivität: TX/RX dorthin

    def __init__(self, einst: p.Js8Einstellung, parent=None):
        super().__init__(parent)
        self.e = einst
        self.protokoll: p.Protokoll | None = None
        self.vorschau_fn = None              # Text → Rahmentexte (vom Hauptfenster gesetzt)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        self.kopf = QLabel("Choose a band with mode JS8")
        lay.addWidget(self.kopf)

        oben = UmbruchZeile()                # bricht bei schmalem Fenster um
        self.freigabe = QCheckBox("Enable TX")
        self.freigabe.setToolTip("Only then HAM Operator Toolbox transmits – including heartbeat acknowledgements and AUTO replies")
        self.freigabe.toggled.connect(self.freigabe_geaendert)
        oben.addWidget(self.freigabe)
        self.submodus = QComboBox()
        for k, t in _SUBMODUS_TEXT.items():
            self.submodus.addItem(t, k)
        self.submodus.setCurrentIndex(max(0, self.submodus.findData(einst.submodus)))
        self.submodus.currentIndexChanged.connect(self._submodus)
        oben.addWidget(gruppe(QLabel("Speed"), self.submodus))
        self.mehrfach = QCheckBox("decode all")
        self.mehrfach.setToolTip("Receive Normal, Fast, Turbo and Slow at the same time (like multi-decode in JS8Call); "
                                 "transmission uses the chosen speed")
        self.mehrfach.setChecked(einst.mehrfach)
        self.mehrfach.toggled.connect(self._mehrfach)
        oben.addWidget(self.mehrfach)
        self.auto = QCheckBox("AUTO")
        self.auto.setToolTip("Answer queries (SNR?, GRID?, INFO?, …) automatically. Without AUTO the "
                             "reply is put into the input field.")
        self.auto.setChecked(einst.autoantwort)
        self.auto.toggled.connect(lambda an: self._setze("autoantwort", an))
        oben.addWidget(self.auto)
        self.hb = QCheckBox("HB")
        self.hb.setToolTip("Heartbeat operation: send heartbeats and (with AUTO) acknowledge other heartbeats")
        self.hb.setChecked(einst.hb_betrieb)
        self.hb.toggled.connect(lambda an: self._setze("hb_betrieb", an))
        oben.addWidget(self.hb)
        self.hb_ack = QCheckBox("ACK HB")
        self.hb_ack.setChecked(einst.hb_quittung)
        self.hb_ack.toggled.connect(lambda an: self._setze("hb_quittung", an))
        oben.addWidget(self.hb_ack)
        self.hb_knopf = QPushButton("Heartbeat")
        self.hb_knopf.clicked.connect(self.heartbeat)
        self.cq_knopf = QPushButton("CQ")
        self.cq_knopf.clicked.connect(self.cq)
        oben.addWidget(gruppe(self.hb_knopf, self.cq_knopf))
        self.postfach_knopf = QPushButton("Inbox")
        self.postfach_knopf.clicked.connect(self._postfach)
        einst_knopf = QPushButton("Station …")
        einst_knopf.clicked.connect(self._einstellungen)
        oben.addWidget(gruppe(self.postfach_knopf, einst_knopf))
        lay.addLayout(oben)

        teiler = QSplitter(Qt.Orientation.Horizontal)
        self.band = QTableWidget(0, 4)
        self.band.setHorizontalHeaderLabels(["Hz", "Age", "SNR", "Band activity"])
        self.band.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.band.verticalHeader().hide()
        self.band.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.band.cellDoubleClicked.connect(self._band_doppelklick)
        self.rufe = QTableWidget(0, 5)
        self.rufe.setHorizontalHeaderLabels(["Callsign", "SNR", "Grid", "Hz", "Last heard"])
        self.rufe.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.rufe.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)   # Rufzeichen: Rest
        self.rufe.verticalHeader().hide()
        self.rufe.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rufe.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rufe.itemSelectionChanged.connect(self._ruf_gewaehlt)
        self.menue_zusatz = None                     # (Menü, Rufzeichen, Locator) → weitere Einträge
        self.rufe.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.rufe.customContextMenuRequested.connect(self._ruf_menue)
        teiler.addWidget(self.band)
        teiler.addWidget(self.rufe)
        teiler.setStretchFactor(0, 3)
        teiler.setStretchFactor(1, 2)

        unten = QWidget()
        ul = QVBoxLayout(unten)
        ul.setContentsMargins(0, 0, 0, 0)
        self.verlauf = QTextBrowser()
        self.verlauf.setOpenLinks(False)
        ul.addWidget(self.verlauf, 1)
        abfragen = UmbruchZeile()
        self.gewaehlt = QLabel("No station selected (click a callsign)")
        abfragen.addWidget(self.gewaehlt)
        self._abfrageknoepfe = []
        for text, befehl in (("SNR?", "SNR?"), ("GRID?", "GRID?"), ("INFO?", "INFO?"), ("STATUS?", "STATUS?"),
                             ("HEARING?", "HEARING?"), ("QUERY MSGS", "QUERY MSGS"), ("AGN?", "AGN?"),
                             ("ACK", "ACK"), ("73", "73")):
            k = QPushButton(text)
            k.clicked.connect(lambda _=False, b=befehl: self._abfrage(b))
            abfragen.addWidget(k)
            self._abfrageknoepfe.append(k)
        mehr = QPushButton("More …")
        menue = QMenu(mehr)
        menue.addAction("Have a message stored (MSG) …", lambda: self._text_mit("MSG "))
        menue.addAction("Message for a third party (MSG TO:) …", self._msg_to)
        menue.addAction("Send via relay (>) …", self._relais)
        menue.addAction("Fetch message (QUERY MSG No.) …", self._query_msg)
        menue.addAction("Search station (QUERY CALL) …", self._query_call)
        menue.addAction("@ALLCALL", lambda: self._an("@ALLCALL"))
        mehr.setMenu(menue)
        abfragen.addWidget(mehr)
        self._abfrageknoepfe.append(mehr)
        log_knopf = QPushButton("Log …")
        log_knopf.setToolTip("Log the QSO with the selected station (ADIF MFSK/JS8)")
        log_knopf.clicked.connect(lambda: self._station and self.loggen.emit(self._station))
        self._abfrageknoepfe.insert(0, log_knopf)
        abwaehlen = QPushButton("Deselect")
        abwaehlen.clicked.connect(self.abwaehlen)
        abfragen.addWidget(gruppe(log_knopf, abwaehlen))
        ul.addLayout(abfragen)
        eingabe = QHBoxLayout()
        self.eingabe = QPlainTextEdit()
        self.eingabe.setPlaceholderText("Enter message (capital letters) – without addressee to the selected station")
        self.eingabe.setMaximumHeight(64)
        self.eingabe.textChanged.connect(self._vorschau)
        eingabe.addWidget(self.eingabe, 1)
        knoepfe = QVBoxLayout()
        self.senden_knopf = QPushButton("Send")
        self.senden_knopf.setDefault(True)
        self.senden_knopf.clicked.connect(self._senden)
        self.halt = QPushButton("Abort")
        self.halt.clicked.connect(self.abbrechen)
        knoepfe.addWidget(self.senden_knopf)
        knoepfe.addWidget(self.halt)
        eingabe.addLayout(knoepfe)
        ul.addLayout(eingabe)
        self.vorschau = QLabel("")
        self.vorschau.setWordWrap(True)
        self.vorschau.setStyleSheet("color:#888")
        ul.addWidget(self.vorschau)
        self.zustand = QLabel("")
        ul.addWidget(self.zustand)
        hoehe_sichern(unten)                         # der Teiler kennt sonst nur eine Zeile Abfrageknöpfe

        senkrecht = QSplitter(Qt.Orientation.Vertical)
        senkrecht.addWidget(teiler)
        senkrecht.addWidget(unten)
        senkrecht.setStretchFactor(0, 1)
        senkrecht.setStretchFactor(1, 1)
        lay.addWidget(senkrecht, 1)
        self._station = ""
        self._abfragen_freigeben()
        self._uhr = QTimer(self)
        self._uhr.timeout.connect(self.aktualisieren)
        self._uhr.start(5000)

    # ----------------------------------------------------------------------------------------- Bedienung
    def _setze(self, feld: str, wert) -> None:
        setattr(self.e, feld, wert)
        self.einstellung_geaendert.emit()

    def _mehrfach(self, an: bool) -> None:
        self.e.mehrfach = an
        self.einstellung_geaendert.emit()
        self.submodus_geaendert.emit(self.e.submodus)          # Empfang neu einrichten

    def _submodus(self) -> None:
        self.e.submodus = self.submodus.currentData()
        self.submodus_geaendert.emit(self.e.submodus)
        self.einstellung_geaendert.emit()
        self._vorschau()

    def _einstellungen(self) -> None:
        d = Js8Einstellungen(self.e, self)
        if d.exec():
            d.uebernehmen(self.e)
            self.einstellung_geaendert.emit()

    def _postfach(self) -> None:
        if self.protokoll is None:
            return
        PostfachDialog(self.protokoll.postfach, self).exec()
        self.postfach_zaehlen()

    def postfach_zaehlen(self) -> None:
        n = self.protokoll.postfach.ungelesen() if self.protokoll else 0
        self.postfach_knopf.setText(f"Inbox ({n} new)" if n else "Inbox")
        self.postfach_knopf.setStyleSheet("font-weight:bold; color:#2e7d32" if n else "")

    def _abfragen_freigeben(self) -> None:
        for k in self._abfrageknoepfe[:-1]:
            k.setEnabled(bool(self._station))

    def _ruf_gewaehlt(self) -> None:
        zeilen = self.rufe.selectionModel().selectedRows()
        ruf = self.rufe.item(zeilen[0].row(), 0).text() if zeilen else ""
        self.waehle(ruf)

    def waehle(self, ruf: str) -> None:
        self._station = ruf
        self.gewaehlt.setText(f"Selected: <b>{html.escape(ruf)}</b>" if ruf else
                              "No station selected (click a callsign)")
        if self.protokoll is not None:
            self.protokoll.gewaehlt = ruf
        self._abfragen_freigeben()
        self.station_gewaehlt.emit(ruf)
        self._vorschau()

    def abwaehlen(self) -> None:
        self.rufe.clearSelection()
        self.waehle("")

    @property
    def station(self) -> str:
        return self._station

    def _ruf_menue(self, pos) -> None:
        z = self.rufe.itemAt(pos)
        if z is None:
            return
        ruf = self.rufe.item(z.row(), 0).text()
        m = QMenu(self)
        m.addAction(f"Select {ruf}", lambda: self.waehle(ruf))
        m.addAction(f"{ruf} SNR?", lambda: self.senden.emit(f"{ruf} SNR?", ""))
        m.addAction(f"{ruf} INFO?", lambda: self.senden.emit(f"{ruf} INFO?", ""))
        m.addAction(f"{ruf} QUERY MSGS", lambda: self.senden.emit(f"{ruf} QUERY MSGS", ""))
        if self.menue_zusatz is not None:                    # z. B. „Antenne drehen“ (Rotor)
            grid = self.rufe.item(z.row(), 2)
            self.menue_zusatz(m, ruf, grid.text() if grid else "")
        m.exec(self.rufe.viewport().mapToGlobal(pos))

    def _band_doppelklick(self, zeile: int, _spalte: int) -> None:
        try:
            self.offset_gewaehlt.emit(int(self.band.item(zeile, 0).text()))
        except (AttributeError, ValueError):
            pass

    def _abfrage(self, befehl: str) -> None:
        if self._station:
            self.senden.emit(f"{self._station} {befehl}", "")

    def _an(self, ruf: str) -> None:
        self.eingabe.setPlainText(f"{ruf} ")
        self.eingabe.moveCursor(QTextCursor.MoveOperation.End)
        self.eingabe.setFocus()

    def _text_mit(self, befehl: str) -> None:
        if not self._station:
            return
        self.eingabe.setPlainText(f"{self._station} {befehl}")
        self.eingabe.moveCursor(QTextCursor.MoveOperation.End)
        self.eingabe.setFocus()

    def _msg_to(self) -> None:
        if not self._station:
            return
        ziel, ok = QInputDialog.getText(self, "MSG TO:", f"Store message at {self._station} for:")
        if ok and ziel.strip():
            self._text_mit(f"MSG TO:{ziel.strip().upper()} ")

    def _relais(self) -> None:
        if not self._station:
            return
        ziel, ok = QInputDialog.getText(self, "Relay", f"Forward via {self._station} to:")
        if ok and ziel.strip():
            self.eingabe.setPlainText(f"{self._station}>{ziel.strip().upper()} ")
            self.eingabe.moveCursor(QTextCursor.MoveOperation.End)
            self.eingabe.setFocus()

    def _query_msg(self) -> None:
        if not self._station:
            return
        nr, ok = QInputDialog.getInt(self, "QUERY MSG", f"Fetch message No. from {self._station}:", 1, 1, 99999)
        if ok:
            self.senden.emit(f"{self._station} QUERY MSG {nr}", "")

    def _query_call(self) -> None:
        if not self._station:
            return
        ruf, ok = QInputDialog.getText(self, "QUERY CALL", f"Does {self._station} hear this station?")
        if ok and ruf.strip():
            self.senden.emit(f"{self._station} QUERY CALL {ruf.strip().upper()}?", "")

    def _senden(self) -> None:
        text = " ".join(self.eingabe.toPlainText().upper().split())
        if not text:
            return
        self.senden.emit(text, self._station)
        self.eingabe.clear()

    def vorschlagen(self, text: str) -> None:
        """Antwort ohne AUTO: ins Eingabefeld (wie JS8Call), Senden mit „Senden“."""
        self.eingabe.setPlainText(text)
        self.zustand.setText("Reply prepared – send it with “Send” (AUTO is off)")

    def _vorschau(self) -> None:
        text = " ".join(self.eingabe.toPlainText().upper().split())
        if not text or self.vorschau_fn is None:
            self.vorschau.setText("")
            return
        try:
            teile = self.vorschau_fn(text, self._station)
        except Exception as exc:  # Eingabe nicht kodierbar
            self.vorschau.setText(f"Cannot be sent: {exc}")
            return
        sek = len(teile) * SUBMODI[self.e.submodus].periode_s
        self.vorschau.setText(f"{len(teile)} frames, ≈ {sek} s: " + " | ".join(html.escape(t) for t in teile))

    # ------------------------------------------------------------------------------------------ Anzeige
    def verlauf_zeile(self, text: str, eigene: bool = False, hervor: bool = False, offset: int | None = None) -> None:
        t = time.strftime("%H:%M:%S", time.gmtime())
        farbe = "#ff6b6b" if eigene else ("#4caf50" if hervor else "")
        zusatz = f" ({offset} Hz)" if offset is not None else ""
        stil = f" style='color:{farbe}'" if farbe else ""
        self.verlauf.append(f"<span style='color:#888'>{t}{zusatz}</span> <span{stil}>{html.escape(text)}</span>")

    def aktualisieren(self) -> None:
        """Bandaktivität und Anrufliste aus dem Protokoll neu zeichnen."""
        pr = self.protokoll
        if pr is None:
            return
        jetzt = pr.jetzt()
        self.band.setRowCount(0)
        for off in sorted(pr.band):
            liste = [a for a in pr.band[off] if jetzt - a.zeit < 600]
            if not liste:
                continue
            r = self.band.rowCount()
            self.band.insertRow(r)
            letzte = liste[-1]
            text = "".join(a.text for a in liste[-4:]).strip()
            werte = (str(off), p.seit(letzte.zeit, jetzt), f"{letzte.snr:+d}", text)
            for i, w in enumerate(werte):
                z = _zelle(w, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter if i < 3 else None)
                if pr.rufzeichen and pr.rufzeichen in text:
                    z.setForeground(QColor("#ff9800"))
                self.band.setItem(r, i, z)
        self.band.resizeColumnsToContents()
        gewaehlt = self._station
        self.rufe.blockSignals(True)
        self.rufe.setRowCount(0)
        for c in sorted(pr.rufe.values(), key=lambda c: -c.zeit):
            if jetzt - c.zeit > 3600:
                continue
            r = self.rufe.rowCount()
            self.rufe.insertRow(r)
            for i, w in enumerate((c.ruf, f"{c.snr:+d}" if c.snr > -60 else "", c.grid, str(c.offset),
                                   p.seit(c.zeit, jetzt))):
                self.rufe.setItem(r, i, _zelle(w))
            if c.ruf == gewaehlt:
                self.rufe.selectRow(r)
        self.rufe.blockSignals(False)
        self.postfach_zaehlen()
