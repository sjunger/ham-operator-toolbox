"""Rechte Seite wie bei WSJT-X: RX Frequency (eigener QSO-Verlauf), Tx1–Tx6, Bedienknöpfe.
Sowie der Reiter „Band Activity“. Senden ist ab Phase 3 möglich; bis dahin sind die Sendeknöpfe gesperrt.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QGridLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QProgressBar, QLineEdit, QPushButton, QRadioButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from hamtoolbox.modi.nachrichten import standard

SPALTEN = ("UTC", "dB", "DT", "Freq", "Nachricht")


class Meldungsliste(QTableWidget):
    """Tabelle für Dekodierungen (Band Activity und RX Frequency). Doppelklick meldet die Dekodierung."""

    doppelklick = Signal(object)
    MAX_ZEILEN = 2000

    def __init__(self, parent=None):
        super().__init__(0, len(SPALTEN), parent)
        self.cellDoubleClicked.connect(self._doppel)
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

    def _kuerzen(self) -> None:
        while self.rowCount() > self.MAX_ZEILEN:
            self.removeRow(0)

    def zeile(self, utc: str, db: int, dt: float, freq: int, text: str, hervorheben: str = "",
              daten=None, hinweis: str = "") -> None:
        """`hervorheben`: "" | "cq" | "an_mich"."""
        farben = {"cq": QColor("#1f5f2a"), "an_mich": QColor("#8b1c1c")}
        r = self.rowCount()
        self.insertRow(r)
        for i, wert in enumerate((utc, f"{db:+d}", f"{dt:.1f}", str(freq), text)):
            item = QTableWidgetItem(wert)
            if i < 4:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if hervorheben in farben:
                item.setBackground(farben[hervorheben])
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
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.liste = Meldungsliste()
        lay.addWidget(self.liste)
        self.hinweis = QLabel("Doppelklick übernimmt Station und Frequenz.")
        self.hinweis.setStyleSheet("color: gray")
        lay.addWidget(self.hinweis)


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

        freq = QHBoxLayout()
        freq.addWidget(QLabel("RX"))
        self.rx_hz = QSpinBox()
        self.rx_hz.setRange(200, 3000)
        self.rx_hz.setSuffix(" Hz")
        freq.addWidget(self.rx_hz)
        freq.addWidget(QLabel("TX"))
        self.tx_hz = QSpinBox()
        self.tx_hz.setRange(200, 3000)
        self.tx_hz.setSuffix(" Hz")
        freq.addWidget(self.tx_hz)
        self.hold = QCheckBox("Hold Tx Freq")
        freq.addWidget(self.hold)
        freq.addStretch(1)
        lay.addLayout(freq)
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
        for w in (self.enable_tx, self.halt_tx, self.tune, self.gerade, self.ungerade, self.auto_seq):
            knoepfe.addWidget(w)
        knoepfe.addStretch(1)
        lay.addLayout(knoepfe)
        pegel = QHBoxLayout()
        pegel.addWidget(QLabel("Sendepegel (TX-VGA)"))
        self.txvga = QSpinBox()
        self.txvga.setRange(0, 47)
        self.txvga.setToolTip("Verstärkung des Sendegeräts (HackRF 0–47 dB). Vorverstärker bleibt immer aus.")
        pegel.addWidget(self.txvga)
        self.sendezustand = QLabel("")
        pegel.addWidget(self.sendezustand, 1)
        lay.addLayout(pegel)
        # Pegel an der RX-Frequenz (±25 Hz), z. B. zum Ausrichten von Antennen auf eine CW-Bake
        rxpegel = QHBoxLayout()
        rxpegel.addWidget(QLabel("Pegel an RX"))
        self.pegel_balken = QProgressBar()
        self.pegel_balken.setRange(0, 60)
        self.pegel_balken.setFormat("%v dB S/N")
        self.pegel_balken.setToolTip("S/N eines Trägers an der RX-Frequenz in 50 Hz Bandbreite, laufend (0,5 s). "
                                     "Zum Ausrichten der Antenne auf eine Bake auf das Maximum drehen.")
        self.pegel_text = QLabel("–")
        self.pegel_text.setMinimumWidth(170)
        rxpegel.addWidget(self.pegel_balken, 1)
        rxpegel.addWidget(self.pegel_text)
        lay.addLayout(rxpegel)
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

    def nachrichten_erneuern(self) -> None:
        for feld, text in zip(self.tx_text, standard(self.eigen_ruf, self.eigen_loc, self.dx_ruf.text(),
                                                      self.rapport.value())):
            feld.setText(text)
