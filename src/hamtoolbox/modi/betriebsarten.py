"""Eigenschaften der Betriebsarten an einer Stelle: FT8, FT4, Q65-<Periode><Untermodus>, JT65A–C, JT4A–G
JTTY sowie PSK31/63/125 und RTTY (Tastatur-zu-Tastatur, Frequenzangabe = Signalmitte).

Alle Funktionen nehmen den Modusnamen aus der Bandtabelle („FT8“, „FT4“, „Q65-30B“, „JT4F“ …).
"""

from __future__ import annotations

import numpy as np

from hamtoolbox.modi import cw, fst4, ftx, hell, jt65, lq8, m17, msk144, olivia, psk, q65, rtty, wspr


def ist_jtty(modus: str) -> bool:
    """JTTY: ohne UTC-Raster (Tastatur-zu-Tastatur)."""
    return modus.upper() == "JTTY"


def ist_psk(modus: str) -> bool:
    """PSK31, PSK63, PSK125 (BPSK, ohne Zeitraster)."""
    return psk.ist_psk(modus)


def ist_rtty(modus: str) -> bool:
    """RTTY (Baudot-FSK, ohne Zeitraster)."""
    return rtty.ist_rtty(modus)


def ist_olivia(modus: str) -> bool:
    """Olivia T/B (MFSK mit Walsh-Hadamard-Code, ohne Zeitraster)."""
    return olivia.ist_olivia(modus)


def ist_hell(modus: str) -> bool:
    """Feld-Hell (Hellschreiber, Bild statt Zeichen)."""
    return hell.ist_hell(modus)


def ist_kgstv(modus: str) -> bool:
    """KG-STV (digitale Standbilder, MSK/4-FSK 1200 Baud; Audio 0 Hz, absolute Tonfrequenz 1200 … 1800 Hz)."""
    from hamtoolbox.modi import kgstv
    return kgstv.ist_kgstv(modus)


def ist_packet(modus: str) -> bool:
    from hamtoolbox.modi import packet
    return packet.ist_packet(modus)


def ist_freedv(modus: str) -> bool:
    from hamtoolbox.modi import freedv
    return freedv.ist_freedv(modus)


def ist_freedata(modus: str) -> bool:
    """FreeDATA (Daten über codec2-OFDM, ARQ); belegt bis 2,5 kHz um 1500 Hz über Dial (USB)."""
    return modus.upper() == "FREEDATA"


def ist_ardop(modus: str) -> bool:
    """ARDOP (Daten, ARQ/FEC); belegt je nach gewählter Bandbreite bis 2 kHz um 1500 Hz über Dial (USB)."""
    return modus.upper() == "ARDOP"


#: ARDOP mit 2000 Hz Bandbreite plus Rand um 1500 Hz Audio
ARDOP_BELEGT = (1_500.0 - 1_050.0, 1_500.0 + 1_050.0)

#: FreeDATA belegt höchstens OFDM-2438 plus Rand um 1500 Hz Audio
FREEDATA_BELEGT = (1_500.0 - 1_270.0, 1_500.0 + 1_270.0)


def ist_klartext(modus: str) -> bool:
    """Tastatur-Betriebsarten ohne Zeitraster, auf die Signalmitte abgestimmt (Reiter „PSK/RTTY/Olivia“, „HELL“)."""
    return ist_psk(modus) or ist_rtty(modus) or ist_olivia(modus) or ist_hell(modus)


def ist_lq8(modus: str) -> bool:
    """LQ8 (HB9IPH): 15 s, eigenes QSO mit vier Aussendungen."""
    return lq8.ist_lq8(modus)


def ist_q65(modus: str) -> bool:
    return modus.upper().startswith("Q65")


def ist_jt(modus: str) -> bool:
    """JT65A–C und JT4A–G (60 s)."""
    return jt65.ist_jt(modus)


def ist_sstv(modus: str) -> bool:
    """SSTV (Bild als frequenzmodulierter Ton, ohne Zeitraster; Audio 0 Hz, absolute Tonfrequenz)."""
    return modus.upper() == "SSTV"


