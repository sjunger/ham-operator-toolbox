"""Makro-Dialog (Textbausteine bearbeiten) und CQ-Schleife (Makro wiederholt senden) für die Klartext-Reiter."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from hamtoolbox.dienste import makros as makrodienst


class MakroDialog(QDialog):
    """F1–F8 bearbeiten: Name und Text je Taste; „Vorgabe“ setzt die gewählte Taste zurück."""

    def __init__(self, gruppe: str, liste: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Makros bearbeiten")
        self.resize(640, 380)
        self.gruppe = gruppe
        self.liste = [list(m) for m in liste]
        lay = QVBoxLayout(self)
        hilfe = QLabel("Platzhalter: " + makrodienst.PLATZHALTER[gruppe] + ". F1 ist das Makro der CQ-Schleife.")
        hilfe.setWordWrap(True)
        hilfe.setStyleSheet("color: gray")
        lay.addWidget(hilfe)
        mitte = QHBoxLayout()
        self.tasten = QListWidget()
        self.tasten.setMaximumWidth(170)
        mitte.addWidget(self.tasten)
        rechts = QVBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name auf der Taste")
        rechts.addWidget(self.name)
        self.text = QPlainTextEdit()
        rechts.addWidget(self.text, 1)
        vorgabe = QPushButton("Vorgabe für diese Taste")
        vorgabe.clicked.connect(self._vorgabe)
        rechts.addWidget(vorgabe)
        mitte.addLayout(rechts, 1)
        lay.addLayout(mitte, 1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self._i = -1
        self._liste_zeigen()
        self.tasten.currentRowChanged.connect(self._wechsel)
        self.tasten.setCurrentRow(0)

    def _liste_zeigen(self) -> None:
        self.tasten.blockSignals(True)
        zeile = max(0, self.tasten.currentRow())
        self.tasten.clear()
        for i, (n, _t) in enumerate(self.liste):
            self.tasten.addItem(f"F{i + 1}  {n}")
        self.tasten.setCurrentRow(zeile)
        self.tasten.blockSignals(False)

    def _uebernehmen(self) -> None:
        if 0 <= self._i < len(self.liste):
            self.liste[self._i] = [self.name.text().strip() or f"F{self._i + 1}", self.text.toPlainText()]
            self.tasten.item(self._i).setText(f"F{self._i + 1}  {self.liste[self._i][0]}")

    def _wechsel(self, i: int) -> None:
        self._uebernehmen()
        self._i = i
        if 0 <= i < len(self.liste):
            self.name.setText(self.liste[i][0])
            self.text.setPlainText(self.liste[i][1])

    def _vorgabe(self) -> None:
        v = makrodienst.VORGABEN[self.gruppe]
        if 0 <= self._i < len(v):
            self.name.setText(v[self._i][0])
            self.text.setPlainText(v[self._i][1])

    def ergebnis(self) -> list[tuple[str, str]]:
        self._uebernehmen()
        return [(n, t) for n, t in self.liste]


class CqSchleife(QWidget):
    """CQ-Schleife: sendet F1, wartet nach dem Ende der Aussendung die Pause ab und sendet erneut – bis Stopp,
    bis zur Höchstzahl der Durchgänge oder bis jemand das eigene Rufzeichen sendet (nur bei Textempfang)."""

    meldung = Signal(str)

    def __init__(self, text_geber: Callable[[], str | None], erkennung: bool = True, parent=None):
        super().__init__(parent)
        self.text_geber = text_geber
        self.erkennung = erkennung
        self.senden_fn: Callable[[str], bool] | None = None    # vom Hauptfenster: True, wenn gestartet
        self.eigen = ""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.knopf = QPushButton("CQ-Schleife")
        self.knopf.setCheckable(True)
        self.knopf.setToolTip("F1 wiederholt senden; hält an bei Stopp, nach der Höchstzahl"
                              + (" oder wenn jemand das eigene Rufzeichen sendet" if erkennung else ""))
        self.knopf.toggled.connect(self._umschalten)
        lay.addWidget(self.knopf)
        lay.addWidget(QLabel("Pause"))
        self.pause = QSpinBox()
        self.pause.setRange(2, 300)
        self.pause.setValue(15)
        self.pause.setSuffix(" s")
        lay.addWidget(self.pause)
        lay.addWidget(QLabel("höchstens"))
        self.anzahl = QSpinBox()
        self.anzahl.setRange(1, 100)
        self.anzahl.setValue(10)
        self.anzahl.setSuffix(" ×")
        lay.addWidget(self.anzahl)
        self.stand = QLabel("")
        lay.addWidget(self.stand)
        lay.addStretch(1)
        self._durchgang = 0
        self._empfangen = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._senden)

    @property
    def aktiv(self) -> bool:
        return self.knopf.isChecked()

    def _umschalten(self, an: bool) -> None:
        if an:
            self._durchgang = 0
            self._senden()
        else:
            self._timer.stop()
            if not self.stand.text().startswith("Schleife beendet"):
                self.stand.setText("")

    def stoppen(self, grund: str = "") -> None:
        if self.aktiv:
            self.stand.setText(f"Schleife beendet{': ' + grund if grund else ''}")
            self.knopf.blockSignals(True)
            self.knopf.setChecked(False)
            self.knopf.blockSignals(False)
            self._timer.stop()
            if grund:
                self.meldung.emit(grund)

    def _senden(self) -> None:
        if not self.aktiv:
            return
        if self._durchgang >= self.anzahl.value():
            self.stoppen(f"{self._durchgang} Durchgänge gesendet")
            return
        text = self.text_geber()
        if not text or self.senden_fn is None:
            self.stoppen("kein Text")
            return
        self._empfangen = ""
        if not self.senden_fn(text):
            self.stoppen("Senden nicht möglich")
            return
        self._durchgang += 1
        self.stand.setText(f"Durchgang {self._durchgang}/{self.anzahl.value()}")

    def ausgesendet(self, abgebrochen: bool = False) -> None:
        """Vom Hauptfenster nach dem Ende einer Aussendung dieses Reiters."""
        if not self.aktiv:
            return
        if abgebrochen:
            self.stoppen("abgebrochen")
            return
        if self._durchgang >= self.anzahl.value():
            self.stoppen(f"{self._durchgang} Durchgänge gesendet")
            return
        self._empfangen = ""
        self.stand.setText(f"Durchgang {self._durchgang}/{self.anzahl.value()} – nächster in {self.pause.value()} s")
        self._timer.start(self.pause.value() * 1000)

    def empfangen(self, text: str) -> None:
        """Empfangener Text während der Pause: eigenes Rufzeichen → Schleife anhalten."""
        if not (self.aktiv and self.erkennung and self.eigen and self._timer.isActive()):
            return
        self._empfangen = (self._empfangen + text.upper())[-400:]
        if self.eigen.upper() in self._empfangen.replace("\n", " "):
            self.stoppen(f"Antwort mit {self.eigen.upper()} empfangen")
