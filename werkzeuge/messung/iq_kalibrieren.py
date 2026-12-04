#!/usr/bin/env python3
"""HackRF: Vorverzerrung gegen den Spiegel einmessen (k für (x − k·x̄)/(1 + |k|), siehe geraete/hackrf.py).

Der HackRF sendet einen Dauerton (Bandfilter-Haken, Sendeprüfung wie in der App); ein CAT-Transceiver (AGC aus) hört auf
die Spiegelfrequenz. Das Skript ändert k während der Aussendung und sucht das Minimum des Spiegels: k wird aus den
Spiegelleistungen bei k ± r und k ± jr berechnet und zweimal verfeinert. Höchstens --dauer Sekunden Aussendung. Ergebnis: Spiegelunterdrückung vorher/nachher und
die Werte iq_re/iq_im für den Geräteeintrag. NUR ÜBER KABEL MIT DÄMPFUNG.

    python iq_kalibrieren.py --tx hackrf:… --rx cat:X6200 --cat "port=…,ton_ein=USB Audio Device" --dial 21074000
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import sender as sendemodul

import geraetewahl  # noqa: E402

AUDIO = 1_500.0
SETZEN_S = 0.6           # bis eine neue Vorverzerrung im HackRF-Puffer angekommen ist
MESSEN_S = 0.3


def k_schaetzen(mit_k, k: complex = 0j, schritte=(0.05, None, None)) -> complex:
    """k aus Spiegelleistungen rechnen: P(k) = G·|b − k|² (b = Spiegelfaktor des Senders). Aus P(c), P(c ± r), P(c ± jr)
    folgen G und b ohne Bezug auf das Signal (das übersteuert sein kann). `mit_k(k)` setzt k und misst den Spiegel in
    dB; jeder Schritt verfeinert um die letzte Schätzung (r None: ein Drittel von |k|)."""
    for r in schritte:
        r = r or max(0.005, abs(k) / 3)
        lin = {d: 10 ** (mit_k(k + d) / 10) for d in (0, r, -r, 1j * r, -1j * r)}
        g = (lin[r] + lin[-r] + lin[1j * r] + lin[-1j * r] - 4 * lin[0]) / (4 * r * r)
        if g <= 0:
            print("Schätzung unbrauchbar (Rauschen zu groß)", flush=True)
            break
        k = k + ((lin[-r] - lin[r]) + 1j * (lin[-1j * r] - lin[1j * r])) / (4 * g * r)
        print(f"  r {r:.3f}: k {k.real:+.4f}{k.imag:+.4f}j (|k| {abs(k):.3f})", flush=True)
    return k


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--dial", type=float, default=21_074_000.0)
    ap.add_argument("--txvga", type=int, default=30)
    ap.add_argument("--dauer", type=float, default=60.0, help="Höchstdauer der Aussendung in s")
    ap.add_argument("--verlauf", action="store_true",
                    help="nur Zeitverlauf ohne Korrektur: alle 2 s abwechselnd Signal und Spiegel messen")
    ap.add_argument("--pruefen", default="", metavar="RE,IM",
                    help="festes k prüfen: Spiegel ohne und mit k, dazu ein Schätzschritt für das Band")
    ap.add_argument("--lna", type=int, default=8)
    ap.add_argument("--vga", type=int, default=16)
    geraetewahl.optionen(ap)
    a = ap.parse_args()

    tx = geraete.erzeuge(a.tx, 0.0, {"txvga": a.txvga, "bandfilter": 1})
    rx, _ = geraetewahl.empfaenger(a)
    signal = a.dial + AUDIO
    von, bis = signal - 50, signal + 50
    rate = sendemodul.RATE_SENDEN["hackrf"]
    mitte = sicherheit.sendemitte(von, bis, signal - sendemodul.ABLAGE_HZ["hackrf"], sendemodul.DURCHLASS_HZ["hackrf"],
                                  bandfilter=True)
    spiegel = 2 * mitte - signal
    print(f"Ton {signal / 1e6:.6f} MHz, LO {mitte / 1e6:.6f} MHz, Spiegel {spiegel / 1e6:.6f} MHz", flush=True)

    ablage = signal - mitte
    stand = {"k": 0, "stop": False}
    t_ende = time.time() + a.dauer

    def quelle(n):
        if stand["stop"] or time.time() > t_ende:
            return None
        k = stand["k"] + np.arange(n)
        stand["k"] += n
        return (0.9 * np.exp(2j * np.pi * ablage / rate * k)).astype(np.complex64)

    bloecke: list[tuple[float, np.ndarray]] = []
    rx.starte_empfang(a.dial, 48_000, lambda b: bloecke.append((time.time(), b.samples)))
    time.sleep(1.0)

    def messen() -> float:
        time.sleep(SETZEN_S)
        t0 = time.time()
        time.sleep(MESSEN_S)
        z = np.concatenate([x for t, x in bloecke if t >= t0 + 0.05] or [np.zeros(4800, np.complex64)])
        s = np.abs(np.fft.fft(z * np.hanning(len(z)))) ** 2
        f = np.fft.fftfreq(len(z), 1 / 48_000)
        return 10 * np.log10(s[np.abs(f - AUDIO) < 30].sum() + 1e-30)

    def mit_k(k: complex) -> float:
        tx.iq_k = k
        return messen()

    ergebnis = {}
    if a.verlauf:
        t_start = time.time()
        try:
            tx.starte_senden(mitte, rate, quelle, belegt_hz=(von, bis))
            letzt_signal = None
            while time.time() < t_ende - 2.2:
                for name, ziel in (("Signal", signal), ("Spiegel", spiegel)):
                    rx.setze_frequenz(ziel - AUDIO)
                    time.sleep(0.25)
                    p = messen()
                    if name == "Signal":
                        letzt_signal = p
                    else:
                        print(f"{time.time() - t_start:5.1f} s  Signal {letzt_signal:6.1f} dB  Spiegel {p:6.1f} dB  "
                              f"→ {p - letzt_signal:+6.1f} dB", flush=True)
                    time.sleep(max(0.0, 1.0 - SETZEN_S - MESSEN_S - 0.25))
        finally:
            stand["stop"] = True
            tx.stoppe_senden()
            tx.schliessen()
            rx.setze_frequenz(a.dial)
            rx.stoppe_empfang()
            rx.schliessen()
        return 0
    try:
        tx.starte_senden(mitte, rate, quelle, belegt_hz=(von, bis))
        time.sleep(0.5)
        rx.setze_frequenz(signal - AUDIO)
        time.sleep(0.4)
        ergebnis["signal0"] = mit_k(0j)
        rx.setze_frequenz(spiegel - AUDIO)
        time.sleep(0.4)
        ergebnis["spiegel0"] = mit_k(0j)
        print(f"ohne Korrektur: Spiegel {ergebnis['spiegel0'] - ergebnis['signal0']:+.1f} dB", flush=True)
        k_best = 0j
        schritte = (0.05, None, None)
        if a.pruefen:
            k_fest = complex(*(float(v) for v in a.pruefen.split(",")))
            p = mit_k(k_fest)
            print(f"mit festem k {k_fest.real:+.4f}{k_fest.imag:+.4f}j: Spiegel {p - ergebnis['spiegel0']:+.1f} dB "
                  "gegenüber ohne Korrektur", flush=True)
            k_best, schritte = k_fest, (max(0.005, abs(k_fest) / 3),)
        k_best = k_schaetzen(mit_k, k_best, schritte)
        ergebnis["spiegel"] = mit_k(k_best)
        rx.setze_frequenz(signal - AUDIO)
        time.sleep(0.4)
        ergebnis["signal"] = mit_k(k_best)
    finally:
        stand["stop"] = True
        tx.stoppe_senden()
        tx.schliessen()
        rx.setze_frequenz(a.dial)
        rx.stoppe_empfang()
        rx.schliessen()
    if "signal" in ergebnis:
        print(f"mit k = {k_best.real:+.4f}{k_best.imag:+.4f}j (|k| {abs(k_best):.3f}, {np.degrees(np.angle(k_best)):.0f}°): "
              f"Spiegel {ergebnis['spiegel'] - ergebnis['signal']:+.1f} dB, Signal "
              f"{ergebnis['signal'] - ergebnis['signal0']:+.1f} dB gegenüber ohne Korrektur")
        print(f"Geräteeintrag: iq_re={k_best.real:.4f}, iq_im={k_best.imag:.4f}")
    if hasattr(rx, "rx_spitze"):
        print(f"Empfang: Spitze {rx.rx_spitze:.3f}, übersteuerte Proben {rx.rx_uebersteuert}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
