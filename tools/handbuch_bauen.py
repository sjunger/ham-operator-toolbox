"""Handbuch als PDF bauen: docs/handbuch/handbuch.typ → docs/handbuch/HAM-Operator-Toolbox-Manual.pdf.

Braucht Typst (https://typst.app, `brew install typst`). Die Bilder erzeugt tools/handbuch_bilder.py.

    .venv/bin/python tools/handbuch_bauen.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUELLE = REPO / "docs" / "handbuch" / "handbuch.typ"
ZIEL = REPO / "docs" / "handbuch" / "HAM-Operator-Toolbox-Manual.pdf"


def main() -> int:
    typst = shutil.which("typst")
    if not typst:
        print("Typst fehlt: brew install typst (oder https://github.com/typst/typst/releases)")
        return 1
    sys.path.insert(0, str(REPO / "src"))
    from hamtoolbox import __version__
    rc = subprocess.call([typst, "compile", "--root", str(REPO), "--input", f"version={__version__}",
                          str(QUELLE), str(ZIEL)])
    if rc == 0:
        print(ZIEL.relative_to(REPO), f"({ZIEL.stat().st_size / 1e6:.1f} MB)")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
