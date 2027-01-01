"""Zeichenflächen für die Ausbreitungsplanung: Himmelsrundblick (Radianten, Ring der Meteorspuren, Apex, Mond,
Sonne, Sternbilder, Antennenkeule am Horizont) und Antennenkompass (Dichterose, Keule, Empfehlung).
Rechnungen in `hamtoolbox.himmel` (wie meteor-scatter.j-lab.io)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from hamtoolbox.himmel import astro, meteor

HIMMEL = [(10, "#4a86c8", "#c3d9ee"), (2, "#33619e", "#e8b47f"), (-4, "#182a52", "#c47546"),
          (-9, "#0b1530", "#4a3d55"), (-14, "#060c1f", "#1a2440"), (-18, "#030509", "#0d1424")]


def _mischen(a: str, b: str, t: float) -> QColor:
    ca, cb = QColor(a), QColor(b)
    return QColor(int(ca.red() + (cb.red() - ca.red()) * t), int(ca.green() + (cb.green() - ca.green()) * t),
                  int(ca.blue() + (cb.blue() - ca.blue()) * t))


def _himmelsfarben(sonne_alt: float) -> tuple[QColor, QColor]:
    if sonne_alt >= HIMMEL[0][0]:
        return QColor(HIMMEL[0][1]), QColor(HIMMEL[0][2])
    if sonne_alt <= HIMMEL[-1][0]:
        return QColor(HIMMEL[-1][1]), QColor(HIMMEL[-1][2])
    for (a0, z0, h0), (a1, z1, h1) in zip(HIMMEL, HIMMEL[1:]):
        if a1 <= sonne_alt <= a0:
            t = (a0 - sonne_alt) / (a0 - a1)
            return _mischen(z0, z1, t), _mischen(h0, h1, t)
    return QColor(HIMMEL[0][1]), QColor(HIMMEL[0][2])


class Himmelsansicht(QWidget):
    """Rundblick 360° × 0–90°: Mitte = Blickrichtung (Antennenrichtung), Ziehen dreht den Blick."""

    blick_geaendert = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(380, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.lage: meteor.Lage | None = None
        self.sternbilder: list = []
        self.blick = 180.0
        self.antenne = 180.0
        self.hpbw = 52.0
        self.ueberlagerungen = {"ring": True, "sternbilder": True, "raster": True, "keule": True}
        self._zug: tuple[float, float] | None = None

    # Projektion: 1 Grad = ppd Pixel, Mitte = Blick
    def _ppd(self) -> float:
        return max(2.0, min(self.width() / 200.0, (self.height() - 30) / 95.0))

    def _x(self, az: float) -> float:
        return self.width() / 2 + astro.wrap180(az - self.blick) * self._ppd()

    def _y(self, alt: float) -> float:
        return self.height() - 26 - alt * self._ppd()

    def _beschriften(self, p: QPainter, x: float, y: float, abstand: float, text: str) -> None:
        """Rechts neben den Punkt schreiben, am rechten Rand links davon."""
        b = p.fontMetrics().horizontalAdvance(text)
        passt = x + abstand + b <= self.width() or x > self.width()
        p.drawText(QPointF(x + abstand if passt else x - abstand - b, y), text)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._zug = (e.position().x(), self.blick)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._zug:
            self.blick = astro.wrap360(self._zug[1] - (e.position().x() - self._zug[0]) / self._ppd())
            self.blick_geaendert.emit(self.blick)
            self.update()

    def mouseReleaseEvent(self, _e) -> None:  # noqa: N802
        self._zug = None

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        lg = self.lage
        zen, hor = _himmelsfarben(lg.sonne_alt if lg else -20)
        g = QLinearGradient(0, self._y(90), 0, self._y(0))
        g.setColorAt(0, zen)
        g.setColorAt(1, hor)
        p.fillRect(QRectF(0, 0, w, self._y(0)), g)
        p.fillRect(QRectF(0, self._y(0), w, h), QColor("#10161c"))
        ppd = self._ppd()
        klein = QFont(self.font())
        klein.setPointSize(max(8, klein.pointSize() - 2))
        p.setFont(klein)
        if self.ueberlagerungen["raster"]:
            p.setPen(QPen(QColor(255, 255, 255, 28), 1))
            for alt in range(0, 91, 15):
                p.drawLine(QPointF(0, self._y(alt)), QPointF(w, self._y(alt)))
            p.setPen(QColor(200, 215, 230, 150))
            for alt in range(15, 91, 15):
                p.drawText(QPointF(4, self._y(alt) - 2), f"{alt}°")
        # Himmelsrichtungen am Horizont
        p.setPen(QColor("#c8d6e8"))
        for az in range(0, 360, 15):
            x = self._x(az)
            if 0 <= x <= w:
                lang = az % 45 == 0
                p.drawLine(QPointF(x, self._y(0)), QPointF(x, self._y(0) + (8 if lang else 4)))
                if lang:
                    name = {0: "N", 45: "NE", 90: "E", 135: "SE", 180: "S", 225: "SW", 270: "W", 315: "NW"}[az]
                    p.drawText(QPointF(x - 8, h - 6), name)
        if lg is None:
            p.end()
            return
        lst, lat = lg.lst, lg.lat
        # Sternbilder
        if self.ueberlagerungen["sternbilder"] and lg.nacht > 0.2:
            p.setPen(QPen(QColor(170, 190, 230, int(90 * lg.nacht)), 1))
            for sb in self.sternbilder:
                pkt = [astro.aeq_zu_hor(s[0], s[1], lat, lst) for s in sb.get("s", [])]
                for i, j in sb.get("l", []):
                    (a1, h1), (a2, h2) = pkt[i], pkt[j]
                    if h1 > 0 and h2 > 0 and abs(astro.wrap180(a1 - a2)) < 60:
                        p.drawLine(QPointF(self._x(a1), self._y(h1)), QPointF(self._x(a2), self._y(h2)))
                p.setBrush(QColor(230, 235, 255, int(200 * lg.nacht)))
                for (a, hh), s in zip(pkt, sb.get("s", [])):
                    if hh > 0:
                        r = max(1.0, 3.2 - 0.6 * s[2])
                        p.drawEllipse(QPointF(self._x(a), self._y(hh)), r, r)
        # Ring der meisten nutzbaren Spuren (30–70° um den Radianten)
        if self.ueberlagerungen["ring"]:
            for s in lg.stroeme[:4]:
                if s.wirksam < 1.2:
                    continue
                farbe = QColor(s.strom.farbe)
                for phi in range(0, 360, 20):
                    az, alt = _punkt_um(s.az, s.alt, 50.0, phi)
                    if alt < 2:
                        continue
                    grad = QRadialGradient(QPointF(self._x(az), self._y(alt)), 22 * ppd)
                    c = QColor(farbe)
                    c.setAlpha(int(40 * min(1.0, s.wirksam / 40 + 0.3)))
                    grad.setColorAt(0, c)
                    grad.setColorAt(1, QColor(0, 0, 0, 0))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QBrush(grad))
                    p.drawEllipse(QPointF(self._x(az), self._y(alt)), 22 * ppd, 22 * ppd)
        # Antennenkeule am Horizont
        if self.ueberlagerungen["keule"]:
            x0, x1 = self._x(self.antenne - self.hpbw / 2), self._x(self.antenne + self.hpbw / 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(242, 165, 74, 70))
            if x0 < x1:
                p.drawRect(QRectF(x0, self._y(0) - 6, x1 - x0, 6))
            p.setPen(QPen(QColor("#f2a54a"), 2))
            xa = self._x(self.antenne)
            p.drawLine(QPointF(xa, self._y(0)), QPointF(xa, self._y(0) - 14))
        # Radianten
        for s in lg.stroeme:
            if s.alt < -25:
                continue
            x, y = self._x(s.az), self._y(max(s.alt, -5))
            c = QColor(s.strom.farbe)
            r = 4 + min(10.0, s.zhr / 15)
            p.setPen(QPen(c, 2))
            p.setBrush(QColor(c.red(), c.green(), c.blue(), 60))
            p.drawEllipse(QPointF(x, y), r, r)
            p.setPen(c)
            self._beschriften(p, x, y - 2, r + 3, f"{s.strom.code}  ZHR {s.zhr:.0f}"
                              + ("" if s.alt > 0 else " (below horizon)"))
        # Apex
        if lg.apex_alt > -5:
            x, y = self._x(lg.apex_az), self._y(lg.apex_alt)
            p.setPen(QPen(QColor("#ff9d7a"), 2))
            p.drawLine(QPointF(x - 9, y), QPointF(x + 9, y))
            p.drawLine(QPointF(x, y - 9), QPointF(x, y + 9))
            self._beschriften(p, x, y + 4, 11, "Apex")
        # Mond und Sonne
        if lg.mond_alt > -2:
            x, y = self._x(lg.mond_az), self._y(lg.mond_alt)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#e8e4d4"))
            p.drawEllipse(QPointF(x, y), 7, 7)
            p.setPen(QColor("#e8e4d4"))
            self._beschriften(p, x, y + 4, 10, f"Moon {lg.mond_beleuchtet:.0%}")
        if lg.sonne_alt > -2:
            x, y = self._x(lg.sonne_az), self._y(lg.sonne_alt)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffd166"))
            p.drawEllipse(QPointF(x, y), 9, 9)
        p.setPen(QColor("#dfe8f2"))
        p.drawText(QPointF(w - 230, 16), f"View {self.blick:.0f}° · antenna {self.antenne:.0f}°")
        p.end()


def _punkt_um(az: float, alt: float, abstand: float, phi: float) -> tuple[float, float]:
    """Punkt im Winkelabstand `abstand` um (az, alt), Richtung phi."""
    def vek(a: float, h: float):
        a, h = math.radians(a), math.radians(h)
        return [math.cos(h) * math.sin(a), math.cos(h) * math.cos(a), math.sin(h)]
    r = vek(az, alt)
    t = [1, 0, 0] if abs(r[2]) > 0.9 else [0, 0, 1]
    u1 = _norm(_kreuz(r, t))
    u2 = _kreuz(r, u1)
    th, cp, sp = math.radians(abstand), math.cos(math.radians(phi)), math.sin(math.radians(phi))
    v = [r[i] * math.cos(th) + (u1[i] * cp + u2[i] * sp) * math.sin(th) for i in range(3)]
    return astro.wrap360(math.degrees(math.atan2(v[0], v[1]))), math.degrees(math.asin(max(-1, min(1, v[2]))))


def _kreuz(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class Kompass(QWidget):
    """Antennenkompass: Dichterose der Meteorspuren, Keule, Empfehlung; Klick/Ziehen setzt die Richtung."""

    richtung_gewaehlt = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(280, 280)
        self.lage: meteor.Lage | None = None
        self.antenne = 180.0
        self.hpbw = 52.0
        self.ziel: float | None = None         # Richtung zur Gegenstation (Sked)
        self.punkte: list[tuple[float, float]] = []   # Sporadic-E: gehörte Stationen (Richtung, Anteil 0 … 1)
        self.oeffnung: float | None = None     # Sporadic-E: mittlere Richtung der Öffnung

    def _mitte(self) -> QPointF:
        return QPointF(self.width() / 2, (self.height() - 16) / 2)     # unten bleibt Platz für die Textzeile

    def _richtung(self, pos) -> float:
        c = self._mitte()
        return astro.wrap360(math.degrees(math.atan2(pos.x() - c.x(), -(pos.y() - c.y()))))

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self.richtung_gewaehlt.emit(self._richtung(e.position()))

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if e.buttons():
            self.richtung_gewaehlt.emit(self._richtung(e.position()))

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = self._mitte()
        r = min(w / 2, c.y()) - 22
        p.fillRect(self.rect(), QColor("#0f1a24"))
        p.setPen(QPen(QColor(150, 180, 220, 70), 1))
        p.drawEllipse(c, r, r)
        p.drawEllipse(c, r * 0.5, r * 0.5)

        def punkt(az: float, rr: float) -> QPointF:
            t = math.radians(az - 90)
            return QPointF(c.x() + math.cos(t) * rr, c.y() + math.sin(t) * rr)
        for az in range(0, 360, 10):
            lang = az % 90 == 0
            p.setPen(QPen(QColor(220, 235, 250, 160 if lang else 70), 1))
            p.drawLine(punkt(az, r), punkt(az, r - (10 if lang else 5)))
        p.setPen(QColor("#c8d6e8"))
        for az, n in ((0, "N"), (90, "E"), (180, "S"), (270, "W")):
            q = punkt(az, r + 12)
            p.drawText(QRectF(q.x() - 8, q.y() - 8, 16, 16), Qt.AlignmentFlag.AlignCenter, n)
        lg = self.lage
        if lg and lg.dichte:
            dmax = max(lg.dichte)
            pfad = QPainterPath()
            for i in range(181):
                az = (i % 180) * 2
                q = punkt(az, 14 + (r - 24) * lg.dichte[i % 180] / dmax)
                pfad.moveTo(q) if i == 0 else pfad.lineTo(q)
            p.setPen(QPen(QColor("#6ee7ff"), 1.5))
            p.setBrush(QColor(110, 231, 255, 40))
            p.drawPath(pfad)
            p.setPen(QPen(QColor("#5fd38d"), 2, Qt.PenStyle.DashLine))
            for az in (lg.beste_az, lg.beste_az + 180):
                p.drawLine(c, punkt(az, r))
        if self.oeffnung is not None:
            p.setPen(QPen(QColor("#5fd38d"), 2, Qt.PenStyle.DashLine))
            p.drawLine(c, punkt(self.oeffnung, r))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#d58cff"))
        for az, anteil in self.punkte:
            p.drawEllipse(punkt(az, 8 + (r - 12) * min(1.0, anteil)), 3.5, 3.5)
        # Keule
        keule = QPainterPath()
        for i in range(0, 361, 3):
            rr = (r - 4) * meteor.keule(i - self.antenne, self.hpbw)
            q = punkt(i, rr)
            keule.moveTo(q) if i == 0 else keule.lineTo(q)
        p.setPen(QPen(QColor("#f2a54a"), 2))
        p.setBrush(QColor(242, 165, 74, 50))
        p.drawPath(keule)
        if self.ziel is not None:
            p.setPen(QPen(QColor("#ff6b6b"), 2))
            p.drawLine(c, punkt(self.ziel, r))
        p.setPen(QColor("#e8f1f8"))
        p.drawText(QRectF(0, h - 18, w, 16), Qt.AlignmentFlag.AlignCenter,
                   f"Antenna {self.antenne:.0f}°" + (f" · recommendation {lg.beste_az:.0f}° / "
                                                     f"{astro.wrap360(lg.beste_az + 180):.0f}°" if lg else "")
                   + (f" · opening {self.oeffnung:.0f}°" if self.oeffnung is not None else ""))
        p.end()
