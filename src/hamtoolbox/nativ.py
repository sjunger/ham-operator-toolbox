"""Native Bibliotheken plattformunabhängig finden und laden (macOS .dylib, Linux .so, Windows .dll).

Eigene Bibliotheken liegen in `hamtoolbox/_native` (native/bauen.sh). Unter Windows liegen dort auch die mitgelieferten
fremden DLLs (libgfortran, FFTW, HackRF, libusb, codec2 …). Seit Python 3.8 sucht Windows abhängige DLLs nicht mehr
über PATH; der Ordner wird deshalb vor dem ersten Laden mit os.add_dll_directory freigegeben.
"""

from __future__ import annotations

import ctypes
import os
import sys
import threading
from pathlib import Path

NATIV = Path(__file__).resolve().parent / "_native"
#: Windows: Hilfsprogramme (rigctld, ffmpeg, wsprd) ohne eigenes Konsolenfenster starten (die App ist ein Fensterprogramm)
OHNE_FENSTER = 0x08000000 if sys.platform == "win32" else 0   # subprocess.CREATE_NO_WINDOW
_freigegeben: list = []
_sperre = threading.Lock()


def endung() -> str:
    return {"darwin": "dylib", "win32": "dll"}.get(sys.platform, "so")


def pfad(name: str) -> Path:
    """Eigene Bibliothek, z. B. pfad("libftxc") → …/_native/libftxc.dylib|.so|.dll."""
    return NATIV / f"{name}.{endung()}"


def programm(name: str) -> Path:
    """Eigenes Hilfsprogramm, unter Windows mit .exe."""
    return NATIV / (f"{name}.exe" if sys.platform == "win32" else name)


def dll_ordner_freigeben() -> None:
    """Windows: _native als Suchort für abhängige DLLs freigeben (einmal je Prozess)."""
    if sys.platform != "win32" or _freigegeben:
        return
    with _sperre:
        if not _freigegeben and NATIV.is_dir():
            _freigegeben.append(os.add_dll_directory(str(NATIV)))


def lade(p: str | Path) -> ctypes.CDLL:
    dll_ordner_freigeben()
    return ctypes.CDLL(str(p))


def mitgeliefert(name: str) -> list[str]:
    """Fremde Bibliothek, die im Anwenderpaket in _native liegt (z. B. "libhackrf"), sonst leer – sie geht der
    Systembibliothek vor."""
    p = NATIV / f"{name}.{endung()}"
    return [str(p)] if p.is_file() else []


def fremd(namen_mac: list[str], namen_linux: list[str], namen_windows: list[str]) -> list[str]:
    """Kandidaten für eine fremde Bibliothek in Suchreihenfolge; unter Windows zuerst die mitgelieferte in _native."""
    if sys.platform == "win32":
        return [str(NATIV / n) for n in namen_windows] + namen_windows
    if sys.platform == "darwin":
        return namen_mac + namen_linux
    return namen_linux
