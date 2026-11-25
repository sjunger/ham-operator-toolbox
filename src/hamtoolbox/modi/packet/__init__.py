"""Packet Radio: AX.25-UI-Rahmen mit AFSK 1200 Bd über FM (APRS, Bake, Nachrichten); auf Kurzwelle „PACKET-300“:
AFSK 300 Bd über SSB (Töne 1600/1800 Hz über Dial USB, Auftrag mit Audio 0 Hz).

Die Aussendung ist FM mit ±3 kHz Hub um die Dial-Frequenz (Kanalmitte; Auftrag mit Audio 0 Hz). Vor dem
ersten Rahmen laufen 300 ms Flags (TXDELAY), damit Empfänger und Rauschsperre der Gegenstation anspringen.
"""

from __future__ import annotations

import hashlib
import threading

import numpy as np

from hamtoolbox.modi.packet import afsk, ax25

MODUS = "PACKET"
MODUS_KW = "PACKET-300"
BANDBREITE_HZ = 11_000.0           # Carson: 2 · (3 kHz Hub + 2,2 kHz)
VORLAUF_FLAGS = 45                 # 300 ms bei 1200 Bd
VORLAUF_FLAGS_KW = 12              # 320 ms bei 300 Bd
#: belegter Audiobereich der 300-Bd-Aussendung über Dial (Töne 1600/1800 Hz ± Modulation)
BELEGT_KW = (1_450.0, 1_950.0)

_cache: dict[str, np.ndarray] = {}
_lock = threading.Lock()


def ist_packet(modus: str) -> bool:
    return modus.upper() in (MODUS, MODUS_KW)


def ist_kw(modus: str) -> bool:
    """APRS auf Kurzwelle: 300 Bd über SSB."""
    return modus.upper() == MODUS_KW


def parameter(modus: str) -> afsk.Parameter:
    return afsk.P300 if ist_kw(modus) else afsk.P1200


def vorbereiten(rahmen: list[ax25.Rahmen], modus: str = MODUS) -> str:
    """Aussendung berechnen und ablegen; liefert den Auftragstext „PACKET:<Schlüssel>“ für `phase12`."""
    roh = [r.kodieren() for r in rahmen]
    if ist_kw(modus):
        ph = afsk.rahmen_phase(roh, VORLAUF_FLAGS_KW, afsk.P300)        # SSB: Tonphase = Aussendung
    else:
        ph = afsk.fm_phase(afsk.rahmen_audio(roh, VORLAUF_FLAGS))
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


def dauer_s(rahmen: list[ax25.Rahmen], modus: str = MODUS) -> float:
    kw = ist_kw(modus)
    bits = len(ax25.hdlc_bits([r.kodieren() for r in rahmen], VORLAUF_FLAGS_KW if kw else VORLAUF_FLAGS))
    return bits / parameter(modus).baud
