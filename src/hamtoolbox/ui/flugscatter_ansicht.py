"""Reiter „Airplane Scatter“ (2 m bis 13 cm, Schwerpunkt 23 cm): Karte mit Strecke, Mittelpunkt und Flugzeugen
(Farbe = Güte), Liste der nächsten Durchgänge, Richtung und Höhe zum Mittelpunkt bzw. zum gewählten Flugzeug,
optional Rotor über rotctld (Mittelpunkt oder Flugzeug folgen), Hinweiston vor einem Durchgang.

Daten: ADS-B aus dem Netz (adsb.lol, Umkreis um den Mittelpunkt der Strecke) und/oder eigener Empfänger
(dump1090/readsb, SBS-Port 30003); geholt im Hintergrund alle 15 s, gerechnet mit `hamtoolbox.himmel.flugscatter`.
"""

from __future__ import annotations

import threading
import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from hamtoolbox.himmel import flugscatter as fs

QUELLEN = [("netz", "Netz (adsb.lol)"), ("sbs", "eigener Empfänger (SBS)"), ("beide", "Netz und eigener Empfänger")]
FOLGEN = [("aus", "Rotor nicht nachführen"), ("mitte", "Mittelpunkt der Strecke"), ("flugzeug", "gewähltes Flugzeug")]
SPALTEN = ["UTC", "in", "Dauer", "Flug", "Typ", "Höhe", "Abstand Pfad", "Doppler", "El hier/dort", "Güte"]


def _farbe(g: float) -> str:
    return "#57e389" if g >= 0.6 else "#a8e05f" if g >= 0.35 else "#f2a54a" if g > 0 else "#7a8a9a"


