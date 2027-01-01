"""Fehler werden mit Traceback protokolliert statt verschluckt (windowed Windows-Programm ohne Konsole)."""

import logging
import sys
import threading

from hamtoolbox import app


def test_ausnahmen_landen_im_protokoll(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(app, "_MELDUNG_GEZEIGT", True)            # keine Meldung im Test
    app._absturz_protokoll(tmp_path)
    caplog.set_level(logging.CRITICAL)
    try:
        raise ValueError("Testfehler")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    t = threading.Thread(target=lambda: 1 / 0, name="probe")
    t.start()
    t.join()
    texte = [r.getMessage() for r in caplog.records]
    assert "Unhandled error" in texte and "Unhandled error in thread probe" in texte
    assert any(r.exc_info and r.exc_info[0] is ValueError for r in caplog.records)
    assert (tmp_path / "crash.log").exists()
    import faulthandler
    faulthandler.enable(sys.__stderr__)                           # wie vorher bei pytest


def test_fenster_waehrend_netzabfrage_geschlossen(tmp_path, monkeypatch, caplog):
    """Qt-Objekt schon gelöscht, wenn das Ergebnis kommt: kein Fehler im Protokoll; andere Fehler weiterhin."""
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    from hamtoolbox import app
    app._absturz_protokoll(tmp_path)

    def lauf(text):
        raise RuntimeError(text)
    for text in ("Signal source has been deleted", "echter Fehler"):
        t = threading.Thread(target=lauf, args=(text,))
        t.start()
        t.join()
    assert "echter Fehler" in caplog.text and "Signal source" not in caplog.text
