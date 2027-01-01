#!/usr/bin/env bash
# Fremde Teile für das Linux-Anwenderpaket nach src/hamtoolbox/_native (danach tools/paket_bauen.py):
#  - libcodec2 (LGPL-2.1) in festem Stand (native/codec2.sh) – Ubuntu/Debian haben nur 1.2.0, FreeDATA braucht mehr
#  - Hamlib 4.7.2 (rigctld, rigctl, rotctld, rotctl; LGPL-2.1/GPL-2.0) aus dem Quelltext, wie unter Windows – die
#    Systempakete sind älter (Ubuntu 24.04: 4.5.5), neuere Transceiver wie der Yaesu FTX-1 fehlen dort. Statisch
#    gegen libhamlib gebunden: die Programme brauchen nur die C-Bibliothek
#  - Lizenztexte der Systembibliotheken, die PyInstaller mit einpackt (FFTW, GCC-Laufzeit)
# HackRF und ffmpeg kommen beim Anwender aus den Systempaketen (install.sh).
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

# Stand und Prüfsumme wie in native/windows/fremd.sh
HAMLIB=hamlib-4.7.2; HAMLIB_SHA256=ae1fcf2dbc80ea0786ea8f047b09399c3f7737d1930442f61a031708ed33e88f
if [ ! -x "$BAU/hamlib-praefix/bin/rigctld" ]; then
  [ -f "$QUELLEN/$HAMLIB.tar.gz" ] || curl -fsSL --retry 3 -o "$QUELLEN/$HAMLIB.tar.gz" \
    "https://github.com/Hamlib/Hamlib/releases/download/4.7.2/$HAMLIB.tar.gz"
  echo "$HAMLIB_SHA256  $QUELLEN/$HAMLIB.tar.gz" | sha256sum -c - >/dev/null || {
    echo "Prüfsumme von $HAMLIB.tar.gz falsch"; exit 1; }
  tar xf "$QUELLEN/$HAMLIB.tar.gz" -C "$QUELLEN"
  ( cd "$QUELLEN/$HAMLIB" && CFLAGS="-O2 -ffile-prefix-map=$QUELLEN=." ./configure --prefix="$BAU/hamlib-praefix" \
      --disable-shared --enable-static --without-readline --without-libusb --without-cxx-binding \
      --without-xml-support --without-indi --disable-winradio >/dev/null &&
    make -j"$KERNE" >/dev/null && make install >/dev/null )
fi
for p in rigctld rigctl rotctld rotctl; do
  cp -f "$BAU/hamlib-praefix/bin/$p" "$ZIEL/$p"
  strip "$ZIEL/$p"
done
MODELLE="$("$ZIEL/rigctld" -l)"
grep -q "FTX-1" <<<"$MODELLE" || { echo "Hamlib-Modellliste unvollständig (FTX-1 fehlt)"; exit 1; }

lizenz() {  # lizenz <Name> <Datei …>
  local name="$1"; shift
  mkdir -p "$ZIEL/lizenzen/$name"
  for d in "$@"; do if [ -f "$d" ]; then cp -f "$d" "$ZIEL/lizenzen/$name/"; fi; done
}
lizenz codec2 "$QUELLEN/codec2/COPYING"
lizenz hamlib "$QUELLEN/$HAMLIB/COPYING" "$QUELLEN/$HAMLIB/COPYING.LIB"
D=/usr/share/doc
lizenz fftw "$D/libfftw3-double3/copyright" "$D/libfftw3-single3/copyright"
lizenz gcc-runtime "$D/libgfortran5/copyright" "$D/libgcc-s1/copyright" "$D/libquadmath0/copyright" \
  "$D/libgomp1/copyright" "$D/libstdc++6/copyright"
ls -l "$ZIEL" "$ZIEL/lizenzen"
