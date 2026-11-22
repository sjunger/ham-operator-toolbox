#!/usr/bin/env bash
# libftx (FT8/FT4-Decoder, C++) mit C-Schnittstelle bauen und nach src/hamtoolbox/_native kopieren.
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
ZIEL="$HIER/../src/hamtoolbox/_native"
cmake -S "$HIER/libftx" -B "$HIER/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -G Ninja >/dev/null
cmake --build "$HIER/build" --target ftxc
mkdir -p "$ZIEL"
cp "$HIER"/build/libftxc.* "$ZIEL"/
ls -l "$ZIEL"
