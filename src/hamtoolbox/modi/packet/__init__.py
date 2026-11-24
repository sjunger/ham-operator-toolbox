"""Packet Radio: AX.25-UI-Rahmen mit AFSK 1200 Bd über FM (APRS, Bake, Nachrichten).

Die Aussendung ist FM mit ±3 kHz Hub um die Dial-Frequenz (Kanalmitte; Auftrag mit Audio 0 Hz). Vor dem
ersten Rahmen laufen 300 ms Flags (TXDELAY), damit Empfänger und Rauschsperre der Gegenstation anspringen.
"""

from __future__ import annotations

import hashlib
import threading

import numpy as np

from hamtoolbox.modi.packet import afsk, ax25

MODUS = "PACKET"
BANDBREITE_HZ = 11_000.0           # Carson: 2 · (3 kHz Hub + 2,2 kHz)
VORLAUF_FLAGS = 45                 # 300 ms bei 1200 Bd

_cache: dict[str, np.ndarray] = {}
_lock = threading.Lock()


def ist_packet(modus: str) -> bool:
    return modus.upper() == MODUS


def vorbereiten(rahmen: list[ax25.Rahmen]) -> str:
    """Aussendung berechnen und ablegen; liefert den Auftragstext „PACKET:<Schlüssel>“ für `phase12`."""
    ph = afsk.fm_phase(afsk.rahmen_audio([r.kodieren() for r in rahmen], VORLAUF_FLAGS))
    schluessel = hashlib.sha1(ph[::97].tobytes()).hexdigest()[:12]
    with _lock:
        _cache.clear()
        _cache[schluessel] = ph
    return f"PACKET:{schluessel}"


def phase12(text: str) -> np.ndarray:
    with _lock:
        ph = _cache.get(text.removeprefix("PACKET:"))
    if ph is None:
        raise ValueError("Packet: Aussendung nicht vorbereitet")
    return ph


def dauer_s(rahmen: list[ax25.Rahmen]) -> float:
    bits = len(ax25.hdlc_bits([r.kodieren() for r in rahmen], VORLAUF_FLAGS))
    return bits / afsk.BAUD
