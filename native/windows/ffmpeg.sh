# ffmpeg für Windows und macOS, eingebunden (source) von native/bauen_windows.sh bzw. native/macos/fremd.sh. HAM Operator Toolbox ruft ffmpeg als Programm auf:
#  - DATV senden: H.264 (libx264) + MP2 in MPEG-TS mit fester Rate, Testbild/Ton aus lavfi (testsrc2, sine)
#  - DATV empfangen: MPEG-TS → H.264/HEVC/MPEG-2 → RGB-Rohbilder
#  - ATV und FreeDV/M17: beliebige Video-, Bild- und Tondateien lesen; Filter scale, overlay, fps, setsar
# Gebaut wird ein einzelnes, statisch gelinktes ffmpeg.exe (keine DLLs) als GPL-Bau (libx264 ist GPL-2.0-or-later;
# HAM Operator Toolbox ist GPL-3.0-or-later). Quellen: ffmpeg 9.1 (signiert vom FFmpeg-Release-Schlüssel), zlib 1.4 (signiert von
# Mark Adler, für PNG), x264 Zweig stable (fester Commit). Ohne autodetect, damit nichts Zufälliges vom Bausystem
# hineinrutscht; ohne Netzwerk, ffplay und ffprobe.

FFMPEG=ffmpeg-9.1;  FFMPEG_SHA256=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
ZLIB=zlib-1.4;      ZLIB_SHA256=02dd159783677a749c04adbdd02b55b8a2bcc7e054f51b76b549199a916ad584
X264_STAND=b35605ace3ddf7c1a5d67a2eb553f034aef41d55   # x264 stable, 2025-06-08
FF="$BAU/ffmpeg-praefix"

WIN=1; [[ "$(uname -s)" == Darwin ]] && [ -z "$P" ] && WIN=0
FF_PROG="$FF/bin/ffmpeg"; [ "$WIN" = 1 ] && FF_PROG="$FF/bin/ffmpeg.exe"
if [ ! -f "$FF_PROG" ]; then
  command -v nasm >/dev/null || { echo "Fehlt: nasm (brew install nasm bzw. pacman -S mingw-w64-ucrt-x86_64-nasm)"; exit 1; }
  mkdir -p "$FF/lib" "$FF/include" "$FF/bin"
  # --- zlib (statisch) ----------------------------------------------------------------------------------------------
  if [ "$WIN" = 1 ] && [ ! -f "$FF/lib/libz.a" ]; then        # macOS: zlib des Systems
    holen $ZLIB.tar.gz https://github.com/madler/zlib/releases/download/v1.4/$ZLIB.tar.gz $ZLIB_SHA256
    make -C "$QUELLEN/$ZLIB" -f win32/Makefile.gcc PREFIX="$P" libz.a >/dev/null
    cp "$QUELLEN/$ZLIB/libz.a" "$FF/lib/"
    cp "$QUELLEN/$ZLIB/zlib.h" "$QUELLEN/$ZLIB/zconf.h" "$FF/include/"
  fi
  # --- x264 (statisch, nur Bibliothek) ------------------------------------------------------------------------------
  if [ ! -f "$FF/lib/libx264.a" ]; then
    if [ ! -d "$QUELLEN/x264/.git" ]; then
      git init -q "$QUELLEN/x264"
      git -C "$QUELLEN/x264" remote add origin https://code.videolan.org/videolan/x264.git
    fi
    git -C "$QUELLEN/x264" fetch -q --depth 1 origin $X264_STAND
    git -C "$QUELLEN/x264" checkout -q FETCH_HEAD
    X264_OPT=(--prefix="$FF" --enable-static --disable-cli --enable-pic --disable-opencl --disable-lavf --disable-swscale
              --disable-ffms --disable-gpac --disable-lsmash)
    if [ -n "$P" ]; then X264_OPT+=(--host=$TRIPEL --cross-prefix="$P"); fi
    ( cd "$QUELLEN/x264" && ./configure "${X264_OPT[@]}" >/dev/null && make -j"$KERNE" >/dev/null &&
      make install-lib-static >/dev/null && make clean >/dev/null )
  fi
  # --- ffmpeg ---------------------------------------------------------------------------------------------------------
  holen $FFMPEG.tar.xz https://ffmpeg.org/releases/$FFMPEG.tar.xz $FFMPEG_SHA256
  FF_OPT=(--prefix="$FF" --enable-gpl --enable-libx264 --enable-zlib --disable-autodetect
          --disable-network --disable-doc --disable-ffplay --disable-ffprobe --disable-debug --enable-static
          --disable-shared --pkg-config=pkg-config --pkg-config-flags=--static --extra-cflags="-I$FF/include")
  if [ "$WIN" = 1 ]; then FF_OPT+=(--enable-w32threads --extra-ldflags="-L$FF/lib -static")
  else FF_OPT+=(--enable-pthreads --extra-ldflags="-L$FF/lib"); fi
  if [ -n "$P" ]; then FF_OPT+=(--arch=x86_64 --target-os=mingw32 --cross-prefix="$P"); fi
  ( cd "$QUELLEN/$FFMPEG" &&
    PKG_CONFIG_LIBDIR="$FF/lib/pkgconfig" PKG_CONFIG_PATH="$FF/lib/pkgconfig" ./configure "${FF_OPT[@]}" >/dev/null &&
    make -j"$KERNE" >/dev/null && make install >/dev/null )
fi
