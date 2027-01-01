#!/usr/bin/env bash
# Native Bibliotheken für HAM Operator Toolbox bauen und nach src/hamtoolbox/_native kopieren:
#  - libftxc: FT8/FT4 (libftx, C++) und Q65-Codec (WSJT-X, C)
#  - libjttyc: JTTY (WSJT-X 3.2.0-rc1, Fortran; braucht gfortran und FFTW: brew install gcc fftw)
#  - libjtc:   JT65 und JT4 (WSJT-X, Fortran/C)
#  - libmskc:  MSK144 (WSJT-X, Fortran/C)
#  - libdatvc: DATV-Empfang (Viterbi, QPSK-PLL; C)
#  - libjs8c:  JS8 (JS8Call, C++; braucht FFTW, Boost und Eigen: brew install fftw boost; tools/js8_quellen.sh)
#  - libwsprc und hamtoolbox-wsprd: WSPR (WSJT-X lib/wsprd, C/Fortran)
#  - libfst4c: FST4 und FST4W (WSJT-X, Fortran)
#  - hamtoolbox-ardop: ARDOP-Modem (ardopcf, C)
#  - liblqc:   LQ8 (lq_lib, C++)
#  - libm17c:  M17-Kanalkodierung (libm17 des M17 Project, C)
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
# gfortran schreibt den vollen Quellpfad in die Bibliothek (Fehlerorte), -ffile-prefix-map hilft dort nicht. Deshalb
# über einen neutralen Verweis bauen, damit weder Ordnername noch Benutzername im Ergebnis stehen (nicht unter
# MSYS2, dort legt ln -s eine Kopie an; in GitHub Actions ist der Pfad ohnehin neutral).
if [[ "$(uname -s)" != MINGW* ]]; then
  NEUTRAL="${TMPDIR:-/tmp}"; NEUTRAL="${NEUTRAL%/}/ham-operator-toolbox"
  if [ "$HIER" != "$NEUTRAL/native" ]; then
    ln -sfn "$(cd "$HIER/.." && pwd -P)" "$NEUTRAL"
    exec "$NEUTRAL/native/$(basename "$0")" "$@"
  fi
fi
# Keine Baupfade in den Binärdateien (Fortran-Fehlerorte, __FILE__, Debug-Infos): Repository-Wurzel → „.“
WURZEL="$(cd "$HIER/.." && pwd)"
PFAD_KARTE="-ffile-prefix-map=$WURZEL=."
export CFLAGS="${CFLAGS:-} $PFAD_KARTE" CXXFLAGS="${CXXFLAGS:-} $PFAD_KARTE" FFLAGS="${FFLAGS:-} $PFAD_KARTE"
ZIEL="$HIER/../src/hamtoolbox/_native"
mkdir -p "$ZIEL"
cmake -S "$HIER/libftx" -B "$HIER/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -G Ninja >/dev/null
cmake --build "$HIER/build" --target ftxc
rm -f "$ZIEL"/libftxc.*; cp "$HIER"/build/libftxc.* "$ZIEL"/   # erst löschen: neue Datei statt Überschreiben (macOS-Signatur)
# DATV-Kerne (Viterbi, QPSK-PLL): eine C-Datei, ohne CMake
case "$(uname)" in Darwin) DATV=libdatvc.dylib ;; *) DATV=libdatvc.so ;; esac
rm -f "$ZIEL/$DATV"
cc -O3 $PFAD_KARTE -shared -fPIC -o "$ZIEL/$DATV" "$HIER/datv/datv.c" -lm
# ARDOP: Modem ardopcf als Hilfsprogramm (C)
cmake -S "$HIER/ardop" -B "$HIER/ardop/build" -DCMAKE_BUILD_TYPE=Release -G Ninja >/dev/null
cmake --build "$HIER/ardop/build"
rm -f "$ZIEL"/hamtoolbox-ardop; cp "$HIER"/ardop/build/hamtoolbox-ardop "$ZIEL"/
# M17: Referenzbibliothek libm17 (C, ohne Fortran)
cmake -S "$HIER/m17" -B "$HIER/m17/build" -DCMAKE_BUILD_TYPE=Release -G Ninja >/dev/null
cmake --build "$HIER/m17/build"
rm -f "$ZIEL"/libm17c.*; cp "$HIER"/m17/build/libm17c.* "$ZIEL"/
# LQ8: lq_lib (C++)
cmake -S "$HIER/lq" -B "$HIER/lq/build" -DCMAKE_BUILD_TYPE=Release -G Ninja >/dev/null
cmake --build "$HIER/lq/build"
rm -f "$ZIEL"/liblqc.*; cp "$HIER"/lq/build/liblqc.* "$ZIEL"/
# JS8: Eigen-Kopfdateien bei Bedarf holen (vendor/Eigen, nicht im Repository)
"$HIER/../tools/js8_quellen.sh" >/dev/null
cmake -S "$HIER/js8" -B "$HIER/js8/build" -DCMAKE_BUILD_TYPE=Release -G Ninja >/dev/null
cmake --build "$HIER/js8/build"
rm -f "$ZIEL"/libjs8c.*; cp "$HIER"/js8/build/libjs8c.* "$ZIEL"/
if command -v gfortran >/dev/null; then
  cmake -S "$HIER/jtty" -B "$HIER/jtty/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_Fortran_COMPILER=gfortran \
        -G Ninja >/dev/null
  cmake --build "$HIER/jtty/build"
  rm -f "$ZIEL"/libjttyc.*; cp "$HIER"/jtty/build/libjttyc.* "$ZIEL"/
  cmake -S "$HIER/jt" -B "$HIER/jt/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_Fortran_COMPILER=gfortran \
        -G Ninja >/dev/null
  cmake --build "$HIER/jt/build"
  rm -f "$ZIEL"/libjtc.*; cp "$HIER"/jt/build/libjtc.* "$ZIEL"/
  cmake -S "$HIER/msk" -B "$HIER/msk/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_Fortran_COMPILER=gfortran \
        -G Ninja >/dev/null
  cmake --build "$HIER/msk/build"
  rm -f "$ZIEL"/libmskc.*; cp "$HIER"/msk/build/libmskc.* "$ZIEL"/
  cmake -S "$HIER/wspr" -B "$HIER/wspr/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_Fortran_COMPILER=gfortran \
        -G Ninja >/dev/null
  cmake --build "$HIER/wspr/build"
  rm -f "$ZIEL"/libwsprc.* "$ZIEL"/hamtoolbox-wsprd
  cp "$HIER"/wspr/build/libwsprc.* "$HIER"/wspr/build/hamtoolbox-wsprd "$ZIEL"/
  cmake -S "$HIER/fst4" -B "$HIER/fst4/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_Fortran_COMPILER=gfortran \
        -G Ninja >/dev/null
  cmake --build "$HIER/fst4/build"
  rm -f "$ZIEL"/libfst4c.*; cp "$HIER"/fst4/build/libfst4c.* "$ZIEL"/
else
  echo "Hinweis: gfortran fehlt – JTTY, JT65, JT4, MSK144, WSPR und FST4 werden nicht gebaut (brew install gcc)."
fi
# Debug-Infos und lokale Symbole entfernen (sonst stehen Pfade der Objektdateien in den Bibliotheken)
for f in "$ZIEL"/*; do
  case "$(uname)" in Darwin) strip -S -x "$f" 2>/dev/null || true ;; *) strip --strip-debug "$f" 2>/dev/null || true ;; esac
done
ls -l "$ZIEL"
