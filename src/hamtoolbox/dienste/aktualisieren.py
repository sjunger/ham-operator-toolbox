"""Update aus der App: neue Version auf GitHub suchen, ZIP laden und prüfen, Programmdateien austauschen.

Ablauf
1. `suchen()` fragt die Releases des Projekts ab (nur diese Abfrage, keine Angaben über den Nutzer).
2. `vorbereiten()` lädt das ZIP für dieses System, vergleicht Größe und SHA-256 mit den Angaben von GitHub, entpackt
   es in einen Arbeitsordner und lässt die neue Version dort einmal mit `--check` laufen. Bis hierher ist am
   installierten Programm nichts verändert.
3. `starten()` startet die NEUE Version mit `--install-update`; die App beendet sich. `einsetzen()` wartet auf das
   Ende, legt die alten Programmdateien beiseite, setzt die neuen ein und startet das Programm. Bei einem Fehler
   kommen die alten Dateien zurück. Das Ergebnis liest die App beim nächsten Start (`ergebnis()`).

Angefasst werden nur die Dateien und Ordner des Pakets selbst; Einstellungen und Log liegen ohnehin woanders.
Die Prüfsumme von GitHub schützt vor Übertragungsfehlern und fremden Servern, nicht vor einem übernommenen Konto. Dafür
ist die GPG-Unterschrift da (`signatur.py`): Liegt der öffentliche Schlüssel dem Programm bei, zählen nur Releases mit
SHA256SUMS und SHA256SUMS.asc, und geladen wird nur, was der Schlüssel des Projekts unterschrieben hat. Ohne Schlüssel
(noch keiner erzeugt) bleibt es bei der Prüfsumme.
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from hamtoolbox import APP_NAME, __version__
from hamtoolbox.dienste import pfade, signatur
from hamtoolbox.nativ import OHNE_FENSTER

log = logging.getLogger(__name__)

PROJEKT = "sjunger/ham-operator-toolbox"
RELEASES_URL = f"https://api.github.com/repos/{PROJEKT}/releases?per_page=20"
SEITE_URL = f"https://github.com/{PROJEKT}/releases"
DOWNLOAD_PRAEFIX = f"https://github.com/{PROJEKT}/releases/download/"
ZEITLIMIT_S = 30.0
PRUEFEN_ALLE_S = 24 * 3600.0
ARBEITSORDNER = "_update"
SCHALTER = "--install-update"
SUMMEN, UNTERSCHRIFT = "SHA256SUMS", "SHA256SUMS.asc"


class UpdateFehler(Exception):
    """Meldung für den Nutzer."""


class Abgebrochen(Exception):
    pass


# --- Versionen -----------------------------------------------------------------------------------------------------
def version_schluessel(text: str) -> tuple[int, int, int, int, int] | None:
    """„v0.19.0-beta.4“ → vergleichbares Tupel (alpha < beta < rc < fertige Version), None = keine Version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?", text.strip())
    if not m:
        return None
    stufe = {"alpha": 0, "beta": 1, "rc": 2, None: 3}[m[4]]
    return int(m[1]), int(m[2]), int(m[3]), stufe, int(m[5] or 0)


@dataclass(frozen=True)
class Datei:
    name: str
    url: str
    groesse: int
    sha256: str


@dataclass(frozen=True)
class Neu:
    version: str
    aenderungen: str                  # Markdown, alle Versionen seit der eigenen
    datei: Datei | None               # None: kein Paket für dieses System
    summen_url: str = ""              # leer: Release ohne Unterschrift
    unterschrift_url: str = ""


def system() -> tuple[str, str]:
    os_ = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
    m = platform.machine().lower()
    return os_, {"amd64": "x86_64", "aarch64": "arm64"}.get(m, m)


def _aenderungen(text: str) -> str:
    """Beschreibung ohne den Download-Teil: ab der ersten Überschrift „###“."""
    i = ("\n" + text.replace("\r\n", "\n")).find("\n### ")
    return text.replace("\r\n", "\n")[i:].strip() if i >= 0 else ""


