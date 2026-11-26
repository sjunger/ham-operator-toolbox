"""Abhängigkeiten von Fortran/C-Quellen aus WSJT-X lib/ ermitteln und in native/<ziel>/wsjtx kopieren.

Aufruf: python werkzeuge/wsjtx_abhaengigkeiten.py <wsjtx>/lib native/jt jt65_decode.f90 jt4_decode.f90 jt4.f90 gen65.f90 gen4.f90
Baut wiederholt mit CMake (Vorlage CMakeLists.vorlage) und zieht fehlende Module und Unterprogramme nach."""
import re, sys, pathlib, shutil, subprocess
LIB = pathlib.Path(sys.argv[1]); ZIEL = pathlib.Path(sys.argv[2]); start = sys.argv[3:]
idx_sub, idx_mod = {}, {}
UNTER = ("", "77bit/", "ft8/", "ft4/", "ftrsd/", "fst4/")
quellen = [f for u in UNTER for muster in ("*.f90", "*.f", "*.c", "*.F90") for f in LIB.glob(u + muster)
           if not (u == "ftrsd/" and f.suffix != ".c")]
def finde(name):
    for u in UNTER:
        if (LIB / u / name).exists():
            return LIB / u / name
    return None
for f in quellen:
    t = f.read_text(errors="replace")
    if f.suffix == ".c":
        for m in re.finditer(r"^[A-Za-z_][\w \*]*?\b(\w+)\s*\([^;{]*\)\s*\{", t, re.M):
            idx_sub.setdefault(m.group(1).lower().rstrip("_"), f)
        continue
    for m in re.finditer(r"^\s*(?:(?:recursive|pure|elemental|integer(?:\*\d)?|real(?:\*\d)?|logical(?:\*\d)?|complex(?:\*\d)?|character\*?\d*|double precision)\s+)*(subroutine|function)\s+(\w+)", t, re.M | re.I):
        idx_sub.setdefault(m.group(2).lower(), f)
    for m in re.finditer(r"^\s*module\s+(?!procedure)(\w+)", t, re.M | re.I):
        idx_mod.setdefault(m.group(1).lower(), f)
    for m in re.finditer(r"bind\s*\(\s*c\s*,\s*name\s*=\s*['\"](\w+)['\"]", t, re.I):
        idx_sub.setdefault(m.group(1).lower(), f)
gewaehlt = []
def nimm(f):
    if f not in gewaehlt:
        gewaehlt.append(f)
        if f.suffix != ".c":
            for m in re.finditer(r"^\s*use\s+(\w+)", f.read_text(errors="replace"), re.M | re.I):
                g = idx_mod.get(m.group(1).lower())
                if g: nimm(g)
for s in start: nimm(LIB / s)
for f in gewaehlt: print(f.relative_to(LIB))
print('---')

# --- Schleife: bauen, fehlende Symbole nachziehen ---
J = ZIEL
def cmake_schreiben():
    (J / "wsjtx").mkdir(exist_ok=True)
    for f in gewaehlt:
        d = J / "wsjtx" / f.name
        if not d.exists(): shutil.copy(f, d)
    for h in list(LIB.glob("*.h")) + list(LIB.glob("*.f03")) + list(LIB.glob("*.f90")):
        pass
    namen = " ".join("${W}/" + f.name for f in gewaehlt)
    vorlage = (J / "CMakeLists.vorlage").read_text()
    (J / "CMakeLists.txt").write_text(vorlage.replace("@QUELLEN@", namen))
for runde in range(60):
    cmake_schreiben()
    r = subprocess.run("cmake -S . -B build -G Ninja -DCMAKE_Fortran_COMPILER=gfortran >/dev/null && cmake --build build 2>&1",
                       shell=True, cwd=J, capture_output=True, text=True)
    aus = r.stdout + r.stderr
    if r.returncode == 0:
        print("FERTIG nach", runde, "Runden"); break
    neu = set()
    for m in re.finditer(r'"_(\w+?)_?", referenced from', aus):
        neu.add(m.group(1).lower().rstrip("_"))
    for m in re.finditer(r"Cannot open module file '(\w+)\.mod'", aus):
        g = idx_mod.get(m.group(1).lower()); g and nimm(g)
    for m in re.finditer(r"(?:Cannot open included file '|fatal error: '|No such file or directory.*?)([\w.]+\.(?:f90|h|f03|inc|f))", aus):
        q = finde(m.group(1)) or LIB / m.group(1)
        if q.exists() and not (J / "wsjtx" / q.name).exists(): shutil.copy(q, J / "wsjtx" / q.name); neu.add("#")
    vorher = len(gewaehlt)
    fehlend = []
    for s in neu:
        if s == "#": continue
        s2 = re.sub(r"^__(\w+)_MOD_", "", s)
        f = idx_sub.get(s2) or idx_sub.get(s2.rstrip("_"))
        if f: nimm(f)
        else: fehlend.append(s)
    if len(gewaehlt) == vorher and "#" not in neu:
        print("HÄNGT. fehlend:", fehlend); print(aus[-3000:]); break
print("Dateien:", len(gewaehlt))
