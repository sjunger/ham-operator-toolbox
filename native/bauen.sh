#!/usr/bin/env bash
# Native Bibliotheken für HAM Operator Toolbox bauen und nach src/hamtoolbox/_native kopieren:
#  - libftxc: FT8/FT4 (libftx, C++) und Q65-Codec (WSJT-X, C)
#  - libjttyc: JTTY (WSJT-X 3.2.0-rc1, Fortran; braucht gfortran und FFTW: brew install gcc fftw)
#  - libjtc:   JT65 und JT4 (WSJT-X, Fortran/C)
#  - libmskc:  MSK144 (WSJT-X, Fortran/C)
#  - libdatvc: DATV-Empfang (Viterbi, QPSK-PLL; C)
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
ZIEL="$HIER/../src/hamtoolbox/_native"
mkdir -p "$ZIEL"
cmake -S "$HIER/libftx" -B "$HIER/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -G Ninja >/dev/null
cmake --build "$HIER/build" --target ftxc
rm -f "$ZIEL"/libftxc.*; cp "$HIER"/build/libftxc.* "$ZIEL"/   # erst löschen: neue Datei statt Überschreiben (macOS-Signatur)
# DATV-Kerne (Viterbi, QPSK-PLL): eine C-Datei, ohne CMake
case "$(uname)" in Darwin) DATV=libdatvc.dylib ;; *) DATV=libdatvc.so ;; esac
rm -f "$ZIEL/$DATV"
cc -O3 -shared -fPIC -o "$ZIEL/$DATV" "$HIER/datv/datv.c" -lm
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
else
  echo "Hinweis: gfortran fehlt – JTTY, JT65, JT4 und MSK144 werden nicht gebaut (brew install gcc)."
fi
ls -l "$ZIEL"
