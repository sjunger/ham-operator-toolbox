#!/usr/bin/env python3
"""PSK31/63/125-, RTTY-, Olivia-, Feld-Hell- und KG-STV-Live-Test mit zwei HackRF One: ein HackRF sendet, der andere empfängt (Kette wie
in der App: Kanal → USB → Modem).

NUR ÜBER KABEL MIT DÄMPFUNG oder im Rahmen der Genehmigung (13/6 cm). Verstärker aus; der Text trägt das
Rufzeichen.

    python klartext_live.py --tx … --rx … --modus PSK31 --dial 2320138000
    python klartext_live.py --tx … --rx … --tabelle --kabeltest            # alle PSK-/RTTY-Einträge
    python klartext_live.py --tx … --rx … --tabelle --kabeltest --baender "20 m,2 m" --nur-modi PSK31

TX-VGA ohne Angabe wie bei den übrigen Live-Tests: 40 bis 2 m, 20 ab 70 cm.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from difflib import SequenceMatcher

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.dienste import baender
from hamtoolbox.dsp.kanal import Kanal, UsbDemodulator
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import betriebsarten as ba
import hamtoolbox.modi.kgstv as kgstv
from hamtoolbox.modi import hell, olivia, psk, rtty
from hamtoolbox.modi.kgstv import modem as kgstv_modem
from hamtoolbox.modi.sender import Auftrag, Aussendung

import geraetewahl  # noqa: E402 – Gerätewahl der Messskripte (HackRF, ESP32, CAT)

TEXT = "CQ CQ de DO6SJR DO6SJR JO31jf pse k"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--modus", default="PSK31")
    ap.add_argument("--dial", type=float, default=2_320_138_000)
    ap.add_argument("--tabelle", action="store_true", help="alle PSK-/RTTY-/Olivia-/Hell-Einträge der Bandtabelle bis 6 GHz (ohne Konverter)")
    ap.add_argument("--baender", default="")
    ap.add_argument("--nur-modi", default="")
    ap.add_argument("--audio", type=float, default=1500.0)
    ap.add_argument("--rx-ablage", type=float, default=0.0, help="Empfänger so viel Hz neben die Sendefrequenz (AFC)")
    ap.add_argument("--text", default=TEXT)
    ap.add_argument("--kabeltest", action="store_true", help="Senden auf allen Amateurbändern (nur über Kabel!)")
    ap.add_argument("--nur-senden", action="store_true", help="nur senden (Empfang durch ein anderes Programm)")
    ap.add_argument("--nur-empfangen", type=float, default=0.0, metavar="S",
                    help="nur so viele Sekunden empfangen (Sender ist ein anderes Programm)")
    ap.add_argument("--ohne-usos", action="store_true",
                    help="RTTY: Unshift on Space aus (Sender ohne neues FIGS nach Leerzeichen, z. B. SDRangel)")
    ap.add_argument("--kgstv-4fsk", action="store_true", help="KG-STV: Daten in 4-FSK statt MSK")
    ap.add_argument("--kgstv-conv", action="store_true", help="KG-STV: Daten mit Faltungscode")
    ap.add_argument("--kgstv-kacheln", type=int, default=40, help="KG-STV: so viele Bildkacheln (von 300) senden")
    ap.add_argument("--txvga", type=int, default=-1)
    ap.add_argument("--lna", type=int, default=24)
    ap.add_argument("--vga", type=int, default=20)
    geraetewahl.optionen(ap)
    a = ap.parse_args()
    if a.tabelle:
        nur_b = {x.strip() for x in a.baender.split(",") if x.strip()}
        nur_m = {x.strip().upper() for x in a.nur_modi.split(",") if x.strip()}
        plan = [(b.name, b.modus, float(b.dial_hz)) for b in baender.lade_text(baender.vorlage_text())
                if (ba.ist_klartext(b.modus) or ba.ist_kgstv(b.modus)) and not b.lo_hz and b.dial_hz < 6e9 and (not nur_b or b.name in nur_b)
                and (not nur_m or b.modus.upper() in nur_m)]
    else:
        plan = [("", a.modus, a.dial)]
    text = psk.normalisieren(a.text)
    rate, abstand = geraetewahl.abstimmung(geraetewahl.art(a.rx))
    rx = None if a.nur_senden else geraetewahl.empfaenger(a)[0]
    if rx:
        rx.oeffnen()
    ergebnisse = []
    try:
        for name, modus, dial in plan:
            txvga = a.txvga if a.txvga >= 0 else (40 if dial < 300e6 else 20)
            tx = None if a.nur_empfangen else geraetewahl.sender(a, txvga)[0]
            soll = rtty.normalisieren(text) if ba.ist_rtty(modus) else (hell.normalisieren(text).strip()
                                                                         if ba.ist_hell(modus) else text)
            spalten: list = []
            kg_fertig: list = []
            if ba.ist_kgstv(modus):
                y, x = np.mgrid[0:240, 0:320]
                testbild = np.stack([(x * 255 // 319), (y * 255 // 239), (((x // 40) + (y // 40)) % 2 * 200)],
                                    axis=-1).astype(np.uint8)
                kg_rahmen = (kgstv.rahmen_bild(testbild, "DO6SJR", 10, a.kgstv_4fsk, a.kgstv_conv, 2)[
                    :2 + a.kgstv_kacheln] + kgstv.rahmen_text("DO6SJR", text, a.kgstv_4fsk, a.kgstv_conv))
                soll = f"DO6SJR {a.kgstv_kacheln} DO6SJR>{text}"
            aus: list[str] = []
            if ba.ist_psk(modus):
                empf = psk.PskEmpfaenger(aus.append, psk.modus_aus_name(modus), a.audio + a.rx_ablage)
            elif ba.ist_kgstv(modus):
                kg_texte: list = []
                sitzung = kgstv.Sitzungsempfang(bei_text=kg_texte.append, bei_ende=kg_fertig.append)
                empf = kgstv_modem.Empfaenger(sitzung.rahmen)
            elif ba.ist_hell(modus):
                empf = hell.HellEmpfaenger(spalten.append, hell.modus_aus_name(modus), a.audio + a.rx_ablage)
            elif ba.ist_olivia(modus):
                empf = olivia.OliviaEmpfaenger(aus.append, olivia.modus_aus_name(modus), a.audio + a.rx_ablage)
            else:
                empf = rtty.RttyEmpfaenger(aus.append, rtty.modus_aus_name(modus), a.audio + a.rx_ablage,
                                           unshift_on_space=not a.ohne_usos)
            kanal = Kanal(dial)
            usb = UsbDemodulator()
            stop = threading.Event()

            def foerdern():
                while not stop.is_set():
                    for _t, y in kanal.abholen_mit_zeit():
                        empf.zufuehren(usb(y))
                    time.sleep(0.05)

            fd = None
            if rx:
                rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
                fd = threading.Thread(target=foerdern, daemon=True)
                fd.start()
                time.sleep(1.5)
            fehler = ""
            if tx:
                fertig = threading.Event()
                inhalt = kgstv.vorbereiten(kg_rahmen) if ba.ist_kgstv(modus) else soll
                s = Aussendung(tx, geraetewahl.art(a.tx), Auftrag(inhalt, modus, dial, 0.0 if ba.ist_kgstv(modus) else a.audio,
                                                     time.time() + 1.3),
                               beim_ende=lambda _s: fertig.set(), kabeltest=a.kabeltest)
                print(f"TX {time.strftime('%H:%M:%S', time.gmtime())} {name or ''} {modus} "
                      f"{(dial + a.audio) / 1e6:.6f} MHz, TX-VGA {txvga}, {s.wellenform.dauer:.0f} s", flush=True)
                s.starte()
                fertig.wait(120)
                fehler = s.fehler
                tx.schliessen()
            else:
                print(f"RX {time.strftime('%H:%M:%S', time.gmtime())} {modus} {(dial + a.audio) / 1e6:.6f} MHz, "
                      f"{a.nur_empfangen:.0f} s", flush=True)
                time.sleep(a.nur_empfangen)
            if not rx:
                print("gesendet")
                continue
            time.sleep(1.0)
            stop.set()
            fd.join(2)
            rx.stoppe_empfang()
            if ba.ist_kgstv(modus):
                b = kg_fertig[0] if kg_fertig else sitzung.aktuell
                empfangen = f"{b.rufzeichen} {b.kacheln} {' '.join(kg_texte)}".strip()
            elif ba.ist_hell(modus):
                empfangen = hell.lesen(np.array(spalten))
            else:
                empfangen = "".join(aus).strip()
            guete = SequenceMatcher(None, soll.upper(), empfangen.upper()).ratio()
            ok = soll.upper() in empfangen.upper()
            z = getattr(empf, "zustand", None)
            if ba.ist_kgstv(modus):
                info = f", Ablage {empf.ablage_hz:+.1f} Hz"
            else:
                info = f", Frequenz {z.freq_hz:.1f} Hz, Güte {z.qualitaet:.2f}" if z else f", {len(spalten)} Spalten"
            print(f"  RX {empfangen!r}\n  {'✓' if ok else '✗'} Übereinstimmung {guete:.0%}{info}"
                  f"{'  Fehler: ' + fehler if fehler else ''}", flush=True)
            ergebnisse.append((name, modus, dial, ok, guete))
            time.sleep(0.5)
    finally:
        if rx:
            rx.stoppe_empfang()
            rx.schliessen()
    print(f"Ergebnis: {sum(e[3] for e in ergebnisse)} von {len(ergebnisse)} fehlerfrei")
    for name, modus, dial, ok, guete in ergebnisse:
        print(f"  {'✓' if ok else '✗'} {name:7} {modus:8} {dial / 1e6:12.6f} MHz  {guete:.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
