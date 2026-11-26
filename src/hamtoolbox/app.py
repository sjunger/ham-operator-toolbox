"""Programmstart."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler


def _protokoll() -> None:
    from hamtoolbox.dienste import pfade
    datei = pfade.log_dir() / "hamtoolbox.log"
    h = RotatingFileHandler(datei, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[h, logging.StreamHandler()])


def main() -> int:
    _protokoll()
    from hamtoolbox import APP_NAME
    if sys.platform == "darwin":
        from hamtoolbox.macos import setze_prozessname
        setze_prozessname(APP_NAME)  # vor der QApplication
    from importlib import resources

    import pyqtgraph as pg
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.ui.hauptfenster import Hauptfenster

    pg.setConfigOptions(antialias=False, imageAxisOrder="row-major")
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    deutsch(app)
    with resources.as_file(resources.files("hamtoolbox.resources").joinpath("hamtoolbox.svg")) as symbol:
        app.setWindowIcon(QIcon(str(symbol)))
    fenster = Hauptfenster()
    fenster.zeigen()
    return app.exec()


def deutsch(app) -> None:
    """Qt-eigene Texte (OK/Abbrechen, Ja/Nein, Dateidialoge) auf Deutsch."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    uebersetzer = QTranslator(app)
    if uebersetzer.load("qtbase_de", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(uebersetzer)


if __name__ == "__main__":
    raise SystemExit(main())
