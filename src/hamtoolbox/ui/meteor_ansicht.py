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
from hamtoolbox.ui import hinterlegen
from hamtoolbox.ui.himmel_ansicht import Himmelsansicht, Kompass
from hamtoolbox.ui.umbruch import UmbruchZeile, ZweiSpalten, gruppe

ES_MIN_KM, ES_MAX_KM = esmodell.EIN_SPRUNG_MIN_KM, round(esmodell.EIN_SPRUNG_MAX_KM, -1)
MONATE = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SPRUNG_FARBE = {"short": "#ffc94a", "1 hop": "#5fd38d", "2 hops": "#6ee7ff", "multi-hop": "#d58cff"}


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
        self.quelle = QLabel("")
        self.quelle.setStyleSheet("color: gray")
        kopf = UmbruchZeile(rechts=self.quelle)
        self.zeit = QLabel("")
        kopf.addWidget(self.zeit)
        knoepfe = []
        for text, s in (("−1 d", -86400), ("−1 h", -3600), ("Now", 0), ("+1 h", 3600), ("+1 d", 86400)):
            b = QPushButton(text)
            b.setMaximumWidth(60)
            b.clicked.connect(lambda _=False, s=s: self._verschieben(s))
            knoepfe.append(b)
        kopf.addWidget(gruppe(*knoepfe))
        self.art = QComboBox()
        self.art.addItems(["Meteor-Scatter", "Sporadic-E"])
        if es:
            self.art.setCurrentIndex(1)
        self.art.setToolTip("Meteor scatter: sector 500–2200 km; Sporadic-E: single hop 900–2300 km")
        self.art.currentIndexChanged.connect(self._erneuern)
        ausbreitung = gruppe(QLabel("Propagation"), self.art)
        kopf.addWidget(ausbreitung)
        ausbreitung.setVisible(not es)
        kopf.rechts_anfuegen()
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
        self.ping_plot.setLabel("bottom", "Minutes before now")
        self.ping_plot.setLabel("left", "SNR [dB]")
        self.ping_plot.showGrid(x=True, y=True, alpha=0.2)
        self.ping_punkte = pg.ScatterPlotItem(size=9, pen=None)
        self.ping_plot.addItem(self.ping_punkte)
        v.addWidget(self.ping_plot, 2)
        self.ping_info = QLabel("No decodes yet")
        v.addWidget(self.ping_info)
        self.ping_liste = QTableWidget(0, 4)
        self.ping_liste.setHorizontalHeaderLabels(["UTC", "dB", "Station", "Message"])
        self.ping_liste.verticalHeader().hide()
        self.ping_liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.ping_liste.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.ping_liste, 1)
        self.unter.addTab(w, "Operation")

    def _himmel(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        ziehen = QLabel("Drag to rotate the view")
        schalter = UmbruchZeile(rechts=ziehen)
        self.himmel = Himmelsansicht()
        for schl, text in (("ring", "Trail ring"), ("sternbilder", "Constellations"), ("raster", "Degree grid"),
                           ("keule", "Antenna beam")):
            cb = QCheckBox(text)
            cb.setChecked(True)
            cb.toggled.connect(lambda an, s=schl: (self.himmel.ueberlagerungen.__setitem__(s, an),
                                                   self.himmel.update()))
            schalter.addWidget(cb)
        schalter.rechts_anfuegen()
        v.addLayout(schalter)
        v.addWidget(self.himmel, 1)
        self.himmel_info = QLabel("")
        self.himmel_info.setWordWrap(True)
        v.addWidget(self.himmel_info)
        self.unter.addTab(w, "Sky")

    def _stroeme(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        self.strom_liste = QTableWidget(0, 7)
        self.strom_liste.setHorizontalHeaderLabels(["Shower", "Name", "ZHR now", "Maximum", "Radiant Az",
                                                    "Elevation", "Effective"])
        self.strom_liste.verticalHeader().hide()
        self.strom_liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        kopf = self.strom_liste.horizontalHeader()
        kopf.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        kopf.setMinimumSectionSize(kopf.fontMetrics().horizontalAdvance("Name") + 24)   # schmal: Liste rollt quer
        v.addWidget(self.strom_liste, 1)
        self.vorschau = pg.PlotWidget(background="#101418")
        self.vorschau.setLabel("bottom", "Hours from now")
        self.vorschau.setLabel("left", "Rate (effective)")
        self.vorschau.showGrid(x=True, y=True, alpha=0.2)
        self.vorschau.addLegend()
        self.kurve_ges = self.vorschau.plot(pen=pg.mkPen("#6ee7ff", width=2), name="total")
        self.kurve_spor = self.vorschau.plot(pen=pg.mkPen("#ffc94a", width=1), name="sporadic")
        v.addWidget(self.vorschau, 1)
        self.unter.addTab(w, "Showers")

    def _antenne(self) -> None:
        self.kompass = Kompass()
        self.kompass.richtung_gewaehlt.connect(self.setze_antenne)
        seite = QWidget()
        rechts = QVBoxLayout(seite)
        rechts.setContentsMargins(0, 0, 0, 0)
        f = QFormLayout()
        self.elemente = QSpinBox()
        self.elemente.setRange(3, 25)
        self.elemente.setValue(5)
        self.elemente.setSuffix(" El.")
        self.elemente.valueChanged.connect(self._yagi)
        f.addRow("Yagi", self.elemente)
        self.yagi_info = QLabel("")
        self.yagi_info.setWordWrap(True)
        f.addRow("", self.yagi_info)
        self.richtung = QDoubleSpinBox()
        self.richtung.setRange(0, 359.9)
        self.richtung.setWrapping(True)
        self.richtung.setSuffix(" °")
        self.richtung.setValue(180)
        self.richtung.valueChanged.connect(self.setze_antenne)
        f.addRow("Direction", self.richtung)
        empf = QPushButton("Use recommendation")
        empf.clicked.connect(lambda: (self.es or self.lage) and self.setze_antenne(self._empfehlung()))
        f.addRow("", empf)
        rechts.addLayout(f)
        self.reichweite = QLabel("")
        self.reichweite.setWordWrap(True)
        rechts.addWidget(QLabel("Reachable in the sector (DXCC, from km):"))
        rechts.addWidget(self.reichweite, 1)
        rg = QGroupBox("Rotator")
        self.rotor_gruppe = rg
        rf = QFormLayout(rg)
        self.rotor_an = QCheckBox("Point the rotator in the antenna direction")
        self.rotor_an.toggled.connect(self._rotor_umschalten)
        rf.addRow("", self.rotor_an)
        self.rotor_info = QLabel("off")
        self.rotor_info.setWordWrap(True)
        rf.addRow("", self.rotor_info)
        rechts.addWidget(rg)
        self.unter.addTab(ZweiSpalten(self.kompass, seite), "Antenna")
        self._yagi(self.elemente.value())

    def _sked(self) -> None:
        w = QWidget()
        f = QFormLayout(w)
        self.gegen_ruf = QLineEdit()
        self.gegen_ruf.setPlaceholderText("Callsign")
        f.addRow("DX station", self.gegen_ruf)
        self.gegen_loc = QLineEdit()
        self.gegen_loc.setPlaceholderText("Locator, e.g. IO91wm")
        self.gegen_loc.textChanged.connect(self._sked_rechnen)
        f.addRow("Locator", self.gegen_loc)
        self.sked_info = QLabel("")
        self.sked_info.setWordWrap(True)
        self.sked_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f.addRow("", self.sked_info)
        knoepfe = UmbruchZeile()
        ant = QPushButton("Antenna to DX station")
        ant.clicked.connect(self._sked_antenne)
        knoepfe.addWidget(ant)
        erste = QPushButton("I transmit in the 1st period")
        erste.clicked.connect(lambda: self.periode_gewaehlt.emit(True))
        knoepfe.addWidget(erste)
        zweite = QPushButton("I transmit in the 2nd period")
        zweite.clicked.connect(lambda: self.periode_gewaehlt.emit(False))
        knoepfe.addWidget(zweite)
        f.addRow("", knoepfe)
        hinweis = QLabel("Sporadic-E: one hop reaches about 900–2350 km; the DX station transmits in the other "
                         "period than I do." if self.es else
                         "Usual: the more westerly station transmits in the 1st period (agreed in the sked). "
                         "MSK144 15 s (MSK144) or 30 s (MSK144-30) T/R via the mode of the band.")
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
        self.es_plot.setLabel("bottom", "Minutes before now")
        self.es_plot.setLabel("left", "Distance [km]")
        self.es_plot.showGrid(x=True, y=True, alpha=0.2)
        self.es_plot.setXRange(-60, 0)
        self.es_plot.setYRange(0, 5000)
        for km, text in ((ES_MIN_KM, "900 km"), (ES_MAX_KM, "1 hop"), (2 * ES_MAX_KM, "2 hops")):
            linie = pg.InfiniteLine(km, angle=0, pen=pg.mkPen("#4a5a6a", style=Qt.PenStyle.DashLine),
                                    label=text, labelOpts={"position": 0.01, "color": "#8aa0b4",
                                                          "anchors": [(0, 1), (0, 1)]})
            self.es_plot.addItem(linie)
        self.es_punkte = pg.ScatterPlotItem(size=9, pen=None)
        self.es_plot.addItem(self.es_punkte)
        oben.addWidget(self.es_plot, 3)
        self.es_baender = QTableWidget(len(esmodell.BAENDER), 3)
        self.es_baender.setHorizontalHeaderLabels(["Band", "foEs needed", "now"])
        self.es_baender.verticalHeader().hide()
        self.es_baender.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.es_baender.setToolTip("foEs at which the band opens over a full hop (≈ 2350 km); shorter "
                                   "distances need more")
        for i, (name, f) in enumerate(esmodell.BAENDER.items()):
            self.es_baender.setItem(i, 0, QTableWidgetItem(name))
            self.es_baender.setItem(i, 1, QTableWidgetItem(f"{esmodell.foes_fuer(f):.1f} MHz"))
            self.es_baender.setItem(i, 2, QTableWidgetItem("–"))
        kopf = self.es_baender.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.es_baender.setMinimumWidth(sum(max(kopf.sectionSizeHint(i), self.es_baender.sizeHintForColumn(i))
                                            for i in range(3)) + 16)
        oben.addWidget(self.es_baender, 1)
        v.addLayout(oben, 2)
        self.es_liste = QTableWidget(0, 8)
        self.es_liste.setHorizontalHeaderLabels(["UTC", "dB", "Station", "Locator", "km", "Direction", "Hops",
                                                 "foEs ≥ / center"])
        self.es_liste.verticalHeader().hide()
        self.es_liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.es_liste.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.es_liste, 1)
        hinweis = QLabel("Decodes with a locator are evaluated. The lower foEs limit follows from frequency and "
                         "distance (secant law, E layer 110 km); the outlook is a rough climatology, "
                         "not a forecast.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        v.addWidget(hinweis)
        self.unter.addTab(w, "Operation")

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
                 (f"{b.foes:.1f} MHz · " if b.foes else "") + f"center {mitte}")
        for j, wert in enumerate(werte):
            self.es_liste.setItem(z, j, QTableWidgetItem(wert))
        while self.es_liste.rowCount() > 500:
            self.es_liste.removeRow(0)
        self.es_liste.scrollToBottom()
        self._es_erneuern()

    def _es_erneuern(self) -> None:
        t = self.jetzt()
        self.zeit.setText(time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(t))
                          + ("  (live)" if self.versatz_s == 0 else f"  (shifted {self.versatz_s / 3600:+.0f} h)"))
        jetzt = time.time()
        self._berichte = [b for b in self._berichte if jetzt - b.t < 3600]
        self.oeffnung = o = esmodell.auswerten(self._berichte, jetzt)
        x = np.array([(b.t - jetzt) / 60 for b in self._berichte])
        y = np.array([b.km for b in self._berichte], float)
        self.es_punkte.setData(x, y, brush=[pg.mkBrush(SPRUNG_FARBE[esmodell.sprungart(b.km)])
                                            for b in self._berichte])
        aussicht = esmodell.aussicht(t, self.lat, self.lon)
        if o.anzahl:
            text = (f"<b>Opening</b>: {o.anzahl} stations in 15 min, {o.bereich[0]:.0f}–{o.bereich[1]:.0f} km, "
                    f"direction {o.richtung:.0f}° · foEs ≥ {o.foes:.1f} MHz → highest frequency for one hop "
                    f"≈ {o.muf:.0f} MHz · should work: {', '.join(o.offen) or '–'}")
        else:
            text = "No Sporadic-E opening detected (no station with locator beyond 900 km in 15 min)."
        self.es_info.setText(text + f"<br>Outlook: {aussicht}")
        for i, (name, f) in enumerate(esmodell.BAENDER.items()):
            offen = name in o.offen
            item = QTableWidgetItem("open" if offen else "–")
            if offen:
                hinterlegen(item, "#1f5f2a")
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
        stand = time.strftime("%Y-%m-%d", time.localtime(daten.stand)) if daten.stand else ""
        self.quelle.setText({"netz": f"Data: meteor-scatter.j-lab.io ({stand})",
                             "zwischenspeicher": f"Data: cache ({stand})",
                             "eingebaut": "Data: built-in (without countries and constellations)"}[daten.herkunft])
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
        self.zeit.setText(time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(t))
                          + ("  (live)" if self.versatz_s == 0 else f"  (shifted {self.versatz_s / 3600:+.0f} h)"))
        self.himmel.lage = lg
        self.himmel.update()
        self.kompass.lage = lg
        self.kompass.update()
        top = ", ".join(f"{s.strom.code} {s.zhr:.0f}" for s in lg.stroeme[:3]) or "sporadic only"
        self.himmel_info.setText(f"Rate (effective) {lg.gesamt:.0f} · sporadic {lg.sporadisch:.1f} · {top} · "
                                 f"Apex Az {lg.apex_az:.0f}° El {lg.apex_alt:.0f}° · Sun {lg.sonne_alt:+.0f}° · "
                                 f"Recommendation {lg.beste_az:.0f}°/{astro.wrap360(lg.beste_az + 180):.0f}°")
        self._stromtabelle()
        self._reichweite()

    def _stromtabelle(self) -> None:
        lg = self.lage
        if not lg:
            return
        self.strom_liste.setRowCount(len(lg.stroeme))
        for i, s in enumerate(lg.stroeme):
            maximum = f"{MONATE[s.strom.peak[0] - 1]} {s.strom.peak[1]:.1f}"
            werte = (s.strom.code, s.strom.name + (" (daytime shower)" if s.strom.tag and "Tag" not in s.strom.name else ""),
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
        self.yagi_info.setText(f"Beam −3 dB {hpbw:.0f}° · gain ≈ {dbd:.1f} dBd")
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
        if self.rotor is not None and self.rotor_an.isChecked():
            try:
                self.rotor.setze(az)
                self.rotor_info.setText(f"Rotator → {az:.0f}°")
            except OSError as exc:
                self.rotor_info.setText(str(exc))

    def setze_rotor(self, rotor) -> None:
        """Gemeinsame Rotorverbindung (RotorDienst) oder None: ohne Rotor bleibt der Rotorkasten ausgeblendet."""
        self.rotor = rotor
        self.rotor_gruppe.setVisible(rotor is not None)
        self.rotor_info.setText("")

    def _rotor_umschalten(self, an: bool) -> None:
        if an and self.rotor is not None:
            self.setze_antenne(self.kompass.antenne)
        else:
            self.rotor_info.setText("")

    def _reichweite(self) -> None:
        if not self.daten or not self.daten.welt:
            self.reichweite.setText("Country data missing (no network on first load)")
            return
        es = self.art.currentIndex() == 1
        lo, hi = (ES_MIN_KM, ES_MAX_KM) if es else (meteor.SCATTER_MIN_KM, meteor.SCATTER_MAX_KM)
        laender = meteor.erreichbar(self.lat, self.lon, self.kompass.antenne, self.kompass.hpbw, self.daten.welt,
                                    lo, hi)
        self.reichweite.setText(f"Sector {self.kompass.antenne:.0f}° ± {self.kompass.hpbw / 2:.0f}°, "
                                f"{lo:.0f}–{hi:.0f} km: " + (", ".join(f"{x.praefix} ({x.ab_km:.0f})"
                                                                     for x in laender[:24]) or "no land area"))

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
            self.sked_info.setText("Locator invalid")
            return
        dk, hin = astro.entfernung_richtung(self.lat, self.lon, lat2, lon2)
        _, rueck = astro.entfernung_richtung(lat2, lon2, self.lat, self.lon)
        mlat, mlon = astro.mittelpunkt(self.lat, self.lon, lat2, lon2)
        es = self.art.currentIndex() == 1
        lo, hi = (ES_MIN_KM, ES_MAX_KM) if es else (meteor.SCATTER_MIN_KM, meteor.SCATTER_MAX_KM)
        bewertung = ("in the favorable range" if lo <= dk <= hi else
                     "too close – rather troposphere" if dk < lo else "too far for one hop")
        from hamtoolbox.modi.packet.aprs import locator_aus
        self.sked_info.setText(f"Distance {dk:.0f} km ({bewertung}) · bearing {hin:.0f}°, back {rueck:.0f}° · "
                               f"Midpoint {locator_aus(mlat, mlon)}")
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
        self.ping_info.setText(f"{len(self._pings)} decodes in the last hour, {letzte15} in 15 min")
