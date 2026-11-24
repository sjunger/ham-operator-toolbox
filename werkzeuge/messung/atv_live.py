#!/usr/bin/env python3
"""AM-/FM-ATV live mit zwei HackRF: ffmpeg-Testbild mit Rufzeichen → PAL-FBAS → Modulator → HackRF → Kabel →
HackRF → Empfänger der App (`modi/atv/betrieb.AtvEmpfang`) in Echtzeit; jede Sekunde eine Zeile mit Pegel,
Halbbildern und Bildern, am Ende das letzte Bild als PNG.

NUR ÜBER KABEL MIT DÄMPFUNG (Kabeltest-Freigabe: Signal im Amateurband). Verstärker aus.

    python atv_live.py --tx hackrf:… --rx hackrf:… --art AM-ATV --frequenz 434.25 --txvga 20 --sekunden 20
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi.atv.betrieb import AtvEmpfang, AtvQuelle, ffmpeg_befehl, ton_befehl
from hamtoolbox.modi.atv.modulation import AM, FM, AtvParameter, Modulator


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=20)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--art", default=AM, choices=(AM, FM))
    ap.add_argument("--frequenz", type=float, default=434.25, help="Bildträger (AM) bzw. Träger (FM) in MHz")
    ap.add_argument("--ohne-ton", action="store_true")
    ap.add_argument("--ohne-preemphase", action="store_true")
    ap.add_argument("--quelle", default="", help="Bild- oder Videodatei (Ton aus der Datei); sonst Testbild")
    ap.add_argument("--sekunden", type=float, default=20.0)
    ap.add_argument("--rufzeichen", default="DO6SJR")
    ap.add_argument("--locator", default="JO31JF")
    ap.add_argument("--bild", default="", help="letztes empfangenes Bild hier als PNG speichern")
    a = ap.parse_args()

    from hamtoolbox.geraete.hackrf import tx_filter_hz
    par = AtvParameter(a.art, not a.ohne_ton, not a.ohne_preemphase)
    f = a.frequenz * 1e6
    mitte = par.mitte(f)
    von, bis = par.belegt(f)
    sicherheit.pruefe(mitte, von, bis, durchlass_hz=tx_filter_hz(mitte, (von, bis)), kabeltest=True)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    breite = Modulator(par).breite
    datei = a.quelle or None
    quelle = AtvQuelle(par, ffmpeg_befehl(ffmpeg, breite, a.rufzeichen, a.locator, datei),
                       tonbefehl=ton_befehl(ffmpeg, datei) if par.ton else None)
    emp = AtvEmpfang(par)
    print(f"{a.art}: Träger {f / 1e6:.3f} MHz, belegt {von / 1e6:.3f}–{bis / 1e6:.3f} MHz, Gerätemitte "
          f"{mitte / 1e6:.3f} MHz, {par.rate / 1e6:g} MS/s, TX-VGA {a.txvga}", flush=True)
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    try:
        time.sleep(1.5)                                   # ffmpeg anlaufen lassen
        rx.oeffnen()
        rx.starte_empfang(mitte, par.rate, emp.block)
        tx.starte_senden(mitte, par.rate, quelle, belegt_hz=(von, bis), kabeltest=True)
        t0 = time.time()
        ton: list[np.ndarray] = []
        while time.time() - t0 < a.sekunden:
            time.sleep(1.0)
            st = emp.stand
            ton.append(emp.ton_holen())
            print(f"{time.time() - t0:5.1f} s  Pegel {st.pegel_db:6.1f} dBFS  Halbbilder {st.halbbilder:4d}  "
                  f"Bilder {st.bilder:4d}  {'Farbe' if st.farbe else 'sw'}  Ton {st.ton_pegel:.2f}  "
                  f"verworfen {st.verworfen}/{st.ton_verworfen}  TX-Vollbilder {quelle.vollbilder}", flush=True)
    finally:
        quelle.beenden()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        tx.schliessen()
        rx.schliessen()
        emp.beenden()
    nr, bild = emp.bild()
    if bild is not None and a.bild:
        from PIL import Image
        Image.fromarray(bild).resize((768, 576)).save(a.bild)
        print("Bild gespeichert:", a.bild)
    audio = np.concatenate(ton) if ton else np.zeros(0, np.float32)
    if len(audio) > 48_000:
        s = np.abs(np.fft.rfft(audio[-48_000:] * np.hanning(48_000)))
        f = np.fft.rfftfreq(48_000, 1 / 48_000)
        gesendet = "Ton der Datei" if quelle.dateiton else "gesendet 1000 Hz"
        print(f"Ton: {len(audio) / 48_000:.1f} s, stärkste Frequenz {f[s.argmax()]:.0f} Hz ({gesendet})")
    ok = nr >= a.sekunden * 2
    print(f"Ergebnis: {'✓' if ok else '✗'} {nr} Bilder in {a.sekunden:.0f} s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
