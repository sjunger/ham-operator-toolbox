"""Einstellungen: Benutzer, Station und Ausrüstung der aktiven Konfiguration, Geräte (Rolle, Kalibrierung,
Verstärkung), Dienste."""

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
        from hamtoolbox.dienste import profile as pm
        if not e.konfigurationen:
            pm.einrichten(e)
        self.konfig_text = QLabel("")
        self.konfig_text.setWordWrap(True)
        s_station.addWidget(self.konfig_text)

        def klassen() -> QComboBox:
            c = QComboBox()
            for k, text in (("A", "Klasse A"), ("E", "Klasse E"), ("N", "Klasse N")):
                c.addItem(text, k)
            c.setToolTip("Genehmigungsklasse: Senden nur auf den Bändern dieser Klasse (AFuV Anlage 1); Empfang bleibt "
                         "überall möglich. Es gilt die engere Klasse von Benutzer und Station.")
            return c

        self.gb_benutzer = QGroupBox("Benutzer (Operator)")
        f = QFormLayout(self.gb_benutzer)
        self.op_ruf, self.op_name, self.op_dok, self.op_klasse = QLineEdit(), QLineEdit(), QLineEdit(), klassen()
        self.op_ruf.setPlaceholderText("eigenes Rufzeichen (ADIF OPERATOR)")
        f.addRow("Rufzeichen", self.op_ruf)
        f.addRow("Name", self.op_name)
        f.addRow("Genehmigung", self.op_klasse)
        f.addRow("DOK", self.op_dok)
        self.gb_station = QGroupBox("Station")
        f = QFormLayout(self.gb_station)
        self.ruf = QLineEdit()
        self.ruf.setPlaceholderText("Stationsrufzeichen, eigenes oder Club (ADIF STATION_CALLSIGN)")
        f.addRow("Rufzeichen", self.ruf)
        self.standort = QLineEdit()
        self.standort.setPlaceholderText("Locator (JO31jf), Koordinaten (51.2, 6.8) oder Stadt")
        f.addRow("Standort", self.standort)
        self.standort_info = QLabel("")
        f.addRow("", self.standort_info)
        self.klasse = klassen()
        f.addRow("Genehmigung", self.klasse)
        self.region = QComboBox()
        for r, text in ((0, "Automatisch (aus dem Rufzeichen)"), (1, "Region 1 (Europa, Afrika, Nahost, Nordasien)"),
                        (2, "Region 2 (Amerika)"), (3, "Region 3 (Asien, Ozeanien)")):
            self.region.addItem(text, r)
        self.region.setToolTip("IARU-Region: Bandgrenzen und Bandplan. Mit Präfix eines Gastlands (ON/…, PD/…) gilt "
                               "CEPT nach den Regeln des Gastlands; die Region folgt dann dem Gastland.")
        f.addRow("IARU-Region", self.region)
        self.dok = QLineEdit()
        self.dok.setPlaceholderText("z. B. R19 (DARC-Ortsverband; ADIF MY_DARC_DOK)")
        f.addRow("DOK", self.dok)
        self.gb_ausruestung = QGroupBox("Ausrüstung")
        f = QFormLayout(self.gb_ausruestung)
        self.anlage = QLineEdit()
        self.anlage.setPlaceholderText("Gerät für das Log (ADIF MY_RIG)")
        f.addRow("Anlage", self.anlage)
        self.antenne = QLineEdit()
        self.antenne.setPlaceholderText("Antenne für das Log (ADIF MY_ANTENNA)")
        f.addRow("Antenne", self.antenne)
        self.leistung = QDoubleSpinBox()
        self.leistung.setRange(0, 1500)
        self.leistung.setSuffix(" W")
        f.addRow("Leistung", self.leistung)
        zeile_gb = QHBoxLayout()
        zeile_gb.addWidget(self.gb_benutzer, 1)
        zeile_gb.addWidget(self.gb_station, 1)
        s_station.addLayout(zeile_gb)
        s_station.addWidget(self.gb_ausruestung)
        self._profile_laden()
        self.standort.textChanged.connect(self._standort_pruefen)
        self._standort_pruefen()
        zeile = QHBoxLayout()
        baender_knopf = QPushButton("Bänder und Betriebsarten …")
        baender_knopf.setToolTip("Einträge der Bandauswahl hinzufügen, ändern oder entfernen")
        baender_knopf.clicked.connect(self._baender)
        zeile.addWidget(baender_knopf)
        profile_knopf = QPushButton("Profile bearbeiten …")
        profile_knopf.setToolTip("Konfigurationen, Benutzer, Stationen und Ausrüstungen anlegen, kombinieren, ändern "
                                 "(auch im Menü Profile und in der Fußleiste)")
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
                   "Zugänge; sie gelten für die Station der aktiven Konfiguration. DCL (DARC) hat keine Upload-Schnittstelle – "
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
            self._profile_schreiben()
            fenster._profile_verwalten()
            self._profile_laden()

    def _profile_laden(self) -> None:
        """Felder aus Benutzer, Station und Ausrüstung der aktiven Konfiguration."""
        from hamtoolbox.dienste import profile as pm
        e = self.e
        k, b, st, a = pm.konfiguration(e), pm.benutzer(e), pm.station(e), pm.ausruestung_profil(e)
        self.konfig_text.setText(f"Aktive Konfiguration „{k.name if k else '–'}“ – die Felder ändern deren Benutzer, "
                                 "Station und Ausrüstung. Umschalten im Menü Profile oder in der Fußleiste; anlegen und "
                                 "kombinieren unter „Profile bearbeiten …“.")
        self.gb_benutzer.setTitle(f"Benutzer (Operator) „{b.name}“" if b else "Benutzer (Operator)")
        self.gb_station.setTitle(f"Station „{st.name}“" if st else "Station")
        self.gb_ausruestung.setTitle(f"Ausrüstung „{a.name}“" if a else "Ausrüstung")
        if b is not None:
            self.op_ruf.setText(b.rufzeichen)
            self.op_name.setText(b.person)
            self.op_dok.setText(b.dok)
            self.op_klasse.setCurrentIndex(max(0, self.op_klasse.findData(b.klasse)))
        if st is not None:
            self.ruf.setText(st.rufzeichen)
            self.standort.setText(st.standort_text or st.locator)
            self.klasse.setCurrentIndex(max(0, self.klasse.findData(st.klasse)))
            self.region.setCurrentIndex(max(0, self.region.findData(st.region)))
            self.dok.setText(st.dok)
        if a is not None:
            self.anlage.setText(a.anlage)
            self.antenne.setText(a.antenne)
            self.leistung.setValue(a.leistung_w)

    def _profile_schreiben(self) -> None:
        from hamtoolbox.dienste import profile as pm
        e = self.e
        pm.sichern(e)                                        # laufende Zugänge und Zähler nicht verlieren
        b, st, a = pm.benutzer(e), pm.station(e), pm.ausruestung_profil(e)
        if b is not None:
            b.rufzeichen, b.person = self.op_ruf.text().strip().upper(), self.op_name.text().strip()
            b.dok, b.klasse = self.op_dok.text().strip().upper(), self.op_klasse.currentData()
        if st is not None:
            st.rufzeichen, st.standort_text = self.ruf.text().strip().upper(), self.standort.text().strip()
            st.klasse, st.region = self.klasse.currentData(), int(self.region.currentData())
            st.dok = self.dok.text().strip().upper()
            try:
                st.locator = parse_location(st.standort_text).locator
            except ValueError:
                pass
        if a is not None:
            a.anlage, a.antenne, a.leistung_w = self.anlage.text().strip(), self.antenne.text().strip(), \
                self.leistung.value()
        pm.anwenden(e)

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
        self._profile_schreiben()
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
        from hamtoolbox.dienste import profile as pm
        pm.sichern(e)                                        # PSK Reporter und Live-Upload gehören zur Station
        self.accept()
