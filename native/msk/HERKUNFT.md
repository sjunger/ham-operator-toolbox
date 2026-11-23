# Herkunft

`wsjtx/` enthält unveränderte Quellen aus WSJT-X (`lib/`, `lib/77bit/`, `lib/wsprd/nhash.*`), Stand
`b4f9a43` (develop, 2025-02-04, https://git.code.sf.net/p/wsjt/wsjtx), GPL-3.0 (siehe `wsjtx/COPYING`).
Auswahl: `werkzeuge/wsjtx_abhaengigkeiten.py` ausgehend von `mskrtd.f90 genmsk_128_90.f90`.

Eigener Code: `hamtoolbox_msk.f90` (C-Schnittstelle) und `hamtoolbox_crc13.c` – CRC-13 (Polynom 0x15D7) wie
`lib/crc13.cpp`, aber ohne Boost (augmentierte CRC, geprüft in `tests/test_msk144.py`).
