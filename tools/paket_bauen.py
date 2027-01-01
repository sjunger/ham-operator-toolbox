"""Anwenderpaket bauen (PyInstaller, onedir): ein Ordner, der ohne Python, Homebrew oder Entwicklerwerkzeuge startet.

Vorher: native/bauen.sh (macOS/Linux) bzw. die Windows-DLLs in src/hamtoolbox/_native. Aufruf aus dem Repository:

    .venv/bin/python tools/paket_bauen.py

Ergebnis in dist/paket/: macOS „HAM Operator Toolbox.app“, sonst ein Ordner „HAM Operator Toolbox“ mit dem
Programm und _internal; im Anwenderordner liegt das Programm (Windows: .exe) dann ganz oben, alles Übrige in
_internal – Anwender finden es sofort, ohne README zu lesen. Die mitgelieferten Bibliotheken in _native (eigene und fremde) übernimmt PyInstaller samt ihren
Abhängigkeiten (FFTW, libgfortran …) und verlinkt sie auf den Paketordner um.

Danach der Anwenderordner HAM-Operator-Toolbox-<Version>-<System>-<Architektur>/ mit dem Programm, README.txt,
Manual.pdf (Handbuch), Change.txt (aus CHANGELOG.md), LICENCE.txt (GPL-3 und Liste der fremden Teile), licences/ (deren Lizenztexte) und je
System einem Hilfsskript (Linux install.sh, Windows Verknüpfung auf dem Desktop) – und daraus das ZIP.
Mit --nur-zip wird nur der Ordner aus einem vorhandenen PyInstaller-Ergebnis neu zusammengestellt.
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src" / "hamtoolbox"
NAME = "HAM Operator Toolbox"
PAKET = REPO / "paket"
#: Benutzerhandbuch (tools/handbuch_bauen.py), im Paket als Manual.pdf
HANDBUCH = REPO / "docs" / "handbuch" / "HAM-Operator-Toolbox-Manual.pdf"
DIST = REPO / "dist" / "paket"
#: Python-Pakete im Programm, deren Lizenztexte (aus dist-info) nach licences/ kommen
PYTHON_PAKETE = ["PySide6", "shiboken6", "pyqtgraph", "numpy", "scipy", "pyserial", "tomli_w", "pillow", "pySSTV", "hidapi",
                 "sounddevice", "cffi", "pycparser"]


def system() -> str:
    return {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")


def architektur() -> str:
    m = platform.machine().lower()
    return {"x86_64": "x86_64", "amd64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}.get(m, m)


def programmsymbol(ordner: Path) -> Path | None:
    """Programmsymbol aus resources/hamtoolbox.svg: .ico (Windows) bzw. .icns (macOS) für die EXE/App – sonst
    setzt PyInstaller sein Python-Logo ein. Linux braucht keins (install.sh nimmt das SVG)."""
    if system() == "linux":
        return None
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PIL import Image
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    _app = QGuiApplication.instance() or QGuiApplication([])
    bild = QImage(1024, 1024, QImage.Format.Format_ARGB32)
    bild.fill(Qt.GlobalColor.transparent)
    maler = QPainter(bild)
    maler.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(str(SRC / "resources" / "hamtoolbox.svg")).render(maler, QRectF(0, 0, 1024, 1024))
    maler.end()
    png = ordner / "symbol.png"
    bild.save(str(png))
    if system() == "windows":
        ziel = ordner / "symbol.ico"
        Image.open(png).save(ziel, sizes=[(g, g) for g in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    else:
        ziel = ordner / "symbol.icns"
        Image.open(png).save(ziel)
    return ziel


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
    symbol = programmsymbol(bau)
    if symbol:
        befehl += ["--icon", str(symbol)]
    for f in sorted(nativ.iterdir()):
        if f.is_file():
            befehl += ["--add-binary", f"{f}{trenner}hamtoolbox/_native"]
        elif f.is_dir():                                   # z. B. lizenzen/
            befehl += ["--add-data", f"{f}{trenner}hamtoolbox/_native/{f.name}"]
    befehl.append(str(start))
    if "--nur-zip" not in sys.argv:
        print("PyInstaller", __version__, "…")
        rc = subprocess.call(befehl, cwd=REPO)
        if rc:
            return rc
    ordner = zusammenstellen(__version__)
    print("ZIP:", packen(ordner))
    return 0


# --- Texte ----------------------------------------------------------------------------------------------------------

START = {
    "macos": """
