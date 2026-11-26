"""Rain Scatter 3 cm (experimentell): Regenradarkarte (DWD) zur Orientierung, Antennenrichtungen beider Stationen zu
einer Regenzelle und grobe Pegelabschätzung. Klick in die Karte wählt die Zelle und übernimmt die Reflektivität;
alle Werte lassen sich auch von Hand eingeben. Als Reiter im Arbeitsplatz bei Q65 und CW auf 3 cm."""

from __future__ import annotations

import math
import threading
import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSplitter,
                               QVBoxLayout, QWidget)

from hamtoolbox.dienste import regenradar
from hamtoolbox.dienste.standort import latlon_to_maidenhead, parse_location
from hamtoolbox.modi import regenscatter as rs

EIGEN, GEGEN, ZELLE = "#ff6b6b", "#ffc94a", "#00e5ff"
HINTERGRUND, RASTER, RASTER_TEXT, ORT = "#0e2238", "#2a4a6b", "#6f93b8", "#d6e4f0"


def _zahl(minimum, maximum, wert, suffix, dezimalen=1) -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(minimum, maximum)
    w.setDecimals(dezimalen)
    w.setValue(wert)
    w.setSuffix(suffix)
    return w


def png_zu_feld(daten: bytes) -> np.ndarray:
    """PNG → RGBA-Feld (Zeile 0 oben)."""
    bild = QImage.fromData(daten).convertToFormat(QImage.Format.Format_RGBA8888)
    if bild.isNull():
        raise OSError("Radarbild nicht lesbar")
    b, h = bild.width(), bild.height()
    roh = np.frombuffer(bild.constBits(), np.uint8, count=bild.bytesPerLine() * h)
    return roh.reshape(h, bild.bytesPerLine())[:, :b * 4].reshape(h, b, 4).copy()


class _Holer(QObject):
    """Netzabfragen im Hintergrund; Ergebnis kommt im GUI-Thread an."""
    fertig = Signal(str, object)                 # Art, Ergebnis (oder Exception)

    def starten(self, art: str, fn) -> None:
        def lauf():
            try:
                erg = fn()
            except Exception as exc:  # Netz, Dienst: als Meldung anzeigen
                erg = exc
            self.fertig.emit(art, erg)
        threading.Thread(target=lauf, daemon=True).start()


