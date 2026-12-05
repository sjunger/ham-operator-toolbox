"""Reiter „PSK/RTTY“: fortlaufender Empfangstext, Sendezeile, Makros F1–F8, Gegenstation, Rapport, Loggen.

Gesendet wird ein Text am Stück (Eingabetaste oder Makro); eigene Aussendungen erscheinen rot im
Empfangsfenster. Ein Doppelklick auf ein Rufzeichen im Empfangstext übernimmt es als Gegenstation."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (QColor, QFont, QKeySequence, QShortcut, QSyntaxHighlighter, QTextCharFormat,
                           QTextCursor)
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from hamtoolbox.dienste import makros as makrodienst
from hamtoolbox.ui.makros import CqSchleife, MakroDialog
from hamtoolbox.ui import festbreit

_RUF = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9/]{3,11}$")


class RufMarker(QSyntaxHighlighter):
    """Markiert Rufzeichen im Empfangstext wie in Band Activity: heute gearbeitet grau, Blacklist grau und
    durchgestrichen, Wish-List grün und fett. `bewerten(ruf)` liefert "blacklist", "wunsch", "tag" oder None."""

    def __init__(self, dokument):
        super().__init__(dokument)
        self.bewerten = lambda ruf: None
        self._formate = {}
        f = QTextCharFormat()
        f.setForeground(QColor("#9e9e9e"))
        self._formate["tag"] = f
        f = QTextCharFormat()
        f.setForeground(QColor("#9e9e9e"))
        f.setFontStrikeOut(True)
        self._formate["blacklist"] = f
        f = QTextCharFormat()
        f.setForeground(QColor("#2e7d32"))
        f.setFontWeight(QFont.Weight.Bold)
        self._formate["wunsch"] = f

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qt-API)
        for m in re.finditer(r"[A-Z0-9/]{3,}", text.upper()):
            if not _RUF.match(m.group(0)):
                continue
            art = self.bewerten(m.group(0))
            if art in self._formate:
                self.setFormat(m.start(), m.end() - m.start(), self._formate[art])


class KlartextAnsicht(QWidget):
    senden = Signal(str)
    stopp = Signal()
    loggen = Signal()
    einstellungen_geaendert = Signal()     # Rauschsperre, AFC, Umkehren
    station_rechtsklick = Signal(str, object)   # Rufzeichen, globale Position

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        self.kopf = QLabel("Choose a band with PSK31/63/125, RTTY or Olivia")
        oben.addWidget(self.kopf, 1)
        self.sperre = QCheckBox("Squelch")
        self.sperre.setChecked(True)
        self.sperre.setToolTip("Print characters only when a signal is detected")
        self.afc = QCheckBox("AFC")
        self.afc.setChecked(True)
        self.afc.setToolTip("Track the RX frequency to the signal (PSK ±50 Hz, RTTY ±100 Hz)")
        self.umkehren = QCheckBox("Reverse")
        self.umkehren.setToolTip("RTTY: swap mark and space (DX station in LSB or with reversed shift)")
        self.usos = QCheckBox("Unshift on Space")
        self.usos.setChecked(True)
        self.usos.setToolTip("RTTY: switch back to letters after a space. Switch off if the "
                             "DX station does not send a new figures shift afterwards (figures otherwise appear as "
                             "letters, e.g. “PPQ” instead of “001”).")
        for w in (self.sperre, self.afc, self.umkehren, self.usos):
            w.toggled.connect(self.einstellungen_geaendert)
            oben.addWidget(w)
        leeren = QPushButton("Clear")
        leeren.clicked.connect(lambda: self.empfang.clear())
        oben.addWidget(leeren)
        lay.addLayout(oben)

        self.empfang = QPlainTextEdit()
        self.empfang.setReadOnly(True)
        schrift = festbreit(self.empfang.font())
        self.empfang.setFont(schrift)
        self.empfang.setMaximumBlockCount(5000)
        self.empfang.mouseDoubleClickEvent = self._doppelklick
        self.marker = RufMarker(self.empfang.document())
        self.empfang.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.empfang.customContextMenuRequested.connect(self._rechtsklick)
        lay.addWidget(self.empfang, 1)
        legende = QLabel("Callsigns: gray = worked today · struck through = blacklist · green = Wish List · "
                         "double-click takes over, right-click for the lists")
        legende.setStyleSheet("color: gray")
        legende.setWordWrap(True)                 # breite Schriften (Windows) dürfen das Fenster nicht verbreitern
        lay.addWidget(legende)

        from hamtoolbox.ui.qso_bereich import QsoBereich
        self.qso = QsoBereich()
        self.gegen, self.rapport = self.qso.gegen, self.qso.rapport
        self.qso.loggen.connect(self.loggen)
        lay.addWidget(self.qso)

        self.makros = makrodienst.lade("klartext")
        fk = QGridLayout()
        self.f_tasten: list[QPushButton] = []
        for i in range(makrodienst.ANZAHL):
            b = QPushButton()
            b.clicked.connect(lambda _=False, i=i: self._makro(self.makros[i][1]))
            fk.addWidget(b, i // 4, i % 4)
            self.f_tasten.append(b)
            QShortcut(QKeySequence(f"F{i + 1}"), self, activated=lambda i=i: self._makro(self.makros[i][1]))
        self._tasten_beschriften()
        lay.addLayout(fk)
        schleife = QHBoxLayout()
        self.schleife = CqSchleife(lambda: self.makro_fuellen(self.makros[0][1]))
        schleife.addWidget(self.schleife, 1)
        bearbeiten = QPushButton("Macros …")
        bearbeiten.clicked.connect(self._makros_bearbeiten)
        schleife.addWidget(bearbeiten)
        lay.addLayout(schleife)

        zeile = QHBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText("Enter text, Enter sends")
        self.text.returnPressed.connect(self._senden)
        zeile.addWidget(self.text, 1)
        knopf = QPushButton("Send")
        knopf.clicked.connect(self._senden)
        zeile.addWidget(knopf)
        halt = QPushButton("Stop")
        halt.clicked.connect(self.stopp)
        zeile.addWidget(halt)
        lay.addLayout(zeile)
        self.zustand = QLabel("")
        lay.addWidget(self.zustand)
        self.eigen = ""
        self.locator = ""

    def _tasten_beschriften(self) -> None:
        for i, (name, text) in enumerate(self.makros):
            self.f_tasten[i].setText(f"F{i + 1}  {name}")
            self.f_tasten[i].setToolTip(text.replace("\n", " ⏎ "))

    def _makros_bearbeiten(self) -> None:
        d = MakroDialog("klartext", self.makros, self)
        if d.exec():
            self.makros = d.ergebnis()
            makrodienst.speichere("klartext", self.makros)
            self._tasten_beschriften()

    def makro_fuellen(self, vorlage: str) -> str:
        return (vorlage.replace("%M", self.eigen.upper()).replace("%H", self.gegen.text().strip().upper())
                .replace("%R", self.rapport.text().strip()).replace("%G", self.locator.upper()))

    def _makro(self, vorlage: str) -> None:
        if "%H" in vorlage and not self.gegen.text().strip():
            self.zustand.setText("DX station missing")
            return
        self.senden.emit(self.makro_fuellen(vorlage))

    def _senden(self) -> None:
        t = self.text.text()
        if t.strip():
            self.senden.emit(t + "\n")
            self.text.clear()

    def _doppelklick(self, ereignis) -> None:
        c = self.empfang.cursorForPosition(ereignis.position().toPoint())
        c.select(QTextCursor.SelectionType.WordUnderCursor)
        wort = c.selectedText().strip().upper()
        if _RUF.match(wort) and wort != self.eigen.upper() and wort not in ("599", "5NN"):
            self.gegen.setText(wort)

    def _rechtsklick(self, pos) -> None:
        c = self.empfang.cursorForPosition(pos)
        c.select(QTextCursor.SelectionType.WordUnderCursor)
        wort = c.selectedText().strip().upper()
        # Rufzeichen mit „/“ zerfallen in Wörter: Zeile nach dem Rufzeichen um die Klickstelle durchsuchen
        zeile = c.block().text().upper()
        spalte = c.positionInBlock()
        for m in re.finditer(r"[A-Z0-9/]{3,}", zeile):
            if m.start() <= spalte <= m.end():
                wort = m.group(0)
        if _RUF.match(wort) and wort != self.eigen.upper():
            self.station_rechtsklick.emit(wort, self.empfang.viewport().mapToGlobal(pos))

    def markierung_erneuern(self) -> None:
        self.marker.rehighlight()

    def zeichen(self, text: str, eigene: bool = False) -> None:
        """Empfangene (oder eigene, rot) Zeichen anhängen."""
        c = self.empfang.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        f = QTextCharFormat()
        if eigene:
            f.setForeground(QColor("#d32f2f"))
        c.insertText(text, f)
        self.empfang.setTextCursor(c)
        self.empfang.ensureCursorVisible()
        if not eigene:
            self.schleife.eigen = self.eigen
            self.schleife.empfangen(text)