class FlugscatterAnsicht(QWidget):
    _daten_sig = Signal(object, str)          # (Flugzeuge, Meldung) aus dem Ladefaden

    def __init__(self, parent=None):
        super().__init__(parent)
        self.st = fs.FlugscatterEinstellung()
        self.lat, self.lon = 51.0, 7.0
        self.f_hz = 1296.2e6
        self.flugzeuge: list[fs.Flugzeug] = []
        self.liste: list[fs.Durchgang] = []
        self.gewaehlt: str = ""
        self.sbs: fs.SbsQuelle | None = None
        self.rotor = None
        self._letzte_rotor = 0.0
        self._gemeldet: set = set()
        self._laedt = False
        self._laden = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        kopf = QHBoxLayout()
        kopf.addWidget(QLabel("Gegenstation"))
        self.g_loc = QLineEdit()
        self.g_loc.setPlaceholderText("Locator, z. B. JN58td")
        self.g_loc.setMinimumWidth(110)
        self.g_loc.setMaximumWidth(140)
        kopf.addWidget(self.g_loc)
        kopf.addWidget(QLabel("Quelle"))
        self.quelle = QComboBox()
        for k, t in QUELLEN:
            self.quelle.addItem(t, k)
        kopf.addWidget(self.quelle)
        self.sbs_host = QLineEdit()
        self.sbs_host.setMinimumWidth(110)
        self.sbs_host.setMaximumWidth(140)
        self.sbs_host.setToolTip("dump1090/readsb: Rechner und SBS-Port (BaseStation, meist 30003)")
        self.sbs_port = QSpinBox()
        self.sbs_port.setRange(1, 65535)
        kopf.addWidget(self.sbs_host)
        kopf.addWidget(self.sbs_port)
        kopf.addWidget(QLabel("höchstens"))
        self.max_quer = QDoubleSpinBox()
        self.max_quer.setRange(2, 100)
        self.max_quer.setSuffix(" km vom Pfad")
        kopf.addWidget(self.max_quer)
        self.ton = QCheckBox("Ton vor Durchgang")
        kopf.addWidget(self.ton)
        kopf.addStretch(1)
        self.stand = QLabel("")
        self.stand.setStyleSheet("color: gray")
        kopf.addWidget(self.stand)
        lay.addLayout(kopf)

        mitte = QHBoxLayout()
        self.karte = pg.PlotWidget(background="#0f1a24")
        self.karte.setAspectLocked(True)
        self.karte.showGrid(x=True, y=True, alpha=0.15)
        try:
            from hamtoolbox.ui.karte import kuestenlinien
            x, y = kuestenlinien()
            self.karte.addItem(pg.PlotDataItem(x, y, pen=pg.mkPen("#4a6a8a", width=1), connect="finite"))
        except Exception:  # ohne Küstenlinien geht es auch
            pass
        self.k_pfad = self.karte.plot(pen=pg.mkPen("#f2a54a", width=2))
        self.k_band = pg.PlotDataItem(pen=pg.mkPen((242, 165, 74, 90), width=1, style=Qt.PenStyle.DashLine),
                                      connect="finite")
        self.karte.addItem(self.k_band)
        self.k_stationen = pg.ScatterPlotItem(size=11, symbol="t1", brush=pg.mkBrush("#ff6b6b"), pen=pg.mkPen("w"))
        self.karte.addItem(self.k_stationen)
        self.k_mitte = pg.ScatterPlotItem(size=9, symbol="+", pen=pg.mkPen("#f2a54a", width=2))
        self.karte.addItem(self.k_mitte)
        self.k_spuren = pg.PlotDataItem(pen=pg.mkPen((200, 220, 240, 60), width=1), connect="finite")
        self.karte.addItem(self.k_spuren)
        self.k_flug = pg.ScatterPlotItem(size=8, pen=None)
        self.karte.addItem(self.k_flug)
        self.k_wahl = pg.ScatterPlotItem(size=16, symbol="o", brush=None, pen=pg.mkPen("#ffffff", width=2))
        self.karte.addItem(self.k_wahl)
        self.k_flug.sigClicked.connect(self._karte_klick)
        mitte.addWidget(self.karte, 3)
        rechts = QVBoxLayout()
        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        self.tabelle.verticalHeader().hide()
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabelle.itemSelectionChanged.connect(self._zeile_gewaehlt)
        rechts.addWidget(self.tabelle, 1)
        ant = QGroupBox("Antenne")
        af = QFormLayout(ant)
        self.richtungen = QLabel("–")
        self.richtungen.setStyleSheet("font-size: 15px; font-weight: bold")
        af.addRow("", self.richtungen)
        rz = QHBoxLayout()
        self.r_host = QLineEdit()
        self.r_port = QSpinBox()
        self.r_port.setRange(1, 65535)
        self.r_verbinden = QCheckBox("Rotor verbinden")
        self.r_verbinden.toggled.connect(self._rotor_umschalten)
        rz.addWidget(self.r_host, 1)
        rz.addWidget(self.r_port)
        rz.addWidget(self.r_verbinden)
        af.addRow("rotctld", rz)
        self.folgen = QComboBox()
        for k, t in FOLGEN:
            self.folgen.addItem(t, k)
        af.addRow("Nachführen", self.folgen)
        self.r_info = QLabel("aus")
        af.addRow("", self.r_info)
        rechts.addWidget(ant)
        mitte.addLayout(rechts, 2)
        lay.addLayout(mitte, 1)
        hinweis = QLabel("Ein Durchgang: Flugzeug von beiden Stationen über dem Horizont (4/3-Erdradius) und nahe dem "
                         "Pfad. Güte = Rangfolge aus Abstand zum Pfad, Lage zur Mitte, Größe (ADS-B-Kategorie) und Höhe. "
                         "Netzquelle: abgefragt wird ein Umkreis um den Mittelpunkt der Strecke.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)

        for w in (self.g_loc, self.sbs_host, self.r_host):
            w.editingFinished.connect(self._aus_formular)
        for w in (self.sbs_port, self.r_port):
            w.valueChanged.connect(self._aus_formular)
        self.max_quer.valueChanged.connect(self._aus_formular)
        self.quelle.currentIndexChanged.connect(self._aus_formular)
        self.folgen.currentIndexChanged.connect(self._aus_formular)
        self.ton.toggled.connect(self._aus_formular)
        self._daten_sig.connect(self._daten)
        self._hol = QTimer(self)
        self._hol.timeout.connect(self.holen)
        self._hol.start(15_000)
        self._takt = QTimer(self)
        self._takt.timeout.connect(self._sekunde)
        self._takt.start(1000)

    # --- Einstellungen ---------------------------------------------------------------------------
    def setze_einstellung(self, st: fs.FlugscatterEinstellung) -> None:
        self.st = st
        self._laden = True
        self.g_loc.setText(st.gegen_locator)
        self.quelle.setCurrentIndex(max(0, self.quelle.findData(st.quelle)))
        self.sbs_host.setText(st.sbs_host)
        self.sbs_port.setValue(st.sbs_port)
        self.max_quer.setValue(st.max_quer_km)
        self.r_host.setText(st.rotor_host)
        self.r_port.setValue(st.rotor_port)
        self.folgen.setCurrentIndex(max(0, self.folgen.findData(st.folgen)))
        self.ton.setChecked(st.ton)
        self._laden = False
        self._sbs_felder()

    def _sbs_felder(self) -> None:
        eigen = self.quelle.currentData() in ("sbs", "beide")
        self.sbs_host.setVisible(eigen)
        self.sbs_port.setVisible(eigen)

    def _aus_formular(self, *_a) -> None:
        self._sbs_felder()
        if self._laden:
            return
        st = self.st
        st.gegen_locator = self.g_loc.text().strip()
        st.quelle = self.quelle.currentData()
        st.sbs_host = self.sbs_host.text().strip() or "127.0.0.1"
        st.sbs_port = self.sbs_port.value()
        st.max_quer_km = self.max_quer.value()
        st.rotor_host = self.r_host.text().strip() or "127.0.0.1"
        st.rotor_port = self.r_port.value()
        st.folgen = self.folgen.currentData()
        st.ton = self.ton.isChecked()
        self.holen()

    def setze_standort(self, lat: float, lon: float) -> None:
        self.lat, self.lon = lat, lon
        self.rechnen()

    def setze_frequenz(self, f_hz: float) -> None:
        self.f_hz = f_hz
        self.rechnen()

    # --- Daten -----------------------------------------------------------------------------------
    def stationen(self) -> tuple[fs.Station, fs.Station] | None:
        loc = self.st.gegen_locator
        if len(loc) < 4:
            return None
        from hamtoolbox.modi.packet import aprs
        try:
            lat2, lon2 = aprs.locator_mitte(loc)
        except (ValueError, IndexError):
            return None
        return fs.Station(self.lat, self.lon), fs.Station(lat2, lon2)

    def holen(self) -> None:
        """Flugzeuge im Hintergrund holen (nur wenn sichtbar und eine Gegenstation eingetragen ist)."""
        if self._laedt or not self.isVisible():
            return
        st = self.stationen()
        if st is None:
            self.stand.setText("Locator der Gegenstation eintragen")
            return
        quelle = self.st.quelle
        if quelle in ("sbs", "beide"):
            if self.sbs is None or (self.sbs.host, self.sbs.port) != (self.st.sbs_host, self.st.sbs_port):
                if self.sbs:
                    self.sbs.beenden()
                self.sbs = fs.SbsQuelle(self.st.sbs_host, self.st.sbs_port)
                self.sbs.starten()
        elif self.sbs:
            self.sbs.beenden()
            self.sbs = None
        lat_m, lon_m = fs.mittelpunkt(*st)
        radius_nm = min(250, fs.entfernung_m(st[0].lat, st[0].lon, st[1].lat, st[1].lon) / 2 / 1852 + 120)
        self._laedt = True

        def lauf():
            liste, meldung = [], ""
            try:
                if quelle in ("netz", "beide"):
                    liste = fs.laden_netz(lat_m, lon_m, radius_nm)
                    meldung = f"Netz: {len(liste)} Flugzeuge"
            except Exception as exc:  # Netz weg: eigener Empfänger reicht vielleicht
                meldung = f"Netzquelle nicht erreichbar ({exc.__class__.__name__})"
            if self.sbs is not None:
                eigene = self.sbs.liste()
                bekannt = {f.hex for f in liste}
                liste += [f for f in eigene if f.hex not in bekannt]
                meldung += (" · " if meldung else "") + (self.sbs.fehler or f"eigener Empfänger: {len(eigene)}")
            self._daten_sig.emit(liste, meldung)
        threading.Thread(target=lauf, daemon=True, name="adsb").start()

    def _daten(self, liste, meldung: str) -> None:
        self._laedt = False
        self.flugzeuge = liste
        self.stand.setText(f"{time.strftime('%H:%M:%S', time.gmtime())} UTC · {meldung}")
        self.rechnen()

    def rechnen(self) -> None:
        st = self.stationen()
        if st is None:
            return
        a, b = st
        self.liste = fs.durchgaenge(self.flugzeuge, a, b, self.f_hz, max_quer_km=self.st.max_quer_km,
                                    min_el=self.st.min_el)
        self._karte_zeichnen(a, b)
        self._tabelle_fuellen()

    def _karte_zeichnen(self, a: fs.Station, b: fs.Station) -> None:
        n = 60
        d = fs.entfernung_m(a.lat, a.lon, b.lat, b.lon)
        r = fs.richtung(a.lat, a.lon, b.lat, b.lon)
        pfad = [fs.vorwaerts(a.lat, a.lon, r, d * i / n) for i in range(n + 1)]
        self.k_pfad.setData([p[1] for p in pfad], [p[0] for p in pfad])
        q = self.st.max_quer_km * 1000
        band_x, band_y = [], []
        for seite in (90, -90):
            for p in pfad:
                la, lo = fs.vorwaerts(p[0], p[1], (r + seite) % 360, q)
                band_x.append(lo)
                band_y.append(la)
            band_x.append(np.nan)
            band_y.append(np.nan)
        self.k_band.setData(band_x, band_y)
        self.k_stationen.setData([a.lon, b.lon], [a.lat, b.lat])
        lat_m, lon_m = fs.mittelpunkt(a, b)
        self.k_mitte.setData([lon_m], [lat_m])
        g_je = {}
        for dg in self.liste:
            g_je[dg.flugzeug.hex] = max(g_je.get(dg.flugzeug.hex, 0), dg.guete)
        jetzt = time.time()
        pos = [f.position(jetzt) for f in self.flugzeuge]
        self.k_flug.setData([p[1] for p in pos], [p[0] for p in pos],
                            brush=[pg.mkBrush(_farbe(g_je.get(f.hex, 0))) for f in self.flugzeuge],
                            data=[f.hex for f in self.flugzeuge])
        sx, sy = [], []
        for f in self.flugzeuge:
            if g_je.get(f.hex, 0) > 0:
                for k in range(0, 1801, 120):
                    la, lo, _ = f.position(jetzt + k)
                    sx.append(lo)
                    sy.append(la)
                sx.append(np.nan)
                sy.append(np.nan)
        self.k_spuren.setData(sx, sy)
        if not getattr(self, "_eingepasst", False):
            self.karte.setRange(xRange=(min(a.lon, b.lon) - 2, max(a.lon, b.lon) + 2),
                                yRange=(min(a.lat, b.lat) - 1.5, max(a.lat, b.lat) + 1.5))
            self._eingepasst = True

    def _tabelle_fuellen(self) -> None:
        jetzt = time.time()
        kommend = [d for d in self.liste if d.ende > jetzt][:40]
        self.tabelle.blockSignals(True)
        self.tabelle.setRowCount(len(kommend))
        for i, d in enumerate(kommend):
            f = d.flugzeug
            werte = (time.strftime("%H:%M:%S", time.gmtime(d.beginn)),
                     "läuft" if d.beginn <= jetzt else f"{(d.beginn - jetzt) / 60:.1f} min", f"{d.dauer:.0f} s",
                     f.ruf or f.hex, f.typ, f"{f.hoehe_m / 1000:.1f} km", f"{d.quer_km:.1f} km",
                     f"{d.doppler_hz:+.0f} Hz", f"{d.el_hier:.1f}°/{d.el_dort:.1f}°", f"{d.guete:.2f}")
            for c, w in enumerate(werte):
                it = QTableWidgetItem(w)
                if c == 0:
                    it.setData(Qt.ItemDataRole.UserRole, f.hex)
                if c == len(werte) - 1:
                    it.setForeground(pg.mkColor(_farbe(d.guete)))
                self.tabelle.setItem(i, c, it)
            if f.hex == self.gewaehlt:
                self.tabelle.selectRow(i)
        self.tabelle.blockSignals(False)

    def _zeile_gewaehlt(self) -> None:
        z = self.tabelle.selectionModel().selectedRows()
        if z:
            self.gewaehlt = self.tabelle.item(z[0].row(), 0).data(Qt.ItemDataRole.UserRole)
            self._sekunde()

    def _karte_klick(self, _item, punkte, *_a) -> None:
        if len(punkte):
            self.gewaehlt = punkte[0].data()
            self._tabelle_fuellen()
            self._sekunde()

    # --- jede Sekunde: Richtungen, Rotor, Hinweiston -----------------------------------------------
    def _sekunde(self) -> None:
        st = self.stationen()
        if st is None:
            return
        a, b = st
        jetzt = time.time()
        lat_m, lon_m = fs.mittelpunkt(a, b)
        az_m = fs.richtung(a.lat, a.lon, lat_m, lon_m)
        el_m = fs.hoehenwinkel(a, lat_m, lon_m, 10_000)
        text = f"Mitte: Az {az_m:.0f}° El {el_m:.1f}° (10 km Höhe)"
        f = next((x for x in self.flugzeuge if x.hex == self.gewaehlt), None)
        if f is not None:
            az_f, el_f = fs.az_el(a, f, jetzt)
            text += f"   ·   {f.ruf or f.hex}: Az {az_f:.0f}° El {el_f:.1f}°"
        self.richtungen.setText(text)
        if f is not None:
            mx, my = f.position(jetzt)[1], f.position(jetzt)[0]
            self.k_wahl.setData([mx], [my])
        else:
            self.k_wahl.setData([], [])
        # Hinweiston 30 s vor einem guten Durchgang
        if self.st.ton:
            for d in self.liste:
                schl = (d.flugzeug.hex, round(d.beginn))
                if d.guete >= 0.35 and 0 < d.beginn - jetzt <= 30 and schl not in self._gemeldet:
                    self._gemeldet.add(schl)
                    QApplication.beep()
                    self.stand.setText(f"Durchgang in {d.beginn - jetzt:.0f} s: {d.flugzeug.ruf or d.flugzeug.hex} "
                                       f"(Güte {d.guete:.2f})")
        # Rotor
        if self.rotor is not None and self.st.folgen != "aus" and jetzt - self._letzte_rotor >= 5:
            if self.st.folgen == "flugzeug" and f is not None:
                ziel = fs.az_el(a, f, jetzt)
            else:
                ziel = (az_m, max(0.0, el_m))
            try:
                self.rotor.setze(ziel[0], max(0.0, ziel[1]))
                self._letzte_rotor = jetzt
                self.r_info.setText(f"Rotor → Az {ziel[0]:.0f}° El {max(0.0, ziel[1]):.1f}°")
            except OSError as exc:
                self.r_info.setText(str(exc))

    def _rotor_umschalten(self, an: bool) -> None:
        if not an:
            self.rotor = None
            self.r_info.setText("aus")
            return
        from hamtoolbox.geraete.rotor import Rotor, RotorFehler
        r = Rotor(self.st.rotor_host, self.st.rotor_port)
        try:
            az, el = r.lese()
        except RotorFehler as exc:
            self.r_info.setText(str(exc))
            self.r_verbinden.blockSignals(True)
            self.r_verbinden.setChecked(False)
            self.r_verbinden.blockSignals(False)
            return
        self.rotor = r
        self.r_info.setText(f"verbunden, Rotor steht auf Az {az:.0f}° El {el:.0f}°")

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        QTimer.singleShot(0, self.holen)
