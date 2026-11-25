#!/bin/sh
# libcodec2 aus dem Quelltext bauen (github.com/drowe67/codec2, Zweig main, LGPL-2.1) – für FreeDATA:
# DATAC14 und eigene OFDM-Modi (freedv_open_advanced mit OFDM_CONFIG) fehlen in codec2 1.2.0.
# Ergebnis: vendor/codec2/lib/libcodec2.* (nur im Projekt, die System-/Homebrew-Bibliothek bleibt unberührt).
set -e
cd "$(dirname "$0")/.."
ZIEL=vendor/codec2
mkdir -p "$ZIEL"
if [ ! -d "$ZIEL/src/.git" ]; then
  git clone --depth 1 https://github.com/drowe67/codec2.git "$ZIEL/src"
else
  git -C "$ZIEL/src" pull --ff-only
fi
cmake -S "$ZIEL/src" -B "$ZIEL/build" -DCMAKE_BUILD_TYPE=Release -DUNITTEST=OFF >/dev/null
cmake --build "$ZIEL/build" --target codec2 -j 8
mkdir -p "$ZIEL/lib"
cp -P "$ZIEL"/build/src/libcodec2* "$ZIEL/lib/"
git -C "$ZIEL/src" log -1 --format='codec2 %h %cd' > "$ZIEL/lib/VERSION"
cat "$ZIEL/lib/VERSION"
ls -la "$ZIEL/lib"
