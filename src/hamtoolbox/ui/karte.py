"""Offline-Weltkarte (Natural-Earth-Küstenlinien im Paket, keine Kachelserver) mit Maidenhead-Raster,
eigenem Standort und gehörten Stationen (Rufzeichen, Locator, Entfernung, Richtung).
Grundlage: Karte aus SatSDR.
"""

from __future__ import annotations

import json
import time
from functools import lru_cache
from importlib import resources

import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QColor

from hamtoolbox.dienste.standort import entfernung_richtung, maidenhead_to_latlon

FARBEN = {
    "dunkel": {"hintergrund": "#0e2238", "kueste": "#7fa7c9", "raster": "#1f3a57", "text": "#9fc1e0"},
    "hell": {"hintergrund": "#eaf2fa", "kueste": "#2f5d8a", "raster": "#c8d7e6", "text": "#2f4a66"},
}
STATION = "#ff6b6b"
GEHOERT = "#ffc94a"
MAX_ALTER_S = 30 * 60.0


@lru_cache(maxsize=1)
def kuestenlinien() -> tuple[np.ndarray, np.ndarray]:
    text = resources.files("hamtoolbox.data").joinpath("coastlines.json").read_text(encoding="utf-8")
    xs, ys = [], []
    for linie in json.loads(text)["lines"]:
        a = np.asarray(linie, dtype=float)
        xs.extend([a[:, 0], [np.nan]])
        ys.extend([a[:, 1], [np.nan]])
    return np.concatenate(xs), np.concatenate(ys)


