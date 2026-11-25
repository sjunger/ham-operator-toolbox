#!/usr/bin/env python3
"""EME-Doppler-Nachführung live mit zwei HackRF über Kabel.

Ein Kabel hat keinen Doppler: der Sender bildet ihn nach. Für einen Simulationszeitpunkt mit großem Doppler auf
2 m (Mond über dem Horizont, aus `hamtoolbox.himmel.eme` gesucht) sendet er so, als käme das Signal über den Mond.
Der Empfänger läuft wie in der App (Kanal → SlotSammler → Q65-Dekodierer) und wird mit derselben Funktion
nachgeführt wie die App (`eme.versatz`, weich im Kanal, jede Sekunde). Gemessen wird die Lage des dekodierten
Signals gegenüber einem Bezug ohne Doppler.

Fälle (je eine Aussendung):
  0 Bezug ohne Doppler                          Erwartung 0 Hz
  1 Echo, ohne Nachführung                      Erwartung = Echo-Doppler
  2 Echo, RX nachgeführt                        Erwartung ≈ 0 Hz
  3 Gegenstation → ich, RX nachgeführt          Erwartung ≈ 0 Hz
  4 ich → Gegenstation, TX vorab korrigiert     Erwartung ≈ 0 Hz (Gegenstation ohne Korrektur)

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA 0, Verstärker aus.

    python eme_doppler_live.py --tx hackrf:… --rx hackrf:… [--modus Q65-60A] [--protokoll datei.md]
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.himmel import eme
from hamtoolbox.modi import ablauf
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.packet import aprs
from hamtoolbox.modi.sender import Auftrag, Aussendung


def simulationszeit(lat: float, lon: float, dx: tuple[float, float], f_hz: float) -> float:
    """In den nächsten 28 Tagen den Zeitpunkt mit dem größten Echo-Doppler, an dem der Mond hier über 10° und
    bei der Gegenstation über dem Horizont steht."""
    jetzt = time.time()
    beste, wert = jetzt, 0.0
    for k in range(28 * 48):
        t = jetzt + k * 1800
        jd = eme.jd_aus_unix(t)
        if eme.moon_topo(jd, lat, lon).alt < 10 or eme.moon_topo(jd, *dx).alt < 5:
            continue
        d = abs(eme.doppler_hz(t, lat, lon, f_hz))
        if d > wert:
            beste, wert = t, d
    return beste


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--dial", type=float, default=144_116_000.0)
    ap.add_argument("--modus", default="Q65-60A")
    ap.add_argument("--locator", default="JO31jf")
    ap.add_argument("--gegen", default="FN20", help="Locator der Gegenstation")
    ap.add_argument("--text", default="DO6SJR K1ABC FN20")
    ap.add_argument("--faelle", default="0,1,2,3,4")
    ap.add_argument("--protokoll", default="")
    ap.add_argument("--mitschnitt", default="", help="Slotdaten (Basisband 12 kS/s) hier als .npy ablegen")
    a = ap.parse_args()

    lat, lon = aprs.locator_mitte(a.locator)
    dx = aprs.locator_mitte(a.gegen)
    dial, audio, modus = a.dial, 1000.0, a.modus
    t_sim0 = simulationszeit(lat, lon, dx, dial)
    start = time.time()

    def sim(t: float) -> float:
        return t_sim0 + (t - start)
    jd = eme.jd_aus_unix(t_sim0)
    m = eme.moon_topo(jd, lat, lon)
    print(f"Simulationszeit {time.strftime('%d.%m.%Y %H:%M UTC', time.gmtime(t_sim0))}: Mond {m.az:.0f}°/{m.alt:+.0f}°, "
          f"Echo-Doppler {eme.doppler_hz(t_sim0, lat, lon, dial):+.1f} Hz, zur Gegenstation "
          f"{eme.doppler_hz(t_sim0, lat, lon, dial, dx):+.1f} Hz auf {dial / 1e6:.3f} MHz", flush=True)

    # Fälle: (Name, TX-Versatz als Funktion der Simulationszeit, RX-Nachführung als Funktion der Simulationszeit)
    def echo(t):
        return eme.doppler_hz(t, lat, lon, dial)

    def weg(t):
        return eme.doppler_hz(t, lat, lon, dial, dx)
    faelle = {
        0: ("Bezug ohne Doppler", lambda t: 0.0, lambda t: 0.0, lambda t: 0.0),
        1: ("Echo, ohne Nachführung", echo, lambda t: 0.0, echo),
        2: ("Echo, RX nachgeführt", echo, lambda t: eme.versatz("echo", t, lat, lon, dial)[0], lambda t: 0.0),
        3: ("Gegenstation → ich, RX nachgeführt", weg, lambda t: eme.versatz("dx", t, lat, lon, dial, dx)[0],
            lambda t: 0.0),
        4: ("ich → Gegenstation, TX vorab korrigiert",
            lambda t: eme.versatz("dx", t, lat, lon, dial, dx)[1] + weg(t), lambda t: 0.0, lambda t: 0.0),
    }
    plan = [int(x) for x in a.faelle.split(",") if x.strip()]

    rx = geraete.erzeuge(a.rx, 0.0, {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, 0.0, {"txvga": a.txvga})
    rate, abstand = ABSTIMMUNG["hackrf"]
    kanal = Kanal(dial)
    ergebnisse: list[ablauf.SlotErgebnis] = []
    neu = threading.Event()
    dek = ablauf.Dekodierer(lambda e: (ergebnisse.append(e), neu.set()), eigen="DO6SJR")
    dek.f_rx = audio
    if a.mitschnitt:
        import numpy as _np
        _fertig = dek.slot_fertig

        def _mitschneiden(slot):
            _np.save(f"{a.mitschnitt}/slot_{int(slot.beginn)}_{slot.gefuellt}.npy", slot.daten)
            _fertig(slot)
        dek.slot_fertig = _mitschneiden
    sammler: list[ablauf.SlotSammler | None] = [None]
    nachfuehrung = [lambda t: 0.0]
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            for t, y in kanal.abholen_mit_zeit():
                s = sammler[0]
                if s:
                    s.fuettern(t, y)
            time.sleep(0.1)

    def nachfuehren():
        n = 0
        while not stop.is_set():
            try:
                kanal.setze_dial_weich(dial + nachfuehrung[0](sim(time.time())))
            except Exception as exc:  # sonst stirbt der Faden still
                print("  Nachführung:", exc, flush=True)
            n += 1
            if n % 20 == 0:
                print(f"  Kanal-Dial {kanal.dial_hz - dial:+.1f} Hz", flush=True)
            time.sleep(1.0)

    rx.oeffnen()
    kanal.setze_dial(dial)
    rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
    threading.Thread(target=foerdern, daemon=True).start()
    threading.Thread(target=nachfuehren, daemon=True).start()
    time.sleep(1.0)
    zeilen, ablagen = [], {}
    try:
        for nr in plan:
            name, tx_fn, rx_fn, erwartet_fn = faelle[nr]
            periode = ba.periode(modus)
            slot = (int(time.time() // periode) + 1) * periode
            if slot + ba.startversatz(modus) - time.time() < 1.5:
                slot += periode
            mitte = sim(slot + ba.startversatz(modus) + ba.dauer(modus) / 2)
            tx_versatz = tx_fn(mitte)
            # wie am Mond: der Doppler läuft während der Aussendung weiter (Rampe um die Mitte)
            tx_drift = (tx_fn(mitte + 15) - tx_fn(mitte - 15)) / 30
            erwartet = erwartet_fn(mitte)
            nachfuehrung[0] = rx_fn
            sammler[0] = ablauf.SlotSammler(modus, dek.slot_fertig)
            auf = Auftrag(a.text, modus, dial + tx_versatz, audio, slot, 0.9, drift_hz_s=tx_drift)
            fertig = threading.Event()
            s = Aussendung(tx, "hackrf", auf, beim_ende=lambda _s: fertig.set(), kabeltest=True)
            print(f"Fall {nr} {name}: TX {time.strftime('%H:%M:%S', time.gmtime(slot))} UTC, TX-Versatz "
                  f"{tx_versatz:+.1f} Hz ({tx_drift * 60:+.2f} Hz/min), RX-Nachführung {rx_fn(mitte):+.1f} Hz, Erwartung {erwartet:+.1f} Hz",
                  flush=True)
            s.starte()
            fertig.wait(periode + 10)
            if s.fehler:
                print("  Fehler:", s.fehler)
            ende = time.time() + periode
            gefunden = None
            while time.time() < ende and gefunden is None:
                neu.wait(1)
                neu.clear()
                treffer = [e for e in ergebnisse if e.modus == modus and abs(e.beginn - slot) < 1]
                if treffer:
                    for d in treffer[0].dekodierungen:
                        print(f"  dekodiert {d.snr_db:+d} dB {d.freq_hz:.1f} Hz: {d.text}", flush=True)
                    if not treffer[0].dekodierungen:
                        print("  Slot ausgewertet, keine Dekodierung", flush=True)
                    gut = [d for d in treffer[0].dekodierungen if d.text == a.text]
                    gefunden = gut[0] if gut else False
            if gefunden:
                ablage = gefunden.freq_hz - audio
                ablagen[nr] = ablage
                bezug = ablagen.get(0, 0.0)
                rel = ablage - bezug
                print(f"  RX {gefunden.snr_db:+d} dB, {gefunden.freq_hz:.1f} Hz → Ablage {ablage:+.1f} Hz, gegen Bezug "
                      f"{rel:+.1f} Hz (Erwartung {erwartet:+.1f}, Fehler {rel - erwartet:+.1f} Hz)", flush=True)
                zeilen.append(f"| {nr} | {name} | {tx_versatz:+.1f} | {rx_fn(mitte):+.1f} | {erwartet:+.1f} | "
                              f"{rel:+.1f} | {rel - erwartet:+.1f} | {gefunden.snr_db:+d} |")
            else:
                print("  keine passende Dekodierung", flush=True)
                zeilen.append(f"| {nr} | {name} | {tx_versatz:+.1f} | {rx_fn(mitte):+.1f} | {erwartet:+.1f} | "
                              f"✗ | | |")
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    if a.protokoll:
        with open(a.protokoll, "a", encoding="utf-8") as fh:
            fh.write("\n| Fall | Ablauf | TX-Versatz Hz | RX-Nachführung Hz | Erwartung Hz | gemessen Hz | Fehler Hz "
                     "| S/N dB |\n|---|---|---|---|---|---|---|---|\n" + "\n".join(zeilen) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
