"""DXpeditionskalender: NG3K ADXO und DX-World lesen, zusammenführen, Frequenzen, Zwischenspeicher, Filter."""

import datetime as dt

from hamtoolbox.dienste import dxpeditionen as dx
from hamtoolbox.dienste import filter as filtermodul

NG3K_BEISPIEL = """<table>
<tr class="adxoitem" bgcolor="#FFDAB9"><td class="date">2026 Oct20</td><td class="date">2026 Nov28</td>
<td class="cty">Rodrigues I</td><td><span class="call"><a href="https://www.qrz.com/db/3B9KW">3B9</a></span><br>
<span class="spots"> <a href="http://www.dxwatch.com/dxsd1.php?f=0&amp;t=dx&amp;c=3B9/M0XYZ">[spots]</a></span></td>
<td class="qsl">LoTW</td><td class="rep">OPDX</td>
<td class="info">By M0XYZ as 3B9/M0XYZ; 160-6m; CW SSB + digital</td></tr>
<tr class="adxoitem" bgcolor="#FFDAB9"><td class="date">2026 Nov01</td><td class="date">2026 Dec20</td>
<td class="cty">Madagascar</td><td><span class="call"><a href="https://www.qrz.com/db/5R8XX">5R8XX</a></span></td>
<td class="qsl">OQRS</td><td class="rep">DXW</td>
<td class="info">By a team; 80-10m; CW SSB; some FT8 (f/h); planned FT8 QRGs: 7056, 10131, 14090 18095;
IOTA AF-013 in 2019</td></tr>
<tr class="adxoitem"><td class="date">2027 Jan10</td><td class="date">2027 Jan24</td>
<td class="cty">Br Virgin Is</td><td><span class="call"><a href="https://www.qrz.com/db/VP2V">VP2V</a></span>
<a href="http://www.dxwatch.com/dxsd1.php?f=0&amp;t=dx&amp;c=VP2V/NY0AA">[spots]</a></td>
<td class="qsl">H/c</td><td class="rep">425</td><td class="info">By NY0AA as VP2V/NY0AA; CW 1826.5 and RTTY 14083</td></tr>
</table>"""

DXW_BEISPIEL = """<rss><channel>
<item><title>5R8XX &#8211; Madagascar</title><link>https://www.dx-world.net/5r8xx/</link>
<pubDate>Mon, 23 Nov 2026 08:00:00 +0000</pubDate>
<description><![CDATA[<p>Team active. FT4 on 14080 too.</p>The post <a href="x">5R8XX</a> first appeared on DX-World.]]>
</description></item>
<item><title>T88ZZ – Palau</title><link>https://www.dx-world.net/t88zz/</link>
<pubDate>Sun, 22 Nov 2026 10:00:00 +0000</pubDate><description><![CDATA[<p>Holiday style.</p>]]></description></item>
<item><title>Celebrating DX-World</title><link>https://www.dx-world.net/x/</link>
<pubDate>Sun, 22 Nov 2026 10:00:00 +0000</pubDate><description>x</description></item>
</channel></rss>"""

HEUTE = dt.date(2026, 11, 25)


def test_ng3k_zeilen():
    e = dx.ng3k_lesen(NG3K_BEISPIEL)
    assert [d.rufzeichen for d in e] == [["3B9/M0XYZ", "3B9KW"], ["5R8XX"], ["VP2V/NY0AA"]]
    a = e[0]
    assert (a.gebiet, a.beginn, a.ende, a.qsl) == ("Rodrigues I", "2026-10-20", "2026-11-28", "LoTW")
    assert a.zustand(HEUTE) == "QRV" and e[2].zustand(HEUTE) == "upcoming"
    assert "M0XYZ" not in a.rufzeichen                 # Heimatrufzeichen allein zählt nicht


def test_frequenzen_aus_infotext():
    e = dx.ng3k_lesen(NG3K_BEISPIEL)
    f = [(x.khz, x.modus, x.hinweis) for x in e[1].frequenzen]
    assert f == [(7056, "FT8", "F/H"), (10131, "FT8", "F/H"), (14090, "FT8", "F/H"), (18095, "FT8", "F/H")]
    assert [(x.khz, x.modus) for x in e[2].frequenzen] == [(1826.5, "CW"), (14083, "RTTY")]
    assert e[1].frequenzen[2].dial_hz == 14_090_000
    assert dx.frequenzen_aus_text("IOTA AF-013, 2019, QSL 12345") == []