def _adressen(release: dict) -> dict[str, str]:
    """{Dateiname: Adresse} der Dateien eines Release, nur vom eigenen Projekt."""
    return {str(a.get("name")): str(a["browser_download_url"]) for a in release.get("assets", [])
            if str(a.get("browser_download_url", "")).startswith(DOWNLOAD_PRAEFIX)}


def auswerten(releases: list[dict], eigene: str = __version__, os_arch: tuple[str, str] | None = None,
              signiert: bool | None = None) -> Neu | None:
    """Neueste passende Version oder None. Wer eine fertige Version benutzt, bekommt keine Vorabversion angeboten.
    `signiert`: nur Releases mit Unterschrift (Vorgabe: sobald dem Programm ein Schlüssel beiliegt). Frisch gebaute
    Releases erscheinen dadurch erst, wenn der Herausgeber sie unterschrieben hat."""
    if signiert is None:
        signiert = bool(signatur.projektschluessel())
    ich = version_schluessel(eigene)
    if ich is None:
        return None
    neuere = []
    for r in releases:
        v = version_schluessel(str(r.get("tag_name", "")))
        if r.get("draft") or v is None or v <= ich or (ich[3] == 3 and v[3] != 3):
            continue
        if signiert and not {SUMMEN, UNTERSCHRIFT} <= _adressen(r).keys():
            log.info("Release %s is not signed (yet) – ignored", r.get("tag_name"))
            continue
        neuere.append((v, r))
    if not neuere:
        return None
    neuere.sort(key=lambda x: x[0], reverse=True)
    version = str(neuere[0][1]["tag_name"]).removeprefix("v")
    name = "HAM-Operator-Toolbox-{}-{}-{}.zip".format(version, *(os_arch or system()))
    datei = None
    for a in neuere[0][1].get("assets", []):
        summe = str(a.get("digest") or "")
        if a.get("name") == name and re.fullmatch(r"sha256:[0-9a-f]{64}", summe) and \
                str(a.get("browser_download_url", "")).startswith(DOWNLOAD_PRAEFIX):
            datei = Datei(name, a["browser_download_url"], int(a["size"]), summe[7:])
    texte = [f"## Version {str(r['tag_name']).removeprefix('v')}\n\n{_aenderungen(str(r.get('body') or ''))}"
             for _v, r in neuere]
    adressen = _adressen(neuere[0][1])
    return Neu(version, "\n\n".join(texte), datei, adressen.get(SUMMEN, ""), adressen.get(UNTERSCHRIFT, ""))


def _oeffnen(url: str):
    anfrage = urllib.request.Request(url, headers={"User-Agent": "HAM-Operator-Toolbox"})
    return urllib.request.urlopen(anfrage, timeout=ZEITLIMIT_S)          # noqa: S310 (feste https-Adressen)


def suchen() -> Neu | None:
    with _oeffnen(RELEASES_URL) as antwort:
        return auswerten(json.loads(antwort.read().decode("utf-8")))


# --- Wo liegt das Programm? ----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Ort:
    """`ordner`: dort liegen die Programmdateien; `programm`: App-Bündel (macOS) bzw. Programmdatei."""
    ordner: Path
    programm: Path
    arbeit: Path


def ort(programmdatei: str | None = None) -> Ort | None:
    """Ort des installierten Pakets, None beim Start aus dem Quelltext."""
    if programmdatei is None:
        if not getattr(sys, "frozen", False):
            return None
        programmdatei = sys.executable
    p = Path(programmdatei)
    if sys.platform == "darwin":
        app = next((x for x in p.parents if x.suffix == ".app"), None)
        if app is None:
            return None
        return Ort(app.parent, app, pfade.cache_dir() / "update")
    return Ort(p.parent, p, p.parent / ARBEITSORDNER)


