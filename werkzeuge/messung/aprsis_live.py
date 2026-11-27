#!/usr/bin/env python3
"""APRS-IS live: je eine Positionsmeldung über Kabel empfangen und wie in der App an APRS-IS weitergeben.

1. iGate: LoRa-APRS-Position (433,775 MHz) → HackRF → Kabel → HackRF → Breitkanal → LoraAprsEmpfaenger →
   `aprsis.igate_zeile` (qAR) → APRS-IS
2. JS8: „@APRSIS GRID <Locator>“ (20 m, Normal) → Kabel → SlotSammler → libjs8c → Protokoll → `aprsis.js8_zeile`
   (APJ8CL, qAS) → APRS-IS

Eine zweite, nur lesende Verbindung (Filter b/<Rufzeichen>*) prüft, dass beide Meldungen im Netz ankommen.
Die Meldungen sind öffentlich (aprs.fi, aprs.world). NUR ÜBER KABEL MIT DÄMPFUNG.

    python aprsis_live.py --tx hackrf:… --rx hackrf:… --rufzeichen DO6SJR --locator JO31jf
"""

from __future__ import annotations

import argparse
import socket
import threading
import time

from hamtoolbox import __version__, geraete
from hamtoolbox.dienste import aprsis
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import ablauf, packet
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.js8 import modem, protokoll as p
from hamtoolbox.modi.packet import aprs, ax25, lora
from hamtoolbox.modi.sender import Auftrag, Aussendung


def kontrolle(ruf: str, gesehen: list, stop: threading.Event) -> None:
    s = socket.create_connection(("rotate.aprs2.net", 14580), timeout=20)
    s.sendall(f"user {ruf}-1 pass -1 vers HAM-Operator-Toolbox-Kontrolle {__version__} filter b/{ruf}*\r\n".encode())
    s.settimeout(1)
    rest = b""
    while not stop.is_set():
        try:
            d = s.recv(4096)
        except socket.timeout:
            continue
        if not d:
            break
        rest += d
        *z, rest = rest.split(b"\n")
        for x in z:
            t = x.decode("latin-1").strip()
            if t and not t.startswith("#"):
                print("  im Netz:", t, flush=True)
                gesehen.append(t)
    s.close()


def senden(tx_kennung, ppm, txvga, auftrag) -> None:
    tx = geraete.erzeuge(tx_kennung, ppm, {"txvga": txvga})
    fertig = threading.Event()
    s = Aussendung(tx, "hackrf", auftrag, beim_ende=lambda _s: fertig.set(), kabeltest=True)
    s.starte()
    fertig.wait(60)
    tx.schliessen()