1. Double-click "HAM Operator Toolbox.app".
2. The first time, macOS says that it cannot check the program for malicious software (the program is not signed
   by Apple). Click "Done" (not "Move to Bin").
3. Open System Settings -> Privacy & Security. Scroll down: next to "HAM Operator Toolbox was blocked" click
   "Open Anyway", then enter your password.
4. Double-click the program again and click "Open Anyway". From now on it starts with a normal double-click.

You may move "HAM Operator Toolbox.app" into the folder Applications.

To see the --check list: open the app Terminal and type (with the path of this folder)
    "/path/to/HAM Operator Toolbox.app/Contents/MacOS/HAM Operator Toolbox" --check
""",
    "windows": """
1. Unzip the whole ZIP file first (right-click -> "Extract All..."). Do not start the program inside the ZIP.
2. Double-click "HAM Operator Toolbox.exe" in this folder.
3. The first time, Windows may show "Windows protected your PC" (the program is not signed). Click
   "More info", then "Run anyway".
4. Optional: double-click "Desktop shortcut.bat" in this folder to put a shortcut on the desktop.

HackRF One: Windows installs the driver itself if the HackRF firmware is 2017.02.1 or newer. Otherwise update the
firmware or install the WinUSB driver once with Zadig (https://zadig.akeo.ie).
CAT transceivers such as the Xiegu X6200 need the USB driver of their serial chip (X6200: WCH CH342/CH343 from
https://www.wch-ic.com) if Windows does not find one by itself.

To see the --check list: type cmd in the address bar of this folder, press Enter and type
    "HAM Operator Toolbox.exe" --check
A window shows the list.
""",
    "linux": """
Needs Ubuntu 24.04, Debian 13, Linux Mint 22, a current Raspberry Pi OS (64-bit) or newer.

1. Unzip the ZIP file into a folder of your choice, e.g. your home folder.
2. Once: open a terminal in this folder and run
       ./install.sh
   It installs what Linux needs for the program (sound, USB access for the HackRF, access to serial ports for
   CAT) and adds HAM Operator Toolbox to the application menu. It asks for your password (sudo). Log out and in
   again afterwards so that the serial port access becomes active.
3. Start HAM Operator Toolbox from the application menu, or in this folder with
       "./HAM Operator Toolbox"

To see the --check list:
    "./HAM Operator Toolbox" --check
""",
}

DATEIEN = {
    "macos": [("HAM Operator Toolbox.app", "the program")],
    "windows": [("HAM Operator Toolbox.exe", "the program - double-click to start"),
                ("Desktop shortcut.bat", "puts a shortcut to the program on the desktop"),
                ("_internal", "parts the program needs (leave it next to the program)")],
    "linux": [("HAM Operator Toolbox", "the program"),
              ("install.sh", "installs what Linux needs and adds a menu entry (run once)"),
              ("_internal", "parts the program needs (leave it next to the program)")],
}

INSTALLIEREN = {
    "macos": "Nothing has to be installed: the program and the parts it needs are in this folder.",
    "windows": "Nothing has to be installed: the program and the parts it needs are in this folder.",
    "linux": "The program and most parts it needs are in this folder. Run install.sh once (see below) for the rest.",
}

ORDNER = {
    "macos": """
  Settings and log   ~/Library/Application Support/HAM Operator Toolbox
  Program log        ~/Library/Logs/HAM Operator Toolbox/hamtoolbox.log
  I/Q recordings     ~/Documents/HAM Operator Toolbox
(~ is your home folder. In the Finder: menu Go -> Go to Folder..., then paste the path.)
""",
    "windows": """
  Settings and log   %APPDATA%\\HAM Operator Toolbox
  Program log        %LOCALAPPDATA%\\HAM Operator Toolbox\\logs\\hamtoolbox.log
  I/Q recordings     Documents\\HAM Operator Toolbox
(Paste the path into the address bar of the Explorer and press Enter.)
""",
    "linux": """
  Settings and log   ~/.config/ham-operator-toolbox
  Program log        ~/.local/state/ham-operator-toolbox/hamtoolbox.log
  I/Q recordings     ~/Documents/HAM Operator Toolbox
""",
}


def readme(version: str, os_: str) -> str:
    t = (PAKET / "README.txt").read_text(encoding="utf-8")
    titel = f"HAM Operator Toolbox {version}"
    t = t.replace("HAM Operator Toolbox {VERSION}\n" + "=" * 30, titel + "\n" + "=" * len(titel))
    dateien = DATEIEN[os_] + [("licences", "licence texts of the contained parts")]
    liste = "\n".join(f"  {n:<26} {b}" for n, b in dateien)
    return (t.replace("{DATEIEN}", liste).replace("{INSTALLIEREN}", INSTALLIEREN[os_]).replace("{START}", START[os_])
             .replace("{ORDNER}", ORDNER[os_]))


def change_txt() -> str:
    """CHANGELOG.md als schlichter Text: Kopf weg, Überschriften unterstrichen, ohne Markdown-Zeichen."""
    zeilen = (REPO / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
    aus = ["HAM Operator Toolbox – changes", "=" * 30, ""]
    begonnen = False
    for z in zeilen:
        if z.startswith("## "):
            begonnen = True
            titel = z[3:].replace("[", "").replace("]", "")
            titel = "Not yet released" if titel == "Unreleased" else "Version " + titel
            aus += ["", titel, "-" * len(titel)]
            continue
        if not begonnen or re.match(r"^\[[^\]]+\]: ", z):
            continue
        if z.startswith("### "):
            aus += ["", z[4:] + ":"]
            continue
        z = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", z)        # [Text](Link) → Text
        aus.append(z.replace("**", "").replace("`", ""))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(aus)).strip() + "\n"


def licence_txt() -> str:
    kopf = ("HAM Operator Toolbox\nCopyright (C) 2026 Stefan Junger, DO6SJR\n\n"
            "This program is free software: you can redistribute it and/or modify it under the terms of the GNU\n"
            "General Public License as published by the Free Software Foundation, either version 3 of the License,\n"
            "or (at your option) any later version.\n\n"
            "This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even\n"
            "the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General\n"
            "Public License below for more details.\n\n")
    return (kopf + (REPO / "LICENSE").read_text(encoding="utf-8")
            + (PAKET / "third-party.txt").read_text(encoding="utf-8"))


def lizenzen(ziel: Path) -> None:
    """licences/: Texte der fremden Teile – Bibliotheken (_native/lizenzen), Quelltextteile in native/, Python."""
    ziel.mkdir(parents=True, exist_ok=True)
    quelle = SRC / "_native" / "lizenzen"
    if quelle.is_dir():
        shutil.copytree(quelle, ziel, dirs_exist_ok=True)
    for name, datei in [("wsjtx", "native/jt/wsjtx/COPYING"), ("js8call", "native/js8/js8call/COPYING"),
                        ("libm17", "native/m17/libm17/LICENSE"),
                        ("ardopcf", "native/ardop/ardopcf/LICENSE"),
                        ("lq_lib", "native/lq/lq_lib/LICENSE"),
                        ("zf_log", "native/ardop/ardopcf/lib/zf_log/LICENSE"),
                        ("pocketfft", "native/libftx/third_party/pocketfft/LICENSE.md")]:
        (ziel / name).mkdir(exist_ok=True)
        shutil.copy2(REPO / datei, ziel / name)
    for f in (PAKET / "lizenzen").iterdir():                     # LGPL-3.0 (Qt, PySide6)
        shutil.copy2(f, ziel / f.name)
    import importlib.metadata as md
    for paket in PYTHON_PAKETE:
        try:
            d = md.distribution(paket)
        except md.PackageNotFoundError:
            continue
        texte = [f for f in (d.files or [])
                 if re.search(r"(licen[cs]e|copying|notice|authors)", f.name, re.I) and ".dist-info" in str(f)]
        for f in texte:
            pfad = Path(d.locate_file(f))
            if pfad.is_file():
                (ziel / "python" / paket).mkdir(parents=True, exist_ok=True)
                shutil.copy2(pfad, ziel / "python" / paket / pfad.name)
    for kandidat in [Path(sys.base_prefix) / "LICENSE.txt",
                     Path(sys.base_prefix) / "lib" / f"python{sys.version_info[0]}.{sys.version_info[1]}" / "LICENSE.txt",
                     Path(f"/usr/share/doc/python{sys.version_info[0]}.{sys.version_info[1]}/copyright")]:
        if kandidat.is_file():
            (ziel / "python" / "Python").mkdir(parents=True, exist_ok=True)
            shutil.copy2(kandidat, ziel / "python" / "Python" / "LICENSE.txt")
            break
    else:
        print("Warnung: Lizenztext von Python nicht gefunden")


def zusammenstellen(version: str) -> Path:
    os_ = system()
    ordner = DIST / f"HAM-Operator-Toolbox-{version}-{os_}-{architektur()}"
    if ordner.exists():
        shutil.rmtree(ordner)
    ordner.mkdir(parents=True)
    programm = DIST / (f"{NAME}.app" if os_ == "macos" else NAME)
    if not programm.exists():
        raise SystemExit(f"Fehlt: {programm} – zuerst ohne --nur-zip bauen")
    if os_ == "macos":                                         # Bündel mit Symlinks: ditto erhält sie
        subprocess.check_call(["ditto", str(programm), str(ordner / programm.name)])
    else:                                                      # Programm ganz oben, Übriges in _internal
        for teil in programm.iterdir():
            if teil.is_dir() and not teil.is_symlink():
                shutil.copytree(teil, ordner / teil.name, symlinks=True)
            else:
                shutil.copy2(teil, ordner / teil.name, follow_symlinks=False)
    nl = "\r\n" if os_ == "windows" else "\n"

    def text(name: str, inhalt: str) -> None:
        (ordner / name).write_bytes(inhalt.replace("\n", nl).encode("utf-8"))

    text("README.txt", readme(version, os_))
    text("Change.txt", change_txt())
    text("LICENCE.txt", licence_txt())
    shutil.copy2(HANDBUCH, ordner / "Manual.pdf")
    lizenzen(ordner / "licences")
    if os_ == "linux":
        shutil.copy2(PAKET / "install.sh", ordner / "install.sh")
        (ordner / "install.sh").chmod(0o755)
    elif os_ == "windows":
        text("Desktop shortcut.bat", (PAKET / "Desktop shortcut.bat").read_text(encoding="utf-8"))
    return ordner


def packen(ordner: Path) -> Path:
    zip_ = ordner.parent / (ordner.name + ".zip")
    zip_.unlink(missing_ok=True)
    if system() == "macos":                                    # erhält Symlinks und Rechte im .app-Bündel
        subprocess.check_call(["ditto", "-c", "-k", "--keepParent", str(ordner), str(zip_)])
        return zip_
    with zipfile.ZipFile(zip_, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(ordner.rglob("*")):
            name = str(Path(ordner.name) / f.relative_to(ordner))
            if f.is_symlink():                                 # Linux: Symlink als Symlink ablegen
                info = zipfile.ZipInfo(name)
                info.external_attr = (0o120777 << 16)
                z.writestr(info, str(f.readlink()))
            elif f.is_file():
                z.write(f, name)
    return zip_


if __name__ == "__main__":
    raise SystemExit(main())
