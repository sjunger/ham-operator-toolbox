"""Kopfleiste: Betriebsart und Band getrennt, Reiter je Betriebsart, große Frequenzanzeige."""

import os
import sys

import pytest
from hamtoolbox.ui.kopfleiste import eintraege
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent


def _fenster():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
    e.sitzung.band = "20 m|FT8"
    return app, Hauptfenster(e, ntp_pruefen=False)


def test_familie():
    from hamtoolbox.ui.kopfleiste import familie
    assert [familie(m) for m in ("Q65-60D", "JT65C", "OLIVIA-8-250", "MSK144-30", "FREEDV", "PACKET", "FT8")] == \
        ["Q65", "JT65", "Olivia", "MSK144", "FreeDV", "APRS/Packet", "FT8"]


def test_betriebsart_filtert_baender_und_arbeitsplatz():
    app, f = _fenster()
    k = f.kopf
    assert k.modus.currentText() == "FT8" and k.aktuelles_band.schluessel == "20 m|FT8"
    assert f._ap_name == "slot" and f.stapel.currentWidget() is f._ap["slot"]
    assert not f.reiter.isTabVisible(f.reiter.indexOf(f.meteor))
    # PSK31: eigener Arbeitsplatz mit Wasserfall oben, gleiches Band bevorzugt
    k.modus.setCurrentText("PSK31")
    assert k.aktuelles_band.modus == "PSK31" and k.aktuelles_band.name == "20 m"
    assert f._ap_name == "klartext" and f.wasserfall.parent() is f._wf_platz["klartext"]
    assert k._sichtbar and all(b.modus == "PSK31" for b in k._sichtbar)
    # Varianten erscheinen in der Bandauswahl (Q65)
    k.modus.setCurrentText("Q65")
    texte = eintraege(k.band)
    assert "13 cm  60D (exp.)" in texte and not any("Q65" in t for t in texte) and f._ap_name == "slot"
    # MSK144: Meteor-Scatter-Reiter links
    k.modus.setCurrentText("MSK144")
    assert f.reiter.isTabVisible(f.reiter.indexOf(f.meteor))
    # Packet: Karte rechts; SSTV ohne RX-/TX-Audio in der Sendeleiste
    k.modus.setCurrentText("APRS/Packet")
    assert f._ap_name == "packet" and f.karte.parent() is f._karte_platz["packet"]
    k.modus.setCurrentText("SSTV")
    app.processEvents()
    assert f._ap_name == "sstv" and not f.bedienung.rx_hz.isVisibleTo(f)
    # DATV: kein Band, eigener Arbeitsplatz
    k.modus.setCurrentText("DATV")
    assert not k.band.isEnabled() and f.stapel.currentWidget() is f.datv
    k.modus.setCurrentText("FT8")
    assert f._ap_name == "slot" and f.karte.parent() is f._seite_karte
    assert not f.reiter.isTabVisible(f.reiter.indexOf(f.meteor))
    f.close()


def test_aufteilung_als_anteil_und_nach_inhalt():
    import time
    app, f = _fenster()
    f.resize(1600, 1000)
    f.show()

    def warten():
        t = time.time()
        while time.time() - t < 0.3:
            app.processEvents()
    f.kopf.modus.setCurrentText("PSK31")
    warten()
    ap = f._ap["klartext"]
    ap.setSizes([200, 600])
    f.kopf.modus.setCurrentText("FT8")
    warten()
    assert f.e.sitzung.aufteilung["klartext"] == pytest.approx([0.25, 0.75], abs=0.02)
    # FreeDV ohne gemerkte Aufteilung: Ansicht in ihrer natürlichen Höhe, Rest für den Wasserfall
    f.e.sitzung.aufteilung["freedv"] = [300, 300]          # alte Pixelwerte werden verworfen
    f.kopf.modus.setCurrentText("FreeDV")
    warten()
    fd = f._ap["freedv"]
    assert fd.sizes()[0] > fd.sizes()[1] and abs(fd.sizes()[1] - f.freedv.sizeHint().height()) < 40
    f.close()


