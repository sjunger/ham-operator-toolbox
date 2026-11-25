#!/bin/sh
# Referenzwerkzeug für tests/daten/js8_referenz.json: Original-Varicode von JS8Call (varicode.cpp, jsc*.cpp,
# decodedtext.cpp) gegen Qt 5 (brew qt@5) übersetzen. Zwei Qt-6-Stellen werden für Qt 5 gleichwertig umgeschrieben
# (QStringView::first → left, QStringList-Zuweisung). Aufruf: bauen.sh <js8call-quellordner> <zielordner>
set -e
S="$1"; Z="$2"; Q=/opt/homebrew/opt/qt@5
mkdir -p "$Z/qt5"
"$Q/bin/moc" -I"$S" "$S/varicode.h" -o "$Z/moc_varicode.cpp"
sed 's/callsign.first(index).toString()/callsign.left(index).toString()/' "$S/varicode.cpp" > "$Z/qt5/varicode.cpp"
sed 's/directed_  = { "<....>", compound_ };/directed_  = QStringList{ "<....>", compound_ };/' "$S/decodedtext.cpp" \
  > "$Z/qt5/decodedtext.cpp"
clang++ -std=c++20 -O1 -w -F"$Q/lib" -I"$Q/lib/QtCore.framework/Headers" -I"$Q/include" -I"$S" -I/opt/homebrew/include \
  -o "$Z/ref" "$(dirname "$0")/ref.cpp" "$Z/moc_varicode.cpp" "$Z/qt5/varicode.cpp" "$Z/qt5/decodedtext.cpp" \
  "$S/jsc.cpp" "$S/jsc_list.cpp" "$S/jsc_map.cpp" "$S/JS8Submode.cpp" -framework QtCore
echo "$Z/ref"
