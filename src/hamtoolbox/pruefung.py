"""Selbstprüfung der mitgelieferten Teile (`ham-operator-toolbox --check`): findet und lädt das Programm alle
Bibliotheken und Hilfsprogramme? Für Paketbau, CI und Hilfe bei Anwenderproblemen; ohne Gerät und ohne Netz."""

from __future__ import annotations

import subprocess
import sys

from hamtoolbox import nativ

EIGENE = ["libftxc", "libdatvc", "libm17c", "libjs8c", "libjttyc", "libjtc", "libmskc", "libwsprc", "libfst4c", "liblqc"]


def _programm(pfad: str | None, *argumente: str) -> tuple[bool, str]:
    if not pfad:
        return False, "not found"
    try:
        r = subprocess.run([pfad, *argumente], capture_output=True, text=True, timeout=20,
                           creationflags=nativ.OHNE_FENSTER)
        zeile = (r.stdout or r.stderr).strip().splitlines()
        return r.returncode == 0, (zeile[0] if zeile else "") + f" ({pfad})"
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{e} ({pfad})"


def bericht() -> list[tuple[str, bool, str]]:
    aus: list[tuple[str, bool, str]] = []
    for name in EIGENE:
        p = nativ.pfad(name)
        try:
            nativ.lade(p)
            aus.append((name, True, str(p)))
        except OSError as e:
            aus.append((name, False, str(e)))
    import os

    from hamtoolbox.modi import wspr
    d = wspr.dekoder()
    aus.append(("wsprd", d.is_file() and os.access(d, os.X_OK), str(d)))
    from hamtoolbox.modi.ardop import modem as ardopmodem
    aus.append(("ARDOP modem", *_programm(str(nativ.programm(ardopmodem.PROGRAMM)), "--version")))
    try:
        from hamtoolbox.geraete import hackrf
        hackrf.bibliothek()
        aus.append(("libhackrf", True, "loaded"))
    except Exception as e:                                      # noqa: BLE001 – Bericht statt Absturz
        aus.append(("libhackrf", False, str(e)))
    try:
        from hamtoolbox.modi import freedv
        freedv._laden()
        aus.append(("libcodec2 (FreeDV, M17)", True, "loaded"))
    except Exception as e:                                      # noqa: BLE001
        aus.append(("libcodec2 (FreeDV, M17)", False, str(e)))
    try:
        from hamtoolbox.modi.freedata import modem
        modem.lib()
        aus.append(("libcodec2 (FreeDATA)", True, "loaded"))
    except Exception as e:                                      # noqa: BLE001
        aus.append(("libcodec2 (FreeDATA)", False, str(e)))
    from hamtoolbox.geraete import cat
    aus.append(("rigctld (Hamlib)", *_programm(cat.programm_pfad("rigctld"), "--version")))
    aus.append(("rotctld (Hamlib)", *_programm(cat.programm_pfad("rotctld"), "--version")))
    from hamtoolbox.modi.datv.empfaenger import ffmpeg_pfad
    aus.append(("ffmpeg", *_programm(ffmpeg_pfad(), "-hide_banner", "-version")))
    aus.append(("HTTPS certificates", *_zertifikate()))
    return aus


def _zertifikate() -> tuple[bool, str]:
    import os
    import ssl
    n = ssl.create_default_context().cert_store_stats().get("x509_ca", 0)
    quelle = os.environ.get("SSL_CERT_FILE") or ssl.get_default_verify_paths().cafile or "system store"
    if n == 0 and sys.platform == "win32":
        return True, "Windows certificate store"
    return n > 0, f"{n} root certificates ({quelle})"


def ausgeben(datei: str | None = None) -> int:
    from hamtoolbox import APP_NAME, __version__
    zeilen = [f"{APP_NAME} {__version__} – check of the bundled components"]
    fehler = 0
    for name, ok, info in bericht():
        zeilen.append(f"  {'OK  ' if ok else 'FAIL'}  {name:<26} {info}")
        fehler += not ok
    zeilen.append("All components found." if not fehler else f"{fehler} component(s) missing.")
    text = "\n".join(zeilen)
    if datei:
        with open(datei, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    elif sys.stdout is not None:
        print(text, flush=True)
    else:                                   # Windows-Programm ohne Konsole: Liste im Fenster zeigen
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication, QMessageBox
        app = QApplication.instance() or QApplication([])  # noqa: F841 – muss für das Fenster leben
        box = QMessageBox(QMessageBox.Icon.Information if not fehler else QMessageBox.Icon.Warning,
                          f"{APP_NAME} – check", text)
        box.setFont(QFont("Consolas"))
        box.exec()
    return 1 if fehler else 0
