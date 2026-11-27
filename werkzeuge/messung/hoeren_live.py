#!/usr/bin/env python3
"""Hörbetrieb live mit zwei HackRF: ein HackRF sendet Testtöne in USB, LSB, AM und FM, der andere empfängt wie in
der App (Kanal 12 kS/s für SSB/AM, Breitkanal 48 kS/s für FM → hoeren.Demodulator). Gemessen: Tonhöhe, Abstand
Nutz- zu Störton (SSB: Gegenseitenband), Rauschsperre. Der Ton jeder Probe wird als WAV gespeichert.

SSB: gesendet werden zugleich ein Ton im richtigen Seitenband (1000 Hz) und einer im falschen (1700 Hz); der
Empfänger muss den richtigen hören und den falschen unterdrücken.

NUR ÜBER KABEL MIT DÄMPFUNG (Kabeltest-Freigabe). Verstärker aus.

    python hoeren_live.py --tx hackrf:… --rx hackrf:… [--arten USB,LSB,AM,FM] [--wav-ordner /pfad]
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

from hamtoolbox import geraete
from hamtoolbox.dsp import hoeren
from hamtoolbox.dsp.kanal import Kanal, Umtaster
from hamtoolbox.empfang import ABSTIMMUNG
from hamtoolbox.geraete import sicherheit
from hamtoolbox.modi import sender as sendemodul

#: Art → (Dial in Hz, TX-VGA)
PROBEN = {"USB": (144_300_000.0, 40), "LSB": (7_100_000.0, 20), "AM": (7_195_000.0, 20), "FM": (145_500_000.0, 40)}
BASIS = 48_000


def basisband(art: str, sekunden: float) -> np.ndarray:
    """Testsignal bei 48 kS/s, Dial bei 0 Hz."""
    t = np.arange(int(BASIS * sekunden)) / BASIS
    if art in ("USB", "LSB"):
        s = 1 if art == "USB" else -1
        z = 0.5 * np.exp(s * 2j * np.pi * 1000 * t) + 0.5 * np.exp(-s * 2j * np.pi * 1700 * t)
    elif art == "AM":
        z = 0.6 * (1 + 0.5 * np.cos(2 * np.pi * 800 * t)) + 0j
    else:
        z = 0.9 * np.exp(1j * 3.0 * np.sin(2 * np.pi * 1000 * t))       # Hub 3 kHz
    rampe = np.minimum(1, np.minimum(t, t[-1] - t) / 0.05)
    return (z * rampe).astype(np.complex64)


class Quelle:
    """Sendequelle: Basisband 48 kS/s → Gerätrate, verschoben um `ablage_hz`; danach None."""

    def __init__(self, z: np.ndarray, rate: float, ablage_hz: float):
        self._z, self._pos = z, 0
        self._hoch = Umtaster(BASIS, rate, durchlass_hz=7_000)
        self._rate, self._ablage, self._k = rate, ablage_hz, 0
        self._rest = np.zeros(0, np.complex64)
        self.fertig = threading.Event()

    def __call__(self, n: int) -> np.ndarray | None:
        while len(self._rest) < n and self._pos < len(self._z):
            teil = self._z[self._pos:self._pos + 4800]
            self._pos += len(teil)
            y = self._hoch(teil)
            k = self._k + np.arange(len(y))
            self._k += len(y)
            self._rest = np.concatenate([self._rest, (y * np.exp(2j * np.pi * self._ablage / self._rate * k))
                                         .astype(np.complex64)])
        if not len(self._rest):
            self.fertig.set()
            return None
        aus, self._rest = self._rest[:n], self._rest[n:]
        return aus


def ton_db(a: np.ndarray, f: float, rate: int = 48_000, breite: float = 40.0) -> float:
    """Leistung im Bereich f ± breite (der HackRF stimmt unter 2,2 GHz bis auf einige 10 Hz genau ab)."""
    s = np.abs(np.fft.rfft(a * np.hanning(len(a)))) ** 2
    i0, i1 = (int(round(x * len(a) / rate)) for x in (f - breite, f + breite))
    return 10 * np.log10(s[max(0, i0):i1 + 1].sum() + 1e-30)


def probe(art: str, a, rate_rx, abstand) -> tuple[bool, str, np.ndarray]:
    dial, txvga = PROBEN[art]
    if a.txvga is not None:
        txvga = a.txvga
    d = hoeren.Demodulator(art)
    rx = geraete.erzeuge(a.rx, a.rx_ppm, {"lna": a.lna, "vga": a.vga})
    kanal = Kanal(dial, 48_000, 12_000) if art == "FM" else Kanal(dial)
    stop = threading.Event()
    ton: list[np.ndarray] = []
    pegel: list[float] = []
    ruhe: list[float] = []
    senden = threading.Event()

    def foerdern():
        while not stop.is_set():
            for _t, y in kanal.abholen_mit_zeit():
                a_ = d(y)
                if senden.is_set():
                    ton.append(a_)
                    pegel.append(d.pegel_db)
                else:
                    ruhe.append(d.pegel_db)
            time.sleep(0.05)

    rx.starte_empfang(sicherheit.empfangsmitte(dial, abstand), rate_rx, kanal.verarbeite)
    threading.Thread(target=foerdern, daemon=True).start()
    time.sleep(2.0)                                      # Rauschen vor dem Senden: Pegel für die Rauschsperre
    unten, oben = hoeren.belegung(art, hoeren.STANDARD_BREITE[art])
    von, bis = dial + min(unten, -1700), dial + max(oben, 1700)
    rate = sendemodul.RATE_SENDEN["hackrf"]
    mitte = sicherheit.sendemitte(von, bis, dial - sendemodul.ABLAGE_HZ["hackrf"], sendemodul.DURCHLASS_HZ["hackrf"],
                                  kabeltest=True)
    tx = geraete.erzeuge(a.tx, a.tx_ppm, {"txvga": txvga})
    q = Quelle(basisband(art, a.sekunden), rate, dial - mitte)
    try:
        senden.set()
        tx.starte_senden(mitte, rate, q, beim_ende=q.fertig.set, belegt_hz=(von, bis), kabeltest=True)
        q.fertig.wait(a.sekunden + 10)
        time.sleep(0.3)
    finally:
        tx.stoppe_senden()
        tx.schliessen()
        senden.clear()
        time.sleep(0.5)
        stop.set()
        rx.stoppe_empfang()
        rx.schliessen()
    audio = np.concatenate(ton) if ton else np.zeros(1, np.float32)
    rausch_pegel = float(np.median(ruhe)) if ruhe else -150.0
    mitte_a = audio[len(audio) // 4: 3 * len(audio) // 4]
    if len(mitte_a) < 48_000:
        return False, f"{art}: zu wenig Ton ({len(audio) / 48_000:.1f} s)", audio
    nutz = {"USB": 1000, "LSB": 1000, "AM": 800, "FM": 1000}[art]
    spitze = float(np.argmax(np.abs(np.fft.rfft(mitte_a * np.hanning(len(mitte_a))))) * 48_000 / len(mitte_a))
    text = f"{art} {dial / 1e6:.3f} MHz, TX-VGA {txvga}: Ton {spitze:.0f} Hz (soll {nutz})"
    gut = abs(spitze - nutz) < 40               # Abstimmfehler des HackRF (Mischer-Raster)
    if art in ("USB", "LSB"):
        abst = ton_db(mitte_a, nutz) - ton_db(mitte_a, 1700)
        text += f", Gegenseitenband −{abst:.0f} dB"
        gut &= abst > 30
    signal_db = float(np.median(pegel)) if pegel else -150.0
    text += f", Pegel im Filter {signal_db:.0f} dB (Rauschen {rausch_pegel:.0f} dB)"
    zu = signal_db - rausch_pegel > 10           # Abstand genügt, um die Rauschsperre dazwischen zu setzen
    text += f", Rauschsperre {'trennt' if zu else 'trennt nicht'}"
    gut &= zu
    return gut, text, audio


def wav(pfad: Path, a: np.ndarray) -> None:
    with wave.open(str(pfad), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48_000)
        w.writeframes((np.clip(a, -1, 1) * 30_000).astype(np.int16).tobytes())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--tx-ppm", type=float, default=0.0)
    ap.add_argument("--rx-ppm", type=float, default=0.0)
    ap.add_argument("--txvga", type=int, default=None, help="statt der Vorgabe je Probe")
    ap.add_argument("--lna", type=int, default=24)
    ap.add_argument("--vga", type=int, default=20)
    ap.add_argument("--sekunden", type=float, default=4.0)
    ap.add_argument("--arten", default="USB,LSB,AM,FM")
    ap.add_argument("--wav-ordner", default="")
    a = ap.parse_args()
    rate_rx, abstand = ABSTIMMUNG["hackrf"]
    alle = True
    for art in [x.strip().upper() for x in a.arten.split(",") if x.strip()]:
        gut, text, audio = probe(art, a, rate_rx, abstand)
        print(("✓ " if gut else "✗ ") + text, flush=True)
        if a.wav_ordner:
            Path(a.wav_ordner).mkdir(parents=True, exist_ok=True)
            wav(Path(a.wav_ordner) / f"hoeren_{art.lower()}.wav", audio)
        alle &= gut
        time.sleep(1.0)
    print("Ergebnis:", "✓" if alle else "✗")
    return 0 if alle else 1


if __name__ == "__main__":
    sys.exit(main())
