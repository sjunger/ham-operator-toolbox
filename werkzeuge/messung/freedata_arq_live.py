#!/usr/bin/env python3
"""FreeDATA-Dialog live über Kabel, jede Seite Halbduplex an einem HackRF: zwei vollständige Stationen
(Empfang → Kanal → USB → funk.Empfaenger → Station; Senden über `Halbduplex` – Empfang pausiert, BurstQuelle,
Empfang fortgesetzt), wie in der App. Ablauf: Ping A→B, Nachricht mit Bild A→B, Lesebestätigung B→A, Antwort B→A.

NUR ÜBER KABEL MIT DÄMPFUNG. TX-VGA 0, Verstärker aus. Geräteeinstellungen (ppm, LNA, VGA) aus den Einstellungen
der App (HAMTOOLBOX_HOME beachten).

    python freedata_arq_live.py --a hackrf:… --b hackrf:… [--dial 3602500] [--protokoll datei.md]
"""

from __future__ import annotations

import argparse
import io
import logging
import sys
import threading
import time

import numpy as np

from hamtoolbox.dienste import konfiguration
from hamtoolbox.dsp.kanal import UsbDemodulator
from hamtoolbox.empfang import Empfang
from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.halbduplex import Halbduplex
from hamtoolbox.modi import sender as sendemodul
from hamtoolbox.modi.freedata import funk, modem, station


class Funkstation:
    def __init__(self, name: str, ruf: str, loc: str, einst, dial: float, protokoll: list):
        self.name, self.dial, self.protokoll = name, dial, protokoll
        self.empfang = Empfang()
        self.empfang.starte(einst, dial)
        self.hd = Halbduplex(self.empfang)
        self.mod = modem.Modulator()
        self.emp = funk.Empfaenger(lambda e: self.st.empfangen(e), station.GRUNDMODI)
        self.st = station.Station(ruf, loc, self.senden, self.ereignis, self.emp.setze_modi)
        self.usb = UsbDemodulator()
        self._stop = threading.Event()
        threading.Thread(target=self._foerdern, daemon=True).start()

    def ereignis(self, art, d):
        if art in ("arq", "ping_ack", "nachricht"):
            text = d["nachricht"].status if art == "nachricht" else \
                {k: v for k, v in d.items() if k in ("richtung", "zustand", "stand", "gesamt", "stufe", "bit_s",
                                                     "ruf", "snr_dort", "snr_hier")}
            self.protokoll.append((time.time(), self.name, art, text))
            print(f"  {time.strftime('%H:%M:%S')} {self.name} {art}: {text}", flush=True)

    def _foerdern(self):
        letzte, t_meld = 0, time.time()
        while not self._stop.is_set():
            if time.time() - t_meld > 10:
                b = self.empfang.bloecke
                print(f"  [{self.name}] Empfangsblöcke +{b - letzte} in 10 s, pausiert={self.empfang.pausiert}",
                      flush=True)
                letzte, t_meld = b, time.time()
            for _t, y in self.empfang.kanal.abholen_mit_zeit():
                self.emp.zufuehren(self.usb(y))
            time.sleep(0.05)

    def senden(self, mode, rahmen):
        audio = self.mod.burst(mode, rahmen)
        u, o = funk.belegt(mode)
        von, bis = self.dial + u, self.dial + o
        rate = sendemodul.RATE_SENDEN.get("hackrf", 2_000_000.0)
        durchlass = sendemodul.DURCHLASS_HZ.get("hackrf", 1_750_000.0)
        mitte = sicherheit.sendemitte(von, bis, self.dial + 1_500.0 - sendemodul.ABLAGE_HZ.get("hackrf", -100_000.0),
                                      durchlass, kabeltest=True)
        q = funk.BurstQuelle(audio, rate, self.dial - mitte)
        self.emp.sendet.set()
        t0 = time.time()
        try:
            self.hd.starte_senden(mitte, rate, q, beim_ende=q.fertig.set, belegt_hz=(von, bis), kabeltest=True)
            q.fertig.wait(q.dauer_s + 5)
            time.sleep(0.15)
        except Exception as exc:
            print(f"  [{self.name}] Sendefehler: {exc!r}", flush=True)
            raise
        finally:
            self.hd.stoppe_senden()
            self.emp.sendet.clear()
            print(f"  [{self.name}] TX {mode.name} {time.time() - t0:.2f} s, danach pausiert={self.empfang.pausiert}",
                  flush=True)

    def beenden(self):
        self._stop.set()
        self.empfang.stoppe()


