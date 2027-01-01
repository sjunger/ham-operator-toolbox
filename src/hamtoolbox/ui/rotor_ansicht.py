"""Fenster „Rotor“: Antenne über die gemeinsame Rotorverbindung (`RotorDienst`, Hamlib rotctld) drehen –
Kompassrose mit Ist- und Zielrichtung (Klick setzt das Ziel), Azimut/Elevation eingeben, zur Gegenstation (kurzer oder
langer Weg), Stopp und Parken; „Rotor folgt dem QSO“. Eingerichtet wird der Rotor in Einstellungen → Geräte.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)


def peilung(eigen_loc: str, dx_loc: str) -> tuple[float, float, float] | None:
    """(kurzer Weg °, langer Weg °, Entfernung km) vom eigenen zum DX-Locator, sonst None."""
    from hamtoolbox.himmel.flugscatter import entfernung_m, richtung
    from hamtoolbox.modi.packet.aprs import locator_mitte
    try:
        la1, lo1 = locator_mitte(eigen_loc)
        la2, lo2 = locator_mitte(dx_loc)
    except (ValueError, IndexError):
        return None
    kurz = richtung(la1, lo1, la2, lo2)
    return kurz, (kurz + 180) % 360, entfernung_m(la1, lo1, la2, lo2) / 1000


def richtung_zu(eigen_loc: str, locator: str = "", gebiet=None) -> tuple[float, float, float, str] | None:
    """(kurzer Weg °, langer Weg °, Entfernung km, Quelle): aus dem Locator der Station, sonst aus der Mitte ihres
    DXCC-Gebiets (cty.dat, `laender.Gebiet`). None, wenn weder das eine noch das andere bekannt ist."""
    if len(locator.strip()) >= 4:
        w = peilung(eigen_loc, locator)
        if w:
            return (*w, "Locator")
    if gebiet is not None and (gebiet.breite or gebiet.laenge):
        from hamtoolbox.himmel.flugscatter import entfernung_m, richtung
        from hamtoolbox.modi.packet.aprs import locator_mitte
        try:
            la, lo = locator_mitte(eigen_loc)
        except (ValueError, IndexError):
            return None
        kurz = richtung(la, lo, gebiet.breite, gebiet.laenge)
        return kurz, (kurz + 180) % 360, entfernung_m(la, lo, gebiet.breite, gebiet.laenge) / 1000, \
            f"center of {gebiet.name}"
    return None


class Kompassrose(QWidget):
    """Rose mit Nordrichtung oben: grün = Rotor, gelb gestrichelt = Ziel, blau = Gegenstation (kurzer Weg)."""
    gewaehlt = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self.ist: float | None = None
        self.ziel: float | None = None
        self.dx: float | None = None
        self.setToolTip("Click: choose target direction")

    def _geometrie(self) -> tuple[QPointF, float]:
        r = min(self.width(), self.height()) / 2 - 22
        return QPointF(self.width() / 2, self.height() / 2), r

    def _punkt(self, m: QPointF, r: float, az: float) -> QPointF:
        w = math.radians(az)
        return QPointF(m.x() + r * math.sin(w), m.y() - r * math.cos(w))

    def paintEvent(self, _e) -> None:  # noqa: N802 (Qt-API)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m, r = self._geometrie()
        p.setPen(QPen(self.palette().mid().color(), 1.5))
        p.drawEllipse(m, r, r)
        p.setPen(QPen(self.palette().text().color(), 1))
        schrift = QFont(self.font())
        schrift.setBold(True)
        p.setFont(schrift)
        for az in range(0, 360, 10):
            lang = 10 if az % 30 == 0 else 4
            p.drawLine(self._punkt(m, r, az), self._punkt(m, r - lang, az))
        for az, t in ((0, "N"), (90, "E"), (180, "S"), (270, "W")):
            q = self._punkt(m, r + 12, az)
            p.drawText(QRectF(q.x() - 10, q.y() - 9, 20, 18), Qt.AlignmentFlag.AlignCenter, t)
        if self.dx is not None:
            p.setPen(QPen(QColor("#1e88e5"), 2))
            p.drawLine(self._punkt(m, r - 14, self.dx), self._punkt(m, r, self.dx))
        if self.ziel is not None:
            p.setPen(QPen(QColor("#f9a825"), 2, Qt.PenStyle.DashLine))
            p.drawLine(m, self._punkt(m, r - 4, self.ziel))
        if self.ist is not None:
            stift = QPen(QColor("#2e7d32"), 4)
            stift.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(stift)
            p.drawLine(m, self._punkt(m, r - 8, self.ist))
        p.end()

    def mousePressEvent(self, e) -> None:  # noqa: N802 (Qt-API)
        m, _r = self._geometrie()
        dx, dy = e.position().x() - m.x(), e.position().y() - m.y()
        if dx or dy:
            self.gewaehlt.emit(round((math.degrees(math.atan2(dx, -dy)) + 360) % 360))


class RotorFenster(QWidget):
    def __init__(self, einst, dienst, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.e = einst                               # konfiguration.RotorEinstellung
        self.dienst = dienst                         # rotor_dienst.RotorDienst
        self.setWindowTitle("Rotator")
        self.eigen_loc = ""
        self.dx_ruf = self.dx_loc = ""
        lay = QVBoxLayout(self)
        self.zustand = QLabel("not connected")
        self.zustand.setStyleSheet("color: gray")
        self.zustand.setToolTip("Set up the rotator: Settings → Devices → Rotator")
        lay.addWidget(self.zustand)

        mitte = QHBoxLayout()
        self.rose = Kompassrose()
        self.rose.gewaehlt.connect(self._rose_gewaehlt)
        mitte.addWidget(self.rose, 3)
        rechts = QVBoxLayout()
        self.anzeige = QLabel("Az –  El –")
        self.anzeige.setStyleSheet("font-size: 28px; font-weight: bold")
        rechts.addWidget(self.anzeige)
        ziel = QGroupBox("Target")
        zf = QFormLayout(ziel)
        self.ziel_az = QDoubleSpinBox()
        self.ziel_az.setRange(0, 359.9)
        self.ziel_az.setDecimals(0)
        self.ziel_az.setSuffix("°")
        self.ziel_az.setWrapping(True)
        self.ziel_el = QDoubleSpinBox()
        self.ziel_el.setRange(0, 90)
        self.ziel_el.setDecimals(0)
        self.ziel_el.setSuffix("°")
        zf.addRow("Azimuth", self.ziel_az)
        zf.addRow("Elevation", self.ziel_el)
        knoepfe = QHBoxLayout()
        self.drehen = QPushButton("Turn")
        self.stopp = QPushButton("Stop")
        self.parken = QPushButton("Park")
        for k in (self.drehen, self.stopp, self.parken):
            knoepfe.addWidget(k)
        zf.addRow(knoepfe)
        rechts.addWidget(ziel)
        gegen = QGroupBox("DX station")
        gv = QVBoxLayout(gegen)
        self.gegen_text = QLabel("No DX locator (DX Call and Grid in the controls)")
        self.gegen_text.setWordWrap(True)
        gv.addWidget(self.gegen_text)
        gk = QHBoxLayout()
        self.kurz = QPushButton("Short path")
        self.lang = QPushButton("Long path")
        gk.addWidget(self.kurz)
        gk.addWidget(self.lang)
        gv.addLayout(gk)
        self.folgen = QCheckBox("Rotator follows the QSO")
        self.folgen.setToolTip("When a DX station with a locator is taken over (e.g. double-click in Band Activity), "
                               "the rotator turns to the short path.")
        self.folgen.setChecked(self.e.folgt_qso)
        self.folgen.toggled.connect(lambda an: setattr(self.e, "folgt_qso", an))
        gv.addWidget(self.folgen)
        rechts.addWidget(gegen)
        rechts.addStretch(1)
        mitte.addLayout(rechts, 2)
        lay.addLayout(mitte, 1)

        self.dienst.stand.connect(self._zeige_stand)
        self.drehen.clicked.connect(lambda: self._fahren(self.ziel_az.value(), self.ziel_el.value()))
        self.stopp.clicked.connect(self.dienst.stopp)
        self.parken.clicked.connect(lambda: self.dienst.parken(self.e.park_az, self.e.park_el))
        self.kurz.clicked.connect(lambda: self._zur_gegenstation(lang=False))
        self.lang.clicked.connect(lambda: self._zur_gegenstation(lang=True))
        self.aktualisieren()
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    # --- Gegenstation ------------------------------------------------------------------------------------------
    def setze_gegenstation(self, eigen_loc: str, dx_ruf: str, dx_loc: str) -> None:
        self.eigen_loc, self.dx_ruf, self.dx_loc = eigen_loc.strip(), dx_ruf.strip().upper(), dx_loc.strip()
        w = peilung(self.eigen_loc, self.dx_loc) if self.eigen_loc and len(self.dx_loc) >= 4 else None
        self.rose.dx = w[0] if w else None
        if w:
            self.gegen_text.setText(f"{self.dx_ruf or 'DX'} {self.dx_loc.upper()} – {w[2]:.0f} km, "
                                    f"short path {w[0]:.0f}°, long path {w[1]:.0f}°")
        else:
            self.gegen_text.setText("No DX locator (DX Call and Grid in the controls)"
                                    if self.eigen_loc else "Own locator missing (Settings → Station)")
        self.aktualisieren()

    def _zur_gegenstation(self, lang: bool) -> None:
        w = peilung(self.eigen_loc, self.dx_loc)
        if w:
            self._fahren(w[1] if lang else w[0], 0.0)

    # --- Befehle -----------------------------------------------------------------------------------------------
    def _rose_gewaehlt(self, az: float) -> None:
        self.ziel_az.setValue(az)
        if self.dienst.verbunden:
            self._fahren(az, self.ziel_el.value())

    def _fahren(self, az: float, el: float) -> None:
        self.zeige_ziel(az, el)
        self.dienst.fahren(az % 360, el)

    def zeige_ziel(self, az: float, el: float = 0.0) -> None:
        self.ziel_az.setValue(az % 360)
        self.ziel_el.setValue(el)
        self.rose.ziel = az % 360
        self.rose.update()

    def aktualisieren(self) -> None:
        an = self.dienst.verbunden
        for k in (self.drehen, self.stopp, self.parken):
            k.setEnabled(an)
        w = an and peilung(self.eigen_loc, self.dx_loc) is not None
        self.kurz.setEnabled(w)
        self.lang.setEnabled(w)
        self.zustand.setText(self.dienst.text if an else "not connected – Settings → Devices → Rotator")
        if not an:
            self.rose.ist = None
            self.anzeige.setText("Az –  El –")
            self.rose.update()

    def _zeige_stand(self, az, el, _text: str) -> None:
        self.zustand.setText(self.dienst.text)
        if az is None:
            return
        self.rose.ist = az
        self.rose.update()
        self.anzeige.setText(f"Az {az:.0f}°  El {el:.0f}°")
