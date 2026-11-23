#!/usr/bin/env python3
"""Durchlass der Kabelstrecke zwischen zwei HackRF One messen (Dämpfungsglied prüfen).

Der Sender gibt je Frequenz 2 s einen unmodulierten Träger ab (Kabeltest-Freigabe: nur Amateurbänder),
der Empfänger misst bei fester Verstärkung dessen Pegel (dBFS) und den Abstand zum Rauschen.
Mehrere Läufe mit verschiedenen Dämpfungsgliedern ergeben deren Unterschied je Frequenz.

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA wie angegeben, Verstärker aus.

    python durchlass.py --tx … --rx … --name 30dB --json ergebnis.json
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.geraete import sicherheit

RATE = 2_000_000.0
FREQUENZEN_MHZ = (1.84, 3.6, 7.1, 14.2, 21.2, 28.5, 50.3, 144.3, 432.3, 1296.3, 2320.3, 3400.3, 5760.3)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=8)
    ap.add_argument("--vga", type=int, default=10)
    ap.add_argument("--name", default="")
    ap.add_argument("--json", default="")
    ap.add_argument("--frequenzen", default="", help="MHz, Komma-getrennt (Vorgabe: 160 m … 6 cm)")
    a = ap.parse_args()
    liste = [float(x) for x in a.frequenzen.split(",")] if a.frequenzen else list(FREQUENZEN_MHZ)
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    tx.oeffnen()
    rx.oeffnen()
    erg = []
    try:
        for mhz in liste:
            f = mhz * 1e6
            band = sicherheit.amateurband(f)
            if band is None:
                print(f"{mhz} MHz: kein Amateurband – übersprungen")
                continue
            txm = sicherheit.sendemitte(f - 10, f + 10, f + 100e3, 1_750_000, kabeltest=True)
            rxm = sicherheit.empfangsmitte(f, 300e3)
            sicherheit.pruefe(txm, f - 10, f + 10, kabeltest=True)
            k = [0]

            def quelle(n, versatz=f - txm):
                t = np.arange(k[0], k[0] + n) / RATE
                k[0] += n
                return (0.9 * np.exp(2j * np.pi * versatz * t)).astype(np.complex64)

            bl: list[np.ndarray] = []
            an = threading.Event()
            rx.starte_empfang(rxm, RATE, lambda b: an.is_set() and bl.append(b.samples.copy()))
            tx.starte_senden(txm, RATE, quelle, belegt_hz=(f - 10, f + 10), kabeltest=True)
            time.sleep(0.7)
            an.set()
            time.sleep(1.3)
            an.clear()
            tx.stoppe_senden()
            rx.stoppe_empfang()
            x = np.concatenate(bl)
            n = 2 ** 18
            fenster = np.hanning(n)
            s = np.abs(np.fft.fftshift(np.fft.fft(x[:n] * fenster))) ** 2 / (np.sum(fenster) ** 2)
            fr = rxm + np.fft.fftshift(np.fft.fftfreq(n, 1 / RATE))
            m = np.abs(fr - f) < 2000
            spitze = float(s[m].max())
            ablage_hz = float(fr[m][np.argmax(s[m])] - f)
            breit = np.abs(fr - f) < 20_000
            neben = [(round(float(fr[breit][i] - f)), round(10 * np.log10(s[breit][i] / spitze), 1))
                     for i in np.argsort(s[breit])[::-1][:6]]
            pegel = 10 * np.log10(spitze + 1e-30)
            snr = 10 * np.log10(spitze / np.median(s))
            voll = float(np.max(np.abs(x)))
            erg.append({"mhz": mhz, "pegel_dbfs": pegel, "snr_db": snr, "spitze_roh": voll, "ablage_hz": ablage_hz})
            print(f"{mhz:9.4f} MHz: Träger {pegel:6.1f} dBFS, {snr:5.1f} dB über Rauschen, Ablage {ablage_hz:+.0f} Hz"
                  f"{'  ÜBERSTEUERT' if voll > 0.95 else ''}; stärkste Linien ±20 kHz (Hz, dB): {neben}", flush=True)
            time.sleep(0.3)
    finally:
        tx.stoppe_senden()
        rx.stoppe_empfang()
        tx.schliessen()
        rx.schliessen()
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"name": a.name, "txvga": a.txvga, "lna": a.lna, "vga": a.vga, "werte": erg}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
