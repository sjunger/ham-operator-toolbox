#!/usr/bin/env python3
"""M17 live mit zwei HackRF: ein HackRF sendet (M17Quelle wie in der App, Sprache aus einem Testsignal), der andere
empfängt (Breitkanal 48 kS/s → M17Empfaenger wie in der App). Gemessen: Rufzeichen, Rahmen, bitgenaue Nutzdaten.

NUR ÜBER KABEL MIT DÄMPFUNG (Kabeltest-Freigabe). Verstärker aus.

    python m17_live.py --tx hackrf:… --rx hackrf:… [--dial 145375000] [--sekunden 5]
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import m17
from hamtoolbox.modi import sender as sendemodul


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=40)
    ap.add_argument("--lna", type=int, default=24)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--dial", type=float, default=145_375_000.0)
    ap.add_argument("--sekunden", type=float, default=5.0)
    ap.add_argument("--aufnahme", default="", help="Kanal (48 kS/s komplex) als .npy speichern")
    a = ap.parse_args()
    t = np.arange(int(8000 * a.sekunden)) / 8000
    sprache = (0.3 * np.sin(2 * np.pi * 300 * t) * (1 + np.sin(2 * np.pi * 3 * t)) * 16000).astype(np.int16)
    soll = m17.sprache_in_rahmen(sprache)
    rate_rx, abstand = ABSTIMMUNG["hackrf"]
    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    kanal = Kanal(a.dial, 48_000, 12_000)
    staende = []
    emp = m17.M17Empfaenger(lambda s: staende.append((time.time(), s.quelle, s.ziel, s.rahmen, round(s.fehler, 2),
                                                      s.ende)))
    stop = threading.Event()
    aufnahme: list = []

    def foerdern():
        while not stop.is_set():
            for _t, y in kanal.abholen_mit_zeit():
                if a.aufnahme:
                    aufnahme.append(y)
                emp.zufuehren(y)
            time.sleep(0.05)
    rx.starte_empfang(sicherheit.empfangsmitte(a.dial, abstand), rate_rx, kanal.verarbeite)
    threading.Thread(target=foerdern, daemon=True).start()
    time.sleep(1.5)
    bw = m17.BANDBREITE_HZ
    von, bis = a.dial - bw / 2, a.dial + bw / 2
    rate = sendemodul.RATE_SENDEN["hackrf"]
    mitte = sicherheit.sendemitte(von, bis, a.dial - sendemodul.ABLAGE_HZ["hackrf"], sendemodul.DURCHLASS_HZ["hackrf"],
                                  kabeltest=True)
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    q = m17.M17Quelle("DO6SJR", "@ALL", rate, a.dial - mitte, datei_sprache=sprache)
    t0 = time.time()
    try:
        tx.starte_senden(mitte, rate, q, beim_ende=q.fertig.set, belegt_hz=(von, bis), kabeltest=True)
        q.fertig.wait(a.sekunden + 10)
        time.sleep(0.5)
    finally:
        tx.stoppe_senden()
        tx.schliessen()
        time.sleep(1.0)
        stop.set()
        rx.stoppe_empfang()
        rx.schliessen()
    dauer = time.time() - t0
    empfangen = list(emp.nutzdaten)
    if a.aufnahme and aufnahme:
        np.save(a.aufnahme, np.concatenate(aufnahme))
    ok = sum(1 for x, y in zip(empfangen, soll) if x == y)
    lsf = next((s for s in staende if s[1]), None)
    ende = any(s[5] for s in staende)
    print(f"Gesendet {q.rahmen} Rahmen ({len(soll)} mit Sprache) in {dauer:.1f} s, {a.dial / 1e6:.4f} MHz, TX-VGA {a.txvga}")
    print(f"Empfangen: Rufzeichen {lsf[1] + ' → ' + lsf[2] if lsf else '–'}, Rahmen {len(empfangen)}, "
          f"bitgenau {ok} von {len(soll)}, Ende-Kennung {'✓' if ende else '✗'}, "
          f"Fehlermaß höchstens {max((s[4] for s in staende), default=0):.2f}")
    gut = lsf is not None and ok == len(soll) and ende
    print("Ergebnis:", "✓" if gut else "✗")
    return 0 if gut else 1


if __name__ == "__main__":
    sys.exit(main())
