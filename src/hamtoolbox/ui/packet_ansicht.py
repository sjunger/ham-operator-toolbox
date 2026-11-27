"""Reiter „Packet“: Monitor der empfangenen AX.25-Rahmen mit APRS-Auswertung, Senden von UI-Rahmen (Text,
APRS-Position aus dem Locator, Status, Nachricht) und eine Positionsbake mit festem Abstand."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QPlainTextEdit,
                               QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from hamtoolbox.modi.packet import aprs, ax25
from hamtoolbox.modi.packet import verbindung as vb

SPALTEN = ("UTC", "Von", "An", "Pfad", "Inhalt", "APRS")


WIEDERHOLUNG_S = (30.0, 60.0, 120.0)        # APRS: eigene Nachricht bis zur Bestätigung wiederholen


class PacketAnsicht(QWidget):
    senden = Signal(object)              # list[ax25.Rahmen]
    stopp = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.eigen = ""
        self.locator = ""
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Band mit Betriebsart PACKET wählen (2 m: APRS 144,800 MHz, FM, 1200 Bd)")
        lay.addWidget(self.kopf)
        self.liste = QTableWidget(0, len(SPALTEN))
        self.liste.setHorizontalHeaderLabels(SPALTEN)
        self.liste.verticalHeader().hide()
        self.liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.liste.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        k = self.liste.horizontalHeader()
        k.setMinimumSectionSize(70)          # leer nicht zusammenquetschen
        for i in range(4):
            k.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        k.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        k.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.liste.cellDoubleClicked.connect(self._doppelklick)
        lay.addWidget(self.liste, 1)
        self.menue_zusatz = None                     # (Menü, Rufzeichen, Locator) → weitere Einträge (Rotor)
        from hamtoolbox.ui import tabellen_menue
        tabellen_menue(self.liste, self, lambda z: (self.liste.item(z, 1).text(), "") if self.liste.item(z, 1) else None)

        # Zeilen: Beschriftung links, Felder wachsen mit der Breite, Knöpfe in natürlicher Breite rechts
        g = QFormLayout()
        g.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        g.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        def zeile(*teile) -> QHBoxLayout:
            h = QHBoxLayout()
            for t in teile:
                if isinstance(t, tuple):
                    h.addWidget(t[0], t[1])
                else:
                    h.addWidget(t)
            return h

        self.ssid = QSpinBox()
        self.ssid.setRange(0, 15)
        self.ssid.setValue(7)
        self.ssid.setToolTip("SSID des eigenen Rufzeichens (APRS: 7 Handfunk, 9 Mobil, 0/10 fest)")
        self.ziel = QLineEdit(aprs.TOCALL)
        self.ziel.setMaximumWidth(110)
        self.pfad = QLineEdit("WIDE1-1,WIDE2-1")
        g.addRow("SSID", zeile(self.ssid, QLabel("Ziel"), self.ziel, QLabel("Pfad"), (self.pfad, 1)))
        self.kommentar = QLineEdit("HAM Operator Toolbox")
        pos = QPushButton("Position senden")
        pos.setToolTip("APRS-Position (Mitte des Locators, Symbol Haus) mit Kommentar")
        pos.clicked.connect(self._position)
        st = QPushButton("Status senden")
        st.clicked.connect(lambda: self._rahmen(aprs.status(self.kommentar.text())))
        g.addRow("Kommentar", zeile((self.kommentar, 1), pos, st))
        self.an = QLineEdit()
        self.an.setMaximumWidth(110)
        self.an.setPlaceholderText("DL1ABC-9")
        self.nachricht = QLineEdit()
        self.nachricht.setMaxLength(67)
        self.nachricht.setPlaceholderText("Nachricht (höchstens 67 Zeichen), Eingabetaste sendet")
        self.nachricht.returnPressed.connect(self._nachricht)
        nb = QPushButton("Nachricht senden")
        nb.clicked.connect(self._nachricht)
        g.addRow("Nachricht an", zeile(self.an, (self.nachricht, 1), nb))
        self.text = QLineEdit()
        self.text.setPlaceholderText("Freier Text als UI-Rahmen, Eingabetaste sendet")
        self.text.returnPressed.connect(self._text)
        tb = QPushButton("Senden")
        tb.clicked.connect(self._text)
        g.addRow("Text (UI)", zeile((self.text, 1), tb))
        lay.addLayout(g)

        unten = QHBoxLayout()
        self.bake = QCheckBox("Positionsbake alle")
        self.bake.toggled.connect(self._bake_umschalten)
        unten.addWidget(self.bake)
        self.bake_min = QSpinBox()
        self.bake_min.setRange(10, 120)
        self.bake_min.setValue(30)
        self.bake_min.setSuffix(" min")
        self.bake_min.setToolTip("APRS-Gepflogenheit: fest nicht öfter als alle 10–30 Minuten")
        unten.addWidget(self.bake_min)
        self.auto_ack = QCheckBox("APRS-Bestätigungen")
        self.auto_ack.setToolTip("Nachrichten an mich (mit Nummer) automatisch mit ack bestätigen und eigene "
                                 "Nachrichten wiederholen, bis die Bestätigung kommt (nach 30, 60, 120 s). "
                                 "Sendet ohne weiteren Klick – nur bei freigegebenem Senden.")
        unten.addWidget(self.auto_ack)
        halt = QPushButton("Stopp")
        halt.clicked.connect(self.stopp)
        unten.addWidget(halt)
        leeren = QPushButton("Leeren")
        leeren.clicked.connect(lambda: self.liste.setRowCount(0))
        unten.addWidget(leeren)
        unten.addStretch(1)
        lay.addLayout(unten)
        self.zustand = QLabel("")
        lay.addWidget(self.zustand)

        # --- Verbindung (AX.25 verbindungsorientiert, Terminal) ---------------------------------------------
        gv = QGroupBox("Verbindung (Terminal)")
        vl = QVBoxLayout(gv)
        z = QHBoxLayout()
        z.addWidget(QLabel("Verbinden mit"))
        self.v_gegen = QLineEdit()
        self.v_gegen.setPlaceholderText("DB0XYZ-1")
        self.v_gegen.setMaximumWidth(110)
        z.addWidget(self.v_gegen)
        z.addWidget(QLabel("über"))
        self.v_ueber = QLineEdit()
        self.v_ueber.setPlaceholderText("Digipeater, z. B. DB0ABC")
        z.addWidget(self.v_ueber, 1)
        self.v_verbinden = QPushButton("Verbinden")
        self.v_verbinden.clicked.connect(lambda _c=False: self._verbinden())
        self.v_trennen = QPushButton("Trennen")
        self.v_trennen.clicked.connect(lambda _c=False: self.verbindung.trennen())
        z.addWidget(self.v_verbinden)
        z.addWidget(self.v_trennen)
        self.v_annehmen = QCheckBox("Anrufe annehmen")
        self.v_annehmen.setToolTip("Verbindungswünsche an das eigene Rufzeichen mit SSID annehmen (sendet ohne weiteren "
                                   "Klick UA und Quittungen – nur bei freigegebenem Senden)")
        self.v_annehmen.toggled.connect(lambda an: setattr(self.verbindung, "annehmen", an))
        z.addWidget(self.v_annehmen)
        vl.addLayout(z)
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setMaximumBlockCount(3000)
        self.terminal.setMinimumHeight(90)
        schrift = self.terminal.font()
        schrift.setFamily("Menlo")
        self.terminal.setFont(schrift)
        vl.addWidget(self.terminal)
        self.v_eingabe = QLineEdit()
        self.v_eingabe.setPlaceholderText("Text an die Gegenstation, Eingabetaste sendet")
        self.v_eingabe.returnPressed.connect(self._v_senden)
        vl.addWidget(self.v_eingabe)
        lay.addWidget(gv)
        self.verbindung = vb.Verbindung("NOCALL", lambda rahmen: self.senden.emit(rahmen), self._v_daten,
                                        self._v_meldung, annehmen=False)
        self._v_takt = QTimer(self)
        self._v_takt.timeout.connect(self.verbindung.takt)
        self._v_takt.start(250)
        self._v_knoepfe()
        self._bake_timer = QTimer(self)
        self._bake_timer.timeout.connect(self._position)
        self._nummer = 0
        self.offen: dict[tuple[str, str], list] = {}      # (an, Nummer) → [Info, Versuche, nächster Versuch]
        self._wiederholung = QTimer(self)
        self._wiederholung.timeout.connect(self._wiederholen)
        self._wiederholung.start(5_000)

    # --- Verbindung -----------------------------------------------------------------------------
    def setze_baud(self, baud: int) -> None:
        """Wartezeiten an die Übertragungsrate anpassen (Rahmen von 128 Bytes: 300 Bd ≈ 4 s, 9600 Bd ≈ 0,1 s)."""
        e = self.verbindung.einst
        e.t1_s = {300: 25.0, 1200: 8.0, 9600: 4.0}.get(baud, 8.0)
        e.paclen = 64 if baud == 300 else 128

    def _eigen_setzen(self) -> bool:
        if not self.eigen:
            self.zustand.setText("Ohne Rufzeichen wird nicht gesendet (Einstellungen → Station)")
            return False
        if self.verbindung.zustand == vb.GETRENNT:
            self.verbindung.eigen = self.quelle()
        return True

    def _verbinden(self) -> None:
        if not self._eigen_setzen():
            return
        try:
            self.verbindung.verbinden(self.v_gegen.text().strip().upper(), self.v_ueber.text().strip().upper())
        except ValueError as exc:
            self.zustand.setText(str(exc))
        self._v_knoepfe()

    def _v_senden(self) -> None:
        t = self.v_eingabe.text()
        if not t:
            return
        if self.verbindung.zustand != vb.VERBUNDEN:
            self.zustand.setText("Nicht verbunden")
            return
        self.verbindung.schreiben((t + "\r").encode("latin-1", errors="replace"))
        self._v_ausgabe(t + "\n", eigene=True)
        self.v_eingabe.clear()

    def _v_daten(self, daten: bytes) -> None:
        self._v_ausgabe(daten.decode("latin-1").replace("\r\n", "\n").replace("\r", "\n"))

    def _v_ausgabe(self, text: str, eigene: bool = False) -> None:
        from PySide6.QtGui import QTextCharFormat, QTextCursor
        c = self.terminal.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        f = QTextCharFormat()
        if eigene:
            f.setForeground(QColor("#d32f2f"))
        c.insertText(text, f)
        self.terminal.setTextCursor(c)
        self.terminal.ensureCursorVisible()

    def _v_meldung(self, text: str) -> None:
        self._v_ausgabe(f"*** {text}\n")
        self.zustand.setText(text)
        self._v_knoepfe()

    def _v_knoepfe(self) -> None:
        z = self.verbindung.zustand
        self.v_verbinden.setEnabled(z == vb.GETRENNT)
        self.v_trennen.setEnabled(z in (vb.VERBINDEN, vb.VERBUNDEN))
        self.v_eingabe.setEnabled(z == vb.VERBUNDEN)

    # --- Senden ---------------------------------------------------------------------------------
    def quelle(self) -> str:
        n = self.ssid.value()
        return self.eigen.upper() + (f"-{n}" if n else "")

    def _rahmen(self, info: str) -> None:
        if not self.eigen:
            self.zustand.setText("Ohne Rufzeichen wird nicht gesendet (Einstellungen → Station)")
            return
        try:
            r = ax25.ui_rahmen(self.quelle(), self.ziel.text().strip() or aprs.TOCALL, self.pfad.text(), info)
        except ValueError as exc:
            self.zustand.setText(str(exc))
            return
        self.senden.emit([r])

    def _position(self) -> None:
        try:
            lat, lon = aprs.locator_mitte(self.locator)
        except (ValueError, IndexError):
            self.zustand.setText("Locator fehlt (Einstellungen → Station)")
            return
        self._rahmen(aprs.position(lat, lon, self.kommentar.text()))

    def _nachricht(self) -> None:
        an, text = self.an.text().strip().upper(), self.nachricht.text().strip()
        if not an or not text:
            self.zustand.setText("Empfänger und Text angeben")
            return
        self._nummer = self._nummer % 99 + 1
        info = aprs.nachricht(an, text, str(self._nummer))
        if self.auto_ack.isChecked():
            self.offen[(an, str(self._nummer))] = [info, 1, time.time() + WIEDERHOLUNG_S[0]]
        self._rahmen(info)
        self.nachricht.clear()

    def _wiederholen(self, jetzt: float | None = None) -> None:
        """Eigene Nachrichten ohne Bestätigung wiederholen; nach dem letzten Versuch aufgeben."""
        jetzt = time.time() if jetzt is None else jetzt
        for (an, nr), (info, versuche, wann) in list(self.offen.items()):
            if not self.auto_ack.isChecked():
                self.offen.clear()
                return
            if jetzt < wann:
                continue
            if versuche > len(WIEDERHOLUNG_S):
                del self.offen[(an, nr)]
                self.zustand.setText(f"Nachricht {nr} an {an} nicht bestätigt – aufgegeben")
                continue
            self.offen[(an, nr)] = [info, versuche + 1,
                                    jetzt + WIEDERHOLUNG_S[min(versuche, len(WIEDERHOLUNG_S) - 1)]]
            self.zustand.setText(f"Nachricht {nr} an {an}: Wiederholung {versuche}")
            self._rahmen(info)
            return                                           # eine Aussendung je Takt

    def _text(self) -> None:
        t = self.text.text().strip()
        if t:
            self._rahmen(t)
            self.text.clear()

    def _bake_umschalten(self, an: bool) -> None:
        if an:
            self._position()
            self._bake_timer.start(self.bake_min.value() * 60_000)
        else:
            self._bake_timer.stop()

    def bake_stoppen(self) -> None:
        self.bake.setChecked(False)

    # --- Empfang --------------------------------------------------------------------------------
    def rahmen(self, r: ax25.Rahmen, eigene: bool = False) -> aprs.Aprs:
        if not eigene and self.eigen:
            self._eigen_setzen()
            self.verbindung.empfangen(r)
        a = aprs.auswerten(r.info) if vb.art(r.steuer) == "UI" else aprs.Aprs("", text=vb.beschreibung(r))
        z = self.liste.rowCount()
        self.liste.insertRow(z)
        info = r.info.decode("latin-1").replace("\r", "⏎").replace("\n", "⏎")
        werte = (time.strftime("%H:%M:%S", time.gmtime()), str(r.quelle), str(r.ziel),
                 ",".join(str(p) for p in r.pfad), info, a.kurz() or (a.text if not a.art else ""))
        an_mich = bool(self.eigen) and a.art in ("Nachricht", "Bestätigung") and \
            a.an.split("-")[0] == self.eigen.upper()
        for i, w in enumerate(werte):
            item = QTableWidgetItem(w)
            if i == 0:
                item.setData(Qt.ItemDataRole.UserRole, r)
            if eigene:
                item.setForeground(QColor("#d32f2f"))
            elif an_mich:
                item.setBackground(QColor("#8b1c1c"))
            self.liste.setItem(z, i, item)
        if not eigene and an_mich and self.auto_ack.isChecked():
            self._bestaetigungen(r, a)
        while self.liste.rowCount() > 2000:
            self.liste.removeRow(0)
        self.liste.scrollToBottom()
        return a

    def _bestaetigungen(self, r: ax25.Rahmen, a: aprs.Aprs) -> None:
        von = str(r.quelle).rstrip("*").upper()
        if a.art == "Nachricht" and a.nummer and a.an.upper() == self.quelle().upper():
            self._rahmen(aprs.nachricht(von, f"ack{a.nummer}"))            # genau an meine SSID: bestätigen
            self.zustand.setText(f"Nachricht {a.nummer} von {von} bestätigt")
        elif a.art == "Bestätigung" and a.text.startswith("ack"):
            nr = a.text[3:].strip()
            if self.offen.pop((von.split("*")[0], nr), None) is not None or \
                    self.offen.pop((von.split("-")[0], nr), None) is not None:
                self.zustand.setText(f"Nachricht {nr} an {von} bestätigt ✓")

    def _doppelklick(self, zeile: int, _spalte: int) -> None:
        item = self.liste.item(zeile, 1)
        if item:
            self.an.setText(item.text().rstrip("*"))
            self.nachricht.setFocus()
