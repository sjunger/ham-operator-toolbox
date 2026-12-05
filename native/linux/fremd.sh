#!/usr/bin/env bash
# Fremde Teile für das Linux-Anwenderpaket nach src/hamtoolbox/_native (danach tools/paket_bauen.py):
#  - libcodec2 (LGPL-2.1) in festem Stand (native/codec2.sh) – Ubuntu/Debian haben nur 1.2.0, FreeDATA braucht mehr
#  - Lizenztexte der Systembibliotheken, die PyInstaller mit einpackt (FFTW, GCC-Laufzeit)
# HackRF, Hamlib und ffmpeg kommen beim Anwender aus den Systempaketen (install.sh).
set -euo pipefail
HIER="$(cd "$(dirname "$0")/.." && pwd)"            # native/
REPO="$(cd "$HIER/.." && pwd)"
ZIEL="$REPO/src/hamtoolbox/_native"
KERNE="$(nproc)"
BAU="${HAMTOOLBOX_BAU:-${TMPDIR:-/tmp}}"; BAU="${BAU%/}/hamtoolbox-bau-linux"
QUELLEN="$BAU/quellen"
mkdir -p "$ZIEL/lizenzen" "$QUELLEN"

# shellcheck source=../codec2.sh
source "$HIER/codec2.sh"
codec2_bauen
cp -fL "$BAU/codec2/src/libcodec2.so" "$ZIEL/libcodec2.so"
strip --strip-unneeded "$ZIEL/libcodec2.so"

lizenz() {  # lizenz <Name> <Datei …>
  local name="$1"; shift
  mkdir -p "$ZIEL/lizenzen/$name"
  for d in "$@"; do if [ -f "$d" ]; then cp -f "$d" "$ZIEL/lizenzen/$name/"; fi; done
}
lizenz codec2 "$QUELLEN/codec2/COPYING"
D=/usr/share/doc
lizenz fftw "$D/libfftw3-double3/copyright" "$D/libfftw3-single3/copyright"
lizenz gcc-runtime "$D/libgfortran5/copyright" "$D/libgcc-s1/copyright" "$D/libquadmath0/copyright" \
  "$D/libgomp1/copyright" "$D/libstdc++6/copyright"
ls -l "$ZIEL" "$ZIEL/lizenzen"
