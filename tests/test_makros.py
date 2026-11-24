"""Makros: Vorgaben, Speichern je Gruppe, Dialog, CQ-Schleife im Hauptfenster (Datei-Senke)."""

import time

import pytest

from hamtoolbox.dienste import makros


def test_vorgaben_und_speichern(tmp_path):
    p = tmp_path / "makros.toml"
    assert makros.lade("klartext", p)[0][0] == "CQ" and len(makros.lade("hell", p)) == makros.ANZAHL
    eigene = makros.lade("hell", p)
    eigene[0] = ("CQ Test", 'CQ HELL TEST DE %M "Sonder"\nK')
    makros.speichere("hell", eigene, p)
    makros.speichere("jtty", makros.lade("jtty", p), p)
    assert makros.lade("hell", p)[0] == ("CQ Test", 'CQ HELL TEST DE %M "Sonder"\nK')
    assert makros.lade("klartext", p) == makros.VORGABEN["klartext"]       # andere Gruppe unberührt
    p.write_text("kaputt = [", encoding="utf-8")
    assert makros.lade("klartext", p) == makros.VORGABEN["klartext"]


def test_dialog_ergebnis():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.ui.makros import MakroDialog
    QApplication.instance() or QApplication([])
    d = MakroDialog("klartext", makros.VORGABEN["klartext"])
    d.tasten.setCurrentRow(2)
    d.name.setText("Rap")
    d.text.setPlainText("%H ur %R")
    d.tasten.setCurrentRow(0)
    erg = d.ergebnis()
    assert erg[2] == ("Rap", "%H ur %R") and erg[0] == makros.VORGABEN["klartext"][0]
    d.tasten.setCurrentRow(2)
    d._vorgabe()
    assert d.ergebnis()[2] == makros.VORGABEN["klartext"][2]


def _fenster(tmp_path):
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.geraete.append(konfiguration.Geraet(f"senke:{tmp_path / 'tx'}", "senden", "Senke"))
    e.sitzung.sender, e.sitzung.band = e.geraete[0].kennung, "2 m|PSK31"
    return app, Hauptfenster(e, ntp_pruefen=False)


def _warten(app, bedingung, s=30.0):
    ende = time.time() + s
    while time.time() < ende and not bedingung():
        app.processEvents()
        time.sleep(0.02)
    return bedingung()


def test_cq_schleife_durchgaenge_und_antwort(tmp_path):
    app, f = _fenster(tmp_path)
    sch = f.klartext.schleife
    sch.pause.setValue(2)
    sch.anzahl.setValue(2)
    gesendet = []
    alt = sch.senden_fn
    sch.senden_fn = lambda t: gesendet.append(t) or alt(t)
    sch.knopf.setChecked(True)
    assert gesendet and "DO6SJR" in gesendet[0]
    assert _warten(app, lambda: not sch.aktiv, 60)
    assert len(gesendet) == 2 and "2 Durchgänge" in sch.stand.text()
    # Antwort während der Pause hält die Schleife an
    sch.anzahl.setValue(5)
    sch.knopf.setChecked(True)
    assert _warten(app, lambda: sch._timer.isActive(), 60)
    f.klartext.zeichen("DO6SJR de DL1ABC pse k")
    assert not sch.aktiv and "Antwort" in sch.stand.text()
    # Halt Tx beendet die Schleife
    sch.knopf.setChecked(True)
    f.halt_tx()
    assert not sch.aktiv
    f.close()


def test_hell_schleife_ohne_erkennung(tmp_path):
    app, f = _fenster(tmp_path)
    assert not f.hell.schleife.erkennung
    f.hell.gegen.setText("DL1ABC")
    assert f.hell.makro_fuellen(f.hell.makros[2][1]).startswith("DL1ABC DE DO6SJR UR 599")
    f.close()
