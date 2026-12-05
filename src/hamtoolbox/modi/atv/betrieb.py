"""ATV im Betrieb: Sendequelle (ffmpeg → RGB-Bilder → Modulator) und Empfang (Gerät → Demodulator → Bild).

Senden: ffmpeg liefert Rohbilder (RGB, breite × 576, 25/s) mit eingeblendetem Rufzeichen; ein Rechenfaden
hält zwei Vollbilder IQ vorrätig und nimmt das jeweils neueste Bild (fehlt eines, wird das letzte wiederholt,
damit der Empfänger synchron bleibt). Empfang: Geräterückruf → Warteschlange → Rechenfaden verarbeitet
jeweils das neueste gut eine Vollbilddauer (älteres wird bei Rückstand übersprungen).
"""

from __future__ import annotations

import logging
import queue
import subprocess
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from hamtoolbox import nativ
from hamtoolbox.modi.atv import pal
from hamtoolbox.modi.atv.modulation import AtvParameter, Demodulator, Modulator

log = logging.getLogger(__name__)

BILDENDUNGEN = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff")


def ffmpeg_befehl(ffmpeg: str, breite: int, rufzeichen: str, locator: str = "",
                  quelle: str | Path | None = None) -> list[str]:
    """Rohbilder breite × 576 (RGB) mit 25/s; Testbild, Standbild oder Video, Kennung oben links."""
    from hamtoolbox.modi.datv.sender import kennung_bild
    if quelle is None:
        eingang = ["-re", "-f", "lavfi", "-i", "testsrc2=size=720x576:rate=25"]
    elif str(quelle).lower().endswith(BILDENDUNGEN):
        eingang = ["-re", "-loop", "1", "-framerate", "25", "-i", str(quelle)]
    else:
        eingang = ["-re", "-stream_loop", "-1", "-i", str(quelle)]
    eingang += ["-loop", "1", "-i", str(kennung_bild(rufzeichen, locator))]
    filter_ = (f"[0:v]scale=720:576,setsar=1,fps=25[b];[b][1:v]overlay=30:30:shortest=1,"
               f"scale={breite}:{pal.AKTIV_ZEILEN}[v]")
    return [ffmpeg, "-hide_banner", "-loglevel", "error", *eingang, "-filter_complex", filter_, "-map", "[v]",
            "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]


def ton_befehl(ffmpeg: str, quelle: str | Path | None) -> list[str] | None:
    """Ton einer Videodatei als float32 mono 48 kHz (None für Testbild und Standbild: dann 1-kHz-Ton)."""
    if quelle is None or str(quelle).lower().endswith(BILDENDUNGEN):
        return None
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-re", "-stream_loop", "-1", "-i", str(quelle),
            "-vn", "-ac", "1", "-ar", "48000", "-f", "f32le", "pipe:1"]


