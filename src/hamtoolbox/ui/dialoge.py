"""Dialoge für Phase 3: Logeintrag (ADIF) und Testgenerator."""

from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLabel, QLineEdit, QSpinBox, QTableWidget, QTabWidget, QVBoxLayout, QWidget)

from hamtoolbox.dienste import adif
from hamtoolbox.modi.qso import QsoDaten


@dataclass
class LogVorgaben:
    """Vorschläge für den Logdialog aus dem Zusammenhang (Reiter, Band, Contest, Rotor)."""
    contest_id: str = ""
    stx: str = ""
    srx: str = ""
    eigener_dok: str = ""
    prop_mode: str = ""          # SAT, EME, MS, AS, ES …
    sat_name: str = ""
    sat_mode: str = ""
    freq_tx_hz: float | None = None       # Satellit: eigene Sendefrequenz (Uplink)
    freq_rx_hz: float | None = None       # Satellit: Empfangsfrequenz (Downlink)
    ms_shower: str = ""
    ant_az: float | None = None
    ant_el: float | None = None
    anlage: str = ""
    antenne: str = ""
    leistung_w: float = 0.0
    operator: str = ""                    # Rufzeichen des Operators (Clubstation)
    name: str = ""                        # Name der Gegenstation (NAME)
    qth: str = ""                         # QTH der Gegenstation
    laender: object | None = None         # dienste.laender.Laender für DXCC-Angaben