def hindernis(o: Ort | None) -> str | None:
    """Warum sich das Programm hier nicht selbst austauschen kann (Meldung), None = es geht."""
    if o is None:
        return "The program runs from the source code. Please update it with git."
    if "/AppTranslocation/" in str(o.programm):
        return ("macOS runs the program from a protected copy. Please move “HAM Operator Toolbox.app” to the folder "
                "Applications with the Finder, start it there and try again.")
    if sys.platform != "darwin":
        try:
            kopf = (o.ordner / "README.txt").read_text(encoding="utf-8", errors="replace")[:len(APP_NAME)]
        except OSError:
            kopf = ""
        if not (o.ordner / "_internal").is_dir() or kopf != APP_NAME:
            return "The program folder does not look like the unpacked ZIP file."
    probe = o.ordner / f".ham-update-{os.getpid()}"
    try:
        probe.mkdir()
        probe.rmdir()
    except OSError:
        return f"The program folder cannot be changed (no write access): {o.ordner}"
    return None


# --- Laden, prüfen, entpacken --------------------------------------------------------------------------------------
def _ordner_leeren(p: Path) -> None:
    if p.is_symlink():
        raise UpdateFehler(f"Unexpected link: {p}")
    if p.exists():
        shutil.rmtree(p)
    p.mkdir(parents=True)


def laden(d: Datei, ziel: Path, fortschritt: Callable[[float], None], halt: threading.Event) -> None:
    summe, n = hashlib.sha256(), 0
    with _oeffnen(d.url) as antwort, open(ziel, "wb") as f:
        while block := antwort.read(1 << 18):
            if halt.is_set():
                raise Abgebrochen
            n += len(block)
            if n > d.groesse:
                break
            summe.update(block)
            f.write(block)
            fortschritt(n / d.groesse)
    if n != d.groesse or summe.hexdigest() != d.sha256:
        ziel.unlink(missing_ok=True)
        raise UpdateFehler("The downloaded file is incomplete or changed (checksum does not match). Please try again.")


def unterschrift_pruefen(neu: Neu) -> None:
    """Prüfsumme des Pakets mit der unterschriebenen Liste vergleichen. Ohne beiliegenden Schlüssel: nichts zu tun."""
    schluessel = signatur.projektschluessel()
    if not schluessel:
        return
    if not neu.summen_url or not neu.unterschrift_url:
        raise UpdateFehler("This version is not signed. Nothing was changed.")
    teile = []
    for url in (neu.summen_url, neu.unterschrift_url):
        with _oeffnen(url) as antwort:
            teile.append(antwort.read(1 << 16))
    try:
        k = signatur.pruefen(teile[0], teile[1].decode("ascii", "replace"), schluessel)
        summe = signatur.pruefsummen(teile[0]).get(neu.datei.name)
    except signatur.SignaturFehler as exc:
        raise UpdateFehler(f"The signature of the new version is not valid ({exc}). Please do not install this "
                           "version. Nothing was changed.") from exc
    if summe != neu.datei.sha256:
        raise UpdateFehler("The file on GitHub is not the one that was signed. Please do not install this version. "
                           "Nothing was changed.")
    log.info("Update %s: signature valid, key %s", neu.version, k.fingerabdruck)


def _sicher(name: str) -> PurePosixPath:
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name or not p.parts:
        raise UpdateFehler(f"Unexpected path in the ZIP file: {name}")
    return p


