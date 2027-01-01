"""Reiter „Propagation“ bzw. eigenes Fenster (alle Betriebsarten): Weltkarte mit Tropo-, MUF- oder Aurora-Einfärbung.
Geladen wird nur, solange die Ansicht sichtbar ist (Daten und Quellen: dienste/ausbreitung.py)."""

from __future__ import annotations

import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from hamtoolbox.dienste import ausbreitung as ab
from hamtoolbox.dienste.standort import latlon_to_maidenhead
from hamtoolbox.ui.karte import FARBEN, Karte
from hamtoolbox.ui.regenscatter_ansicht import _Holer

KARTEN = (("auto", "Automatic (by band)"), ("tropo", "Tropo"), ("muf", "MUF (3000 km)"), ("aurora", "Aurora"))
#: Farbstufen je Karte: (ab Wert, Farbe, Beschriftung der Legende); Deckkraft einheitlich, unterste Stufe frei
STUFEN = {
    "tropo": ((60.0, "#2f7fd0", "slightly raised"), (79.0, "#3fbf6f", "enhanced"), (120.0, "#f0c030", "strong"),
              (157.0, "#e8482c", "ducting")),
    "muf": tuple((f, farbe, n) for (f, n), farbe in zip(ab.MUF_BAENDER, (
        "#3b2a78", "#3f45a5", "#3567c4", "#2c8ac8", "#25aab4", "#35bd7d", "#8ccb3f", "#d6cf35", "#f0a52c",
        "#e8642c", "#d8304a"))),
    "aurora": ((5.0, "#1f6f4a", "5"), (15.0, "#2fb45f", "15"), (30.0, "#a6d83a", "30"), (50.0, "#f0b030", "50"),
               (75.0, "#e8482c", "75")),
}
DECKKRAFT = 175
#: Flächen ohne Werte (Tropo: Hochgebirge über den benutzten Schichten) grau statt wie „normal“
OHNE_DATEN = (128, 128, 128, 110)
QUELLEN = {
    "tropo": '<a href="https://open-meteo.com/">Weather data by Open-Meteo.com</a> (CC BY 4.0), refractivity '
             'calculated by this program',
    "muf": 'Calculated from <a href="https://www.swpc.noaa.gov/products/glotec">NOAA SWPC GloTEC</a> – not an '
           'official NOAA product',
    "aurora": 'Data: <a href="https://www.swpc.noaa.gov/products/aurora-30-minute-forecast">NOAA SWPC, OVATION '
              'model</a>',
}
ERKLAERUNG = {
    "tropo": "How strongly the lower air layers bend radio waves (VHF and up). The weather model only knows coarse "
             "layers: a hint, not a promise. Data only inside the dashed frame.",
    "muf": "Highest band open for a 3000 km hop whose midpoint is at this place. Look halfway to your DX station. "
           "By day, absorption can still close the lower bands.",
    "aurora": "Strength of the aurora (0–100), forecast for the next 30 to 90 minutes. Turn the antenna towards the "
              "aurora, not to the station.",
}
VORSCHAU = ((0, "Now"), (3, "in 3 hours"), (6, "in 6 hours"), (12, "in 12 hours"), (24, "in 24 hours"))


def legendenfarbe(farbe: str) -> tuple[str, str]:
    """(Hintergrund, Schrift): Farbe so, wie sie durchscheinend auf der Karte aussieht, mit lesbarer Schrift."""
    c, h, a = QColor(farbe), QColor(FARBEN["dunkel"]["hintergrund"]), DECKKRAFT / 255
    rgb = [round(x * a + y * (1 - a)) for x, y in zip(c.getRgb()[:3], h.getRgb()[:3])]
    hell = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return "#{:02x}{:02x}{:02x}".format(*rgb), "#000000" if hell > 125 else "#ffffff"