def gleich(z: str, g: str) -> bool:
    """Gleiche Meldung: Absender und Inhalt. Den Pfad schreibt der Server um (Absender = angemeldetes Rufzeichen:
    „TCPIP*,qAC“ statt „qAS“)."""
    return z.split(">", 1)[0] == g.split(">", 1)[0] and z.split(":", 1)[1] == g.split(":", 1)[1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--rufzeichen", required=True)
    ap.add_argument("--locator", required=True)
    ap.add_argument("--nur", default="igate,js8")
    a = ap.parse_args()
    ruf = a.rufzeichen.upper()
    nur = {x.strip() for x in a.nur.split(",")}
    gesehen: list[str] = []
    stop = threading.Event()
    threading.Thread(target=kontrolle, args=(ruf, gesehen, stop), daemon=True).start()
    zust: list[str] = []
    gate = aprsis.AprsIs(aprsis.STANDARD, ruf, lambda t: (zust.append(t), print("APRS-IS:", t, flush=True)),
                         __version__)
    gate.starten()
    rate, abstand = ABSTIMMUNG["hackrf"]
    ergebnis = {}
    try:
        ende = time.time() + 20
        while not any("Verbunden" in z for z in zust) and time.time() < ende:
            time.sleep(0.2)
        if "igate" in nur:
            dial = 433_775_000.0
            kanal = Kanal(dial, lora.RATE_EMPFANG, 75_000)
            zeilen: list[str] = []

            def gehoert(r):
                z = aprsis.igate_zeile(r.text(), ruf)
                print("  RX", r.text(), "→", z, flush=True)
                if z and gate.senden(z):
                    zeilen.append(z)
            emp = lora.LoraAprsEmpfaenger(gehoert)
            rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": 24, "vga": 20})
            rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
            halt = threading.Event()

            def foerdern():
                while not halt.is_set():
                    for _t, y in kanal.abholen_mit_zeit():
                        emp.zufuehren(y)
                    time.sleep(0.05)
            threading.Thread(target=foerdern, daemon=True).start()
            time.sleep(1.5)
            lat, lon = aprs.locator_mitte(a.locator)
            r = ax25.ui_rahmen(f"{ruf}-7", aprs.TOCALL, "WIDE1-1",
                               aprs.position(lat, lon, "HAM Operator Toolbox LoRa iGate Test"))
            print("TX LoRa", r.text(), flush=True)
            senden(a.tx, a.tx_ppm, 40, Auftrag(packet.vorbereiten([r], packet.MODUS_LORA), packet.MODUS_LORA,
                                                dial, 0.0, time.time() + 1.3))
            time.sleep(2.0)
            halt.set()
            rx.stoppe_empfang()
            rx.schliessen()
            ergebnis["igate"] = zeilen[0] if zeilen else None
        if "js8" in nur:
            dial = 14_078_000.0
            kanal = Kanal(dial)
            ev: list = []
            empf = p.Protokoll("DL0TST", "JO62", p.Js8Einstellung(submodus="Normal"), p.Postfach(None))
            lock = threading.Lock()

            def slot_fertig(slot):
                erg = modem.dekodiere(ablauf.entzerren(slot.daten, 0.0, 0.0), "Normal", 200, 3000, 1500)
                print(f"  Periode {time.strftime('%H:%M:%S', time.gmtime(slot.beginn))}: {len(erg)} dekodiert",
                      flush=True)
                with lock:
                    for d in erg:
                        print(f"  RX JS8 {d.snr_db:+d} dB {d.rahmen}:{d.typ}", flush=True)
                        empf.empfangen(d.rahmen, d.typ, d.snr_db, d.freq_hz, d.dt, "Normal", dial, d.guete)
                    ev.extend(empf.verarbeiten())
            sammler = ablauf.SlotSammler("JS8-Normal", slot_fertig)
            rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": 16, "vga": 20})
            rx.oeffnen()
            rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
            halt = threading.Event()

            def foerdern_js8():
                while not halt.is_set():
                    for t, y in kanal.abholen_mit_zeit():
                        sammler.fuettern(t, y)
                    time.sleep(0.1)
            threading.Thread(target=foerdern_js8, daemon=True).start()
            time.sleep(1.0)
            sf = p.Sendefolge(ruf, a.locator[:4].upper(), p.Js8Einstellung(submodus="Normal"))
            sf.einreihen(p.Aussendung(f"@APRSIS GRID {a.locator.upper()}"))
            periode, start = ba.periode("JS8-Normal"), ba.startversatz("JS8-Normal")
            slot = (int(time.time() // periode) + 1) * periode
            if slot + start - time.time() < 1.5:
                slot += periode
            while (x := sf.naechster()):
                rahmen, klartext, _ = x
                print(f"TX JS8 {klartext!r}", flush=True)
                senden(a.tx, a.tx_ppm, 0, Auftrag(f"{rahmen.text}:{rahmen.art}", "JS8-Normal", dial, 1500.0, slot, 0.9))
                slot += periode
            time.sleep(periode + 3)
            with lock:
                ev.extend(empf.verarbeiten())
            halt.set()
            rx.stoppe_empfang()
            rx.schliessen()
            zeile = None
            for e in ev:
                b = e.befehl
                if e.art == "gerichtet" and b is not None and b.an == "@APRSIS":
                    zeile = aprsis.js8_zeile(b.von, b.befehl, b.text, ruf)
                    print("  JS8 →", zeile, flush=True)
                    gate.senden(zeile)
                    break
            ergebnis["js8"] = zeile
        ende = time.time() + 30
        while time.time() < ende and not all(any(gleich(z, g) for g in gesehen) for z in ergebnis.values() if z):
            time.sleep(0.5)
    finally:
        gate.stoppen()
        stop.set()
    alles = True
    for k, z in ergebnis.items():
        im_netz = bool(z) and any(gleich(z, g) for g in gesehen)
        alles &= im_netz
        print(f"{k}: {'✓' if im_netz else '✗'} {z}")
    print("Ergebnis:", "✓" if alles else "✗")
    return 0 if alles else 1


if __name__ == "__main__":
    raise SystemExit(main())
