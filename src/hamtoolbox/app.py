"""Programmstart."""

from __future__ import annotations

import logging
import sys
import time
from logging.handlers import RotatingFileHandler


def _protokoll(name: str = "hamtoolbox.log") -> None:
    from hamtoolbox.dienste import pfade
    datei = pfade.log_dir() / name
    h = RotatingFileHandler(datei, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[h, logging.StreamHandler()])
    _absturz_protokoll(pfade.log_dir())


_MELDUNG_GEZEIGT = False


def _absturz_protokoll(ordner) -> None:
    """Fehler nicht verschlucken: Python-Ausnahmen (auch aus Qt-Slots und Threads) mit Traceback ins hamtoolbox.log,
    harte Abstürze in nativen Bibliotheken (Zugriffsverletzung) mit Python-Stack in crash.log. Ein windowed Windows-
    Programm hat keine Konsole – ohne das gingen alle Spuren verloren."""
    import faulthandler
    import threading
    log = logging.getLogger("hamtoolbox")
    try:
        faulthandler.enable(open(ordner / "crash.log", "a", encoding="utf-8"), all_threads=True)  # noqa: SIM115
    except (OSError, RuntimeError):
        pass

    def ausnahme(typ, wert, tb) -> None:
        global _MELDUNG_GEZEIGT
        if issubclass(typ, KeyboardInterrupt):
            sys.__excepthook__(typ, wert, tb)
            return
        log.critical("Unhandled error", exc_info=(typ, wert, tb))
        if _MELDUNG_GEZEIGT:
            return
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            if QApplication.instance() is not None:
                _MELDUNG_GEZEIGT = True
                QMessageBox.warning(None, "HAM Operator Toolbox",
                                    f"An error occurred: {typ.__name__}: {wert}\n\nThe program keeps running. "
                                    f"Details are in the file hamtoolbox.log in\n{ordner}\n\nPlease send this file "
                                    "with your bug report.")
        except Exception:  # noqa: BLE001 – die Meldung darf selbst nichts mehr auslösen
            pass

    def thread_ausnahme(a) -> None:
        if a.exc_type is RuntimeError and "Signal source has been deleted" in str(a.exc_value):
            return                       # Fenster während einer laufenden Netzabfrage geschlossen: kein Fehler
        log.critical("Unhandled error in thread %s", a.thread.name if a.thread else "?",
                     exc_info=(a.exc_type, a.exc_value, a.exc_traceback))

    sys.excepthook = ausnahme
    threading.excepthook = thread_ausnahme


def _lauf_beginn(ordner, version: str):
    """Startzeile ins Protokoll und Merkdatei „running“: liegt sie beim Start noch da, endete der letzte Lauf nicht
    regulär (Absturz, Virenscanner, Ausschalten) – auch wenn crash.log leer blieb."""
    import platform
    log = logging.getLogger("hamtoolbox")
    datei = ordner / "running"
    try:
        if datei.exists():
            log.warning("The previous run did not end normally (%s)", datei.read_text(encoding="utf-8").strip())
        datei.write_text(f"{version}, started {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
    except OSError as exc:
        log.info("Run marker not available: %s", exc)
    log.info("Start: version %s, %s, Python %s", version, platform.platform(), platform.python_version())
    return datei


def _lauf_ende(datei) -> None:
    logging.getLogger("hamtoolbox").info("Program ended normally")
    try:
        datei.unlink(missing_ok=True)
    except OSError:
        pass


#: Zertifikatsbündel der Systeme (macOS, Debian/Ubuntu, Fedora/openSUSE)
SYSTEM_ZERTIFIKATE = ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt",
                      "/etc/ssl/ca-bundle.pem")


def zertifikate() -> None:
    """HTTPS im Paket: das mitgelieferte OpenSSL sucht seine Zertifikate dort, wo es gebaut wurde (z. B. unter
    Homebrew). Fehlen sie dort, nimmt es die des Systems (SSL_CERT_FILE). Windows nutzt ohnehin den Zertifikatspeicher."""
    import os
    import ssl
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return
    p = ssl.get_default_verify_paths()
    if (p.cafile and os.path.isfile(p.cafile)) or (p.capath and os.path.isdir(p.capath) and os.listdir(p.capath)):
        return
    for datei in SYSTEM_ZERTIFIKATE:
        if os.path.isfile(datei):
            os.environ["SSL_CERT_FILE"] = datei
            return


def zahlenformat() -> None:
    """Zahlen in allen Eingabefeldern englisch (Dezimalpunkt), unabhängig von der Spracheinstellung des Systems."""
    from PySide6.QtCore import QLocale
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))


def main() -> int:
    zertifikate()
    if "--check" in sys.argv:                 # Selbstprüfung der mitgelieferten Teile, ohne Hauptfenster
        from hamtoolbox.pruefung import ausgeben
        i = sys.argv.index("--check")             # --check <Datei>: Liste in die Datei (CI, Windows ohne Konsole)
        datei = sys.argv[i + 1] if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("-") else None
        return ausgeben(datei)
    from hamtoolbox.dienste import aktualisieren
    if aktualisieren.SCHALTER in sys.argv:    # neue Version tauscht die Dateien der alten aus (kein Fenster)
        _protokoll("update.log")
        return aktualisieren.einsetzen(sys.argv[sys.argv.index(aktualisieren.SCHALTER) + 1])
    _protokoll()
    from hamtoolbox import APP_NAME, __version__
    from hamtoolbox.dienste import pfade
    lauf = _lauf_beginn(pfade.log_dir(), __version__)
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
    rc = app.exec()
    _lauf_ende(lauf)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
