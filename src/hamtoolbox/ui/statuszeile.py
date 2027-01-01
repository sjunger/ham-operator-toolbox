"""Fußzeile, die lange Meldungen umbricht statt abzuschneiden (bis fünf Zeilen, darüber „…“ und Tooltip)."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt, QTimer, Slot
from PySide6.QtWidgets import QLabel, QSizePolicy, QStatusBar

ZEILEN = 5


class _Meldung(QLabel):
    def __init__(self):
        super().__init__()
        self.voll = ""
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._einpassen()

    def zeige(self, text: str) -> None:
        self.voll = text
        self._einpassen()

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            self._einpassen()

    def _hoehe(self, text: str) -> int:
        return self.fontMetrics().boundingRect(QRect(0, 0, max(1, self.width() - 2), 10_000),
                                               int(Qt.TextFlag.TextWordWrap), text or " ").height()

    def _einpassen(self) -> None:
        grenze = ZEILEN * self.fontMetrics().lineSpacing() + 1
        text = self.voll
        if self._hoehe(text) > grenze:
            kurz, lang = 0, len(text)                          # längster Anfang, der noch passt
            while kurz < lang:
                m = (kurz + lang + 1) // 2
                kurz, lang = (m, lang) if self._hoehe(text[:m] + "…") <= grenze else (kurz, m - 1)
            text = text[:kurz].rstrip() + "…"
        self.setText(text)
        self.setToolTip(self.voll if text != self.voll else "")
        self.setFixedHeight(max(self._hoehe(text), self.fontMetrics().lineSpacing()) + 2)


class Statuszeile(QStatusBar):
    """Wie QStatusBar; `showMessage`, `currentMessage` und `clearMessage` arbeiten mit der umbrechenden Meldung."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._meldung = _Meldung()
        self.addWidget(self._meldung, 1)
        self._ablauf = QTimer(self)
        self._ablauf.setSingleShot(True)
        self._ablauf.timeout.connect(self.clearMessage)

    @Slot(str)
    @Slot(str, int)
    def showMessage(self, text: str, ms: int = 0) -> None:  # noqa: N802
        self._ablauf.stop()
        self._meldung.zeige(text)
        if ms > 0:
            self._ablauf.start(ms)

    @Slot()
    def clearMessage(self) -> None:  # noqa: N802
        self._ablauf.stop()
        self._meldung.zeige("")

    def currentMessage(self) -> str:  # noqa: N802
        return self._meldung.voll
