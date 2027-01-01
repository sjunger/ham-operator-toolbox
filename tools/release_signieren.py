"""Ein Release auf GitHub mit dem GPG-Schlüssel des Projekts unterschreiben (nur auf dem Rechner des Herausgebers).

    .venv/bin/python tools/release_signieren.py v0.19.0-beta.6

Der geheime Schlüssel (SCHLUESSEL unten) liegt nur im GPG-Schlüsselbund des Herausgebers. Öffentlichen Teil einmalig ins
Programm legen:

    .venv/bin/python tools/release_signieren.py --schluessel

Ablauf: Prüfsummen der Pakete von GitHub holen, prüfen, ob Tag und Dateien zum eigenen Stand passen, Liste SHA256SUMS
zeigen, nach einem Ja mit gpg unterschreiben (fragt nach dem Kennwort), Unterschrift wie im Programm prüfen und beide
Dateien an das Release hängen. Erst danach bietet das Programm das Update an.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
from hamtoolbox.dienste import signatur                                     # noqa: E402
from hamtoolbox.dienste.aktualisieren import PROJEKT, SUMMEN, UNTERSCHRIFT, version_schluessel   # noqa: E402

SCHLUESSEL = "D1A965941B2C6561C142818380881365E265FC05"
SCHLUESSELDATEI = REPO / "src" / "hamtoolbox" / "data" / "release-key.asc"
SYSTEME = ("linux-arm64", "linux-x86_64", "macos-arm64", "windows-x86_64")


def aus(*befehl: str) -> str:
    return subprocess.run(befehl, cwd=REPO, check=True, capture_output=True, text=True).stdout.strip()


def schluessel_ablegen() -> int:
    text = aus("gpg", "--armor", "--export-options", "export-minimal", "--export", SCHLUESSEL)
    liste = signatur.schluessel_lesen(text)
    if [k.fingerabdruck for k in liste] != [SCHLUESSEL]:
        print(f"Schlüssel {SCHLUESSEL} nicht gefunden oder nicht geeignet (RSA ab 3072 Bit oder Ed25519)")
        return 1
    if SCHLUESSELDATEI.exists() and SCHLUESSELDATEI.read_text() != text + "\n":
        print(f"{SCHLUESSELDATEI} enthält schon einen anderen Schlüssel – bitte von Hand ergänzen, nicht ersetzen.")
        return 1
    SCHLUESSELDATEI.write_text(text + "\n", encoding="ascii")
    print(f"Öffentlicher Schlüssel {liste[0].fingerabdruck} → {SCHLUESSELDATEI.relative_to(REPO)}")
    return 0


def summenliste(release: dict, version: str) -> bytes:
    """Inhalt von SHA256SUMS; ValueError, wenn etwas an den Dateien nicht stimmt."""
    zeilen = []
    erwartet = {f"HAM-Operator-Toolbox-{version}-{s}.zip" for s in SYSTEME}
    for a in release["assets"]:
        if a["name"] in (SUMMEN, UNTERSCHRIFT):
            continue
        if a["name"] not in erwartet:
            raise ValueError(f"unerwartete Datei {a['name']}")
        if a["uploader"]["login"] != "github-actions[bot]":
            raise ValueError(f"{a['name']} wurde nicht vom Release-Lauf hochgeladen, sondern von {a['uploader']['login']}")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", a.get("digest") or ""):
            raise ValueError(f"{a['name']}: keine Prüfsumme")
        erwartet.remove(a["name"])
        zeilen.append(f"{a['digest'][7:]}  {a['name']}\n")
    if erwartet:
        raise ValueError(f"es fehlt {', '.join(sorted(erwartet))}")
    return "".join(sorted(zeilen, key=lambda z: z[66:])).encode("ascii")


def main() -> int:
    if sys.argv[1:] == ["--schluessel"]:
        return schluessel_ablegen()
    if len(sys.argv) != 2 or version_schluessel(sys.argv[1]) is None:
        print(__doc__)
        return 2
    tag = "v" + sys.argv[1].removeprefix("v")
    erlaubt = signatur.projektschluessel()
    if not erlaubt:
        print("Noch kein Projektschlüssel im Programm: zuerst den Schlüssel erzeugen und --schluessel aufrufen.")
        return 1
    hier = aus("git", "rev-parse", f"{tag}^{{commit}}")
    dort = json.loads(aus("gh", "api", f"repos/{PROJEKT}/commits/{tag}"))["sha"]
    if hier != dort:
        print(f"Der Tag {tag} zeigt auf GitHub auf {dort[:10]}, hier auf {hier[:10]} – nicht unterschrieben.")
        return 1
    try:
        daten = summenliste(json.loads(aus("gh", "api", f"repos/{PROJEKT}/releases/tags/{tag}")), tag[1:])
    except ValueError as exc:
        print(f"Nicht unterschrieben: {exc}")
        return 1
    print(f"{tag} = {hier[:10]}\n\n{daten.decode()}")
    if input("Unterschreiben und an das Release hängen? (ja/nein) ").strip().lower() not in ("ja", "j"):
        return 1
    with tempfile.TemporaryDirectory() as t:
        summen, unterschrift = Path(t) / SUMMEN, Path(t) / UNTERSCHRIFT
        summen.write_bytes(daten)
        subprocess.run(["gpg", "--armor", "--detach-sign", "--local-user", f"{erlaubt[-1].fingerabdruck}!",
                        "--output", str(unterschrift), str(summen)], check=True)
        k = signatur.pruefen(daten, unterschrift.read_text(encoding="ascii"), erlaubt)
        subprocess.run(["gh", "release", "upload", tag, str(summen), str(unterschrift), "--repo", PROJEKT, "--clobber"],
                       check=True)
    print(f"Fertig: {tag} ist mit {k.fingerabdruck} unterschrieben.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
