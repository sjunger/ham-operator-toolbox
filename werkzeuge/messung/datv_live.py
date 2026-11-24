#!/usr/bin/env python3
"""DATV (DVB-S) live mit zwei HackRF: ffmpeg-Testbild mit Rufzeichen → DVB-S → HackRF → Kabel → HackRF →
Aufnahme → Empfänger (`modi/datv/empfang`) → Transportstrom-Datei, geprüft mit ffprobe.

NUR ÜBER KABEL MIT DÄMPFUNG oder im Rahmen der Genehmigung (13 cm). Sender TX-VGA wie angegeben,
Verstärker aus.

    python datv_live.py --tx … --rx … --frequenz 2350.0 --symbolrate 333000 --fec 1/2 --ausgabe empfang.ts

Mit `--strom` läuft statt der Offline-Auswertung der fortlaufende Empfänger der App (DVB-S, DVB-S2 oder
DVB-T, Bild über ffmpeg) in Echtzeit am Empfangsgerät mit; jede Sekunde eine Zeile mit Sync, MER, Paketen
(DVB-S2: Rahmen mit LDPC-Erfolg) und Bildern.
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
    ap.add_argument("--norm", default="dvbs", choices=("dvbs", "dvbs2", "dvbt"))
    ap.add_argument("--modulation", default="QPSK", help="DVB-S2: QPSK/8PSK; DVB-T: QPSK/16QAM/64QAM")
    ap.add_argument("--kurz", action="store_true", help="DVB-S2: Kurzrahmen (16200)")
    ap.add_argument("--ohne-piloten", action="store_true", help="DVB-S2 ohne Piloten")
    ap.add_argument("--schutz", default="1/4", help="DVB-T: Schutzintervall")
    ap.add_argument("--nur-senden", action="store_true",
                    help="nur senden (Empfang durch ein anderes Programm, z. B. SDRangel als Gegenprobe)")
    ap.add_argument("--iq", default="", help="Aufnahme (komplex64, 2 MS/s bzw. Rate) hier als .npy speichern")
    ap.add_argument("--strom", action="store_true", help="DVB-S: fortlaufender Empfänger der App in Echtzeit")
    ap.add_argument("--bild", default="", help="mit --strom: letztes dekodiertes Bild hier als PNG speichern")
    ap.add_argument("--nur-empfangen", action="store_true",
                    help="mit --strom: nur empfangen (Sender läuft als eigener Prozess mit --nur-senden)")
    a = ap.parse_args()

    from hamtoolbox.modi.datv.dvbs2 import Dvbs2Parameter
    from hamtoolbox.modi.datv.dvbt import DvbtParameter
    from hamtoolbox.geraete.hackrf import tx_filter_hz
    if a.norm == "dvbs2":
        par = Dvbs2Parameter(a.symbolrate, a.modulation, a.fec, a.kurz, not a.ohne_piloten)
    elif a.norm == "dvbt":
        par = DvbtParameter(2_000_000.0, a.modulation if a.modulation != "QPSK" else "QPSK", a.fec, a.schutz)
    else:
        par = dvbs.DvbsParameter(a.symbolrate, a.fec)
    f_sig = a.frequenz * 1e6
    ablage = 0.0 if a.norm == "dvbt" else -500_000.0
    if a.nur_empfangen:
        if not a.strom:
            raise SystemExit("--nur-empfangen nur zusammen mit --strom")
        rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
        return _strom(a, par, f_sig, None, None, rx, 0.0, (f_sig - par.bandbreite / 2, f_sig + par.bandbreite / 2))
    quelle = DatvQuelle(par, ablage, befehl=ffmpeg_befehl(par, a.rufzeichen, a.locator))
    tx_mitte = f_sig - ablage
    von, bis = f_sig - par.bandbreite / 2, f_sig + par.bandbreite / 2
    sicherheit.pruefe(tx_mitte, von, bis, durchlass_hz=tx_filter_hz(tx_mitte, (von, bis)))
    rx_rate = 2_000_000.0 if a.norm != "dvbt" else 8_000_000.0
    rx_mitte = f_sig + (300_000.0 if a.norm != "dvbt" else 1_500_000.0)
    print(f"DATV {a.norm}: {f_sig / 1e6:.3f} MHz, SR {par.symbolrate / 1e3:.0f} kS/s, FEC {par.coderate}, belegt "
          f"{par.bandbreite / 1e3:.0f} kHz, Nutzrate {par.nutzrate / 1e3:.0f} kbit/s; Sendemitte "
          f"{tx_mitte / 1e6:.3f} MHz bei {quelle.rate / 1e6:.3f} MS/s", flush=True)
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": a.txvga})
    if a.nur_senden:
        try:
            time.sleep(1.5)
            tx.starte_senden(tx_mitte, quelle.rate, quelle, belegt_hz=(von, bis))
            time.sleep(a.sekunden)
        finally:
            quelle.beenden()
            tx.stoppe_senden()
            tx.schliessen()
        print(f"gesendet: {a.sekunden:.0f} s")
        return 0
    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    if a.strom:
        return _strom(a, par, f_sig, quelle, tx, rx, tx_mitte, (von, bis))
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
    if a.iq:
        np.save(a.iq, x)
        with open(a.iq + ".json", "w") as fh:
            json.dump({"rate": rx_rate, "mitte_hz": rx_mitte, "signal_hz": f_sig, "norm": a.norm,
                       "parameter": {k: v for k, v in vars(par).items()}}, fh)
        print("IQ gespeichert:", a.iq)
    if a.norm == "dvbs2":
        from hamtoolbox.modi.datv import dvbs2_empfang
        r = dvbs2_empfang.empfangen(x, rx_rate, f_sig - rx_mitte, par, max_rahmen=400)
        if r:
            print(f"DVB-S2: {r.rahmen_ok} von {r.rahmen} Rahmen fehlerfrei (LDPC)")
    elif a.norm == "dvbt":
        from hamtoolbox.modi.datv import dvbt_empfang
        r = dvbt_empfang.empfangen(x, rx_rate, f_sig - rx_mitte, par)
        if r:
            print(f"DVB-T: {r.symbole} OFDM-Symbole")
    else:
        r = empfang.empfangen(x, rx_rate, par.symbolrate, f_sig - rx_mitte, par.coderate,
                              max_symbole=int(a.sekunden * par.symbolrate))
    if r is None:
        print("Ergebnis: ✗ kein DVB-S-Strom gefunden")
        return 1
    pids = sorted({((p[1] & 0x1F) << 8) | p[2] for p in r.pakete})
    nutz = sum(1 for p in r.pakete if (((p[1] & 0x1F) << 8) | p[2]) != 0x1FFF)
    print(f"Empfangen: {len(r.pakete)} fehlerfreie TS-Pakete ({nutz} ohne Nullpakete), Trägerablage "
          f"{r.traeger_hz:+.0f} Hz, MER {r.mer_db:.1f} dB, PIDs {[hex(p) for p in pids]}")
    if not r.pakete:
        print("Ergebnis: ✗")
        return 1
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


def _strom(a, par, f_sig, quelle, tx, rx, tx_mitte, belegt) -> int:
    from pathlib import Path

    from PIL import Image

    from hamtoolbox.modi.datv.empfaenger import DatvEmpfang, abstimmung
    abst = abstimmung(par, f_sig)
    band = sicherheit.amateurband(abst.mitte_hz)
    if not band or not band[0] <= belegt[0] <= belegt[1] <= band[1]:
        raise SystemExit(f"Empfangsmitte {abst.mitte_hz / 1e6:.3f} MHz nicht im Amateurfunkband")
    print(f"Empfang: Mitte {abst.mitte_hz / 1e6:.3f} MHz, {abst.rate / 1e6:g} MS/s, Signal {abst.ablage_hz / 1e3:+.0f} kHz",
          flush=True)
    emp = DatvEmpfang(par, abst, Path(a.ausgabe) if a.ausgabe else None)
    try:
        time.sleep(1.5)                       # ffmpeg anlaufen lassen
        rx.oeffnen()
        rx.starte_empfang(abst.mitte_hz, abst.rate, emp.block)
        if tx:
            tx.starte_senden(tx_mitte, quelle.rate, quelle, belegt_hz=belegt)
        for s in range(int(a.sekunden)):
            time.sleep(1.0)
            st = emp.stand
            rahmen = f"  Rahmen {st.rahmen_ok}/{st.rahmen}" if a.norm == "dvbs2" else ""
            print(f"{s + 1:3d} s  {'Sync' if st.sync else '----'}  MER {st.mer_db:5.1f} dB  Ablage "
                  f"{st.ablage_hz - abst.ablage_hz:+6.0f} Hz  Pakete {st.pakete:6d}  fehlerhaft {st.fehlerhaft:4d}  "
                  f"korr. Bytes {st.korrigiert:5d}  TS {emp.ts_rate / 1e3:5.0f} kbit/s  Bilder {emp.bild()[0]:4d}  "
                  f"verworfen {emp.verworfen}  Akquisen {st.akquisen}{rahmen}", flush=True)
    finally:
        if tx:
            quelle.beenden()
            tx.stoppe_senden()
            tx.schliessen()
        rx.stoppe_empfang()
        rx.schliessen()
        emp.beenden()
    nr, bild = emp.bild()
    if a.bild and bild is not None:
        Image.fromarray(bild).save(a.bild)
        print("Bild gespeichert:", a.bild)
    st = emp.stand
    ok = st.sync and nr > 0 and st.fehlerhaft <= 0.01 * st.pakete
    if a.norm == "dvbs2":
        ok = ok and st.rahmen_ok >= 0.99 * st.rahmen
    print(f"Ergebnis: {'✓' if ok else '✗'}  {st.pakete} Pakete, {st.fehlerhaft} fehlerhaft, {nr} Bilder, "
          f"MER {st.mer_db:.1f} dB, verworfene Blöcke {emp.verworfen}"
          + (f", Rahmen {st.rahmen_ok}/{st.rahmen} (LDPC)" if a.norm == "dvbs2" else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
