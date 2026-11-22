#!/usr/bin/env bash
# ESP32-C5-Firmware für HAM Operator Toolbox bauen und optional flashen.
#
# Grundlage: esp-sdr-zephyr v0.2.0 (App osmosdr_serial mit Diagnosebus-Ring), Board esp32c5_devkitc
# mit dem Overlay für den Waveshare ESP32-C5-WIFI6-KIT, plus die Patches in patches/.
#
#   firmware/esp32c5/bauen.sh                 # Arbeitsbereich einrichten (einmalig), Patches, bauen
#   firmware/esp32c5/bauen.sh flashen PORT    # zusätzlich über den CH343-Port flashen
#
# Umgebung (abweichend setzbar): HAMTOOLBOX_ZEPHYR_WS (Arbeitsbereich), ZEPHYR_SDK_INSTALL_DIR.
set -euo pipefail

HIER="$(cd "$(dirname "$0")" && pwd)"
WS="${HAMTOOLBOX_ZEPHYR_WS:-$HOME/zephyr-ws}"
VERSION="v0.2.0"
export ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-$HOME/zephyr-sdk-1.0.1}"

if [ ! -d "$WS/.venv" ]; then
  echo "== Python-Umgebung für west anlegen"
  python3.12 -m venv "$WS/.venv"
  "$WS/.venv/bin/pip" -q install west
fi
# shellcheck disable=SC1091
source "$WS/.venv/bin/activate"

if [ ! -d "$WS/esp-sdr-ws/.west" ]; then
  echo "== Arbeitsbereich esp-sdr-zephyr $VERSION einrichten (einige GB)"
  (cd "$WS" && west init -m https://github.com/cyber-murmel/esp-sdr-zephyr --mr "$VERSION" esp-sdr-ws)
  (cd "$WS/esp-sdr-ws" && west update --narrow -o=--depth=1 && west packages pip --install \
     && pip -q install -r modules/zephyr/scripts/requirements.txt \
     && west blobs fetch hal_espressif && west blobs fetch esp-sdr-zephyr)
  [ -d "$ZEPHYR_SDK_INSTALL_DIR" ] || (cd "$WS/esp-sdr-ws" && west sdk install --version 1.0.1 -t riscv64-zephyr-elf)
fi

cd "$WS/esp-sdr-ws/esp-sdr-zephyr"
echo "== Patches anwenden"
for p in "$HIER"/patches/*.patch; do
  if git apply --reverse --check "$p" 2>/dev/null; then
    echo "   schon angewendet: $(basename "$p")"
  else
    git apply "$p" && echo "   angewendet: $(basename "$p")"
  fi
done

cd "$WS/esp-sdr-ws"
echo "== Bauen"
west build -b esp32c5_devkitc/esp32c5/hpcore -d build-hamtoolbox-c5 esp-sdr-zephyr/apps/osmosdr_serial -- \
  "-DEXTRA_CONF_FILE=diag.conf;$HIER/boards/waveshare_c5_wifi6_kit.conf" \
  "-DEXTRA_DTC_OVERLAY_FILE=$HIER/boards/waveshare_c5_wifi6_kit.overlay"
ls -l build-hamtoolbox-c5/zephyr/zephyr.bin

if [ "${1:-}" = "flashen" ]; then
  PORT="${2:?Port des CH343 (z. B. /dev/cu.usbmodem5C932071271) angeben}"
  echo "== Flashen über $PORT"
  west flash -d build-hamtoolbox-c5 --esp-device "$PORT"
fi