def faerben(r: ab.Raster, i: int, feinheit: int) -> tuple[np.ndarray, QRectF]:
    """Raster glatt verfeinern und in Farbstufen einfärben → (RGBA, Lage in Grad); Zeile 0 = südlichste Breite."""
    w, b, x = r.werte[i], r.breiten, r.laengen
    db, dx = b[1] - b[0], x[1] - x[0]
    if len(x) * dx >= 360.0 - 1e-6:                      # weltweit: über die Datumsgrenze hinweg glätten
        w = np.concatenate([w[:, -1:], w, w[:, :1]], axis=1)
        x = np.concatenate([[x[0] - dx], x, [x[-1] + dx]])
        x0, x1 = r.laengen[0] - dx / 2, r.laengen[-1] + dx / 2
    else:
        x0, x1 = x[0], x[-1]
    b0, b1 = b[0], b[-1]
    nb, nx = (len(r.breiten) - 1) * feinheit, (len(r.laengen) - 1) * feinheit
    fb = b0 + (np.arange(nb) + 0.5) * (b1 - b0) / nb
    fx = x0 + (np.arange(nx) + 0.5) * (x1 - x0) / nx
    pb, px = (fb - b[0]) / db, (fx - x[0]) / dx
    ib, ix = np.clip(pb.astype(int), 0, len(b) - 2), np.clip(px.astype(int), 0, len(x) - 2)
    tb, tx = (pb - ib)[:, None], (px - ix)[None, :]
    fein = ((1 - tb) * (1 - tx) * w[np.ix_(ib, ix)] + (1 - tb) * tx * w[np.ix_(ib, ix + 1)]
            + tb * (1 - tx) * w[np.ix_(ib + 1, ix)] + tb * tx * w[np.ix_(ib + 1, ix + 1)])
    bild = np.zeros((nb, nx, 4), np.uint8)
    bild[np.isnan(fein)] = OHNE_DATEN
    for grenze, farbe, _n in STUFEN[r.art]:
        c = QColor(farbe)
        bild[np.nan_to_num(fein, nan=-1e9) >= grenze] = (c.red(), c.green(), c.blue(), DECKKRAFT)
    return bild, QRectF(x0, b0, x1 - x0, b1 - b0)