class LogDialog(QDialog):
    """„Log QSO“ wie bei WSJT-X: Angaben prüfen und ins ADIF-Log schreiben. Reiter QSO, Contest, Ausbreitung
    (Satellit, EME, Scatter, Antenne) und Weitere (Station, freie ADIF-Felder)."""

    def __init__(self, qso: QsoDaten, modus: str, eigen: str, eigen_loc: str, parent=None,
                 vorgaben: LogVorgaben | None = None):
        super().__init__(parent)
        v = vorgaben or LogVorgaben()
        self.setWindowTitle("Log QSO")
        lay = QVBoxLayout(self)
        reiter = QTabWidget()
        lay.addWidget(reiter)

        def seite(titel: str) -> QFormLayout:
            w = QWidget()
            reiter.addTab(w, titel)
            return QFormLayout(w)

        f = seite("QSO")
        self.ruf = QLineEdit(qso.dx)
        self.loc = QLineEdit(qso.dx_locator)
        self.gesendet = QLineEdit(qso.rst_gesendet)
        self.empfangen = QLineEdit(qso.rst_empfangen)
        self.modus = QLineEdit(modus)
        self.freq = QDoubleSpinBox()
        self.freq.setDecimals(6)
        self.freq.setRange(0.1, 30000)
        self.freq.setSuffix(" MHz")
        self.freq.setValue((v.freq_tx_hz or qso.freq_hz) / 1e6)
        self.leistung = QDoubleSpinBox()
        self.leistung.setRange(0, 1000)
        self.leistung.setSuffix(" W")
        self.leistung.setValue(v.leistung_w or 0.0)
        self.kommentar = QLineEdit("")
        self.beginn = qso.beginn or time.time()
        self.ende = time.time()
        for name, w in (("Callsign", self.ruf), ("Locator", self.loc), ("Report sent", self.gesendet),
                        ("Report received", self.empfangen), ("Mode", self.modus),
                        ("Frequency (TX)", self.freq), ("Power", self.leistung), ("Comment", self.kommentar)):
            f.addRow(name, w)
        f.addRow("Time (UTC)", QLabel(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(self.beginn)) + " – "
                                      + time.strftime("%H:%M:%S", time.gmtime(self.ende))))
        f.addRow("Log file", QLabel(str(adif.datei())))

        c = seite("Contest")
        self.contest_id = QLineEdit(v.contest_id)
        self.contest_id.setPlaceholderText("ADIF CONTEST_ID, e.g. EU-VHF, WW-DIGI, DARC-WAG")
        self.stx = QLineEdit(qso.stx or v.stx)
        self.srx = QLineEdit(qso.srx or v.srx)
        self.stx_string = QLineEdit("")
        self.srx_string = QLineEdit("")
        self.dok = QLineEdit("")
        self.dok.setPlaceholderText("DOK of the DX station (DARC_DOK)")
        self.eigener_dok = QLineEdit(v.eigener_dok)
        for name, w in (("Contest", self.contest_id), ("No. sent (STX)", self.stx), ("No. received (SRX)", self.srx),
                        ("Exchange sent (free)", self.stx_string), ("Exchange received (free)", self.srx_string),
                        ("DX DOK", self.dok), ("Own DOK", self.eigener_dok)):
            c.addRow(name, w)

        a = seite("Propagation")
        self.prop = QComboBox()
        for k, t in adif.AUSBREITUNG.items():
            self.prop.addItem(f"{k} – {t}" if k else t, k)
        self.prop.setCurrentIndex(max(0, self.prop.findData(v.prop_mode)))
        self.sat_name = QLineEdit(v.sat_name)
        self.sat_mode = QLineEdit(v.sat_mode)
        self.freq_rx = QDoubleSpinBox()
        self.freq_rx.setDecimals(6)
        self.freq_rx.setRange(0.0, 30000)
        self.freq_rx.setSuffix(" MHz")
        self.freq_rx.setSpecialValueText("–")
        self.freq_rx.setValue((v.freq_rx_hz or 0.0) / 1e6)
        self.ms_shower = QLineEdit(v.ms_shower)
        self.ms_shower.setPlaceholderText("Meteor shower, e.g. Geminids")
        self.bursts = QSpinBox()
        self.bursts.setRange(0, 9999)
        self.bursts.setSpecialValueText("–")
        self.pings = QSpinBox()
        self.pings.setRange(0, 9999)
        self.pings.setSpecialValueText("–")
        self.ant_az = QDoubleSpinBox()
        self.ant_az.setRange(-1, 360)
        self.ant_az.setDecimals(1)
        self.ant_az.setSpecialValueText("–")
        self.ant_az.setValue(v.ant_az if v.ant_az is not None else -1)
        self.ant_el = QDoubleSpinBox()
        self.ant_el.setRange(-91, 90)
        self.ant_el.setDecimals(1)
        self.ant_el.setSpecialValueText("–")
        self.ant_el.setValue(v.ant_el if v.ant_el is not None else -91)
        for name, w in (("Propagation (PROP_MODE)", self.prop), ("Satellite (SAT_NAME)", self.sat_name),
                        ("Satellite mode (SAT_MODE)", self.sat_mode), ("RX frequency (FREQ_RX)", self.freq_rx),
                        ("Meteor shower (MS_SHOWER)", self.ms_shower), ("Bursts (NR_BURSTS)", self.bursts),
                        ("Pings (NR_PINGS)", self.pings), ("Antenna azimuth (ANT_AZ)", self.ant_az),
                        ("Antenna elevation (ANT_EL)", self.ant_el)):
            a.addRow(name, w)

        w_ = seite("More")
        self.name = QLineEdit(v.name)
        self.qth = QLineEdit(v.qth)
        self.anlage = QLineEdit(v.anlage)
        self.operator = QLineEdit(v.operator)
        self.operator.setPlaceholderText("only if different from the station callsign")
        self.antenne = QLineEdit(v.antenne)
        self.notizen = QLineEdit("")
        for name, w in (("Name", self.name), ("QTH", self.qth), ("Operator (OPERATOR)", self.operator),
                        ("Own rig (MY_RIG)", self.anlage),
                        ("Own antenna (MY_ANTENNA)", self.antenne), ("Notes (NOTES)", self.notizen)):
            w_.addRow(name, w)
        self.felder = QTableWidget(4, 2)
        self.felder.setHorizontalHeaderLabels(["ADIF field", "Value"])
        self.felder.horizontalHeader().setStretchLastSection(True)
        self.felder.verticalHeader().hide()
        w_.addRow("More fields", self.felder)
        self.automatisch = QLabel("")
        self.automatisch.setWordWrap(True)
        self.automatisch.setStyleSheet("color: gray")
        w_.addRow(self.automatisch)

        self.eigen, self.eigen_loc = eigen, eigen_loc
        self.laender = v.laender
        self._auto_anzeigen()
        self.loc.textChanged.connect(self._auto_anzeigen)
        self.ruf.textChanged.connect(self._auto_anzeigen)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    def automatische_felder(self) -> dict[str, str]:
        """DISTANCE aus den Locatoren, Land (COUNTRY, CONT, CQZ, ITUZ) aus cty.dat."""
        aus: dict[str, str] = {}
        from hamtoolbox.dienste.standort import entfernung_richtung, maidenhead_to_latlon
        try:
            a = maidenhead_to_latlon(self.eigen_loc)
            b = maidenhead_to_latlon(self.loc.text().strip())
            aus["DISTANCE"] = f"{entfernung_richtung(a[0], a[1], b[0], b[1])[0]:.0f}"
        except (ValueError, TypeError, IndexError):
            pass
        g = self.laender.gebiet(self.ruf.text().strip()) if self.laender is not None and self.ruf.text().strip() else None
        if g is not None:
            aus.update({"COUNTRY": g.name, "CONT": g.kontinent, "CQZ": str(g.cq), "ITUZ": str(g.itu)})
        return aus

    def _auto_anzeigen(self) -> None:
        a = self.automatische_felder()
        self.automatisch.setText("Automatic: " + ", ".join(f"{k} {v}" for k, v in a.items()) if a else "")

    def qso(self) -> adif.Qso:
        extra = dict(self.automatische_felder())
        for k, v in (("NAME", self.name.text()), ("QTH", self.qth.text()), ("MY_RIG", self.anlage.text()),
                     ("MY_ANTENNA", self.antenne.text()), ("NOTES", self.notizen.text()),
                     ("MS_SHOWER", self.ms_shower.text()),
                     ("NR_BURSTS", str(self.bursts.value()) if self.bursts.value() else ""),
                     ("NR_PINGS", str(self.pings.value()) if self.pings.value() else ""),
                     ("ANT_AZ", f"{self.ant_az.value():g}" if self.ant_az.value() >= 0 else ""),
                     ("ANT_EL", f"{self.ant_el.value():g}" if self.ant_el.value() > -91 else "")):
            if v.strip():
                extra[k] = v.strip()
        for r in range(self.felder.rowCount()):
            k, v = self.felder.item(r, 0), self.felder.item(r, 1)
            if k and v and k.text().strip() and v.text().strip():
                extra[k.text().strip().upper()] = v.text().strip()
        return adif.Qso(self.ruf.text().strip().upper(), self.modus.text().strip().upper(), self.freq.value() * 1e6,
                        self.beginn, self.ende, self.gesendet.text().strip(), self.empfangen.text().strip(),
                        self.loc.text().strip(), self.eigen, self.eigen_loc, self.kommentar.text().strip(),
                        self.leistung.value() or None,
                        contest_id=self.contest_id.text().strip().upper(), stx=self.stx.text().strip(),
                        srx=self.srx.text().strip(), stx_string=self.stx_string.text().strip(),
                        srx_string=self.srx_string.text().strip(), darc_dok=self.dok.text().strip(),
                        my_darc_dok=self.eigener_dok.text().strip(), prop_mode=self.prop.currentData() or "",
                        sat_name=self.sat_name.text().strip(), sat_mode=self.sat_mode.text().strip(),
                        freq_rx_hz=self.freq_rx.value() * 1e6 if self.freq_rx.value() else None,
                        operator=self.operator.text().strip().upper(), extra=extra)


