"""SSTV-Bild vorbereiten und als Phasenverlauf für den Sender kodieren (PySSTV, MIT)."""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .modi import NACH_NAME, SstvModus

RATE = 12_000

# Was PySSTV standardgerecht kodiert (kein Robot72, kein PD50; Martin M2 kodiert PySSTV mit 160 Pixeln)
_PYSSTV = {"Robot36": "Robot36", "Martin M1": "MartinM1", "Scottie S1": "ScottieS1", "Scottie S2": "ScottieS2",
           "Scottie DX": "ScottieDX", "PD90": "PD90", "PD120": "PD120", "PD160": "PD160", "PD180": "PD180",
           "PD240": "PD240", "PD290": "PD290"}
SENDEMODI = tuple(_PYSSTV)

_cache: dict[str, np.ndarray] = {}
_lock = threading.Lock()


def bild_vorbereiten(quelle: Image.Image | str | Path, modus: SstvModus, rufzeichen: str = "",
                     text: str = "") -> Image.Image:
    """Auf das Modusformat bringen (füllen, mittig zuschneiden), Rufzeichen und Text einblenden."""
    bild = quelle if isinstance(quelle, Image.Image) else Image.open(quelle)
    bild = ImageOps.exif_transpose(bild).convert("RGB")
    bild = ImageOps.fit(bild, (modus.breite, modus.hoehe), Image.LANCZOS)
    zeichnen = ImageDraw.Draw(bild)
    gross, klein = _schrift(modus.hoehe // 8), _schrift(modus.hoehe // 14)
    rand = max(4, modus.breite // 80)
    if rufzeichen:
        zeichnen.text((rand, rand), rufzeichen.upper(), font=gross, fill="white", stroke_width=3, stroke_fill="black")
    if text:
        h = zeichnen.textbbox((0, 0), text, font=klein, stroke_width=2)[3]
        zeichnen.text((rand, modus.hoehe - h - rand), text, font=klein, fill="yellow", stroke_width=2,
                      stroke_fill="black")
    return bild


def _schrift(groesse: int):
    for name in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, groesse)
        except OSError:
            continue
    return ImageFont.load_default(size=groesse)


def frequenzverlauf(bild: Image.Image, modus: SstvModus, rate: int = RATE) -> np.ndarray:
    """Augenblicksfrequenz (Hz) je Sample: VIS + Bild, aus PySSTV (`gen_freq_bits`)."""
    import pysstv.color
    s = getattr(pysstv.color, _PYSSTV[modus.name])(bild, rate, 16)
    teile, t_soll, n = [], 0.0, 0
    for f, ms in s.gen_freq_bits():
        t_soll += ms / 1000
        m = int(round(t_soll * rate)) - n
        if m > 0:
            teile.append(np.full(m, f, np.float64))
            n += m
    return np.concatenate(teile) if teile else np.zeros(0)


def audio(bild: Image.Image, modus: SstvModus, rate: int = RATE, pegel: float = 0.5) -> np.ndarray:
    f = frequenzverlauf(bild, modus, rate)
    return (pegel * np.sin(2 * np.pi * np.cumsum(f) / rate)).astype(np.float32)


def vorbereiten(bild: Image.Image, modus_name: str) -> str:
    """Bild für das Senden ablegen; liefert den Auftragstext „SSTV:<Schlüssel>“ für `phase12`."""
    modus = NACH_NAME[modus_name]
    f = frequenzverlauf(bild, modus)
    schluessel = hashlib.sha1(bild.tobytes() + modus_name.encode()).hexdigest()[:12]
    with _lock:
        _cache.clear()           # nur das zuletzt vorbereitete Bild behalten
        _cache[schluessel] = 2 * np.pi * np.cumsum(f) / RATE
    return f"SSTV:{schluessel}"


def phase12(text: str) -> np.ndarray:
    """Phasenverlauf bei 12 kS/s (absolute Audiofrequenz; Auftrag mit Audio 0 Hz)."""
    with _lock:
        ph = _cache.get(text.removeprefix("SSTV:"))
    if ph is None:
        raise ValueError("SSTV: Bild nicht vorbereitet")
    return ph


def dauer_s(modus_name: str) -> float:
    return NACH_NAME[modus_name].dauer_s + 0.61   # mit VIS
