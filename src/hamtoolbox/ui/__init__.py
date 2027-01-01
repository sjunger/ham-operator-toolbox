"""Oberfläche: ein Fenster, angelehnt an WSJT-X."""


def festbreit_familie() -> str:
    """Festbreitenschrift für Tabellen, Empfangstexte und die Frequenzanzeige: Menlo auf dem Mac, sonst die des
    Systems (Windows Consolas, Linux z. B. DejaVu Sans Mono) – „Menlo“ fehlt dort, die Ersatzschrift wäre
    meist nicht festbreit und verschöbe Spalten."""
    import sys
    if sys.platform == "darwin":
        return "Menlo"
    from PySide6.QtGui import QFontDatabase
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()


def festbreit(schrift):
    """Kopie von `schrift` in der Festbreitenschrift (Größe bleibt)."""
    from PySide6.QtGui import QFont
    f = QFont(schrift)
    f.setFamily(festbreit_familie())
    f.setStyleHint(QFont.StyleHint.Monospace)
    return f


def hinterlegen(item, farbe: str) -> None:
    """Tabellenzeile dunkel hinterlegen, Schrift weiß – sonst steht in der hellen Ansicht Schwarz auf Dunkel."""
    from PySide6.QtGui import QColor
    item.setBackground(QColor(farbe))
    item.setForeground(QColor("#ffffff"))


def formulare_ausrichten(wurzel) -> None:
    """Formulare links ausrichten und Eingabefelder mitwachsen lassen. Auf macOS setzt Qt QFormLayout sonst
    zentriert und mit fester Feldbreite – die Bedienung stünde schmal in der Mitte breiter Fenster."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFormLayout
    for f in wurzel.findChildren(QFormLayout):
        f.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)


def _teiler_klassen():
    """Trennleiste mit drei gut sichtbaren Griffpunkten (statt des einzelnen Punkts von macOS)."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtWidgets import QSplitter, QSplitterHandle

    class Griff(QSplitterHandle):
        def paintEvent(self, _e) -> None:  # noqa: N802
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            farbe = QColor(self.palette().text().color())
            farbe.setAlpha(200 if self.underMouse() else 130)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(farbe)
            c = QPointF(self.width() / 2, self.height() / 2)
            waagerecht = self.orientation() == Qt.Orientation.Vertical     # Leiste liegt quer
            for k in (-1, 0, 1):
                d = QPointF(k * 7, 0) if waagerecht else QPointF(0, k * 7)
                p.drawEllipse(c + d, 1.8, 1.8)
            p.end()

        def enterEvent(self, e) -> None:  # noqa: N802
            self.update()
            super().enterEvent(e)

        def leaveEvent(self, e) -> None:  # noqa: N802
            self.update()
            super().leaveEvent(e)

    class Teiler(QSplitter):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.setHandleWidth(9)

        def createHandle(self):  # noqa: N802
            return Griff(self.orientation(), self)

    return Teiler


Teiler = _teiler_klassen()


def tabellen_menue(tabelle, ansicht, eintrag, vorne=None) -> None:
    """Rechtsklickmenü für eine Tabelle: `eintrag(zeile)` → (Rufzeichen, Locator) oder None; `vorne(menue, zeile)`
    setzt eigene Einträge davor; `ansicht.menue_zusatz(menue, ruf, locator)` hängt weitere an (Rotor). Ein leeres
    Menü erscheint nicht."""
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtWidgets import QMenu

    def zeigen(pos) -> None:
        it = tabelle.itemAt(pos)
        if it is None:
            return
        z = it.row()
        m = QMenu(tabelle)
        if vorne is not None:
            vorne(m, z)
        e = eintrag(z)
        if e and getattr(ansicht, "menue_zusatz", None) is not None:
            ansicht.menue_zusatz(m, *e)
        if not m.isEmpty():
            m.exec(tabelle.viewport().mapToGlobal(pos))
    tabelle.setContextMenuPolicy(_Qt.ContextMenuPolicy.CustomContextMenu)
    tabelle.customContextMenuRequested.connect(zeigen)
