"""Geräteschicht: Suche und Erzeugung der Geräte über ihre Kennung.

Kennungen:
    hackrf:SERIENNUMMER          HackRF One (mehrere gleichzeitig möglich)
    esp32c5:/dev/cu.usbmodem…    ESP32-C5 mit HAM-Operator-Toolbox-Firmware (nativer USB-Port)
    espdr-c5:/dev/cu.usbmodem…   ESP32-C5 mit der espdr-Firmware von esp32-sdr-trx (lädt sie selbst ins RAM)
    datei:/pfad/x.sigmf-meta     I/Q-Datei als Empfänger (…?rate=…&f=… für Formate ohne Metadaten)
    senke:/pfad/aufnahme         Datei-Senke (schreibt das Sendesignal als SigMF)
    cat:NAME                     CAT-Transceiver über Hamlib rigctld und seine USB-Soundkarte (Einstellungen im
                                 Geräteeintrag, siehe geraete/cat.py)
    ht:NAME                      FM-Handfunkgerät am Tonadapter (DigiRig, AIOC), siehe geraete/handfunk.py
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from hamtoolbox.geraete.basis import GeraeteFehler, RxQuelle, TxSenke

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Gefunden:
    kennung: str
    name: str
    art: str          # "hackrf", "esp32c5", "espdr-c5", "datei", "senke", "cat"
    empfang: bool
    senden: bool


def suche() -> list[Gefunden]:
    """Angeschlossene Geräte (ohne sie zu öffnen)."""
    gefunden: list[Gefunden] = []
    try:
        from hamtoolbox.geraete import hackrf
        for s in hackrf.seriennummern():
            gefunden.append(Gefunden(f"hackrf:{s}", f"HackRF One …{s[-8:]}", "hackrf", True, True))
    except GeraeteFehler as exc:
        log.info("HackRF not available: %s", exc)
    from hamtoolbox.geraete import esp32c5
    for port in esp32c5.finde_ports():
        gefunden.append(Gefunden(f"esp32c5:{port}", f"ESP32-C5 ({port})", "esp32c5", True, True))
        gefunden.append(Gefunden(f"espdr-c5:{port}", f"ESP32-C5 espdr firmware ({port})", "espdr-c5", True, True))
    return gefunden


def suche_hinweise() -> list[str]:
    """Angesteckte Geräte, die die Suche nicht nutzen kann, mit dem Weg zur Abhilfe (Windows: WinUSB-Treiber)."""
    try:
        from hamtoolbox.geraete import hackrf
        n = hackrf.ohne_zugriff()
    except GeraeteFehler:
        return []
    if not n:
        return []
    return [f"{n} HackRF connected, but HAM Operator Toolbox cannot open {'it' if n == 1 else 'them'}. "
            f"{hackrf.zugriff_hinweis()}"]


def erzeuge(kennung: str, ppm: float = 0.0, verstaerkung: dict | None = None) -> RxQuelle | TxSenke:
    v = verstaerkung or {}
    art = kennung.split(":", 1)[0]
    if art == "hackrf":
        from hamtoolbox.geraete.hackrf import HackRF
        return HackRF(kennung, ppm, lna=v.get("lna", 24), vga=v.get("vga", 20), txvga=v.get("txvga", 0),
                      bandfilter=bool(v.get("bandfilter", 0)),
                      iq_k=complex(float(v.get("iq_re", 0.0)), float(v.get("iq_im", 0.0))),
                      iq_baender={n: complex(float(w[0]), float(w[1])) for n, w in v.get("iq_baender", {}).items()},
                      lo_baender={n: complex(float(w[0]), float(w[1])) for n, w in v.get("lo_baender", {}).items()})
    if art == "esp32c5":
        from hamtoolbox.geraete.esp32c5 import ESP32C5
        return ESP32C5(kennung, ppm, gain=v.get("gain", 40), dgain=v.get("dgain", 42), txgain=v.get("txgain", 0))
    if art == "espdr-c5":
        from hamtoolbox.geraete.espdr_c5 import GAIN_VORGABE, EspdrC5
        return EspdrC5(kennung, ppm, gain=v.get("gain", GAIN_VORGABE), tx_leistung_db=v.get("txpower_db", -6.0),
                       thermal_modell=v.get("thermal_model"))
    if art == "cat":
        from hamtoolbox.geraete.cat import CatTransceiver
        return CatTransceiver(kennung, ppm, v)
    if art == "ht":
        from hamtoolbox.geraete.handfunk import Handfunk
        return Handfunk(kennung, ppm, v)
    if art == "datei":
        from hamtoolbox.geraete.datei import DateiQuelle
        return DateiQuelle(kennung, ppm)
    if art == "senke":
        from hamtoolbox.geraete.datei import DateiSenke
        return DateiSenke("datei:" + kennung.split(":", 1)[1], ppm)
    raise GeraeteFehler(f"Unknown device ID: {kennung}")
