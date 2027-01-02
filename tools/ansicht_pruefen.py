"""Alle Arbeitsplätze in mehreren Fensterbreiten öffnen, abgeschnittene Texte suchen und Bildschirmfotos ablegen.

    python tools/ansicht_pruefen.py <Ausgabeordner> [Breite ...]

Mit eigenem HAMTOOLBOX_HOME starten. Kein Gerätezugriff, kein Netzabruf. Endet mit 1, wenn etwas abgeschnitten ist.
Die CI startet es unter Windows mit der echten Oberfläche (QT_QPA_PLATFORM=windows); ohne Bildschirm misst Qt dort Text
etwa doppelt so breit.
"""
import faulthandler
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
faulthandler.enable()
ziel = Path(sys.argv[1])
ziel.mkdir(parents=True, exist_ok=True)
breiten = [int(x) for x in sys.argv[2:]] or [1000, 1366]

from hamtoolbox.dienste import konfiguration  # noqa: E402
from hamtoolbox.ui.hauptfenster import Hauptfenster  # noqa: E402
from hamtoolbox.ui.umbruch import UmbruchZeile  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QFontInfo, QFontMetrics  # noqa: E402
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QHeaderView, QLabel,  # noqa: E402
                               QLineEdit, QPushButton, QRadioButton, QTabWidget, QWidget)

app = QApplication([])
i = QFontInfo(app.font())
s = app.primaryScreen()
print(f"Qt {app.platformName()}, Stil {app.style().objectName()}, Schrift {i.family()} {i.pixelSize()} px, "
      f"Textprobe {QFontMetrics(app.font()).horizontalAdvance('Offset (vs. tone + Doppler)')} px, "
      f"Bildschirm {s.size().width()}x{s.size().height()} Faktor {s.devicePixelRatio()}", flush=True)
e = konfiguration.Einstellungen()
e.station.rufzeichen, e.station.locator = "DO6SJR", "JO31jf"
e.sitzung.band = "20 m|FT8"
f = Hauptfenster(e, ntp_pruefen=False)
f._sitzung_speichern = False
f.regen.radar_laden = lambda: None
f.ausbreitung.laden = lambda erzwingen=False: None
f.flug.holen = lambda: None
f.show()


def mangel(w):
    aus = []
    for m in w.findChildren(QWidget):
        if not m.isVisible() or m.width() < 2 or type(m).__name__ in ("KurzLabel", "_Meldung"):
            continue
        b = m.fontMetrics().horizontalAdvance
        innen = isinstance(m.parentWidget(), (QAbstractSpinBox, QComboBox))
        if isinstance(m, QLabel):
            t = m.text()
            if not t or m.pixmap().width():
                continue
            ok = m.height() >= m.heightForWidth(m.width()) - 1 if m.wordWrap() else \
                m.width() >= m.sizeHint().width() - 1 and m.height() >= m.sizeHint().height() - 2
        elif isinstance(m, (QPushButton, QCheckBox, QRadioButton)):
            t = m.text()
            ok = m.width() >= m.sizeHint().width() - 2 or isinstance(m, QPushButton) and m.width() >= b(t) + 16
        elif isinstance(m, QComboBox):
            t = m.currentText()
            ok = m.width() >= b(t) + 30
        elif isinstance(m, QAbstractSpinBox):
            t = m.text()
            ok = m.lineEdit().width() >= b(t)
        elif isinstance(m, QLineEdit) and not innen:
            t = m.text() or m.placeholderText()
            ok = m.width() >= b(t) + 8
        else:
            continue
        if isinstance(m, (QPushButton, QComboBox, QAbstractSpinBox, QLineEdit)) and not innen:
            ok = ok and m.height() >= m.minimumSizeHint().height() - 2
        if not ok:
            aus.append((type(m).__name__, t[:45], m.size().toTuple(), m.sizeHint().toTuple()))
    for z in w.findChildren(UmbruchZeile):
        r = z.geometry()
        if z.parentWidget().isVisible() and r.width() > 0 and r.height() < z.heightForWidth(r.width()) - 1:
            aus.append(("UmbruchZeile", "", r.size().toTuple(), z.heightForWidth(r.width())))
    for k in w.findChildren(QHeaderView):
        if not k.isVisible() or k.orientation() != Qt.Orientation.Horizontal:
            continue
        for s in range(k.count()):
            t = str(k.model().headerData(s, Qt.Orientation.Horizontal) or "")
            if not k.isSectionHidden(s) and k.sectionSize(s) < k.fontMetrics().horizontalAdvance(t):
                aus.append(("Spalte", t, k.sectionSize(s), k.fontMetrics().horizontalAdvance(t)))
    return aus


