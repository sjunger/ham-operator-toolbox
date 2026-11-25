"""Reiter „Meteor-Scatter“ (MSK144; wahlweise mit Sporadic-E-Reichweite) und Reiter „Sporadic-E“ (FT8/FT4/Q65 auf
10/6/4/2 m; dieselbe Klasse mit `es=True`: Es-Betrieb statt Himmel und Ströme):

- Betrieb: Ping-Zeitleiste der Dekodierungen (Zeit, Stärke), Zähler je Viertelstunde.
- Himmel: Rundblick mit Radianten, Ring der Meteorspuren, Apex, Mond, Sonne, Sternbilder, Antennenkeule; Zeit live
  oder verschoben.
- Ströme: aktive Ströme mit Rate und Radiantenstand, Vorschau der Rate über 24 h.
- Antenne: Kompass mit Dichterose und Empfehlung (quer zum Radianten), Yagi-Elemente, Sektor 500–2200 km
  (Meteor) bzw. 900–2300 km (Sporadic-E) mit erreichbaren Ländern, optional Rotor über rotctld.
- Sked: Gegenstation per Locator – Entfernung, Richtungen, Mittelpunkt, Reichweite; Periode und T/R-Zeit.

Sporadic-E-Betrieb: Entfernung der gehörten Stationen über der Zeit (kurz, 1 Sprung, 2 Sprünge), Richtung der
Öffnung, Untergrenze für foEs je Empfang, daraus die höchste Frequenz für einen Sprung und die Bänder, die gehen
sollten; grobe Aussicht nach Saison und Tageszeit (`hamtoolbox.himmel.es`).

Modell und Daten wie meteor-scatter.j-lab.io (`hamtoolbox.himmel`).
"""

from __future__ import annotations

import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from hamtoolbox.himmel import astro, meteor
from hamtoolbox.himmel import es as esmodell
from hamtoolbox.himmel.daten import Himmelsdaten
from hamtoolbox.ui.himmel_ansicht import Himmelsansicht, Kompass

ES_MIN_KM, ES_MAX_KM = esmodell.EIN_SPRUNG_MIN_KM, round(esmodell.EIN_SPRUNG_MAX_KM, -1)
SPRUNG_FARBE = {"kurz": "#ffc94a", "1 Sprung": "#5fd38d", "2 Sprünge": "#6ee7ff", "mehrfach": "#d58cff"}


