"""Spektrum und Wasserfall: Breitbandansicht (ganzer Empfangsausschnitt) und Schmalbandansicht
(0 … 3 kHz ab Dial-Frequenz, wie der Decoder sie sieht). Marker für Dial, RX- und TX-Frequenz sowie
bekannte Störlinien. Ein Klick in die Schmalbandansicht setzt die RX-Frequenz.

Dekodierte Stationen erscheinen als Beschriftung an ihrer Frequenz (CQ grün, Anruf an mich rot) und wandern mit
dem Wasserfall nach unten; ein Doppelklick auf eine Beschriftung wählt die Station (wie in Band Activity).
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QLabel, QRadioButton, QSpinBox, QVBoxLayout,
                               QWidget)

from hamtoolbox.dsp.kanal import AUSGANG
from hamtoolbox.dsp.spektrum import Zeile
from hamtoolbox.ui.umbruch import UmbruchZeile, gruppe

FARBTABELLE = pg.colormap.get("inferno")
SCHMAL_FFT = 2048
SCHMAL_BIS_HZ = 5000.0


class _Bild:
    """Wasserfall als Ringpuffer → ImageItem (neueste Zeile oben)."""

    def __init__(self, plot: pg.PlotItem, zeilen: int):
        self.zeilen = zeilen
        self.daten: np.ndarray | None = None
        self.item = pg.ImageItem(axisOrder="row-major")
        self.item.setLookupTable(FARBTABELLE.getLookupTable(nPts=256))
        plot.addItem(self.item)
        self.pegel = (-110.0, -40.0)

    def zeile(self, db: np.ndarray, x0: float, x1: float) -> None:
        if self.daten is None or self.daten.shape[1] != len(db):
            self.daten = np.full((self.zeilen, len(db)), self.pegel[0], np.float32)
        self.daten = np.roll(self.daten, 1, axis=0)
        self.daten[0] = db
        self.item.setImage(self.daten, autoLevels=False, levels=self.pegel)
        self.item.setRect(x0, 0, x1 - x0, self.zeilen)


FARBEN = {"cq": "#5fd38d", "an_mich": "#ff6b6b", "wunsch": "#ffd24a", "dxped": "#d58cff", "neu": "#8fb0ff",
          "gearbeitet": "#8a8a8a", "": "#e8e8e8"}
#: Wer bei Platzmangel zuerst beschriftet wird
VORRANG = {a: i for i, a in enumerate(("an_mich", "wunsch", "dxped", "neu", "cq", "", "gearbeitet"))}
BESCHRIFTUNG_ZEILEN = 6                  # so viele Textzeilen darf eine Beschriftung nach unten ausweichen


class Ansicht(QWidget):
    """Spektrumkurve oben, Wasserfall unten, gemeinsame Frequenzachse."""

    geklickt = Signal(float, bool)  # x-Wert (Hz bzw. MHz je nach Ansicht), Umschalttaste gedrückt
    station_gewaehlt = Signal(object)   # Doppelklick auf eine Beschriftung: deren Daten (Dekodierung)
    station_rechtsklick = Signal(object, object)   # Rechtsklick auf eine Beschriftung: Daten, globale Position

    def __init__(self, x_name: str, zeilen: int, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.gl = pg.GraphicsLayoutWidget()
        self.gl.setBackground("#101418")
        lay.addWidget(self.gl)
        self.spek = self.gl.addPlot(row=0, col=0)
        self.spek.setMenuEnabled(False)
        self.spek.showGrid(x=True, y=True, alpha=0.2)
        self.spek.setLabel("left", "dBFS")
        self.kurve = self.spek.plot(pen=pg.mkPen("#7fd1ff", width=1))
        self.mittel = self.spek.plot(pen=pg.mkPen("#ffc94a", width=1))
        self.wf = self.gl.addPlot(row=1, col=0)
        self.wf.setMenuEnabled(False)
        self.wf.setLabel("bottom", x_name)
        self.wf.hideAxis("left")
        self.wf.setXLink(self.spek)
        self.wf.invertY(True)  # neueste Zeile oben
        self.gl.ci.layout.setRowStretchFactor(0, 1)
        self.gl.ci.layout.setRowStretchFactor(1, 3)
        self.bild = _Bild(self.wf, zeilen)
        self._mittel: np.ndarray | None = None
        self._x: np.ndarray | None = None
        self.marker: dict[str, pg.InfiniteLine] = {}
        self.beschriftungen: list[list] = []     # [TextItem, x, Zeile bei Erzeugung, Daten]
        self._zeilen_gesamt = 0
        self.wf.scene().sigMouseClicked.connect(self._klick)
        self._ordnen_takt = QTimer(self)                         # mehrere Dekodierungen: nur einmal ordnen
        self._ordnen_takt.setSingleShot(True)
        self._ordnen_takt.timeout.connect(self._beschriftungen_ordnen)
        for sig in (self.wf.vb.sigResized, self.wf.vb.sigRangeChanged):
            sig.connect(lambda *_a: self.beschriftungen and self._ordnen_takt.start(0))

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._flach_anpassen()

    def _flach_anpassen(self) -> None:
        """Sehr flach (kleines Fenster): nur die Frequenzen; Achsentitel, Pegel und RX/TX lägen übereinander."""
        hoch = self.height() >= 150
        self.wf.showLabel("bottom", hoch)
        self.spek.showLabel("left", hoch)
        self.spek.getAxis("left").setStyle(showValues=hoch)
        for linie in self.marker.values():
            if getattr(linie, "label", None) is not None:
                linie.label.setVisible(hoch)

    def setze_pegel(self, unten: float, oben: float, auto: bool = True) -> None:
        """Feste Pegel; mit `auto` folgt die Farbskala dem Rauschboden (Boden −10 dB … +50 dB)."""
        self.bild.pegel = (unten, oben)
        self.auto = auto
        self.spek.setYRange(unten - 10, oben + 10, padding=0)

    def _auto_pegel(self, db: np.ndarray) -> None:
        boden = float(np.median(db))
        if not hasattr(self, "_boden") or self._boden is None:
            self._boden = boden
        self._boden = 0.9 * self._boden + 0.1 * boden
        self.bild.pegel = (self._boden - 10, self._boden + 50)
        self.spek.setYRange(self._boden - 15, self._boden + 65, padding=0)

    def zeige(self, x: np.ndarray, db: np.ndarray) -> None:
        if self._x is None or len(self._x) != len(x) or self._x[0] != x[0]:
            self._mittel = db.copy()
            self.spek.setXRange(x[0], x[-1], padding=0)
            self._boden = None
        if getattr(self, "auto", True):
            self._auto_pegel(db)
        self._x = x
        self._mittel = 0.9 * self._mittel + 0.1 * db
        self.kurve.setData(x, db)
        self.mittel.setData(x, self._mittel)
        self.bild.zeile(db, x[0], x[-1])
        self._zeilen_gesamt += 1
        self._beschriftungen_nachfuehren()

    def beschriften(self, x: float, text: str, art: str = "", daten=None) -> None:
        """Station an der Frequenz x (Achse der Ansicht) in der obersten Wasserfallzeile beschriften."""
        item = pg.TextItem(text, color=FARBEN.get(art, FARBEN[""]), anchor=(0.0, 0.0), fill=pg.mkBrush(0, 0, 0, 140))
        item._vorrang = VORRANG.get(art, VORRANG[""])
        item._dx = item._dy = 0.0                                # Versatz durch das Ausweichen (Achseneinheiten)
        self.wf.addItem(item)
        item.setPos(x, 0)
        self.beschriftungen.append([item, x, self._zeilen_gesamt, daten])
        self._ordnen_takt.start(0)

    def _groesse(self, item) -> tuple[float, float]:
        """Breite und Höhe einer Beschriftung in Achseneinheiten."""
        px, py = self.wf.vb.viewPixelSize()
        r = item.textItem.boundingRect()
        return r.width() * px, r.height() * py

    def _beschriftungen_ordnen(self) -> None:
        """Beschriftungen dürfen sich nicht überdecken: die neueren stehen zuerst, im selben Durchgang die wichtigeren.
        Wer keinen Platz hat, rückt bis zu BESCHRIFTUNG_ZEILEN − 1 Textzeilen nach unten; sonst bleibt er weg. Die
        Abstände der Beschriftungen ändern sich beim Weiterlaufen nicht, geordnet wird daher nur bei Änderungen."""
        if not self.beschriftungen or self.wf.vb.width() <= 0:
            return
        rechts = self.wf.vb.viewRange()[0][1]
        belegt = np.empty((len(self.beschriftungen), 4))         # x0, x1, y0, y1
        n = 0
        for b in sorted(self.beschriftungen, key=lambda b: (-b[2], b[0]._vorrang, b[1])):
            item = b[0]
            breite, hoehe = self._groesse(item)
            x = min(b[1], rechts - breite) if b[1] <= rechts else b[1]      # am rechten Rand nicht abschneiden
            for k in range(BESCHRIFTUNG_ZEILEN):
                y = self._zeilen_gesamt - b[2] + k * hoehe
                if k and y + hoehe > max(self.bild.zeilen, self._zeilen_gesamt - b[2] + hoehe):
                    continue                                     # läge unter dem Wasserfall
                v = belegt[:n]
                if not np.any((x < v[:, 1]) & (x + breite > v[:, 0]) & (y < v[:, 3] - 1e-6) & (y + hoehe > v[:, 2] + 1e-6)):
                    belegt[n] = x, x + breite, y, y + hoehe
                    n += 1
                    item._dx, item._dy = x - b[1], k * hoehe
                    item.setPos(x, y)
                    item.show()
                    break
            else:
                item.hide()

    def _beschriftungen_nachfuehren(self) -> None:
        bleiben = []
        for b in self.beschriftungen:
            y = self._zeilen_gesamt - b[2]
            if y >= self.bild.zeilen:
                self.wf.removeItem(b[0])
                continue
            b[0].setPos(b[1] + b[0]._dx, y + b[0]._dy)
            bleiben.append(b)
        self.beschriftungen = bleiben

    def beschriftung_bei(self, x: float, y: float, dx: float) -> list | None:
        """Beschriftung, auf deren Text (x, y) liegt; sonst die nächste: höchstens dx entfernt (Achseneinheiten) und
        bis zu 25 Zeilen darunter."""
        for b in self.beschriftungen:
            if b[0].isVisible():
                breite, hoehe = self._groesse(b[0])
                p = b[0].pos()
                if p.x() <= x <= p.x() + breite and p.y() <= y <= p.y() + hoehe:
                    return b
        beste, abstand = None, None
        for b in self.beschriftungen:
            item_y = self._zeilen_gesamt - b[2]
            if abs(b[1] - x) <= dx and -3 <= y - item_y <= 25:
                a = abs(b[1] - x) + 0.01 * abs(y - item_y)
                if abstand is None or a < abstand:
                    beste, abstand = b, a
        return beste

    def setze_marker(self, name: str, x: float | None, farbe: str, text: str = "", hoehe: float = 0.85) -> None:
        if x is None:
            if name in self.marker:
                for p in (self.spek, self.wf):
                    for item in list(p.items):
                        if getattr(item, "_marker_name", None) == name:
                            p.removeItem(item)
                del self.marker[name]
            return
        if name not in self.marker:
            for p in (self.spek, self.wf):
                linie = pg.InfiniteLine(angle=90, movable=False,
                                        pen=pg.mkPen(farbe, width=1, style=Qt.PenStyle.DashLine),
                                        label=text if p is self.spek else None,
                                        labelOpts={"color": farbe, "position": hoehe})
                linie._marker_name = name
                p.addItem(linie)
                if p is self.spek:
                    self.marker[name] = linie
            self._flach_anpassen()
        for p in (self.spek, self.wf):
            for item in p.items:
                if getattr(item, "_marker_name", None) == name:
                    item.setValue(x)

    def _klick(self, ereignis) -> None:
        if ereignis.button() == Qt.MouseButton.RightButton:
            pos = self.wf.vb.mapSceneToView(ereignis.scenePos())
            bereich = self.wf.vb.viewRange()[0]
            b = self.beschriftung_bei(float(pos.x()), float(pos.y()), max(1e-9, 0.03 * (bereich[1] - bereich[0])))
            if b is not None and b[3] is not None and getattr(b[3], "sender", ""):
                ereignis.accept()
                self.station_rechtsklick.emit(b[3], ereignis.screenPos().toPoint())
            return
        if ereignis.button() != Qt.MouseButton.LeftButton:
            return
        pos = self.wf.vb.mapSceneToView(ereignis.scenePos())
        if ereignis.double():
            self.doppelklick(float(pos.x()), float(pos.y()))
            return
        shift = bool(ereignis.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        self.geklickt.emit(float(pos.x()), shift)

    def doppelklick(self, x: float, y: float) -> None:
        """Doppelklick an (x, y) in Achseneinheiten: nächste beschriftete Station wählen."""
        bereich = self.wf.vb.viewRange()[0]
        dx = max(1e-9, 0.03 * (bereich[1] - bereich[0]))    # 3 % der sichtbaren Breite
        b = self.beschriftung_bei(x, y, dx)
        if b is not None and b[3] is not None:
            self.station_gewaehlt.emit(b[3])


class Wasserfall(QWidget):
    """Reiter „Wasserfall“: Umschalter Breit/Schmal und die beiden Ansichten."""

    rx_audio_gewaehlt = Signal(float)
    korrektur_gewaehlt = Signal(float)  # Hz: ein bekanntes Signal (Shift-Klick) soll auf der RX-Frequenz liegen
    station_gewaehlt = Signal(object)   # Doppelklick auf eine beschriftete Station
    station_rechtsklick = Signal(object, object)

    def __init__(self, zeilen: int = 400, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.info = QLabel("")
        oben = UmbruchZeile(rechts=self.info)
        self.breit_knopf = QRadioButton("Wideband")
        self.schmal_knopf = QRadioButton("Narrow 0–5 kHz")
        self.schmal_knopf.setChecked(True)
        knopfgruppe = QButtonGroup(self)
        knopfgruppe.addButton(self.breit_knopf)
        knopfgruppe.addButton(self.schmal_knopf)
        oben.addWidget(self.schmal_knopf)
        oben.addWidget(self.breit_knopf)
        self.korrektur = QSpinBox()
        self.korrektur.setRange(-60_000, 60_000)
        self.korrektur.setSuffix(" Hz")
        self.korrektur.setToolTip("Compensate the frequency offset of the receiver: positive if the signals appear too high "
                                  "(in addition to the ppm calibration of the device)")
        oben.addWidget(gruppe(QLabel("Correction"), self.korrektur))
        self.bake = QCheckBox("Beacon")
        self.bake.setToolTip("Track the correction continuously from the beacon position (QO-100: middle beacon "
                             "10489.750 MHz, compensates the LNB drift). Only for bands with a beacon.")
        self.bake.setEnabled(False)
        oben.addWidget(self.bake)
        self.driftsuche = QCheckBox("Drift search")
        self.driftsuche.setToolTip("For receivers with frequency drift (ESP32-C5): several drift assumptions per slot")
        oben.addWidget(self.driftsuche)
        self.drift = QLabel("Drift: –")
        oben.addWidget(self.drift)
        oben.rechts_anfuegen()
        lay.addLayout(oben)
        self.breit = Ansicht("Frequency [MHz]", zeilen)
        self.schmal = Ansicht("Audio frequency above dial [Hz]", zeilen)
        lay.addWidget(self.schmal, 1)
        lay.addWidget(self.breit, 1)
        self.breit.hide()
        self.schmal.spek.setXRange(0.0, SCHMAL_BIS_HZ, padding=0)    # schon vor dem ersten Spektrum
        self.breit_knopf.toggled.connect(self._umschalten)
        self.schmal.geklickt.connect(self._schmal_klick)
        self.breit.geklickt.connect(self._breit_klick)
        self.schmal.station_gewaehlt.connect(self.station_gewaehlt)
        self.schmal.station_rechtsklick.connect(self.station_rechtsklick)
        self.breit.station_rechtsklick.connect(self.station_rechtsklick)
        self.breit.station_gewaehlt.connect(self.station_gewaehlt)
        self.dial_hz = 0.0
        self.rx_audio_hz = 1500.0
        self.korrektur.setToolTip(self.korrektur.toolTip() + ". Shift-click in the wideband view on a known signal "
                                  "(beacon, test transmitter) sets the correction so that it is on the RX frequency.")
        self.stoerlinien_hz: list[float] = []
        self._schmal_rest = np.zeros(0, np.complex64)
        self._fenster = np.hanning(SCHMAL_FFT).astype(np.float32)
        self._norm = float(np.sum(self._fenster)) ** 2
        self._schmal_summe = np.zeros(SCHMAL_FFT)
        self._schmal_n = 0

    def _umschalten(self, breit: bool) -> None:
        self.breit.setVisible(breit)
        self.schmal.setVisible(not breit)

    def _schmal_klick(self, x: float, shift: bool) -> None:
        if 0 <= x <= SCHMAL_BIS_HZ:
            self.rx_audio_gewaehlt.emit(round(x))

    def _breit_klick(self, x_mhz: float, shift: bool) -> None:
        if shift:
            # bekanntes Signal angeklickt: Korrektur = angezeigte − erwartete Lage (Dial + RX-Audio)
            self.korrektur_gewaehlt.emit(x_mhz * 1e6 - self.dial_hz - self.rx_audio_hz)
            return
        audio = x_mhz * 1e6 - self.dial_hz
        if 0 <= audio <= SCHMAL_BIS_HZ:
            self.rx_audio_gewaehlt.emit(round(audio))

    def station(self, audio_hz: float, text: str, art: str = "", daten=None) -> None:
        """Dekodierte Station beschriften: Schmalband bei der Audiofrequenz, Breitband bei Dial + Audio."""
        self.schmal.beschriften(audio_hz, text, art, daten)
        self.breit.beschriften((self.dial_hz + audio_hz) / 1e6, text, art, daten)

    def setze_pegel(self, unten: float, oben: float) -> None:
        self.breit.setze_pegel(unten, oben)
        self.schmal.setze_pegel(unten + 10, oben + 10)

    def setze_frequenzen(self, dial_hz: float, rx_audio: float, tx_audio: float) -> None:
        self.dial_hz = dial_hz
        self.rx_audio_hz = rx_audio
        self.schmal.setze_marker("rx", rx_audio, "#5fd38d", "RX")
        self.schmal.setze_marker("tx", tx_audio, "#ff6b6b", "TX", 0.55)     # tiefer: RX und TX oft gleich
        self.breit.setze_marker("dial", dial_hz / 1e6, "#c39bd3", "Dial")
        self.breit.setze_marker("rx", (dial_hz + rx_audio) / 1e6, "#5fd38d", "")
        for i, f in enumerate(self.stoerlinien_hz):
            self.breit.setze_marker(f"stoer{i}", f / 1e6, "#888888", "Spur")

    def breit_zeile(self, z: Zeile, fft: int) -> None:
        x = (z.mitte_hz + np.fft.fftshift(np.fft.fftfreq(fft, 1 / z.rate))) / 1e6
        self.breit.zeige(x, z.db)
        if z.luecke:
            self.info.setText("Gap in the data stream")

    def schmal_daten(self, basisband: np.ndarray, zeilen_pro_s: float = 6.0) -> None:
        """Komplexes 12-kS/s-Basisband (Dial = 0 Hz) → Zeilen 0 … 3 kHz."""
        x = np.concatenate([self._schmal_rest, basisband])
        pro_zeile = max(1, int(AUSGANG / zeilen_pro_s / SCHMAL_FFT))
        n = (len(x) // SCHMAL_FFT) * SCHMAL_FFT
        f = np.fft.fftfreq(SCHMAL_FFT, 1 / AUSGANG)
        bereich = (f >= 0) & (f <= SCHMAL_BIS_HZ)
        for blk in x[:n].reshape(-1, SCHMAL_FFT) if n else []:
            self._schmal_summe += np.abs(np.fft.fft(blk * self._fenster)) ** 2 / self._norm
            self._schmal_n += 1
            if self._schmal_n >= pro_zeile:
                db = 10 * np.log10(self._schmal_summe / self._schmal_n + 1e-20)
                self.schmal.zeige(f[bereich], db[bereich].astype(np.float32))
                self._schmal_summe[:] = 0
                self._schmal_n = 0
        self._schmal_rest = x[n:]