def ueberstand(w):
    """Felder, die rechts aus ihrer Ansicht ragen (nichts soll waagerecht rollen)."""
    aus = []
    for m in w.findChildren(QWidget):
        if isinstance(m, (QLabel, QPushButton, QCheckBox, QRadioButton, QComboBox, QAbstractSpinBox, QLineEdit)) \
                and m.isVisible() and m.width() > 2 and (not hasattr(m, "text") or m.text()):
            if m.visibleRegion().boundingRect().right() < m.width() - 3 and not m.visibleRegion().isEmpty():
                aus.append(("rechts verdeckt", type(m).__name__, (m.text() if hasattr(m, "text") else m.currentText())[:45],
                            m.visibleRegion().boundingRect().right(), m.width()))
    return aus


def unterseiten(eltern, vorher, kennung, br):
    """Unterreiter einer Ansicht (EME, Meteor-Scatter …) durchgehen; Rückgabe: Zahl der Mängel."""
    n = 0
    for tw in [x for x in eltern.findChildren(QTabWidget) if x.isVisible()]:
        alt = tw.currentIndex()
        for j in range(tw.count()):
            if tw.isTabVisible(j):
                tw.setCurrentIndex(j)
                warten()
                neu = [x for x in mangel(eltern) + ueberstand(eltern) if x not in vorher]
                n += len(neu)
                if neu:
                    print(f"    Unterseite {tw.tabText(j)} {br} px: {neu}", flush=True)
                    f.grab().save(str(ziel / f"{kennung}_{tw.tabText(j).replace('/', '-')}_{br}.png"))
        tw.setCurrentIndex(alt)
        warten(2)
    return n


def warten(n=4):
    for _ in range(n):
        app.processEvents()


anzahl, gesehen = 0, set()
for m in [f.kopf.modus.itemText(k) for k in range(f.kopf.modus.count()) if f.kopf.modus.itemText(k).strip()]:
    f.kopf.modus.setCurrentText(m)
    warten()
    for br in breiten:
        f.resize(br, 720)
        warten()
        name = f._ap_name
        if (name, m in ("FT8", "MSK144", "Q65"), br) in gesehen and m not in ("MSK144", "Q65"):
            continue
        gesehen.add((name, m in ("FT8", "MSK144", "Q65"), br))
        r = mangel(f) + ueberstand(f)
        anzahl += len(r)
        zusatz = "" if f.width() == br else f" – NUR {f.width()} px möglich oder nötig"
        print(f"{m} ({name}) {br} px, Mindestbreite {f.minimumSizeHint().width()}{zusatz}: {r or 'gut'}", flush=True)
        f.grab().save(str(ziel / f"{m.replace('/', '-').replace(' ', '')}_{br}.png"))
        reiter = [f.reiter] if f.reiter.isVisible() else []
        reiter += [x for x in f.findChildren(QTabWidget) if x is not f.reiter and x.isVisible()]
        for tw in reiter:
            alt = tw.currentIndex()
            for j in range(tw.count()):
                if not tw.isTabVisible(j) or j == alt:
                    continue
                tw.setCurrentIndex(j)
                warten()
                r2 = [x for x in mangel(f) + ueberstand(f) if x not in r]
                anzahl += len(r2)
                titel = tw.tabText(j)
                if r2 or f.width() != br:
                    print(f"  Reiter {titel}: Fenster {f.width()} px {r2}", flush=True)
                if tw is f.reiter:
                    anzahl += unterseiten(tw.widget(j), r + r2, f"{m}_{titel}".replace("/", "-").replace(" ", ""), br)
                    f.grab().save(str(ziel / f"{m.replace('/', '-')}_{titel.replace('/', '-').replace(' ', '')}_{br}.png"))
            tw.setCurrentIndex(alt)
            warten(2)
print(f"Mängel: {anzahl}", flush=True)
f._beenden_ohne_frage = True                  # Ende wie im Programm: Fenster schließen, Ereignisschleife verlassen
QTimer.singleShot(0, f.close)
QTimer.singleShot(3000, app.quit)
app.exec()
print("Beendet", flush=True)
sys.exit(1 if anzahl else 0)
