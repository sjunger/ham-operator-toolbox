"""Erzeugt src/hamtoolbox/data/gastlaender.json aus der CEPT-Länderliste des DARC (DK5JI, „Countries with CEPT Licence“,
CC BY-NC-ND 4.0) – übernommen werden nur Tatsachen (Bänder und Leistung je Klasse, Zulassung), mit Quelle und Stand.

Leistung: zu jedem Band [Watt, Art, höchstens], Art „PEP“, „ERP“ oder „EIRP“. Stehen zwei Werte in der Liste (je nach
Betriebsart, Anlass oder Genehmigung), ist „Watt“ der kleinere und „höchstens“ der größere, sonst 0; null: keine Angabe.

PDF: https://www.darc.de/der-club/referate/ausland/funken-im-ausland/cept-laenderliste/
Aufruf: pdftotext -layout Cept_Laenderliste.pdf liste.txt; python werkzeuge/gastland_daten.py liste.txt
"""

import json
import re
import sys
from pathlib import Path

_EINHEIT = {"kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
_ZEILE = re.compile(r"^\s*(?:[\d.,]+\s*c?m\d*|[\d.,]+\s*mm)?\s+([\d.]+)\s*[–-]\s*([\d.]+)\s*(kHz|MHz|GHz)(\d*)")


_W = {"mW": 1e-3, "W": 1.0, "kW": 1e3}
#: „100 W“, „1.5 kW“, „40 dBW EIRP“, „400/120 W4“, „2.25 kW/750 W2“, „250 W/1.5 kW3“ (Ziffer danach: Fußnote)
_LEISTUNG = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)(?: ?(kW|mW|W)\d?)?/(\d+(?:\.\d+)?) ?(kW|mW|W)(?: (EIRP|ERP))?"
                       r"|(?<![\d/])(?<!\d\.)(\d+(?:\.\d+)?) ?(kW|mW|dBW|W)(?![a-z])(?: (EIRP|ERP))?")


def _leistung(t: re.Match) -> list:
    if t.group(1):
        a = float(t.group(1)) * _W[t.group(2) or t.group(4)]
        b = float(t.group(3)) * _W[t.group(4)]
        return [round(min(a, b), 4), t.group(5) or "PEP", round(max(a, b), 4)]
    w = 10 ** (float(t.group(6)) / 10) if t.group(7) == "dBW" else float(t.group(6)) * _W[t.group(7)]
    return [round(w, 4), t.group(8) or "PEP", 0]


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
    erg = {"voll": [], "novice": [], "short_novice": None, "short_voll": None,
           "watt_voll": [], "watt_novice": []}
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
    start = z.index(kopf)
    fussnoten: dict[str, str] = {}
    nr = ""
    for zeile in z[next((i for i, x in enumerate(z) if x.strip() == "Notes"), len(z)):]:
        if zeile.strip() == "References":
            break
        if re.fullmatch(r"\d{1,2}", zeile.strip()):
            nr = zeile.strip()
        elif nr:                        # nur die erste Zeile der Fußnote, Ausnahmen mit Frequenzangabe zählen nicht
            fussnoten[nr] = "" if re.search(r"[kMG]Hz", zeile) else zeile.strip()
            nr = ""
    for zeile in z[start + 1:]:
        if zeile.strip().startswith("Notes"):
            break
        t = _ZEILE.match(zeile)
        if not t:
            continue
        a, b, e = float(t.group(1)), float(t.group(2)), _EINHEIT[t.group(3)]
        band = [round(a * e), round(b * e)]
        if a >= b:                      # Schreibfehler der Liste
            print("übersprungen:", zeile.strip()[:70])
            continue
        if t.group(4) and re.search(r"(?i)beacons|reception only", fussnoten.get(t.group(4), "")):
            continue                    # Bakenabschnitt, kein Senden
        # Ohne Leistung kein Recht. Nach einem Seitenwechsel sind die Spalten verschoben: es zählt die Reihenfolge, der
        # Ort nur, wenn in einer Tabelle mit drei Klassen eine Angabe fehlt.
        werte = list(_LEISTUNG.finditer(zeile, t.end()))
        if not werte:                   # Band ohne Leistungsangabe (nur Betriebsarten, z. B. Tschechien 23 cm)
            for name, text in zip(("voll", "novice"), re.split(r"\s{3,}", zeile[t.end():].strip())):
                if text:
                    erg[name].append(band)
                    erg["watt_" + name].append(None)
        for i, w in enumerate(werte):
            spalte = i if i == 0 or len(werte) == len(pos) else \
                min(range(1, len(pos)), key=lambda j: abs(pos[j] + 5.5 - (w.start() + w.end()) / 2))
            if spalte < 2:
                name = ("voll", "novice")[spalte]
                erg[name].append(band)
                erg["watt_" + name].append(_leistung(w))
    if not erg["short_novice"]:
        erg["novice"], erg["watt_novice"] = [], []              # keine Gastrechte für CEPT-Einsteiger: Spalte nicht verwenden
    return erg


def main(quelle: Path) -> None:
    text = quelle.read_text("utf-8")
    stand = re.search(r"current as of (\d{4}-\d{2}-\d{2})\)", text)
    daten = {"quelle": "DARC CEPT-Länderliste (DK5JI), Countries with CEPT Licence", "stand": stand.group(1) if stand
             else "", "laender": {}}
    for name, ab in abschnitte(text).items():
        daten["laender"][name] = lesen(ab)
    ziel = Path(__file__).resolve().parents[1] / "src" / "hamtoolbox" / "data" / "gastlaender.json"
    ziel.write_text(re.sub(r"\[\s+([^\[\]]*?)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m[1]) + "]",
                           json.dumps(daten, ensure_ascii=False, indent=1)), "utf-8")
    print(ziel, len(daten["laender"]), "Länder, Stand", daten["stand"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
