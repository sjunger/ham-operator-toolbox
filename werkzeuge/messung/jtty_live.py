#!/usr/bin/env python3
"""JTTY-Live-Test mit zwei HackRF One: ein HackRF sendet, der andere empfängt (Kette wie in der App).

NUR ÜBER KABEL MIT DÄMPFUNG. Sender: TX-VGA 0, Verstärker aus. Nachrichten tragen das Rufzeichen.

    python jtty_live.py --tx hackrf:…2e517453 --rx hackrf:…2f566163 --dial 2320090000 \
        "CQ DO6SJR CQ" "DO6SJR 599 JO31 TU"
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal, UsbDemodulator
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import jtty
from hamtoolbox.modi.sender import Auftrag, Aussendung


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nachrichten", nargs="+")
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--dial", type=float, default=2_320_090_000)
    ap.add_argument("--audio", type=float, default=1500.0)
    ap.add_argument("--pegel", type=float, default=0.9)
    ap.add_argument("--pause", type=float, default=4.0)
    ap.add_argument("--kabeltest", action="store_true", help="Senden auf allen Amateurbändern (nur über Kabel!)")
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    a = ap.parse_args()

    meldungen: dict[int, jtty.JttyMeldung] = {}

    def melden(m: jtty.JttyMeldung) -> None:
        alt = meldungen.get(m.kennung)
        if alt is None or alt.text != m.text or alt.fertig != m.fertig:
            print(f"  RX {time.strftime('%H:%M:%S', time.gmtime())}  id {m.kennung}  {m.freq_hz:7.1f} Hz  "
                  f"{m.text!r}{'  ✓' if m.fertig else ''}", flush=True)
        meldungen[m.kennung] = m

    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    rate, abstand = ABSTIMMUNG["hackrf"]
    kanal = Kanal(a.dial)
    usb = UsbDemodulator()
    empf = jtty.JttyEmpfaenger(melden, f0=a.audio, ftol=50)
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            for t, y in kanal.abholen_mit_zeit():
                empf.zufuehren(usb(y), t)
            time.sleep(0.1)

    rx.oeffnen()
    rx.starte_empfang(sicherheit.empfangsmitte(a.dial, abstand), rate, kanal.verarbeite)
    f = threading.Thread(target=foerdern, daemon=True)
    f.start()
    time.sleep(2)
    try:
        for text in a.nachrichten:
            toene, norm = jtty.kodieren(text)
            print(f"TX {time.strftime('%H:%M:%S', time.gmtime())}  {norm!r}  {len(toene) // 59} Rahmen, "
                  f"{len(toene) * jtty.NSPS / jtty.RATE:.1f} s  @ {(a.dial + a.audio) / 1e6:.6f} MHz", flush=True)
            fertig = threading.Event()
            s = Aussendung(tx, "hackrf", Auftrag(text, "JTTY", a.dial, a.audio, time.time() + 1.3, a.pegel),
                           beim_ende=lambda _s: fertig.set(), kabeltest=a.kabeltest)
            s.starte()
            fertig.wait(60)
            if s.fehler:
                print("  Fehler:", s.fehler)
            time.sleep(a.pause)
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        empf.beenden()
        rx.schliessen()
        tx.schliessen()
    fertige = [m for m in meldungen.values() if m.fertig]
    print(f"Ergebnis: {len(fertige)} von {len(a.nachrichten)} Nachrichten vollständig")
    for m in fertige:
        print(f"  {m.text!r}  {m.freq_hz:.1f} Hz")
    return 0


if __name__ == "__main__":
    sys.exit(main())
