#!/usr/bin/env python3
"""Live-Test SSTV mit zwei HackRF One (über Kabel): Bild senden (App-Kette), empfangen (Kanal → USB →
SstvDekoder wie in der App), Bildfehler gegen das gesendete Bild.

NUR ÜBER KABEL MIT DÄMPFUNG.   python sstv_live.py --tx … --rx … --dial 2320500000 Robot36 "Martin M1"
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np
from PIL import Image

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal, UsbDemodulator
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi.sender import VORLAUF_S, Auftrag, Aussendung
from hamtoolbox.modi.sstv import dekoder, modi, sender


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("modi", nargs="+")
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--dial", type=float, default=2_320_500_000)
    ap.add_argument("--kabeltest", action="store_true")
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--ablage", default="", help="empfangene Bilder hier speichern (Ordner)")
    ap.add_argument("--txvga", type=int, default=0)
    a = ap.parse_args()
    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    rate, abstand = ABSTIMMUNG["hackrf"]
    kanal, usb = Kanal(a.dial), UsbDemodulator()
    dek = dekoder.SstvDekoder(12_000)
    fertig: list = []
    dek.bei_fertig = fertig.append
    stop = threading.Event()

    mitschnitt: list[np.ndarray] = []

    def foerdern():
        while not stop.is_set():
            for _, y in kanal.abholen_mit_zeit():
                x = usb(y)
                if a.ablage:
                    mitschnitt.append(x)
                dek.verarbeiten(x)
            time.sleep(0.1)

    rx.oeffnen()
    rx.starte_empfang(sicherheit.empfangsmitte(a.dial, abstand), rate, kanal.verarbeite)
    threading.Thread(target=foerdern, daemon=True).start()
    ok = 0
    vorlage = Image.radial_gradient("L").convert("RGB").resize((640, 496))
    try:
        for name in a.modi:
            m = modi.NACH_NAME[name]
            bild = sender.bild_vorbereiten(vorlage, m, "DO6SJR", f"HAM Operator Toolbox {name}")
            auf = Auftrag(sender.vorbereiten(bild, name), "SSTV", a.dial, 0.0, time.time() + VORLAUF_S + 0.2)
            ende = threading.Event()
            s = Aussendung(tx, "hackrf", auf, beim_ende=lambda _s: ende.set(), kabeltest=a.kabeltest)
            print(f"SSTV {name}: TX {sender.dauer_s(name):.0f} s, Dial {a.dial / 1e6:.4f} MHz, "
                  f"Mitte {s.mitte_hz / 1e6:.6f} MHz", flush=True)
            fertig.clear()
            s.starte()
            ende.wait(sender.dauer_s(name) + 20)
            t = time.time() + 5
            while not fertig and time.time() < t:
                time.sleep(0.2)
            if not fertig:
                dek.abbrechen()
            if fertig:
                b = fertig[0]
                ist = np.asarray(b.als_rgb(), float)
                soll = np.asarray(bild.resize((m.breite, m.hoehe)), float)
                fehler = float(np.mean(np.abs(ist - soll)))
                gut = b.modus.name == name and b.vollstaendig and fehler < 25
                ok += gut
                print(f"  RX {b.modus.name}, {b.zeilen}/{m.hoehe} Zeilen, mittlere Abweichung {fehler:.1f}/255 → "
                      f"{'✓' if gut else '✗'}", flush=True)
                if a.ablage:
                    b.als_rgb().save(f"{a.ablage}/sstv_{name.replace(' ', '')}.png")
            else:
                print("  RX: kein Bild erkannt ✗", flush=True)
            time.sleep(2)
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    if a.ablage and mitschnitt:
        np.save(f"{a.ablage}/sstv_audio.npy", np.concatenate(mitschnitt).astype(np.float32))
    print(f"Ergebnis: {ok} von {len(a.modi)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
