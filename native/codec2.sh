# codec2 in festem Stand bauen (LGPL-2.1; neuer als 1.2.0: DATAC14 und eigene OFDM-Modi für FreeDATA).
# Zum Einbinden (source) in native/macos/fremd.sh und native/linux/fremd.sh; erwartet BAU, QUELLEN.
# Ergebnis: $BAU/codec2/src/libcodec2.{dylib,so}. Derselbe Stand wie in native/windows/fremd.sh.
CODEC2_STAND=310777b1c6f1af0bc7c72f5b32f80f6fd9136962
codec2_bauen() {
  if [ ! -d "$QUELLEN/codec2/.git" ]; then
    git init -q "$QUELLEN/codec2"
    git -C "$QUELLEN/codec2" remote add origin https://github.com/drowe67/codec2.git
  fi
  for versuch in 1 2 3; do   # GitHub antwortet gelegentlich kurz mit Fehler
    GIT_TERMINAL_PROMPT=0 git -C "$QUELLEN/codec2" fetch -q --depth 1 origin $CODEC2_STAND && break
    [ $versuch = 3 ] && { echo "codec2 konnte nicht geladen werden"; exit 1; }; sleep 20
  done
  git -C "$QUELLEN/codec2" checkout -q FETCH_HEAD
  cmake -S "$QUELLEN/codec2" -B "$BAU/codec2" -DCMAKE_BUILD_TYPE=Release -DUNITTEST=OFF \
    -DCMAKE_C_FLAGS="-ffile-prefix-map=$QUELLEN=. -ffile-prefix-map=$BAU=." >/dev/null
  cmake --build "$BAU/codec2" --target codec2 -j "$KERNE" >/dev/null
}