def test_dxworld_und_zusammenfuehren():
    w = dx.dxworld_lesen(DXW_BEISPIEL)
    assert [(d.rufzeichen, d.gebiet, d.gemeldet) for d in w] == [(["5R8XX"], "Madagascar", "2026-11-23"),
                                                                    (["T88ZZ"], "Palau", "2026-11-22")]
    assert [(x.khz, x.modus) for x in w[0].frequenzen] == [(14080, "FT4")]
    z = dx.zusammenfuehren(dx.ng3k_lesen(NG3K_BEISPIEL), w)
    m = next(d for d in z if "5R8XX" in d.rufzeichen)
    assert m.quellen == ["NG3K", "DX-World"] and m.beginn == "2026-11-01"
    assert (14080, "FT4") in [(x.khz, x.modus) for x in m.frequenzen] and len(m.links) == 2
    t = next(d for d in z if "T88ZZ" in d.rufzeichen)
    assert t.zustand(HEUTE) == "announced" and t.vorbei(dt.date(2027, 3, 1))
    k = dx.Kalender(z)
    assert k.finde("3B9/M0XYZ", HEUTE) and k.finde("<T88ZZ>", HEUTE) and not k.finde("VP2V/NY0AA", HEUTE)
    assert not k.finde("M0XYZ", HEUTE)


def test_zwischenspeicher(tmp_path, monkeypatch):
    datei = tmp_path / "dx.json"
    seiten = {dx.NG3K: NG3K_BEISPIEL, dx.DXWORLD: DXW_BEISPIEL}
    monkeypatch.setattr(dx, "_holen", lambda url, t: seiten[url])
    k = dx.laden(datei=datei)
    assert datei.exists() and len(k.eintraege) == 4
    # frisch: kein Netz nötig
    monkeypatch.setattr(dx, "_holen", lambda url, t: (_ for _ in ()).throw(OSError("offline")))
    k2 = dx.laden(datei=datei)
    assert [d.rufzeichen for d in k2.eintraege] == [d.rufzeichen for d in k.eintraege]
    assert k2.eintraege[1].frequenzen[0].khz == k.eintraege[1].frequenzen[0].khz
    # erzwungen, aber offline: Zwischenspeicher bleibt
    k3 = dx.laden(datei=datei, erzwingen=True)
    assert len(k3.eintraege) == 4


def test_filter_hebt_dxpedition_hervor():
    k = dx.Kalender(dx.ng3k_lesen(NG3K_BEISPIEL))
    d = k.finde("5R8XX", HEUTE)
    r, g = filtermodul.Filterregeln(), filtermodul.Gearbeitet()
    b = filtermodul.bewerten("5R8XX", "CQ 5R8XX LH45", -12, "20m", "FT8", "DO6SJR", "LH45", r, g, None, d)
    assert b.art == "dxped" and b.zeigen and "Madagascar" in b.grund
    # auf Band und Betriebsart schon gearbeitet: normal grau
    g.band_modus.add(("5R8XX", "20m", "FT8"))
    b = filtermodul.bewerten("5R8XX", "CQ 5R8XX LH45", -12, "20m", "FT8", "DO6SJR", "LH45", r, g, None, d)
    assert b.art == "gearbeitet"
    r.dxpeditionen = False
    b = filtermodul.bewerten("5R8XX", "CQ 5R8XX LH45", -12, "40m", "FT8", "DO6SJR", "LH45", r, g, None, d)
    assert b.art == "cq"


def test_fenster_und_abstimmen(monkeypatch):
    from PySide6.QtWidgets import QApplication, QPushButton

    from hamtoolbox.ui.dxped_ansicht import DXpeditionFenster
    monkeypatch.setattr(DXpeditionFenster, "_heute", lambda self: HEUTE)       # Beispieldaten gelten um HEUTE

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.sitzung.band = "20 m|FT8"
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    f._dxped_uebernehmen(dx.Kalender(dx.ng3k_lesen(NG3K_BEISPIEL), 1.0))
    f.kopf.modus.setCurrentText("PSK31")
    f.dxpeditionen_zeigen()
    w = f._dxped_fenster
    assert w.tabelle.rowCount() == 3
    zeile = next(i for i in range(3) if w.tabelle.item(i, 1).text().startswith("5R8XX"))
    w.tabelle.selectRow(zeile)
    knoepfe = [w.knoepfe.itemAt(i).widget() for i in range(w.knoepfe.count())]
    k14 = next(k for k in knoepfe if isinstance(k, QPushButton) and k.text().startswith("14090"))
    k14.click()
    assert f.kopf.modus.currentText() == "FT8" and f.kopf.aktuelles_band.name == "20 m"
    assert abs(f.kopf.dial.value() - 14.090) < 1e-6 and f._ap_name == "slot"
    w.close()
    f.close()
