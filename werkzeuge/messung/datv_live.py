#!/usr/bin/env python3
"""DATV (DVB-S) live mit zwei HackRF: ffmpeg-Testbild mit Rufzeichen → DVB-S → HackRF → Kabel → HackRF →
Aufnahme → Empfänger (`modi/datv/empfang`) → Transportstrom-Datei, geprüft mit ffprobe.

NUR ÜBER KABEL MIT DÄMPFUNG oder im Rahmen der Genehmigung (13 cm). Sender TX-VGA wie angegeben,
Verstärker aus.

    python datv_live.py --tx … --rx … --frequenz 2350.0 --symbolrate 333000 --fec 1/2 --ausgabe empfang.ts
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import threading
import time

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi.datv import dvbs, empfang
from hamtoolbox.modi.datv.sender import DatvQuelle, ffmpeg_befehl


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=0)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--frequenz", type=float, default=2350.0, help="Mitte des DATV-Signals in MHz")
    ap.add_argument("--symbolrate", type=float, default=333_000)
    ap.add_argument("--fec", default="1/2")
    ap.add_argument("--sekunden", type=float, default=4.0, help="Aufnahmedauer")
    ap.add_argument("--rufzeichen", default="DO6SJR")
    ap.add_argument("--locator", default="JO31JF")
    ap.add_argument("--ausgabe", default="", help="empfangenen Transportstrom hier speichern (.ts)")
    a = ap.parse_args()

    par = dvbs.DvbsParameter(a.symbolrate, a.fec)
    f_sig = a.frequenz * 1e6
    ablage = -500_000.0
    quelle = DatvQuelle(par, ablage, befehl=ffmpeg_befehl(par, a.rufzeichen, a.locator))
    tx_mitte = f_sig - ablage
    von, bis = f_sig - par.bandbreite / 2, f_sig + par.bandbreite / 2
    sicherheit.pruefe(tx_mitte, von, bis, durchlass_hz=1_750_000)
    rx_rate = 2_000_000.0
    rx_mitte = f_sig + 300_000.0
    print(f"DATV: {f_sig / 1e6:.3f} MHz, SR {par.symbolrate / 1e3:.0f} kS/s, FEC {par.coderate}, belegt "
          f"{par.bandbreite / 1e3:.0f} kHz, Nutzrate {par.nutzrate / 1e3:.0f} kbit/s; Sendemitte "
          f"{tx_mitte / 1e6:.3f} MHz bei {quelle.rate / 1e6:.3f} MS/s", flush=True)
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    bl: list[np.ndarray] = []
    an = threading.Event()
    try:
        time.sleep(1.5)                       # ffmpeg anlaufen lassen
        rx.oeffnen()
        rx.starte_empfang(rx_mitte, rx_rate, lambda b: an.is_set() and bl.append(b.samples.copy()))
        tx.starte_senden(tx_mitte, quelle.rate, quelle, belegt_hz=(von, bis))
        time.sleep(1.5)
        an.set()
        time.sleep(a.sekunden)
        an.clear()
    finally:
        quelle.beenden()
        tx.stoppe_senden()
        rx.stoppe_empfang()
        tx.schliessen()
        rx.schliessen()
    x = np.concatenate(bl) if bl else np.zeros(0, np.complex64)
    print(f"Aufnahme {len(x) / rx_rate:.1f} s, Pegel {10 * np.log10(np.mean(np.abs(x) ** 2) + 1e-20):.1f} dBFS",
          flush=True)
    r = empfang.empfangen(x, rx_rate, par.symbolrate, f_sig - rx_mitte, par.coderate,
                          max_symbole=int(a.sekunden * par.symbolrate))
    if r is None:
        print("Ergebnis: ✗ kein DVB-S-Strom gefunden")
        return 1
    pids = sorted({((p[1] & 0x1F) << 8) | p[2] for p in r.pakete})
    nutz = sum(1 for p in r.pakete if (((p[1] & 0x1F) << 8) | p[2]) != 0x1FFF)
    print(f"Empfangen: {len(r.pakete)} fehlerfreie TS-Pakete ({nutz} ohne Nullpakete), Trägerablage "
          f"{r.traeger_hz:+.0f} Hz, MER {r.mer_db:.1f} dB, PIDs {[hex(p) for p in pids]}")
    if a.ausgabe:
        with open(a.ausgabe, "wb") as fh:
            fh.write(b"".join(r.pakete))
        ffprobe = shutil.which("ffprobe")
        if ffprobe:
            aus = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-show_programs", "-of", "json",
                                  a.ausgabe], capture_output=True, text=True)
            try:
                info = json.loads(aus.stdout or "{}")
                for s in info.get("streams", []):
                    print(f"  ffprobe: Strom {s.get('index')}: {s.get('codec_type')} {s.get('codec_name')} "
                          f"{s.get('width', '')}x{s.get('height', '')}".rstrip("x"))
                for p in info.get("programs", []):
                    t = p.get("tags", {})
                    print(f"  ffprobe: Dienst „{t.get('service_name', '')}“ von {t.get('service_provider', '')}")
            except json.JSONDecodeError:
                print("  ffprobe:", aus.stderr.strip()[:200])
    print("Ergebnis: ✓" if r.pakete else "Ergebnis: ✗")
    return 0


if __name__ == "__main__":
    sys.exit(main())
