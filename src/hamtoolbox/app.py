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
    import pyqtgraph as pg
    from PySide6.QtWidgets import QApplication

    from hamtoolbox import APP_NAME
    from hamtoolbox.ui.hauptfenster import Hauptfenster

    pg.setConfigOptions(antialias=False, imageAxisOrder="row-major")
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    fenster = Hauptfenster()
    fenster.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