def ist_tune(modus: str) -> bool:
    """Tune-Träger (Abstimmen von Endstufe/Antennentuner)."""
    return modus.upper() == "TUNE"


def ist_cw(modus: str) -> bool:
    """CW-Bake (ohne Zeitraster, keine Dekodierung)."""
    return cw.ist_cw(modus)


def ist_js8(modus: str) -> bool:
    """JS8 (JS8Call); Bandeintrag „JS8“, beim Senden/Empfang „JS8-Normal“, „JS8-Fast“, „JS8-Turbo“, „JS8-Slow“."""
    return modus.upper() == "JS8" or modus.upper().startswith("JS8-")


def js8_submodus(modus: str) -> str:
    from hamtoolbox.modi.js8.modem import SUBMODI
    teil = modus.split("-", 1)[1] if "-" in modus else "Normal"
    return next((k for k in SUBMODI if k.upper() == teil.upper()), "Normal")


def _js8(modus: str):
    from hamtoolbox.modi.js8.modem import SUBMODI
    return SUBMODI[js8_submodus(modus)]


HOEREN = ("USB", "LSB", "AM", "FM")


def ist_hoeren(modus: str) -> bool:
    """Hörbetrieb USB, LSB, AM, FM (nur Empfang, HAM Operator Toolbox sendet hier nie)."""
    return modus.upper() in HOEREN


def ist_m17(modus: str) -> bool:
    """M17 (digitale Sprache über FM, 4FSK 4800 Bd)."""
    return m17.ist_m17(modus)


def ist_wspr(modus: str) -> bool:
    """WSPR (120 s, Bake)."""
    return wspr.ist_wspr(modus)


def ist_fst4(modus: str) -> bool:
    """FST4-<Periode> (QSO) und FST4W-<Periode> (Bake)."""
    return fst4.ist_fst4(modus)


def ist_bake(modus: str) -> bool:
    """Bakenbetriebsarten mit fester Nachricht und Sendeanteil (WSPR, FST4W)."""
    return ist_wspr(modus) or (ist_fst4(modus) and fst4.modus_aus_name(modus)[1])


def ist_msk(modus: str) -> bool:
    """MSK144 (15 s) und MSK144-30."""
    return msk144.ist_msk(modus)


def bekannt(modus: str) -> bool:
    if ist_lq8(modus):
        return True
    if modus in ftx.PERIODE_S or ist_msk(modus) or ist_js8(modus) or ist_wspr(modus) or ist_fst4(modus):
        return True
    if ist_jt(modus):
        try:
            jt65.modus_aus_name(modus)
            return True
        except ValueError:
            return False
    if ist_q65(modus):
        try:
            m = q65.modus_aus_name(modus)
            return m.periode in q65.NSPS and m.untermodus in q65.UNTERMODI
        except (ValueError, IndexError):
            return False
    return False


def gueltig(modus: str) -> bool:
    """Betriebsart, die HAM Operator Toolbox kennt (für Einträge der Bandtabelle)."""
    if bekannt(modus) or ist_jtty(modus) or ist_sstv(modus) or ist_kgstv(modus) or ist_packet(modus) \
            or ist_m17(modus) or ist_hoeren(modus) or ist_freedv(modus) or ist_freedata(modus) \
            or ist_ardop(modus) or ist_cw(modus) or ist_tune(modus):
        return True
    if ist_klartext(modus):
        try:
            bandbreite(modus)
            return True
        except (KeyError, ValueError, IndexError):
            return False
    return False


def periode(modus: str) -> float:
    if ist_lq8(modus):
        return lq8.PERIODE_S
    if ist_wspr(modus):
        return float(wspr.PERIODE_S)
    if ist_fst4(modus):
        return float(fst4.modus_aus_name(modus)[0])
    if ist_js8(modus):
        return float(_js8(modus).periode_s)
    if ist_msk(modus):
        return msk144.periode(modus)
    if ist_jt(modus):
        return jt65.PERIODE_S
    return float(q65.modus_aus_name(modus).periode) if ist_q65(modus) else ftx.PERIODE_S[modus]


