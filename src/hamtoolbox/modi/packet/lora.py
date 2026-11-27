"""LoRa APRS (wie die verbreiteten Tracker und iGates nach OE5BPA/lora-aprs): 433,775 MHz, SF 12, 125 kHz,
CR 4/5, Sync-Wort 0x12, Präambel 8, expliziter Kopf mit CRC. Nutzlast: „<\\xff\\x01“ + APRS-Text im TNC2-Format
(„QUELLE>ZIEL,PFAD:Info“), ohne AX.25-Binärrahmen.

Funkteil aus `hamtoolbox.modi.lora` (SatSDR). In HAM Operator Toolbox läuft LoRa APRS als Variante von APRS/Packet; intern werden
die Rahmen als `ax25.Rahmen` geführt (Karte, Nachrichten, iGate wie bei AFSK).
"""

from __future__ import annotations

import logging

import numpy as np

from hamtoolbox.modi.lora.modulator import frame_iq
from hamtoolbox.modi.lora.phy import LoraParams
from hamtoolbox.modi.packet import ax25

log = logging.getLogger(__name__)

PARAM = LoraParams(sf=12, bandwidth=125_000.0, cr=1, crc=True, explicit=True, sync_word=0x12, preamble=8)
VORSPANN = b"<\xff\x01"
BANDBREITE_HZ = PARAM.bandwidth
RATE_PHASE = 500_000              # Phase der Aussendung (4 × Bandbreite)
RATE_EMPFANG = 250_000            # Breitkanal im Empfang (2 × Bandbreite)


def tnc2(r: ax25.Rahmen) -> str:
    pfad = "".join("," + str(a) for a in r.pfad)
    return f"{r.quelle}>{r.ziel}{pfad}:" + r.info.decode("latin-1")


def nutzlast(r: ax25.Rahmen) -> bytes:
    return VORSPANN + tnc2(r).encode("latin-1", "replace")


def rahmen_aus(nutz: bytes) -> ax25.Rahmen | None:
    """LoRa-Nutzlast → Rahmen (None, wenn kein LoRa-APRS-Text oder Rufzeichen nicht AX.25-tauglich)."""
    if not nutz.startswith(VORSPANN):
        return None
    text = nutz[len(VORSPANN):].decode("latin-1")
    kopf, sep, info = text.partition(":")
    quelle, _, rest = kopf.partition(">")
    teile = rest.split(",")
    if not sep or not quelle or not teile[0]:
        return None
    try:
        return ax25.ui_rahmen(quelle, teile[0], ",".join(teile[1:]), info.rstrip("\r\n"))
    except ValueError as exc:
        log.info("LoRa APRS: Rahmen nicht übernommen (%s): %s", exc, text)
        return None


def phase(rahmen: list[ax25.Rahmen]) -> np.ndarray:
    """Phasenverlauf (rad) bei RATE_PHASE; mehrere Rahmen als einzelne LoRa-Pakete direkt hintereinander."""
    teile = []
    start = 0.0
    for r in rahmen:
        z = frame_iq(nutzlast(r), PARAM, RATE_PHASE)
        ph = np.unwrap(np.angle(z.astype(np.complex128)))
        teile.append(ph - ph[0] + start)
        start = teile[-1][-1]
    return np.concatenate(teile) if teile else np.zeros(0)


def dauer_s(rahmen: list[ax25.Rahmen]) -> float:
    from hamtoolbox.modi.lora import phy
    return sum((PARAM.preamble + 4.25 + len(phy.encode(nutzlast(r), PARAM))) * PARAM.symbol_s for r in rahmen)


class LoraAprsEmpfaenger:
    """Breitkanal (250 kS/s, Kanalmitte = Dial) → LoRa-Empfänger SF 12 → `melden(ax25.Rahmen)`.
    `zuletzt` hält die letzte Nutzlast mit S/N und Ablage für die Anzeige."""

    def __init__(self, melden):
        from hamtoolbox.modi.lora.receiver import LoraReceiver
        self._melden = melden
        self.empfangen = 0
        self.verworfen = 0
        self.zuletzt: tuple[str, float, float] | None = None          # (Text, S/N dB, Ablage Hz)
        self._rx = LoraReceiver(PARAM.bandwidth, RATE_EMPFANG, self._rahmen, sfs=(PARAM.sf,), cr=PARAM.cr)

    def _rahmen(self, f) -> None:
        d = f.decoded
        if d.crc_ok is False:
            self.verworfen += 1
            return
        self.empfangen += 1
        self.zuletzt = (d.payload.decode("latin-1", "replace"), f.snr_db, f.cfo_hz)
        r = rahmen_aus(d.payload)
        if r is not None:
            self._melden(r)

    def zufuehren(self, x: np.ndarray) -> None:
        self._rx.feed(x)
