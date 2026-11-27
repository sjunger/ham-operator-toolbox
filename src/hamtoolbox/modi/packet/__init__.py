"""Packet Radio: AX.25-UI-Rahmen mit AFSK 1200 Bd über FM (APRS, Bake, Nachrichten); auf Kurzwelle „PACKET-300“:
AFSK 300 Bd über SSB (Töne 1600/1800 Hz über Dial USB, Auftrag mit Audio 0 Hz); „PACKET-9600“: G3RUH 9600 Bd
über FM (Basisband verwürfelt, 48 kS/s, eigener Breitkanal im Empfang); „PACKET-LORA“: LoRa APRS (SF 12, 125 kHz,
Breitkanal 250 kS/s, siehe `packet.lora`).

Die Aussendung ist FM mit ±3 kHz Hub um die Dial-Frequenz (Kanalmitte; Auftrag mit Audio 0 Hz). Vor dem
ersten Rahmen laufen 300 ms Flags (TXDELAY), damit Empfänger und Rauschsperre der Gegenstation anspringen.
"""

from __future__ import annotations

import hashlib
import threading

import numpy as np

from hamtoolbox.modi.packet import afsk, ax25, g3ruh

MODUS = "PACKET"
MODUS_KW = "PACKET-300"
MODUS_9600 = "PACKET-9600"
MODUS_LORA = "PACKET-LORA"
BANDBREITE_HZ = 11_000.0           # Carson: 2 · (3 kHz Hub + 2,2 kHz)
VORLAUF_FLAGS = 45                 # 300 ms bei 1200 Bd
VORLAUF_FLAGS_KW = 12              # 320 ms bei 300 Bd
#: belegter Audiobereich der 300-Bd-Aussendung über Dial (Töne 1600/1800 Hz ± Modulation)
BELEGT_KW = (1_450.0, 1_950.0)

_cache: dict[str, tuple[np.ndarray, int]] = {}         # Schlüssel → (Phase, Abtastrate)
_lock = threading.Lock()


def ist_packet(modus: str) -> bool:
    return modus.upper() in (MODUS, MODUS_KW, MODUS_9600, MODUS_LORA)


def ist_9600(modus: str) -> bool:
    return modus.upper() == MODUS_9600


def ist_lora(modus: str) -> bool:
    return modus.upper() == MODUS_LORA


def bandbreite(modus: str) -> float:
    if ist_lora(modus):
        from hamtoolbox.modi.packet import lora
        return lora.BANDBREITE_HZ
    return g3ruh.BANDBREITE_HZ if ist_9600(modus) else BANDBREITE_HZ


def ist_kw(modus: str) -> bool:
    """APRS auf Kurzwelle: 300 Bd über SSB."""
    return modus.upper() == MODUS_KW


def parameter(modus: str) -> afsk.Parameter:
    return afsk.P300 if ist_kw(modus) else afsk.P1200


def vorbereiten(rahmen: list[ax25.Rahmen], modus: str = MODUS) -> str:
    """Aussendung berechnen und ablegen; liefert den Auftragstext „PACKET:<Schlüssel>“ für `phase12`."""
    roh = [r.kodieren() for r in rahmen]
    rate = afsk.RATE
    if ist_lora(modus):
        from hamtoolbox.modi.packet import lora
        ph, rate = lora.phase(rahmen), lora.RATE_PHASE
    elif ist_9600(modus):
        ph, rate = g3ruh.fm_phase(g3ruh.basisband(roh)), g3ruh.RATE
    elif ist_kw(modus):
        ph = afsk.rahmen_phase(roh, VORLAUF_FLAGS_KW, afsk.P300)        # SSB: Tonphase = Aussendung
    else:
        ph = afsk.fm_phase(afsk.rahmen_audio(roh, VORLAUF_FLAGS))
    schluessel = hashlib.sha1(ph[::97].tobytes()).hexdigest()[:12]
    with _lock:
        _cache.clear()
        _cache[schluessel] = (ph, rate)
    return f"PACKET:{schluessel}"


def _eintrag(text: str) -> tuple[np.ndarray, int]:
    with _lock:
        e = _cache.get(text.removeprefix("PACKET:"))
    if e is None:
        raise ValueError("Packet: Aussendung nicht vorbereitet")
    return e


def phase12(text: str) -> np.ndarray:
    """Phase der Aussendung (bei `phase_rate`; 12 kS/s außer 9600 Bd mit 48 kS/s)."""
    return _eintrag(text)[0]


def phase_rate(text: str) -> int:
    return _eintrag(text)[1]


def dauer_s(rahmen: list[ax25.Rahmen], modus: str = MODUS) -> float:
    if ist_lora(modus):
        from hamtoolbox.modi.packet import lora
        return lora.dauer_s(rahmen)
    if ist_9600(modus):
        return len(ax25.hdlc_bits([r.kodieren() for r in rahmen], g3ruh.VORLAUF_FLAGS)) / g3ruh.BAUD
    kw = ist_kw(modus)
    bits = len(ax25.hdlc_bits([r.kodieren() for r in rahmen], VORLAUF_FLAGS_KW if kw else VORLAUF_FLAGS))
    return bits / parameter(modus).baud
