#!/usr/bin/env python3
"""AX.25-Verbindung live über Kabel, jede Seite Halbduplex an einem HackRF (wie V14): Empfang → Kanal → AFSK- bzw.
G3RUH-Empfänger → Verbindung; Senden über `Halbduplex` (Empfang pausiert, Wellenform der App, Empfang fortgesetzt).
Ablauf: A verbindet mit B, A schickt Text, B antwortet, A trennt.

NUR ÜBER KABEL MIT DÄMPFUNG (Kabeltest-Freigabe). Geräteeinstellungen (ppm, LNA, VGA) aus den Einstellungen der App.

    python packet_verbindung_live.py --a hackrf:… --b hackrf:… [--baud 1200 --frequenz 144.8 | --baud 9600 --frequenz 430.675]
"""

from __future__ import annotations

import argparse
import queue
import sys
import threading
import time

import numpy as np

from hamtoolbox.dienste import konfiguration
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.empfang import Empfang
from hamtoolbox.geraete import sicherheit
from hamtoolbox.geraete.halbduplex import Halbduplex
from hamtoolbox.modi import packet
from hamtoolbox.modi import sender as sendemodul
from hamtoolbox.modi.packet import afsk, g3ruh
from hamtoolbox.modi.packet import verbindung as vb

_VORBEREITEN = threading.Lock()          # packet.vorbereiten hält nur eine Aussendung vor


class WellenQuelle:
    """Sendequelle für `geraet.starte_senden` aus einer Wellenform der App."""

    VOR_S, NACH_S = 0.05, 0.4               # Stille davor und danach: der Gerätepuffer muss leerlaufen

    def __init__(self, w: sendemodul.Wellenform):
        self.w = w
        self._k = -int(self.VOR_S * w.rate)
        self._ende = w.n + int(self.NACH_S * w.rate)
        self.fertig = threading.Event()
        self.dauer_s = w.dauer + self.VOR_S + self.NACH_S

    def __call__(self, n: int) -> np.ndarray | None:
        if self._k >= self._ende:
            return None                       # fertig meldet das Gerät (beim_ende), wenn alles hinaus ist
        y = self.w.abschnitt(self._k, n)
        self._k += n
        return y

    def beenden(self) -> None:
        self._k = self._ende