def dauer(modus: str) -> float:
    if ist_lq8(modus):
        return lq8.DAUER_S
    if ist_wspr(modus):
        return wspr.DAUER_S
    if ist_fst4(modus):
        return fst4.dauer(fst4.modus_aus_name(modus)[0])
    if ist_js8(modus):
        return _js8(modus).dauer_s
    if ist_msk(modus):
        return msk144.dauer(modus)
    if ist_jt(modus):
        return jt65.modus_aus_name(modus).dauer
    return q65.modus_aus_name(modus).dauer if ist_q65(modus) else ftx.DAUER_S[modus]


def startversatz(modus: str) -> float:
    if ist_lq8(modus):
        return lq8.STARTVERSATZ_S
    if ist_jtty(modus) or ist_cw(modus) or ist_tune(modus) or ist_sstv(modus) or ist_klartext(modus) \
            or ist_kgstv(modus) or ist_packet(modus) or ist_m17(modus) or ist_hoeren(modus):
        return 0.0
    if ist_jt(modus):
        return jt65.STARTVERSATZ_S
    if ist_wspr(modus):
        return wspr.START_S
    if ist_fst4(modus):
        return fst4.startversatz(fst4.modus_aus_name(modus)[0])
    if ist_js8(modus):
        return _js8(modus).start_ms / 1000.0
    if ist_msk(modus):
        return msk144.STARTVERSATZ_S
    if modus == "FT2":
        return ftx.FT2_START_S
    return q65.modus_aus_name(modus).startversatz if ist_q65(modus) else 0.5


def tonabstand(modus: str) -> float:
    if ist_lq8(modus):
        return lq8.TONABSTAND_HZ
    if ist_wspr(modus):
        return wspr.TONABSTAND
    if ist_fst4(modus):
        return fst4.tonabstand(fst4.modus_aus_name(modus)[0])
    if ist_js8(modus):
        return _js8(modus).tonabstand_hz
    if ist_msk(modus):
        return msk144.TONABSTAND
    if ist_jt(modus):
        return jt65.modus_aus_name(modus).tonabstand
    return q65.modus_aus_name(modus).tonabstand if ist_q65(modus) else ftx.TONABSTAND_HZ[modus]


def bandbreite(modus: str) -> float:
    if ist_lq8(modus):
        return lq8.BANDBREITE_HZ
    if ist_cw(modus):
        return cw.BANDBREITE
    if ist_tune(modus):
        return 10.0
    if ist_kgstv(modus):
        return 1_400.0         # 1200 … 1800 Hz samt Modulationsseitenbändern
    if ist_packet(modus):
        from hamtoolbox.modi import packet
        return packet.BELEGT_KW[1] - packet.BELEGT_KW[0] if packet.ist_kw(modus) else packet.bandbreite(modus)
    if ist_m17(modus):
        return m17.BANDBREITE_HZ
    if ist_hoeren(modus):
        from hamtoolbox.dsp.hoeren import STANDARD_BREITE
        return float(STANDARD_BREITE[modus.upper()])
    if ist_freedv(modus):
        from hamtoolbox.modi import freedv
        von, bis = freedv.BELEGT[modus.upper()]
        return bis - von
    if ist_freedata(modus):
        return FREEDATA_BELEGT[1] - FREEDATA_BELEGT[0]
    if ist_ardop(modus):
        return ARDOP_BELEGT[1] - ARDOP_BELEGT[0]
    if ist_sstv(modus):
        return 2_400.0         # 1100 … 2300 Hz über der Dial-Frequenz (Audio 0 Hz)
    if ist_jtty(modus):
        from hamtoolbox.modi import jtty
        return jtty.BANDBREITE
    if ist_psk(modus):
        return psk.modus_aus_name(modus).bandbreite
    if ist_rtty(modus):
        return rtty.modus_aus_name(modus).bandbreite
    if ist_olivia(modus):
        return olivia.modus_aus_name(modus).bandbreite
    if ist_hell(modus):
        return hell.modus_aus_name(modus).bandbreite
    if ist_q65(modus):
        return q65.modus_aus_name(modus).bandbreite
    if ist_jt(modus):
        return jt65.modus_aus_name(modus).bandbreite
    if ist_msk(modus):
        return msk144.BANDBREITE
    if ist_js8(modus):
        return _js8(modus).bandbreite_hz
    if ist_wspr(modus):
        return wspr.BANDBREITE_HZ
    if ist_fst4(modus):
        return fst4.bandbreite(fst4.modus_aus_name(modus)[0])
    return 8 * ftx.TONABSTAND_HZ[modus] if modus == "FT8" else 4 * ftx.TONABSTAND_HZ[modus]


