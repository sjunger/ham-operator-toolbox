"""Anwenderpaket bauen (PyInstaller, onedir): ein Ordner, der ohne Python, Homebrew oder Entwicklerwerkzeuge startet.

Vorher: native/bauen.sh (macOS/Linux) bzw. die Windows-DLLs in src/hamtoolbox/_native. Aufruf aus dem Repository:

    .venv/bin/python tools/paket_bauen.py

Ergebnis in dist/paket/: macOS „HAM Operator Toolbox.app“, sonst ein Ordner „HAM Operator Toolbox“ mit dem
Programm darin. Die mitgelieferten Bibliotheken in _native (eigene und fremde) übernimmt PyInstaller samt ihren
Abhängigkeiten (FFTW, libgfortran …) und verlinkt sie auf den Paketordner um.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src" / "hamtoolbox"
NAME = "HAM Operator Toolbox"


def main() -> int:
    sys.path.insert(0, str(REPO / "src"))
    from hamtoolbox import __version__
    nativ = SRC / "_native"
    if not nativ.is_dir() or not any(nativ.iterdir()):
        print("Fehlt: src/hamtoolbox/_native – zuerst native/bauen.sh")
        return 1
    bau = REPO / "build" / "paket"
    bau.mkdir(parents=True, exist_ok=True)
    start = bau / "start.py"
    start.write_text("from hamtoolbox.app import main\n\nraise SystemExit(main())\n", encoding="utf-8")
    trenner = ";" if sys.platform == "win32" else ":"
    befehl = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", NAME,
              "--distpath", str(REPO / "dist" / "paket"), "--workpath", str(bau / "arbeit"),
              "--specpath", str(bau), "--paths", str(REPO / "src"),
              "--collect-submodules", "hamtoolbox", "--collect-data", "hamtoolbox",
              "--osx-bundle-identifier", "io.j-lab.hamtoolbox"]
    for f in sorted(nativ.iterdir()):
        if f.is_file():
            befehl += ["--add-binary", f"{f}{trenner}hamtoolbox/_native"]
        elif f.is_dir():                                   # z. B. lizenzen/
            befehl += ["--add-data", f"{f}{trenner}hamtoolbox/_native/{f.name}"]
    befehl.append(str(start))
    print("PyInstaller", __version__, "…")
    return subprocess.call(befehl, cwd=REPO)


if __name__ == "__main__":
    raise SystemExit(main())