class RegenKarte(pg.PlotWidget):
    """Radarbild in geographischen Koordinaten (x = Länge, y = Breite) mit Stationen, Zelle und Strahlen."""
    geklickt = Signal(float, float)              # lat, lon

    def __init__(self, parent=None):
        super().__init__(parent, background=HINTERGRUND)
        self.setMenuEnabled(False)
        self.getPlotItem().hideButtons()
        for achse in ("left", "bottom"):
            self.getAxis(achse).setTextPen(RASTER_TEXT)
            self.getAxis(achse).setPen(RASTER)
        self.raster = pg.PlotDataItem(pen=pg.mkPen(RASTER, width=1), connect="finite")
        self.addItem(self.raster)
        from hamtoolbox.ui.karte import kuestenlinien
        x, y = kuestenlinien()
        self.addItem(pg.PlotDataItem(x, y, pen=pg.mkPen("#7fa7c9", width=1), connect="finite"))
        self.bild = pg.ImageItem(axisOrder="row-major")
        self.addItem(self.bild)
        self._kacheln: list[pg.ImageItem] = []
        self._texte: list[pg.TextItem] = []
        self._orte = pg.ScatterPlotItem(size=5, brush=ORT, pen=None)
        self.addItem(self._orte)
        self.strahlen = pg.PlotDataItem(pen=pg.mkPen(ZELLE, width=2, style=Qt.PenStyle.DashLine), connect="finite")
        self.addItem(self.strahlen)
        self.punkte = pg.ScatterPlotItem(size=12, pen=pg.mkPen("k", width=1))
        self.addItem(self.punkte)
        self.ausschnitt: regenradar.Ausschnitt | None = None
        self._beschriftung: list[pg.TextItem] = []
        self.scene().sigMouseClicked.connect(self._klick)

    def zeige_bild(self, feld: np.ndarray, a: regenradar.Ausschnitt) -> None:
        self.zeige_kacheln([])
        self.bild.setImage(feld[::-1], levels=(0, 255))            # Zeile 0 unten (Breite wächst nach oben)
        self.bild.setRect(QRectF(a.lon_min, a.lat_min, a.lon_max - a.lon_min, a.lat_max - a.lat_min))
        self.bild.show()

    def zeige_kacheln(self, kacheln: list[tuple[np.ndarray, regenradar.Ausschnitt]], grenzen=None) -> None:
        """RainViewer: Kacheln (Mercator, innerhalb einer Kachel linear genähert), darüber die Grenzen."""
        for k in self._kacheln:
            self.removeItem(k)
        self._kacheln = []
        for feld, a in kacheln:
            k = pg.ImageItem(feld[::-1], axisOrder="row-major", levels=(0, 255))
            k.setRect(QRectF(a.lon_min, a.lat_min, a.lon_max - a.lon_min, a.lat_max - a.lat_min))
            k.setZValue(self.bild.zValue() - 1)
            self.addItem(k)
            self._kacheln.append(k)
        if grenzen is not None:
            feld, a = grenzen
            self.bild.setImage(feld[::-1], levels=(0, 255))
            self.bild.setRect(QRectF(a.lon_min, a.lat_min, a.lon_max - a.lon_min, a.lat_max - a.lat_min))
            self.bild.show()
        elif kacheln:
            self.bild.hide()

    def _text(self, liste, text, x, y, farbe, anker=(0, 1), fett=False) -> None:
        t = pg.TextItem(text, color=farbe, anchor=anker)
        if fett:
            f = t.textItem.font()
            f.setBold(True)
            t.setFont(f)
        t.setPos(x, y)
        self.addItem(t)
        liste.append(t)

    def grundkarte(self, a: regenradar.Ausschnitt) -> None:
        """Maidenhead-Großfelder (2° × 1°) mit Bezeichnung und Städte mit Namen im Ausschnitt."""
        for t in self._texte:
            self.removeItem(t)
        self._texte = []
        gx, gy = [], []
        for lon in range(int(math.floor(a.lon_min / 2) * 2), int(a.lon_max) + 2, 2):
            gx += [lon, lon, np.nan]
            gy += [a.lat_min, a.lat_max, np.nan]
        for lat in range(int(math.floor(a.lat_min)), int(a.lat_max) + 2):
            gx += [a.lon_min, a.lon_max, np.nan]
            gy += [lat, lat, np.nan]
        self.raster.setData(gx, gy)
        for lon in range(int(math.floor(a.lon_min / 2) * 2), int(a.lon_max) + 1, 2):
            for lat in range(int(math.floor(a.lat_min)), int(a.lat_max) + 1):
                if a.lon_min <= lon + 1 <= a.lon_max and a.lat_min <= lat + 0.5 <= a.lat_max:
                    self._text(self._texte, latlon_to_maidenhead(lat + 0.5, lon + 1, 4), lon + 0.05, lat + 0.97,
                               RASTER_TEXT, (0, 0))
        from hamtoolbox.dienste.staedte import load_cities
        gezeigt: list[tuple[float, float]] = []
        abstand = max(0.25, (a.lat_max - a.lat_min) / 14)       # keine überlappenden Namen
        xs, ys = [], []
        for c in load_cities():
            if not (a.lat_min < c.latitude < a.lat_max and a.lon_min < c.longitude < a.lon_max):
                continue
            if any(abs(c.latitude - p) < abstand and abs(c.longitude - q) < abstand * 2 for p, q in gezeigt):
                continue
            gezeigt.append((c.latitude, c.longitude))
            xs.append(c.longitude)
            ys.append(c.latitude)
            self._text(self._texte, c.name.split(" (")[0], c.longitude, c.latitude, ORT, (-0.05, 1.0))
        self._orte.setData(xs, ys)

    def einpassen(self, a: regenradar.Ausschnitt) -> None:
        self.ausschnitt = a
        self.grundkarte(a)
        mitte = (a.lat_min + a.lat_max) / 2
        self.setAspectLocked(True, ratio=math.cos(math.radians(mitte)))
        self.getPlotItem().getViewBox().setRange(xRange=(a.lon_min, a.lon_max), yRange=(a.lat_min, a.lat_max),
                                                 padding=0)

    def zeige_punkte(self, eigen, gegen, zelle, namen=("", "", "Zelle")) -> None:
        for t in self._beschriftung:
            self.removeItem(t)
        self._beschriftung = []
        punkte, xs, ys = [], [], []
        for p, farbe, symbol, name in ((eigen, EIGEN, "t1", namen[0]), (gegen, GEGEN, "t1", namen[1]),
                                       (zelle, ZELLE, "x", namen[2])):
            if p is not None:
                punkte.append({"pos": (p[1], p[0]), "brush": farbe, "pen": pg.mkPen(farbe if symbol == "x" else "k"),
                               "symbol": symbol, "size": 18 if symbol == "x" else 14})
                if name:
                    self._text(self._beschriftung, name, p[1], p[0], farbe, (-0.15, 0.5), fett=True)
        for p in (eigen, gegen):
            if p is not None and zelle is not None:
                xs += [p[1], zelle[1], np.nan]
                ys += [p[0], zelle[0], np.nan]
        self.punkte.setData(punkte)
        self.strahlen.setData(xs, ys)

    def _klick(self, ereignis) -> None:
        if ereignis.button() != Qt.MouseButton.LeftButton or ereignis.double():
            return
        vb = self.getPlotItem().getViewBox()
        if not vb.sceneBoundingRect().contains(ereignis.scenePos()):
            return
        p = vb.mapSceneToView(ereignis.scenePos())
        self.geklickt.emit(float(p.y()), float(p.x()))


