#!/usr/bin/env bash
# Fremde Teile für das macOS-Anwenderpaket nach src/hamtoolbox/_native (danach tools/paket_bauen.py):
#  - libhackrf (GPL-2.0) und Hamlib 4.7.2 (rigctld, rigctl, rotctld, rotctl; LGPL-2.1/GPL-2.0) aus Homebrew
#    (brew install hackrf hamlib); ihre Abhängigkeiten (libusb, libhamlib) bindet PyInstaller ein
#  - libcodec2 (LGPL-2.1) in festem Stand (native/codec2.sh; neuer als 1.2.0, für FreeDATA nötig)
#  - ffmpeg als eigenes, schlankes Programm (GPL-Bau mit x264, wie unter Windows: native/windows/ffmpeg.sh),
#    statt des Homebrew-ffmpeg mit Dutzenden Bibliotheken
# Lizenztexte nach _native/lizenzen/. Braucht: brew install nasm pkgconf (für x264/ffmpeg).
set -euo pipefail
HIER="$(cd "$(dirname "$0")/.." && pwd)"            # native/
REPO="$(cd "$HIER/.." && pwd)"
ZIEL="$REPO/src/hamtoolbox/_native"
BREW="$(brew --prefix)"
P=""; TRIPEL=""; KERNE="$(sysctl -n hw.ncpu)"
BAU="${HAMTOOLBOX_BAU:-${TMPDIR:-/tmp}}"; BAU="${BAU%/}/hamtoolbox-bau-macos"
QUELLEN="$BAU/quellen"
mkdir -p "$ZIEL/lizenzen" "$QUELLEN"

holen() {  # holen <Datei> <URL> <SHA256> – lädt einmal, prüft die Prüfsumme, packt in $QUELLEN aus
  local datei="$1" url="$2" summe="$3"
  [ -f "$QUELLEN/$datei" ] || curl -sSL -o "$QUELLEN/$datei" "$url"
  echo "$summe  $QUELLEN/$datei" | shasum -a 256 -c - >/dev/null || { echo "Prüfsumme von $datei falsch"; exit 1; }
  tar xf "$QUELLEN/$datei" -C "$QUELLEN"
}

for f in "$BREW/opt/hackrf/lib/libhackrf.0.dylib" "$BREW/opt/hamlib/bin/rigctld"; do
  [ -e "$f" ] || { echo "Fehlt: $f (brew install hackrf hamlib)"; exit 1; }
done

# --- HackRF, Hamlib, codec2 --------------------------------------------------------------------------------------
cp -f "$BREW/opt/hackrf/lib/libhackrf.0.dylib" "$ZIEL/libhackrf.dylib"
for p in rigctld rigctl rotctld rotctl; do cp -f "$BREW/opt/hamlib/bin/$p" "$ZIEL/"; done
# shellcheck source=../codec2.sh
source "$HIER/codec2.sh"
codec2_bauen
cp -fL "$BAU/codec2/src/libcodec2.dylib" "$ZIEL/libcodec2.dylib"
strip -S -x "$ZIEL/libcodec2.dylib"
codesign -f -s - "$ZIEL/libcodec2.dylib" 2>/dev/null
chmod u+w "$ZIEL"/*

# --- ffmpeg ------------------------------------------------------------------------------------------------------
FF="$BAU/ffmpeg-praefix"
export PKG_CONFIG="${PKG_CONFIG:-pkg-config}"
# shellcheck source=../windows/ffmpeg.sh
source "$HIER/windows/ffmpeg.sh"
cp -f "$FF/bin/ffmpeg" "$ZIEL/ffmpeg"
strip -S -x "$ZIEL/ffmpeg"

# --- Lizenzen ----------------------------------------------------------------------------------------------------
lizenz() {  # lizenz <Name> <Datei …>
  local name="$1"; shift
  mkdir -p "$ZIEL/lizenzen/$name"
  for d in "$@"; do if [ -f "$d" ]; then cp -f "$d" "$ZIEL/lizenzen/$name/"; fi; done
}
lizenz hackrf "$BREW/opt/hackrf/COPYING" "$BREW/opt/hackrf/LICENSE"
lizenz hamlib "$BREW/opt/hamlib/COPYING" "$BREW/opt/hamlib/COPYING.LIB" "$BREW/opt/hamlib/LICENSE"
lizenz libusb "$BREW/opt/libusb/COPYING"
lizenz codec2 "$QUELLEN/codec2/COPYING"
lizenz ffmpeg "$QUELLEN/$FFMPEG/COPYING.GPLv2" "$QUELLEN/$FFMPEG/COPYING.GPLv3" "$QUELLEN/$FFMPEG/LICENSE.md"
lizenz x264 "$QUELLEN/x264/COPYING"
lizenz fftw "$BREW/opt/fftw/COPYING"
lizenz gcc-runtime "$BREW/opt/gcc/COPYING.RUNTIME" "$BREW/opt/gcc/COPYING3" "$BREW/opt/gcc/COPYING3.LIB"
ls -l "$ZIEL"
