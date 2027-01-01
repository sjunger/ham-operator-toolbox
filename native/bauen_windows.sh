#!/usr/bin/env bash
# Native Bibliotheken für Windows x86_64 bauen (MinGW-w64), Gegenstück zu native/bauen.sh. Zwei Wege:
#  - querübersetzt auf macOS/Linux: brew install mingw-w64 cmake ninja boost (Boost nur als Kopfdateien für JS8)
#    bzw. apt install mingw-w64 gfortran-mingw-w64 cmake ninja-build libboost-dev; FFTW 3.3.10 (einfache
#    Genauigkeit) wird dann einmal aus dem Quelltext von fftw.org für Windows gebaut
#  - direkt unter Windows in der MSYS2-Umgebung UCRT64 (so in GitHub Actions): pacman -S mingw-w64-ucrt-x86_64-{gcc,
#    gcc-fortran,cmake,ninja,fftw,boost,nasm,pkgconf}; FFTW kommt dann aus MSYS2,
#    libusb, libhackrf, Hamlib, codec2 und ffmpeg werden auch dort aus dem Quelltext gebaut
#
# Ergebnis: dist/windows/_native mit libftxc.dll, libdatvc.dll, libm17c.dll, liblqc.dll, libjs8c.dll, libjttyc.dll, libjtc.dll,
# libmskc.dll, libwsprc.dll, libfst4c.dll, hamtoolbox-wsprd.exe, hamtoolbox-ardop.exe und den benötigten Laufzeit-DLLs (FFTW, libgfortran,
# libstdc++, libgcc_s, libwinpthread, libquadmath). Unter Windows gehört der Inhalt nach src/hamtoolbox/_native.
# Dazu die fremden Teile für Geräte und Sprache (native/windows/fremd.sh): libhackrf mit libusb, libcodec2 und
# Hamlib (rigctld.exe, rigctl.exe, rotctld.exe, rotctl.exe, libhamlib-4.dll) sowie ffmpeg.exe (native/windows/ffmpeg.sh).
#
# OpenMP: Homebrews MinGW hat kein libgomp, querübersetzt laufen die Fortran-Teile einthreadig (HAMTOOLBOX_OPENMP=OFF).
# Unter MSYS2 ist OpenMP an.
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
# gfortran schreibt den vollen Quellpfad in die Bibliothek (Fehlerorte), -ffile-prefix-map hilft dort nicht. Deshalb
# über einen neutralen Verweis bauen, damit weder Ordnername noch Benutzername im Ergebnis stehen (nicht unter
# MSYS2, dort legt ln -s eine Kopie an; in GitHub Actions ist der Pfad ohnehin neutral).
case "${MSYSTEM:-}" in MINGW64|UCRT64) UNTER_MSYS2=1;; *) UNTER_MSYS2=0;; esac
if [ "$UNTER_MSYS2" = 0 ]; then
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
TRIPEL=x86_64-w64-mingw32
BAU="${HAMTOOLBOX_BAU:-${TMPDIR:-/tmp}/hamtoolbox-bau-windows}"   # außerhalb des Repositorys: ffmpeg
# schreibt seine configure-Zeile samt Pfaden ins Programm; der Ordnername verrät so nichts über den Rechner
PRAEFIX="$BAU/praefix"
PFAD_KARTE="$PFAD_KARTE -ffile-prefix-map=$BAU=."
export CFLAGS="$CFLAGS -ffile-prefix-map=$BAU=." CXXFLAGS="$CXXFLAGS -ffile-prefix-map=$BAU=." FFLAGS="$FFLAGS -ffile-prefix-map=$BAU=."
ZIEL="$HIER/../dist/windows/_native"
if [ "$UNTER_MSYS2" = 1 ]; then
  P=""; PRAEFIX="${MINGW_PREFIX:?}"; OPENMP="${HAMTOOLBOX_OPENMP:-ON}"   # direkt unter MSYS2
else
  P="$TRIPEL-"; OPENMP="${HAMTOOLBOX_OPENMP:-OFF}"                              # querübersetzt
fi
FFTW=fftw-3.3.10
FFTW_SHA256=56c932549852cddcfafdab3820b0200c7742675be92179e59e6215b340e26467

command -v ${P}gcc >/dev/null || { echo "Fehlt: ${P}gcc (brew install mingw-w64)"; exit 1; }
mkdir -p "$BAU" "$ZIEL"

