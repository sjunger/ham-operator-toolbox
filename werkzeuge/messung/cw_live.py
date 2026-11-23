#!/usr/bin/env python3
"""Live-Test CW-Bake und Tune mit zwei HackRF One (über Kabel).

Bake: Kennung in Morse + Träger; geprüft wird die Tastung am Empfänger (Flanken gegen die Sollhüllkurve)
und der Pegel/S/N während des Trägers (`cw.pegel_db`, wie die Pegelanzeige der App).
Tune: Träger 500 Hz unter der Dial-Frequenz; geprüft wird seine Frequenz.

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA 0, Verstärker aus.

    python cw_live.py --tx … --rx … --kabeltest 144.050 1296.050 2320.050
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
from hamtoolbox.modi import cw
from hamtoolbox.modi.sender import VORLAUF_S, Auftrag, Aussendung


def aufnehmen(tx, rx, kanal, auftrag, kabeltest) -> tuple[Aussendung, np.ndarray]:
    kanal.abholen_mit_zeit()
    fertig = threading.Event()
    s = Aussendung(tx, "hackrf", auftrag, beim_ende=lambda _s: fertig.set(), kabeltest=kabeltest)
    s.starte()
    teile = []
    ende = time.time() + 120
    while not fertig.is_set() and time.time() < ende:
        teile += [y for _, y in kanal.abholen_mit_zeit()]
        time.sleep(0.1)
    time.sleep(0.5)
    teile += [y for _, y in kanal.abholen_mit_zeit()]
    return s, (np.concatenate(teile) if teile else np.zeros(0, np.complex64))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dial_mhz", nargs="+", type=float)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--kabeltest", action="store_true")
    ap.add_argument("--text", default="VVV DE DO6SJR JO31JF")
    ap.add_argument("--modus", default="CW-20-3")
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    a = ap.parse_args()

    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": 0})
    rate, abstand = ABSTIMMUNG["hackrf"]
    rx.oeffnen()
    ok = 0
    try:
        for mhz in a.dial_mhz:
            dial = mhz * 1e6
            kanal = Kanal(dial)
            rx.stoppe_empfang()
            rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
            time.sleep(1.0)
            # Bake
            auf = Auftrag(a.text, a.modus, dial, 800.0, time.time() + VORLAUF_S + 0.2)
            s, z = aufnehmen(tx, rx, kanal, auf, a.kabeltest)
            print(f"{mhz:.4f} MHz Bake: Signal {auf.signal_hz / 1e6:.6f} MHz, Mitte {s.mitte_hz / 1e6:.6f} MHz, "
                  f"{len(z) / 12_000:.1f} s aufgenommen", flush=True)
            t = np.arange(len(z)) / 12_000
            bb = z * np.exp(-2j * np.pi * 800.0 * t)
            # Hüllkurve: Tiefpass 100 Hz
            k = np.ones(60) / 60
            h = np.abs(np.convolve(bb, k, mode="same"))
            schwelle = 0.5 * np.percentile(h, 99)
            an = (h > schwelle).astype(int)
            soll = (cw.huellkurve(a.text, cw.modus_aus_name(a.modus), 12_000) > 0.5).astype(int)
            ist_f, soll_f = np.flatnonzero(np.diff(an)), np.flatnonzero(np.diff(soll))
            if len(ist_f) >= len(soll_f) + 1:
                ist_f = ist_f[:len(soll_f) + 1]
                fehler = np.max(np.abs(np.diff(ist_f)[1:len(soll_f)] - np.diff(soll_f)[1:])) / 12_000
            else:
                fehler = float("inf")
            traeger = z[ist_f[-2] + 1200: ist_f[-1] - 1200] if len(ist_f) >= 2 else z[-6000:]
            pegel, snr = cw.pegel_db(traeger[-6000:], 800.0)
            gut_b = fehler < 0.005
            print(f"  Tastung: {len(soll_f)} Flanken soll, größte Abweichung {fehler * 1000:.1f} ms → "
                  f"{'✓' if gut_b else '✗'};  Träger: Pegel {pegel:.1f} dB, S/N {snr:+.1f} dB", flush=True)
            # Tune
            auf = Auftrag("TUNE", "TUNE", dial, -cw.TUNE_UNTER_HZ, time.time() + VORLAUF_S + 0.2)
            s, z = aufnehmen(tx, rx, kanal, auf, a.kabeltest)
            # Tune liegt unterhalb der Dial-Frequenz: im komplexen Basisband bei −500 Hz
            m = np.abs(z) > 0.5 * np.percentile(np.abs(z), 99)
            zz = z[m]
            f = np.angle(np.sum(zz[1:] * np.conj(zz[:-1]))) * 12_000 / (2 * np.pi) if len(zz) > 100 else float("nan")
            gut_t = abs(f + cw.TUNE_UNTER_HZ) < 60
            print(f"  Tune: Träger {f:+.1f} Hz relativ zur Dial-Frequenz (soll −500), {m.sum() / 12_000:.1f} s → "
                  f"{'✓' if gut_t else '✗'}", flush=True)
            ok += gut_b and gut_t
    finally:
        tx.stoppe_senden()
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    print(f"Ergebnis: {ok} von {len(a.dial_mhz)} Frequenzen bestanden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