class RegenscatterAnsicht(QWidget):
    def __init__(self, eigen_locator: str = "", parent=None):
        super().__init__(parent)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        self.teiler = QSplitter(Qt.Orientation.Horizontal)
        aussen.addWidget(self.teiler)
        links = QWidget()
        lay = QVBoxLayout(links)
        hinweis = QLabel("Rain Scatter (experimentell). Regenzelle in der Karte anklicken oder als Locator, "
                         "Koordinaten oder Ort eingeben.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.eigen = QLineEdit(eigen_locator)
        self.gegen = QLineEdit()
        self.gegen.setPlaceholderText("Locator der Gegenstation")
        self.zelle = QLineEdit()
        self.zelle.setPlaceholderText("Locator, Koordinaten (50.9, 7.5) oder Ort")
        zeile = QHBoxLayout()
        zeile.addWidget(self.zelle, 1)
        mitte = QPushButton("Mitte der Strecke")
        mitte.setToolTip("Zelle vorläufig in die Mitte zwischen beiden Stationen legen")
        mitte.clicked.connect(lambda _c=False: self._mitte())
        zeile.addWidget(mitte)
        self.hoehe = _zahl(0.5, 12, 3.0, " km")
        self.durchmesser = _zahl(1, 100, 10.0, " km")
        self.dbz = _zahl(10, 70, 45.0, " dBZ", 0)
        self.leistung = _zahl(0.01, 1000, 10.0, " W", 2)
        self.gewinn_a = _zahl(0, 50, 30.0, " dBi")
        self.gewinn_b = _zahl(0, 50, 30.0, " dBi")
        self.bandbreite = _zahl(10, 100000, 2500.0, " Hz", 0)
        self.rauschzahl = _zahl(0, 20, 2.0, " dB")
        for text, w in (("Eigener Locator", self.eigen), ("Gegenstation", self.gegen), ("Regenzelle", zeile),
                        ("Höhe der Zelle", self.hoehe), ("Durchmesser der Zelle", self.durchmesser),
                        ("Reflektivität", self.dbz), ("Sendeleistung", self.leistung),
                        ("Antennengewinn eigen", self.gewinn_a), ("Antennengewinn Gegenstation", self.gewinn_b),
                        ("Bandbreite", self.bandbreite), ("Rauschzahl Empfänger", self.rauschzahl)):
            f.addRow(text, w)
        lay.addLayout(f)
        self.ergebnis = QLabel("")
        self.ergebnis.setWordWrap(True)
        lay.addWidget(self.ergebnis, 1)
        self.teiler.addWidget(links)

        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        oben = QHBoxLayout()
        self.radar_text = QLabel("Regenradar (DWD): noch nicht geladen")
        self.radar_text.setStyleSheet("color: gray")
        oben.addWidget(self.radar_text, 1)
        self.quelle = QComboBox()
        for daten, text in (("auto", "Automatisch"), ("dwd", "DWD (Deutschland, mit dBZ)"),
                            ("rainviewer", "RainViewer (weltweit)")):
            self.quelle.addItem(text, daten)
        self.quelle.setToolTip("Automatisch: DWD, wenn beide Stationen im deutschen Radargebiet liegen, sonst "
                               "RainViewer (ohne dBZ-Werte, Reflektivität dann von Hand)")
        self.quelle.currentIndexChanged.connect(lambda _i: self.radar_laden())
        oben.addWidget(self.quelle)
        laden = QPushButton("Radar aktualisieren")
        laden.setToolTip("Aktuelles Radarbild des Deutschen Wetterdienstes laden (alle 5 Minuten neu)")
        laden.clicked.connect(lambda _c=False: self.radar_laden())
        oben.addWidget(laden)
        rl.addLayout(oben)
        self.karte = RegenKarte()
        self.karte.setMinimumSize(260, 220)
        self.karte.geklickt.connect(self._karte_geklickt)
        rl.addWidget(self.karte, 1)
        legende = QLabel(f"<span style='color:{EIGEN}'>▲</span> eigene Station · "
                         f"<span style='color:{GEGEN}'>▲</span> Gegenstation · "
                         f"<span style='color:{ZELLE}'>✕</span> Regenzelle · Raster: Locator-Großfelder · "
                         "Radar (farbig, nur wo es regnet): Deutscher Wetterdienst (Deutschland und Grenzgebiete) "
                         "bzw. RainViewer (weltweit)")
        legende.setWordWrap(True)
        legende.setStyleSheet("color: gray")
        rl.addWidget(legende)
        self.teiler.addWidget(rechts)
        self.teiler.setStretchFactor(0, 2)
        self.teiler.setStretchFactor(1, 3)

        self._holer = _Holer(self)
        self._holer.fertig.connect(self._angekommen)
        self._radar_stand = None              # (Ausschnitt, Zeit) des geladenen Bilds
        self._radar_quelle = "dwd"            # Quelle des angezeigten Bilds
        self._laedt = False
        for w in (self.eigen, self.gegen, self.zelle):
            w.textChanged.connect(self.rechnen)
        for w in (self.hoehe, self.durchmesser, self.dbz, self.leistung, self.gewinn_a, self.gewinn_b,
                  self.bandbreite, self.rauschzahl):
            w.valueChanged.connect(self.rechnen)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)
        self.rechnen()

    def setze_ausrichtung(self, senkrecht: bool) -> None:
        """Schmal (rechts im CW-Arbeitsplatz): Karte unter den Eingaben."""
        self.teiler.setOrientation(Qt.Orientation.Vertical if senkrecht else Qt.Orientation.Horizontal)

    @staticmethod
    def _ort(text: str) -> tuple[float, float]:
        o = parse_location(text)
        return o.latitude, o.longitude

    def _orte(self):
        aus = []
        for w in (self.eigen, self.gegen, self.zelle):
            try:
                aus.append(self._ort(w.text()))
            except ValueError:
                aus.append(None)
        return aus

    def _mitte(self) -> None:
        try:
            lat, lon = rs.mitte(self._ort(self.eigen.text()), self._ort(self.gegen.text()))
        except ValueError:
            self.ergebnis.setText("Erst eigenen Locator und Gegenstation eingeben.")
            return
        self.zelle.setText(latlon_to_maidenhead(lat, lon))

    # --- Radar ------------------------------------------------------------------------------------------------
    def _gewuenschter_ausschnitt(self) -> regenradar.Ausschnitt | None:
        punkte = [p for p in self._orte()[:2] if p is not None]
        return regenradar.ausschnitt_um(punkte) if punkte else None

    def showEvent(self, e) -> None:  # noqa: N802 (Qt-API)
        super().showEvent(e)
        if self._radar_stand is None or time.time() - self._radar_stand[1] > 300:
            self.radar_laden()

    def radar_laden(self) -> None:
        a = self._gewuenschter_ausschnitt()
        if a is None:
            self.radar_text.setText("Regenradar (DWD): eigenen Locator eingeben")
            return
        if self._laedt:
            return
        self._laedt = True
        vb = self.karte.getPlotItem().getViewBox()          # Bild in Kartengröße: dünne Grenzen bleiben sichtbar
        faktor = self.karte.devicePixelRatioF()
        breite = int(min(1800, max(300, vb.width() * faktor)))
        hoehe = int(min(1400, max(240, vb.height() * faktor)))
        a = regenradar.passend(a, breite, hoehe)
        self.karte.einpassen(a)
        self.zeichnen()
        quelle = self.quelle.currentData()
        if quelle == "auto":
            quelle = "dwd" if regenradar.im_dwd_gebiet([p for p in self._orte()[:2] if p is not None]) else "rainviewer"
        if quelle == "rainviewer":
            self.radar_text.setText("Regenradar (RainViewer): wird geladen …")
            def holen():
                try:
                    linien = regenradar.grenzen(a, breite, hoehe)
                except OSError:
                    linien = None                                   # Karte auch ohne Grenzen
                return a, regenradar.rainviewer(a), linien
            self._holer.starten("kacheln", holen)
            return
        self.radar_text.setText("Regenradar (DWD): wird geladen …")
        self._holer.starten("karte", lambda: (a, regenradar.karte(a, breite, hoehe)))

    def _karte_geklickt(self, lat: float, lon: float) -> None:
        self.zelle.setText(latlon_to_maidenhead(lat, lon))
        if self._radar_quelle == "rainviewer":
            self.radar_text.setText("Zelle gewählt – RainViewer liefert keine dBZ-Werte, Reflektivität von Hand")
            return
        self.radar_text.setText("Reflektivität an der Zelle wird abgefragt …")
        self._holer.starten("wert", lambda: regenradar.reflektivitaet(lat, lon))

    def _angekommen(self, art: str, erg) -> None:
        if art == "kacheln":
            self._laedt = False
            if isinstance(erg, Exception):
                self.radar_text.setText(f"Regenradar (RainViewer) nicht erreichbar: {erg}")
                return
            a, (kacheln, zeit), linien = erg
            try:
                self.karte.zeige_kacheln([(png_zu_feld(png), rand) for rand, png in kacheln],
                                         (png_zu_feld(linien), a) if linien else None)
            except OSError as exc:
                self.radar_text.setText(f"Regenradar (RainViewer): {exc}")
                return
            self._radar_stand, self._radar_quelle = (a, time.time()), "rainviewer"
            self.radar_text.setText(f"Regenradar (RainViewer), Stand {zeit} UTC – Klick wählt die Zelle")
            return
        if art == "karte":
            self._laedt = False
            if isinstance(erg, Exception):
                self.radar_text.setText(f"Regenradar (DWD) nicht erreichbar: {erg}")
                return
            a, png = erg
            try:
                self.karte.zeige_bild(png_zu_feld(png), a)
            except OSError as exc:
                self.radar_text.setText(f"Regenradar (DWD): {exc}")
                return
            self._radar_stand, self._radar_quelle = (a, time.time()), "dwd"
            self.radar_text.setText(time.strftime("Regenradar (DWD), geladen %H:%M UTC – Klick wählt die Zelle",
                                                  time.gmtime()))
        elif art == "wert":
            if isinstance(erg, Exception):
                self.radar_text.setText(f"Reflektivität nicht abrufbar: {erg}")
                return
            dbz, zeit = erg
            if dbz is None:
                self.radar_text.setText(f"Kein Niederschlag an dieser Stelle ({zeit} UTC) – Reflektivität von Hand")
            else:
                self.dbz.setValue(round(dbz))
                self.radar_text.setText(f"Reflektivität an der Zelle: {dbz:.0f} dBZ ({zeit} UTC)")

    def zeichnen(self) -> None:
        eigen, gegen, zelle = self._orte()
        self.karte.zeige_punkte(eigen, gegen, zelle, (self.eigen.text().strip(), self.gegen.text().strip(), "Zelle"))

    # --- Rechnung ---------------------------------------------------------------------------------------------
    def rechnen(self) -> None:
        self.zeichnen()
        try:
            a, b, z = (self._ort(w.text()) for w in (self.eigen, self.gegen, self.zelle))
        except ValueError:
            self.ergebnis.setText("Eigenen Locator, Gegenstation und Regenzelle eingeben.")
            return
        e = rs.berechnen(a, b, z, self.hoehe.value(), self.durchmesser.value(), self.dbz.value(),
                         self.leistung.value(), self.gewinn_a.value(), self.gewinn_b.value(), self.bandbreite.value(),
                         self.rauschzahl.value())
        zeilen = [
            f"<b>Eigene Antenne:</b> Azimut {e.a.azimut:.1f}°, Erhebung {e.a.erhebung:.1f}°, "
            f"{e.a.entfernung_km:.0f} km zur Zelle",
            f"<b>Gegenstation:</b> Azimut {e.b.azimut:.1f}°, Erhebung {e.b.erhebung:.1f}°, "
            f"{e.b.entfernung_km:.0f} km zur Zelle",
            f"Stationen {e.grosskreis_km:.0f} km auseinander, Streuwinkel {e.streuwinkel:.0f}°",
            f"Gemeinsames Volumen ≈ {e.volumen_km3:.0f} km³, η = {e.eta_pro_m:.1e} m²/m³",
            f"<b>Empfangspegel ≈ {e.pegel_dbm:.0f} dBm</b>, Rauschen {e.rauschen_dbm:.0f} dBm in "
            f"{self.bandbreite.value():.0f} Hz → <b>S/N ≈ {e.snr_db:.0f} dB</b> (grobe Näherung)",
        ]
        if not e.sichtbar:
            zeilen.append("<span style='color:#b00020'>Zelle liegt für mindestens eine Station unter dem Horizont "
                          "– höher liegende Zelle oder näher gelegene wählen.</span>")
        self.ergebnis.setText("<br>".join(zeilen))
