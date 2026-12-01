#!/usr/bin/env python3
"""Live-Test für Betriebsarten mit Zeitraster (FT8, FT4, Q65, JT65, JT4) mit zwei HackRF One.

Ein HackRF sendet über die App-Kette (`Aussendung`, Mitte bandgerecht), der andere empfängt über
Kanal → SlotSammler → Dekodierer wie in der App. Je Modus eine Aussendung im nächsten erreichbaren Slot.

NUR ÜBER KABEL MIT DÄMPFUNG. Sender TX-VGA 0, Verstärker aus.

    python slot_live.py --tx hackrf:… --rx hackrf:… --dial 2320065000 JT4F JT65C
    python slot_live.py --tx … --rx … --tabelle --kabeltest            # alle Einträge der Bandtabelle
    python slot_live.py --tx … --rx … --tabelle --kabeltest --baender "160 m,6 m"

--kabeltest erlaubt das Senden auf allen Amateurbändern (nur über Kabel, siehe sicherheit.pruefe).

CAT-Transceiver (z. B. Xiegu X6200) als Sender oder Empfänger: Kennung cat:NAME und --cat mit den Einstellungen
(wie im Geräteeintrag, siehe geraete/cat.py). Sendeleistung vorher am Gerät auf das Minimum stellen.

    python slot_live.py --tx hackrf:… --rx cat:X6200 --cat "port=/dev/cu.usbmodem…3,ton_ein=USB Audio Device" \
        --dial 21074000 --kabeltest FT8
    python slot_live.py --tx cat:X6200 --rx hackrf:… --cat "port=…,ton_aus=USB Audio Device" --lna 0 --vga 10 \
        --dial 21074000 --kabeltest FT8
"""

from __future__ import annotations

