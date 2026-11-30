#!/usr/bin/env python3
"""Live-Test JS8 mit zwei HackRF One: mehrteilige Nachricht senden, empfangen, zusammensetzen, Antwort prüfen.

Ein HackRF sendet über die App-Kette (Sendefolge → `Aussendung`, ein Rahmen je Periode), der andere empfängt über
Kanal → SlotSammler → libjs8c → Protokoll wie in der App. Je Submodus und Band:
  1. „<RX> SNR?“ (ein Rahmen)          → beim Empfänger Antwort „<TX> SNR …“
  2. „<RX> MSG <Text>“ (mehrere Rahmen mit Prüfsumme) → Nachricht im Postfach, Antwort „<TX> ACK“

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA 0, Verstärker aus.

    python js8_live.py --tx hackrf:… --rx hackrf:… --kabeltest
    python js8_live.py --tx … --rx … --kabeltest --submodi Normal,Turbo --baender "20 m,2 m"
"""

from __future__ import annotations

import argparse
import threading
import time

from hamtoolbox import geraete
from hamtoolbox.dienste import baender
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import ablauf
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.js8 import modem, protokoll as p
from hamtoolbox.modi.sender import Auftrag, Aussendung

import geraetewahl  # noqa: E402 – Gerätewahl der Messskripte (HackRF, ESP32, CAT)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--kabeltest", action="store_true", help="Senden auf allen Amateurbändern (nur über Kabel!)")
    ap.add_argument("--submodi", default="Normal,Fast,Turbo,Slow")
    ap.add_argument("--baender", default="20 m")
    ap.add_argument("--audio", type=float, default=1500.0)
    ap.add_argument("--von", default="DO6SJR")
    ap.add_argument("--an", default="DL0TST")
    ap.add_argument("--text", default="HELLO FROM HAM TOOLBOX 73")
    ap.add_argument("--protokoll", default="")
    ap.add_argument("--nur-snr", action="store_true", help="nur „SNR?“ senden (ein Rahmen), keine Nachricht")
    geraetewahl.optionen(ap)
    a = ap.parse_args()

    nur_b = {x.strip() for x in a.baender.split(",") if x.strip()}
    plan = [(b.name, float(b.dial_hz)) for b in baender.lade_text(baender.vorlage_text())
            if b.modus == "JS8" and b.name in nur_b]
    submodi = [x.strip() for x in a.submodi.split(",") if x.strip()]
    rx = geraetewahl.empfaenger(a)[0]
    tx = geraetewahl.sender(a)[0]
    rate, abstand = geraetewahl.abstimmung(geraetewahl.art(a.rx))
    kanal = Kanal(plan[0][1])
    sammler: list[ablauf.SlotSammler | None] = [None]
    stop = threading.Event()
    dekodiert: list = []
    neu = threading.Event()
    lock = threading.Lock()

    def foerdern():
        while not stop.is_set():
            for t, y in kanal.abholen_mit_zeit():
                s = sammler[0]
                if s:
                    s.fuettern(t, y)
            time.sleep(0.1)

    def slot_fertig(slot):
        sm = ba.js8_submodus(slot.modus)
        erg = modem.dekodiere(ablauf.entzerren(slot.daten, 0.0, 0.0), sm, 200, 3000, int(a.audio))
        with lock:
            dekodiert.append((slot.beginn, sm, erg))
        neu.set()

    rx.oeffnen()
    threading.Thread(target=foerdern, daemon=True).start()
    zeilen, gut, gesamt = [], 0, 0
    rx_dial = None
    try:
        for band, dial in plan:
            if dial != rx_dial:
                rx.stoppe_empfang()
                kanal.setze_dial(dial)
                rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
                rx_dial = dial
                time.sleep(1.0)
            for sm in submodi:
                modus = f"JS8-{sm}"
                einst_tx = p.Js8Einstellung(submodus=sm)
                empf = p.Protokoll(a.an, "JO62", p.Js8Einstellung(submodus=sm, autoantwort=True), p.Postfach(None))
                texte = (f"{a.an} SNR?",) if a.nur_snr else (f"{a.an} SNR?", f"{a.an} MSG {a.text}")
                for text in texte:
                    gesamt += 1
                    sf = p.Sendefolge(a.von, "JO31", einst_tx)
                    sf.einreihen(p.Aussendung(text))
                    sammler[0] = ablauf.SlotSammler(modus, slot_fertig)
                    with lock:
                        dekodiert.clear()
                    periode, start = ba.periode(modus), ba.startversatz(modus)
                    slot = (int(time.time() // periode) + 1) * periode
                    if slot + start - time.time() < 1.5:
                        slot += periode
                    gesendet = []
                    while (x := sf.naechster()):
                        rahmen, klartext, _ = x
                        auf = Auftrag(f"{rahmen.text}:{rahmen.art}", modus, dial, a.audio, slot, 0.9)
                        fertig = threading.Event()
                        try:
                            s = Aussendung(tx, geraetewahl.art(a.tx), auf, beim_ende=lambda _s: fertig.set(),
                                           kabeltest=a.kabeltest)
                        except sicherheit.SendeSperre as exc:
                            print(f"{band} {sm}: gesperrt – {exc}")
                            break
                        print(f"{band} {sm}: TX {time.strftime('%H:%M:%S', time.gmtime(slot + start))} "
                              f"{rahmen.text}:{rahmen.art}  {klartext!r}", flush=True)
                        s.starte()
                        fertig.wait(periode + 10)
                        if s.fehler:
                            print("  Fehler:", s.fehler)
                        gesendet.append((slot, rahmen))
                        slot += periode
                    if not gesendet:
                        zeilen.append(f"| {band} | {sm} | {text} | gesperrt | | | ✗ |")
                        continue
                    # auf die Dekodierung des letzten Rahmens warten
                    ende = time.time() + periode + 3
                    while time.time() < ende:
                        neu.wait(1)
                        neu.clear()
                        with lock:
                            if any(abs(b - gesendet[-1][0]) < 1 for b, _, _ in dekodiert):
                                break
                    ev, empfangen, snr = [], 0, []
                    with lock:
                        liste = sorted(dekodiert, key=lambda x: x[0])
                    for beginn, sm_, erg in liste:
                        for d in erg:
                            if any(d.rahmen == r.text for _, r in gesendet):
                                empfangen += 1
                                snr.append(d.snr_db)
                                print(f"  RX {d.snr_db:+4d} dB  DT {d.dt:+.2f}  {d.freq_hz:7.1f} Hz  {d.rahmen}:{d.typ}")
                            empf.empfangen(d.rahmen, d.typ, d.snr_db, d.freq_hz, d.dt, sm_, dial, d.guete)
                        ev += empf.verarbeiten()
                    time.sleep(1.1)
                    ev += empf.verarbeiten()
                    antworten = [e.text for e in ev if e.art == "antwort"]
                    postfach = [e.text for e in ev if e.art == "postfach"]
                    erwartet = f"{a.von} ACK" if "MSG" in text else f"{a.von} SNR"
                    ok = empfangen == len(gesendet) and any(x.startswith(erwartet) for x in antworten)
                    if "MSG" in text:
                        ok = ok and bool(postfach) and empf.postfach.eintraege[-1]["params"].get("TEXT") == a.text
                    gut += ok
                    print(f"  {'✓' if ok else '✗'} {empfangen}/{len(gesendet)} Rahmen, Antwort {antworten}"
                          + (f", Postfach {postfach}" if postfach else ""), flush=True)
                    zeilen.append(f"| {band} | {sm} | {text} | {empfangen}/{len(gesendet)} | "
                                  f"{min(snr) if snr else ''} | {'; '.join(antworten)} | {'✓' if ok else '✗'} |")
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    print(f"Ergebnis: {gut} von {gesamt} Abläufen vollständig")
    if a.protokoll:
        with open(a.protokoll, "a", encoding="utf-8") as fh:
            fh.write("\n| Band | Submodus | Gesendet | Rahmen | S/N dB (min) | Antwort beim Empfänger | ✓ |\n"
                     "|---|---|---|---|---|---|---|\n" + "\n".join(zeilen) + f"\n\n{gut} von {gesamt} vollständig.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