class AtvQuelle:
    """Sendequelle für das Gerät: `quelle(n)` liefert n Samples bei `rate`, None nach `beenden()`."""

    def __init__(self, par: AtvParameter, befehl: list[str] | None = None, bild: np.ndarray | None = None,
                 tonbefehl: list[str] | None = None):
        self.par = par
        self.mod = Modulator(par)
        self.rate = par.rate
        self.breite = self.mod.breite
        self._bild = bild
        self._puffer: deque[np.ndarray] = deque()
        self._n_puffer = 0
        self._lock = threading.Lock()
        self._ende = threading.Event()
        self._proc: subprocess.Popen | None = None
        self.vollbilder = 0
        self._audio: deque[np.ndarray] = deque()
        self._audio_n = 0
        self._ton_proc: subprocess.Popen | None = None
        self.dateiton = tonbefehl is not None
        if tonbefehl:
            self._ton_proc = subprocess.Popen(tonbefehl, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                              creationflags=nativ.OHNE_FENSTER)
            threading.Thread(target=self._ton_lesen, daemon=True, name="atv-ffmpeg-ton").start()
        if befehl:
            self._proc = subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          creationflags=nativ.OHNE_FENSTER)
            threading.Thread(target=self._lesen, daemon=True, name="atv-ffmpeg").start()
        threading.Thread(target=self._rechnen, daemon=True, name="atv-mod").start()

    def _lesen(self) -> None:
        assert self._proc and self._proc.stdout
        groesse = self.breite * pal.AKTIV_ZEILEN * 3
        while not self._ende.is_set():
            daten = self._proc.stdout.read(groesse)
            if len(daten) < groesse:
                break
            self._bild = np.frombuffer(daten, np.uint8).reshape(pal.AKTIV_ZEILEN, self.breite, 3)
        if self._bild is None:
            fehler = self._proc.stderr.read().decode(errors="replace") if self._proc.stderr else ""
            log.error("ATV: ffmpeg delivers no picture: %s", fehler.strip()[-300:])
            self._ende.set()

    def _ton_lesen(self) -> None:
        assert self._ton_proc and self._ton_proc.stdout
        while not self._ende.is_set():
            daten = self._ton_proc.stdout.read(4 * 1920)
            if not daten:
                break                                        # Datei ohne Ton: Stille
            a = np.frombuffer(daten[:len(daten) // 4 * 4], "<f4").copy()
            with self._lock:
                self._audio.append(a)
                self._audio_n += len(a)
                while self._audio_n > 48_000:                # höchstens 1 s vorhalten (Gleichlauf zum Bild)
                    self._audio_n -= len(self._audio.popleft())

    def _audio_holen(self, m: int = 1920) -> np.ndarray | None:
        """Audio für ein Vollbild: aus der Datei (fehlt es, Stille) oder None (1-kHz-Ton)."""
        if not self.dateiton:
            return None
        with self._lock:
            if self._audio_n < m:
                return np.zeros(m, np.float32)
            teile, n = [], 0
            while n < m:
                blk = self._audio[0]
                nimm = min(len(blk), m - n)
                teile.append(blk[:nimm])
                if nimm == len(blk):
                    self._audio.popleft()
                else:
                    self._audio[0] = blk[nimm:]
                n += nimm
            self._audio_n -= m
        return np.concatenate(teile)

    def _rechnen(self) -> None:
        vorrat = 2 * pal.ZEILEN * pal.zeilenlaenge(self.rate)
        while not self._ende.is_set():
            if self._n_puffer >= vorrat or self._bild is None:
                self._ende.wait(0.005)
                continue
            y = self.mod.vollbild(self._bild, self._audio_holen())
            with self._lock:
                self._puffer.append(y)
                self._n_puffer += len(y)
            self.vollbilder += 1

    def __call__(self, n: int) -> np.ndarray | None:
        if self._ende.is_set():
            return None
        teile, noch = [], n
        with self._lock:
            while noch > 0 and self._puffer:
                blk = self._puffer[0]
                if len(blk) <= noch:
                    teile.append(self._puffer.popleft())
                    noch -= len(blk)
                else:
                    teile.append(blk[:noch])
                    self._puffer[0] = blk[noch:]
                    noch = 0
            self._n_puffer -= n - noch
        if noch:
            teile.append(np.zeros(noch, np.complex64))     # Anlauf oder Rechner zu langsam
        return np.concatenate(teile) if len(teile) > 1 else teile[0]

    def beenden(self) -> None:
        self._ende.set()
        for p in (self._proc, self._ton_proc):
            if p:
                p.kill()


@dataclass
class AtvStand:
    halbbilder: int = 0
    bilder: int = 0
    pegel_db: float = -99.0
    verworfen: int = 0
    farbe: bool = False
    ton_pegel: float = 0.0          # Effektivwert relativ zum Vollhub
    ton_verworfen: int = 0


class AtvEmpfang:
    """Empfang: `block(iq)` als Geräterückruf; `bild()` liefert (Nummer, neuestes Bild 576 × breite × 3, RGB),
    `ton_holen()` das seit dem letzten Aufruf demodulierte Audio (float32, 48 kHz).

    Der Bildfaden nimmt jeweils das neueste Fenster (bei Rückstand wird übersprungen), der Tonfaden verarbeitet
    jeden Block lückenlos; ist er zu langsam, verwirft er Blöcke."""

    def __init__(self, par: AtvParameter, breite: int = 520, farbe: bool = True, ton: bool = True):
        self.par = par
        self.rate = par.rate
        self.dem = Demodulator(par)
        self.raster = pal.Rasterung(self.rate, breite, farbe=farbe)
        self.stand = AtvStand()
        self._q: queue.Queue = queue.Queue(maxsize=256)
        self._tq: queue.Queue | None = None
        self._ton: deque[np.ndarray] = deque()
        self._ton_n = 0
        self._fenster = int(1.1 * pal.ZEILEN * pal.zeilenlaenge(self.rate))
        self._bild: np.ndarray | None = None
        self._nr = 0
        self._lock = threading.Lock()
        self._ende = threading.Event()
        if ton:
            from hamtoolbox.modi.atv.ton import TonDemodulator
            self._ton_dem = TonDemodulator(par)
            self._tq = queue.Queue(maxsize=64)
            threading.Thread(target=self._ton_lauf, daemon=True, name="atv-ton").start()
        threading.Thread(target=self._lauf, daemon=True, name="atv-rx").start()

    def block(self, iq) -> None:
        x = np.asarray(getattr(iq, "samples", iq), np.complex64)
        try:
            self._q.put_nowait(x)
        except queue.Full:
            self.stand.verworfen += 1
        if self._tq is not None:
            try:
                self._tq.put_nowait(x)
            except queue.Full:
                self.stand.ton_verworfen += 1

    def _ton_lauf(self) -> None:
        assert self._tq is not None
        while not self._ende.is_set():
            try:
                x = self._tq.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                a = self._ton_dem(x)
            except Exception:
                log.exception("ATV: sound demodulation failed")
                continue
            if len(a):
                with self._lock:
                    self._ton.append(a)
                    self._ton_n += len(a)
                    while self._ton_n > 48_000:                  # höchstens 1 s vorhalten
                        self._ton_n -= len(self._ton.popleft())
                self.stand.ton_pegel = float(np.sqrt(np.mean(a ** 2)))

    def ton_holen(self) -> np.ndarray:
        with self._lock:
            if not self._ton:
                return np.zeros(0, np.float32)
            a = np.concatenate(self._ton)
            self._ton.clear()
            self._ton_n = 0
        return a

    def _lauf(self) -> None:
        teile: deque[np.ndarray] = deque()
        n = 0
        while not self._ende.is_set():
            try:
                teile.append(self._q.get(timeout=0.2))
            except queue.Empty:
                continue
            n += len(teile[-1])
            while True:                                   # alles Wartende abholen
                try:
                    teile.append(self._q.get_nowait())
                    n += len(teile[-1])
                except queue.Empty:
                    break
            if n < self._fenster:
                continue
            x = np.concatenate(teile)[-self._fenster:]
            teile.clear()
            teile.append(x[len(x) // 2:])                 # halbes Fenster Überlappung
            n = len(teile[0])
            self.stand.pegel_db = float(10 * np.log10(np.mean(np.abs(x) ** 2) + 1e-12))
            try:
                v = self.dem(x)
                b = self.raster.einspeisen(v)
            except Exception:
                log.exception("ATV: processing failed")
                continue
            self.stand.halbbilder = self.raster.halbbilder
            self.stand.farbe = self.raster.farbe_erkannt
            if b is not None:
                with self._lock:
                    self._bild, self._nr = b, self._nr + 1
                self.stand.bilder = self._nr

    def bild(self) -> tuple[int, np.ndarray | None]:
        with self._lock:
            return self._nr, self._bild

    def beenden(self) -> None:
        self._ende.set()
