"""Bausteine für schmale Fenster: Bedienzeile mit Umbruch, zwei Gruppen neben- oder untereinander, rollende Seite."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import (QBoxLayout, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea, QTabBar,
                               QTabWidget, QWidget)


def platz_fuer_hinweis(feld) -> None:
    """Eingabefeld mindestens so breit wie sein Platzhaltertext (samt Löschknopf)."""
    feld.setMinimumWidth(feld.fontMetrics().horizontalAdvance(feld.placeholderText())
                         + (44 if feld.isClearButtonEnabled() else 20))


def gruppe(*teile: QWidget) -> QWidget:
    """Elemente, die beim Umbruch zusammenbleiben (Bezeichnung und Feld)."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    for t in teile:
        h.addWidget(t)
    return w


class _Hoehe(QObject):
    def eventFilter(self, w, ev) -> bool:  # noqa: N802
        if ev.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest) and w.layout() is not None:
            h = w.layout().totalMinimumHeightForWidth(w.width()) if w.layout().hasHeightForWidth() else 0
            if h != w.minimumHeight():
                w.setMinimumHeight(max(0, h))
        return False


def hoehe_sichern(w: QWidget) -> None:
    """Mindesthöhe samt umbrechender Texte. Qt lässt diese bei der Mindesthöhe außer Acht und staucht dann Felder
    und Beschriftungen, bis sie abgeschnitten sind."""
    w.installEventFilter(_Hoehe(w))


class UmbruchZeile(QLayout):
    """Elemente nebeneinander, mit Umbruch. `rechts`: Statustext, steht am rechten Rand der letzten Zeile;
    als erstes Element angefügt steht er links, und was in seiner Zeile folgt, rückt nach rechts."""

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
        ab = self.spacing()                      # macOS nennt keinen festen Abstand (−1)
        return ab if ab >= 0 else 8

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
                rest = max(0, r.width() - z[-1][2] - z[-1][1].width()) if z else 0
                hinter = False                                 # ab dem Statustext an den rechten Rand
                for t, g, x in z:
                    text = self._rechts is not None and t.widget() is self._rechts
                    if hinter or text and t is z[-1][0] and t is not self._teile[0]:
                        x += rest
                    hinter = hinter or text
                    t.setGeometry(QRect(QPoint(r.x() + x, y + (hoehe - g.height()) // 2), g))
            y += hoehe + ab
        return y - ab - r.y()


class ZweiSpalten(QScrollArea):
    """Zwei Gruppen nebeneinander; bei schmalem Fenster untereinander, dann rollt die Seite."""

    def __init__(self, links: QWidget, rechts: QWidget):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._teile = (links, rechts)
        innen = QWidget()
        self._lay = QBoxLayout(QBoxLayout.Direction.LeftToRight, innen)
        self._lay.addWidget(links, 1)
        self._lay.addWidget(rechts, 1)
        self.setWidget(innen)

    def _rand(self) -> int:
        m = self._lay.contentsMargins()
        return m.left() + m.right()

    def _breiteste(self) -> int:
        """Mindestbreite des breiteren Teils; eine fest gesetzte (Kompass) steht nicht in minimumSizeHint."""
        return max(max(t.minimumSizeHint().width(), t.minimumWidth()) for t in self._teile)

    def _pruefen(self) -> None:
        breiteste = self._breiteste()
        neben = self.viewport().width() >= 2 * breiteste + max(0, self._lay.spacing()) + self._rand()
        richtung = QBoxLayout.Direction.LeftToRight if neben else QBoxLayout.Direction.TopToBottom
        if richtung != self._lay.direction():
            self._lay.setDirection(richtung)

    def event(self, ev) -> bool:
        if ev.type() == QEvent.Type.LayoutRequest:
            self._pruefen()
            self.updateGeometry()
        return super().event(ev)

    def resizeEvent(self, ev) -> None:
        self._pruefen()
        super().resizeEvent(ev)

    def minimumSizeHint(self) -> QSize:
        return QSize(self._breiteste() + self._rand()
                     + self.verticalScrollBar().sizeHint().width(), 200)


class Rollseite(QScrollArea):
    """Seite, die in der Höhe rollt, in der Breite aber nie abschneidet."""

    def __init__(self, inhalt: QWidget):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(inhalt)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.widget().minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width(), 160)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.widget().sizeHint()


class _UmbruchLeiste(QTabBar):
    """Reiterleiste ohne Rollpfeile: passen nicht alle Reiter nebeneinander, liegt über der Leiste eine umbrechende
    Reihe von Knöpfen, sodass immer alle Reiter zu sehen sind."""

    def __init__(self):
        super().__init__()
        self._reihe = QWidget(self)
        self._reihe.setAutoFillBackground(True)
        self._lay = UmbruchZeile()
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(4)
        self._reihe.setLayout(self._lay)
        self._reihe.setStyleSheet(               # überall gleich; native Mac-Knöpfe ragen über ihre Fläche hinaus
            "QPushButton { border: 1px solid palette(mid); border-radius: 4px; padding: 3px 9px;"
            " background: palette(button); color: palette(button-text); }"
            "QPushButton:checked { background: palette(highlight); color: palette(highlighted-text); }"
            "QPushButton:focus { border-color: palette(highlight); }")
        self._reihe.hide()
        self._knoepfe: list[QPushButton] = []
        self.currentChanged.connect(lambda _i: self._abgleichen())

    def _abgleichen(self) -> None:
        while len(self._knoepfe) < self.count():
            k, i = QPushButton(), len(self._knoepfe)
            k.setCheckable(True)
            k.clicked.connect(lambda _c=False, i=i: self._gewaehlt(i))
            self._lay.addWidget(k)
            self._knoepfe.append(k)
        for i, k in enumerate(self._knoepfe):
            da = i < self.count()
            k.setVisible(da and self.isTabVisible(i))
            if da:
                k.setText(self.tabText(i))
                k.setChecked(i == self.currentIndex())
        self._lay.invalidate()

    def _gewaehlt(self, i: int) -> None:
        self.setCurrentIndex(i)
        self._abgleichen()                       # auch beim Klick auf den aktiven Reiter bleibt er gedrückt

    def _verfuegbar(self) -> int:
        return self.parentWidget().width() if self.parentWidget() is not None else self.width()

    def umgebrochen(self) -> bool:
        noetig = sum(self.tabSizeHint(i).width() for i in range(self.count()) if self.isTabVisible(i))
        return noetig > self._verfuegbar()

    def sizeHint(self) -> QSize:  # noqa: N802
        if not self.umgebrochen():
            return super().sizeHint()
        b = self._verfuegbar()
        return QSize(b, self._lay.heightForWidth(b) + 4)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._lay.minimumSize().width(), super().minimumSizeHint().height())

    def _zeigen(self) -> None:
        um = self.umgebrochen()
        self._reihe.setVisible(um)
        if um:
            self._reihe.setGeometry(0, 0, self.width(), self.height())
            self._reihe.raise_()

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        self._zeigen()

    def tabLayoutChange(self) -> None:  # noqa: N802
        super().tabLayoutChange()
        self._abgleichen()
        self._zeigen()
        self.updateGeometry()


class UmbruchReiter(QTabWidget):
    """Reiter, deren Leiste bei schmalem Fenster umbricht, statt Reiter hinter Pfeilen zu verstecken."""

    def __init__(self):
        super().__init__()
        self.setTabBar(_UmbruchLeiste())
