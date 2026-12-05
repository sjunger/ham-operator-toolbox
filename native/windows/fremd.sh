# Fremde Bibliotheken und Programme für Windows, von native/bauen_windows.sh eingebunden (source):
#  - libusb 1.0.30 (LGPL-2.1)  – für libhackrf
#  - libhackrf 2026.01.3 (GPL-2.0) – HackRF One (ctypes, geraete/hackrf.py)
#  - codec2 310777b (LGPL-2.1) – FreeDV, M17-Sprache und FreeDATA (neuer als 1.2.0: DATAC14, eigene OFDM-Modi)
#  - Hamlib 4.7.2 (LGPL-2.1/GPL-2.0) – rigctld/rigctl/rotctld/rotctl als Programme (geraete/cat.py, rotor.py)
# Querübersetzt werden alle vier aus dem Quelltext gebaut (Prüfsummen fest; libusb und Hamlib sind zusätzlich von
# ihren Betreuern signiert: Tormod Volden bzw. Nate Bargmann N0NB). Unter MSYS2 genauso aus dem Quelltext, denn
# MSYS2 hat für libusb, libhackrf und Hamlib keine passenden Pakete (und codec2 nur in 1.2.0).
# Ergebnis in $PRAEFIX/bin bzw. $CODEC2/bin; bauen_windows.sh sammelt die Dateien ein.

QUELLEN="$BAU/quellen"
LIBUSB=libusb-1.0.30;   LIBUSB_SHA256=fea36f34f9156400209595e300840767ab1a385ede1dc7ee893015aea9c6dbaf
HACKRF=hackrf-2026.01.3; HACKRF_SHA256=d2b76a1115d9b4df648c29efb2f3c8e80009b7cf9a8adf37abbfdba72101b086
HAMLIB=hamlib-4.7.2;    HAMLIB_SHA256=ae1fcf2dbc80ea0786ea8f047b09399c3f7737d1930442f61a031708ed33e88f
CODEC2_STAND=310777b1c6f1af0bc7c72f5b32f80f6fd9136962   # wie tools/codec2_bauen.sh zuletzt (vendor/codec2/lib/VERSION)
CODEC2="$BAU/codec2-praefix"
KERNE="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)"
mkdir -p "$QUELLEN"

holen() {  # holen <Datei> <URL> <SHA256> – lädt einmal und prüft die Prüfsumme, packt in $QUELLEN aus
  local datei="$1" url="$2" summe="$3"
  [ -f "$QUELLEN/$datei" ] || curl -sSL -o "$QUELLEN/$datei" "$url"
  if command -v sha256sum >/dev/null; then echo "$summe  $QUELLEN/$datei" | sha256sum -c - >/dev/null
  else echo "$summe  $QUELLEN/$datei" | shasum -a 256 -c - >/dev/null; fi ||
    { echo "Prüfsumme von $datei falsch"; exit 1; }
  tar xf "$QUELLEN/$datei" -C "$QUELLEN"
}

HOST=(); WINCMAKE=()
if [ -n "$P" ]; then
  HOST=(--host=$TRIPEL)
  WINCMAKE=(-DCMAKE_TOOLCHAIN_FILE="$HIER/windows/mingw64.cmake" -DHAMTOOLBOX_WIN_PREFIX="$PRAEFIX")
fi
{
  # --- libusb -------------------------------------------------------------------------------------------------------
  if [ ! -f "$PRAEFIX/bin/libusb-1.0.dll" ]; then
    holen $LIBUSB.tar.bz2 https://github.com/libusb/libusb/releases/download/v1.0.30/$LIBUSB.tar.bz2 $LIBUSB_SHA256
    ( cd "$QUELLEN/$LIBUSB" && ./configure ${HOST[@]+"${HOST[@]}"} --prefix="$PRAEFIX" --enable-shared --disable-static \
        >/dev/null && make -j"$KERNE" >/dev/null && make install >/dev/null )
  fi
  # --- libhackrf (nur die Bibliothek, ohne hackrf-Werkzeuge) --------------------------------------------------------
  if [ ! -f "$PRAEFIX/bin/libhackrf.dll" ]; then
    holen $HACKRF.tar.xz https://github.com/greatscottgadgets/hackrf/releases/download/v2026.01.3/$HACKRF.tar.xz \
          $HACKRF_SHA256
    cmake -S "$QUELLEN/$HACKRF/host/libhackrf" -B "$BAU/hackrf" ${WINCMAKE[@]+"${WINCMAKE[@]}"} \
          -DCMAKE_INSTALL_PREFIX="$PRAEFIX" -DCMAKE_BUILD_TYPE=Release \
          -DLIBUSB_INCLUDE_DIR="$PRAEFIX/include/libusb-1.0" -DLIBUSB_LIBRARIES="$PRAEFIX/lib/libusb-1.0.dll.a" \
          -G Ninja >/dev/null
    cmake --build "$BAU/hackrf" >/dev/null && cmake --install "$BAU/hackrf" >/dev/null
  fi
  # --- Hamlib (Programme und libhamlib-4.dll; ohne USB-, Readline-, C++- und Skriptanbindung) ------------------------
  if [ ! -f "$PRAEFIX/bin/rigctld.exe" ]; then
    holen $HAMLIB.tar.gz https://github.com/Hamlib/Hamlib/releases/download/4.7.2/$HAMLIB.tar.gz $HAMLIB_SHA256
    ( cd "$QUELLEN/$HAMLIB" && CFLAGS="$CFLAGS -include assert.h" ./configure ${HOST[@]+"${HOST[@]}"} --prefix="$PRAEFIX" --enable-shared --disable-static \
        --without-readline --without-libusb --without-cxx-binding --without-xml-support --without-indi \
        --disable-winradio >/dev/null && make -j"$KERNE" >/dev/null && make install >/dev/null )
  fi
}

# --- codec2 (beide Wege) ---------------------------------------------------------------------------------------------
if [ ! -f "$CODEC2/bin/libcodec2.dll" ]; then
  if [ ! -d "$QUELLEN/codec2/.git" ]; then
    git init -q "$QUELLEN/codec2"
    git -C "$QUELLEN/codec2" remote add origin https://github.com/drowe67/codec2.git
  fi
  for versuch in 1 2 3; do   # GitHub antwortet gelegentlich kurz mit Fehler
    GIT_TERMINAL_PROMPT=0 git -C "$QUELLEN/codec2" fetch -q --depth 1 origin $CODEC2_STAND && break
    [ $versuch = 3 ] && { echo "codec2 konnte nicht geladen werden"; exit 1; }; sleep 20
  done
  git -C "$QUELLEN/codec2" checkout -q FETCH_HEAD
  C2=(-DCMAKE_BUILD_TYPE=Release -DUNITTEST=OFF -DCMAKE_INSTALL_PREFIX="$CODEC2" -G Ninja)
  if [ -n "$P" ]; then C2+=(-DCMAKE_TOOLCHAIN_FILE="$HIER/windows/mingw64.cmake" -DHAMTOOLBOX_WIN_PREFIX="$PRAEFIX"); fi
  cmake -S "$QUELLEN/codec2" -B "$BAU/codec2" "${C2[@]}" >/dev/null
  cmake --build "$BAU/codec2" --target codec2 >/dev/null
  mkdir -p "$CODEC2/bin"
  cp "$BAU/codec2/src/libcodec2.dll" "$CODEC2/bin/"
fi
