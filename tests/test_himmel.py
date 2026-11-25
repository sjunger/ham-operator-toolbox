"""Himmel/Meteor-Scatter: Vergleich mit den Originalfunktionen von meteor-scatter.j-lab.io (Referenzwerte mit
Node.js aus dem Seitenquelltext erzeugt), Datenquelle, Antenne, Reichweite, Rotor."""

import json
from pathlib import Path

import pytest

from hamtoolbox.himmel import astro, daten, meteor

REF = json.loads((Path(__file__).parent / "daten" / "meteor_referenz.json").read_text())


@pytest.mark.parametrize("r", REF)
def test_gleich_der_microsite(r):
    st = [meteor.Strom.aus_dict(d) for d in daten.EINGEBAUT]
    lg = meteor.lage(r["lat"], r["lon"], r["t"], st)
    assert lg.sonne_alt == pytest.approx(r["sunAlt"], abs=1e-6)
    assert lg.apex_az == pytest.approx(r["apexAz"], abs=1e-6)
    assert lg.mond_alt == pytest.approx(r["moonAlt"], abs=1e-6)
    assert lg.mond_beleuchtet == pytest.approx(r["illum"], abs=1e-9)
    assert lg.gesamt == pytest.approx(r["tot"], abs=1e-6)
    assert [s.strom.code for s in lg.stroeme] == [s[0] for s in r["showers"]]
    for s, x in zip(lg.stroeme, r["showers"]):
        assert (s.zhr, s.az, s.alt) == pytest.approx((x[1], x[2], x[3]), abs=1e-6)
    assert lg.dichte[:10] == pytest.approx(r["dens"], abs=1e-6)
    # Dichte ist symmetrisch (sin²): Bestrichtung bis auf 180° gleich
    assert astro.wrap180(lg.beste_az - r["best"]) % 180 == pytest.approx(0, abs=1e-6)


def test_quelltext_lesen_und_zwischenspeicher(tmp_path, monkeypatch):
    html = ('<script>const SHOWERS=[\n{code:"PER",name:"Perseiden",peak:[8,12.8],ra:48,dec:58,dra:1.35,ddec:0.12,'
            'zhr:100,rise:6,fall:3,col:"#6ee7ff"},\n];\nconst WORLD=[["Polen","SP",[[[19,52],[20,52],[20,53]]]]];\n'
            'const CONSTELLATIONS=[{n:"Orion",s:[[88.8,7.4,0.5]],l:[]}];</script>')
    roh = daten.aus_quelltext(html)
    assert roh["stroeme"][0]["code"] == "PER" and roh["welt"][0][1] == "SP" and roh["sternbilder"][0]["n"] == "Orion"
    monkeypatch.setattr(daten.pfade, "config_dir", lambda: tmp_path)
    # ohne Netz und ohne Zwischenspeicher: eingebaut
    d = daten.laden(netz=False)
    assert d.herkunft == "eingebaut" and len(d.stroeme) == 12
    # Zwischenspeicher wird genutzt
    roh["stand"] = 9e9
    (tmp_path / daten.DATEI).write_text(json.dumps(roh))
    d = daten.laden(netz=False)
    assert d.herkunft == "zwischenspeicher" and d.welt[0][1] == "SP"


def test_yagi_keule_reichweite():
    assert meteor.yagi(5)[0] == pytest.approx(116 / 5 ** 0.5)
    assert meteor.keule(0, 50) == pytest.approx(1.0) and meteor.keule(25, 50) == pytest.approx(0.5, abs=0.01)
    welt = [["Polen", "SP", [[[19.0, 52.0], [21.0, 52.2]]]], ["Spanien", "EA", [[[-3.7, 40.4]]]]]
    laender = meteor.erreichbar(51.23, 6.77, 80.0, 40.0, welt)
    assert [x.praefix for x in laender] == ["SP"] and 800 < laender[0].ab_km < 1100


def test_entfernung_mittelpunkt():
    dk, kurs = astro.entfernung_richtung(51.23, 6.77, 51.5, -0.12)        # Düsseldorf → London
    assert 470 < dk < 500 and 265 < kurs < 280
    lat, lon = astro.mittelpunkt(51.23, 6.77, 51.5, -0.12)
    assert 51.3 < lat < 51.5 and 3.0 < lon < 3.6


def test_rotor_protokoll():
    import socket
    import threading
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(2)
    port = srv.getsockname()[1]
    befehle = []

    def dienst():
        for _ in range(2):
            c, _a = srv.accept()
            b = c.recv(64).decode()
            befehle.append(b.strip())
            c.sendall(b"245.000000\n0.000000\n" if b.startswith("p") else b"RPRT 0\n")
            c.close()
    threading.Thread(target=dienst, daemon=True).start()
    from hamtoolbox.geraete.rotor import Rotor
    r = Rotor("127.0.0.1", port)
    r.setze(250.0)
    assert r.lese() == (245.0, 0.0) and befehle == ["P 250.0 0.0", "p"]
