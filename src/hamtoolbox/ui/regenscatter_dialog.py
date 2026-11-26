"""Rain Scatter 3 cm (experimentell): Antennenrichtungen beider Stationen zu einer Regenzelle und grobe Pegelabschätzung.
Die Zelle liest man selbst aus einem Regenradar ab (Kern mit hoher Reflektivität, z. B. ≥ 40 dBZ)."""

from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from hamtoolbox.dienste.standort import latlon_to_maidenhead, parse_location
from hamtoolbox.modi import regenscatter as rs


def _zahl(minimum, maximum, wert, suffix, dezimalen=1) -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(minimum, maximum)
    w.setDecimals(dezimalen)
    w.setValue(wert)
    w.setSuffix(suffix)
    return w


class RegenscatterDialog(QDialog):
    def __init__(self, eigen_locator: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Rain Scatter 3 cm (experimentell)")
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        hinweis = QLabel("Noch keine 3-cm-Hardware: nur Planung. Regenzelle aus einem Regenradar ablesen "
                         "(Kern mit hoher Reflektivität) und als Locator, Koordinaten oder Ort eingeben.")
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
        for w in (self.eigen, self.gegen, self.zelle):
            w.textChanged.connect(self.rechnen)
        for w in (self.hoehe, self.durchmesser, self.dbz, self.leistung, self.gewinn_a, self.gewinn_b,
                  self.bandbreite, self.rauschzahl):
            w.valueChanged.connect(self.rechnen)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)
        self.rechnen()

    @staticmethod
    def _ort(text: str) -> tuple[float, float]:
        o = parse_location(text)
        return o.latitude, o.longitude

    def _mitte(self) -> None:
        try:
            lat, lon = rs.mitte(self._ort(self.eigen.text()), self._ort(self.gegen.text()))
        except ValueError:
            self.ergebnis.setText("Erst eigenen Locator und Gegenstation eingeben.")
            return
        self.zelle.setText(latlon_to_maidenhead(lat, lon))

    def rechnen(self) -> None:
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
