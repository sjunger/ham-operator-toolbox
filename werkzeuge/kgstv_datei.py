#!/usr/bin/env python3
"""KG-STV aus einer Audioaufnahme (WAV/MP3 über ffmpeg) dekodieren: Bilder als PNG, Rufzeichen und Texte.

    .venv/bin/python werkzeuge/kgstv_datei.py aufnahme.wav [--ziel ordner]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

import hamtoolbox.modi.kgstv as kg
from hamtoolbox.modi.kgstv import modem


def lade(pfad: Path) -> tuple[np.ndarray, int]:
    if pfad.suffix.lower() != ".wav":
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise SystemExit("ffmpeg fehlt (für Nicht-WAV-Dateien)")
        tmp = Path(tempfile.mkdtemp()) / "a.wav"
        subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-i", str(pfad), "-ac", "1", "-ar", "12000", str(tmp)],
                       check=True)
        pfad = tmp
    with wave.open(str(pfad)) as w:
        roh = np.frombuffer(w.readframes(w.getnframes()), {1: np.uint8, 2: np.int16, 4: np.int32}[w.getsampwidth()])
        a = roh.astype(float).reshape(-1, w.getnchannels())[:, 0]
        return a, w.getframerate()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("datei", type=Path)
    ap.add_argument("--ziel", type=Path, default=Path("."))
    a = ap.parse_args()
    audio, rate = lade(a.datei)
    bilder = []
    s = kg.Sitzungsempfang(bei_text=lambda t: print("Text:", t), bei_ende=bilder.append)
    for r in modem.empfangen(audio, rate):
        s.rahmen(r)
    if s.aktuell.kacheln and (not bilder or bilder[-1] is not s.aktuell):
        bilder.append(s.aktuell)
    a.ziel.mkdir(parents=True, exist_ok=True)
    for i, b in enumerate(bilder):
        pfad = a.ziel / f"{a.datei.stem}_{i + 1}_{(b.rufzeichen or 'unbekannt').replace('/', '-')}.png"
        Image.fromarray(b.bild).save(pfad)
        print(f"Bild {i + 1}: {b.rufzeichen or '?'}, {b.kacheln}/300 Kacheln, {b.modulation}, "
              f"{b.fehlerhaft} fehlerhaft → {pfad}")
    if not bilder:
        print("kein Bild gefunden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
