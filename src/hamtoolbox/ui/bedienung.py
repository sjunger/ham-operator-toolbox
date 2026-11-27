"""Rechte Seite wie bei WSJT-X: RX Frequency (eigener QSO-Verlauf), Tx1–Tx6, Bedienknöpfe.
Sowie der Reiter „Band Activity“. Senden ist ab Phase 3 möglich; bis dahin sind die Sendeknöpfe gesperrt.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QGridLayout, QGroupBox, QHBoxLayout, QPlainTextEdit,
                               QHeaderView, QLabel, QProgressBar, QLineEdit, QPushButton, QRadioButton, QSpinBox, QTableWidget,
                               QSizePolicy, QTableWidgetItem, QVBoxLayout, QWidget)

from hamtoolbox.modi.nachrichten import standard

SPALTEN = ("UTC", "dB", "DT", "Freq", "Nachricht")


def stationsmenue(parent, ruf: str, regeln, global_pos, zusatz=None) -> str:
    """Kontextmenü für eine Station: Blacklist / Wish-List setzen oder entfernen. Liefert die Aktion
    ("blacklist", "wunsch", "entfernen", "anrufen") oder "". `zusatz(menue)` hängt weitere Einträge an (Rotor)."""
    from PySide6.QtWidgets import QMenu
    from hamtoolbox.dienste.filter import _basis
    menue = QMenu(parent)
    basis = _basis(ruf) or ruf
    anrufen = menue.addAction(f"{ruf} anrufen")
    menue.addSeparator()
    auf_bl = in_bl = auf_wl = in_wl = None
    if basis.upper() in (e.strip().upper() for e in regeln.blacklist):
        in_bl = menue.addAction(f"{basis} von der Blacklist nehmen")
    else:
        auf_bl = menue.addAction(f"{basis} auf die Blacklist (ausblenden)")
    if basis.upper() in (e.strip().upper() for e in regeln.wunschliste):
        in_wl = menue.addAction(f"{basis} von der Wish-List nehmen")
    else:
        auf_wl = menue.addAction(f"{basis} auf die Wish-List (gold, Ton)")
    if zusatz is not None:
        zusatz(menue)
    gewaehlt = menue.exec(global_pos)
    if gewaehlt is None:
        return ""
    return {anrufen: "anrufen", auf_bl: "blacklist", auf_wl: "wunsch", in_bl: "entfernen_blacklist",
            in_wl: "entfernen_wunsch"}.get(gewaehlt, "")


class Meldungsliste(QTableWidget):
    """Tabelle für Dekodierungen (Band Activity und RX Frequency). Doppelklick meldet die Dekodierung,
    Rechtsklick auf eine Zeile mit Rufzeichen das Stationsmenü (Blacklist, Wish-List)."""

    doppelklick = Signal(object)
    rechtsklick = Signal(object, object)       # Dekodierung, globale Position
    MAX_ZEILEN = 2000

    def __init__(self, parent=None):
        super().__init__(0, len(SPALTEN), parent)
        self.cellDoubleClicked.connect(self._doppel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._kontext)
        self.setHorizontalHeaderLabels(SPALTEN)
        self.verticalHeader().hide()
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        kopf = self.horizontalHeader()
        for i in range(len(SPALTEN) - 1):
            kopf.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)
        schrift = self.font()
        schrift.setFamily("Menlo")
        self.setFont(schrift)

    def _doppel(self, zeile: int, _spalte: int) -> None:
        item = self.item(zeile, 0)
        daten = item.data(Qt.ItemDataRole.UserRole) if item else None
        if daten is not None:
            self.doppelklick.emit(daten)

    def _kontext(self, pos) -> None:
        zeile = self.rowAt(pos.y())
        item = self.item(zeile, 0) if zeile >= 0 else None
        daten = item.data(Qt.ItemDataRole.UserRole) if item else None
        if daten is not None and getattr(daten, "sender", ""):
            self.selectRow(zeile)
            self.rechtsklick.emit(daten, self.viewport().mapToGlobal(pos))

    def _kuerzen(self) -> None:
        while self.rowCount() > self.MAX_ZEILEN:
            self.removeRow(0)

    def zeile(self, utc: str, db: int, dt: float, freq: int, text: str, hervorheben: str = "",
              daten=None, hinweis: str = "") -> None:
        """`hervorheben`: "" | "cq" | "an_mich" | "wunsch" | "dxped" | "neu" | "gearbeitet"."""
        farben = {"cq": QColor("#1f5f2a"), "an_mich": QColor("#8b1c1c"), "wunsch": QColor("#8a6d00"),
                  "dxped": QColor("#6a2a8f"), "neu": QColor("#2a3f8f")}
        r = self.rowCount()
        self.insertRow(r)
        for i, wert in enumerate((utc, f"{db:+d}", f"{dt:.1f}", str(freq), text)):
            item = QTableWidgetItem(wert)
            if i < 4:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if hervorheben in farben:
                item.setBackground(farben[hervorheben])
            elif hervorheben == "gearbeitet":
                item.setForeground(QColor("#8a8a8a"))
            if hinweis:
                item.setToolTip(hinweis)
            if i == 0 and daten is not None:
                item.setData(Qt.ItemDataRole.UserRole, daten)
            self.setItem(r, i, item)
        self._kuerzen()
        self.scrollToBottom()

    def trennlinie(self, text: str) -> None:
        r = self.rowCount()
        self.insertRow(r)
        item = QTableWidgetItem(text)
        item.setForeground(Qt.GlobalColor.gray)
        self.setItem(r, 0, item)
        self.setSpan(r, 0, 1, len(SPALTEN))
        self._kuerzen()


class BandActivity(QWidget):
    """Liste der Dekodierungen mit Filterleiste (gearbeitet, nur CQ, Mindest-SNR, Blacklist, Wish-List)."""

    filter_geaendert = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        from hamtoolbox.dienste.filter import Filterregeln
        self.regeln = Filterregeln()
        lay = QVBoxLayout(self)
        leiste = QHBoxLayout()
        self.tag = QComboBox()
        self.tag.addItems(["Heute gearbeitet: markieren", "Heute gearbeitet: ausblenden", "Heute gearbeitet: zeigen"])
        self.tag.setToolTip("Stationen, die am heutigen UTC-Kalendertag schon im Log stehen")
        self.band = QComboBox()
        self.band.addItems(["Band/Betriebsart gearbeitet: markieren", "… ausblenden", "… zeigen"])
        self.band.setToolTip("Stationen, die auf diesem Band in dieser Betriebsart schon im Log stehen")
        self.nur_cq = QCheckBox("nur CQ")
        self.neu = QCheckBox("neues DXCC")
        self.neu.setToolTip("Stationen aus nie gearbeiteten DXCC-Gebieten hervorheben (blau)")
        self.dxped = QCheckBox("DXpeditionen")
        self.dxped.setToolTip("Rufzeichen aus dem DXpeditionskalender (NG3K, DX-World) violett hervorheben und mit "
                              "Ton melden, solange sie auf diesem Band in dieser Betriebsart nicht im Log stehen")
        self.min_snr = QSpinBox()
        self.min_snr.setRange(-30, 30)
        self.min_snr.setPrefix("ab ")
        self.min_snr.setSuffix(" dB")
        self.listen = QPushButton("Blacklist / Wish-List …")
        self.listen.setToolTip("Blacklist (ausblenden) und Wish-List (gold hervorheben, Ton)")
        self.listen.clicked.connect(self._listen)
        # zwei Zeilen, damit die Leiste das Fenster nicht verbreitert
        for w in (self.tag, self.band, self.min_snr):
            leiste.addWidget(w)
        leiste.addStretch(1)
        lay.addLayout(leiste)
        leiste2 = QHBoxLayout()
        for w in (self.nur_cq, self.neu, self.dxped, self.listen):
            leiste2.addWidget(w)
        leiste2.addStretch(1)
        lay.addLayout(leiste2)
        self.liste = Meldungsliste()
        lay.addWidget(self.liste)
        self.hinweis = QLabel("Doppelklick übernimmt Station und Frequenz, Rechtsklick: Blacklist/Wish-List. Gold: Wish-List · Violett: DXpedition · "
                              "Blau: neues DXCC · Grau: schon gearbeitet")
        self.hinweis.setStyleSheet("color: gray")
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)
        self.setze_regeln(self.regeln)
        for w in (self.tag, self.band):
            w.currentIndexChanged.connect(self._uebernehmen)
        self.nur_cq.toggled.connect(self._uebernehmen)
        self.neu.toggled.connect(self._uebernehmen)
        self.dxped.toggled.connect(self._uebernehmen)
        self.min_snr.valueChanged.connect(self._uebernehmen)

    def setze_regeln(self, r) -> None:
        self.regeln = r
        for w in (self.tag, self.band, self.nur_cq, self.neu, self.dxped, self.min_snr):
            w.blockSignals(True)
        self.tag.setCurrentIndex(1 if r.tag_ausblenden else 0 if r.tag_markieren else 2)
        self.band.setCurrentIndex(1 if r.band_ausblenden else 0 if r.band_markieren else 2)
        self.nur_cq.setChecked(r.nur_cq)
        self.neu.setChecked(r.neues_dxcc)
        self.dxped.setChecked(r.dxpeditionen)
        self.min_snr.setValue(r.min_snr)
        for w in (self.tag, self.band, self.nur_cq, self.neu, self.dxped, self.min_snr):
            w.blockSignals(False)

    def _uebernehmen(self) -> None:
        r = self.regeln
        r.tag_markieren, r.tag_ausblenden = self.tag.currentIndex() == 0, self.tag.currentIndex() == 1
        r.band_markieren, r.band_ausblenden = self.band.currentIndex() == 0, self.band.currentIndex() == 1
        r.nur_cq, r.neues_dxcc, r.min_snr = self.nur_cq.isChecked(), self.neu.isChecked(), self.min_snr.value()
        r.dxpeditionen = self.dxped.isChecked()
        self.filter_geaendert.emit()

    def _listen(self) -> None:
        d = ListenDialog(self.regeln, self)
        if d.exec():
            d.uebernehmen()
            self.filter_geaendert.emit()


class ListenDialog(QDialog):
    """Blacklist und Wish-List bearbeiten (ein Eintrag je Zeile)."""

    def __init__(self, regeln, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Blacklist und Wish-List")
        self.resize(640, 460)
        self.regeln = regeln
        lay = QVBoxLayout(self)
        hilfe = QLabel("Ein Eintrag je Zeile: Rufzeichen oder Muster mit * und ? (DL1ABC, VK0*, */P), "
                       "dxcc: mit Hauptpräfix oder Name (dxcc:3D2, dxcc:Fiji), loc: mit Locatoranfang (loc:JO, "
                       "loc:IO91). Zeilen mit # sind Bemerkungen. Die Blacklist blendet aus (Anrufe an dich nie), "
                       "die Wish-List hebt gold hervor.")
        hilfe.setWordWrap(True)
        hilfe.setStyleSheet("color: gray")
        lay.addWidget(hilfe)
        zeile = QHBoxLayout()
        links, rechts = QVBoxLayout(), QVBoxLayout()
        links.addWidget(QLabel("Blacklist"))
        self.schwarz = QPlainTextEdit("\n".join(regeln.blacklist))
        links.addWidget(self.schwarz)
        rechts.addWidget(QLabel("Wish-List"))
        self.wunsch = QPlainTextEdit("\n".join(regeln.wunschliste))
        rechts.addWidget(self.wunsch)
        zeile.addLayout(links)
        zeile.addLayout(rechts)
        lay.addLayout(zeile, 1)
        self.ton = QCheckBox("Signalton bei Wish-List-Treffer")
        self.ton.setChecked(regeln.wunsch_ton)
        lay.addWidget(self.ton)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def uebernehmen(self) -> None:
        def zeilen(w) -> list[str]:
            return [z.strip() for z in w.toPlainText().splitlines() if z.strip()]
        self.regeln.blacklist = zeilen(self.schwarz)
        self.regeln.wunschliste = zeilen(self.wunsch)
        self.regeln.wunsch_ton = self.ton.isChecked()


class Bedienung(QWidget):
    """RX Frequency, Standardnachrichten und Bedienknöpfe."""

    rx_audio_geaendert = Signal(int)
    tx_audio_geaendert = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        rx = QGroupBox("RX Frequency")
        rxl = QVBoxLayout(rx)
        self.rx_liste = Meldungsliste()
        rxl.addWidget(self.rx_liste)
        lay.addWidget(rx, 3)

        # RX-/TX-Audio, Halt Tx, Tune, Sendepegel und Pegel an RX gelten für alle Betriebsarten: Das Hauptfenster
        # ordnet sie in der Sendeleiste unten an; hier werden sie nur angelegt.
        self.rx_hz = QSpinBox()
        self.rx_hz.setRange(200, 3000)
        self.rx_hz.setSuffix(" Hz")
        self.tx_hz = QSpinBox()
        self.tx_hz.setRange(200, 3000)
        self.tx_hz.setSuffix(" Hz")
        self.hold = QCheckBox("Hold Tx Freq")
        self.rx_hz.valueChanged.connect(self._rx_geaendert)
        self.tx_hz.valueChanged.connect(self.tx_audio_geaendert)

        dx = QHBoxLayout()
        dx.addWidget(QLabel("DX Call"))
        self.dx_ruf = QLineEdit()
        self.dx_ruf.setMaximumWidth(110)
        dx.addWidget(self.dx_ruf)
        dx.addWidget(QLabel("DX Grid"))
        self.dx_loc = QLineEdit()
        self.dx_loc.setMaximumWidth(70)
        dx.addWidget(self.dx_loc)
        self.rotor_knopf = QPushButton("↻")
        self.rotor_knopf.setMaximumWidth(34)
        self.rotor_knopf.setToolTip("Antenne zur Gegenstation drehen (kurzer Weg; Rotor in Einstellungen → Geräte)")
        self.rotor_knopf.hide()
        dx.addWidget(self.rotor_knopf)
        dx.addWidget(QLabel("Rapport"))
        self.rapport = QSpinBox()
        self.rapport.setRange(-30, 30)
        self.rapport.setValue(-10)
        dx.addWidget(self.rapport)
        dx.addStretch(1)
        lay.addLayout(dx)

        tx = QGroupBox("Standardnachrichten")
        g = QGridLayout(tx)
        self.tx_text: list[QLineEdit] = []
        self.tx_wahl = QButtonGroup(self)
        for i in range(6):
            wahl = QRadioButton(f"Tx{i + 1}")
            self.tx_wahl.addButton(wahl, i)
            feld = QLineEdit()
            self.tx_text.append(feld)
            g.addWidget(wahl, i, 0)
            g.addWidget(feld, i, 1)
        self.tx_wahl.button(5).setChecked(True)
        lay.addWidget(tx)
        self.dx_ruf.textChanged.connect(self.nachrichten_erneuern)
        self.rapport.valueChanged.connect(self.nachrichten_erneuern)

        knoepfe = QHBoxLayout()
        self.enable_tx = QPushButton("Enable Tx")
        self.enable_tx.setCheckable(True)
        self.halt_tx = QPushButton("Halt Tx")
        self.gerade = QRadioButton("Tx even/1st")
        self.ungerade = QRadioButton("Tx odd/2nd")
        self.gerade.setChecked(True)
        self.auto_seq = QCheckBox("Auto Seq")
        self.auto_seq.setChecked(True)
        self.tune = QPushButton("Tune")
        self.tune.setCheckable(True)
        self.tune.setToolTip("Dauerträger 500 Hz unter der Dial-Frequenz (außerhalb des Digimode-Bereichs), "
                             "höchstens 20 s; erneut drücken oder Halt Tx beendet ihn.")
        self.tune.setStyleSheet("QPushButton:checked { background:#b00020; color:white; }")
        self.contest = QComboBox()
        for art, text in (("", "Contest aus"), ("eu_vhf", "EU VHF (Nr. + Loc6)"), ("ww_digi", "WW Digi (Locator)")):
            self.contest.addItem(text, art)
        self.contest.setToolTip("Contest-Nachrichten wie WSJT-X: EU VHF mit Rapport, laufender Nummer und 6-stelligem "
                                "Locator; WW Digi mit Locator als Austausch. Auto Seq übernimmt die empfangene Nummer.")
        self.nummer = QSpinBox()
        self.nummer.setRange(1, 9999)
        self.nummer.setPrefix("Nr. ")
        self.nummer.setToolTip("Eigene laufende Nummer für das nächste Contest-QSO (STX)")
        self.contest_art = ""
        self.log_qso = QPushButton("Log")
        self.log_qso.setToolTip("QSO von Hand ins Logbuch (auch ohne 73): Logdialog mit DX Call, Grid und Rapporten "
                                "zum Prüfen. Automatisch fragt HAM Operator Toolbox erst nach dem 73.")
        self.anteil = QSpinBox()
        self.anteil.setRange(0, 100)
        self.anteil.setSingleStep(5)
        self.anteil.setValue(20)
        self.anteil.setPrefix("Tx-Anteil ")
        self.anteil.setSuffix(" %")
        self.anteil.setToolTip("WSPR/FST4W: in so vielen Prozent der Perioden senden (zufällig verteilt, wie WSJT-X; "
                               "20 % ist üblich), sonst empfangen")
        self.anteil.hide()
        self.bake = False
        self.bake_dbm = 10
        for w in (self.enable_tx, self.gerade, self.ungerade, self.auto_seq, self.anteil):
            knoepfe.addWidget(w)
        knoepfe.addStretch(1)
        knoepfe.addWidget(self.contest)
        knoepfe.addWidget(self.nummer)
        knoepfe.addWidget(self.log_qso)
        lay.addLayout(knoepfe)
        self.txvga = QSpinBox()
        self.txvga.setRange(0, 47)
        self.txvga.setToolTip("Verstärkung des Sendegeräts (HackRF 0–47 dB). Vorverstärker bleibt immer aus.")
        self.sendezustand = QLabel("")
        # lange Meldungen dürfen das Fenster nicht verbreitern
        self.sendezustand.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        # Pegel an der RX-Frequenz (±25 Hz), z. B. zum Ausrichten von Antennen auf eine CW-Bake
        self.pegel_balken = QProgressBar()
        self.pegel_balken.setRange(0, 60)
        self.pegel_balken.setFormat("%v dB S/N")
        self.pegel_balken.setToolTip("S/N eines Trägers an der RX-Frequenz in 50 Hz Bandbreite, laufend (0,5 s). "
                                     "Zum Ausrichten der Antenne auf eine Bake auf das Maximum drehen.")
        self.pegel_text = QLabel("–")
        self.pegel_text.setMinimumWidth(170)
        self._pegel_max = float("-inf")
        self.enable_tx.setStyleSheet("QPushButton:checked { background:#b00020; color:white; }")
        self.eigen_ruf = ""
        self.eigen_loc = ""

    def zeige_pegel(self, pegel_db: float, snr_db: float) -> None:
        if snr_db != snr_db:   # NaN
            return
        self._pegel_max = max(self._pegel_max, snr_db)
        self.pegel_balken.setValue(int(max(0, min(60, round(snr_db)))))
        self.pegel_text.setText(f"{pegel_db:6.1f} dB  S/N {snr_db:+5.1f}  max {self._pegel_max:+5.1f}")

    def pegel_max_zuruecksetzen(self) -> None:
        self._pegel_max = float("-inf")

    def _rx_geaendert(self, wert: int) -> None:
        if not self.hold.isChecked():
            self.tx_hz.setValue(wert)
        self.rx_audio_geaendert.emit(wert)

    def setze_station(self, rufzeichen: str, locator: str) -> None:
        self.eigen_ruf, self.eigen_loc = rufzeichen, locator
        self.nachrichten_erneuern()

    @property
    def tx_index(self) -> int:
        return max(0, self.tx_wahl.checkedId())

    def setze_tx_index(self, i: int) -> None:
        self.tx_wahl.button(i).setChecked(True)

    def setze_bake(self, an: bool, dbm: int = 10) -> None:
        """WSPR/FST4W: feste Nachricht „RUF LOC4 dBm“ in Tx6, Tx-Anteil statt gerade/ungerade und Auto Seq."""
        self.bake, self.bake_dbm = an, dbm
        self.anteil.setVisible(an)
        for w in (self.gerade, self.ungerade, self.auto_seq, self.contest, self.nummer):
            w.setVisible(not an)
        self.nachrichten_erneuern()
        if an:
            self.setze_tx_index(5)

    def nachrichten_erneuern(self) -> None:
        if self.bake:
            ruf = max(self.eigen_ruf.upper().split("/") or [""], key=len)     # WSPR: Grundrufzeichen
            for i, feld in enumerate(self.tx_text):
                feld.setText(f"{ruf} {self.eigen_loc[:4].upper()} {self.bake_dbm}" if i == 5 else "")
            return
        from hamtoolbox.modi.nachrichten import contest
        nr = int(self.nr_qso) if getattr(self, "nr_qso", "").isdigit() else self.nummer.value()
        texte = contest(self.contest_art, self.eigen_ruf, self.eigen_loc, self.dx_ruf.text(), self.rapport.value(), nr) \
            if self.contest_art else standard(self.eigen_ruf, self.eigen_loc, self.dx_ruf.text(), self.rapport.value())
        for feld, text in zip(self.tx_text, texte):
            feld.setText(text)
