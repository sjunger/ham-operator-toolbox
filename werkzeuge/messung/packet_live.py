#!/usr/bin/env python3
"""Packet Radio live mit zwei HackRF: AX.25-UI-Rahmen (AFSK 1200 über FM) → HackRF → Kabel → HackRF → Kanal der
App → FM/AFSK-Empfänger. Wahlweise geht das demodulierte FM-Audio als WAV an Direwolf (`atest`) zur Gegenprobe.

NUR ÜBER KABEL MIT DÄMPFUNG (Kabeltest-Freigabe). Verstärker aus.

    python packet_live.py --tx hackrf:… --rx hackrf:… --frequenz 144.8 --anzahl 10 --txvga 40 --wav aufnahme.wav
    python packet_live.py --tx hackrf:… --rx hackrf:… --baud 9600 --frequenz 430.675 --anzahl 10
    python packet_live.py --tx hackrf:… --rx hackrf:… --lora --frequenz 433.775 --anzahl 6     (LoRa APRS)
    python packet_live.py --tx cat:X6200 --rx hackrf:… --cat "…" --baud 300 --frequenz 14.0996 --anzahl 1
                                                                       (KW-Packet 300 Bd, Töne 1600/1800 Hz in USB)
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
import wave

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.dsp.kanal import Kanal
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import packet
from hamtoolbox.modi.packet import afsk, aprs, ax25, g3ruh, lora
from hamtoolbox.modi.sender import Auftrag, Aussendung

import geraetewahl  # noqa: E402 – Gerätewahl der Messskripte (HackRF, ESP32, CAT)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=40)
    ap.add_argument("--lna", type=int, default=24)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--frequenz", type=float, default=144.8, help="Kanalmitte in MHz")
    ap.add_argument("--anzahl", type=int, default=10, help="Rahmen (je eine Aussendung)")
    ap.add_argument("--rufzeichen", default="DO6SJR-7")
    ap.add_argument("--locator", default="JO31jf")
    ap.add_argument("--wav", default="", help="demoduliertes FM-Audio (12 kHz) für Direwolf speichern")
    ap.add_argument("--baud", type=int, default=1200, choices=(300, 1200, 9600),
                    help="9600: G3RUH, Breitkanal 48 kS/s; 300: Kurzwelle, AFSK in USB (Dial = USB-Dial)")
    ap.add_argument("--lora", action="store_true", help="LoRa APRS (SF 12, 125 kHz), Breitkanal 250 kS/s")
    geraetewahl.optionen(ap)
    a = ap.parse_args()

    dial = a.frequenz * 1e6
    rate, abstand = geraetewahl.abstimmung(geraetewahl.art(a.rx))
    rx = geraetewahl.empfaenger(a)[0]
    neun = a.baud == 9600
    kw = a.baud == 300
    modus = packet.MODUS_LORA if a.lora else packet.MODUS_9600 if neun else packet.MODUS_KW if kw else packet.MODUS
    kanal = Kanal(dial, lora.RATE_EMPFANG, 75_000) if a.lora else Kanal(dial, 48_000, 12_000) if neun else Kanal(dial)
    gef: list[ax25.Rahmen] = []
    emp = lora.LoraAprsEmpfaenger(gef.append) if a.lora else \
        g3ruh.G3ruhEmpfaenger(gef.append) if neun else \
        afsk.AfskEmpfaenger(gef.append, fm=False, p=packet.parameter(modus)) if kw else afsk.AfskEmpfaenger(gef.append)
    from hamtoolbox.dsp.kanal import UsbDemodulator
    usb = UsbDemodulator() if kw else None
    audio: list[np.ndarray] = []
    vorher = [np.complex64(1)]
    stop = threading.Event()

    def foerdern() -> None:
        while not stop.is_set():
            for _t, y in kanal.abholen_mit_zeit():
                emp.zufuehren(usb(y) if usb else y)
                if a.wav and not neun and not a.lora and not kw:
                    z = np.concatenate([vorher, y])
                    vorher[0] = z[-1]
                    audio.append(np.angle(z[1:] * np.conj(z[:-1])) * (afsk.RATE / (2 * np.pi * afsk.HUB_HZ)))
            time.sleep(0.05)

    lat, lon = aprs.locator_mitte(a.locator)
    soll = []
    rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate, kanal.verarbeite)
    fd = threading.Thread(target=foerdern, daemon=True)
    fd.start()
    time.sleep(1.5)
    try:
        for i in range(a.anzahl):
            info = aprs.position(lat, lon, f"HAM Operator Toolbox Test {i + 1:02d}") if i % 2 == 0 else \
                aprs.nachricht("DL1ABC", f"Packet Test {i + 1:02d}", str(i + 1))
            r = ax25.ui_rahmen(a.rufzeichen, aprs.TOCALL, "WIDE1-1", info)
            soll.append(r.kodieren())
            tx = geraetewahl.sender(a)[0]
            fertig = threading.Event()
            s = Aussendung(tx, geraetewahl.art(a.tx), Auftrag(packet.vorbereiten([r], modus), modus, dial, 0.0, time.time() + 1.3),
                           beim_ende=lambda _s: fertig.set(), kabeltest=True)
            art = 'LoRa' if a.lora else f'USB {a.baud} Bd' if kw else f'FM {a.baud} Bd'
            print(f"TX {i + 1:2d} {dial / 1e6:.4f} MHz {art}, {s.wellenform.dauer:.2f} s: {r.text()}", flush=True)
            s.starte()
            fertig.wait(60)
            if hasattr(tx, "alc"):
                print(f"   Transceiver beim Senden: ALC {tx.alc}, SWR {tx.swr}", flush=True)
            if s.fehler:
                print("   Fehler:", s.fehler, flush=True)
            tx.schliessen()
            time.sleep(0.8)
    finally:
        time.sleep(1.0)
        stop.set()
        fd.join(2)
        rx.stoppe_empfang()
        rx.schliessen()
    erhalten = {g.kodieren() for g in gef}
    ok = sum(1 for d in soll if d in erhalten)
    for g in gef:
        print("RX", g.text())
    print(f"Ergebnis: {'✓' if ok == len(soll) else '✗'} {ok} von {len(soll)} Rahmen fehlerfrei empfangen "
          + (f"(S/N zuletzt {emp.zuletzt[1]:.1f} dB, Ablage {emp.zuletzt[2]:+.0f} Hz, CRC-Fehler {emp.verworfen})"
             if a.lora and emp.zuletzt else "" if a.lora else f"(Pegel {emp.pegel:.2f})"))
    if a.wav and audio:
        x = np.concatenate(audio)
        with wave.open(a.wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(afsk.RATE)
            w.writeframes((np.clip(x * 0.5, -1, 1) * 32767).astype("<i2").tobytes())
        print("Audio gespeichert:", a.wav)
    return 0 if ok == len(soll) else 1


if __name__ == "__main__":
    sys.exit(main())
