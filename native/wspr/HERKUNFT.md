# Herkunft

`wsjtx/` enthält unveränderte Quellen aus WSJT-X (`lib/wsprd/`, `lib/indexx.f90`), Stand `b4f9a43` (develop,
2025-02-04, https://git.code.sf.net/p/wsjt/wsjtx), GPL-3.0 (siehe `wsjtx/COPYING`).

Gebaut werden das Programm `hamtoolbox-wsprd` (der WSPR-Dekoder `wsprd`, wie WSJT-X ihn aufruft) und `libwsprc`
(Kodierung über `get_wspr_channel_symbols`). Eigener Code: `hamtoolbox_wspr.c`.
