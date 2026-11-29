"""Erzeugt den Starter „HAM Operator Toolbox.app“ für macOS (Standard: auf dem Schreibtisch).

Das Bundle startet HAM Operator Toolbox aus der Entwicklungsumgebung (.venv dieses Repos). Symbol aus
src/hamtoolbox/resources/hamtoolbox.svg. Nach SatSDR.

Aufruf:  .venv/bin/python tools/make_macos_app.py [Zielordner]
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

REPO = Path(__file__).resolve().parent.parent
SVG = REPO / "src" / "hamtoolbox" / "resources" / "hamtoolbox.svg"
VENV_PY = REPO / ".venv" / "bin" / "python"
GROESSEN = [16, 32, 128, 256, 512]


def icns(ziel: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication.instance() or QGuiApplication([])
    r = QSvgRenderer(str(SVG))
    with tempfile.TemporaryDirectory() as tmp:
        satz = Path(tmp) / "HAM Operator Toolbox.iconset"
        satz.mkdir()
        for g in GROESSEN:
            for faktor in (1, 2):
                px = g * faktor
                bild = QImage(px, px, QImage.Format.Format_ARGB32)
                bild.fill(Qt.GlobalColor.transparent)
                p = QPainter(bild)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                r.render(p, QRectF(0, 0, px, px))
                p.end()
                bild.save(str(satz / f"icon_{g}x{g}{'@2x' if faktor == 2 else ''}.png"))
        subprocess.run(["iconutil", "-c", "icns", str(satz), "-o", str(ziel)], check=True)


def bauen(ordner: Path) -> Path:
    if not VENV_PY.exists():
        sys.exit(f"Keine virtuelle Umgebung gefunden: {VENV_PY}")
    sys.path.insert(0, str(REPO / "src"))
    from hamtoolbox import __version__

    app = ordner / "HAM Operator Toolbox.app"
    if app.exists():
        shutil.rmtree(app)
    macos = app / "Contents" / "MacOS"
    res = app / "Contents" / "Resources"
    macos.mkdir(parents=True)
    res.mkdir(parents=True)
    with open(app / "Contents" / "Info.plist", "wb") as fh:
        plistlib.dump({
            "CFBundleName": "HAM Operator Toolbox", "CFBundleDisplayName": "HAM Operator Toolbox",
            "CFBundleIdentifier": "io.j-lab.hamtoolbox", "CFBundleVersion": __version__,
            "CFBundleShortVersionString": __version__, "CFBundlePackageType": "APPL",
            "CFBundleExecutable": "HAM Operator Toolbox", "CFBundleIconFile": "HAM Operator Toolbox",
            "LSMinimumSystemVersion": "12.0", "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "Copyright Stefan Junger",
            "NSMicrophoneUsageDescription": "HAM Operator Toolbox transmits voice from the microphone in FreeDV and M17 "
                                            "(only while the PTT button is pressed).",
            "CFBundleDevelopmentRegion": "en", "CFBundleLocalizations": ["en"],
        }, fh)
    starter = macos / "HAM Operator Toolbox"
    starter.write_text("#!/bin/sh\n# Starter für HAM Operator Toolbox aus der Entwicklungsumgebung\n"
                       f'exec "{VENV_PY}" -m hamtoolbox "$@"\n', encoding="utf-8")
    starter.chmod(0o755)
    icns(res / "HAM Operator Toolbox.icns")
    subprocess.run(["touch", str(app)], check=False)
    return app


if __name__ == "__main__":
    ziel = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path.home() / "Desktop"
    print(f"Erstellt: {bauen(ziel)}")