def art(modus: str) -> str:
    """Art der Aussendung für Bandplan und Genehmigung: "cw", "digital", "bild" oder "tv"."""
    if ist_m17(modus):
        return "fmdv"
    if ist_hoeren(modus):
        return "sprache"
    if ist_freedv(modus):
        return "sprache"
    if ist_cw(modus) or ist_tune(modus):
        return "cw"
    if ist_sstv(modus) or ist_kgstv(modus):
        return "bild"
    if modus.upper().startswith(("DATV", "DVB", "ATV")):
        return "tv"
    return "digital"


def feste_audio(modus: str) -> bool:
    """Signallage unabhängig von der TX-Audiofrequenz (Auftrag mit Audio 0 Hz)."""
    return ist_sstv(modus) or ist_kgstv(modus) or ist_packet(modus) or ist_freedv(modus) or ist_freedata(modus) \
        or ist_ardop(modus) or ist_m17(modus)


def belegt(modus: str) -> tuple[float, float]:
    """Belegter Bereich relativ zur Audiofrequenz der Aussendung (Hz). Meist Ton 0 … Bandbreite; PSK und
    RTTY werden auf ihre Mitte abgestimmt."""
    bb = bandbreite(modus)
    if ist_kgstv(modus):
        return 800.0, 2_200.0   # absolute Audiofrequenz (Auftrag mit Audio 0 Hz)
    if ist_sstv(modus):
        return 1_000.0, 2_400.0  # VIS 1100 Hz … Weiß 2300 Hz (Auftrag mit Audio 0 Hz)
    if ist_packet(modus):
        from hamtoolbox.modi import packet
        if packet.ist_kw(modus):
            return packet.BELEGT_KW   # 300 Bd SSB: Töne über Dial (Auftrag mit Audio 0 Hz)
        return -bb / 2, bb / 2   # FM um die Kanalmitte (Dial; Auftrag mit Audio 0 Hz)
    if ist_m17(modus):
        return -bb / 2, bb / 2   # FM um die Kanalmitte
    if ist_freedv(modus):
        from hamtoolbox.modi import freedv
        return freedv.BELEGT[modus.upper()]   # Modem-Audio um 1500 Hz über Dial (USB)
    if ist_freedata(modus):
        return FREEDATA_BELEGT
    if ist_ardop(modus):
        return ARDOP_BELEGT
    if ist_klartext(modus):
        return -bb / 2, bb / 2
    return 0.0, bb


def drift_raster(modus: str) -> float:
    """Schrittweite der Driftsuche (Hz/s). FT8/FT4: 1 Hz/s (gemessen: ±0,5 Hz/s Toleranz).
    Q65: Restdrift soll über die Aussendung höchstens einen halben Tonabstand ausmachen."""
    if ist_q65(modus) or ist_jt(modus) or ist_wspr(modus) or ist_fst4(modus):
        return max(0.005, min(1.0, tonabstand(modus) / dauer(modus)))
    return 1.0


