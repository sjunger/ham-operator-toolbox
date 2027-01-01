"""Reiter „EME“ (Q65, JT65, JT4 ab 6 m) mit Unterreitern nach dem EME Explorer (eme-explorer.j-lab.io):

- Betrieb: Mondwerte live (Stand, Entfernung, Laufzeit, Doppler, Spreizung, Schwund), Urteil und empfohlene
  Betriebsart, Doppler-Nachführung (aus / eigenes Echo / Gegenstation), Dekodierungen.
- Himmel: Rundblick auf den Mond zentriert – Mondbahn ±6 h, Sonne, Milchstraße (Himmelsrauschen), Antennenkeule.
- Bilanz: Station (Yagi-Gruppe oder Spiegel, Leistung, Kabel, LNA, Polarisation, Wolken) und Gegenstation,
  vollständige Funkbilanz.
- Fenster: Mondhöhe ±12 h mit Marge als Farbe, Gegenstation, bestes Fenster, DXCC-Gebiete mit Mond über dem
  Horizont.
- Antenne/Sked: Azimut und Elevation, Rotor über rotctld mit Mondnachführung, Gegenstation per Locator, Periode.
- Echo: eigenes Echo messen (Ton senden, nach der Laufzeit empfangen, Spektren mitteln) – Pegel, Ablage, Breite.
"""

from __future__ import annotations

import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame,
                               QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit, QPushButton,
                               QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from hamtoolbox.himmel import astro, eme
from hamtoolbox.ui.kopfleiste import LeistungsMarke

DOPPLER = [("aus", "Off (display only)"), ("echo", "Own echo"), ("dx", "DX station (full Doppler)")]


class WertTabelle(QWidget):
    """Bezeichnungen mit Werten, zwei Paare nebeneinander; reicht die Breite nicht, alle untereinander."""

    def __init__(self, eintraege: list[str]):
        super().__init__()
        self.werte: dict[str, QLabel] = {}
        self._paare: list[tuple[QLabel, QLabel]] = []
        self._spalten = 0
        self.g = QGridLayout(self)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        for name in eintraege:
            titel = QLabel(name)
            titel.setStyleSheet("color: gray")
            w = QLabel("–")
            w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._paare.append((titel, w))
            self.werte[name] = w
        self._ordnen(2)

    def _breite(self, spalten: int) -> int:
        """Nötige Breite bei `spalten` Paaren nebeneinander."""
        b = 0
        for s in range(spalten):
            b += max(t.sizeHint().width() for t, _ in self._paare[s::spalten])
            b += max(w.sizeHint().width() for _, w in self._paare[s::spalten])
        return b + (2 * spalten - 1) * max(0, self.g.horizontalSpacing())

    def _ordnen(self, spalten: int) -> None:
        if spalten == self._spalten:
            return
        self._spalten = spalten
        for i, (t, w) in enumerate(self._paare):
            z, s = divmod(i, spalten)
            self.g.addWidget(t, z, 2 * s)
            self.g.addWidget(w, z, 2 * s + 1)
        self.g.setColumnStretch(1, 1)
        self.g.setColumnStretch(3, 1 if spalten == 2 else 0)
        self.updateGeometry()

    def _pruefen(self) -> None:
        self._ordnen(2 if self.width() >= self._breite(2) else 1)

    def event(self, ev) -> bool:
        if ev.type() == QEvent.Type.LayoutRequest:             # ein Wert ist länger oder kürzer geworden
            self._pruefen()
            self.updateGeometry()
        return super().event(ev)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._pruefen()

    def minimumSizeHint(self) -> QSize:
        return QSize(self._breite(1), self.g.minimumSize().height())

    def sizeHint(self) -> QSize:
        return QSize(self._breite(2), self.g.sizeHint().height())


class ZweiSpalten(QScrollArea):
    """Zwei Gruppen nebeneinander; bei schmalem Fenster untereinander, dann rollt die Seite."""

    def __init__(self, links: QWidget, rechts: QWidget):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._teile = (links, rechts)
        innen = QWidget()
        self._lay = QBoxLayout(QBoxLayout.Direction.LeftToRight, innen)
        self._lay.addWidget(links, 1)
        self._lay.addWidget(rechts, 1)
        self.setWidget(innen)

    def _rand(self) -> int:
        m = self._lay.contentsMargins()
        return m.left() + m.right()

    def _pruefen(self) -> None:
        breiteste = max(t.minimumSizeHint().width() for t in self._teile)
        neben = self.viewport().width() >= 2 * breiteste + max(0, self._lay.spacing()) + self._rand()
        richtung = QBoxLayout.Direction.LeftToRight if neben else QBoxLayout.Direction.TopToBottom
        if richtung != self._lay.direction():
            self._lay.setDirection(richtung)

    def event(self, ev) -> bool:
        if ev.type() == QEvent.Type.LayoutRequest:
            self._pruefen()
            self.updateGeometry()
        return super().event(ev)

    def resizeEvent(self, ev) -> None:
        self._pruefen()
        super().resizeEvent(ev)

    def minimumSizeHint(self) -> QSize:
        return QSize(max(t.minimumSizeHint().width() for t in self._teile) + self._rand()
                     + self.verticalScrollBar().sizeHint().width(), 200)


