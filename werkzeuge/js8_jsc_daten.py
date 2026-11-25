"""Erzeugt src/hamtoolbox/data/js8_jsc.json.gz aus jsc_map.cpp und jsc_list.cpp von JS8Call (GPL-3.0).

Aufruf: python werkzeuge/js8_jsc_daten.py <js8call-quellordner>

Inhalt (unverändert übernommen, auch Eigenheiten wie die Länge 7 bei „@ALLCALL“):
  map:    [wort, länge] je Index (Wörterbuch der JSC-Kompression)
  list:   [index, länge] in der Reihenfolge von JSC::list (Suche), Wort = map[index]
  prefix: [zeichen, anzahl, start] aus JSC::prefix
"""

import gzip
import json
import re
import sys
from pathlib import Path

_ZEILE = re.compile(r'^\s*\{\s*"((?:[^"\\]|\\.)*)"\s*,\s*(\d+)\s*,\s*(\d+)\s*\}')


def _c_text(s: str) -> str:
    aus, i = [], 0
    while i < len(s):
        c = s[i]
        if c != "\\":
            aus.append(c)
            i += 1
            continue
        n = s[i + 1]
        if n == "x":
            m = re.match(r"[0-9a-fA-F]+", s[i + 2:])
            aus.append(chr(int(m.group(0), 16)))
            i += 2 + len(m.group(0))
        else:
            aus.append({"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "0": "\0"}[n])
            i += 2
    return "".join(aus)


def _tabelle(text: str, name: str) -> list[tuple[str, int, int]]:
    teil = text[text.index(f"Tuple JSC::{name}["):]
    aus = []
    for z in teil.split("\n")[1:]:  # nicht splitlines: Kommentare enthalten \x85 u. a.
        if z.strip().startswith("};"):
            break
        z = re.sub(r"/\*.*?\*/", "", z)
        m = _ZEILE.match(z)
        if m:
            aus.append((_c_text(m.group(1)), int(m.group(2)), int(m.group(3))))
    return aus


def main(quelle: Path, ziel: Path) -> None:
    karte = _tabelle((quelle / "jsc_map.cpp").read_text("latin-1"), "map")
    ltext = (quelle / "jsc_list.cpp").read_text("latin-1")
    liste, praefix = _tabelle(ltext, "list"), _tabelle(ltext, "prefix")
    assert len(karte) == len(liste) == 262144 and len(praefix) == 103, (len(karte), len(liste), len(praefix))
    assert all(karte[i][2] == i for i in range(len(karte)))
    assert all(karte[i][0] == s for s, _, i in liste), "list-Wort weicht von map ab"
    daten = {"map": [[s, n] for s, n, _ in karte], "list": [[i, n] for _, n, i in liste],
             "prefix": [list(p) for p in praefix]}
    with gzip.open(ziel, "wt", encoding="utf-8") as f:
        json.dump(daten, f, separators=(",", ":"))
    print(ziel, ziel.stat().st_size, "Bytes")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(__file__).resolve().parents[1] / "src" / "hamtoolbox" / "data" / "js8_jsc.json.gz")
