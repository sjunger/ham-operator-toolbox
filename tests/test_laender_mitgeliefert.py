"""Länderdatei: mitgelieferte Fassung, wenn es keinen brauchbaren Zwischenspeicher gibt und das Netz ablehnt."""
from __future__ import annotations

import os
import time
import urllib.error

import pytest

from hamtoolbox.dienste import laender, pfade

KURZ = "Testland: 14: 28: EU: 51.00: -10.00: -1.0: DL:\n    DL,VER{stand};\n"


@pytest.fixture
def abgelehnt(monkeypatch):
    def urlopen(anfrage, timeout=0):
        raise urllib.error.HTTPError(anfrage.full_url, 403, "Forbidden", {}, None)
    monkeypatch.setattr(laender.urllib.request, "urlopen", urlopen)


def _alter_speicher(stand: str) -> None:
    d = pfade.config_dir() / laender.DATEI
    d.parent.mkdir(parents=True, exist_ok=True)
    d.write_text(KURZ.format(stand=stand), encoding="latin-1")
    alt = time.time() - laender.GUELTIG_S - 60
    os.utime(d, (alt, alt))


def test_server_lehnt_ab_mitgelieferte_fassung(abgelehnt):
    la = laender.laden()
    assert len(la.gebiete) > 300
    assert la.gebiet("DO6SJR").praefix == "DL"
    assert la.gebiet("K1JT").praefix == "K"
    assert not (pfade.config_dir() / laender.DATEI).exists()      # nächster Start versucht das Netz erneut


def test_neuerer_zwischenspeicher_geht_vor(abgelehnt):
    _alter_speicher("20991231")
    assert [g.name for g in laender.laden().gebiete] == ["Testland"]


def test_aelterer_zwischenspeicher_weicht(abgelehnt):
    _alter_speicher("20000101")
    assert len(laender.laden().gebiete) > 300
