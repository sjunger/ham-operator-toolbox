"""JPEG-Kacheln von KG-STV: 320 × 240 Bildpunkte in 20 × 15 Kacheln zu 16 × 16.

Je Kachel sechs 8×8-Blöcke Y0 Y1 Y2 Y3 (oben links, oben rechts, unten links, unten rechts), Cr, Cb
(Farbe auf 8×8 gemittelt). Jeder Block für sich: DC-Wert mit Vorhersage 0 (anders als JPEG keine Kette),
Huffman-Tabellen nach ITU-T T.81 Anhang K, Zickzack-Folge. Quantisierung: Grundtabelle (IJG-Qualität 50)
× Skala[sc], gerundet, 1 … 255. Bitstrom ohne Marker und ohne Byte-Ausrichtung.
"""

from __future__ import annotations

import numpy as np
from scipy.fft import dctn, idctn

from hamtoolbox.modi.kgstv import tabellen as t

BREITE, HOEHE, KACHEL = 320, 240, 16
SPALTEN, ZEILEN = BREITE // KACHEL, HOEHE // KACHEL
SKALEN = (0.07, 0.08, 0.09, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
_ZZ = np.array(t.ZIGZAG)


def _huffman(anzahl, werte) -> dict[int, tuple[int, int]]:
    """Symbol → (Code, Länge) nach dem kanonischen JPEG-Verfahren."""
    codes, code, k = {}, 0, 0
    for laenge in range(1, 17):
        for _ in range(anzahl[laenge - 1]):
            codes[werte[k]] = (code, laenge)
            code += 1
            k += 1
        code <<= 1
    return codes


_DC_Y = _huffman(t.DC_LUMA_COUNTS, t.DC_LUMA_VALUES)
_DC_C = _huffman(t.DC_CHROMA_COUNTS, t.DC_CHROMA_VALUES)
_AC_Y = _huffman(t.AC_LUMA_COUNTS, t.AC_LUMA_VALUES)
_AC_C = _huffman(t.AC_CHROMA_COUNTS, t.AC_CHROMA_VALUES)
_RUECK = {id(tab): {(lng, code): s for s, (code, lng) in tab.items()} for tab in (_DC_Y, _DC_C, _AC_Y, _AC_C)}


def quantisierung(sc: int) -> tuple[np.ndarray, np.ndarray]:
    s = SKALEN[min(max(sc, 0), 15)]
    y = np.clip(np.round(np.array(t.STD_LUMA_QT, float) * s), 1, 255)
    c = np.clip(np.round(np.array(t.STD_CHROMA_QT, float) * s), 1, 255)
    return y, c


def _kategorie(v: int) -> tuple[int, int]:
    if v == 0:
        return 0, 0
    s = int(abs(v)).bit_length()
    return s, (v if v > 0 else v + (1 << s) - 1)


def _block_schreiben(aus: list[int], koeff_zz: np.ndarray, dc: dict, ac: dict) -> None:
    def schreib(code: int, laenge: int) -> None:
        aus.extend((code >> (laenge - 1 - i)) & 1 for i in range(laenge))

    s, roh = _kategorie(int(koeff_zz[0]))
    schreib(*dc[s])
    if s:
        schreib(roh, s)
    nz = np.nonzero(koeff_zz[1:])[0]
    letzte = int(nz[-1]) + 1 if len(nz) else 0
    k, lauf = 1, 0
    while k <= letzte:
        if koeff_zz[k] == 0:
            lauf += 1
            if lauf == 16:
                schreib(*ac[0xF0])
                lauf = 0
        else:
            s, roh = _kategorie(int(koeff_zz[k]))
            schreib(*ac[(lauf << 4) | s])
            schreib(roh, s)
            lauf = 0
        k += 1
    if letzte < 63:
        schreib(*ac[0x00])


class _Leser:
    def __init__(self, bits: np.ndarray):
        self.b = bits
        self.i = 0

    def bit(self) -> int:
        if self.i >= len(self.b):
            raise EOFError
        v = int(self.b[self.i])
        self.i += 1
        return v

    def zahl(self, n: int) -> int:
        v = 0
        for _ in range(n):
            v = (v << 1) | self.bit()
        return v

    def symbol(self, tab: dict) -> int:
        rueck = _RUECK[id(tab)]
        code = 0
        for laenge in range(1, 17):
            code = (code << 1) | self.bit()
            s = rueck.get((laenge, code))
            if s is not None:
                return s
        raise ValueError("ungültiger Huffman-Code")


def _erweitern(v: int, s: int) -> int:
    return v if v >= 1 << (s - 1) else v - (1 << s) + 1


def _block_lesen(r: _Leser, dc: dict, ac: dict) -> np.ndarray:
    zz = np.zeros(64)
    s = r.symbol(dc)
    zz[0] = _erweitern(r.zahl(s), s) if s else 0
    k = 1
    while k < 64:
        rs = r.symbol(ac)
        if rs == 0x00:
            break
        if rs == 0xF0:
            k += 16
            continue
        k += rs >> 4
        s = rs & 15
        if k > 63:
            raise ValueError("Koeffizient außerhalb des Blocks")
        zz[k] = _erweitern(r.zahl(s), s)
        k += 1
    nat = np.zeros(64)
    nat[_ZZ] = zz
    return nat.reshape(8, 8)


def _rgb_ycc(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r, g, b = (rgb[..., i].astype(float) for i in range(3))
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    return y, cb, cr


def _ycc_rgb(y: np.ndarray, cb: np.ndarray, cr: np.ndarray) -> np.ndarray:
    r = y + 1.402 * (cr - 128)
    g = y - 0.344136 * (cb - 128) - 0.714136 * (cr - 128)
    b = y + 1.772 * (cb - 128)
    return np.clip(np.round(np.stack([r, g, b], axis=-1)), 0, 255).astype(np.uint8)


def kachel_kodieren(rgb: np.ndarray, sc: int = 10) -> np.ndarray:
    """16×16×3 RGB → Bitfolge."""
    qy, qc = quantisierung(sc)
    y, cb, cr = _rgb_ycc(rgb)
    cb8 = cb.reshape(8, 2, 8, 2).mean(axis=(1, 3))
    cr8 = cr.reshape(8, 2, 8, 2).mean(axis=(1, 3))
    aus: list[int] = []
    for by, bx in ((0, 0), (0, 8), (8, 0), (8, 8)):
        f = dctn(y[by:by + 8, bx:bx + 8] - 128, norm="ortho")
        _block_schreiben(aus, np.round(f.ravel() / qy)[_ZZ].astype(int), _DC_Y, _AC_Y)
    for kanal in (cr8, cb8):
        f = dctn(kanal - 128, norm="ortho")
        _block_schreiben(aus, np.round(f.ravel() / qc)[_ZZ].astype(int), _DC_C, _AC_C)
    return np.array(aus, np.uint8)


def kachel_dekodieren(bits: np.ndarray, sc: int = 10) -> np.ndarray | None:
    """Bitfolge → 16×16×3 RGB, None bei ungültigen Daten."""
    qy, qc = quantisierung(sc)
    r = _Leser(np.asarray(bits, np.uint8))
    try:
        ybl = [_block_lesen(r, _DC_Y, _AC_Y) for _ in range(4)]
        cr = _block_lesen(r, _DC_C, _AC_C)
        cb = _block_lesen(r, _DC_C, _AC_C)
    except (EOFError, ValueError):
        return None
    y = np.zeros((16, 16))
    for blk, (by, bx) in zip(ybl, ((0, 0), (0, 8), (8, 0), (8, 8))):
        y[by:by + 8, bx:bx + 8] = np.clip(idctn(blk * qy.reshape(8, 8), norm="ortho") + 128, 0, 255)
    cr8 = np.clip(idctn(cr * qc.reshape(8, 8), norm="ortho") + 128, 0, 255)
    cb8 = np.clip(idctn(cb * qc.reshape(8, 8), norm="ortho") + 128, 0, 255)
    return _ycc_rgb(y, np.repeat(np.repeat(cb8, 2, 0), 2, 1), np.repeat(np.repeat(cr8, 2, 0), 2, 1))


def bild_vorbereiten(bild) -> np.ndarray:
    """Beliebiges PIL-Bild → 320 × 240 RGB (auf das Seitenverhältnis 4:3 zugeschnitten)."""
    from PIL import Image, ImageOps
    return np.asarray(ImageOps.fit(bild.convert("RGB"), (BREITE, HOEHE), Image.Resampling.LANCZOS))
