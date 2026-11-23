#!/usr/bin/env python3
"""Live-Test für Betriebsarten mit Zeitraster (FT8, FT4, Q65, JT65, JT4) mit zwei HackRF One.

Ein HackRF sendet über die App-Kette (`Aussendung`, Mitte bandgerecht), der andere empfängt über
Kanal → SlotSammler → Dekodierer wie in der App. Je Modus eine Aussendung im nächsten erreichbaren Slot.

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA 0, Verstärker aus.

    python slot_live.py --tx hackrf:… --rx hackrf:… --dial 2320065000 JT4F JT65C
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.modi import ablauf
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.sender import Auftrag, Aussendung


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modi", nargs="+")
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--dial", type=float, default=2_320_065_000)
    ap.add_argument("--audio", type=float, default=1500.0)
    ap.add_argument("--text", default="CQ DO6SJR JO31")
    a = ap.parse_args()

    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": 16, "vga": 20})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": 0})
    rate, abstand = ABSTIMMUNG["hackrf"]
    kanal = Kanal(a.dial)
    ergebnisse: list[ablauf.SlotErgebnis] = []
    neu = threading.Event()
    dek = ablauf.Dekodierer(lambda e: (ergebnisse.append(e), neu.set()), eigen="DO6SJR")
    dek.f_rx = a.audio
    sammler: list[ablauf.SlotSammler | None] = [None]
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            for t, y in kanal.abholen_mit_zeit():
                s = sammler[0]
                if s:
                    s.fuettern(t, y)
            time.sleep(0.1)

    rx.oeffnen()
    rx.starte_empfang(a.dial + abstand, rate, kanal.verarbeite)
    threading.Thread(target=foerdern, daemon=True).start()
    erfolg = 0
    try:
        for modus in a.modi:
            sammler[0] = ablauf.SlotSammler(modus, dek.slot_fertig)
            periode = ba.periode(modus)
            slot = (int(time.time() // periode) + 1) * periode
            if slot + ba.startversatz(modus) - time.time() < 1.5:
                slot += periode
            auf = Auftrag(a.text, modus, a.dial, a.audio, slot, 0.9)
            fertig = threading.Event()
            s = Aussendung(tx, "hackrf", auf, beim_ende=lambda _s: fertig.set())
            print(f"{modus}: TX {time.strftime('%H:%M:%S', time.gmtime(slot + ba.startversatz(modus)))} UTC, "
                  f"{ba.dauer(modus):.1f} s, Signal {auf.signal_hz / 1e6:.6f} MHz, Mitte {s.mitte_hz / 1e6:.6f} MHz",
                  flush=True)
            s.starte()
            fertig.wait(periode + 10)
            if s.fehler:
                print("  Fehler:", s.fehler)
            # auf das Ergebnis dieses Slots warten
            ende = time.time() + periode
            while time.time() < ende:
                neu.wait(1)
                neu.clear()
                treffer = [e for e in ergebnisse if e.modus == modus and abs(e.beginn - slot) < 1]
                if treffer:
                    for d in treffer[0].dekodierungen:
                        print(f"  RX {d.snr_db:+4d} dB  DT {d.dt:+.2f}  {d.freq_hz:7.1f} Hz  {d.text}")
                    if any(d.text == a.text for d in treffer[0].dekodierungen):
                        erfolg += 1
                    else:
                        print("  keine passende Dekodierung")
                    break
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    print(f"Ergebnis: {erfolg} von {len(a.modi)} dekodiert")
    return 0


if __name__ == "__main__":
    sys.exit(main())