def huellkurve12(text: str, modus: str) -> np.ndarray | None:
    """Amplitudenverlauf bei 12 kS/s für Betriebsarten mit veränderlicher Hüllkurve (CW), sonst None."""
    if ist_cw(modus):
        return cw.huellkurve(text, cw.modus_aus_name(modus), ftx.RATE)
    if ist_psk(modus):
        return psk.huellkurve(text, psk.modus_aus_name(modus))
    if ist_olivia(modus):
        return olivia.phase_und_huelle(text, olivia.modus_aus_name(modus))[1]
    if ist_hell(modus):
        return hell.huellkurve(text, hell.modus_aus_name(modus))
    return None


def phase_rate(text: str, modus: str) -> int:
    """Abtastrate der Phase aus `phase12` (12 kS/s; Packet 9600 Bd: 48 kS/s)."""
    if ist_packet(modus):
        from hamtoolbox.modi import packet
        return packet.phase_rate(text)
    return ftx.RATE


def phase12(text: str, modus: str) -> np.ndarray:
    """Phasenverlauf der Aussendung bei 12 kS/s mit Ton 0 bei 0 Hz (für den Sender)."""
    if ist_lq8(modus):
        return ftx.gfsk_phase(lq8.toene(text), "FT8", 0.0, ftx.RATE)     # gleiche 8-GFSK (BT 2,0) wie FT8
    if ist_cw(modus):
        return np.zeros(len(cw.huellkurve(text, cw.modus_aus_name(modus), ftx.RATE)))
    if ist_tune(modus):
        return np.zeros(int(cw.TUNE_S * ftx.RATE))
    if ist_psk(modus):
        return np.zeros(len(psk.huellkurve(text, psk.modus_aus_name(modus))))
    if ist_rtty(modus):
        return rtty.phase(text, rtty.modus_aus_name(modus))
    if ist_olivia(modus):
        return olivia.phase_und_huelle(text, olivia.modus_aus_name(modus))[0]
    if ist_hell(modus):
        return np.zeros(len(hell.huellkurve(text, hell.modus_aus_name(modus))))
    if ist_sstv(modus):
        from hamtoolbox.modi.sstv import sender as sstv_sender
        return sstv_sender.phase12(text)
    if ist_kgstv(modus):
        from hamtoolbox.modi import kgstv
        return kgstv.phase12(text)
    if ist_packet(modus):
        from hamtoolbox.modi import packet
        return packet.phase12(text)
    if ist_jtty(modus):
        from hamtoolbox.modi import jtty
        return jtty.phase12(text)
    if ist_msk(modus):
        return msk144.phase(msk144.toene(text), msk144.dauer(modus), 0.0, ftx.RATE)
    if ist_js8(modus):
        # Text „RAHMEN:BITS“ (12 Zeichen JS8-Alphabet, Übertragungsart 0–7); phasenstetige 8-FSK
        from hamtoolbox.modi.js8 import modem as js8modem
        rahmen, _, bits = text.rpartition(":")
        sm = js8_submodus(modus)
        t = js8modem.toene(rahmen, int(bits), sm)
        f = np.repeat(t.astype(float), js8modem.SUBMODI[sm].sps) * js8modem.SUBMODI[sm].tonabstand_hz
        return np.cumsum(2 * np.pi * f / ftx.RATE)
    if ist_jt(modus):
        m = jt65.modus_aus_name(modus)
        return jt65.phase(jt65.toene(text, m), m, 0.0, ftx.RATE)
    if ist_wspr(modus):
        return wspr.phase(text, 0.0, ftx.RATE)                         # Ton 0 bei 0 Hz (Audio kommt dazu)
    if ist_fst4(modus):
        periode, bake = fst4.modus_aus_name(modus)
        return fst4.phase(fst4.toene(text, bake)[0], periode, 1.5 * fst4.tonabstand(periode), ftx.RATE)
    if ist_q65(modus):
        return q65.phase(q65.toene(text), q65.modus_aus_name(modus), 0.0, ftx.RATE)
    return ftx.gfsk_phase(ftx.toene(text, modus), modus, 0.0, ftx.RATE)
