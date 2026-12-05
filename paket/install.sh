#!/usr/bin/env bash
# HAM Operator Toolbox – one-time setup on Linux (Debian, Ubuntu, Linux Mint, Raspberry Pi OS).
# Installs what the program needs from the system, gives access to HackRF and serial ports and adds a menu entry.
# Run it from the unpacked folder:  ./install.sh
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
PROGRAMM="$HIER/HAM Operator Toolbox/HAM Operator Toolbox"
ICON="$(find "$HIER/HAM Operator Toolbox" -name hamtoolbox.svg -print -quit 2>/dev/null || true)"

if [ ! -x "$PROGRAMM" ]; then
  echo "The program was not found next to this script: $PROGRAMM"
  echo "Please unzip the whole ZIP file and run ./install.sh inside the unpacked folder."
  exit 1
fi

echo "== HAM Operator Toolbox: setup =="
if command -v apt-get >/dev/null 2>&1; then
  echo
  echo "1/3  Installing system packages (sound, Qt, HackRF, Hamlib, ffmpeg, codec2). Your password may be asked."
  PAKETE=(libportaudio2 libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1 libfontconfig1 libdbus-1-3
          libhackrf0 hackrf libhamlib-utils ffmpeg)
  # codec2 (FreeDV, M17): package name depends on the release
  CODEC2="$(apt-cache --names-only search '^libcodec2-[0-9.]+$' 2>/dev/null | awk '{print $1}' | sort -V | tail -1)"
  [ -n "$CODEC2" ] && PAKETE+=("$CODEC2")
  sudo apt-get update
  sudo apt-get install -y "${PAKETE[@]}"
else
  echo
  echo "1/3  This is not a Debian-based system. Please install these with your package manager:"
  echo "     PortAudio, libxcb-cursor, HackRF (libhackrf and its udev rule), Hamlib (rigctld), ffmpeg, codec2"
fi

echo
echo "2/3  Access to serial ports (CAT transceivers) and USB devices for user $USER"
for g in dialout plugdev; do
  if getent group "$g" >/dev/null && ! id -nG "$USER" | tr ' ' '\n' | grep -qx "$g"; then
    sudo usermod -aG "$g" "$USER"
    echo "     added to group $g"
    NEU_ANMELDEN=1
  fi
done

echo
echo "3/3  Menu entry"
ZIEL="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$ZIEL"
cat > "$ZIEL/ham-operator-toolbox.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HAM Operator Toolbox
Comment=Digital amateur radio modes from 160 m to 3 cm
Exec="$PROGRAMM"
Icon=${ICON:-utilities-terminal}
Terminal=false
Categories=HamRadio;Network;
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$ZIEL" >/dev/null 2>&1 || true
echo "     $ZIEL/ham-operator-toolbox.desktop"

echo
echo "Checking the components:"
"$PROGRAMM" --check || true
echo
if [ "${NEU_ANMELDEN:-0}" = 1 ]; then
  echo "Done. Please log out and in again (or restart), then start HAM Operator Toolbox from the application menu."
else
  echo "Done. Start HAM Operator Toolbox from the application menu."
fi
echo "If the HackRF was plugged in during the setup, unplug it and plug it in again."
