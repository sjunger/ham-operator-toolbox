"""Plattformunabhängiges Laden und mitgelieferte Programme (Windows-Paket: _native)."""

import sys

from hamtoolbox import nativ


def test_endung_und_programm():
    assert nativ.pfad("libftxc").suffix == {"darwin": ".dylib", "win32": ".dll"}.get(sys.platform, ".so")
    assert nativ.programm("ffmpeg").name == ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")


def test_ohne_fenster_nur_unter_windows():
    assert nativ.OHNE_FENSTER == (0x08000000 if sys.platform == "win32" else 0)


def test_mitgeliefertes_ffmpeg_zuerst(monkeypatch, tmp_path):
    from hamtoolbox.modi.datv import empfaenger, sender
    ff = tmp_path / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    ff.write_text("")
    monkeypatch.setattr(nativ, "NATIV", tmp_path)
    assert empfaenger.ffmpeg_pfad() == str(ff)
    from hamtoolbox.modi.datv.dvbs import DvbsParameter
    assert sender.ffmpeg_befehl(DvbsParameter(), "DO6SJR")[0] == str(ff)


def test_mitgelieferte_bibliothek_geht_vor(tmp_path, monkeypatch):
    from hamtoolbox import nativ
    monkeypatch.setattr(nativ, "NATIV", tmp_path)
    assert nativ.mitgeliefert("libhackrf") == []
    (tmp_path / f"libhackrf.{nativ.endung()}").write_bytes(b"")
    assert nativ.mitgeliefert("libhackrf") == [str(tmp_path / f"libhackrf.{nativ.endung()}")]
