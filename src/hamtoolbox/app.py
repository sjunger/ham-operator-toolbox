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


def zahlenformat() -> None:
    """Zahlen in allen Eingabefeldern englisch (Dezimalpunkt), unabhängig von der Spracheinstellung des Systems."""
    from PySide6.QtCore import QLocale
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))


def main() -> int:
    from hamtoolbox.dienste import pfade
    umzuege = pfade.alte_ordner_uebernehmen()   # vor dem ersten Zugriff auf die Ordner
    _protokoll()
    for alt, neu in umzuege:
        logging.getLogger(__name__).info("Übernommen: %s → %s", alt, neu)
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
    zahlenformat()                      # vor dem ersten Fenster
    with resources.as_file(resources.files("hamtoolbox.resources").joinpath("hamtoolbox.svg")) as symbol:
        app.setWindowIcon(QIcon(str(symbol)))
    fenster = Hauptfenster()
    fenster.zeigen()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