class BakeDialog(QDialog):
    """CW-Bake: Kennung in Morse, danach Dauerträger; wiederholt bis „Halt Tx“ (z. B. Antennen ausrichten)."""

    def __init__(self, eigen: str, locator: str, audio_hz: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CW beacon")
        self.eigen = eigen.upper()
        lay = QVBoxLayout(self)
        hinweis = QLabel("Transmits via the selected transmitter. Only via cable with attenuation or within your own "
                         "license; the identification must contain your own callsign. Continuous beacon operation in the "
                         "beacon segment only with coordination – for alignment briefly and outside the beacon segment.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.text = QLineEdit(f"VVV DE {self.eigen} {self.eigen} {locator[:6].upper()}".strip())
        self.wpm = QSpinBox()
        self.wpm.setRange(5, 40)
        self.wpm.setValue(12)
        self.wpm.setSuffix(" WpM")
        self.traeger = QSpinBox()
        self.traeger.setRange(0, 600)
        self.traeger.setValue(20)
        self.traeger.setSuffix(" s carrier")
        self.audio = QSpinBox()
        self.audio.setRange(200, 3000)
        self.audio.setSuffix(" Hz")
        self.audio.setValue(audio_hz)
        self.anzahl = QSpinBox()
        self.anzahl.setRange(0, 1000)
        self.anzahl.setSpecialValueText("endless (until Halt Tx)")
        self.anzahl.setValue(0)
        self.text.setMinimumWidth(self.text.fontMetrics().horizontalAdvance(self.text.text() + "MMMMMM"))
        self.anzahl.setMinimumWidth(self.anzahl.fontMetrics().horizontalAdvance("endless (until Halt Tx)") + 40)
        for name, w in (("Identification", self.text), ("Speed", self.wpm), ("Then", self.traeger),
                        ("Audio frequency", self.audio), ("Repetitions", self.anzahl)):
            f.addRow(name, w)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Start beacon")
        bb.accepted.connect(self._pruefen)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.fehler = QLabel("")
        self.fehler.setStyleSheet("color:#b00020")
        lay.addWidget(self.fehler)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)

    @property
    def modus(self) -> str:
        return f"CW-{self.wpm.value()}-{self.traeger.value()}"

    def _pruefen(self) -> None:
        from hamtoolbox.modi import cw
        t = self.text.text().strip().upper()
        if not self.eigen or self.eigen not in t.split():
            self.fehler.setText("The identification must contain your own callsign.")
            return
        try:
            cw.tastung(t, cw.modus_aus_name(self.modus))
        except ValueError as exc:
            self.fehler.setText(str(exc))
            return
        self.accept()


class TestgeneratorDialog(QDialog):
    """FT8/FT4/Q65/JT65/JT4-Testaussendung mit Frequenzversatz, Drift und S/N (zum Messen von Dekodierschwelle und Drifttoleranz)."""

    def __init__(self, eigen: str, locator: str, audio_hz: int, modus: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Test generator")
        lay = QVBoxLayout(self)
        hinweis = QLabel("Transmits via the selected transmitter. Only via cable with attenuation or within your own "
                         "license, with a callsign in the message.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        f = QFormLayout()
        self.text = QLineEdit(f"CQ {eigen} {locator[:4]}".strip())
        self.modus = QComboBox()
        self.modus.addItems(["FT8", "FT4", "FT2", "LQ8", "Q65-15A", "Q65-30A", "Q65-30B", "Q65-30C", "Q65-60C", "Q65-60D",
                             "JT65B", "JT65C", "JT4F", "JT4G", "MSK144", "MSK144-30"])
        if self.modus.findText(modus) < 0:
            self.modus.addItem(modus)
        self.modus.setCurrentText(modus)
        self.audio = QSpinBox()
        self.audio.setRange(200, 4000)
        self.audio.setSuffix(" Hz")
        self.audio.setValue(audio_hz)
        self.versatz = QSpinBox()
        self.versatz.setRange(-50_000, 50_000)
        self.versatz.setSuffix(" Hz")
        self.drift = QDoubleSpinBox()
        self.drift.setRange(-50, 50)
        self.drift.setDecimals(1)
        self.drift.setSuffix(" Hz/s")
        self.snr_an = QCheckBox("Add noise")
        self.snr = QSpinBox()
        self.snr.setRange(-30, 30)
        self.snr.setValue(-15)
        self.snr.setSuffix(" dB (2500 Hz)")
        self.anzahl = QSpinBox()
        self.anzahl.setRange(1, 40)
        self.anzahl.setValue(1)
        self.gerade = QComboBox()
        self.gerade.addItems(["even/1st", "odd/2nd", "every slot"])
        for name, w in (("Message", self.text), ("Mode", self.modus), ("Audio frequency", self.audio),
                        ("Frequency offset", self.versatz), ("Drift", self.drift), ("", self.snr_an), ("S/N", self.snr),
                        ("Transmissions", self.anzahl), ("Slots", self.gerade)):
            f.addRow(name, w)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Transmit")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)