class MeteorAnsicht(QWidget):
    periode_gewaehlt = Signal(bool)          # True = erste (gerade) Periode
    meldung = Signal(str)

    def __init__(self, parent=None, es: bool = False):
        super().__init__(parent)
        self.es = es
        self._berichte: list[esmodell.Bericht] = []
        self.oeffnung: esmodell.Oeffnung | None = None
        self.daten: Himmelsdaten | None = None
        self.lat, self.lon, self.locator = 51.0, 7.0, ""
        self.versatz_s = 0.0                 # Zeitverschiebung gegenüber jetzt
        self.lage: meteor.Lage | None = None
        self.rotor = None
        self._pings: list[tuple[float, int, str]] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        kopf = QHBoxLayout()
        self.zeit = QLabel("")
        kopf.addWidget(self.zeit)
        for text, s in (("−1 d", -86400), ("−1 h", -3600), ("Jetzt", 0), ("+1 h", 3600), ("+1 d", 86400)):
            b = QPushButton(text)
            b.setMaximumWidth(60)
            b.clicked.connect(lambda _=False, s=s: self._verschieben(s))
            kopf.addWidget(b)
        kopf.addSpacing(16)
        art_text = QLabel("Ausbreitung")
        kopf.addWidget(art_text)
        self.art = QComboBox()
        self.art.addItems(["Meteor-Scatter", "Sporadic-E"])
        if es:
            self.art.setCurrentIndex(1)
            self.art.hide()
            art_text.hide()
        self.art.setToolTip("Meteor-Scatter: Sektor 500–2200 km; Sporadic-E: einfacher Sprung 900–2300 km")
        self.art.currentIndexChanged.connect(self._erneuern)
        kopf.addWidget(self.art)
        kopf.addStretch(1)
        self.quelle = QLabel("")
        self.quelle.setStyleSheet("color: gray")
        kopf.addWidget(self.quelle)
        lay.addLayout(kopf)
        self.unter = QTabWidget()
        lay.addWidget(self.unter, 1)
        if es:
            self._es_betrieb()
            self.himmel = Himmelsansicht()      # nicht gezeigt; hält Antennenrichtung und Keule wie beim Meteor
        else:
            self._betrieb()
            self._himmel()
            self._stroeme()
        self._antenne()
        self._sked()
        self._takt = QTimer(self)
        self._takt.timeout.connect(self._erneuern)
        self._takt.start(5000)

    # --- Unterreiter ----------------------------------------------------------------------------
    def _betrieb(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        self.ping_plot = pg.PlotWidget(background="#101418")
        self.ping_plot.setLabel("bottom", "Minuten vor jetzt")
        self.ping_plot.setLabel("left", "SNR [dB]")
        self.ping_plot.showGrid(x=True, y=True, alpha=0.2)
        self.ping_punkte = pg.ScatterPlotItem(size=9, pen=None)
        self.ping_plot.addItem(self.ping_punkte)
        v.addWidget(self.ping_plot, 2)
        self.ping_info = QLabel("Noch keine Dekodierungen")
        v.addWidget(self.ping_info)
        self.ping_liste = QTableWidget(0, 4)
        self.ping_liste.setHorizontalHeaderLabels(["UTC", "dB", "Station", "Nachricht"])
        self.ping_liste.verticalHeader().hide()
        self.ping_liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.ping_liste.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.ping_liste, 1)
        self.unter.addTab(w, "Betrieb")

    def _himmel(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        schalter = QHBoxLayout()
        self.himmel = Himmelsansicht()
        for schl, text in (("ring", "Spurenring"), ("sternbilder", "Sternbilder"), ("raster", "Gradraster"),
                           ("keule", "Antennenkeule")):
            cb = QCheckBox(text)
            cb.setChecked(True)
            cb.toggled.connect(lambda an, s=schl: (self.himmel.ueberlagerungen.__setitem__(s, an),
                                                   self.himmel.update()))
            schalter.addWidget(cb)
        schalter.addStretch(1)
        schalter.addWidget(QLabel("Ziehen dreht den Blick"))
        v.addLayout(schalter)
        v.addWidget(self.himmel, 1)
        self.himmel_info = QLabel("")
        v.addWidget(self.himmel_info)
        self.unter.addTab(w, "Himmel")

    def _stroeme(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        self.strom_liste = QTableWidget(0, 7)
        self.strom_liste.setHorizontalHeaderLabels(["Strom", "Name", "ZHR jetzt", "Maximum", "Radiant Az",
                                                    "Höhe", "wirksam"])
        self.strom_liste.verticalHeader().hide()
        self.strom_liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.strom_liste.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.strom_liste, 1)
        self.vorschau = pg.PlotWidget(background="#101418")
        self.vorschau.setLabel("bottom", "Stunden ab jetzt")
        self.vorschau.setLabel("left", "Rate (wirksam)")
        self.vorschau.showGrid(x=True, y=True, alpha=0.2)
        self.vorschau.addLegend()
        self.kurve_ges = self.vorschau.plot(pen=pg.mkPen("#6ee7ff", width=2), name="gesamt")
        self.kurve_spor = self.vorschau.plot(pen=pg.mkPen("#ffc94a", width=1), name="sporadisch")
        v.addWidget(self.vorschau, 1)
        self.unter.addTab(w, "Ströme")

    def _antenne(self) -> None:
        w = QWidget()
        h = QHBoxLayout(w)
        self.kompass = Kompass()
        self.kompass.richtung_gewaehlt.connect(self.setze_antenne)
        h.addWidget(self.kompass, 1)
        rechts = QVBoxLayout()
        f = QFormLayout()
        self.elemente = QSpinBox()
        self.elemente.setRange(3, 25)
        self.elemente.setValue(5)
        self.elemente.setSuffix(" El.")
        self.elemente.valueChanged.connect(self._yagi)
        f.addRow("Yagi", self.elemente)
        self.yagi_info = QLabel("")
        f.addRow("", self.yagi_info)
        self.richtung = QDoubleSpinBox()
        self.richtung.setRange(0, 359.9)
        self.richtung.setWrapping(True)
        self.richtung.setSuffix(" °")
        self.richtung.setValue(180)
        self.richtung.valueChanged.connect(self.setze_antenne)
        f.addRow("Richtung", self.richtung)
        empf = QPushButton("Empfehlung übernehmen")
        empf.clicked.connect(lambda: (self.es or self.lage) and self.setze_antenne(self._empfehlung()))
        f.addRow("", empf)
        rechts.addLayout(f)
        self.reichweite = QLabel("")
        self.reichweite.setWordWrap(True)
        rechts.addWidget(QLabel("Erreichbar im Sektor (DXCC, ab km):"))
        rechts.addWidget(self.reichweite, 1)
        rg = QGroupBox("Rotor (Hamlib rotctld, optional)")
        rf = QFormLayout(rg)
        self.rotor_host = QLineEdit("127.0.0.1")
        self.rotor_port = QSpinBox()
        self.rotor_port.setRange(1, 65535)
        self.rotor_port.setValue(4533)
        zeile = QHBoxLayout()
        zeile.addWidget(self.rotor_host)
        zeile.addWidget(self.rotor_port)
        rf.addRow("rotctld", zeile)
        self.rotor_an = QCheckBox("Rotor auf die Antennenrichtung stellen")
        self.rotor_an.toggled.connect(self._rotor_umschalten)
        rf.addRow("", self.rotor_an)
        self.rotor_info = QLabel("aus")
        rf.addRow("", self.rotor_info)
        rechts.addWidget(rg)
        h.addLayout(rechts, 1)
        self.unter.addTab(w, "Antenne")
        self._yagi(self.elemente.value())

    def _sked(self) -> None:
        w = QWidget()
        f = QFormLayout(w)
        self.gegen_ruf = QLineEdit()
        self.gegen_ruf.setPlaceholderText("Rufzeichen")
        f.addRow("Gegenstation", self.gegen_ruf)
        self.gegen_loc = QLineEdit()
        self.gegen_loc.setPlaceholderText("Locator, z. B. IO91wm")
        self.gegen_loc.textChanged.connect(self._sked_rechnen)
        f.addRow("Locator", self.gegen_loc)
        self.sked_info = QLabel("")
        self.sked_info.setWordWrap(True)
        self.sked_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f.addRow("", self.sked_info)
        knoepfe = QHBoxLayout()
        ant = QPushButton("Antenne auf Gegenstation")
        ant.clicked.connect(self._sked_antenne)
        knoepfe.addWidget(ant)
        erste = QPushButton("Ich sende in der 1. Periode")
        erste.clicked.connect(lambda: self.periode_gewaehlt.emit(True))
        knoepfe.addWidget(erste)
        zweite = QPushButton("Ich sende in der 2. Periode")
        zweite.clicked.connect(lambda: self.periode_gewaehlt.emit(False))
        knoepfe.addWidget(zweite)
        knoepfe.addStretch(1)
        f.addRow("", knoepfe)
        hinweis = QLabel("Sporadic-E: ein Sprung reicht etwa 900–2350 km; die Gegenstation sendet in der anderen "
                         "Periode als ich." if self.es else
                         "Üblich: Die westlichere Station sendet in der 1. Periode (Vereinbarung im Sked). "
                         "MSK144 15 s (MSK144) oder 30 s (MSK144-30) T/R über die Betriebsart im Band.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        f.addRow("", hinweis)
        self.unter.addTab(w, "Sked")

    def _es_betrieb(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        self.es_info = QLabel("")
        self.es_info.setWordWrap(True)
        v.addWidget(self.es_info)
        oben = QHBoxLayout()
        self.es_plot = pg.PlotWidget(background="#101418")
        self.es_plot.setLabel("bottom", "Minuten vor jetzt")
        self.es_plot.setLabel("left", "Entfernung [km]")
        self.es_plot.showGrid(x=True, y=True, alpha=0.2)
        self.es_plot.setXRange(-60, 0)
        self.es_plot.setYRange(0, 5000)
        for km, text in ((ES_MIN_KM, "900 km"), (ES_MAX_KM, "1 Sprung"), (2 * ES_MAX_KM, "2 Sprünge")):
            linie = pg.InfiniteLine(km, angle=0, pen=pg.mkPen("#4a5a6a", style=Qt.PenStyle.DashLine),
                                    label=text, labelOpts={"position": 0.05, "color": "#8aa0b4"})
            self.es_plot.addItem(linie)
        self.es_punkte = pg.ScatterPlotItem(size=9, pen=None)
        self.es_plot.addItem(self.es_punkte)
        oben.addWidget(self.es_plot, 3)
        self.es_baender = QTableWidget(len(esmodell.BAENDER), 3)
        self.es_baender.setHorizontalHeaderLabels(["Band", "foEs nötig", "jetzt"])
        self.es_baender.verticalHeader().hide()
        self.es_baender.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.es_baender.setToolTip("foEs, ab der das Band über einen ganzen Sprung (≈ 2350 km) geht; kürzere "
                                   "Entfernungen brauchen mehr")
        for i, (name, f) in enumerate(esmodell.BAENDER.items()):
            self.es_baender.setItem(i, 0, QTableWidgetItem(name))
            self.es_baender.setItem(i, 1, QTableWidgetItem(f"{esmodell.foes_fuer(f):.1f} MHz"))
            self.es_baender.setItem(i, 2, QTableWidgetItem("–"))
        self.es_baender.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        oben.addWidget(self.es_baender, 1)
        v.addLayout(oben, 2)
        self.es_liste = QTableWidget(0, 8)
        self.es_liste.setHorizontalHeaderLabels(["UTC", "dB", "Station", "Locator", "km", "Richtung", "Sprung",
                                                 "foEs ≥ / Mitte"])
        self.es_liste.verticalHeader().hide()
        self.es_liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.es_liste.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.es_liste, 1)
        hinweis = QLabel("Ausgewertet werden Dekodierungen mit Locator. Die foEs-Untergrenze folgt aus Frequenz und "
                         "Entfernung (Sekantengesetz, E-Schicht 110 km); die Aussicht ist eine grobe Klimatologie, "
                         "keine Vorhersage.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        v.addWidget(hinweis)
        self.unter.addTab(w, "Betrieb")

    def setze_frequenz(self, f_mhz: float) -> None:
        """Dial-Frequenz des Bandes (für die foEs-Abschätzung)."""
        self.f_mhz = f_mhz

    def bericht(self, t: float, snr: int, station: str, locator: str, f_mhz: float | None = None) -> None:
        """Dekodierung mit Locator: Entfernung, Richtung und Mittelpunkt des Wegs, foEs-Untergrenze."""
        if not station or len(locator) < 4:
            return
        from hamtoolbox.modi.packet import aprs
        try:
            lat2, lon2 = aprs.locator_mitte(locator)
        except (ValueError, IndexError):
            return
        km, richtung = astro.entfernung_richtung(self.lat, self.lon, lat2, lon2)
        if km < 50:
            return
        mlat, mlon = astro.mittelpunkt(self.lat, self.lon, lat2, lon2)
        b = esmodell.Bericht(t, station, locator, snr, f_mhz or getattr(self, "f_mhz", 50.3), km, richtung,
                             mlat, mlon)
        self._berichte = [x for x in self._berichte if time.time() - x.t < 3600 and x.station != station] + [b]
        z = self.es_liste.rowCount()
        self.es_liste.insertRow(z)
        mitte = aprs.locator_aus(mlat, mlon)[:4]
        werte = (time.strftime("%H:%M:%S", time.gmtime(t)), f"{snr:+d}", station, locator, f"{km:.0f}",
                 f"{richtung:.0f}°", esmodell.sprungart(km),
                 (f"{b.foes:.1f} MHz · " if b.foes else "") + f"Mitte {mitte}")
        for j, wert in enumerate(werte):
            self.es_liste.setItem(z, j, QTableWidgetItem(wert))
        while self.es_liste.rowCount() > 500:
            self.es_liste.removeRow(0)
        self.es_liste.scrollToBottom()
        self._es_erneuern()

    def _es_erneuern(self) -> None:
        t = self.jetzt()
        self.zeit.setText(time.strftime("%d.%m.%Y %H:%M UTC", time.gmtime(t))
                          + ("  (live)" if self.versatz_s == 0 else f"  (verschoben {self.versatz_s / 3600:+.0f} h)"))
        jetzt = time.time()
        self._berichte = [b for b in self._berichte if jetzt - b.t < 3600]
        self.oeffnung = o = esmodell.auswerten(self._berichte, jetzt)
        x = np.array([(b.t - jetzt) / 60 for b in self._berichte])
        y = np.array([b.km for b in self._berichte], float)
        self.es_punkte.setData(x, y, brush=[pg.mkBrush(SPRUNG_FARBE[esmodell.sprungart(b.km)])
                                            for b in self._berichte])
        aussicht = esmodell.aussicht(t, self.lat, self.lon)
        if o.anzahl:
            text = (f"<b>Öffnung</b>: {o.anzahl} Stationen in 15 min, {o.bereich[0]:.0f}–{o.bereich[1]:.0f} km, "
                    f"Richtung {o.richtung:.0f}° · foEs ≥ {o.foes:.1f} MHz → höchste Frequenz für einen Sprung "
                    f"≈ {o.muf:.0f} MHz · sollte gehen: {', '.join(o.offen) or '–'}")
        else:
            text = "Keine Sporadic-E-Öffnung erkannt (keine Station mit Locator über 900 km in 15 min)."
        self.es_info.setText(text + f"<br>Aussicht: {aussicht}")
        for i, (name, f) in enumerate(esmodell.BAENDER.items()):
            offen = name in o.offen
            item = QTableWidgetItem("offen" if offen else "–")
            if offen:
                item.setBackground(pg.mkColor("#1f5f2a"))
            self.es_baender.setItem(i, 2, item)
        self.kompass.punkte = [(b.richtung, min(1.0, b.km / (2 * ES_MAX_KM))) for b in self._berichte
                               if jetzt - b.t < 900]
        self.kompass.oeffnung = o.richtung
        self.kompass.update()
        self._reichweite()

    # --- Daten und Zeit ------------------------------------------------------------------------
    def setze_daten(self, daten: Himmelsdaten) -> None:
        self.daten = daten
        self.himmel.sternbilder = daten.sternbilder
        stand = time.strftime("%d.%m.%Y", time.localtime(daten.stand)) if daten.stand else ""
        self.quelle.setText({"netz": f"Daten: meteor-scatter.j-lab.io ({stand})",
                             "zwischenspeicher": f"Daten: Zwischenspeicher ({stand})",
                             "eingebaut": "Daten: eingebaut (ohne Länder und Sternbilder)"}[daten.herkunft])
        self._erneuern()

    def setze_standort(self, lat: float, lon: float, locator: str = "") -> None:
        self.lat, self.lon, self.locator = lat, lon, locator
        self._erneuern()
        self._sked_rechnen()

    def _verschieben(self, s: float) -> None:
        self.versatz_s = 0.0 if s == 0 else self.versatz_s + s
        self._erneuern()

    def jetzt(self) -> float:
        return time.time() + self.versatz_s

    def _erneuern(self) -> None:
        if self.es:
            self._es_erneuern()
            return
        if not self.daten:
            return
        t = self.jetzt()
        self.lage = meteor.lage(self.lat, self.lon, t, self.daten.stroeme)
        lg = self.lage
        self.zeit.setText(time.strftime("%d.%m.%Y %H:%M UTC", time.gmtime(t))
                          + ("  (live)" if self.versatz_s == 0 else f"  (verschoben {self.versatz_s / 3600:+.0f} h)"))
        self.himmel.lage = lg
        self.himmel.update()
        self.kompass.lage = lg
        self.kompass.update()
        top = ", ".join(f"{s.strom.code} {s.zhr:.0f}" for s in lg.stroeme[:3]) or "nur sporadisch"
        self.himmel_info.setText(f"Rate (wirksam) {lg.gesamt:.0f} · sporadisch {lg.sporadisch:.1f} · {top} · "
                                 f"Apex Az {lg.apex_az:.0f}° Höhe {lg.apex_alt:.0f}° · Sonne {lg.sonne_alt:+.0f}° · "
                                 f"Empfehlung {lg.beste_az:.0f}°/{astro.wrap360(lg.beste_az + 180):.0f}°")
        self._stromtabelle()
        self._reichweite()

    def _stromtabelle(self) -> None:
        lg = self.lage
        if not lg:
            return
        self.strom_liste.setRowCount(len(lg.stroeme))
        for i, s in enumerate(lg.stroeme):
            maximum = f"{s.strom.peak[1]:.1f}.{s.strom.peak[0]:02d}."
            werte = (s.strom.code, s.strom.name + (" (Tagstrom)" if s.strom.tag and "Tag" not in s.strom.name else ""),
                     f"{s.zhr:.0f}", maximum + f" ({s.tage:+.1f} d)", f"{s.az:.0f}°", f"{s.alt:+.0f}°",
                     f"{s.wirksam:.1f}")
            for j, w in enumerate(werte):
                self.strom_liste.setItem(i, j, QTableWidgetItem(w))
        t0 = self.jetzt()
        stunden = np.arange(0, 24.5, 0.5)
        ges, spor = [], []
        for hh in stunden:
            l2 = meteor.lage(self.lat, self.lon, t0 + hh * 3600, self.daten.stroeme)
            ges.append(l2.gesamt)
            spor.append(l2.sporadisch)
        self.kurve_ges.setData(stunden, ges)
        self.kurve_spor.setData(stunden, spor)

    # --- Antenne -------------------------------------------------------------------------------
    def _empfehlung(self) -> float:
        """Die Richtung der besten Achse, die näher an der aktuellen Antennenrichtung liegt; bei Sporadic-E die
        mittlere Richtung der Öffnung."""
        if self.es:
            o = self.oeffnung
            return o.richtung if o and o.richtung is not None else self.kompass.antenne
        b = self.lage.beste_az
        return b if abs(astro.wrap180(b - self.kompass.antenne)) <= 90 else astro.wrap360(b + 180)

    def _yagi(self, n: int) -> None:
        hpbw, dbd = meteor.yagi(n)
        self.yagi_info.setText(f"Keule −3 dB {hpbw:.0f}° · Gewinn ≈ {dbd:.1f} dBd")
        self.kompass.hpbw = self.himmel.hpbw = hpbw
        self.kompass.update()
        self.himmel.update()
        self._reichweite()

    def setze_antenne(self, az: float) -> None:
        az = astro.wrap360(az)
        self.kompass.antenne = self.himmel.antenne = az
        if abs(self.richtung.value() - az) > 0.05:
            self.richtung.blockSignals(True)
            self.richtung.setValue(az)
            self.richtung.blockSignals(False)
        self.kompass.update()
        self.himmel.update()
        self._reichweite()
        if self.rotor is not None:
            try:
                self.rotor.setze(az)
                self.rotor_info.setText(f"Rotor → {az:.0f}°")
            except OSError as exc:
                self.rotor_info.setText(str(exc))

    def _rotor_umschalten(self, an: bool) -> None:
        if not an:
            self.rotor = None
            self.rotor_info.setText("aus")
            return
        from hamtoolbox.geraete.rotor import Rotor, RotorFehler
        r = Rotor(self.rotor_host.text().strip() or "127.0.0.1", self.rotor_port.value())
        try:
            az, el = r.lese()
        except RotorFehler as exc:
            self.rotor_info.setText(str(exc))
            self.rotor_an.blockSignals(True)
            self.rotor_an.setChecked(False)
            self.rotor_an.blockSignals(False)
            return
        self.rotor = r
        self.rotor_info.setText(f"verbunden, Rotor steht auf {az:.0f}°")
        self.setze_antenne(self.kompass.antenne)

    def _reichweite(self) -> None:
        if not self.daten or not self.daten.welt:
            self.reichweite.setText("Länderdaten fehlen (kein Netz beim ersten Laden)")
            return
        es = self.art.currentIndex() == 1
        lo, hi = (ES_MIN_KM, ES_MAX_KM) if es else (meteor.SCATTER_MIN_KM, meteor.SCATTER_MAX_KM)
        laender = meteor.erreichbar(self.lat, self.lon, self.kompass.antenne, self.kompass.hpbw, self.daten.welt,
                                    lo, hi)
        self.reichweite.setText(f"Sektor {self.kompass.antenne:.0f}° ± {self.kompass.hpbw / 2:.0f}°, "
                                f"{lo:.0f}–{hi:.0f} km: " + (", ".join(f"{x.praefix} ({x.ab_km:.0f})"
                                                                     for x in laender[:24]) or "keine Landfläche"))

    # --- Sked ----------------------------------------------------------------------------------
    def _sked_rechnen(self) -> None:
        loc = self.gegen_loc.text().strip()
        self.kompass.ziel = None
        if len(loc) < 4:
            self.sked_info.setText("")
            self.kompass.update()
            return
        from hamtoolbox.modi.packet import aprs
        try:
            lat2, lon2 = aprs.locator_mitte(loc)
        except (ValueError, IndexError):
            self.sked_info.setText("Locator ungültig")
            return
        dk, hin = astro.entfernung_richtung(self.lat, self.lon, lat2, lon2)
        _, rueck = astro.entfernung_richtung(lat2, lon2, self.lat, self.lon)
        mlat, mlon = astro.mittelpunkt(self.lat, self.lon, lat2, lon2)
        es = self.art.currentIndex() == 1
        lo, hi = (ES_MIN_KM, ES_MAX_KM) if es else (meteor.SCATTER_MIN_KM, meteor.SCATTER_MAX_KM)
        bewertung = ("im günstigen Bereich" if lo <= dk <= hi else
                     "zu nah – eher Troposphäre" if dk < lo else "zu weit für einen Sprung")
        from hamtoolbox.modi.packet.aprs import locator_aus
        self.sked_info.setText(f"Entfernung {dk:.0f} km ({bewertung}) · Richtung hin {hin:.0f}°, zurück {rueck:.0f}° · "
                               f"Mittelpunkt {locator_aus(mlat, mlon)}")
        self.kompass.ziel = hin
        self.kompass.update()

    def _sked_antenne(self) -> None:
        if self.kompass.ziel is not None:
            self.setze_antenne(self.kompass.ziel)

    # --- Pings ---------------------------------------------------------------------------------
    def ping(self, t: float, snr: int, station: str, text: str) -> None:
        self._pings.append((t, snr, station))
        self._pings = [p for p in self._pings if time.time() - p[0] < 3600]
        z = self.ping_liste.rowCount()
        self.ping_liste.insertRow(z)
        for j, w in enumerate((time.strftime("%H:%M:%S", time.gmtime(t)), f"{snr:+d}", station, text)):
            self.ping_liste.setItem(z, j, QTableWidgetItem(w))
        while self.ping_liste.rowCount() > 500:
            self.ping_liste.removeRow(0)
        self.ping_liste.scrollToBottom()
        jetzt = time.time()
        x = np.array([(p[0] - jetzt) / 60 for p in self._pings])
        y = np.array([p[1] for p in self._pings], float)
        self.ping_punkte.setData(x, y, brush=[pg.mkBrush("#5fd38d" if s >= 0 else "#6ee7ff") for s in y])
        letzte15 = sum(1 for p in self._pings if jetzt - p[0] < 900)
        self.ping_info.setText(f"{len(self._pings)} Dekodierungen in der letzten Stunde, {letzte15} in 15 min")