class Karte(pg.PlotWidget):
    def __init__(self, parent=None, dunkel: bool = True):
        f = FARBEN["dunkel" if dunkel else "hell"]
        super().__init__(parent, background=f["hintergrund"])
        self.setMenuEnabled(False)
        self.setAspectLocked(True)
        self.setMouseEnabled(x=True, y=True)
        for achse in ("left", "bottom"):
            self.getAxis(achse).setPen(f["raster"])
            self.getAxis(achse).setTextPen(f["text"])
        self.getAxis("bottom").setTicks([[(v, f"{v}°") for v in range(-180, 181, 40)]])
        self.getAxis("left").setTicks([[(v, f"{v}°") for v in range(-90, 91, 30)]])
        # Maidenhead-Felder: 20° × 10°
        gx, gy = [], []
        for lon in range(-180, 181, 20):
            gx += [lon, lon, np.nan]
            gy += [-90, 90, np.nan]
        for lat in range(-90, 91, 10):
            gx += [-180, 180, np.nan]
            gy += [lat, lat, np.nan]
        self.addItem(pg.PlotDataItem(gx, gy, pen=pg.mkPen(f["raster"], width=1), connect="finite"))
        for i, lon in enumerate(range(-180, 180, 20)):
            for j, lat in enumerate(range(-90, 90, 10)):
                t = pg.TextItem(chr(65 + i) + chr(65 + j), color=QColor(f["raster"]).lighter(140), anchor=(0.5, 0.5))
                t.setPos(lon + 10, lat + 5)
                self.addItem(t)
        x, y = kuestenlinien()
        self.addItem(pg.PlotDataItem(x, y, pen=pg.mkPen(f["kueste"], width=1), connect="finite"))
        self.linien = pg.PlotDataItem(pen=pg.mkPen(QColor(GEHOERT).darker(150), width=1), connect="finite")
        self.addItem(self.linien)
        self.station_punkt = pg.ScatterPlotItem(size=10, brush=STATION, pen=pg.mkPen("w"), symbol="t1")
        self.addItem(self.station_punkt)
        self.gehoert_punkte = pg.ScatterPlotItem(size=7, pen=pg.mkPen("w", width=0.6), symbol="o")
        self.addItem(self.gehoert_punkte)
        self._beschriftungen: list[pg.TextItem] = []
        self.station: tuple[float, float] | None = None
        self.gehoert: dict[str, tuple[str, float, float, float]] = {}  # Ruf → (Locator, lat, lon, Zeit)
        # Ausschnitt, der bei jeder Größenänderung ganz sichtbar eingepasst wird, bis der Nutzer selbst verschiebt
        self._ausschnitt = ((-180.0, 180.0), (-90.0, 90.0))
        self._eigener_ausschnitt = False
        vb = self.getPlotItem().getViewBox()
        vb.sigRangeChangedManually.connect(lambda *_: setattr(self, "_eigener_ausschnitt", True))
        self._einpassen()

    def _einpassen(self) -> None:
        x, y = self._ausschnitt
        self.getPlotItem().getViewBox().setRange(xRange=x, yRange=y, padding=0.02)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if "_ausschnitt" in self.__dict__ and not self._eigener_ausschnitt:   # pyqtgraph ruft schon im Aufbau
            self._einpassen()

    def station_bei(self, pos, radius_px: float = 12.0) -> tuple[str, str] | None:
        """Gehörte Station nahe der Fensterposition `pos` (Pixel) → (Rufzeichen, Locator) oder None."""
        from PySide6.QtCore import QPointF
        vb = self.getPlotItem().getViewBox()
        beste, abstand = None, radius_px
        for ruf, (loc, lat, lon, _t) in self.gehoert.items():
            p = self.mapFromScene(vb.mapViewToScene(QPointF(lon, lat)))
            d = ((p.x() - pos.x()) ** 2 + (p.y() - pos.y()) ** 2) ** 0.5
            if d <= abstand:
                beste, abstand = (ruf, loc), d
        return beste

    def mousePressEvent(self, e) -> None:  # noqa: N802
        """Rechtsklick auf eine gehörte Station: Kontextmenü (z. B. „Antenne drehen“), sonst wie pyqtgraph."""
        from PySide6.QtCore import Qt
        zusatz = getattr(self, "menue_zusatz", None)
        if e.button() == Qt.MouseButton.RightButton and zusatz is not None:
            st = self.station_bei(e.position())
            if st is not None:
                from PySide6.QtWidgets import QMenu
                m = QMenu(self)
                zusatz(m, *st)
                if not m.isEmpty():
                    m.exec(e.globalPosition().toPoint())
                e.accept()
                return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        """Doppelklick: zurück zum eingepassten Ausschnitt um die eigene Station."""
        self._eigener_ausschnitt = False
        self._einpassen()

    def setze_station(self, lat: float, lon: float) -> None:
        self.station = (lat, lon)
        self.station_punkt.setData([lon], [lat])
        self._ausschnitt = ((lon - 40, lon + 40), (lat - 25, lat + 25))
        self._eigener_ausschnitt = False
        self._einpassen()

    def melde_station(self, rufzeichen: str, locator: str, t: float | None = None) -> tuple[float, float] | None:
        """Gehörte Station eintragen; Rückgabe (Entfernung km, Richtung °) zum eigenen Standort."""
        try:
            lat, lon = maidenhead_to_latlon(locator)
        except ValueError:
            return None
        self.gehoert[rufzeichen] = (locator, lat, lon, t or time.time())
        self.aktualisieren()
        if self.station:
            return entfernung_richtung(self.station[0], self.station[1], lat, lon)
        return None

    def aktualisieren(self, jetzt: float | None = None) -> None:
        jetzt = jetzt or time.time()
        self.gehoert = {k: v for k, v in self.gehoert.items() if jetzt - v[3] <= MAX_ALTER_S}
        for b in self._beschriftungen:
            self.removeItem(b)
        self._beschriftungen = []
        punkte, lx, ly = [], [], []
        for ruf, (loc, lat, lon, t) in self.gehoert.items():
            alpha = int(255 * max(0.3, 1 - (jetzt - t) / MAX_ALTER_S))
            c = QColor(GEHOERT)
            c.setAlpha(alpha)
            punkte.append({"pos": (lon, lat), "brush": pg.mkBrush(c)})
            text = pg.TextItem(ruf, color=(255, 255, 255, alpha), anchor=(0, 1))
            text.setPos(lon, lat)
            self.addItem(text)
            self._beschriftungen.append(text)
            if self.station:
                lx += [self.station[1], lon, np.nan]
                ly += [self.station[0], lat, np.nan]
        self.gehoert_punkte.setData(punkte)
        self.linien.setData(lx, ly)
