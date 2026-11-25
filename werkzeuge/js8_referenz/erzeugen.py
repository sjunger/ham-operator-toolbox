"""Referenzfälle für JS8-Varicode mit dem Original erzeugen → tests/daten/js8_referenz.json.

Aufruf: python werkzeuge/js8_referenz/erzeugen.py <pfad-zum-ref-werkzeug>
Bauen: werkzeuge/js8_referenz/bauen.sh <js8call-quellen> <ordner>
"""

import json
import random
import re
import subprocess
import sys
from pathlib import Path

ALPHABET72 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-+"
SUBMODI = [0, 1, 2, 4]

EIGENE = ["DL1ABC", "DL1ABC/P", "K1ABC", "VE3/DL1ABC", "DK0XX", "3DA0AB", "3XA1B", "OE/DL1ABC/P", "G4ABC"]
GEGEN = ["", "K1ABC", "W1AW", "DL2XYZ/P", "PA/DL2XYZ", "@ALLCALL", "@HB", "@NTS", "@GROUP/3"]
TEXTE = [
    "HB JO62", "HEARTBEAT JO62", "@HB HEARTBEAT JO62", "CQ CQ CQ JO62", "CQ DX JO62", "CQ", "CQ QRP",
    "@ALLCALL CQ CQ JO62", "K1ABC SNR?", "K1ABC?", "K1ABC GRID?", "K1ABC INFO?", "K1ABC STATUS?",
    "K1ABC HEARING?", "K1ABC QUERY MSGS", "K1ABC QUERY MSGS?", "K1ABC QUERY CALL W1AW?", "K1ABC AGN?",
    "K1ABC SNR -12", "K1ABC SNR +05", "K1ABC HEARTBEAT SNR -08", "K1ABC ACK", "K1ABC NACK", "K1ABC 73",
    "K1ABC SK", "K1ABC FB", "K1ABC RR", "K1ABC QSL?", "K1ABC QSL", "K1ABC YES", "K1ABC NO", "K1ABC HW CPY?",
    "K1ABC DIT DIT", "K1ABC GRID JO62AB", "K1ABC INFO HACKRF 10MW DIPOL", "K1ABC STATUS IDLE",
    "K1ABC MSG HELLO WORLD", "K1ABC MSG TO:W1AW TEST MESSAGE", "K1ABC>W1AW HELLO VIA RELAY",
    "K1ABC>W1AW>DL2XYZ SNR?", "K1ABC CMD QSY 14078", "K1ABC HEARING W1AW DL2XYZ",
    "@NTS MSG RADIOGRAM", "@ALLCALL HELLO EVERYONE", "@GROUP/3 MEETING AT 2000Z",
    "HELLO WORLD THIS IS A TEST", "THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG 0123456789",
    "TNX FER QSO 73 ES GUD DX", "WX HR IS SUNNY 22C", "NAME IS STEFAN QTH BERLIN", "RIG HACKRF ANT DIPOL",
    "?!\"./-+ SPECIAL", "ÄÖÜ TEST", "A", "  TWO  SPACES  ", "`DL1ABC/P JO62", "`K1ABC/P SNR -10",
    "DL2XYZ/P SNR?", "PA/DL2XYZ ACK", "W1AW/P MSG HI", "TEST 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15",
    "CQ CQ CQ DE DL1ABC JO62 PSE K", "K1ABC HELLO", "W1AW HELLO HOW ARE YOU TODAY",
]


def _u(t: str) -> str:
    """Maskierung des Referenzwerkzeugs aufheben (Rückstrich + uXXXX, doppelter Rückstrich)."""
    return re.sub(r"\\(\\|u[0-9a-f]{4})", lambda m: "\\" if m.group(1) == "\\" else chr(int(m.group(1)[1:], 16)), t)


def main(ref: str) -> None:
    rng = random.Random(4711)
    faelle = []
    for t in TEXTE:
        for _ in range(3):
            faelle.append((rng.choice(EIGENE), "JO62", rng.choice(GEGEN), rng.choice([0, 0, 1]),
                           rng.choice([0, 0, 0, 1]), rng.choice(SUBMODI), t))
    for e in EIGENE:
        for t in ("HB JO62", "CQ CQ CQ JO62", "K1ABC SNR?", "K1ABC/P ACK", "HELLO", "K1ABC MSG TEST"):
            for sm in SUBMODI:
                faelle.append((e, "JO62", "", 0, 0, sm, t))
    eingabe = "".join("B\t" + "\t".join(map(str, f[:6])) + "\t" + f[6] + "\n" for f in faelle)
    aus = subprocess.run([ref], input=eingabe, capture_output=True, text=True, check=True).stdout.splitlines()
    bauen = []
    rahmen = set()
    for f, z in zip(faelle, aus):
        teile = z.split("\t")
        fr = [x.rsplit(":", 1) for x in teile[0].split("|") if x]
        bauen.append({"eigen": f[0], "grid": f[1], "gewaehlt": f[2], "ident": f[3], "daten": f[4], "submodus": f[5],
                      "text": f[6], "rahmen": [[a, int(b)] for a, b in fr], "an": teile[1], "befehl": teile[2],
                      "zahl": teile[3]})
        rahmen |= {(a, int(b)) for a, b in fr}
    for _ in range(600):
        rahmen.add(("".join(rng.choice(ALPHABET72) for _ in range(12)), rng.randrange(8)))
    rahmen = sorted(rahmen)
    eingabe = "".join(f"D\t{a}\t{b}\t0\n" for a, b in rahmen)
    aus = subprocess.run([ref], input=eingabe, capture_output=True, text=True, check=True).stdout.splitlines()
    entpacken = []
    for (a, b), z in zip(rahmen, aus):
        t = z.split("\t")
        entpacken.append({"rahmen": a, "bits": b, "art": int(t[0]), "hb": t[1] == "1", "alt": t[2] == "1",
                          "compound": _u(t[3]), "gerichtet": [_u(x) for x in t[4].split("|")] if t[4] else [],
                          "extra": _u(t[5]), "text": _u(t[6])})
    ziel = Path(__file__).resolve().parents[2] / "tests" / "daten" / "js8_referenz.json"
    ziel.write_text(json.dumps({"quelle": "JS8Call a7ff1be (varicode.cpp, decodedtext.cpp)", "bauen": bauen,
                                "entpacken": entpacken}, ensure_ascii=False, indent=0))
    print(ziel, len(bauen), "Bau-Fälle", len(entpacken), "Entpack-Fälle")


if __name__ == "__main__":
    main(sys.argv[1])