def entpacken(zip_: Path, ziel: Path) -> None:
    """ZIP in `ziel` entpacken, ohne den obersten Ordner (HAM-Operator-Toolbox-<Version>-…)."""
    with zipfile.ZipFile(zip_) as z:
        eintraege = [(i, _sicher(i.filename)) for i in z.infolist()]
        oben = {p.parts[0] for _i, p in eintraege if p.parts[0] != "__MACOSX"}
        if len(oben) != 1:
            raise UpdateFehler("The ZIP file has an unexpected structure.")
        if sys.platform == "darwin":                       # ditto erhält Signatur, Rechte und Links im App-Bündel
            roh = ziel.parent / "raw"
            _ordner_leeren(roh)
            subprocess.run(["ditto", "-x", "-k", str(zip_), str(roh)], check=True, capture_output=True)
            os.rename(roh / oben.pop(), ziel)
            shutil.rmtree(roh)
            return
        ziel.mkdir(parents=True)
        links = []
        for i, p in eintraege:
            teile = p.parts[1:]
            if not teile:
                continue
            aus = ziel.joinpath(*teile)
            modus = i.external_attr >> 16
            if i.is_dir():
                aus.mkdir(parents=True, exist_ok=True)
                continue
            aus.parent.mkdir(parents=True, exist_ok=True)
            if stat.S_ISLNK(modus):
                links.append((aus, z.read(i).decode("utf-8")))
                continue
            with z.open(i) as q, open(aus, "wb") as f:
                shutil.copyfileobj(q, f, 1 << 20)
            if modus & 0o777 and os.name == "posix":
                aus.chmod(modus & 0o755)
        for aus, nach in links:                             # zuletzt: nie durch einen Link hindurch schreiben
            if not (aus.parent / nach).resolve().is_relative_to(ziel.resolve()):
                raise UpdateFehler(f"Unexpected link in the ZIP file: {aus.name}")
            aus.symlink_to(nach)