class EmeAnsicht(QWidget):
    periode_gewaehlt = Signal(bool)
    doppler_geaendert = Signal()
    station_geaendert = Signal()
    echo_start = Signal(float, bool)          # Tonhöhe, Prüfbetrieb über Kabel
    echo_stopp = Signal()
    echo_sig = Signal(str, object)            # aus dem Echo-Faden

    def __init__(self, parent=None):
        super().__init__(parent)
        self.st = eme.EmeStation()
        self.lat, self.lon, self.locator = 51.0, 7.0, ""
        self.welt: list = []
        self.z: eme.Zustand | None = None
        self.rotor = None
        self._letzte_rotor = 0.0
        self._laden = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        kopf = QHBoxLayout()
        self.titel = QLabel("")
        self.titel.setStyleSheet("font-weight: bold")
        self.titel.setWordWrap(True)
        kopf.addWidget(self.titel, 1)
        quelle = QLabel("Model: eme-explorer.j-lab.io")
        quelle.setStyleSheet("color: gray")
        kopf.addWidget(quelle)
        lay.addLayout(kopf)
        self.unter = QTabWidget()
        lay.addWidget(self.unter, 1)
        self._betrieb()
        self._himmel()
        self._bilanz()
        self._fenster()
        self._antenne()
        self._echo()
        self.echo_sig.connect(self._echo_ereignis)
        self._takt = QTimer(self)
        self._takt.timeout.connect(lambda: self.isVisible() and self.erneuern())   # nur sichtbar rechnen
        self._takt.start(2000)
        self._fenster_stand = 0.0

    # --- Betrieb -------------------------------------------------------------------------------
    def _betrieb(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        self.urteil = QLabel("")
        self.urteil.setStyleSheet("font-size: 18px; font-weight: bold")
        v.addWidget(self.urteil)
        self.urteil_text = QLabel("")
        self.urteil_text.setWordWrap(True)
        v.addWidget(self.urteil_text)
        tab = WertTabelle([
            "Moon azimuth / elevation", "Distance", "Phase", "Path delay", "Doppler (own echo)",
            "Doppler to DX station", "Libration / spread", "Fading period", "Sky (Tsky)", "Degradation",
            "Mode", "Margin / success per period"])
        v.addWidget(tab)
        self.w_betrieb = tab.werte
        d = QHBoxLayout()
        d.addWidget(QLabel("Doppler tracking"))
        self.doppler = QComboBox()
        for k, t in DOPPLER:
            self.doppler.addItem(t, k)
        self.doppler.setToolTip("Own echo: RX shifted by the echo Doppler, TX nominal. DX station: TX "
                                "pre-corrected and RX tracked, so both sides are on the nominal frequency "
                                "(locator under Antenna/Sked).")
        self.doppler.currentIndexChanged.connect(self._doppler_gewaehlt)
        d.addWidget(self.doppler)
        self.doppler_info = QLabel("")
        d.addWidget(self.doppler_info, 1)
        v.addLayout(d)
        self.liste = QTableWidget(0, 5)
        self.liste.setHorizontalHeaderLabels(["UTC", "dB", "DT", "Station", "Message"])
        self.liste.verticalHeader().hide()
        self.liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.liste.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        for i, muster in enumerate(("00:00:00", "-00.0", "-00.0", "WW0WWW/PP")):      # der Rest gehört der Nachricht
            self.liste.setColumnWidth(i, self.liste.fontMetrics().horizontalAdvance(muster) + 16)
        v.addWidget(self.liste, 1)
        self.unter.addTab(w, "Operation")

    # --- Himmel --------------------------------------------------------------------------------
    def _himmel(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        self.himmel = pg.PlotWidget(background="#0b1622")
        self.himmel.setLabel("bottom", "Azimuth [°]")
        self.himmel.setLabel("left", "Elevation [°]")
        self.himmel.showGrid(x=True, y=True, alpha=0.15)
        self.himmel.setYRange(-20, 90)
        self.himmel.setMouseEnabled(x=False, y=False)
        self.h_boden = pg.LinearRegionItem((-20, 0), orientation="horizontal", movable=False,
                                           brush=pg.mkBrush(40, 60, 30, 120), pen=pg.mkPen(None))
        self.himmel.addItem(self.h_boden)
        self.h_horizont = pg.InfiniteLine(angle=0, pen=pg.mkPen("#6a8a5a", style=Qt.PenStyle.DashLine))
        self.himmel.addItem(self.h_horizont)
        self.h_galaxis = pg.PlotDataItem(pen=pg.mkPen((200, 170, 255, 120), width=8), connect="finite")
        self.himmel.addItem(self.h_galaxis)
        self.h_zentrum = pg.ScatterPlotItem(size=12, symbol="star", brush=pg.mkBrush("#c9a7ff"), pen=None)
        self.himmel.addItem(self.h_zentrum)
        self.h_bahn = pg.PlotDataItem(pen=pg.mkPen("#e8e8e8", width=1, style=Qt.PenStyle.DotLine), connect="finite")
        self.himmel.addItem(self.h_bahn)
        self.h_keule = pg.PlotDataItem(pen=pg.mkPen("#f2a54a", width=2))
        self.himmel.addItem(self.h_keule)
        self.h_sonne = pg.ScatterPlotItem(size=16, brush=pg.mkBrush("#ffd24a"), pen=None)
        self.himmel.addItem(self.h_sonne)
        self.h_mond = pg.ScatterPlotItem(size=18, brush=pg.mkBrush("#f0f0f0"), pen=pg.mkPen("#999"))
        self.himmel.addItem(self.h_mond)
        v.addWidget(self.himmel, 1)
        self.himmel_info = QLabel("")
        self.himmel_info.setWordWrap(True)
        v.addWidget(self.himmel_info)
        hinweis = QLabel("Moon in the center; dotted the moon path ±6 h, violet the Milky Way (the sky is "
                         "warm there, star = galactic center), orange the antenna beam (−3 dB).")
        hinweis.setStyleSheet("color: gray")
        hinweis.setWordWrap(True)
        v.addWidget(hinweis)
        self.unter.addTab(w, "Sky")

    # --- Bilanz --------------------------------------------------------------------------------
    def _bilanz(self) -> None:
        links = QGroupBox("Station")
        f = QFormLayout(links)
        self.b_band = QLabel("")
        f.addRow("Band", self.b_band)
        self.b_modus = QComboBox()
        self.b_modus.addItem("Auto (recommended)", "auto")
        for mid in ("15A", "30A", "30C", "60A", "60B", "60C", "60D", "60E", "120C", "120E", "300A"):
            self.b_modus.addItem("Q65-" + mid, mid)
        for mid in ("JT65A", "JT65B", "JT65C", "JT4A", "JT4B", "JT4C", "JT4D", "JT4E", "JT4F", "JT4G", "CW"):
            self.b_modus.addItem(mid if mid != "CW" else "CW (by ear)", mid)
        f.addRow("Mode", self.b_modus)
        self.b_ant = QComboBox()
        self.b_ant.addItem("Yagi", "yagi")
        self.b_ant.addItem("Dish", "dish")
        f.addRow("Antenna", self.b_ant)
        self.b_el = QSpinBox()
        self.b_el.setRange(3, 40)
        self.b_el.setSuffix(" elements")
        self.b_stapel = QComboBox()
        for n in (1, 2, 4, 8, 16):
            self.b_stapel.addItem(f"{n} ×" + (" single" if n == 1 else " stacked"), n)
        yz = QHBoxLayout()
        yz.addWidget(self.b_el)
        yz.addWidget(self.b_stapel)
        f.addRow("Yagi", yz)
        self.b_d = QDoubleSpinBox()
        self.b_d.setRange(0.5, 20)
        self.b_d.setSingleStep(0.1)
        self.b_d.setSuffix(" m")
        self.b_typ = QComboBox()
        for k, t in (("pf", "Prime focus (η 0.55)"), ("off", "Offset (η 0.65)"), ("cas", "Cassegrain (η 0.62)"),
                     ("mesh", "Grid/mesh (η 0.45)")):
            self.b_typ.addItem(t, k)
        sz = QHBoxLayout()
        sz.addWidget(self.b_d)
        sz.addWidget(self.b_typ)
        f.addRow("Dish", sz)
        self.b_p = QDoubleSpinBox()
        self.b_p.setRange(1, 5000)
        self.b_p.setSuffix(" W")
        f.addRow("TX power", self.b_p)
        self.leistung = LeistungsMarke()                       # eigene Zeile: neben dem Feld wäre der Text abgeschnitten
        f.addRow(self.leistung)
        f.setAlignment(self.leistung, Qt.AlignmentFlag.AlignRight)
        self.b_gegen = QComboBox()
        for k, t in eme.GEGEN.items():
            self.b_gegen.addItem(t, k)
        f.addRow("DX station", self.b_gegen)
        self.b_ktx, self.b_krx, self.b_nf, self.b_pol = (QDoubleSpinBox() for _ in range(4))
        for sp, bis in ((self.b_ktx, 6), (self.b_krx, 3), (self.b_nf, 3), (self.b_pol, 10)):
            sp.setRange(0, bis)
            sp.setSingleStep(0.05)
            sp.setSuffix(" dB")
        verl = QHBoxLayout()
        for text, sp in (("TX", self.b_ktx), ("before LNA", self.b_krx)):
            verl.addWidget(QLabel(text))
            verl.addWidget(sp)
        f.addRow("Cable loss", verl)
        f.addRow("LNA noise figure", self.b_nf)
        f.addRow("Polarization", self.b_pol)
        self.b_wolken = QCheckBox("overcast (0.4 kg/m²)")
        f.addRow("Weather", self.b_wolken)
        self.b_horizont = QDoubleSpinBox()
        self.b_horizont.setRange(0, 30)
        self.b_horizont.setSuffix(" °")
        self.b_horizont.setToolTip("Own horizon (trees, buildings): below it the moon counts as not workable")
        f.addRow("Horizon", self.b_horizont)
        rechts = QGroupBox("EME budget")
        rv = QVBoxLayout(rechts)
        tab = WertTabelle([
            "Free space one way", "EME path loss", "Airmass", "Atmosphere (2 ×) / clouds",
            "Polarization", "Sky (galactic)", "Ground + atmosphere", "Tsys here / there",
            "EIRP", "Gain own / DX", "Beamwidth (−3 dB)", "SNR here / there (2500 Hz)",
            "Threshold / margin", "Libration fading", "Success per period", "Degradation"])
        rv.addWidget(tab)
        self.w_bilanz = tab.werte
        self.b_band_hinweis = QLabel("")
        self.b_band_hinweis.setWordWrap(True)
        self.b_band_hinweis.setStyleSheet("color: gray")
        rv.addWidget(self.b_band_hinweis)
        rv.addStretch(1)
        for sp in (self.b_el, self.b_d, self.b_p, self.b_ktx, self.b_krx, self.b_nf, self.b_pol, self.b_horizont):
            sp.valueChanged.connect(self._aus_formular)
        for cb in (self.b_modus, self.b_ant, self.b_stapel, self.b_typ, self.b_gegen):
            cb.currentIndexChanged.connect(self._aus_formular)
        self.b_wolken.toggled.connect(self._aus_formular)
        self.unter.addTab(ZweiSpalten(links, rechts), "Budget")

    # --- Fenster -------------------------------------------------------------------------------
    def _fenster(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        self.f_plot = pg.PlotWidget(background="#101418")
        self.f_plot.setLabel("bottom", "Hours from now")
        self.f_plot.setLabel("left", "Moon elevation [°]")
        self.f_plot.showGrid(x=True, y=True, alpha=0.2)
        self.f_plot.setXRange(-12, 12)
        self.f_plot.setYRange(-30, 90)
        self.f_plot.addLegend(offset=(10, 10))
        self.f_hier = pg.ScatterPlotItem(size=7, pen=None, name="Moon here (color = margin)")
        self.f_plot.addItem(self.f_hier)
        self.f_dort = self.f_plot.plot(pen=pg.mkPen("#6ee7ff", width=1, style=Qt.PenStyle.DashLine),
                                       name="Moon at the DX station")
        self.f_plot.addItem(pg.InfiniteLine(0, angle=90, pen=pg.mkPen("#e8e8e8")))
        self.f_horizont = pg.InfiniteLine(angle=0, pen=pg.mkPen("#6a8a5a", style=Qt.PenStyle.DashLine))
        self.f_plot.addItem(self.f_horizont)
        self.f_best = pg.InfiniteLine(angle=90, pen=pg.mkPen("#57e389", width=2))
        self.f_best.hide()
        self.f_plot.addItem(self.f_best)
        v.addWidget(self.f_plot, 2)
        zeile = QHBoxLayout()
        self.f_info = QLabel("")
        self.f_info.setWordWrap(True)
        zeile.addWidget(self.f_info, 1)
        suchen = QPushButton("Find best window (24 h)")
        suchen.clicked.connect(self._bestes_suchen)
        zeile.addWidget(suchen)
        v.addLayout(zeile)
        self.f_reich = QLabel("")
        self.f_reich.setWordWrap(True)
        v.addWidget(self.f_reich, 1)
        hinweis = QLabel("Colors: green ≥ 6 dB reserve, light green ≥ 2 dB, orange ≥ 0 dB, red below. With the DX station's locator "
                         "(Antenna/Sked) only times with the moon above the horizon at both stations count.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        v.addWidget(hinweis)
        self.unter.addTab(w, "Window")

    # --- Antenne / Sked ------------------------------------------------------------------------
    def _antenne(self) -> None:
        ant = QGroupBox("Antenna and rotator")
        f = QFormLayout(ant)
        self.a_richtung = QLabel("–")
        self.a_richtung.setStyleSheet("font-size: 22px; font-weight: bold")
        f.addRow("Moon", self.a_richtung)
        self._ant_form = f
        self.r_folgen = QCheckBox("Track the moon, every")
        self.r_takt = QSpinBox()
        self.r_takt.setRange(5, 600)
        self.r_takt.setSuffix(" s")
        fz = QHBoxLayout()
        fz.addWidget(self.r_folgen)
        fz.addWidget(self.r_takt)
        fz.addStretch(1)
        f.addRow("", fz)
        self.r_jetzt = QPushButton("Turn to the moon now")
        self.r_jetzt.clicked.connect(lambda: self._rotor_auf_mond(erzwingen=True))
        f.addRow("", self.r_jetzt)
        self.r_info = QLabel("off")
        self.r_info.setWordWrap(True)
        f.addRow("Rotator", self.r_info)
        self._rotor_zeilen = (fz, self.r_jetzt, self.r_info)
        self.setze_rotor(None)
        sked = QGroupBox("Sked")
        s = QFormLayout(sked)
        self.g_ruf = QLineEdit()
        self.g_ruf.setPlaceholderText("Callsign")
        s.addRow("DX station", self.g_ruf)
        self.g_loc = QLineEdit()
        self.g_loc.setPlaceholderText("Locator, e.g. FN20")
        s.addRow("Locator", self.g_loc)
        self.g_info = QLabel("")
        self.g_info.setWordWrap(True)
        self.g_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        s.addRow("", self.g_info)
        knoepfe = QHBoxLayout()
        erste = QPushButton("I transmit in the 1st period")
        erste.clicked.connect(lambda: self.periode_gewaehlt.emit(True))
        zweite = QPushButton("I transmit in the 2nd period")
        zweite.clicked.connect(lambda: self.periode_gewaehlt.emit(False))
        knoepfe.addWidget(erste)
        knoepfe.addWidget(zweite)
        knoepfe.addStretch(1)
        s.addRow("", knoepfe)
        hinweis = QLabel("EME custom: the more westerly station transmits first (1st period); agree on frequency, "
                         "mode and Doppler method beforehand.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        s.addRow("", hinweis)
        for wdg in (self.g_ruf, self.g_loc):
            wdg.editingFinished.connect(self._aus_formular)
        self.g_loc.textChanged.connect(lambda _t: self._aus_formular())
        self.r_takt.valueChanged.connect(self._aus_formular)
        self.unter.addTab(ZweiSpalten(ant, sked), "Antenna/Sked")

    # --- Echo ----------------------------------------------------------------------------------
    def _echo(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        zeile = QHBoxLayout()
        self.e_start = QPushButton("Start echo test")
        self.e_start.setCheckable(True)
        self.e_start.toggled.connect(lambda an: self.echo_start.emit(float(self.e_ton.value()),
                                                                     self.e_kabel.isChecked()) if an
                                     else self.echo_stopp.emit())
        zeile.addWidget(self.e_start)
        zeile.addWidget(QLabel("Tone"))
        self.e_ton = QSpinBox()
        self.e_ton.setRange(500, 2500)
        self.e_ton.setValue(1500)
        self.e_ton.setSuffix(" Hz")
        zeile.addWidget(self.e_ton)
        self.e_kabel = QCheckBox("Test via cable (delay 0, separate transmit and receive devices)")
        zeile.addStretch(1)
        v.addLayout(zeile)
        v.addWidget(self.e_kabel)                              # eigene Zeile: der Text ist lang
        self.e_zustand = QLabel("Transmits a tone, switches to receive and records the echo after the delay; "
                                "the spectra are averaged. TX enable and receiving required.")
        self.e_zustand.setWordWrap(True)
        v.addWidget(self.e_zustand)
        tab = WertTabelle(["Cycles", "Echo S/N (2500 Hz) single / averaged", "Offset (vs. tone + Doppler)",
                                        "Width measured / expected", "Peak above noise (averaged)",
                                        "Detected"])
        v.addWidget(tab)
        self.w_echo = tab.werte
        self.e_plot = pg.PlotWidget(background="#101418")
        self.e_plot.setLabel("bottom", "Offset vs. tone + echo Doppler [Hz]")
        self.e_plot.setLabel("left", "Power [dB]")
        self.e_plot.showGrid(x=True, y=True, alpha=0.2)
        self.e_plot.setXRange(-100, 100)
        self.e_kurve = self.e_plot.plot(pen=pg.mkPen("#5fd38d", width=1.5))
        self.e_einzel = self.e_plot.plot(pen=pg.mkPen((110, 231, 255, 90), width=1))
        self.e_soll = pg.LinearRegionItem((-1, 1), movable=False, brush=pg.mkBrush(255, 201, 74, 40),
                                          pen=pg.mkPen(None))
        self.e_plot.addItem(self.e_soll)
        v.addWidget(self.e_plot, 1)
        hinweis = QLabel("Green: averaged spectrum, blue: last cycle, yellow: expected width (libration). With "
                         "half duplex on one device the TX time is shorter than the delay by the switching time.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        v.addWidget(hinweis)
        self.unter.addTab(w, "Echo")

    def echo_melden(self, art: str, daten) -> None:
        """Aus dem Echo-Faden des Hauptfensters (beliebiger Faden)."""
        self.echo_sig.emit(art, daten)

    def _echo_ereignis(self, art: str, d) -> None:
        if art == "zustand":
            self.e_zustand.setText(d)
        elif art == "ende":
            self.e_zustand.setText(d)
            self.e_start.blockSignals(True)
            self.e_start.setChecked(False)
            self.e_start.blockSignals(False)
        elif art == "ergebnis":
            e, m = d["einzel"], d["mittel"]
            w = self.w_echo
            w["Cycles"].setText(str(m.zyklus))
            w["Echo S/N (2500 Hz) single / averaged"].setText(f"{e.snr_2500_db:+.1f} dB / {m.snr_2500_db:+.1f} dB")
            w["Offset (vs. tone + Doppler)"].setText(f"{m.df_hz:+.1f} Hz (last cycle {e.df_hz:+.1f} Hz)")
            w["Width measured / expected"].setText(f"{m.breite_hz:.1f} Hz / {d['erwartet_breite']:.1f} Hz")
            w["Peak above noise (averaged)"].setText(f"{m.snr_db:.1f} dB in the 0.37 Hz bin")
            w["Detected"].setText(("yes" if m.erkannt else "no") + f" (last cycle {'yes' if e.erkannt else 'no'})")
            f = d["f"]
            self.e_kurve.setData(f, 10 * np.log10(d["mittel_spektrum"] + 1e-30))
            self.e_einzel.setData(f, 10 * np.log10(d["einzel_spektrum"] + 1e-30))
            b = max(0.5, d["erwartet_breite"] / 2)
            self.e_soll.setRegion((-b, b))

    # --- Station -------------------------------------------------------------------------------
    def setze_station(self, st: eme.EmeStation) -> None:
        """Gespeicherte Station ins Formular (das Objekt wird geteilt und beim Ändern fortgeschrieben)."""
        self.st = st
        self._laden = True
        try:
            def wahl(cb, wert):
                i = cb.findData(wert)
                cb.setCurrentIndex(max(0, i))
            wahl(self.b_modus, st.modus)
            wahl(self.b_ant, st.ant_typ)
            self.b_el.setValue(st.elemente)
            wahl(self.b_stapel, st.stapel)
            self.b_d.setValue(st.spiegel_d)
            wahl(self.b_typ, st.spiegel_typ)
            self.b_p.setValue(st.leistung_w)
            wahl(self.b_gegen, st.gegen)
            self.b_ktx.setValue(st.kabel_tx)
            self.b_krx.setValue(st.kabel_rx)
            self.b_nf.setValue(st.nf)
            self.b_pol.setValue(st.pol)
            self.b_wolken.setChecked(st.wolken)
            self.b_horizont.setValue(st.horizont)
            wahl(self.doppler, st.doppler)
            self.g_ruf.setText(st.gegen_ruf)
            self.g_loc.setText(st.gegen_locator)
            self.r_takt.setValue(st.rotor_takt_s)
        finally:
            self._laden = False
        self._antennenfelder()
        self.erneuern(fenster=True)

    def _antennenfelder(self) -> None:
        yagi = self.b_ant.currentData() == "yagi"
        for wdg in (self.b_el, self.b_stapel):
            wdg.setEnabled(yagi)
        for wdg in (self.b_d, self.b_typ):
            wdg.setEnabled(not yagi)

    def _aus_formular(self, *_a) -> None:
        if self._laden:
            return
        st = self.st
        st.modus = self.b_modus.currentData()
        st.ant_typ = self.b_ant.currentData()
        st.elemente = self.b_el.value()
        st.stapel = self.b_stapel.currentData()
        st.spiegel_d = self.b_d.value()
        st.spiegel_typ = self.b_typ.currentData()
        st.leistung_w = self.b_p.value()
        st.gegen = self.b_gegen.currentData()
        st.kabel_tx, st.kabel_rx = self.b_ktx.value(), self.b_krx.value()
        st.nf, st.pol = self.b_nf.value(), self.b_pol.value()
        st.wolken = self.b_wolken.isChecked()
        st.horizont = self.b_horizont.value()
        st.gegen_ruf = self.g_ruf.text().strip().upper()
        st.gegen_locator = self.g_loc.text().strip()
        st.rotor_takt_s = self.r_takt.value()
        self._antennenfelder()
        self.station_geaendert.emit()
        self.erneuern(fenster=True)

    def _doppler_gewaehlt(self) -> None:
        if self._laden:
            return
        self.st.doppler = self.doppler.currentData()
        self.station_geaendert.emit()
        self.doppler_geaendert.emit()
        self.erneuern()

    def setze_band(self, band_name: str, modus: str) -> None:
        """Band (HAM-Operator-Toolbox-Name) und Betriebsart aus der Kopfleiste; Rauschzahl und Polarisation bandtypisch."""
        i = eme.BAND_INDEX.get(band_name)
        if i is None:
            return
        neu = i != self.st.band
        self.st.band = i
        b = eme.BANDS[i]
        if neu:
            self.st.nf, self.st.pol = b.nf, b.pol
            self._laden = True
            self.b_nf.setValue(b.nf)
            self.b_pol.setValue(b.pol)
            self._laden = False
        mid = eme.modus_id_aus_name(modus)
        if mid != "auto" and self.st.modus != mid:
            self.st.modus = mid
            self._laden = True
            self.b_modus.setCurrentIndex(max(0, self.b_modus.findData(mid)))
            self._laden = False
        self.b_band.setText(b.name)
        self.b_band_hinweis.setText(f"Usual EME frequencies: {b.dg} · {b.jt} · {b.cw}")
        self.erneuern(fenster=True)

    def setze_standort(self, lat: float, lon: float, locator: str = "") -> None:
        self.lat, self.lon, self.locator = lat, lon, locator
        self.erneuern(fenster=True)

    def setze_daten(self, daten) -> None:
        self.welt = getattr(daten, "welt", []) or []
        self.erneuern(fenster=True)

    def gegenstation(self) -> tuple[float, float] | None:
        loc = self.st.gegen_locator
        if len(loc) < 4:
            return None
        from hamtoolbox.modi.packet import aprs
        try:
            return aprs.locator_mitte(loc)
        except (ValueError, IndexError):
            return None

    # --- Doppler für das Hauptfenster -------------------------------------------------------------
    def doppler_versatz(self, f_hz: float, t: float | None = None) -> tuple[float, float]:
        """(RX-Versatz, TX-Versatz) in Hz für die gewählte Nachführung."""
        t = time.time() if t is None else t
        return eme.versatz(self.st.doppler, t, self.lat, self.lon, f_hz, self.gegenstation())

    # --- Anzeige ---------------------------------------------------------------------------------
    def erneuern(self, fenster: bool = False) -> None:
        t = time.time()
        st = self.st
        self.z = z = eme.zustand(t, self.lat, self.lon, st)
        b, lb, me, mo = eme.BANDS[st.band], z.bilanz, z.bewertung, z.mond
        dx = self.gegenstation()
        titel, text = eme.urteil(me.margin, me.dead, z.sichtbar)
        self.urteil.setText(titel)
        self.urteil.setStyleSheet(f"font-size: 18px; font-weight: bold; color: "
                                  f"{eme.marge_farbe(me.margin) if z.sichtbar else '#ff7b6b'}")
        self.urteil_text.setText(f"{text} · {b.name} · {me.info.name}")
        self.titel.setText(f"EME {b.name} · Moon {mo.az:.0f}° / {mo.alt:+.1f}° · "
                           + (f"margin {me.margin:+.1f} dB" if z.sichtbar else
                              f"below the horizon (margin would be {me.margin:+.1f} dB)"))
        phase = ("waxing" if mo.zunehmend else "waning") + f", {mo.beleuchtet:.0%} illuminated"
        dxd = eme.doppler_hz(t, self.lat, self.lon, b.f * 1e6, dx) if dx else None
        p = me.p_seq
        w = self.w_betrieb
        w["Moon azimuth / elevation"].setText(f"{mo.az:.1f}° / {mo.alt:+.1f}°")
        w["Distance"].setText(f"{mo.dist:,.0f} km".replace(",", "."))
        w["Phase"].setText(phase)
        w["Path delay"].setText(f"{z.delay:.3f} s")
        w["Doppler (own echo)"].setText(f"{z.doppler:+.0f} Hz")
        w["Doppler to DX station"].setText(f"{dxd:+.0f} Hz" if dxd is not None else "locator under Antenna/Sked")
        w["Libration / spread"].setText(f"{z.lib_deg_h:.3f} °/h · {z.spread:.1f} Hz")
        w["Fading period"].setText(f"τ ≈ {me.fade.tau:.1f} s")
        w["Sky (Tsky)"].setText(f"{lb.sky:.0f} K (l = {z.gal[0]:.0f}°, b = {z.gal[1]:+.0f}°)")
        w["Degradation"].setText(f"{lb.degr:.1f} dB")
        w["Mode"].setText(me.info.name + (" (recommended)" if st.modus == "auto" else ""))
        w["Margin / success per period"].setText(f"{me.margin:+.1f} dB" + (f" · {p:.0%}" if p is not None else ""))
        rx, tx = self.doppler_versatz(b.f * 1e6, t)
        self.doppler_info.setText("" if st.doppler == "aus" else f"RX {rx:+.0f} Hz, TX {tx:+.0f} Hz")
        # Bilanz
        wb = self.w_bilanz
        wb["Free space one way"].setText(f"{lb.fspl_one:.1f} dB")
        wb["EME path loss"].setText(f"{lb.path_db:.1f} dB")
        wb["Airmass"].setText(f"{lb.am:.2f}")
        wb["Atmosphere (2 ×) / clouds"].setText(f"{lb.atm_db:.2f} dB / {lb.cloud_db:.2f} dB")
        wb["Polarization"].setText(f"{st.pol:.1f} dB")
        wb["Sky (galactic)"].setText(f"{lb.sky:.0f} K")
        wb["Ground + atmosphere"].setText(f"{lb.t_gnd:.0f} K" + (f" + moon {lb.t_moon:.0f} K" if lb.t_moon > 1 else ""))
        wb["Tsys here / there"].setText(f"{lb.t_sys:.0f} K / {lb.t_sys_dx:.0f} K")
        wb["EIRP"].setText(f"{lb.eirp:.1f} dBW")
        wb["Gain own / DX"].setText(f"{lb.gain:.1f} / {lb.g_dx:.1f} dBi ({lb.p_dx:.0f} W)")
        wb["Beamwidth (−3 dB)"].setText(f"{lb.hpbw:.1f}°")
        wb["SNR here / there (2500 Hz)"].setText(f"{lb.snr_rx:+.1f} / {lb.snr_tx:+.1f} dB")
        wb["Threshold / margin"].setText(f"{me.thr:+.1f} dB / {me.margin:+.1f} dB")
        wb["Libration fading"].setText(f"{me.fade.db:.1f} dB (τ {me.fade.tau:.1f} s)"
                                        + (f", {me.fade.regime}" if me.fade.regime else ""))
        wb["Success per period"].setText(f"{p:.0%}" if p is not None else "–")
        wb["Degradation"].setText(f"{lb.degr:.1f} dB")
        self._himmel_zeichnen(t)
        self._sked_anzeigen(t, dx)
        self.a_richtung.setText(f"Az {mo.az:.1f}°   El {mo.alt:+.1f}°")
        if fenster or t - self._fenster_stand > 120:
            self._fenster_zeichnen(t, dx)
        self._rotor_auf_mond()

    def _himmel_zeichnen(self, t: float) -> None:
        z = self.z
        jd = z.jd
        lst = eme.wrap360(eme.gmst_deg(jd) + self.lon)
        mitte = z.mond.az

        def rel(az):
            return eme.wrap180(az - mitte)
        # Mondbahn ±6 h
        xs, ys = [], []
        for k in range(-36, 37):
            m = eme.moon_topo(jd + k * 600 / 86400, self.lat, self.lon)
            x = rel(m.az)
            if xs and abs(x - xs[-1]) > 180:
                xs.append(np.nan)
                ys.append(np.nan)
            xs.append(x)
            ys.append(m.alt)
        self.h_bahn.setData(xs, ys)
        # Milchstraße (b = 0)
        gx, gy = [], []
        for l in range(0, 362, 3):
            ra, dec = eme.gal_to_eq(l, 0)
            az, alt = astro.aeq_zu_hor(ra, dec, self.lat, lst)
            x = rel(az)
            if gx and (abs(x - gx[-1]) > 180 or np.isnan(gx[-1])):
                gx.append(np.nan)
                gy.append(np.nan)
            gx.append(x)
            gy.append(alt)
        self.h_galaxis.setData(gx, gy)
        ra, dec = eme.gal_to_eq(0, 0)
        az, alt = astro.aeq_zu_hor(ra, dec, self.lat, lst)
        self.h_zentrum.setData([rel(az)], [alt])
        self.h_sonne.setData([rel(z.sonne["az"])], [z.sonne["alt"]])
        self.h_mond.setData([0], [z.mond.alt])
        hp = z.bilanz.hpbw / 2
        w = np.linspace(0, 2 * np.pi, 60)
        self.h_keule.setData(hp * np.cos(w) / max(0.2, np.cos(np.radians(min(z.mond.alt, 85)))),
                             z.mond.alt + hp * np.sin(w))
        self.h_horizont.setValue(self.st.horizont)
        self.himmel.setXRange(-180, 180, padding=0)
        self.himmel.getAxis("bottom").setTicks([[(x, f"{eme.wrap360(mitte + x):.0f}°") for x in range(-180, 181, 45)]])
        self.himmel_info.setText(f"Sun {z.sonne['az']:.0f}° / {z.sonne['alt']:+.0f}° · moon–sun distance "
                                 f"{z.sonnenabstand:.0f}°" + (" (sun noise possible)" if z.sonnenabstand < 10 else "")
                                 + f" · sky behind the moon {z.bilanz.sky:.0f} K")

    def _fenster_zeichnen(self, t: float, dx) -> None:
        self._fenster_stand = t
        proben = eme.fenster(t, self.lat, self.lon, self.st, dx)
        x = [(p.t - t) / 3600 for p in proben]
        self.f_hier.setData(x, [p.alt for p in proben],
                            brush=[pg.mkBrush(eme.marge_farbe(p.margin) if p.sichtbar else "#555") for p in proben])
        self.f_dort.setData(x, [p.dx_alt for p in proben] if dx else [])
        self.f_horizont.setValue(self.st.horizont)
        kommend = [p for p in proben if p.t >= t]
        best = eme.bestes(kommend)
        auf = next((p.t for a, p in zip(kommend, kommend[1:]) if a.alt < self.st.horizont <= p.alt), None)
        unter = next((p.t for a, p in zip(kommend, kommend[1:]) if a.alt >= self.st.horizont > p.alt), None)

        def uhr(ts):
            return time.strftime("%H:%M UTC", time.gmtime(ts))
        teile = []
        if auf:
            teile.append(f"Moonrise {uhr(auf)}")
        if unter:
            teile.append(f"Moonset {uhr(unter)}")
        if best:
            teile.append(f"best window in 12 h: {uhr(best.t)} (elevation {best.alt:.0f}°, margin {best.margin:+.1f} dB)")
            self.f_best.setValue((best.t - t) / 3600)
            self.f_best.show()
        else:
            teile.append("no " + ("common " if dx else "") + "window in the next 12 h")
            self.f_best.hide()
        self.f_info.setText(" · ".join(teile))
        if self.welt:
            reich = eme.gemeinsam_erreichbar(t, self.welt)
            if self.z and self.z.sichtbar:
                self.f_reich.setText(f"<b>{len(reich)}</b> DXCC entities with the moon above the horizon (now): "
                                     + ", ".join(f"{p}" for p, _n, _e in reich[:60])
                                     + (f" … +{len(reich) - 60}" if len(reich) > 60 else ""))
            else:
                self.f_reich.setText("No window: the moon is below the horizon here.")
        else:
            self.f_reich.setText("Country data missing (no network on first load).")

    def _bestes_suchen(self) -> None:
        t = time.time()
        best = eme.bestes_voraus(t, self.lat, self.lon, self.st, 24, self.gegenstation())
        if best is None:
            self.f_info.setText("No usable window in the next 24 h.")
            return
        self.f_info.setText(f"Best window in 24 h: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(best.t))}, "
                            f"moon elevation {best.alt:.0f}°, margin {best.margin:+.1f} dB")

    def _sked_anzeigen(self, t: float, dx) -> None:
        if dx is None:
            self.g_info.setText("Enter the DX station's locator: distance, moon elevation there, common window "
                                "and Doppler.")
            return
        km, hin = astro.entfernung_richtung(self.lat, self.lon, dx[0], dx[1])
        m_dort = eme.moon_topo(eme.jd_aus_unix(t), dx[0], dx[1])
        b = eme.BANDS[self.st.band]
        d = eme.doppler_hz(t, self.lat, self.lon, b.f * 1e6, dx)
        gemeinsam = self.z.sichtbar and m_dort.alt > 0
        self.g_info.setText(f"{km:.0f} km, bearing {hin:.0f}° · moon there {m_dort.az:.0f}° / {m_dort.alt:+.1f}° · "
                            f"common window: {'yes' if gemeinsam else 'no'} · Doppler {d:+.0f} Hz on "
                            f"{b.f:.3f} MHz")

    def dekodierung(self, t: float, snr: int, dt: float, station: str, text: str) -> None:
        z = self.liste.rowCount()
        self.liste.insertRow(z)
        for j, wert in enumerate((time.strftime("%H:%M:%S", time.gmtime(t)), f"{snr:+d}", f"{dt:.1f}", station,
                                  text)):
            self.liste.setItem(z, j, QTableWidgetItem(wert))
        while self.liste.rowCount() > 300:
            self.liste.removeRow(0)
        self.liste.scrollToBottom()

    # --- Rotor ---------------------------------------------------------------------------------
    def setze_rotor(self, rotor) -> None:
        """Gemeinsame Rotorverbindung (RotorDienst) oder None: ohne Rotor bleiben die Rotorzeilen ausgeblendet."""
        self.rotor = rotor
        for w in self._rotor_zeilen:
            self._ant_form.setRowVisible(w, rotor is not None)
        self.r_info.setText("ready (Settings → Devices → Rotator)" if rotor is not None else "")

    def _rotor_auf_mond(self, erzwingen: bool = False) -> None:
        if self.rotor is None or self.z is None:
            if erzwingen:
                self.r_info.setText("Rotator not connected")
            return
        if not erzwingen and (not self.r_folgen.isChecked() or time.time() - self._letzte_rotor < self.st.rotor_takt_s):
            return
        mo = self.z.mond
        if mo.alt < 0:
            self.r_info.setText("Moon below the horizon – rotator stays put")
            return
        try:
            self.rotor.setze(mo.az, mo.alt)
            self._letzte_rotor = time.time()
            self.r_info.setText(f"Rotator → Az {mo.az:.1f}° El {mo.alt:.1f}° ({time.strftime('%H:%M:%S', time.gmtime())})")
        except OSError as exc:
            self.r_info.setText(str(exc))
