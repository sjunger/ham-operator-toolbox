"""Große Frequenzanzeige wie an einem Transceiver: „2 320,065 000 MHz“.

Bedienung: Mausrad über einer Ziffer ändert genau diese Stelle; Klick wählt eine Stelle, ↑/↓ verstellen sie,
←/→ wechseln die Stelle; Doppelklick (oder Eingabetaste) öffnet die direkte Eingabe in MHz.
Schnittstelle wie ein QDoubleSpinBox in MHz: value(), setValue(), valueChanged(float).
"""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QLineEdit, QSizePolicy, QWidget
from hamtoolbox.ui import festbreit_familie


class FrequenzAnzeige(QWidget):
    valueChanged = Signal(float)          # MHz

    def __init__(self, parent=None, punkte: int = 22):
        super().__init__(parent)
        self._hz = 0
        self._min_hz, self._max_hz = 100_000, 20_000_000_000
        self._wahl: int | None = 3            # gewählte Stelle (Zehnerpotenz in Hz), Vorgabe 1 kHz
        self._maus: int | None = None
        self._felder: list[tuple[QRect, int | None]] = []
        self.schrift = QFont(festbreit_familie(), punkte)
        self.schrift.setStyleHint(QFont.StyleHint.Monospace)
        self.schrift.setBold(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setToolTip("Mouse wheel over a digit: change this position · click: choose position, ↑/↓ change, "
                        "←/→ change position · double-click or Enter: type the frequency (MHz)")
        self._eingabe = QLineEdit(self)
        self._eingabe.setFont(self.schrift)
        self._eingabe.hide()
        self._eingabe.returnPressed.connect(self._eingabe_fertig)
        self._eingabe.editingFinished.connect(self._eingabe.hide)

    # --- QDoubleSpinBox-ähnliche Schnittstelle (MHz) ----------------------------------------------
    def value(self) -> float:
        return self._hz / 1e6

    def setValue(self, mhz: float) -> None:  # noqa: N802 (Qt-Stil)
        hz = int(round(min(max(mhz * 1e6, self._min_hz), self._max_hz)))
        if hz == self._hz:
            return
        self._hz = hz
        self.updateGeometry()
        self.update()
        self.valueChanged.emit(self._hz / 1e6)

    def setRange(self, lo_mhz: float, hi_mhz: float) -> None:  # noqa: N802
        self._min_hz, self._max_hz = int(lo_mhz * 1e6), int(hi_mhz * 1e6)

    # --- Darstellung ------------------------------------------------------------------------------
    def _zeichen(self) -> list[tuple[str, int | None]]:
        """Zeichen mit ihrer Stelle (Zehnerpotenz in Hz), Trennzeichen ohne Stelle."""
        mhz, rest = divmod(self._hz, 1_000_000)
        khz, hz = divmod(rest, 1_000)
        m = str(mhz)
        aus: list[tuple[str, int | None]] = []
        for i, c in enumerate(m):
            stelle = len(m) - 1 - i + 6
            if i and (len(m) - i) % 3 == 0:
                aus.append((" ", None))
            aus.append((c, stelle))
        aus.append((",", None))
        for i, c in enumerate(f"{khz:03d}"):
            aus.append((c, 5 - i))
        aus.append((" ", None))
        for i, c in enumerate(f"{hz:03d}"):
            aus.append((c, 2 - i))
        return aus

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(self.schrift)
        breite = sum(fm.horizontalAdvance(c) if c != " " else fm.horizontalAdvance(" ") // 2
                     for c, _ in self._zeichen()) + fm.horizontalAdvance(" MHz") + 16
        return QSize(max(breite, 260), fm.height() + 10)

    def paintEvent(self, _ereignis) -> None:  # noqa: N802
        p = QPainter(self)
        pal = self.palette()
        p.fillRect(self.rect(), QColor("#0f1a24"))
        p.setPen(QColor("#2a3a4a"))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.setFont(self.schrift)
        fm = QFontMetrics(self.schrift)
        x, y0 = 8, (self.height() + fm.ascent() - fm.descent()) // 2
        self._felder = []
        for c, stelle in self._zeichen():
            w = fm.horizontalAdvance(c) if c != " " else fm.horizontalAdvance(" ") // 2
            r = QRect(x, 2, w, self.height() - 4)
            if stelle is not None and stelle == self._wahl and self.hasFocus():
                p.fillRect(r, QColor("#24425e"))
            elif stelle is not None and stelle == self._maus:
                p.fillRect(r, QColor("#1b3045"))
            farbe = "#ffd27f" if stelle is not None and stelle >= 6 else "#e8f1f8"
            p.setPen(QColor(farbe))
            p.drawText(x, y0, c)
            if stelle is not None and stelle == self._wahl:
                p.fillRect(QRect(x, self.height() - 5, w, 2), QColor("#5fd38d"))
            self._felder.append((r, stelle))
            x += w
        klein = QFont(self.schrift)
        klein.setPointSize(max(9, self.schrift.pointSize() // 2))
        p.setFont(klein)
        p.setPen(pal.color(pal.ColorRole.PlaceholderText))
        p.setPen(QColor("#8aa0b4"))
        p.drawText(x + 6, y0, "MHz")
        p.end()

    def _stelle_bei(self, pos) -> int | None:
        for r, stelle in self._felder:
            if stelle is not None and r.contains(pos):
                return stelle
        return None

    # --- Bedienung --------------------------------------------------------------------------------
    def _schritt(self, stelle: int, richtung: int) -> None:
        self.setValue((self._hz + richtung * 10 ** stelle) / 1e6)

    def wheelEvent(self, ereignis) -> None:  # noqa: N802
        stelle = self._stelle_bei(ereignis.position().toPoint())
        if stelle is None:
            stelle = self._wahl if self._wahl is not None else 3
        d = ereignis.angleDelta().y()
        if d:
            self._wahl = stelle
            self._schritt(stelle, 1 if d > 0 else -1)
        ereignis.accept()

    def mouseMoveEvent(self, ereignis) -> None:  # noqa: N802
        s = self._stelle_bei(ereignis.position().toPoint())
        if s != self._maus:
            self._maus = s
            self.update()

    def leaveEvent(self, _ereignis) -> None:  # noqa: N802
        self._maus = None
        self.update()

    def mousePressEvent(self, ereignis) -> None:  # noqa: N802
        s = self._stelle_bei(ereignis.position().toPoint())
        if s is not None:
            self._wahl = s
        self.setFocus()
        self.update()

    def mouseDoubleClickEvent(self, _ereignis) -> None:  # noqa: N802
        self.eingabe_oeffnen()

    def keyPressEvent(self, ereignis) -> None:  # noqa: N802
        k = ereignis.key()
        stellen = [s for _, s in self._zeichen() if s is not None]
        if self._wahl is None:
            self._wahl = 3
        if k == Qt.Key.Key_Up:
            self._schritt(self._wahl, 1)
        elif k == Qt.Key.Key_Down:
            self._schritt(self._wahl, -1)
        elif k == Qt.Key.Key_Left:
            self._wahl = min(max(stellen), self._wahl + 1)
            self.update()
        elif k == Qt.Key.Key_Right:
            self._wahl = max(0, self._wahl - 1)
            self.update()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.eingabe_oeffnen()
        else:
            super().keyPressEvent(ereignis)

    def eingabe_oeffnen(self) -> None:
        self._eingabe.setGeometry(self.rect())
        self._eingabe.setText(f"{self._hz / 1e6:.6f}".replace(".", ","))
        self._eingabe.selectAll()
        self._eingabe.show()
        self._eingabe.setFocus()

    def _eingabe_fertig(self) -> None:
        t = self._eingabe.text().strip().lower().replace(" ", "").replace("mhz", "").replace(",", ".")
        try:
            self.setValue(float(t))
        except ValueError:
            pass
        self._eingabe.hide()
        self.setFocus()