def test_frequenzanzeige():
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.ui.frequenz import FrequenzAnzeige
    QApplication.instance() or QApplication([])
    w = FrequenzAnzeige()
    w.setValue(14.074)
    werte = []
    w.valueChanged.connect(werte.append)
    w.resize(w.sizeHint())
    w.grab()                                          # zeichnen: Felder der Ziffern entstehen
    r = next(r for r, s in w._felder if s == 3)       # 1-kHz-Stelle
    pos = QPointF(r.center())
    w.wheelEvent(QWheelEvent(pos, pos, QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                             Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert abs(w.value() - 14.075) < 1e-9 and werte
    w._wahl = 0
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    w.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier))
    assert abs(w.value() - 14.074999) < 1e-9
    w.eingabe_oeffnen()
    w._eingabe.setText("2320,065")
    w._eingabe_fertig()
    assert abs(w.value() - 2320.065) < 1e-9


def _breiteste(fenster, n=8):
    """Für die Fehlermeldung: die sichtbaren Teile mit der größten Mindestbreite (Klasse, Text, Breite, Schrift)."""
    from PySide6.QtWidgets import QWidget
    teile = []
    for w in fenster.findChildren(QWidget):
        if w.isVisibleTo(fenster):
            text = w.text()[:40] if hasattr(w, "text") and callable(w.text) else ""
            teile.append((w.minimumSizeHint().width(), type(w).__name__, text, w.font().family()))
    return sorted(teile, reverse=True)[:n]


@pytest.mark.skipif(sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen",
                    reason="Qt ohne Bildschirm misst unter Windows Text gut doppelt so breit wie mit echten Schriften "
                           "(Statuszeile 1184 statt 537 px) – Mindestbreite auf echtem Windows prüfen")