class Station:
    def __init__(self, name: str, ruf: str, einst, dial: float, modus: str, t1: float):
        self.name, self.dial, self.modus = name, dial, modus
        self.empfang = Empfang()
        self.empfang.starte(einst, dial)
        self.hd = Halbduplex(self.empfang)
        self.lock = threading.RLock()
        self.raus: queue.Queue = queue.Queue()
        self.text = bytearray()
        self.meldungen: list[str] = []
        self.gesendet = {"I": 0, "RR": 0, "REJ": 0, "SABM": 0, "UA": 0, "DISC": 0, "DM": 0}
        self.v = vb.Verbindung(ruf, self.raus.put, self.text.extend, self._meldung,
                               vb.Einstellung(t1_s=t1, n2=10, maxframe=4, paclen=128))
        if packet.ist_9600(modus):
            self.kanal = Kanal(dial, 48_000, 12_000)
            self.empfang.beobachter.append(self.kanal.verarbeite)
            self.emp = g3ruh.G3ruhEmpfaenger(self._rahmen)
        else:
            self.kanal = self.empfang.kanal
            self.emp = afsk.AfskEmpfaenger(self._rahmen)
        self._stop = threading.Event()
        for f in (self._foerdern, self._senden, self._takt):
            threading.Thread(target=f, daemon=True).start()

    def _meldung(self, t: str) -> None:
        self.meldungen.append(t)
        print(f"  {time.strftime('%H:%M:%S')} {self.name}: {t}", flush=True)

    def _rahmen(self, r) -> None:
        print(f"  [{self.name}] RX {r.quelle}>{r.ziel} {vb.beschreibung(r)}", flush=True)
        with self.lock:
            self.v.empfangen(r)

    def _foerdern(self) -> None:
        t_meld, n = time.time(), 0
        while not self._stop.is_set():
            for _t, y in self.kanal.abholen_mit_zeit():
                self.emp.zufuehren(y)
                n += len(y)
            if time.time() - t_meld > 10:
                print(f"  [{self.name}] Kanal +{n} Samples in 10 s, Blöcke {self.empfang.bloecke}, "
                      f"pausiert={self.empfang.pausiert}, Pegel {getattr(self.emp, 'pegel', 0):.2f}", flush=True)
                t_meld, n = time.time(), 0
            time.sleep(0.05)

    def _takt(self) -> None:
        while not self._stop.is_set():
            with self.lock:
                self.v.takt()
            time.sleep(0.25)

    def _senden(self) -> None:
        while not self._stop.is_set():
            try:
                rahmen = list(self.raus.get(timeout=0.2))
            except queue.Empty:
                continue
            time.sleep(0.3)                                   # Quittungen bündeln
            while not self.raus.empty():
                rahmen += self.raus.get_nowait()
            for r in rahmen:
                a = vb.art(r.steuer)
                self.gesendet[a] = self.gesendet.get(a, 0) + 1
            rate = sendemodul.RATE_SENDEN["hackrf"]
            bw = packet.bandbreite(self.modus)
            von, bis = self.dial - bw / 2, self.dial + bw / 2
            mitte = sicherheit.sendemitte(von, bis, self.dial - sendemodul.ABLAGE_HZ.get("hackrf", -100_000.0),
                                          sendemodul.DURCHLASS_HZ["hackrf"], kabeltest=True)
            with _VORBEREITEN:
                text = packet.vorbereiten(rahmen, self.modus)
                w = sendemodul.Wellenform(sendemodul.Auftrag(text, self.modus, self.dial, 0.0, 0.0), rate,
                                          self.dial - mitte)
            q = WellenQuelle(w)
            t0 = time.time()
            try:
                self.hd.starte_senden(mitte, rate, q, beim_ende=q.fertig.set, belegt_hz=(von, bis), kabeltest=True)
                q.fertig.wait(q.dauer_s + 5)
            finally:
                self.hd.stoppe_senden()
            print(f"  [{self.name}] TX {', '.join(vb.beschreibung(r) for r in rahmen)} ({time.time() - t0:.1f} s)",
                  flush=True)

    def beenden(self) -> None:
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
    ap.add_argument("--baud", type=int, default=1200, choices=(1200, 9600))
    ap.add_argument("--frequenz", type=float, default=144.8)
    ap.add_argument("--txvga", type=int, default=40)
    ap.add_argument("--aufbau", type=float, default=90.0, help="Sekunden für den Verbindungsaufbau")
    a = ap.parse_args()
    e = konfiguration.lade()

    def einst(kennung):
        g = e.geraet(kennung) or konfiguration.Geraet(kennung)
        v = dict(g.verstaerkung)
        v["txvga"] = a.txvga
        return konfiguration.Geraet(kennung, "empfang+senden", g.name, g.ppm, v)
    modus = packet.MODUS_9600 if a.baud == 9600 else packet.MODUS
    t1 = 6.0 if a.baud == 9600 else 12.0
    dial = a.frequenz * 1e6
    A = Station("A", "DO6SJR-1", einst(a.a), dial, modus, t1)
    B = Station("B", "DL1ABC", einst(a.b), dial, modus, t1)
    B.v.annehmen = True
    text_a = ("Hallo Bernd, hier ist HAM Operator Toolbox mit einer AX.25-Verbindung ueber Kabel. " * 8).encode()
    text_b = b"Danke, alles angekommen. 73 de DL1ABC\r"
    ergebnisse = []
    try:
        time.sleep(1.5)
        t = time.time()
        with A.lock:
            A.v.verbinden("DL1ABC")
        ok = warten(lambda: A.v.zustand == vb.VERBUNDEN and B.v.zustand == vb.VERBUNDEN, a.aufbau)
        ergebnisse.append(("Verbindungsaufbau A→B", ok, time.time() - t))
        if ok:
            t = time.time()
            with A.lock:
                A.v.schreiben(text_a)
            ok = warten(lambda: bytes(B.text) == text_a and A.v.unquittiert == 0, 240)
            ergebnisse.append((f"Text A→B ({len(text_a)} B)", ok, time.time() - t))
            t = time.time()
            with B.lock:
                B.v.schreiben(text_b)
            ok = warten(lambda: bytes(A.text) == text_b and B.v.unquittiert == 0, 120)
            ergebnisse.append((f"Antwort B→A ({len(text_b)} B)", ok, time.time() - t))
            t = time.time()
            with A.lock:
                A.v.trennen()
            ok = warten(lambda: A.v.zustand == vb.GETRENNT and B.v.zustand == vb.GETRENNT, 90)
            ergebnisse.append(("Abbau", ok, time.time() - t))
    finally:
        time.sleep(1)
        A.beenden()
        B.beenden()
    print()
    print(f"| Ablauf ({a.baud} Bd, {a.frequenz:.3f} MHz) | Ergebnis | Dauer s |")
    print("|---|---|---|")
    for name, ok, d in ergebnisse:
        print(f"| {name} | {'✓' if ok else '✗'} | {d:.0f} |")
    print(f"\nGesendet A: {A.gesendet}, Umschaltungen {A.hd.umschaltungen}")
    print(f"Gesendet B: {B.gesendet}, Umschaltungen {B.hd.umschaltungen}")
    return 0 if ergebnisse and all(ok for _, ok, _ in ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
