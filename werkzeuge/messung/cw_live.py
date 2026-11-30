#!/usr/bin/env python3
"""Live-Test CW-Bake und Tune mit zwei HackRF One (über Kabel).

Bake: Kennung in Morse + Träger; geprüft wird die Tastung am Empfänger (Flanken gegen die Sollhüllkurve)
und der Pegel/S/N während des Trägers (`cw.pegel_db`, wie die Pegelanzeige der App). Außerdem liest `CwLeser` (wie
der Arbeitsplatz „CW lesen“) die Kennung, einmal am festen Ton und einmal mit automatischer Tonsuche.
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
from hamtoolbox.modi.cw_lesen import CwLeser
from hamtoolbox.modi.sender import VORLAUF_S, Auftrag, Aussendung

import geraetewahl  # noqa: E402 – Gerätewahl der Messskripte (HackRF, ESP32, CAT)


def aufnehmen(tx, rx, kanal, auftrag, kabeltest) -> tuple[Aussendung, np.ndarray]:
    kanal.abholen_mit_zeit()
    fertig = threading.Event()
    s = Aussendung(tx, geraetewahl.art(getattr(tx, "kennung", "hackrf") or "hackrf"), auftrag, beim_ende=lambda _s: fertig.set(), kabeltest=kabeltest)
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
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--ohne-tune", action="store_true", help="nur die Bake senden (CAT-Transceiver: Tune liegt im LSB)")
    geraetewahl.optionen(ap)
    a = ap.parse_args()

    rx = geraetewahl.empfaenger(a)[0]
    tx = geraetewahl.sender(a)[0]
    rate, abstand = geraetewahl.abstimmung(geraetewahl.art(a.rx))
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
            # Ton zuerst im Spektrum suchen (Ablage der Geräte bis einige 100 Hz)
            spek = np.abs(np.fft.fft(z * np.hanning(len(z)))) ** 2
            frq = np.fft.fftfreq(len(z), 1 / 12_000)
            nah = np.abs(frq - 800.0) < 400
            f_ton = float(frq[nah][np.argmax(spek[nah])])
            print(f"  Ton bei {f_ton:.1f} Hz (soll 800, Ablage {f_ton - 800:+.1f} Hz)", flush=True)
            bb = z * np.exp(-2j * np.pi * f_ton * t)
            # schmalbandig (≈ 50 Hz) – dann ist die Tastung auch bei kleinem Pegel sauber
            from scipy import signal as sp
            sos = sp.butter(4, 25, fs=12_000, output="sos")
            h = np.abs(sp.sosfiltfilt(sos, bb))
            soll = cw.huellkurve(a.text, cw.modus_aus_name(a.modus), 12_000)
            # Lage per Kreuzkorrelation, dann Korrelationskoeffizient der Hüllkurven
            k = np.correlate(h - h.mean(), soll - soll.mean(), mode="valid") if len(h) >= len(soll) else np.zeros(1)
            lag = int(np.argmax(k))
            ist = h[lag:lag + len(soll)]
            r = float(np.corrcoef(ist, soll)[0, 1]) if len(ist) == len(soll) else 0.0
            traeger = z[lag + len(soll) - 24_000: lag + len(soll) - 1_200]
            pegel, snr = cw.pegel_db(traeger, f_ton)
            gut_b = r > 0.9
            for ton in (f_ton, None):
                leser = CwLeser(ton)
                gelesen = "".join(leser.zufuehren(z[i:i + 1200]) for i in range(0, len(z), 1200))
                gelesen += leser.kern.zuruecksetzen()
                passt = a.text in " ".join(gelesen.split())
                gut_b &= passt
                print(f"  CW lesen ({'fest' if ton else 'automatisch'}): „{gelesen.strip()}“, "
                      f"{leser.kern.wpm:.1f} WpM → {'✓' if passt else '✗'}", flush=True)
            print(f"  Tastung: Korrelation mit der Soll-Hüllkurve {r:.3f} → {'✓' if gut_b else '✗'};  "
                  f"Träger: Pegel {pegel:.1f} dB, S/N {snr:+.1f} dB (50 Hz)", flush=True)
            if a.ohne_tune:
                ok += gut_b
                continue
            # Tune
            auf = Auftrag("TUNE", "TUNE", dial, -cw.TUNE_UNTER_HZ, time.time() + VORLAUF_S + 0.2)
            s, z = aufnehmen(tx, rx, kanal, auf, a.kabeltest)
            # Tune liegt unterhalb der Dial-Frequenz: im komplexen Basisband bei −500 Hz
            n = len(z)
            spek = np.abs(np.fft.fft(z * np.hanning(n))) ** 2
            fr = np.fft.fftfreq(n, 1 / 12_000)
            erwartet = -cw.TUNE_UNTER_HZ + (f_ton - 800.0)
            nah = np.abs(fr - erwartet) < 150      # Störlinien abseits ausblenden
            f = float(fr[nah][np.argmax(spek[nah])])
            snr_t = 10 * np.log10(spek[nah].max() / np.median(spek[nah]))
            gut_t = abs(f + cw.TUNE_UNTER_HZ - (f_ton - 800.0)) < 30   # gleiche Ablage wie die Bake
            print(f"  Tune: Träger {f:+.1f} Hz relativ zur Dial-Frequenz (soll −500 + Ablage), {snr_t:.0f} dB über Rauschen → "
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
