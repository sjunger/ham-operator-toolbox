#!/usr/bin/env python3
"""Zeitlinie einer Aussendung über einen CAT-Transceiver: wann schaltet er wirklich auf Senden, wann kommt das Audio aus
der Soundkarte, wann liegt HF an? Ein HackRF empfängt über Kabel und zeichnet die Hüllkurve mit UTC auf; parallel
fragt das Skript alle 100 ms über CAT den Sendezustand ab. Gesendet wird genau eine Aussendung (Klartext-Betriebsart,
z. B. PSK31). NUR ÜBER KABEL MIT DÄMPFUNG, kleinste Leistung am Transceiver.

    python cat_zeitlinie.py --tx cat:X6200 --rx hackrf:… --cat "port=…,ton_aus=USB Audio Device" --dial 21070000
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

import numpy as np

from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import sender

import geraetewahl  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--dial", type=float, default=21_070_000.0)
    ap.add_argument("--modus", default="PSK31")
    ap.add_argument("--text", default="CQ CQ de DO6SJR DO6SJR JO31jf pse k")
    ap.add_argument("--lna", type=int, default=8)
    ap.add_argument("--vga", type=int, default=16)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--vorlauf", type=float, default=1.3, help="Signal beginnt so viele Sekunden nach dem Auftrag")
    ap.add_argument("--aufnahme", default="", help="Kanal (12 kS/s) als .npy speichern")
    ap.add_argument("--kalt", action="store_true", help="Transceiver erst in der Aussendung öffnen (rigctld-Start dort)")
    ap.add_argument("--ohne-abfrage", action="store_true", help="während des Sendens keine CAT-Abfrage des Sendezustands")
    geraetewahl.optionen(ap)
    a = ap.parse_args()

    rx, art_rx = geraetewahl.empfaenger(a)
    tx, art_tx = geraetewahl.sender(a)
    rate, abstand = geraetewahl.abstimmung(art_rx)
    kanal = Kanal(a.dial)
    teile: list = []
    ptt: list[tuple[float, bool]] = []
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            teile.extend(kanal.abholen_mit_zeit())
            time.sleep(0.05)

    def ptt_abfragen():
        letzt = None
        while not stop.is_set():
            if tx.rig._sock is None:          # noch nicht verbunden (--kalt): nicht selbst verbinden
                time.sleep(0.05)
                continue
            try:
                an = tx.rig.ptt_an()
            except Exception:  # noqa: BLE001 – Gerät noch nicht offen
                an = None
            if an is not None and an != letzt:
                ptt.append((time.time(), an))
                letzt = an
            time.sleep(0.1)

    rx.oeffnen()
    rx.starte_empfang(sicherheit.empfangsmitte(a.dial, abstand), rate, kanal.verarbeite)
    threading.Thread(target=foerdern, daemon=True).start()
    if not a.kalt:
        tx.oeffnen()
    if not a.ohne_abfrage:
        threading.Thread(target=ptt_abfragen, daemon=True).start()
    time.sleep(1.5)
    plan = time.time() + a.vorlauf
    auftrag = sender.Auftrag(a.text, a.modus, a.dial, 1500.0, plan)
    fertig = threading.Event()
    s = sender.Aussendung(tx, art_tx, auftrag, beim_ende=lambda _s: fertig.set(), kabeltest=True)
    s.starte()
    fertig.wait(120)
    t_fertig = time.time()
    time.sleep(2.5)
    stop.set()
    rx.stoppe_empfang()
    rx.schliessen()
    tx.schliessen()

    # HF-Hüllkurve je 50 ms mit UTC
    z = np.concatenate([y for _, y in teile])
    t_erst = teile[0][0]
    blk = 600
    env = np.abs(z[: len(z) // blk * blk]).reshape(-1, blk).mean(1)
    boden = float(np.median(env[: int(1.0 * 12_000 / blk)])) + 1e-9
    an = np.flatnonzero(env > 20 * boden)
    hf = (t_erst + an[0] * blk / 12_000, t_erst + (an[-1] + 1) * blk / 12_000) if len(an) else (None, None)

    eintraege = [(t, f"Treiber: {text}") for t, text in getattr(tx, "ereignisse", [])]
    eintraege += [(t, f"CAT-Abfrage: Transceiver {'sendet' if p else 'empfängt'}") for t, p in ptt]
    eintraege += [(plan, "Plan: Signal beginnt"), (plan + s.wellenform.dauer, "Plan: Signal endet"),
                  (t_fertig, "Aussendung meldet Ende")]
    if hf[0]:
        eintraege += [(hf[0], "HackRF: HF beginnt"), (hf[1], "HackRF: HF endet")]
    bezug = plan
    for t, text in sorted(eintraege):
        print(f"{t - bezug:+8.3f} s  {text}")
    if a.aufnahme:
        np.save(a.aufnahme, z)
    return 0


if __name__ == "__main__":
    sys.exit(main())
