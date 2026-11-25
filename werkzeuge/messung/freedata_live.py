#!/usr/bin/env python3
"""FreeDATA live mit zwei HackRF über Kabel: ein HackRF sendet Rahmen aller FreeDATA-Modi über den Sendepfad der
App (Modulator → BurstQuelle, USB), der andere empfängt über den Empfangspfad der App (Kanal → USB-Demodulator →
funk.Empfaenger → Station). Geprüft wird, dass jeder Rahmen fehlerfrei ankommt und von der Station richtig
gedeutet wird (CQ, Bake, Ping, ARQ-Öffnung, Bestätigung, Datenrahmen in allen vier Geschwindigkeitsstufen).

Ein vollständiger ARQ-Dialog braucht auf beiden Seiten Senden und Empfangen; der ARQ-Ablauf ist im Audiokanal-
Prüfstand (tests/test_freedata.py) geprüft.

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA 0, Verstärker aus.

    python freedata_live.py --tx hackrf:… --rx hackrf:… [--dial 3602500] [--protokoll datei.md]
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal, UsbDemodulator
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import sender as sendemodul
from hamtoolbox.modi.freedata import funk, modem, rahmen, station
from hamtoolbox.modi.freedata.c2modi import FREEDV_MODE as M


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--dial", type=float, default=3_602_500.0)
    ap.add_argument("--protokoll", default="")
    a = ap.parse_args()

    ok, grund = modem.verfuegbar()
    if not ok:
        print(grund)
        return 2
    dial = a.dial
    sender_fab = rahmen.Fabrik("DL1ABC", "JN58td")
    daten = bytes((i * 31 + 7) % 256 for i in range(3000))
    plan = [("CQ", M.signalling, sender_fab.cq()),
            ("Bake", M.signalling, sender_fab.beacon(True)),
            ("Ping an DO6SJR", M.signalling, sender_fab.ping("DO6SJR")),
            ("ARQ öffnen an DO6SJR", M.signalling, sender_fab.arq_open("DO6SJR", 77, 2438)),
            ("Burst-Bestätigung (DATAC14)", M.signalling_ack, sender_fab.arq_burst_ack(77, 2))]
    for stufe, d in station.SPEED_LEVEL.items():
        m = d["mode"]
        n = rahmen.nutzlast_burst(m)
        plan.append((f"Daten Stufe {stufe} ({m.name}, {n} B)", m, sender_fab.arq_burst(m, 77, 0, daten[:n], stufe)))

    # Empfangsseite wie in der App
    erhalten: list[tuple[float, modem.Empfangen]] = []
    emp = funk.Empfaenger(lambda e: erhalten.append((time.time(), e)), station.GRUNDMODI + [
        M.data_ofdm_500, M.datac1, M.data_ofdm_2438])
    rate, abstand = ABSTIMMUNG["hackrf"]
    kanal = Kanal(dial)
    usb = UsbDemodulator()
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            for _t, y in kanal.abholen_mit_zeit():
                emp.zufuehren(usb(y))
            time.sleep(0.05)

    rx = geraete.erzeuge(a.rx, 0.0, {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, 0.0, {"txvga": a.txvga})
    rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
    threading.Thread(target=foerdern, daemon=True).start()
    time.sleep(1.5)
    mod = modem.Modulator()
    zeilen, gut = [], 0
    try:
        for name, mode, r in plan:
            audio = mod.burst(mode, [r])
            u, o = funk.belegt(mode)
            von, bis = dial + u, dial + o
            trate = sendemodul.RATE_SENDEN.get("hackrf", 2_000_000.0)
            durchlass = sendemodul.DURCHLASS_HZ.get("hackrf", 1_750_000.0)
            mitte = sicherheit.sendemitte(von, bis, dial + 1_500.0 - sendemodul.ABLAGE_HZ.get("hackrf", -100_000.0),
                                          durchlass, kabeltest=True)
            q = funk.BurstQuelle(audio, trate, dial - mitte)
            vorher = len(erhalten)
            print(f"TX {name}: {q.dauer_s:.2f} s, {von / 1e6:.6f} … {bis / 1e6:.6f} MHz", flush=True)
            tx.starte_senden(mitte, trate, q, beim_ende=q.fertig.set, belegt_hz=(von, bis), kabeltest=True)
            q.fertig.wait(q.dauer_s + 5)
            time.sleep(0.3)
            tx.stoppe_senden()
            time.sleep(1.5)
            neu = [e for _t, e in erhalten[vorher:]]
            treffer = [e for e in neu if e.mode == mode and e.daten[:len(r)] == r]
            deutung = rahmen.zerlegen(treffer[0].daten, mode) if treffer else None
            ok = bool(treffer and deutung)
            gut += ok
            text = deutung["frame_type"] if deutung else "–"
            print(f"  RX {'✓' if ok else '✗'} {text}" + (f", S/N {treffer[0].snr:+d} dB" if treffer else ""), flush=True)
            zeilen.append(f"| {name} | {mode.name} | {q.dauer_s:.2f} | {'✓' if ok else '✗'} | {text} | "
                          f"{treffer[0].snr if treffer else ''} |")
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    print(f"Ergebnis: {gut} von {len(plan)} Rahmen fehlerfrei empfangen und gedeutet")
    if a.protokoll:
        with open(a.protokoll, "a", encoding="utf-8") as fh:
            fh.write("\n| Rahmen | Modus | Dauer s | Ergebnis | gedeutet als | S/N dB |\n|---|---|---|---|---|---|\n"
                     + "\n".join(zeilen) + f"\n\n{gut} von {len(plan)} fehlerfrei.\n")
    return 0 if gut == len(plan) else 1


if __name__ == "__main__":
    sys.exit(main())