def test_mindestbreite_nur_vom_sichtbaren_arbeitsplatz():
    """Unsichtbare Arbeitsplätze und Reiter (z. B. das breite HELL-Bild) dürfen das Fenster nicht verbreitern.
    Schrift fest 12 px (Segoe UI 9 pt bei 100 % unter Windows, Grundschrift ohne Bildschirm unter macOS/Linux): die
    Ersatzschrift von Qt ohne Bildschirm unter Windows ist viel breiter und sagt über echte Rechner nichts."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    vorher = app.font()
    schrift = QFont(vorher)
    schrift.setPixelSize(12)
    app.setFont(schrift)
    try:
        app, f = _fenster()
        f.resize(1200, 800)
        f.show()
        app.processEvents()
        for m in ("HELL", "FreeDV", "PSK31", "SSTV", "APRS/Packet", "FT8"):
            f.kopf.modus.setCurrentText(m)
            app.processEvents()
            assert f.minimumSizeHint().width() < 1400, \
                f"{m}: {f.minimumSizeHint().width()} px, Schrift {schrift.family()}; breiteste Teile: {_breiteste(f)}"
        f.close()
    finally:
        app.setFont(vorher)


@pytest.mark.parametrize("band,ap", [("80 m|FREEDV", "freedv"), ("20 m|PSK31", "klartext"), ("80 m|HELL", "hell"),
                                     ("20 m|SSTV", "sstv"), ("2 m|PACKET", "packet")])
def test_start_mit_gespeichertem_reiter(band, ap):
    """Beim Start darf der gespeicherte Reiter des FT8-Arbeitsplatzes (z. B. Kombiansicht) den Wasserfall nicht
    aus dem Arbeitsplatz der gespeicherten Betriebsart holen."""
    from PySide6.QtWidgets import QApplication

    from hamtoolbox.dienste import konfiguration
    from hamtoolbox.ui.hauptfenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    e = konfiguration.Einstellungen()
    e.station.rufzeichen = "DO6SJR"
    e.sitzung.band = band
    e.sitzung.reiter = 1                      # Band Activity + Wasserfall
    f = Hauptfenster(e, ntp_pruefen=False)
    f._sitzung_speichern = False
    f.resize(1400, 900)
    f.show()
    for _ in range(5):
        app.processEvents()
    assert f._ap_name == ap
    if ap in f._wf_platz:
        assert f.wasserfall.parent() is f._wf_platz[ap] and f.wasserfall.isVisible()
    f.close()


def test_cw_eigener_arbeitsplatz():
    """CW (Bake) hat einen eigenen Arbeitsplatz: Wasserfall oben, Bake und Pegelverlauf unten – keine FT8-Bedienung."""
    app, f = _fenster()
    f.kopf.modus.setCurrentText("CW")
    app.processEvents()
    assert f._ap_name == "cw" and f.wasserfall.parent() is f._wf_platz["cw"]
    assert f.bedienung.rx_hz.isVisibleTo(f) and f.bedienung.tx_hz.isVisibleTo(f)
    assert "DO6SJR" in f.cwa.text.text()
    gestartet = []
    f.cwa.starten.disconnect()                           # nicht wirklich senden
    f.cwa.starten.connect(lambda *a: gestartet.append(a))
    f.cwa.text.setText("VVV DE DL1XYZ")                  # fremdes Rufzeichen: abgelehnt
    f.cwa.start.click()
    assert not gestartet and "own callsign" in f.cwa.zustand.text()
    f.cwa.text.setText("VVV DE DO6SJR")
    f.cwa.start.click()
    assert gestartet and gestartet[-1][1] == "CW-12-20"
    f.cwa.zeige_pegel(-40.0, 12.5)
    f.cwa.zeige_pegel(-45.0, 7.0)
    assert f.cwa.snr.text() == "+7.0 dB" and "maximum +12.5" in f.cwa.werte.text()
    f.close()


def test_bandnamen_msk144_periode_und_aprs():
    app, f = _fenster()
    k = f.kopf
    k.modus.setCurrentText("APRS/Packet")
    texte = eintraege(k.band)
    # aufsteigend nach Frequenz; APRS 70 cm ist sendefähig (Kanal 432,500 im DARC-Bandplan)
    assert texte == ["40 m – RX only", "30 m", "20 m", "10 m", "2 m", "2 m ISS", "70 cm  9600 Bd (exp.)",
                     "70 cm  1200 Bd", "70 cm  LoRa (exp.)"]
    dial = [b.dial_hz for b in k._sichtbar]
    assert dial == sorted(dial)
    assert not any("PACKET" in t for t in texte)
    k.modus.setCurrentText("MSK144")
    assert k.tr.isVisibleTo(f) and k.aktuelles_band.modus == "MSK144-30"          # 30 s Standard
    namen = eintraege(k.band)
    assert len(namen) == len(set(namen)) and "6 m" in namen                      # eine Zeile je Band
    k.band.setCurrentIndex(k.band.findText("6 m"))
    assert k.aktuelles_band.modus == "MSK144-30"                                 # auch auf 6 m wählbar
    k.tr.setCurrentIndex(0)
    assert k.aktuelles_band.schluessel == "6 m|MSK144" and f.e.sitzung.msk_periode == 15
    k.modus.setCurrentText("FT8")
    assert not k.tr.isVisibleTo(f)
    f.close()


def test_klartext_markiert_rufzeichen(tmp_path, monkeypatch):
    """PSK/RTTY: Blacklist, Wish-List und heute gearbeitete Stationen im Empfangstext markiert."""
    monkeypatch.setenv("HAMTOOLBOX_HOME", str(tmp_path))
    app, f = _fenster()
    f.e.filter.blacklist, f.e.filter.wunschliste = ["DL1ABC"], ["K1ABC"]
    monkeypatch.setattr(f, "_gearbeitet_aktuell",
                        lambda: type("G", (), {"tag": {"DO1XYZ"}})())
    f.klartext.zeichen("CQ DE DL1ABC K1ABC DO1XYZ PA3QQ K\n")
    f.klartext.markierung_erneuern()
    app.processEvents()
    block = f.klartext.empfang.document().firstBlock()
    formate = {}
    for r in block.layout().formats():
        fm = r.format
        formate[block.text()[r.start:r.start + r.length]] = (fm.fontStrikeOut(), fm.fontWeight(),
                                                             fm.foreground().color().name())
    assert formate["DL1ABC"][0]
    assert formate["K1ABC"][1] > 400
    assert formate["DO1XYZ"][2] == "#9e9e9e" and "PA3QQ" not in formate
    f.close()


def test_gruppen_mit_ueberschrift():
    app, f = _fenster()
    k = f.kopf
    texte = [k.modus.itemText(i) for i in range(k.modus.count())]
    assert texte[0] == "Weak signal" and "Voice" in texte
    i = texte.index("Voice")
    assert k.modus.itemText(i - 1) == "" and not k.modus.model().item(i).isEnabled()      # Trennstrich, Überschrift
    assert eintraege(k.modus)[:3] == ["FT8", "FT4", "FT2"] and "Voice" not in eintraege(k.modus)
    texte = [k.band.itemText(i) for i in range(k.band.count())]
    assert texte[:2] == ["MF", "160 m"] and texte[3] == "HF"
    assert texte.index("VHF/UHF") < texte.index("Microwave")
    k.band.setCurrentIndex(texte.index("VHF/UHF"))                 # Überschrift ist nicht wählbar
    assert k.aktuelles_band is not None and k.aktuelles_band.name == "20 m"
    f.close()
