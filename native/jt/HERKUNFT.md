# Herkunft

`wsjtx/` und `ftrsd/` enthalten unveränderte Quellen aus WSJT-X (`lib/`, `lib/ftrsd/`), Stand
`b4f9a43` (develop, 2025-02-04, https://git.code.sf.net/p/wsjt/wsjtx), GPL-3.0 (siehe `wsjtx/COPYING`).
Die Auswahl der Dateien ermittelt `werkzeuge/wsjtx_abhaengigkeiten.py` ausgehend von
`jt65_decode.f90 jt4_decode.f90 jt4.f90 gen65.f90 gen4.f90`. Eigener Code: `hamtoolbox_jt.f90`.

Übersetzt wie in WSJT-X mit `BIGSYM=1` (Reed-Solomon von KA9Q, `ftrsd/`).
