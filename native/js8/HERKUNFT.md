# Herkunft

`js8call/` enthält unveränderte Dateien aus JS8Call (https://github.com/js8call/js8call, Zweig `main`, Stand
`a7ff1be0b389d287fdc56e2ea0d06962aa68127d`, 2025-12-05), GPL-3.0 (siehe `js8call/COPYING`):
`JS8.cpp` (Decoder und Encoder, C++-Port der früheren Fortran-Routinen), `JS8.hpp`, `commons.h`.

Beim Bauen schneidet `CMakeLists.txt` den Qt-Worker (Abschnitt „Worker“ bis „Public Interface - Encoding“) aus
`JS8.cpp` heraus; `qtstub/` ersetzt die übrigen Qt-Kopfdateien von `JS8.hpp`. Eigen kommt aus JS8Calls `vendor/Eigen`
desselben Stands (`tools/js8_quellen.sh` → `vendor/Eigen`).

Eigener Code: `hamtoolbox_js8.cpp` (C-Schnittstelle `js8c_encode`, `js8c_decode`).

Die Nachrichtenschicht (`varicode.cpp`, `jsc*.cpp`, `decodedtext.cpp`) ist nach Python übertragen
(`src/hamtoolbox/modi/js8/varicode.py`); das Wörterbuch der JSC-Kompression erzeugt `werkzeuge/js8_jsc_daten.py`
unverändert aus `jsc_map.cpp`/`jsc_list.cpp`. Geprüft gegen das Original mit `werkzeuge/js8_referenz/`
(übersetzt die Original-Dateien gegen Qt 5) → `tests/daten/js8_referenz.json`.