# --- FFTW (float, als DLL) -----------------------------------------------------------------------------------------
if [ -n "$P" ] && [ ! -f "$PRAEFIX/lib/libfftw3f.dll.a" ]; then
  mkdir -p "$BAU/fftw"
  if [ ! -f "$BAU/fftw/$FFTW.tar.gz" ]; then
    curl -sSL -o "$BAU/fftw/$FFTW.tar.gz" "https://www.fftw.org/$FFTW.tar.gz"
  fi
  echo "$FFTW_SHA256  $BAU/fftw/$FFTW.tar.gz" | shasum -a 256 -c - >/dev/null ||
    { echo "Prüfsumme von $FFTW.tar.gz falsch"; exit 1; }
  rm -rf "$BAU/fftw/$FFTW"; tar xzf "$BAU/fftw/$FFTW.tar.gz" -C "$BAU/fftw"
  ( cd "$BAU/fftw/$FFTW" &&
    ./configure --host=$TRIPEL --prefix="$PRAEFIX" --enable-float --enable-shared --disable-static \
                --enable-sse2 --enable-avx --with-our-malloc F77=$TRIPEL-gfortran --enable-threads --with-combined-threads \
                >/dev/null &&
    make -j"$(getconf _NPROCESSORS_ONLN)" >/dev/null && make install >/dev/null )
fi
# Fortran: WSJT-X nutzt fftw3.f03 und die alte Schnittstelle sfftw_* (darum F77=…gfortran)
[ -f "$PRAEFIX/include/fftw3.f03" ] || { echo "fftw3.f03 fehlt in $PRAEFIX/include"; exit 1; }

BOOST_INC="${BOOST_INC:-}"
if [ -z "$BOOST_INC" ]; then
  for d in /opt/homebrew/include /usr/local/include /usr/include "${MINGW_PREFIX:-/ucrt64}/include"; do
    if [ -f "$d/boost/crc.hpp" ]; then BOOST_INC="$d"; break; fi
  done
fi

CM=(-DCMAKE_BUILD_TYPE=Release -DHAMTOOLBOX_OPENMP="$OPENMP" -Wno-unused-cli -G Ninja)
if [ -n "$P" ]; then CM+=(-DCMAKE_TOOLCHAIN_FILE="$HIER/windows/mingw64.cmake" -DHAMTOOLBOX_WIN_PREFIX="$PRAEFIX"); fi

