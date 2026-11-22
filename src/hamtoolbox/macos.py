"""macOS-Anpassungen (nach SatSDR). Nur auf macOS aufrufen."""

from __future__ import annotations

import ctypes
import ctypes.util
import logging

log = logging.getLogger(__name__)
_UTF8 = 0x08000100


def setze_prozessname(name: str) -> None:
    """Name in der Menüleiste statt „Python“ beim Start aus der venv.

    Muss vor dem Erzeugen der QApplication laufen; ändert das Info-Dictionary des Haupt-Bundles im Speicher.
    """
    try:
        cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
        cf.CFBundleGetMainBundle.restype = ctypes.c_void_p
        cf.CFBundleGetInfoDictionary.restype = ctypes.c_void_p
        cf.CFBundleGetInfoDictionary.argtypes = [ctypes.c_void_p]
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFDictionarySetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        info = cf.CFBundleGetInfoDictionary(cf.CFBundleGetMainBundle())
        if not info:
            return
        for schluessel in (b"CFBundleName", b"CFBundleDisplayName"):
            cf.CFDictionarySetValue(info, cf.CFStringCreateWithCString(None, schluessel, _UTF8),
                                    cf.CFStringCreateWithCString(None, name.encode(), _UTF8))
    except (OSError, AttributeError) as exc:
        log.debug("Prozessname nicht gesetzt: %s", exc)
