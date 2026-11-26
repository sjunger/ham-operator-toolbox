"""Einstellungen: Station (Rufzeichen, Standort) und Geräte (Rolle, Kalibrierung, Verstärkung)."""

from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from hamtoolbox import geraete
from hamtoolbox.dienste.konfiguration import Einstellungen, Geraet
from hamtoolbox.dienste.standort import parse_location

ROLLEN = [("empfang", "Empfang"), ("senden", "Senden"), ("empfang+senden", "Empfang + Senden"), ("aus", "nicht nutzen")]


def verstaerkung_text(v: dict) -> str:
    return ", ".join(f"{k}={w}" for k, w in v.items())


def verstaerkung_aus(text: str) -> dict:
    werte = {}
    for teil in text.split(","):
        if "=" in teil:
            k, w = teil.split("=", 1)
            try:
                werte[k.strip()] = int(w)
            except ValueError:
                continue
    return werte


class EinstellungenDialog(QDialog):
    def __init__(self, e: Einstellungen, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Einstellungen")
        self.resize(820, 520)
        self.e = e
        lay = QVBoxLayout(self)
        self.reiter = QTabWidget()
        lay.addWidget(self.reiter, 1)

        def seite(titel: str) -> QVBoxLayout:
            w = QWidget()
            self.reiter.addTab(w, titel)
            return QVBoxLayout(w)

        s_station, s_geraete, s_dienste = seite("Station"), seite("Geräte"), seite("Dienste")
        profil = getattr(e, "station_aktiv", "")
        station = QGroupBox(f"Station – Profil „{profil}“" if profil else "Station")
        f = QFormLayout(station)
        self.ruf = QLineEdit(e.station.rufzeichen)
        f.addRow("Rufzeichen", self.ruf)
        self.standort = QLineEdit(e.station.standort_text or e.station.locator)
        self.standort.setPlaceholderText("Locator (JO31jf), Koordinaten (51.2, 6.8) oder Stadt")
        f.addRow("Standort", self.standort)
        self.standort_info = QLabel("")
        f.addRow("", self.standort_info)
        self.klasse = QComboBox()
        for k, text in (("A", "Klasse A"), ("E", "Klasse E"), ("N", "Klasse N")):
            self.klasse.addItem(text, k)
        self.klasse.setCurrentIndex(max(0, self.klasse.findData(e.station.klasse)))
        self.klasse.setToolTip("Genehmigungsklasse: Senden nur auf den Bändern dieser Klasse (AFuV Anlage 1); "
                               "Empfang bleibt überall möglich")
        f.addRow("Genehmigung", self.klasse)
        self.region = QComboBox()
        for r, text in ((0, "Automatisch (aus dem Rufzeichen)"), (1, "Region 1 (Europa, Afrika, Nahost, Nordasien)"),
                        (2, "Region 2 (Amerika)"), (3, "Region 3 (Asien, Ozeanien)")):
            self.region.addItem(text, r)
        self.region.setCurrentIndex(max(0, self.region.findData(getattr(e.station, "region", 0))))
        self.region.setToolTip("IARU-Region: Bandgrenzen und Bandplan. Mit Präfix eines Gastlands (ON/…, PD/…) gilt "
                               "CEPT nach den Regeln des Gastlands; die Region folgt dann dem Gastland.")
        f.addRow("IARU-Region", self.region)
        self.dok = QLineEdit(getattr(e.station, "dok", ""))
        self.dok.setPlaceholderText("z. B. R19 (DARC-Ortsverband; ADIF MY_DARC_DOK)")
        f.addRow("Eigener DOK", self.dok)
        self.anlage = QLineEdit(getattr(e.station, "anlage", ""))
        self.anlage.setPlaceholderText("Gerät für das Log (ADIF MY_RIG)")
        f.addRow("Anlage", self.anlage)
        self.antenne = QLineEdit(getattr(e.station, "antenne", ""))
        self.antenne.setPlaceholderText("Antenne für das Log (ADIF MY_ANTENNA)")
        f.addRow("Antenne", self.antenne)
        self.standort.textChanged.connect(self._standort_pruefen)
        self._standort_pruefen()
        s_station.addWidget(station)
        zeile = QHBoxLayout()
        baender_knopf = QPushButton("Bänder und Betriebsarten …")
        baender_knopf.setToolTip("Einträge der Bandauswahl hinzufügen, ändern oder entfernen")
        baender_knopf.clicked.connect(self._baender)
        zeile.addWidget(baender_knopf)
        profile_knopf = QPushButton("Profile verwalten …")
        profile_knopf.setToolTip("Stations- und Ausrüstungsprofile anlegen, umbenennen, löschen (auch im Menü Profile)")
        profile_knopf.clicked.connect(self._profile)
        zeile.addWidget(profile_knopf)
        zeile.addStretch(1)
        s_station.addLayout(zeile)
        s_station.addStretch(1)

        gb = QGroupBox("Geräte")
        gl = QVBoxLayout(gb)
        self.tabelle = QTableWidget(0, 5)
        self.tabelle.setHorizontalHeaderLabels(["Gerät", "Kennung", "Rolle", "Fehler [ppm]", "Verstärkung"])
        self.tabelle.verticalHeader().hide()
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        gl.addWidget(self.tabelle)
        knoepfe = QHBoxLayout()
        suchen = QPushButton("Geräte suchen")
        suchen.clicked.connect(self._suchen)
        datei = QPushButton("I/Q-Datei hinzufügen …")
        datei.clicked.connect(self._datei)
        knoepfe.addWidget(suchen)
        knoepfe.addWidget(datei)
        knoepfe.addStretch(1)
        gl.addLayout(knoepfe)
        hinweis = QLabel("Fehler in ppm: positiv, wenn das Gerät zu hoch liegt (z. B. HackRF gegen LTE kalibriert). "
                         "Verstärkung: HackRF lna, vga, txvga; ESP32-C5 gain, dgain, txgain.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        gl.addWidget(hinweis)
        s_geraete.addWidget(gb, 1)
        for g in e.geraete:
            self._zeile(g)
        if not e.geraete:
            self._suchen()

        zeit = QGroupBox("Zeit")
        df = QFormLayout(zeit)
        self.ntp = QLineEdit(e.dienste.ntp_server)
        df.addRow("NTP-Server", self.ntp)
        s_dienste.addWidget(zeit)

        psk = QGroupBox("PSK Reporter")
        pl = QVBoxLayout(psk)
        self.psk = QCheckBox("Empfangsmeldungen an PSK Reporter senden (pskreporter.info)")
        self.psk.setChecked(e.dienste.pskreporter)
        pl.addWidget(self.psk)
        t = QLabel("Veröffentlicht Rufzeichen, Locator und gehörte Stationen. Nur echte Empfänger, keine I/Q-Dateien. "
                   "Standardmäßig aus.")
        t.setWordWrap(True)
        t.setStyleSheet("color: gray")
        pl.addWidget(t)
        s_dienste.addWidget(psk)

        live = QGroupBox("Logeinträge live übertragen")
        ll = QVBoxLayout(live)
        from hamtoolbox.dienste import logserver
        z = e.logserver
        self.live: dict[str, QCheckBox] = {}
        for dienst, feld, text in (("qrz", "qrz_auto", "QRZ.com Logbook"), ("clublog", "clublog_auto", "Club Log"),
                                   ("eqsl", "eqsl_auto", "eQSL"), ("lotw", "lotw_auto", "LoTW (über TQSL)"),
                                   ("udp_wsjtx", "udp_wsjtx", "Lokale Programme (WSJT-X-Protokoll, UDP)"),
                                   ("udp_adif", "udp_adif", "Lokale Programme (ADIF über UDP, z. B. HRD)")):
            k = QCheckBox(text)
            k.setChecked(bool(getattr(z, feld)))
            bereit = dienst.startswith("udp") or logserver.eingerichtet(dienst, z)
            if not bereit:
                k.setText(text + " – Zugang fehlt (Logbuch → Zugänge)")
            if dienst in z.gesperrt:
                k.setText(text + " – nach Anmeldefehler abgeschaltet")
            self.live[feld] = k
            ll.addWidget(k)
        t = QLabel("Jedes neue QSO geht sofort an die gewählten Dienste. Die Zugangsdaten stehen unter Logbuch → "
                   "Zugänge; sie gelten für das aktive Stationsprofil. DCL (DARC) hat keine Upload-Schnittstelle – "
                   "dort die ADIF-Datei hochladen.")
        t.setWordWrap(True)
        t.setStyleSheet("color: gray")
        ll.addWidget(t)
        s_dienste.addWidget(live)
        s_dienste.addStretch(1)

        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self)               # macOS: Formulare links statt zentriert
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _profile(self) -> None:
        fenster = self.parent()
        if fenster is not None and hasattr(fenster, "_profile_verwalten"):
            fenster._profile_verwalten()

    def _baender(self) -> None:
        fenster = self.parent()
        if fenster is not None and hasattr(fenster, "baender_bearbeiten"):
            fenster.baender_bearbeiten()

    def _standort_pruefen(self) -> None:
        try:
            ort = parse_location(self.standort.text())
            self.standort_info.setText(f"{ort.name}: {ort.latitude:.4f}°, {ort.longitude:.4f}° – Locator {ort.locator}")
            self.standort_info.setStyleSheet("")
        except ValueError as exc:
            self.standort_info.setText(str(exc) if self.standort.text().strip() else "")
            self.standort_info.setStyleSheet("color: #b00020")

    def _kennungen(self) -> set[str]:
        return {self.tabelle.item(r, 1).text() for r in range(self.tabelle.rowCount())}

    def _zeile(self, g: Geraet) -> None:
        r = self.tabelle.rowCount()
        self.tabelle.insertRow(r)
        self.tabelle.setItem(r, 0, QTableWidgetItem(g.name or g.kennung.split(":", 1)[0]))
        self.tabelle.setItem(r, 1, QTableWidgetItem(g.kennung))
        rolle = QComboBox()
        for wert, text in ROLLEN:
            rolle.addItem(text, wert)
        rolle.setCurrentIndex(max(0, rolle.findData(g.rolle)))
        self.tabelle.setCellWidget(r, 2, rolle)
        ppm = QDoubleSpinBox()
        ppm.setRange(-100, 100)
        ppm.setDecimals(3)
        ppm.setValue(g.ppm)
        self.tabelle.setCellWidget(r, 3, ppm)
        self.tabelle.setItem(r, 4, QTableWidgetItem(verstaerkung_text(g.verstaerkung)))

    def _suchen(self) -> None:
        vorhanden = self._kennungen()
        for gef in geraete.suche():
            if gef.kennung not in vorhanden:
                v = {"lna": 24, "vga": 20, "txvga": 0} if gef.art == "hackrf" else {"gain": 40, "dgain": 42, "txgain": 0}
                self._zeile(Geraet(gef.kennung, "empfang", gef.name, 0.0, v))

    def _datei(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "I/Q-Datei wählen", "",
                                              "I/Q-Dateien (*.sigmf-meta *.npy *.cs8 *.wav)")
        if pfad:
            kennung = f"datei:{pfad}"
            if pfad.endswith(".cs8"):
                kennung += "?rate=2000000"
            self._zeile(Geraet(kennung, "empfang", "Datei", 0.0, {}))

    def _ok(self) -> None:
        e = self.e
        e.station.rufzeichen = self.ruf.text().strip().upper()
        e.station.standort_text = self.standort.text().strip()
        e.station.klasse = self.klasse.currentData()
        e.station.region = int(self.region.currentData())
        e.station.dok = self.dok.text().strip().upper()
        e.station.anlage = self.anlage.text().strip()
        e.station.antenne = self.antenne.text().strip()
        try:
            e.station.locator = parse_location(e.station.standort_text).locator
        except ValueError:
            pass
        neu = []
        for r in range(self.tabelle.rowCount()):
            neu.append(Geraet(kennung=self.tabelle.item(r, 1).text(), rolle=self.tabelle.cellWidget(r, 2).currentData(),
                              name=self.tabelle.item(r, 0).text(), ppm=self.tabelle.cellWidget(r, 3).value(),
                              verstaerkung=verstaerkung_aus(self.tabelle.item(r, 4).text())))
        e.geraete = neu
        e.dienste.ntp_server = self.ntp.text().strip() or "pool.ntp.org"
        e.dienste.pskreporter = self.psk.isChecked()
        for feld, k in self.live.items():
            setattr(e.logserver, feld, k.isChecked())
            dienst = {"qrz_auto": "qrz", "clublog_auto": "clublog", "eqsl_auto": "eqsl", "lotw_auto": "lotw"}.get(feld, feld)
            if k.isChecked() and dienst in e.logserver.gesperrt:
                e.logserver.gesperrt.remove(dienst)          # bewusst wieder eingeschaltet
        self.accept()
