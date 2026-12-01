#!/usr/bin/env python3
"""HackRF mit Bandfilter-Haken auf einem schmalen Band: wie stark sind LO-Rest und Spiegel gegenüber dem Signal?

Der HackRF sendet eine FT8-Aussendung (Sendeprüfung wie in der App, ohne Labormodus); ein CAT-Transceiver (AGC aus)
hört in drei Abschnitten zu je 3 s: auf das Signal, auf den LO-Rest (Mitte des HackRF) und auf den Spiegel – jeweils so
abgestimmt, dass der Anteil bei 1500 Hz Audio liegt. Ausgegeben wird der Pegel je Abschnitt relativ zum Signal.
NUR ÜBER KABEL MIT DÄMPFUNG.

    python bandfilter_pegel.py --tx hackrf:… --rx cat:X6200 --cat "port=…,ton_ein=USB Audio Device" --dial 5357000
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np

from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.sender import Auftrag, Aussendung

import geraetewahl  # noqa: E402

AUDIO = 1_500.0


def pegel_db(z: np.ndarray, breite_hz: float) -> float:
    """Leistung im Bereich 1500 Hz ± breite/2 des analytischen Signals (48 kS/s) in dB."""
    n = len(z)
    s = np.abs(np.fft.fft(z * np.hanning(n))) ** 2
    f = np.fft.fftfreq(n, 1 / 48_000)
    m = np.abs(f - (AUDIO + 25)) < breite_hz / 2
    return 10 * np.log10(s[m].sum() + 1e-30)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--dial", type=float, default=5_357_000.0)
    ap.add_argument("--txvga", type=int, default=30)
    ap.add_argument("--lna", type=int, default=8)
    ap.add_argument("--vga", type=int, default=16)
    ap.add_argument("--aufnahme", default="", help="Abschnitte (analytisch, 48 kS/s) als .npz speichern")
    geraetewahl.optionen(ap)
    a = ap.parse_args()

    from hamtoolbox import geraete
    tx = geraete.erzeuge(a.tx, 0.0, {"txvga": a.txvga, "bandfilter": 1})
    rx, _ = geraetewahl.empfaenger(a)
    bloecke: list[tuple[float, np.ndarray]] = []
    rx.starte_empfang(a.dial, 48_000, lambda b: bloecke.append((time.time(), b.samples)))
    periode = ba.periode("FT8")
    slot = (int(time.time() // periode) + 1) * periode
    if slot + ba.startversatz("FT8") - time.time() < 3.0:
        slot += periode
    auftrag = Auftrag("CQ DO6SJR JO31", "FT8", a.dial, AUDIO, slot, 0.9)
    fertig = threading.Event()
    s = Aussendung(tx, "hackrf", auftrag, beim_ende=lambda _s: fertig.set())
    von, bis = s.belegt_hz
    lo = s.mitte_hz
    spiegel = 2 * lo - (von + bis) / 2
    print(f"Signal {auftrag.signal_hz / 1e6:.6f} MHz, LO {lo / 1e6:.6f} MHz, Spiegel {spiegel / 1e6:.6f} MHz", flush=True)
    s.starte()
    t_sig = slot + ba.startversatz("FT8")
    plan = [("Signal", a.dial, 0.5), ("LO-Rest", lo - AUDIO, 4.2), ("Spiegel", spiegel - AUDIO - 25, 7.9)]
    abschnitte = []
    try:
        for name, dial, ab in plan:
            while time.time() < t_sig + ab - 0.6:
                time.sleep(0.02)
            rx.setze_frequenz(dial)
            while time.time() < t_sig + ab + 3.0:
                time.sleep(0.05)
            abschnitte.append((name, dial, t_sig + ab, t_sig + ab + 3.0))
        fertig.wait(20)
        time.sleep(0.5)
    finally:
        s.abbrechen()
        rx.setze_frequenz(a.dial)
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    rausch = []
    ergebnis = {}
    for name, dial, t0, t1 in abschnitte:
        z = np.concatenate([x for t, x in bloecke if t0 <= t <= t1])
        breite = 60.0 if name == "LO-Rest" else 250.0      # LO: Träger, Signal/Spiegel: 8 FT8-Töne über 50 Hz
        ergebnis[name] = pegel_db(z, breite)
        ruhe = np.concatenate([x for t, x in bloecke if t < t_sig - 1.5]) if name == "Signal" else None
        if ruhe is not None and len(ruhe):
            rausch.append(pegel_db(ruhe, 250.0))
        print(f"{name:8s} Dial {dial / 1e6:.6f} MHz: {ergebnis[name]:6.1f} dB", flush=True)
    if a.aufnahme:
        np.savez(a.aufnahme, **{name: np.concatenate([x for t, x in bloecke if t0 <= t <= t1])
                                for name, _d, t0, t1 in abschnitte})
    bezug = ergebnis["Signal"]
    print(f"\nLO-Rest {ergebnis['LO-Rest'] - bezug:+.1f} dB, Spiegel {ergebnis['Spiegel'] - bezug:+.1f} dB relativ zum Signal"
          + (f"; Rauschen ohne Aussendung {rausch[0] - bezug:+.1f} dB" if rausch else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
