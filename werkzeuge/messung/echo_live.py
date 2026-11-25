#!/usr/bin/env python3
"""EME-Echotest live über Kabel im Prüfbetrieb (Laufzeit 0): HackRF A sendet den Ton über den Sendepfad der App
(BurstQuelle, USB), HackRF B empfängt über den Empfangsweg der App (Empfang → Kanal); Zyklen, Fenster und
Auswertung mit `hamtoolbox.modi.echo.Ablauf` – derselbe Ablauf wie im Reiter EME → Echo.

NUR ÜBER KABEL MIT DÄMPFUNG. TX-VGA 0, Verstärker aus.

    python echo_live.py --tx hackrf:… --rx hackrf:… [--dial 144116000] [--zyklen 5] [--protokoll datei.md]
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

from hamtoolbox.dienste import konfiguration
from hamtoolbox.empfang import Empfang
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import echo
from hamtoolbox.modi import sender as sendemodul
from hamtoolbox import geraete
from hamtoolbox.modi.freedata import funk


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--dial", type=float, default=144_116_000.0)
    ap.add_argument("--ton", type=float, default=1500.0)
    ap.add_argument("--zyklen", type=int, default=5)
    ap.add_argument("--protokoll", default="")
    a = ap.parse_args()
    e = konfiguration.lade()
    g = e.geraet(a.rx) or konfiguration.Geraet(a.rx)
    empfang = Empfang()
    empfang.starte(konfiguration.Geraet(a.rx, "empfang", g.name, g.ppm, dict(g.verstaerkung)), a.dial)
    gt = e.geraet(a.tx) or konfiguration.Geraet(a.tx)
    tx = geraete.erzeuge(a.tx, gt.ppm, {"txvga": 0})
    sammler = [None]
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            for t, y in empfang.kanal.abholen_mit_zeit():
                if sammler[0] is not None:
                    sammler[0].fuettern(t, y)
            time.sleep(0.02)

    def senden(audio8k, dauer):
        von, bis = a.dial + a.ton - 50, a.dial + a.ton + 50
        rate = sendemodul.RATE_SENDEN.get("hackrf", 2_000_000.0)
        durchlass = sendemodul.DURCHLASS_HZ.get("hackrf", 1_750_000.0)
        mitte = sicherheit.sendemitte(von, bis, a.dial + a.ton - sendemodul.ABLAGE_HZ.get("hackrf", -100_000.0),
                                      durchlass, kabeltest=True)
        q = funk.BurstQuelle(audio8k, rate, a.dial - mitte)
        try:
            tx.starte_senden(mitte, rate, q, beim_ende=q.fertig.set, belegt_hz=(von, bis), kabeltest=True)
            q.fertig.wait(dauer + 3)
        finally:
            tx.stoppe_senden()

    zeilen = []

    def melden(art, d):
        if art == "ergebnis":
            ei, m = d["einzel"], d["mittel"]
            zeilen.append(f"| {ei.zyklus} | {ei.snr_2500_db:+.1f} | {m.snr_2500_db:+.1f} | {ei.df_hz:+.2f} | "
                          f"{ei.breite_hz:.2f} | {'✓' if ei.erkannt else '✗'} |")
            print(f"Zyklus {ei.zyklus}: S/N {ei.snr_2500_db:+.1f} dB (gemittelt {m.snr_2500_db:+.1f}), Ablage "
                  f"{ei.df_hz:+.2f} Hz, Breite {ei.breite_hz:.2f} Hz, erkannt {ei.erkannt}", flush=True)
        else:
            print(f"{art}: {d}", flush=True)

    ablauf = echo.Ablauf(senden, lambda s: sammler.__setitem__(0, s), lambda t: (0.0, 0.0, 0.0), melden, a.ton,
                         kabel=True)
    threading.Thread(target=foerdern, daemon=True).start()
    time.sleep(1.5)
    halt = threading.Event()
    try:
        for _ in range(a.zyklen):
            if not ablauf.zyklus(halt):
                break
    finally:
        stop.set()
        tx.stoppe_senden()
        tx.schliessen()
        empfang.stoppe()
    n = len(zeilen)
    ok = sum("✓" in z for z in zeilen)
    print(f"Ergebnis: {ok} von {a.zyklen} Zyklen erkannt, {n} ausgewertet")
    if a.protokoll:
        with open(a.protokoll, "a", encoding="utf-8") as fh:
            fh.write("\n| Zyklus | S/N dB (2500 Hz) | gemittelt | Ablage Hz | Breite Hz | erkannt |\n"
                     "|---|---|---|---|---|---|\n" + "\n".join(zeilen) + f"\n\n{ok} von {a.zyklen} erkannt.\n")
    return 0 if ok == a.zyklen else 1


if __name__ == "__main__":
    sys.exit(main())
