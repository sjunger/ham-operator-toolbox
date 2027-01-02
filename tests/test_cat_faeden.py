"""CAT: Abfragefaden, Verbindung und rigctld-Meldungen bei Neustart und Schließen; Merkdatei für den letzten Lauf."""
import collections
import logging
import subprocess
import sys
import threading

import pytest

from hamtoolbox import app
from hamtoolbox.geraete import cat
from hamtoolbox.geraete.basis import GeraeteFehler


class _Rig:
    """Antwortet erst, wenn der Test es erlaubt – wie ein langsamer Transceiver."""

    def __init__(self):
        self.gefragt, self.weiter = threading.Event(), threading.Event()

    def frequenz(self):
        self.gefragt.set()
        assert self.weiter.wait(5)
        return 7_074_000.0

    def s_meter_db(self):
        return 0.0


def test_alter_abfragefaden_meldet_nach_neustart_nichts(monkeypatch):
    monkeypatch.setattr(cat, "FOLGEN_S", 0.001)
    d = cat.CatTransceiver("cat:x")
    d.rig = _Rig()
    d._gesetzt_hz = 14_074_000.0
    gemeldet = []
    d.bei_frequenz = gemeldet.append
    halt = threading.Event()
    f = threading.Thread(target=d._frequenz_folgen, args=(halt,), daemon=True)
    f.start()
    assert d.rig.gefragt.wait(5)
    halt.set()                                    # Empfang endet, während die Abfrage noch läuft …
    d._rx_halt = threading.Event()                # … und startet neu
    d.rig.weiter.set()
    f.join(5)
    assert not f.is_alive()
    assert gemeldet == [] and d._gesetzt_hz == 14_074_000.0


def test_nach_dem_schliessen_keine_neue_verbindung(monkeypatch):
    versuche = []
    monkeypatch.setattr(cat, "_verbinden", lambda *a, **k: versuche.append(a))
    d = cat.CatTransceiver("cat:x")
    d.schliessen()
    with pytest.raises(GeraeteFehler):
        d.rig.frequenz()
    assert versuche == []


def test_trennen_waehrend_der_antwort_ist_ein_geraetefehler(monkeypatch):
    r = cat.Rigctld("127.0.0.1:1")

    class Sock:
        def sendall(self, _d):
            r.trennen()                           # anderer Faden schließt genau jetzt

        def close(self):
            pass

    monkeypatch.setattr(cat, "_verbinden", lambda *a, **k: Sock())
    with pytest.raises(GeraeteFehler):
        r.frequenz()


def test_rigctld_meldungen_blockieren_nicht():
    code = "import sys\nfor i in range(20000): sys.stderr.write('protocol error, retrying\\n')"
    p = subprocess.Popen([sys.executable, "-c", code], stderr=subprocess.PIPE)
    m = collections.deque(maxlen=20)
    f = threading.Thread(target=cat._meldungen_lesen, args=(p, m), daemon=True)
    f.start()
    try:
        assert p.wait(20) == 0                    # 500 KB: ohne Abholen stünde der Prozess still
    finally:
        p.kill()
    f.join(5)
    assert len(m) == 20


def test_merkdatei_zeigt_abgebrochenen_lauf(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    datei = app._lauf_beginn(tmp_path, "1.2.3")
    assert datei.exists() and "did not end normally" not in caplog.text
    app._lauf_beginn(tmp_path, "1.2.3")           # ohne _lauf_ende: wie nach einem Absturz
    assert "did not end normally (1.2.3" in caplog.text
    app._lauf_ende(datei)
    assert not datei.exists()


def test_gescheiterter_empfangsstart_gibt_das_geraet_frei(monkeypatch):
    """Sonst bliebe rigctld laufen und hielte den USB-Port des Transceivers bis zum Ausschalten fest."""
    from hamtoolbox import empfang as em
    from hamtoolbox.dienste.konfiguration import Geraet
    geschlossen = []

    class Quelle(em.RxQuelle):
        def __init__(self):
            pass

        def oeffnen(self):
            pass

        def schliessen(self):
            geschlossen.append(True)
            raise OSError("auch das Schließen scheitert")     # der erste Fehler muss trotzdem ankommen

        def starte_empfang(self, *_a, **_k):
            raise em.geraete.GeraeteFehler("outside the amateur bands")

    Quelle.__abstractmethods__ = frozenset()
    monkeypatch.setattr(em.geraete, "erzeuge", lambda *_a: Quelle())
    e = em.Empfang()
    with pytest.raises(em.geraete.GeraeteFehler, match="outside"):
        e.starte(Geraet("cat:x", "empfang", "x"), 14.074e6)
    assert geschlossen == [True] and not e.laeuft
