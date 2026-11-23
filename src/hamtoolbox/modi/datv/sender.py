"""DATV-Sender: Video (Datei oder Testbild) → ffmpeg (H.264, MPEG-TS mit fester Rate) → DVB-S → Sendegerät.

ffmpeg läuft als eigener Prozess und schreibt einen Transportstrom mit genau der Nutzrate des DVB-S-Kanals
(`-muxrate`, aufgefüllt mit Nullpaketen). Rufzeichen und Locator stehen im Bild und als Dienstname (SDT).
Der Strom wird blockweise gelesen, moduliert und als Sendequelle (`quelle(n)`) an das Gerät gegeben.
"""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
import threading
from collections import deque
from pathlib import Path

import numpy as np

from hamtoolbox.modi.datv.dvbs import TS, DvbsModulator, DvbsParameter

log = logging.getLogger(__name__)

MIN_RATE = 2_000_000.0     # HackRF


def samples_je_symbol(symbolrate: float) -> int:
    return max(2, math.ceil(MIN_RATE / symbolrate))


def ffmpeg_befehl(par: DvbsParameter, rufzeichen: str, locator: str = "", quelle: str | Path | None = None,
                  video_anteil: float = 0.8) -> list[str]:
    """ffmpeg-Aufruf für einen CBR-Transportstrom mit der Nutzrate des Kanals."""
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    rate = int(par.nutzrate)
    video = max(50_000, int(rate * video_anteil) - 40_000)
    text = f"{rufzeichen} {locator}".strip().replace(":", r"\:")
    if quelle:
        eingang = ["-re", "-stream_loop", "-1", "-i", str(quelle)]
    else:
        eingang = ["-re", "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=25",
                   "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000"]
    filter_ = (f"scale=640:480,drawtext=text='{text}':fontcolor=white:fontsize=48:box=1:boxcolor=black@0.6:"
               f"x=20:y=20")
    return [ffmpeg, "-hide_banner", "-loglevel", "error", *eingang,
            "-vf", filter_, "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
            "-b:v", str(video), "-maxrate", str(video), "-bufsize", str(video), "-g", "50",
            "-c:a", "mp2", "-b:a", "32k", "-ac", "1",
            "-f", "mpegts", "-muxrate", str(rate), "-mpegts_service_id", "1",
            "-metadata", f"service_provider={rufzeichen}", "-metadata", f"service_name={text}",
            "pipe:1"]


class DatvQuelle:
    """Liest Transportstrom aus ffmpeg (oder Paketliste), moduliert und liefert Samples für das Sendegerät."""

    def __init__(self, par: DvbsParameter, ablage_hz: float = -500_000.0, befehl: list[str] | None = None,
                 pakete: list[bytes] | None = None):
        self.par = par
        self.sps = samples_je_symbol(par.symbolrate)
        self.rate = self.sps * par.symbolrate
        self.ablage_hz = ablage_hz
        self.mod = DvbsModulator(par, self.sps)
        self._puffer: deque[np.ndarray] = deque()
        self._n_puffer = 0
        self._k = 0
        self._lock = threading.Lock()
        self._ende = threading.Event()
        self._proc: subprocess.Popen | None = None
        if befehl:
            self._proc = subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            threading.Thread(target=self._lesen, daemon=True, name="datv-ts").start()
        elif pakete is not None:
            self._einspeisen(pakete)
            self._ende.set()

    def _einspeisen(self, pakete: list[bytes]) -> None:
        y = self.mod.basisband(pakete)
        with self._lock:
            self._puffer.append(y)
            self._n_puffer += len(y)

    def _lesen(self) -> None:
        assert self._proc and self._proc.stdout
        rest = b""
        try:
            while not self._ende.is_set():
                daten = self._proc.stdout.read(TS * 64)
                if not daten:
                    break
                rest += daten
                # auf Sync ausrichten
                while rest and rest[0] != 0x47:
                    rest = rest[1:]
                n = len(rest) // TS
                pakete = [rest[i * TS:(i + 1) * TS] for i in range(n)]
                rest = rest[n * TS:]
                if pakete:
                    self._einspeisen(pakete)
                # nicht unbegrenzt vorauslaufen (ffmpeg -re hält den Takt)
                while self._n_puffer > 2 * self.rate and not self._ende.is_set():
                    self._ende.wait(0.05)
        finally:
            self._ende.set()

    def __call__(self, n: int) -> np.ndarray | None:
        """Sendequelle: n Samples (bei `self.rate`), um `ablage_hz` verschoben; None am Ende."""
        teile = []
        noch = n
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
        if noch == n and self._ende.is_set():
            return None
        y = np.concatenate(teile + [np.zeros(noch, np.complex64)]) if teile else np.zeros(n, np.complex64)
        k = self._k + np.arange(n)
        self._k += n
        dreh = np.exp(2j * np.pi * ((self.ablage_hz / self.rate * k) % 1.0))
        return (0.45 * y * dreh).astype(np.complex64)     # QPSK mit RRC: Spitzen ≈ 1,6 → unter 0,75

    def beenden(self) -> None:
        self._ende.set()
        if self._proc:
            self._proc.kill()