def warten(bedingung, s):
    ende = time.time() + s
    while time.time() < ende and not bedingung():
        time.sleep(0.2)
    return bedingung()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--dial", type=float, default=3_602_500.0)
    ap.add_argument("--protokoll", default="")
    ap.add_argument("--gross", action="store_true", help="Bild mit ≈ 10 kB (viele Bursts und Umschaltungen)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="  LOG %(name)s: %(message)s")
    e = konfiguration.lade()

    def einst(kennung):
        g = e.geraet(kennung) or konfiguration.Geraet(kennung)
        v = dict(g.verstaerkung)
        v["txvga"] = 0                        # Kabeltest: kleinste Sendestufe
        return konfiguration.Geraet(kennung, "empfang+senden", g.name, g.ppm, v)
    log: list = []
    A = Funkstation("A", "DO6SJR", "JO31jf", einst(a.a), a.dial, log)
    B = Funkstation("B", "DL1ABC", "JN58td", einst(a.b), a.dial, log)
    ergebnisse = []
    try:
        time.sleep(1.5)
        t = time.time()
        A.st.ping("DL1ABC")
        ok = warten(lambda: any(x[2] == "ping_ack" for x in log), 40)
        ergebnisse.append(("Ping A→B mit Antwort", ok, time.time() - t))
        from PIL import Image
        b = io.BytesIO()
        groesse = (120, 160, 3) if a.gross else (40, 60, 3)
        Image.fromarray((np.random.default_rng(3).random(groesse) * 255).astype(np.uint8)).save(
            b, "WEBP", quality=50 if a.gross else 40)
        bild = b.getvalue()
        t = time.time()
        n = A.st.nachricht_senden("DL1ABC", "Hallo aus HAM Operator Toolbox, Halbduplex über Kabel", [
            {"name": "test.webp", "type": "image/webp", "data": bild}])
        ok = warten(lambda: n.status in ("transmitted", "failed"), 300) and n.status == "transmitted"
        ein = [m for m in B.st.nachrichten if m.eingehend]
        richtig = bool(ein) and ein[0].attachments and ein[0].attachments[0]["data"] == bild
        ergebnisse.append((f"Nachricht A→B mit Bild ({len(bild)} B)", ok and richtig, time.time() - t))
        if ein:
            t = time.time()
            B.st.gelesen(ein[0])
            ok = warten(lambda: n.gelesen, 300)
            ergebnisse.append(("Lesebestätigung B→A", ok, time.time() - t))
            t = time.time()
            m = B.st.nachricht_senden("DO6SJR", "Antwort von B: alles angekommen")
            ok = warten(lambda: m.status in ("transmitted", "failed"), 300) and m.status == "transmitted" and \
                any(x.body == m.body for x in A.st.nachrichten if x.eingehend)
            ergebnisse.append(("Antwort B→A", ok, time.time() - t))
    finally:
        A.beenden()
        B.beenden()
    print()
    for name, ok, dauer in ergebnisse:
        print(f"{'✓' if ok else '✗'} {name}: {dauer:.0f} s")
    umsch = f"Umschaltungen RX/TX: A {A.hd.umschaltungen}, B {B.hd.umschaltungen}"
    print(umsch)
    if a.protokoll:
        with open(a.protokoll, "a", encoding="utf-8") as fh:
            fh.write("\n| Ablauf | Ergebnis | Dauer s |\n|---|---|---|\n"
                     + "\n".join(f"| {n} | {'✓' if ok else '✗'} | {d:.0f} |" for n, ok, d in ergebnisse)
                     + f"\n\n{umsch}.\n")
    return 0 if all(ok for _n, ok, _d in ergebnisse) and len(ergebnisse) == 4 else 1


if __name__ == "__main__":
    sys.exit(main())
