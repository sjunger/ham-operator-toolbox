#!/usr/bin/env python3
"""FreeDV live mit zwei HackRF: ein HackRF sendet (FreedvQuelle wie in der App, Testrahmen und Text), der andere
empfängt (Kanal → USB → FreedvEmpfaenger wie in der App). Gemessen: Sync, SNR, Bitfehlerrate, Textkanal.

NUR ÜBER KABEL MIT DÄMPFUNG (Kabeltest-Freigabe). Verstärker aus.

    python freedv_live.py --tx hackrf:… --rx hackrf:… [--dial 3630000] [--sekunden 20] [--modi 700D,700E,1600]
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
from hamtoolbox.modi import freedv
from hamtoolbox.modi import sender as sendemodul

import geraetewahl  # noqa: E402 – Gerätewahl der Messskripte (HackRF, ESP32, CAT)

TEXT = "DO6SJR JO31jf HAM Operator Toolbox FreeDV Test"


def lauf(a, modus: str) -> dict:
    dial = a.dial
    rate_rx, abstand = geraetewahl.abstimmung(geraetewahl.art(a.rx))
    rx = geraetewahl.empfaenger(a)[0]
    kanal = Kanal(dial)
    usb = UsbDemodulator()
    emp = freedv.FreedvEmpfaenger(modus, testrahmen=True, rauschsperre=False)
    stop = threading.Event()
    sync_zeit = [None]
    t_start = [0.0]

    def foerdern():
        while not stop.is_set():
            for _t, y in kanal.abholen_mit_zeit():
                if a.aufnahme:
                    aufnahme.append(y)
                emp.zufuehren(usb(y))
                if emp.stand.sync and sync_zeit[0] is None and t_start[0]:
                    sync_zeit[0] = time.time() - t_start[0]
            time.sleep(0.05)

    luecken = [0]
    aufnahme: list = []

    def block(b):
        luecken[0] += bool(b.luecke)
        kanal.verarbeite(b)
    rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate_rx, block)
    threading.Thread(target=foerdern, daemon=True).start()
    time.sleep(1.5)
    u, o = freedv.BELEGT[modus]
    von, bis = dial + u - 50, dial + o + 50
    rate = geraetewahl.sendeparameter(geraetewahl.art(a.tx))[0]
    mitte = sicherheit.sendemitte(von, bis, dial + 1_500.0 - geraetewahl.sendeparameter(geraetewahl.art(a.tx))[1],
                                  geraetewahl.sendeparameter(geraetewahl.art(a.tx))[2], kabeltest=True)
    tx = geraetewahl.sender(a)[0]
    quelle = freedv.FreedvQuelle(modus, rate, dial - mitte, TEXT, testrahmen=True)
    t_start[0] = time.time()
    bits0 = fehler0 = None
    snr = []
    try:
        tx.starte_senden(mitte, rate, quelle, belegt_hz=(von, bis), kabeltest=True)
        ende = time.time() + a.sekunden
        while time.time() < ende:
            time.sleep(1.0)
            st = emp.stand
            if st.sync:
                snr.append(st.snr_db)
                if bits0 is None and time.time() - t_start[0] > 4:   # Einschwingen nicht mitzählen
                    bits0, fehler0 = st.bits, st.bitfehler
        st = emp.stand                                   # Stand mit Ende der Aussendung (danach dekodiert das
    finally:                                             # Modem bis zum Verlust der Synchronisation Rauschen)
        tx.stoppe_senden()
        tx.schliessen()
        time.sleep(1.0)
        stop.set()
        rx.stoppe_empfang()
        rx.schliessen()
    bits = st.bits - (bits0 or 0)
    fehler = st.bitfehler - (fehler0 or 0)
    emp.beenden()
    if hasattr(rx, "rx_spitze"):
        print(f"  Empfangspegel an der Soundkarte: Spitze {rx.rx_spitze:.3f}, übersteuert {rx.rx_uebersteuert} von "
              f"{rx.rx_proben} Proben", flush=True)
    if a.aufnahme and aufnahme:
        import numpy as np
        np.save(f"{a.aufnahme}_{modus}.npy", np.concatenate(aufnahme))
    return {"luecken": luecken[0], "modus": modus, "sync_s": sync_zeit[0], "snr": (sum(snr) / len(snr)) if snr else None,
            "bits": bits, "ber": fehler / bits if bits else None, "text": st.text}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=24)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--dial", type=float, default=3_630_000.0)
    ap.add_argument("--sekunden", type=float, default=20.0)
    ap.add_argument("--modi", default="700D,700E,1600")
    ap.add_argument("--aufnahme", default="", help="Kanal (12 kS/s komplex) je Modus als .npy speichern")
    geraetewahl.optionen(ap)
    a = ap.parse_args()
    if not freedv.verfuegbar():
        print("libcodec2 fehlt")
        return 2
    ergebnisse = []
    for m in a.modi.split(","):
        modus = "FREEDV-" + m.strip().upper()
        print(f"{modus} auf {a.dial / 1e6:.4f} MHz, {a.sekunden:.0f} s …", flush=True)
        r = lauf(a, modus)
        print(f"  {r}", flush=True)
        ergebnisse.append(r)
    print("\n| Modus | Sync nach s | SNR dB | Bits | BER | Text | Ergebnis |")
    print("|---|---|---|---|---|---|---|")
    gut = True
    for r in ergebnisse:
        ok = r["sync_s"] is not None and r["ber"] is not None and r["ber"] < 0.01 and \
            ("DO6SJR" in r["text"] or r["modus"] == "FREEDV-1600")      # 1600 mit Testrahmen: kein Textkanal
        gut &= ok
        print(f"| {r['modus']} | {r['sync_s'] if r['sync_s'] is None else round(r['sync_s'], 1)} | "
              f"{'' if r['snr'] is None else round(r['snr'], 1)} | {r['bits']} | "
              f"{'' if r['ber'] is None else format(r['ber'], '.2e')} | "
              f"{r['text'].strip().splitlines()[-1] if r['text'].strip() else ''} | {'✓' if ok else '✗'}")
    return 0 if gut else 1


if __name__ == "__main__":
    sys.exit(main())