def _umgebung() -> dict[str, str]:
    """Umgebung für ein anderes Programmpaket: ohne die Angaben, die PyInstaller der laufenden App mitgibt."""
    u = {k: w for k, w in os.environ.items() if not k.startswith("_PYI")}
    u["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for name in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
        alt = u.pop(name + "_ORIG", None)
        if alt is not None:
            u[name] = alt
        elif getattr(sys, "frozen", False):
            u.pop(name, None)
    return u


def programm_in(ordner: Path) -> Path:
    """Startbare Programmdatei in einem entpackten Paket."""
    if sys.platform == "darwin":
        return ordner / f"{APP_NAME}.app" / "Contents" / "MacOS" / APP_NAME
    return ordner / (APP_NAME + (".exe" if sys.platform == "win32" else ""))


def _fehlende(text: str) -> set[str]:
    return {z[8:34].strip() for z in text.splitlines() if z.startswith("  FAIL")}


def probelauf(ordner: Path, version: str) -> None:
    """Neue Version im Arbeitsordner mit --check laufen lassen: startet sie auf diesem Rechner, ist es die erwartete
    Version, und fehlt ihr nichts, was die laufende hat?"""
    programm, bericht = programm_in(ordner), ordner.parent / "check.txt"
    bericht.unlink(missing_ok=True)
    try:
        subprocess.run([str(programm), "--check", str(bericht)], timeout=180, env=_umgebung(), check=False,
                       capture_output=True, creationflags=OHNE_FENSTER)
        text = bericht.read_text(encoding="utf-8")
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpdateFehler("The new version does not start on this computer. Perhaps a virus scanner blocks it. "
                           "Nothing was changed.") from exc
    if not text.startswith(f"{APP_NAME} {version} "):
        raise UpdateFehler("The downloaded program is not the expected version. Nothing was changed.")
    fehlt = _fehlende(text)
    if fehlt:
        from hamtoolbox import pruefung
        fehlt -= {name for name, ok, _info in pruefung.bericht() if not ok}
    if fehlt:
        raise UpdateFehler(f"Parts of the new version do not work here: {', '.join(sorted(fehlt))}. Nothing was changed.")


def vorbereiten(neu: Neu, o: Ort, fortschritt: Callable[[str, float], None], halt: threading.Event) -> Path:
    """Alles bis zum Austausch; Rückgabe: Plandatei für `starten()`."""
    if neu.datei is None:
        raise UpdateFehler("There is no package for this computer.")
    grund = hindernis(o)
    if grund:
        raise UpdateFehler(grund)
    try:
        _ordner_leeren(o.arbeit)
        # ZIP, entpackte neue Version, deren Kopie – und etwas Luft
        if shutil.disk_usage(o.arbeit).free < neu.datei.groesse * 8:
            raise UpdateFehler(f"Not enough free disk space (about {neu.datei.groesse * 8 / 1e9:.1f} GB needed).")
        fortschritt("Checking the signature …", -1)
        unterschrift_pruefen(neu)
        zip_ = o.arbeit / "update.zip"
        laden(neu.datei, zip_, lambda a: fortschritt("Downloading …", a), halt)
        fortschritt("Unpacking …", -1)
        entpacken(zip_, o.arbeit / "new")
        zip_.unlink()
        if halt.is_set():
            raise Abgebrochen
        fortschritt("Testing the new version …", -1)
        probelauf(o.arbeit / "new", neu.version)
        if halt.is_set():
            raise Abgebrochen
    except (Abgebrochen, UpdateFehler):
        shutil.rmtree(o.arbeit, ignore_errors=True)
        raise
    except (OSError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        shutil.rmtree(o.arbeit, ignore_errors=True)
        raise UpdateFehler(f"The update could not be prepared: {exc}") from exc
    plan = {"pid": os.getpid(), "ordner": str(o.ordner), "programm": str(o.programm), "arbeit": str(o.arbeit),
            "version": neu.version, "vorher": __version__}
    datei = o.arbeit / "plan.json"
    datei.write_text(json.dumps(plan), encoding="utf-8")
    return datei


# --- Austausch (läuft in der neuen Version, nachdem sich die alte beendet hat) ---------------------------------------
def _loesen(befehl: list[str]) -> None:
    """Programm unabhängig von diesem Prozess starten."""
    extra = {"creationflags": 0x00000008 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen(befehl, env=_umgebung(), cwd=str(Path.home()), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)


def starten(plandatei: Path) -> None:
    """Austausch anstoßen; die App muss sich danach sofort beenden."""
    _loesen([str(programm_in(plandatei.parent / "new")), SCHALTER, str(plandatei)])


def warte_auf_ende(pid: int, hoechstens_s: float) -> bool:
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        griff = k.OpenProcess(0x00100000, False, pid)                   # SYNCHRONIZE
        if not griff:
            return True
        try:
            return k.WaitForSingleObject(ctypes.c_void_p(griff), int(hoechstens_s * 1000)) == 0
        finally:
            k.CloseHandle(ctypes.c_void_p(griff))
    ende = time.monotonic() + hoechstens_s
    while time.monotonic() < ende:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            pass
        time.sleep(0.2)
    return False


def _verschieben(von: Path, nach: Path, geduld_s: float) -> None:
    """Umbenennen; unter Windows halten Virenscanner oder ein endendes rigctld Dateien manchmal kurz fest."""
    ende = time.monotonic() + geduld_s
    while True:
        try:
            os.rename(von, nach)
            return
        except PermissionError:
            if time.monotonic() > ende:
                raise
            time.sleep(0.5)
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise
            shutil.move(str(von), str(nach))                            # anderer Datenträger
            return


def _kopieren(von: Path, nach: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(["ditto", str(von), str(nach)], check=True, capture_output=True)
    elif von.is_dir() and not von.is_symlink():
        shutil.copytree(von, nach, symlinks=True)
    else:
        shutil.copy2(von, nach, follow_symlinks=False)


def _weg(p: Path) -> None:
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    else:
        p.unlink(missing_ok=True)


def tauschen(ordner: Path, arbeit: Path, namen: dict[str, str], geduld_s: float = 30.0) -> None:
    """Einträge aus arbeit/new in `ordner` einsetzen ({Name im Paket: Name am Ziel}), vorhandene nach arbeit/old.
    Erst kopieren, dann nur noch umbenennen; bei einem Fehler alles zurück."""
    bereit, alt = arbeit / "ready", arbeit / "old"
    _ordner_leeren(bereit)
    _ordner_leeren(alt)
    for name in namen:
        _kopieren(arbeit / "new" / name, bereit / name)
    beiseite: list[Path] = []
    eingesetzt: list[Path] = []
    try:
        for name, am_ziel in namen.items():
            ziel = ordner / am_ziel
            if os.path.lexists(ziel):
                _verschieben(ziel, alt / am_ziel, geduld_s)
                beiseite.append(ziel)
            eingesetzt.append(ziel)
            _verschieben(bereit / name, ziel, geduld_s)
    except Exception:
        for ziel in reversed(eingesetzt):
            _weg(ziel)
        for ziel in reversed(beiseite):
            _verschieben(alt / ziel.name, ziel, geduld_s)
        raise


def _ergebnisdatei() -> Path:
    return pfade.cache_dir() / "update-result.json"


def _namen(ordner: Path, programm: Path, neu: Path) -> dict[str, str]:
    """Was ausgetauscht wird: {Name im Paket: Name am Ziel}. Auf dem Mac liegt das Bündel oft allein in „Programme“ oder
    zwischen fremden Dateien; Handbuch, README usw. nur dann, wenn es der entpackte Paketordner ist."""
    namen = {p.name: p.name for p in sorted(neu.iterdir())}
    if sys.platform != "darwin":
        return namen
    buendel = {f"{APP_NAME}.app": programm.name}
    try:
        kopf = (ordner / "README.txt").read_text(encoding="utf-8", errors="replace")[:len(APP_NAME)]
        paketordner = kopf == APP_NAME and all((ordner / n).exists() for n in ("Change.txt", "LICENCE.txt", "licences"))
    except OSError:
        paketordner = False
    return namen | buendel if paketordner else buendel


def einsetzen(plandatei: str, geduld_s: float = 30.0, warten_s: float = 90.0) -> int:
    """Aufruf `--install-update <Plan>` der neuen Version."""
    plan = json.loads(Path(plandatei).read_text(encoding="utf-8"))
    ordner, programm, arbeit = Path(plan["ordner"]), Path(plan["programm"]), Path(plan["arbeit"])
    namen = _namen(ordner, programm, arbeit / "new")
    erg = {"ok": True, "version": plan["version"], "vorher": plan["vorher"], "arbeit": str(arbeit), "fehler": ""}
    if not warte_auf_ende(int(plan["pid"]), warten_s):
        erg |= {"ok": False, "fehler": "the running program did not close in time"}
    else:
        try:
            tauschen(ordner, arbeit, namen, geduld_s)
            (arbeit / "done").touch()                                 # ab jetzt darf old/ weg
        except (OSError, shutil.Error, subprocess.SubprocessError, UpdateFehler) as exc:
            log.exception("Update failed")
            erg |= {"ok": False, "fehler": str(exc)}
    log.info("Update %s → %s: %s", plan["vorher"], plan["version"], "done" if erg["ok"] else erg["fehler"])
    _ergebnisdatei().write_text(json.dumps(erg), encoding="utf-8")
    if sys.platform == "darwin":
        befehl = ["open", "-n"]
        if os.environ.get(pfade.UMGEBUNG):
            befehl += ["--env", f"{pfade.UMGEBUNG}={os.environ[pfade.UMGEBUNG]}"]
        _loesen([*befehl, str(programm)])
    else:
        _loesen([str(programm)])
    return 0 if erg["ok"] else 1


def ergebnis() -> dict | None:
    """Ergebnis eines Updates nach dem Neustart, genau einmal."""
    d = _ergebnisdatei()
    try:
        erg = json.loads(d.read_text(encoding="utf-8"))
        d.unlink()
        return erg
    except (OSError, ValueError):
        return None


def aufraeumen(o: Ort | None, versuche: int = 10) -> None:
    """Arbeitsordner löschen (die neue Version endet kurz nach dem Start des Programms; Windows hält sie so lange)."""
    if o is None:
        return
    alt = o.arbeit / "old"
    if alt.is_dir() and any(alt.iterdir()) and not (o.arbeit / "done").exists():
        log.warning("Old program files were kept in %s", alt)           # Austausch unvollständig: nichts löschen
        return
    for _ in range(versuche):
        shutil.rmtree(o.arbeit, ignore_errors=True)
        if not o.arbeit.exists():
            break
        time.sleep(3.0)
