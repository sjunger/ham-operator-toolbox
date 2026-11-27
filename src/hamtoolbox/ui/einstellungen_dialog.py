"""Einstellungen: Station (Profilansicht: Konfigurationen, Benutzer, Stationen, Ausrüstung), Geräte (Rolle,
Kalibrierung, Verstärkung), Dienste."""

from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from hamtoolbox import geraete
from hamtoolbox.dienste.konfiguration import Einstellungen, Geraet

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
        self.resize(980, 600)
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
        from hamtoolbox.ui.profil_dialog import ProfilEditor
        self.profile = ProfilEditor(e, [(g.kennung, g.name or g.kennung) for g in e.geraete if "senden" in g.rolle],
                                    speichern=self._profile_speichern)
        s_station.addWidget(self.profile, 1)
        zeile = QHBoxLayout()
        baender_knopf = QPushButton("Bänder und Betriebsarten …")
        baender_knopf.setToolTip("Einträge der Bandauswahl hinzufügen, ändern oder entfernen")
        baender_knopf.clicked.connect(self._baender)
        zeile.addWidget(baender_knopf)
        zeile.addStretch(1)
        s_station.addLayout(zeile)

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

        rotor = QGroupBox("Rotor")
        rl = QFormLayout(rotor)
        self.rotor_aktiv = QCheckBox("Rotor vorhanden (Hamlib rotctld)")
        self.rotor_aktiv.setChecked(e.rotor.aktiv)
        self.rotor_aktiv.setToolTip("Blendet die Rotorsteuerung ein: Fenster HAM Operator Toolbox → Rotor (Strg+R), „Antenne "
                                    "drehen“ im Rechtsklickmenü, Nachführung in EME, Airplane Scatter und Meteor/Es.")
        rl.addRow(self.rotor_aktiv)
        rz = QHBoxLayout()
        self.rotor_host = QLineEdit(e.rotor.host)
        self.rotor_port = QSpinBox()
        self.rotor_port.setRange(1, 65535)
        self.rotor_port.setValue(e.rotor.port)
        rz.addWidget(self.rotor_host, 1)
        rz.addWidget(self.rotor_port)
        rl.addRow("rotctld", rz)
        self.rotor_park = QDoubleSpinBox()
        self.rotor_park.setRange(0, 359)
        self.rotor_park.setDecimals(0)
        self.rotor_park.setSuffix("°")
        self.rotor_park.setValue(e.rotor.park_az)
        self.rotor_park.setToolTip("Für Rotoren ohne eigenen Park-Befehl")
        rl.addRow("Parkrichtung", self.rotor_park)
        t = QLabel("rotctld z. B. mit „rotctld -m 202 -r /dev/cu.usbserial-…“ starten (Modell laut „rotctl -l“).")
        t.setWordWrap(True)
        t.setStyleSheet("color: gray")
        rl.addRow(t)
        s_geraete.addWidget(rotor)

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
        self.wsprnet = QCheckBox("WSPR- und FST4W-Spots an wsprnet.org melden")
        self.wsprnet.setChecked(e.dienste.wsprnet)
        self.wsprnet.setToolTip("Wie WSJT-X: empfangene Baken mit eigenem Rufzeichen und Locator an wsprnet.org; "
                                "nur echte Empfänger. Standardmäßig aus.")
        pl.addWidget(self.wsprnet)
        s_dienste.addWidget(psk)

        cluster = QGroupBox("DX-Cluster")
        cl = QHBoxLayout(cluster)
        self.cluster = QCheckBox("Verbinden mit")
        self.cluster.setChecked(e.dienste.dxcluster)
        self.cluster.setToolTip("Telnet-Knoten eines DX-Clusters (Host:Port); Anmeldung mit dem eigenen Rufzeichen. "
                                "Spots im Fenster HAM Operator Toolbox → DX-Cluster (Strg+K). Standardmäßig aus.")
        self.cluster_adresse = QLineEdit(e.dienste.dxcluster_adresse)
        self.cluster_adresse.setPlaceholderText("Host:Port, z. B. dxc.ve7cc.net:23")
        cl.addWidget(self.cluster)
        cl.addWidget(self.cluster_adresse, 1)
        s_dienste.addWidget(cluster)

        from hamtoolbox.dienste import aprsis
        aprs_box = QGroupBox("APRS-IS")
        al = QVBoxLayout(aprs_box)
        z1 = QHBoxLayout()
        self.aprsis = QCheckBox("Verbinden mit")
        self.aprsis.setChecked(e.dienste.aprsis)
        self.aprsis.setToolTip("APRS-Internet-System (Host:Port); Anmeldung mit dem eigenen Rufzeichen. Nur Richtung "
                               "Internet – aus dem Internet wird nichts gesendet. Standardmäßig aus.")
        self.aprsis_adresse = QLineEdit(e.dienste.aprsis_adresse)
        self.aprsis_adresse.setPlaceholderText(f"Host:Port, z. B. {aprsis.STANDARD}")
        z1.addWidget(self.aprsis)
        z1.addWidget(self.aprsis_adresse, 1)
        al.addLayout(z1)
        self.aprsis_igate = QCheckBox("Gehörte APRS-Rahmen weitergeben (Empfangs-iGate)")
        self.aprsis_igate.setChecked(e.dienste.aprsis_igate)
        self.aprsis_igate.setToolTip("Packet/APRS über Funk; nicht bei I/Q-Dateien. Rahmen mit NOGATE, RFONLY oder "
                                     "TCPIP im Pfad bleiben auf Funk.")
        al.addWidget(self.aprsis_igate)
        self.aprsis_js8 = QCheckBox("JS8: Nachrichten an @APRSIS weitergeben (GRID als Position, CMD als Nachricht)")
        self.aprsis_js8.setChecked(e.dienste.aprsis_js8)
        al.addWidget(self.aprsis_js8)
        ruf = e.station.rufzeichen.strip().upper()
        self.aprsis_pass = QLabel(f"Passcode für {ruf}: {aprsis.passcode(ruf)} (aus dem Rufzeichen berechnet)"
                                  if ruf else "Passcode: erst ein Rufzeichen eintragen")
        self.aprsis_pass.setStyleSheet("color: gray")
        al.addWidget(self.aprsis_pass)
        s_dienste.addWidget(aprs_box)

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
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.knopf_speichern = bb.button(QDialogButtonBox.StandardButton.Save)
        self.knopf_abbrechen = bb.button(QDialogButtonBox.StandardButton.Cancel)
        self.knopf_speichern.setText("Speichern")
        self.knopf_abbrechen.setText("Abbrechen")
        self.knopf_schliessen = bb.addButton("Schließen", QDialogButtonBox.ButtonRole.RejectRole)
        self.reiter.currentChanged.connect(lambda _i: self._unten())
        self._unten()
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _unten(self) -> None:
        """Reiter Station speichert in seinen eigenen Reitern – dort unten nur „Schließen“."""
        station = self.reiter.currentIndex() == 0
        self.knopf_speichern.setVisible(not station)
        self.knopf_abbrechen.setVisible(not station)
        self.knopf_schliessen.setVisible(station)

    def reject(self) -> None:
        if self.profile.alle_pruefen():
            super().reject()

    def _profile_speichern(self, neu) -> None:
        """Speichern in den Profil-Reitern: Profile sofort dauerhaft übernehmen."""
        fenster = self.parent()
        if fenster is not None and hasattr(fenster, "_profile_speichern"):
            fenster._profile_speichern(neu)
        else:
            from hamtoolbox.dienste import konfiguration, profile as pm
            pm.uebernehmen(self.e, neu)
            konfiguration.speichere(self.e)

    def _baender(self) -> None:
        fenster = self.parent()
        if fenster is not None and hasattr(fenster, "baender_bearbeiten"):
            fenster.baender_bearbeiten()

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
        if not self.profile.alle_pruefen():
            return
        neu = []
        for r in range(self.tabelle.rowCount()):
            neu.append(Geraet(kennung=self.tabelle.item(r, 1).text(), rolle=self.tabelle.cellWidget(r, 2).currentData(),
                              name=self.tabelle.item(r, 0).text(), ppm=self.tabelle.cellWidget(r, 3).value(),
                              verstaerkung=verstaerkung_aus(self.tabelle.item(r, 4).text())))
        e.geraete = neu
        e.dienste.ntp_server = self.ntp.text().strip() or "pool.ntp.org"
        e.dienste.wsprnet = self.wsprnet.isChecked()
        e.dienste.dxcluster = self.cluster.isChecked()
        e.dienste.dxcluster_adresse = self.cluster_adresse.text().strip() or "dxc.ve7cc.net:23"
        e.rotor.aktiv = self.rotor_aktiv.isChecked()
        e.rotor.host = self.rotor_host.text().strip() or "127.0.0.1"
        e.rotor.port = self.rotor_port.value()
        e.rotor.park_az = self.rotor_park.value()
        e.dienste.aprsis = self.aprsis.isChecked()
        e.dienste.aprsis_adresse = self.aprsis_adresse.text().strip() or "rotate.aprs2.net:14580"
        e.dienste.aprsis_igate = self.aprsis_igate.isChecked()
        e.dienste.aprsis_js8 = self.aprsis_js8.isChecked()
        # PSK Reporter und Live-Upload gehören zur Station, die beim Öffnen aktiv war (Werte im Reiter Dienste)
        st = self.profile.start_station
        if st is not None:
            st.pskreporter = self.psk.isChecked()
            gesperrt = list(st.logserver.get("gesperrt", []))
            for feld, k in self.live.items():
                st.logserver[feld] = k.isChecked()
                dienst = {"qrz_auto": "qrz", "clublog_auto": "clublog", "eqsl_auto": "eqsl",
                          "lotw_auto": "lotw"}.get(feld, feld)
                if k.isChecked() and dienst in gesperrt:
                    gesperrt.remove(dienst)                  # bewusst wieder eingeschaltet
            st.logserver["gesperrt"] = gesperrt
        from hamtoolbox.dienste import profile as pm
        pm.uebernehmen(e, self.profile.ergebnis())
        self.accept()
