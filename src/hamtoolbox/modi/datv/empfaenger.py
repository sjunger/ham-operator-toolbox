"""DATV-Empfang (DVB-S, DVB-S2, DVB-T) im Betrieb: Gerät → Warteschlange → fortlaufender Empfänger der Norm
(DvbsStrom, Dvbs2Strom, DvbtStrom) → ffmpeg (TS → RGB-Bilder) → Anzeige.

Drei Fäden, die Oberfläche holt nur ab:
- Geräterückruf: legt IQ-Blöcke in eine Warteschlange (nie blockieren; bei Rückstau werden Blöcke verworfen).
- Rechenfaden: Empfänger → TS-Pakete → ffmpeg (stdin) und wahlweise in eine .ts-Datei.
- Lesefaden: ffmpeg liefert Rohbilder (RGB, fest BREITE × HOEHE); das jeweils neueste wird bereitgehalten.
"""

from __future__ import annotations

import logging
import queue
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from hamtoolbox import nativ
from hamtoolbox.modi.datv.dvbs import DvbsParameter
from hamtoolbox.modi.datv.dvbs2 import Dvbs2Parameter
from hamtoolbox.modi.datv.dvbs_strom import SPS, DatvStand, DvbsStrom
from hamtoolbox.modi.datv.dvbt import DvbtParameter

Parameter = DvbsParameter | Dvbs2Parameter | DvbtParameter

log = logging.getLogger(__name__)

BREITE, HOEHE = 640, 360
_MAX_WARTEN = 64                  # IQ-Blöcke in der Warteschlange, darüber wird verworfen


#: Hinweis, wenn ffmpeg fehlt (unter Windows liegt es dem Paket bei)
FFMPEG_FEHLT = "ffmpeg missing (macOS: brew install ffmpeg, Linux: apt install ffmpeg)"


def ffmpeg_pfad() -> str | None:
    """Zuerst das mitgelieferte ffmpeg (Windows: _native/ffmpeg.exe), dann im PATH – auch wenn die App ohne
    Shell-PATH gestartet wurde (Starter auf dem Schreibtisch) – und in den Homebrew-Ordnern."""
    for p in (str(nativ.programm("ffmpeg")), shutil.which("ffmpeg"), "/opt/homebrew/bin/ffmpeg",
              "/usr/local/bin/ffmpeg"):
        if p and Path(p).exists():
            return p
    return None


@dataclass(frozen=True)
class Abstimmung:
    mitte_hz: float               # Gerätemitte
    rate: float                   # Abtastrate
    ablage_hz: float              # Signal relativ zur Gerätemitte


def abstimmung(par: Parameter, f_sig: float, mindest_rate: float = 2.0e6) -> Abstimmung:
    """Signal neben die Gerätemitte legen (Gleichanteil und LO-Übersprechen außerhalb des Signals) und eine
    Rate wählen, die das Signal mit Rand fasst: DVB-S/S2 ganzzahliges Vielfaches von 4·SR, DVB-T volle MS/s."""
    ablage = -float(np.ceil(max(500_000.0, par.bandbreite / 2 + 150_000.0) / 1000) * 1000)   # volle kHz
    k = 1
    while True:
        rate = k * 1e6 if isinstance(par, DvbtParameter) else k * SPS * par.symbolrate
        if rate >= mindest_rate and abs(ablage) + par.bandbreite / 2 <= 0.4 * rate:
            break
        k += 1
    return Abstimmung(f_sig - ablage, rate, ablage)


def empfaenger(par: Parameter, abst: Abstimmung):
    """Fortlaufender Empfänger passend zur Norm."""
    if isinstance(par, Dvbs2Parameter):
        from hamtoolbox.modi.datv.dvbs2_strom import Dvbs2Strom
        return Dvbs2Strom(abst.rate, par, abst.ablage_hz)
    if isinstance(par, DvbtParameter):
        from hamtoolbox.modi.datv.dvbt_strom import DvbtStrom
        return DvbtStrom(abst.rate, par, abst.ablage_hz)
    return DvbsStrom(abst.rate, par.symbolrate, abst.ablage_hz, par.coderate)


