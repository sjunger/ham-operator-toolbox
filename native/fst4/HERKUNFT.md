# Herkunft

`wsjtx/` enthält unveränderte Quellen aus WSJT-X (`lib/`, `lib/77bit/`, `lib/fst4/`, `lib/ft2/gfsk_pulse.f90`),
Stand `b4f9a43` (develop, 2025-02-04, https://git.code.sf.net/p/wsjt/wsjtx), GPL-3.0 (siehe `wsjtx/COPYING`).
Auswahl: `werkzeuge/wsjtx_abhaengigkeiten.py` ausgehend von `fst4_decode.f90 fst4/genfst4.f90`; danach die nur
für FT8 nötigen Dateien entfernt (`ft8b.f90` wurde allein wegen `normalizebmet` gezogen).

Eigener Code: `hamtoolbox_fst4.f90` (C-Schnittstelle) und `hamtoolbox_normalizebmet.f90` (die Routine `normalizebmet`
unverändert aus `lib/ft8/ft8b.f90`).