import argparse
import sys
import threading
import time

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.dienste import baender
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import ablauf
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi.sender import Auftrag, Aussendung


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modi", nargs="*")
    ap.add_argument("--tabelle", action="store_true", help="alle Einträge der Bandtabelle (Vorlage)")
    ap.add_argument("--baender", default="", help="nur diese Bänder (Komma-getrennt)")
    ap.add_argument("--nur-modi", default="", help="nur diese Betriebsarten (Komma-getrennt)")
    ap.add_argument("--kabeltest", action="store_true", help="Senden auf allen Amateurbändern (nur über Kabel!)")
    ap.add_argument("--txvga", type=int, default=0, help="Sendestufe 0 … 47 dB (Verstärker bleibt aus)")
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--protokoll", default="", help="Ergebnisse als Tabelle anhängen (Markdown)")
    ap.add_argument("--mitschnitt", default="", help="Slotdaten (komplexes Basisband, 12 kS/s) hier als .npy ablegen")
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--dial", type=float, default=2_320_065_000)
    ap.add_argument("--audio", type=float, default=1500.0)
    ap.add_argument("--text", default="CQ DO6SJR JO31")
    ap.add_argument("--cat", default="", help="Einstellungen des CAT-Transceivers: schluessel=wert,…")
    ap.add_argument("--bandfilter", action="store_true",
                    help="HackRF mit externem Bandfilter (Haken in den Einstellungen): KW/4 m ohne --kabeltest")
    a = ap.parse_args()
    from hamtoolbox.ui.einstellungen_dialog import verstaerkung_aus
    cat_einst = verstaerkung_aus(a.cat)

    if a.tabelle:
        nur_b = {x.strip() for x in a.baender.split(",") if x.strip()}
        nur_m = {x.strip().upper() for x in a.nur_modi.split(",") if x.strip()}
        plan = [(b.name, b.modus, float(b.dial_hz)) for b in baender.lade_text(baender.vorlage_text())
                if b.lo_hz == 0 and ba.bekannt(b.modus) and 1e6 <= b.dial_hz <= 6e9
                and (not nur_b or b.name in nur_b) and (not nur_m or b.modus.upper() in nur_m)]
    else:
        plan = [("", m, a.dial) for m in a.modi]
    print(f"{len(plan)} Aussendungen geplant", flush=True)
    art_rx, art_tx = a.rx.split(":", 1)[0], a.tx.split(":", 1)[0]
    rx = geraete.erzeuge(a.rx, a.rx_ppm, cat_einst if art_rx == "cat" else {"lna": a.lna, "vga": a.vga})
    tx = geraete.erzeuge(a.tx, a.tx_ppm, cat_einst if art_tx == "cat" else
                         {"txvga": a.txvga, **({"bandfilter": 1} if a.bandfilter else {})})
    rate, abstand = ABSTIMMUNG[art_rx]
    kanal = Kanal(plan[0][2])
    ergebnisse: list[ablauf.SlotErgebnis] = []
    neu = threading.Event()
    dek = ablauf.Dekodierer(lambda e: (ergebnisse.append(e), neu.set()), eigen="DO6SJR")
    if a.mitschnitt:
        import numpy as _np
        _fertig = dek.slot_fertig

        def _mitschneiden(slot):
            _np.save(f"{a.mitschnitt}/slot_{slot.modus}_{int(slot.beginn)}.npy", slot.daten)
            _fertig(slot)
        dek.slot_fertig = _mitschneiden
    dek.f_rx = a.audio
    sammler: list[ablauf.SlotSammler | None] = [None]
    stop = threading.Event()

    def foerdern():
        while not stop.is_set():
            for t, y in kanal.abholen_mit_zeit():
                s = sammler[0]
                if s:
                    s.fuettern(t, y)
            time.sleep(0.1)

    rx.oeffnen()
    threading.Thread(target=foerdern, daemon=True).start()
    erfolg = 0
    zeilen = []
    rx_dial = None
    try:
        for band, modus, dial in plan:
            if dial != rx_dial:
                rx.stoppe_empfang()
                kanal.setze_dial(dial)
                rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
                rx_dial = dial
                time.sleep(1.0)
            audio = 1000.0 if ba.ist_msk(modus) else a.audio
            dek.f_rx = audio
            sammler[0] = ablauf.SlotSammler(modus, dek.slot_fertig)
            periode = ba.periode(modus)
            slot = (int(time.time() // periode) + 1) * periode
            if slot + ba.startversatz(modus) - time.time() < 1.5:
                slot += periode
            auf = Auftrag(a.text, modus, dial, audio, slot, 0.9)
            fertig = threading.Event()
            try:
                verzug = 0.0
                if art_tx == "cat":
                    from hamtoolbox.geraete.cat import VORGABE
                    verzug = float(cat_einst.get("tx_verzug_ms", VORGABE["tx_verzug_ms"])) / 1000.0
                s = Aussendung(tx, art_tx, auf, verzug, beim_ende=lambda _s: fertig.set(), kabeltest=a.kabeltest)
            except sicherheit.SendeSperre as exc:
                print(f"{band} {modus}: gesperrt – {exc}")
                zeilen.append(f"| {band} | {modus} | {dial / 1e6:.4f} | gesperrt | | | |")
                continue
            if a.bandfilter:
                von_s, bis_s = s.belegt_hz
                print(f"  LO {s.mitte_hz / 1e6:.6f} MHz, Spiegel {(2 * s.mitte_hz - bis_s) / 1e6:.6f} … "
                      f"{(2 * s.mitte_hz - von_s) / 1e6:.6f} MHz, Band {sicherheit.amateurband(s.mitte_hz)}", flush=True)
            print(f"{band} {modus}: TX {time.strftime('%H:%M:%S', time.gmtime(slot + ba.startversatz(modus)))} UTC, "
                  f"{ba.dauer(modus):.1f} s, Signal {auf.signal_hz / 1e6:.6f} MHz, Mitte {s.mitte_hz / 1e6:.6f} MHz",
                  flush=True)
            s.starte()
            fertig.wait(periode + 10)
            if s.fehler:
                print("  Fehler:", s.fehler)
            # auf das Ergebnis dieses Slots warten
            ende = time.time() + periode
            while time.time() < ende:
                neu.wait(1)
                neu.clear()
                treffer = [e for e in ergebnisse if e.modus == modus and abs(e.beginn - slot) < 1]
                if treffer:
                    for d in treffer[0].dekodierungen:
                        print(f"  RX {d.snr_db:+4d} dB  DT {d.dt:+.2f}  {d.freq_hz:7.1f} Hz  {d.text}")
                    gut = [d for d in treffer[0].dekodierungen if d.text == a.text]
                    if gut:
                        erfolg += 1
                        d = gut[0]
                        zeilen.append(f"| {band} | {modus} | {dial / 1e6:.4f} | ✓ | {d.snr_db:+d} | {d.dt:+.2f} | "
                                      f"{d.freq_hz - audio:+.0f} |")
                    else:
                        print("  keine passende Dekodierung")
                        zeilen.append(f"| {band} | {modus} | {dial / 1e6:.4f} | ✗ | | | |")
                    break
            else:
                zeilen.append(f"| {band} | {modus} | {dial / 1e6:.4f} | ✗ (kein Ergebnis) | | | |")
    finally:
        stop.set()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        rx.schliessen()
        tx.schliessen()
    print(f"Ergebnis: {erfolg} von {len(plan)} dekodiert")
    if a.protokoll:
        with open(a.protokoll, "a", encoding="utf-8") as fh:
            fh.write("\n| Band | Modus | Dial MHz | Ergebnis | S/N dB | DT s | Ablage Hz |\n|---|---|---|---|---|---|---|\n")
            fh.write("\n".join(zeilen) + f"\n\n{erfolg} von {len(plan)} dekodiert.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