def decoder_befehl(ffmpeg: str) -> list[str]:
    skal = (f"scale={BREITE}:{HOEHE}:force_original_aspect_ratio=decrease,"
            f"pad={BREITE}:{HOEHE}:(ow-iw)/2:(oh-ih)/2")
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-fflags", "nobuffer+discardcorrupt", "-flags", "low_delay",
            "-probesize", "200000", "-analyzeduration", "500000", "-f", "mpegts", "-i", "pipe:0",
            "-map", "0:v:0", "-an", "-vf", skal, "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"]


class DatvEmpfang:
    """DATV-Empfang samt Bilddekodierung. `bild()` und `stand` sind threadsicher abrufbar."""

    def __init__(self, par: Parameter, abst: Abstimmung, ts_datei: Path | None = None,
                 ffmpeg: str | None = None, mit_bild: bool = True):
        self.par, self.abst = par, abst
        self.strom = empfaenger(par, abst)
        self._q: queue.Queue = queue.Queue(maxsize=_MAX_WARTEN)
        self._ende = threading.Event()
        self._lock = threading.Lock()
        self._bild: np.ndarray | None = None
        self._bild_nr = 0
        self.verworfen = 0              # IQ-Blöcke, die der Rechenfaden nicht geschafft hat
        self.luecken = 0                # vom Gerät gemeldete Lücken
        self.bytes_ts = 0
        self._start = time.time()
        self._datei = open(ts_datei, "wb") if ts_datei else None
        self.ts_datei = ts_datei
        self._proc: subprocess.Popen | None = None
        if mit_bild:
            ff = ffmpeg or ffmpeg_pfad()
            if not ff:
                raise RuntimeError(f"{FFMPEG_FEHLT} – no picture without ffmpeg")
            self._proc = subprocess.Popen(decoder_befehl(ff), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL, creationflags=nativ.OHNE_FENSTER)
            threading.Thread(target=self._bilder_lesen, daemon=True, name="datv-bild").start()
        self._faden = threading.Thread(target=self._rechnen, daemon=True, name="datv-rx")
        self._faden.start()

    # --- Gerät (Rückruf-Faden) ----------------------------------------------------------------------
    def block(self, b) -> None:
        """Rückruf für RxQuelle.starte_empfang (IqBlock) oder ein nacktes Sample-Feld."""
        x = getattr(b, "samples", b)
        if getattr(b, "luecke", False):
            self.luecken += 1
        try:
            self._q.put_nowait(np.array(x, np.complex64, copy=True))
        except queue.Full:
            self.verworfen += 1

    # --- Rechenfaden --------------------------------------------------------------------------------
    def _rechnen(self) -> None:
        while not self._ende.is_set():
            try:
                x = self._q.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                pakete = self.strom(x)
            except Exception:
                log.exception("DATV receive: computation error")
                continue
            if not pakete:
                continue
            daten = b"".join(pakete)
            self.bytes_ts += len(daten)
            if self._datei:
                self._datei.write(daten)
            if self._proc and self._proc.stdin:
                try:
                    self._proc.stdin.write(daten)
                    self._proc.stdin.flush()
                except (BrokenPipeError, OSError, ValueError):
                    log.warning("DATV receive: ffmpeg ended")
                    self._proc = None

    def _bilder_lesen(self) -> None:
        groesse = BREITE * HOEHE * 3
        proc = self._proc
        while proc and proc.stdout and not self._ende.is_set():
            roh = proc.stdout.read(groesse)
            if not roh or len(roh) < groesse:
                break
            bild = np.frombuffer(roh, np.uint8).reshape(HOEHE, BREITE, 3)
            with self._lock:
                self._bild = bild
                self._bild_nr += 1

    # --- Abholen (Oberfläche) -----------------------------------------------------------------------
    def bild(self) -> tuple[int, np.ndarray | None]:
        with self._lock:
            return self._bild_nr, self._bild

    @property
    def stand(self) -> DatvStand:
        return self.strom.stand

    @property
    def ts_rate(self) -> float:
        """Mittlere TS-Datenrate seit dem Start (bit/s)."""
        return 8 * self.bytes_ts / max(1e-3, time.time() - self._start)

    def beenden(self) -> None:
        self._ende.set()
        self._faden.join(timeout=3)                         # danach schreibt niemand mehr in Datei und ffmpeg
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                self._proc.kill()
            self._proc = None
        if self._datei:
            self._datei.close()
            self._datei = None
