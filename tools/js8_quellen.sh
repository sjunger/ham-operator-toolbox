#!/bin/sh
# Eigen (Kopfdateien, MPL-2.0) für den JS8-Decoder holen: aus JS8Call (github.com/js8call/js8call, GPL-3.0) am
# selben Stand wie native/js8/js8call/JS8.cpp. Ergebnis: vendor/Eigen (nicht im Repository).
set -e
cd "$(dirname "$0")/.."
STAND=a7ff1be0b389d287fdc56e2ea0d06962aa68127d
if [ -f vendor/Eigen/Dense ]; then echo "vendor/Eigen vorhanden"; exit 0; fi
mkdir -p vendor
TMP=$(mktemp -d)
curl -sSL -o "$TMP/js8.tgz" "https://codeload.github.com/js8call/js8call/tar.gz/$STAND"
tar xzf "$TMP/js8.tgz" -C "$TMP" "js8call-$STAND/vendor/Eigen"
mv "$TMP/js8call-$STAND/vendor/Eigen" vendor/Eigen
rm -rf "$TMP"
echo "vendor/Eigen aus JS8Call $STAND"
