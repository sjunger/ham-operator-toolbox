"""Fenster „Check for updates“: suchen, Änderungen zeigen, laden und prüfen, neu starten."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout

from hamtoolbox import APP_NAME, __version__
from hamtoolbox.dienste import aktualisieren
from hamtoolbox.ui.regenscatter_ansicht import _Holer


class UpdateDialog(QDialog):
    """`neustart(plandatei)` stößt den Austausch an und beendet die App; Rückgabe: Hinderungsgrund oder None."""
    _stand = Signal(str, float)                  # aus dem Ladefaden: Text, Anteil (negativ = unbestimmt)
    gefunden = Signal(object)                    # Neu oder None

    def __init__(self, neustart: Callable[[Path], str | None], neu: aktualisieren.Neu | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Check for updates")
        self.resize(720, 520)
        self._neustart = neustart
        self._neu: aktualisieren.Neu | None = None
        self._plan: Path | None = None
        self._halt = threading.Event()
        self._laedt = False
        lay = QVBoxLayout(self)
        self.text = QLabel()
        self.text.setWordWrap(True)
        lay.addWidget(self.text)
        self.aenderungen = QTextBrowser()
        self.aenderungen.setOpenExternalLinks(True)
        lay.addWidget(self.aenderungen, 1)
        self.balken = QProgressBar()
        lay.addWidget(self.balken)
        self.hinweis = QLabel()
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)
        zeile = QHBoxLayout()
        self.seite = QPushButton("Open download page")
        self.seite.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(aktualisieren.SEITE_URL)))
        zeile.addWidget(self.seite)
        zeile.addStretch(1)
        self.los = QPushButton()
        self.los.clicked.connect(self._weiter)
        zeile.addWidget(self.los)
        self.zu = QPushButton("Close")
        self.zu.clicked.connect(self.reject)
        zeile.addWidget(self.zu)
        lay.addLayout(zeile)
        self._holer = _Holer(self)
        self._holer.fertig.connect(self._fertig)
        self._stand.connect(self._fortschritt)
        self.balken.hide()
        self.los.hide()
        self.aenderungen.hide()
        if neu is not None:
            self._zeigen(neu)
        else:
            self.text.setText(f"Installed: {APP_NAME} {__version__}\nLooking for a new version …")
            self._holer.starten("suche", aktualisieren.suchen)

    # --- Anzeige ---------------------------------------------------------------------------------
    def _zeigen(self, neu: aktualisieren.Neu | None) -> None:
        self._neu = neu
        if neu is None:
            self.text.setText(f"Installed: {APP_NAME} {__version__}\nThis is the newest version.")
            return
        groesse = f" The download is {neu.datei.groesse / 1e6:.0f} MB." if neu.datei else ""
        self.text.setText(f"<b>Version {neu.version} is available.</b> Installed: {__version__}.{groesse}")
        self.aenderungen.setMarkdown(neu.aenderungen)
        self.aenderungen.show()
        grund = aktualisieren.hindernis(aktualisieren.ort())
        if neu.datei is None:
            grund = "There is no package for this computer. Please look at the download page."
        if grund:
            self.hinweis.setText(grund)
            return
        self.hinweis.setText("Your settings and your log are kept. You can go on working during the download.")
        self.los.setText("Download update")
        self.los.show()
        self.los.setDefault(True)

    def _fortschritt(self, text: str, anteil: float) -> None:
        if not self._laedt:
            return
        self.hinweis.setText(text)
        self.balken.setRange(0, 0 if anteil < 0 else 100)
        if anteil >= 0:
            self.balken.setValue(int(anteil * 100))

    # --- Ablauf ----------------------------------------------------------------------------------
    def _weiter(self) -> None:
        if self._plan is not None:
            grund = self._neustart(self._plan)
            if grund:
                self.hinweis.setText(grund)
            return
        neu, o, halt = self._neu, aktualisieren.ort(), self._halt
        self._laedt = True
        self.los.setEnabled(False)
        self.zu.setText("Cancel")
        self.balken.show()
        gemeldet = [-1]

        def stand(text: str, anteil: float) -> None:
            if anteil < 0 or int(anteil * 100) != gemeldet[0]:          # höchstens einmal je Prozent
                gemeldet[0] = int(anteil * 100)
                self._stand.emit(text, anteil)
        self._holer.starten("laden", lambda: aktualisieren.vorbereiten(neu, o, stand, halt))

    def _fertig(self, art: str, erg) -> None:
        if art == "suche":
            if isinstance(erg, Exception):
                self.text.setText(f"Installed: {APP_NAME} {__version__}\nThe search for a new version failed: {erg}")
                return
            self.gefunden.emit(erg)
            self._zeigen(erg)
            return
        self._laedt = False
        self.balken.hide()
        self.los.setEnabled(True)
        self.zu.setEnabled(True)
        self.zu.setText("Close")
        if isinstance(erg, aktualisieren.Abgebrochen):
            self._halt = threading.Event()
            self.hinweis.setText("Cancelled. Nothing was changed.")
        elif isinstance(erg, Exception):
            self.hinweis.setText(str(erg))
        else:
            self._plan = erg
            self.zu.setText("Later")
            self.los.setText("Install and restart")
            self.hinweis.setText("The new version was downloaded, checked and tested. “Install and restart” closes the "
                                 "program, replaces it and starts it again; this takes up to a minute.")

    def reject(self) -> None:
        if self._laedt:                          # erst abbrechen, dann bleibt das Fenster mit der Meldung stehen
            self._halt.set()
            self.zu.setEnabled(False)
            self.hinweis.setText("Cancelling …")
            return
        super().reject()