baue() {  # baue <Quellordner> <Bauordner-Name> [Ziel …]
  local quelle="$1" name="$2"; shift 2
  cmake -S "$quelle" -B "$BAU/$name" "${CM[@]}" ${EXTRA[@]+"${EXTRA[@]}"} >/dev/null
  if [ $# -gt 0 ]; then
    for t in "$@"; do cmake --build "$BAU/$name" --target "$t"; done
  else
    cmake --build "$BAU/$name"
  fi
}

EXTRA=(-DBUILD_TESTING=OFF); baue "$HIER/libftx" ftx ftxc
EXTRA=(); baue "$HIER/m17" m17
baue "$HIER/ardop" ardop
baue "$HIER/lq" lq
"$HIER/../tools/js8_quellen.sh" >/dev/null
[ -n "$BOOST_INC" ] || { echo "Boost-Kopfdateien fehlen (brew install boost) – oder BOOST_INC=… setzen"; exit 1; }
EXTRA=(-DBOOST_INC="$BOOST_INC"); baue "$HIER/js8" js8
EXTRA=()
for m in jtty jt msk wspr fst4; do baue "$HIER/$m" "$m"; done

# DATV-Kerne: eine C-Datei
${P}gcc -O3 -shared -o "$BAU/libdatvc.dll" "$HIER/datv/datv.c" -lm

# Fremde Bibliotheken und Programme (HackRF, codec2, Hamlib)
source "$HIER/windows/fremd.sh"
# ffmpeg (DATV, ATV, Sprachdateien) als einzelnes statisches ffmpeg.exe
source "$HIER/windows/ffmpeg.sh"

# --- einsammeln ----------------------------------------------------------------------------------------------------
rm -f "$ZIEL"/*.dll "$ZIEL"/*.exe
for f in ftx/libftxc.dll m17/libm17c.dll lq/liblqc.dll js8/libjs8c.dll jtty/libjttyc.dll jt/libjtc.dll msk/libmskc.dll \
         wspr/libwsprc.dll wspr/hamtoolbox-wsprd.exe fst4/libfst4c.dll libdatvc.dll \
         ardop/hamtoolbox-ardop.exe; do
  cp "$BAU/$f" "$ZIEL/"
done
cp "$PRAEFIX"/bin/libfftw3f*.dll "$ZIEL/"
for f in libusb-1.0.dll libhackrf.dll libhamlib-4.dll rigctld.exe rigctl.exe rotctld.exe rotctl.exe; do
  cp "$PRAEFIX/bin/$f" "$ZIEL/" || { echo "Fehlt: $PRAEFIX/bin/$f"; exit 1; }
done
cp "$CODEC2/bin/libcodec2.dll" "$ZIEL/"
cp "$FF/bin/ffmpeg.exe" "$ZIEL/"

# Lizenztexte der mitgelieferten fremden Teile (gehören in jedes Paket, das sie weitergibt)
rm -rf "$ZIEL/lizenzen"; mkdir -p "$ZIEL/lizenzen"
lizenz() {  # lizenz <Name> <Datei …>
  local name="$1"; shift
  mkdir -p "$ZIEL/lizenzen/$name"
  for f in "$@"; do if [ -f "$f" ]; then cp "$f" "$ZIEL/lizenzen/$name/"; fi; done
  [ -n "$(ls "$ZIEL/lizenzen/$name")" ] || { echo "Lizenztext fehlt: $name"; exit 1; }
}
lizenz codec2 "$QUELLEN/codec2/COPYING"
lizenz ffmpeg "$QUELLEN/$FFMPEG/COPYING.GPLv2" "$QUELLEN/$FFMPEG/COPYING.GPLv3" "$QUELLEN/$FFMPEG/LICENSE.md"
lizenz x264 "$QUELLEN/x264/COPYING"
lizenz zlib "$QUELLEN/$ZLIB/LICENSE"
lizenz libusb "$QUELLEN/$LIBUSB/COPYING"
lizenz hackrf "$QUELLEN/$HACKRF/COPYING"
lizenz hamlib "$QUELLEN/$HAMLIB/COPYING" "$QUELLEN/$HAMLIB/COPYING.LIB"
# FFTW: querübersetzt aus dem Quelltext, unter MSYS2 das Paket (dessen Lizenzordner nicht immer vorhanden ist; der
# Text ist die GPL-2.0, als Ersatz in native/windows/lizenzen/fftw)
lizenz fftw "$BAU/fftw/$FFTW/COPYING" "$PRAEFIX"/share/licenses/fftw/* "$HIER/windows/lizenzen/fftw/COPYING"

# Laufzeit-DLLs: alle von unseren Dateien verlangten DLLs, die nicht zu Windows gehören, aus dem MinGW-Baum holen
SUCHE=("$PRAEFIX/bin")
for n in libgcc_s_seh-1.dll libstdc++-6.dll libgfortran-5.dll libwinpthread-1.dll libquadmath-0.dll libgomp-1.dll; do
  d="$(${P}gfortran -print-file-name=$n)"
  if [ -f "$d" ]; then SUCHE+=("$(dirname "$d")"); fi
done
SYSROOT="$(dirname "$(dirname "$(command -v ${P}gcc)")")"
[ -z "$P" ] || while IFS= read -r d; do SUCHE+=("$d"); done < <(find -L "$SYSROOT" -name 'lib*.dll' -exec dirname {} \; 2>/dev/null | sort -u)
SYSTEM=" kernel32.dll user32.dll msvcrt.dll advapi32.dll ws2_32.dll shell32.dll ole32.dll oleaut32.dll ucrtbase.dll
  iphlpapi.dll setupapi.dll cfgmgr32.dll winusb.dll winmm.dll gdi32.dll bcrypt.dll crypt32.dll secur32.dll mswsock.dll
  shlwapi.dll version.dll dnsapi.dll comdlg32.dll avicap32.dll psapi.dll "   # gehören zu Windows
abhaengig() { for f in "$ZIEL"/*.dll "$ZIEL"/*.exe; do ${P}objdump -p "$f" | sed -n 's/^[[:space:]]*DLL Name: //p'; done | sort -u; }
for runde in 1 2 3 4; do   # mehrere Runden: mitkopierte DLLs haben selbst Abhängigkeiten
  for dll in $(abhaengig); do
    klein="$(echo "$dll" | tr 'A-Z' 'a-z')"
    if [ -f "$ZIEL/$dll" ] || [[ "$SYSTEM" == *" $klein "* ]] || [[ "$klein" == api-ms-win-* ]]; then continue; fi
    for s in "${SUCHE[@]}"; do
      if [ -f "$s/$dll" ]; then cp "$s/$dll" "$ZIEL/"; break; fi
    done
  done
done
fehlend=""
for dll in $(abhaengig); do
  klein="$(echo "$dll" | tr 'A-Z' 'a-z')"
  if [ -f "$ZIEL/$dll" ] || [[ "$SYSTEM" == *" $klein "* ]] || [[ "$klein" == api-ms-win-* ]]; then continue; fi
  fehlend="$fehlend $dll"
done
${P}strip --strip-unneeded "$ZIEL"/*.dll "$ZIEL"/*.exe   # Debug-Symbole entfernen (libstdc++ 29 → 2 MB)
ls -l "$ZIEL"
if [ -n "$fehlend" ]; then echo "Nicht gefunden:$fehlend"; exit 1; fi
