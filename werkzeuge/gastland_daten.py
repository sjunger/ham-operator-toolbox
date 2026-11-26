"""Erzeugt src/hamtoolbox/data/gastlaender.json aus der CEPT-Länderliste des DARC (DK5JI, „Countries with CEPT Licence“,
CC BY-NC-ND 4.0) – übernommen werden nur Tatsachen (Bänder je Klasse, Zulassung, Präfix), mit Quelle und Stand.

Aufruf: pdftotext -layout Cept_Laenderliste.pdf liste.txt; python werkzeuge/gastland_daten.py liste.txt
"""

import json
import re
import sys
from pathlib import Path

_EINHEIT = {"kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
_ZEILE = re.compile(r"^\s*(?:[\d.,]+\s*c?m\d*|[\d.,]+\s*mm)?\s+([\d.]+)\s*[–-]\s*([\d.]+)\s*(kHz|MHz|GHz)")


def abschnitte(text: str) -> dict[str, str]:
    """Länderabschnitte: Kopfzeile „Land …  Full Novice Entry“."""
    zeilen = text.split("\n")
    starts = [(i, re.split(r"\s{3,}", z.strip())[0]) for i, z in enumerate(zeilen)
              if re.search(r"Full\s+Novice\s+Entry\s*$", z) and not z.startswith(" ")]
    aus = {}
    for k, (i, name) in enumerate(starts):
        ende = starts[k + 1][0] if k + 1 < len(starts) else len(zeilen)
        aus[name.lstrip("*").strip()] = "\n".join(zeilen[i:ende])
    return aus


def lesen(abschnitt: str) -> dict:
    z = abschnitt.split("\n")
    kopf = next((x for x in z if re.match(r"^\s*Band\s+Frequency range\s+Power", x)), None)
    erg = {"voll": [], "novice": [], "short_novice": None, "short_voll": None}
    for zeile in z:
        sz = re.match(r"^Short-term\s+(Yes|No)\s+(Yes|No)", zeile)
        if sz:
            erg["short_voll"], erg["short_novice"] = sz.group(1) == "Yes", sz.group(2) == "Yes"
            break
    if kopf is None:
        return erg
    pos = [m.start() for m in re.finditer(r"Power", kopf)]
    if not pos:
        return erg
    p_voll = pos[0]
    p_nov = pos[1] if len(pos) > 1 else 10_000
    p_entry = pos[2] if len(pos) > 2 else 10_000
    start = z.index(kopf)
    for zeile in z[start + 1:]:
        if zeile.strip().startswith("Notes"):
            break
        t = _ZEILE.match(zeile)
        if not t:
            continue
        a, b, e = float(t.group(1)), float(t.group(2)), _EINHEIT[t.group(3)]
        rest_voll = zeile[p_voll - 4:p_nov - 2] if len(zeile) > p_voll - 4 else ""
        rest_nov = zeile[p_nov - 4:p_entry - 2] if len(zeile) > p_nov - 4 else ""
        band = [round(a * e), round(b * e)]
        if re.search(r"\d", rest_voll):
            erg["voll"].append(band)
        if re.search(r"\d", rest_nov):
            erg["novice"].append(band)
    if not erg["short_novice"]:
        erg["novice"] = []              # keine Gastrechte für CEPT-Einsteiger: Spalte nicht verwenden
    return erg


def main(quelle: Path) -> None:
    text = quelle.read_text("utf-8")
    stand = re.search(r"current as of (\d{4}-\d{2}-\d{2})\)", text)
    daten = {"quelle": "DARC CEPT-Länderliste (DK5JI), Countries with CEPT Licence", "stand": stand.group(1) if stand
             else "", "laender": {}}
    for name, ab in abschnitte(text).items():
        daten["laender"][name] = lesen(ab)
    ziel = Path(__file__).resolve().parents[1] / "src" / "hamtoolbox" / "data" / "gastlaender.json"
    ziel.write_text(json.dumps(daten, ensure_ascii=False, indent=1), "utf-8")
    print(ziel, len(daten["laender"]), "Länder, Stand", daten["stand"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