class AusbreitungsAnsicht(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.raster: dict[str, ab.Raster] = {}
        self._geladen: dict[str, float] = {}             # Karte → Zeit des letzten Versuchs
        self._laeuft: set[str] = set()
        self._fehler: dict[str, str] = {}
        self._tropo_ort: tuple[float, float] | None = None   # Ort, für den das Troporaster geladen ist
        self.ort: tuple[float, float] | None = None
        self.band_hz = 14_074_000.0
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        self.auswahl = QComboBox()
        for k, text in KARTEN:
            self.auswahl.addItem(text, k)
        self.auswahl.setToolTip("Automatic: MUF on HF, aurora on 6 m and 4 m, tropo from 2 m up")
        self.auswahl.currentIndexChanged.connect(lambda _i: self._gewechselt())
        oben.addWidget(self.auswahl)
        self.vorschau = QComboBox()
        for h, text in VORSCHAU:
            self.vorschau.addItem(text, h)
        self.vorschau.currentIndexChanged.connect(lambda _i: self.zeigen())
        oben.addWidget(self.vorschau)
        self.neu = QPushButton("Update")
        self.neu.clicked.connect(lambda _c=False: self.laden(erzwingen=True))
        oben.addWidget(self.neu)
        oben.addStretch(1)
        lay.addLayout(oben)
        self.stand = QLabel("")
        self.stand.setWordWrap(True)
        lay.addWidget(self.stand)
        self.karte = Karte()
        self.bild = pg.ImageItem(axisOrder="row-major")
        self.bild.setZValue(-10)                         # unter Raster, Küsten und Station
        self.karte.addItem(self.bild)
        self.rand = pg.PlotDataItem(pen=pg.mkPen("#9fc1e0", width=1, style=Qt.PenStyle.DashLine))
        self.karte.addItem(self.rand)
        self.karte.scene().sigMouseMoved.connect(self._maus)
        lay.addWidget(self.karte, 1)
        self.legende = QLabel("")
        self.legende.setTextFormat(Qt.TextFormat.RichText)
        self.legende.setWordWrap(True)
        lay.addWidget(self.legende)
        self.zeiger = QLabel(" ")
        lay.addWidget(self.zeiger)
        self.erklaerung = QLabel("")
        self.erklaerung.setWordWrap(True)
        lay.addWidget(self.erklaerung)
        self.quelle = QLabel("")
        self.quelle.setTextFormat(Qt.TextFormat.RichText)
        self.quelle.setOpenExternalLinks(True)
        self.quelle.setWordWrap(True)
        lay.addWidget(self.quelle)
        self._holer = _Holer(self)
        self._holer.fertig.connect(self._angekommen)
        self._takt = QTimer(self)
        self._takt.timeout.connect(self.laden)
        self._takt.start(60_000)
        self._gewechselt()

    # --- Auswahl ---------------------------------------------------------------------------------------------------
    @property
    def art(self) -> str:
        k = self.auswahl.currentData()
        return ab.karte_fuer(self.band_hz) if k == "auto" else k

    def setze_frequenz(self, hz: float) -> None:
        alt, self.band_hz = self.art, float(hz)
        if self.art != alt:
            self._gewechselt()

    def setze_standort(self, lat: float, lon: float) -> None:
        if self.ort == (lat, lon):
            return
        self.ort = (lat, lon)
        self.karte.setze_station(lat, lon)
        self._gewechselt()

    def _gewechselt(self) -> None:
        self.vorschau.setVisible(self.art == "tropo")
        self.zeiger.setText(" ")
        self._ausschnitt()
        self.zeigen()
        self.laden()

    def _ausschnitt(self) -> None:
        if self.art == "muf" or self.ort is None:
            a = ((-180.0, 180.0), (-80.0, 85.0))
        elif self.art == "aurora":
            lat, lon = self.ort
            a = ((lon - 60, lon + 60), (max(-90.0, lat - 15), 90.0) if lat >= 0 else (-90.0, min(90.0, lat + 15)))
        else:
            b, x = ab.tropo_orte(*self.ort)
            a = ((x[0], x[-1]), (b[0], b[-1]))
        self.karte._ausschnitt, self.karte._eigener_ausschnitt = a, False
        self.karte._einpassen()

    # --- Laden -----------------------------------------------------------------------------------------------------
    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.laden()

    def _faellig(self, art: str) -> bool:
        if art == "tropo" and self._tropo_ort is not None and self.ort is not None and \
                any(len(a) != len(b) or not np.allclose(a, b)
                    for a, b in zip(ab.tropo_orte(*self._tropo_ort), ab.tropo_orte(*self.ort))):
            return True                                  # Standort weit genug verlegt
        frist = ab.GUELTIG_S[art] if art not in self._fehler else ab.NACH_FEHLER_S[art]
        return time.monotonic() - self._geladen.get(art, -1e9) >= frist

    def laden(self, erzwingen: bool = False) -> None:
        """Karte laden, wenn der Reiter sichtbar und der Stand veraltet ist. Auch der Knopf lädt höchstens einmal je
        Minute, Tropo höchstens alle 15 Minuten (Abfragegrenze von Open-Meteo)."""
        art = self.art
        if not self.isVisible() or art in self._laeuft:
            return
        if art == "tropo" and self.ort is None:
            self.zeigen()
            return
        if not self._faellig(art):
            alter = time.monotonic() - self._geladen.get(art, -1e9)
            if not erzwingen or alter < (900.0 if art == "tropo" and art not in self._fehler else 60.0):
                if erzwingen:
                    self.stand.setText(self._stand_text() + " – already up to date")
                return
        self._laeuft.add(art)
        self._geladen[art] = time.monotonic()
        if art == "tropo":
            ort = self._tropo_ort = self.ort
            self._holer.starten(art, lambda: ab.tropo(*ort))
        else:
            self._holer.starten(art, ab.muf if art == "muf" else ab.aurora)
        self.zeigen()

    def _angekommen(self, art: str, erg: object) -> None:
        self._laeuft.discard(art)
        if isinstance(erg, Exception):
            self._fehler[art] = str(erg) or type(erg).__name__
        else:
            self._fehler.pop(art, None)
            self.raster[art] = erg
        self.zeigen()
        self.laden()                                     # Karte oder Standort inzwischen gewechselt?

    # --- Anzeige ---------------------------------------------------------------------------------------------------
    def _index(self, r: ab.Raster) -> int:
        return r.index(time.time() + 3600.0 * (self.vorschau.currentData() or 0)) if r.art == "tropo" else 0

    def _wert_text(self, r: ab.Raster, w: float | None) -> str:
        if w is None:
            return "no data"
        if r.art == "tropo":
            return f"{ab.tropo_stufe(w)} ({w:.0f} N/km)"
        if r.art == "muf":
            band = ab.hoechstes_band(w)
            return f"MUF {w:.1f} MHz" + (f", open up to {band}" if band else "")
        return f"aurora {w:.0f} of 100"

    def _stand_text(self) -> str:
        art, r = self.art, self.raster.get(self.art)
        if art == "tropo" and self.ort is None:
            return "Enter your locator under Settings → Station to see the tropo map."
        if r is None:
            if art in self._fehler:
                return f"Map could not be loaded: {self._fehler[art]}"
            return "Loading …" if art in self._laeuft else "Not loaded yet"
        i = self._index(r)
        teile = [time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(r.zeiten[i]))]
        if self.ort is not None:
            teile.append(f"{'hop centred on your location' if art == 'muf' else 'your location'}: {self._wert_text(r, r.wert(*self.ort, i))}")
        kp = r.zusatz.get("kp")
        if kp:
            teile.append(f"Kp {kp[0]:.1f}: {ab.kp_hinweis(kp[0])}")
        if art in self._laeuft:
            teile.append("loading …")
        elif art in self._fehler:
            teile.append(f"update failed: {self._fehler[art]}")
        return " · ".join(teile)

    def zeigen(self) -> None:
        art, r = self.art, self.raster.get(self.art)
        self.stand.setText(self._stand_text())
        self.erklaerung.setText(ERKLAERUNG[art])
        self.quelle.setText(QUELLEN[art])
        titel = {"tropo": "Tropo", "muf": "Open up to", "aurora": "Aurora from"}[art]
        self.legende.setText(f"{titel}: " + " ".join(
            '<span style="background-color:{}; color:{}">'.format(*legendenfarbe(f))
            + f"&nbsp;{n.replace(' ', '&nbsp;')}&nbsp;</span>" for _g, f, n in STUFEN[art])
            + (" · grey: no data (high mountains)" if art == "tropo" else ""))
        if r is None:
            self.bild.hide()
            self.rand.hide()
            return
        bild, lage = faerben(r, self._index(r), {"tropo": 30, "muf": 10, "aurora": 2}[art])
        self.bild.setImage(bild, levels=(0, 255))
        self.bild.setRect(lage)
        self.bild.show()
        self.rand.setData([lage.left(), lage.right(), lage.right(), lage.left(), lage.left()],
                          [lage.top(), lage.top(), lage.bottom(), lage.bottom(), lage.top()])
        self.rand.setVisible(art == "tropo")            # außerhalb gibt es keine Daten (nicht „normal“)

    def _maus(self, pos) -> None:
        r = self.raster.get(self.art)
        vb = self.karte.getPlotItem().getViewBox()
        if r is None or not vb.sceneBoundingRect().contains(pos):
            return
        p = vb.mapSceneToView(pos)
        lat, lon = float(p.y()), float(p.x())
        if not (-90 < lat < 90 and -180 <= lon < 180):
            self.zeiger.setText(" ")
            return
        self.zeiger.setText(f"Pointer {latlon_to_maidenhead(lat, lon, 4)}: "
                            + self._wert_text(r, r.wert(lat, lon, self._index(r))))


class AusbreitungsFenster(QWidget):
    """Rahmen für die Ansicht, wenn die Betriebsart keinen Reiter „Propagation“ hat."""

    geschlossen = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Propagation maps")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.resize(900, 700)

    def closeEvent(self, e) -> None:  # noqa: N802
        super().closeEvent(e)
        self.hide()
        self.geschlossen.emit()
