"""Empfangene WSPR- und FST4W-Spots an wsprnet.org melden – wie WSJT-X (Network/WSPRNet.cpp): je Spot ein POST an
http://wsprnet.org/post/ mit function=wspr, Datum/Zeit, S/N, DT, Drift, Sendefrequenz, Rufzeichen, Locator, dBm,
eigenem Rufzeichen, Locator und Empfangsfrequenz (Dial + 1500 Hz) sowie dem Modus (WSPR 2; FST4W die Periode in
Minuten, 2 min als 3).

Nur mit eingeschaltetem Schalter in Einstellungen → Dienste (veröffentlicht Rufzeichen und Locator).
"""

from __future__ import annotations

import logging
import threading
import time
import urllib.parse
import urllib.request

from hamtoolbox import __version__

ZIEL = "http://wsprnet.org/post/"
log = logging.getLogger(__name__)


def modus_kennung(modus: str) -> str:
    m = modus.upper()
    if m == "WSPR":
        return "2"
    if m.startswith("FST4W-"):
        tr = int(round(int(m.split("-")[1]) / 60))
        return str(tr + 1 if tr == 2 else tr)
    return ""


def spot_daten(d, slot_beginn: float, dial_hz: float, modus: str, eigen: str, eigen_loc: str) -> dict[str, str]:
    """Ein Spot (ftx.Dekodierung aus WSPR/FST4W) → Formularfelder wie WSJT-X."""
    w = d.text.split()
    dbm = w[-1] if w and w[-1].lstrip("-").isdigit() else ""
    t = time.gmtime(slot_beginn)
    return {
        "function": "wspr", "date": time.strftime("%y%m%d", t), "time": time.strftime("%H%M", t),
        "sig": str(int(d.snr_db)), "dt": f"{d.dt:.1f}", "drift": str(int(round(d.drift_hz_s * 60))),
        "tqrg": f"{(dial_hz + d.freq_hz) / 1e6:.6f}", "tcall": d.sender, "tgrid": d.locator, "dbm": dbm,
        "version": f"HAM-Operator-Toolbox {__version__}", "rcall": eigen.upper(), "rgrid": eigen_loc[:6],
        "rqrg": f"{(dial_hz + 1500.0) / 1e6:.6f}", "mode": modus_kennung(modus),
    }


def _senden(daten: dict[str, str]) -> None:
    roh = urllib.parse.urlencode(daten).encode()
    anfrage = urllib.request.Request(ZIEL, data=roh, headers={"Content-Type": "application/x-www-form-urlencoded",
                                                              "User-Agent": f"HAM-Operator-Toolbox/{__version__}"})
    with urllib.request.urlopen(anfrage, timeout=20) as antwort:      # noqa: S310 (feste Adresse)
        antwort.read()


def melden(spots: list[dict[str, str]], fertig=None) -> None:
    """Spots im Hintergrund nacheinander senden; `fertig(anzahl_ok, fehler_text)` danach."""
    def lauf():
        ok, fehler = 0, ""
        for s in spots:
            try:
                _senden(s)
                ok += 1
            except OSError as exc:
                fehler = str(exc)
                log.warning("wsprnet: %s", exc)
        if fertig:
            fertig(ok, fehler)
    threading.Thread(target=lauf, daemon=True, name="wsprnet").start()
