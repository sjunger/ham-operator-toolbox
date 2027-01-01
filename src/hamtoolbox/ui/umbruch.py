"""Zeile von Bedienelementen, die bei schmalem Fenster in weitere Zeilen umbricht, statt Breite zu erzwingen."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLayout, QWidget


def gruppe(*teile: QWidget) -> QWidget:
    """Elemente, die beim Umbruch zusammenbleiben (Bezeichnung und Feld)."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    for t in teile:
        h.addWidget(t)
    return w


class UmbruchZeile(QLayout):
    """Elemente nebeneinander, mit Umbruch. `rechts`: Statustext, steht am rechten Rand der letzten Zeile."""

    def __init__(self, rechts: QLabel | None = None):
        super().__init__()
        self._teile: list = []
        self._rechts = rechts
        self.setContentsMargins(0, 0, 0, 0)
        if rechts is not None:
            rechts.setWordWrap(True)

    def rechts_anfuegen(self) -> None:
        """Nach allen anderen Elementen aufrufen."""
        self.addWidget(self._rechts)

    # --- Pflichtteile von QLayout ------------------------------------------------------------------
    def addItem(self, teil) -> None:  # noqa: N802
        self._teile.append(teil)

    def count(self) -> int:
        return len(self._teile)

    def itemAt(self, i: int):  # noqa: N802
        return self._teile[i] if 0 <= i < len(self._teile) else None

    def takeAt(self, i: int):  # noqa: N802
        return self._teile.pop(i) if 0 <= i < len(self._teile) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation.Horizontal

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, breite: int) -> int:  # noqa: N802
        return self._anordnen(QRect(0, 0, breite, 0), setzen=False)

    def setGeometry(self, r: QRect) -> None:  # noqa: N802
        super().setGeometry(r)
        self._anordnen(r, setzen=True)

    def _groesse(self, teil, breite: int) -> QSize:
        w = teil.widget()
        if w is self._rechts and w is not None:               # umbrechbarer Text: einzeilig, wenn er passt
            b = min(breite, w.fontMetrics().horizontalAdvance(w.text()) + 6)
            return QSize(b, max(w.heightForWidth(b), w.fontMetrics().height()))
        return teil.sizeHint()

    def _sichtbar(self) -> list:
        return [t for t in self._teile if not t.isEmpty()]

    def sizeHint(self) -> QSize:  # noqa: N802
        gr = [self._groesse(t, 1 << 20) for t in self._sichtbar()]
        return QSize(sum(g.width() for g in gr) + max(0, len(gr) - 1) * self._abstand(),
                     max((g.height() for g in gr), default=0))

    def minimumSize(self) -> QSize:  # noqa: N802
        gr = [t.minimumSize() if t.widget() is self._rechts else t.sizeHint() for t in self._sichtbar()]
        return QSize(max((g.width() for g in gr), default=0), max((g.height() for g in gr), default=0))

    def _abstand(self) -> int:
        return max(0, self.spacing())

    def _anordnen(self, r: QRect, setzen: bool) -> int:
        ab = self._abstand()
        zeilen: list[list] = [[]]
        x = 0
        for t in self._sichtbar():
            g = self._groesse(t, r.width())
            if zeilen[-1] and x + g.width() > r.width():
                zeilen.append([])
                x = 0
            zeilen[-1].append((t, g, x))
            x += g.width() + ab
        y = r.y()
        for z in zeilen:
            hoehe = max((g.height() for _, g, _ in z), default=0)
            if setzen:
                for t, g, x in z:
                    if t.widget() is self._rechts:
                        x = r.width() - g.width()
                    t.setGeometry(QRect(QPoint(r.x() + x, y + (hoehe - g.height()) // 2), g))
            y += hoehe + ab
        return y - ab - r.y()
