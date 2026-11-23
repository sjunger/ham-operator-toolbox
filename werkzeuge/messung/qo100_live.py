#!/usr/bin/env python3
"""QO-100 im Labor nachbilden: Bakennachführung und FT8-Empfang mit künstlicher LNB-Ablage, zwei HackRF.

Der Satellit wird auf 13 cm abgebildet (im Rahmen der Genehmigung): Ein „LNB“ mit 8089,5 MHz Oszillator
setzt den Downlink 10489,xxx MHz auf 2400,xxx MHz um – also genau auf die Uplink-Frequenz. Der Sender
gibt gleichzeitig die mittlere Bake (BPSK 400 Bit/s, 10489,750 → 2400,250 MHz) und eine FT8-Aussendung
(Dial 10489,540 → 2400,040 MHz, Audio 1500 Hz) ab, beide um die eingestellte LNB-Ablage verschoben.
Der Empfänger arbeitet wie die App: Kanal → SlotSammler → Dekodierer, dazu die Bakennachführung, die
den Kanal weich um die gemessene Ablage nachführt. Erwartet: FT8 bei 1500 Hz trotz Ablage.

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA wie angegeben, Verstärker aus.

    python qo100_live.py --tx … --rx … --lnb-ablage 7000
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.dsp.bake import BakenNachfuehrung
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import ablauf, ftx

RATE = 2_000_000.0
LO = 8_089_500_000.0
DIAL_DL = 10_489_540_000.0
BAKE_DL = 10_489_750_000.0
TX_MITTE = 2_400_500_000.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--lnb-ablage", type=float, default=7_000.0, help="künstliche LNB-Ablage in Hz")
    ap.add_argument("--text", default="CQ DO6SJR JO31")
    a = ap.parse_args()

    dial_zf = DIAL_DL - LO                     # 2400,040 MHz
    bake_zf = BAKE_DL - LO                     # 2400,250 MHz
    e = a.lnb_ablage
    f_ft8 = dial_zf + 1500.0 + e - TX_MITTE   # Basisband des Senders
    f_bake = bake_zf + e - TX_MITTE
    sicherheit.pruefe(TX_MITTE, dial_zf + e - 50, bake_zf + e + 1_000, durchlass_hz=1_750_000)

    # FT8-Phase bei 12 kS/s, Sendebeginn im nächsten Slot + 0,5 s (nach dem Einrasten der Bake)
    ph12 = ftx.gfsk_phase(ftx.toene(a.text, "FT8"), "FT8", 0.0, ftx.RATE)
    t12 = np.arange(len(ph12)) / ftx.RATE
    jetzt = time.time()
    slot = (int((jetzt + 10) // 15) + 1) * 15.0
    beginn_ft8 = slot + 0.5
    ende_tx = beginn_ft8 + len(ph12) / ftx.RATE + 1.0
    rng = np.random.default_rng(1)
    sps = RATE / 400.0
    zustand = {"k": 0, "t0": None, "bits": rng.integers(0, 2, 10) * 2 - 1, "bit0": 0}

    def quelle(n):
        if zustand["t0"] is None:
            zustand["t0"] = time.time()
        k0 = zustand["k"]
        zustand["k"] += n
        t_abs = zustand["t0"] + (k0 + np.arange(n)) / RATE
        if t_abs[0] > ende_tx:
            return None
        k = k0 + np.arange(n)
        # Bake: BPSK 400 Bit/s, weiche Wechsel
        idx = (k / sps).astype(np.int64)
        while idx[-1] - zustand["bit0"] >= len(zustand["bits"]) - 1:
            zustand["bits"] = np.concatenate([zustand["bits"], rng.integers(0, 2, 1000) * 2 - 1])
        b = zustand["bits"][idx - zustand["bit0"]]
        bake = 0.3 * b * np.exp(2j * np.pi * ((f_bake / RATE * k) % 1.0))
        # FT8
        tf = t_abs - beginn_ft8
        innen = (tf >= 0) & (tf < t12[-1])
        ft8 = np.zeros(n, np.complex128)
        if innen.any():
            ph = np.interp(tf[innen], t12, ph12)
            ft8[innen] = 0.3 * np.exp(1j * (ph + 2 * np.pi * f_ft8 * tf[innen]))
        return (bake + ft8).astype(np.complex64)

    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    kanal = Kanal(dial_zf)
    messungen = []

    def bake_gemeldet(m):
        messungen.append(m)
        print(f"  Bake: roh {m.ablage_hz:+9.1f} Hz, geglättet {m.geglaettet_hz:+9.1f} Hz, S/N {m.snr_db:5.1f} dB"
              f"{'' if m.eingerastet else '  (noch nicht eingerastet)'}", flush=True)
        if m.eingerastet:
            kanal.setze_dial_weich(dial_zf + m.geglaettet_hz)

    nf = BakenNachfuehrung(bake_zf, bake_gemeldet)
    ergebnisse = []
    fertig = threading.Event()
    dek = ablauf.Dekodierer(lambda r: (ergebnisse.append(r), fertig.set()), eigen="DO6SJR")
    dek.f_rx = 1500.0
    sammler = ablauf.SlotSammler("FT8", dek.slot_fertig)
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            for t, y in kanal.abholen_mit_zeit():
                sammler.fuettern(t, y)
            time.sleep(0.1)

    def block(b):
        kanal.verarbeite(b)
        nf.verarbeite(b)

    rx.oeffnen()
    rx.starte_empfang(sicherheit.empfangsmitte(dial_zf, 300e3), RATE, block)
    threading.Thread(target=foerdern, daemon=True).start()
    print(f"TX: Bake {(bake_zf + e) / 1e6:.6f} MHz dauernd, FT8 {(dial_zf + 1500 + e) / 1e6:.6f} MHz ab "
          f"{time.strftime('%H:%M:%S', time.gmtime(beginn_ft8))} UTC, LNB-Ablage {e:+.0f} Hz, Mitte "
          f"{TX_MITTE / 1e6:.3f} MHz", flush=True)
    ok = False
    try:
        tx.starte_senden(TX_MITTE, RATE, quelle, belegt_hz=(dial_zf + e - 50, bake_zf + e + 1_000))
        grenze = ende_tx + 20
        while time.time() < grenze and not any(abs(r.beginn - slot) < 1 for r in ergebnisse):
            fertig.wait(1)
            fertig.clear()
        for r in ergebnisse:
            if abs(r.beginn - slot) < 1:
                for d in r.dekodierungen:
                    print(f"  RX {d.snr_db:+d} dB  DT {d.dt:+.2f}  {d.freq_hz:.1f} Hz  {d.text}")
                    ok = ok or (d.text == a.text and abs(d.freq_hz - 1500) < 30)
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        tx.schliessen()
        rx.schliessen()
    gemessen = [m.geglaettet_hz for m in messungen if m.eingerastet]
    if gemessen:
        print(f"LNB-Ablage eingestellt {e:+.0f} Hz, gemessen {gemessen[-1]:+.1f} Hz "
              f"(Rest {gemessen[-1] - e:+.1f} Hz inkl. Geräteablage)")
    print("Ergebnis:", "✓ FT8 trotz LNB-Ablage bei 1500 Hz dekodiert" if ok else "✗")
    return 0


if __name__ == "__main__":
    sys.exit(main())
