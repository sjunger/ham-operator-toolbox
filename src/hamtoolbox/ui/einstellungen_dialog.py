"""Einstellungen: Station (Profilansicht: Konfigurationen, Benutzer, Stationen, Ausrüstung), Geräte (Rolle,
Kalibrierung, Verstärkung), Dienste."""

from __future__ import annotations

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout,
                               QWidget)

from hamtoolbox import geraete
from hamtoolbox.geraete import rotor as rotor_geraet
from hamtoolbox.dienste.konfiguration import Einstellungen, Geraet

ROLLEN = [("empfang", "Receive"), ("senden", "Transmit"), ("empfang+senden", "Receive + Transmit"), ("aus", "not used")]


def verstaerkung_text(v: dict) -> str:
    return ", ".join(f"{k}={w}" for k, w in v.items())


def verstaerkung_aus(text: str) -> dict:
    werte = {}
    for teil in text.split(","):
        if "=" in teil:
            k, w = teil.split("=", 1)
            k, w = k.strip(), w.strip()
            if not k or not w:
                continue
            for art in (int, float):            # whole numbers stay int (gain), others float (txpower_db) or text (thermal_model)
                try:
                    werte[k] = art(w)
                    break
                except ValueError:
                    pass
            else:
                werte[k] = w
    return werte


EIGENE_SPALTEN = ("bandfilter", "iq_re", "iq_im", "iq_baender", "lo_baender")      # stehen in eigenen Spalten, nicht unter „Gain“
#: Gerätearten mit Freigabe je Band (SDR und Selbstbau; CAT-Funkgeräte brauchen keine)
FREIGABE_ARTEN = ("hackrf", "esp32c5", "espdr-c5")
IQ_MUSTER = r"^\s*(-?\d*\.?\d+\s*,\s*-?\d*\.?\d+)?\s*$"


def iq_text(v: dict) -> str:
    """I/Q-Korrektur des Geräteeintrags als „re, im“; leer ohne Korrektur."""
    re_, im = float(v.get("iq_re", 0.0)), float(v.get("iq_im", 0.0))
    return f"{re_:.4f}, {im:.4f}" if re_ or im else ""


def iq_aus(text: str) -> dict:
    """„re, im“ → {"iq_re": …, "iq_im": …}; leer, ungültig oder 0, 0 → {} (keine Korrektur)."""
    try:
        re_, im = (float(s) for s in text.split(","))
    except ValueError:
        return {}
    if not (re_ or im) or abs(complex(re_, im)) >= 0.5:
        return {}
    return {"iq_re": re_, "iq_im": im}


def iq_feld(text: str = "") -> QLineEdit:
    feld = QLineEdit(text)
    feld.setPlaceholderText("none")
    feld.setValidator(QRegularExpressionValidator(QRegularExpression(IQ_MUSTER), feld))
    return feld


class IqBaenderDialog(QDialog):
    """I/Q- und LO-Korrektur je Amateurband; ein leeres Band nimmt bei I/Q den allgemeinen Wert der Gerätezeile,
    bei LO keine Korrektur."""

    def __init__(self, baender: dict, lo_baender: dict | None = None, parent=None):
        super().__init__(parent)
        from hamtoolbox.geraete import sicherheit
        lo_baender = lo_baender or {}
        self.setWindowTitle("Corrections per band")
        lay = QVBoxLayout(self)
        hinweis = QLabel("Per band, calibrated in the test bench (lab mode). I/Q correction suppresses the image, "
                         "LO correction the LO leakage. Empty I/Q: the general value of the device row applies; "
                         "empty LO: no LO correction.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        namen = [n for _a, _b, n in sicherheit.baender_der_region()]
        self.tabelle = QTableWidget(len(namen), 3)
        self.tabelle.setHorizontalHeaderLabels(["Band", "I/Q correction", "LO correction"])
        self.tabelle.verticalHeader().hide()
        for spalte in (1, 2):
            self.tabelle.horizontalHeader().setSectionResizeMode(spalte, QHeaderView.ResizeMode.Stretch)
        for r, name in enumerate(namen):
            item = QTableWidgetItem(name)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tabelle.setItem(r, 0, item)
            w = baender.get(name)
            self.tabelle.setCellWidget(r, 1, iq_feld(iq_text({"iq_re": w[0], "iq_im": w[1]}) if w else ""))
            w = lo_baender.get(name)
            self.tabelle.setCellWidget(r, 2, iq_feld(iq_text({"iq_re": w[0], "iq_im": w[1]}) if w else ""))
        lay.addWidget(self.tabelle)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.resize(480, 640)

    def werte(self, spalte: int = 1) -> dict:
        """Werte je Band: Spalte 1 I/Q-Korrektur, Spalte 2 LO-Korrektur."""
        aus = {}
        for r in range(self.tabelle.rowCount()):
            v = iq_aus(self.tabelle.cellWidget(r, spalte).text())
            if v:
                aus[self.tabelle.item(r, 0).text()] = [v["iq_re"], v["iq_im"]]
        return aus

    def lo_werte(self) -> dict:
        return self.werte(2)


class IqZelle(QWidget):
    """Zelle „I/Q correction“: allgemeiner Wert und Knopf für Werte je Band."""

    def __init__(self, v: dict, tipp: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.feld = iq_feld(iq_text(v))
        self.feld.setToolTip(tipp)
        self.knopf = QToolButton()
        self.knopf.clicked.connect(self._baender)
        lay.addWidget(self.feld)
        lay.addWidget(self.knopf)
        self.baender = {n: list(w) for n, w in v.get("iq_baender", {}).items()}
        self.lo_baender = {n: list(w) for n, w in v.get("lo_baender", {}).items()}
        self._beschriften()

    def _beschriften(self) -> None:
        alle = sorted(set(self.baender) | set(self.lo_baender))
        self.knopf.setText(f"Bands ({len(alle)})" if alle else "Bands…")
        self.knopf.setToolTip("Corrections per band" + (": " + ", ".join(alle) if alle else ""))

    def _baender(self) -> None:
        d = IqBaenderDialog(self.baender, self.lo_baender, self)
        if d.exec():
            self.baender, self.lo_baender = d.werte(), d.lo_werte()
            self._beschriften()

    def werte(self) -> dict:
        v = iq_aus(self.feld.text())
        if self.baender:
            v["iq_baender"] = {n: list(w) for n, w in self.baender.items()}
        if self.lo_baender:
            v["lo_baender"] = {n: list(w) for n, w in self.lo_baender.items()}
        return v


class EinstellungenDialog(QDialog):
    def __init__(self, e: Einstellungen, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(1100, 600)
        self.e = e
        lay = QVBoxLayout(self)
        self.reiter = QTabWidget()
        lay.addWidget(self.reiter, 1)

        def seite(titel: str) -> QVBoxLayout:
            w = QWidget()
            rollen = QScrollArea()                 # kleine Bildschirme: Seite rollt statt Texte zu überdecken
            rollen.setWidgetResizable(True)
            rollen.setFrameShape(QFrame.Shape.NoFrame)
            rollen.setWidget(w)
            self.reiter.addTab(rollen, titel)
            return QVBoxLayout(w)

        s_station, s_geraete, s_dienste = seite("Station"), seite("Devices"), seite("Services")
        from hamtoolbox.dienste import profile as pm
        if not e.konfigurationen:
            pm.einrichten(e)
        from hamtoolbox.ui.profil_dialog import ProfilEditor
        self.profile = ProfilEditor(e, [(g.kennung, g.name or g.kennung) for g in e.geraete if "senden" in g.rolle],
                                    speichern=self._profile_speichern)
        s_station.addWidget(self.profile, 1)
        zeile = QHBoxLayout()
        baender_knopf = QPushButton("Bands and modes …")
        baender_knopf.setToolTip("Add, change or remove entries of the band list")
        baender_knopf.clicked.connect(self._baender)
        zeile.addWidget(baender_knopf)
        zeile.addStretch(1)
        s_station.addLayout(zeile)

        gb = QGroupBox("Devices")
        gl = QVBoxLayout(gb)
        self.tabelle = QTableWidget(0, 8)
        self.tabelle.setHorizontalHeaderLabels(["Device", "ID", "Role", "Error [ppm]", "Gain", "Band filter",
                                                "I/Q correction", "Release"])
        self.tabelle.horizontalHeaderItem(5).setToolTip(
            "External band filter fitted at the transmitter output: the HackRF may then transmit on bands narrower than "
            "its 1.75 MHz filter (HF, 4 m) – center, signal and image stay in the band, the filter keeps the rest out")
        self.tabelle.horizontalHeaderItem(6).setToolTip(
            "Suppresses the image of the HackRF transmitter: the values iq_re, iq_im that "
            "werkzeuge/messung/iq_kalibrieren.py measures, e.g. -0.0108, -0.0104. Empty: no correction. "
            "Bands…: own values per band, also the LO correction (above about 1 GHz the correction depends on the "
            "frequency) – calibrated in the test bench (lab mode)")
        self.tabelle.horizontalHeaderItem(7).setToolTip(
            "Bands on which the device may transmit in normal operation. Without a release, SDR and home-built "
            "transmitters work in lab mode via cable only; transceivers with CAT need no release")
        self.tabelle.verticalHeader().hide()
        self.tabelle.setWordWrap(False)
        self.tabelle.setTextElideMode(Qt.TextElideMode.ElideMiddle)   # Ende der Seriennummer bzw. des Ports bleibt sichtbar
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for spalte in (0, 2, 3, 4, 5, 6, 7):   # nichts abschneiden; nur die ID darf gekürzt werden
            self.tabelle.horizontalHeader().setSectionResizeMode(spalte, QHeaderView.ResizeMode.ResizeToContents)
        self.tabelle.cellDoubleClicked.connect(lambda r, _s: self._cat(r)
                                               if self.tabelle.item(r, 1).text().startswith(("cat:", "ht:")) else None)
        gl.addWidget(self.tabelle)
        knoepfe = QHBoxLayout()
        suchen = QPushButton("Search devices")
        suchen.clicked.connect(lambda: self._suchen(melden=True))
        datei = QPushButton("Add I/Q file …")
        datei.clicked.connect(self._datei)
        cat_knopf = QPushButton("Add CAT transceiver …")
        cat_knopf.setToolTip("Transceiver via Hamlib rigctld and its USB sound card (e.g. Xiegu X6200); "
                             "double-click a CAT row to change it")
        cat_knopf.clicked.connect(lambda: self._cat())
        knoepfe.addWidget(suchen)
        knoepfe.addWidget(datei)
        knoepfe.addWidget(cat_knopf)
        ht_knopf = QPushButton("Add FM handheld …")
        ht_knopf.setToolTip("Handheld on an audio adapter (DigiRig Mobile or Lite, AIOC) for Packet, APRS and SSTV; "
                            "double-click its row to change it")
        ht_knopf.clicked.connect(lambda: self._cat(art="ht"))
        knoepfe.addWidget(ht_knopf)
        knoepfe.addStretch(1)
        gl.addLayout(knoepfe)
        hinweis = QLabel("Error in ppm: positive if the device is too high (e.g. HackRF calibrated against LTE). "
                         "Gain: HackRF lna, vga, txvga; ESP32-C5 gain, dgain, txgain; CAT transceiver and FM handheld: settings "
                         "(double-click the row).")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        gl.addWidget(hinweis)
        s_geraete.addWidget(gb, 1)
        for g in e.geraete:
            self._zeile(g)
        if not e.geraete:
            self._suchen()

        rotor = QGroupBox("Rotator")
        rl = QFormLayout(rotor)
        self.rotor_aktiv = QCheckBox("Rotator present (Hamlib rotctld)")
        self.rotor_aktiv.setChecked(e.rotor.aktiv)
        self.rotor_aktiv.setToolTip("Shows the rotator control: window HAM Operator Toolbox → Rotator (Ctrl+R), “Turn "
                                    "antenna” in the context menu, tracking in EME, Airplane Scatter and Meteor/Es.")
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
        self.rotor_park.setToolTip("For rotators without their own park command")
        rl.addRow("Park direction", self.rotor_park)
        t = QLabel(f"Start rotctld e.g. with “rotctld -m 202 -r {rotor_geraet.beispielport()}” "
                   "(model per “rotctl -l”).")
        t.setWordWrap(True)
        t.setStyleSheet("color: gray")
        rl.addRow(t)
        s_geraete.addWidget(rotor)

        zeit = QGroupBox("Time")
        df = QFormLayout(zeit)
        self.ntp = QLineEdit(e.dienste.ntp_server)
        df.addRow("NTP server", self.ntp)
        s_dienste.addWidget(zeit)

        upd = QGroupBox("Updates")
        ul = QVBoxLayout(upd)
        self.updates = QCheckBox("Look for a new version once a day (github.com)")
        self.updates.setChecked(e.dienste.updates)
        self.updates.setToolTip("Only asks for the list of versions; nothing about you or your station is sent. "
                                "Nothing is downloaded or installed without your click.")
        ul.addWidget(self.updates)
        s_dienste.addWidget(upd)

        psk = QGroupBox("PSK Reporter")
        pl = QVBoxLayout(psk)
        self.psk = QCheckBox("Send reception reports to PSK Reporter (pskreporter.info)")
        self.psk.setChecked(e.dienste.pskreporter)
        pl.addWidget(self.psk)
        t = QLabel("Publishes callsign, locator and heard stations. Real receivers only, no I/Q files. "
                   "Off by default.")
        t.setWordWrap(True)
        t.setStyleSheet("color: gray")
        pl.addWidget(t)
        self.wsprnet = QCheckBox("Report WSPR and FST4W spots to wsprnet.org")
        self.wsprnet.setChecked(e.dienste.wsprnet)
        self.wsprnet.setToolTip("Like WSJT-X: received beacons with own callsign and locator to wsprnet.org; "
                                "real receivers only. Off by default.")
        pl.addWidget(self.wsprnet)
        s_dienste.addWidget(psk)

        cluster = QGroupBox("DX-Cluster")
        cl = QHBoxLayout(cluster)
        self.cluster = QCheckBox("Connect to")
        self.cluster.setChecked(e.dienste.dxcluster)
        self.cluster.setToolTip("Telnet node of a DX cluster (host:port); login with your own callsign. "
                                "Spots in the window HAM Operator Toolbox → DX-Cluster (Ctrl+K). Off by default.")
        self.cluster_adresse = QLineEdit(e.dienste.dxcluster_adresse)
        self.cluster_adresse.setPlaceholderText("Host:Port, e.g. dxc.ve7cc.net:23")
        cl.addWidget(self.cluster)
        cl.addWidget(self.cluster_adresse, 1)
        s_dienste.addWidget(cluster)

        from hamtoolbox.dienste import aprsis
        aprs_box = QGroupBox("APRS-IS")
        al = QVBoxLayout(aprs_box)
        z1 = QHBoxLayout()
        self.aprsis = QCheckBox("Connect to")
        self.aprsis.setChecked(e.dienste.aprsis)
        self.aprsis.setToolTip("APRS Internet System (host:port); login with your own callsign. Only towards "
                               "the internet – nothing is transmitted from the internet. Off by default.")
        self.aprsis_adresse = QLineEdit(e.dienste.aprsis_adresse)
        self.aprsis_adresse.setPlaceholderText(f"host:port, e.g. {aprsis.STANDARD}")
        z1.addWidget(self.aprsis)
        z1.addWidget(self.aprsis_adresse, 1)
        al.addLayout(z1)
        self.aprsis_igate = QCheckBox("Forward heard APRS frames (RX iGate)")
        self.aprsis_igate.setChecked(e.dienste.aprsis_igate)
        self.aprsis_igate.setToolTip("Packet/APRS over the air; not for I/Q files. Frames with NOGATE, RFONLY or "
                                     "TCPIP in the path stay on RF.")
        al.addWidget(self.aprsis_igate)
        self.aprsis_js8 = QCheckBox("JS8: forward messages to @APRSIS (GRID as position, CMD as message)")
        self.aprsis_js8.setChecked(e.dienste.aprsis_js8)
        al.addWidget(self.aprsis_js8)
        ruf = e.station.rufzeichen.strip().upper()
        self.aprsis_pass = QLabel(f"Passcode for {ruf}: {aprsis.passcode(ruf)} (calculated from the callsign)"
                                  if ruf else "Passcode: enter a callsign first")
        self.aprsis_pass.setStyleSheet("color: gray")
        al.addWidget(self.aprsis_pass)
        s_dienste.addWidget(aprs_box)

        live = QGroupBox("Upload log entries live")
        ll = QVBoxLayout(live)
        from hamtoolbox.dienste import logserver
        z = e.logserver
        self.live: dict[str, QCheckBox] = {}
        for dienst, feld, text in (("qrz", "qrz_auto", "QRZ.com Logbook"), ("clublog", "clublog_auto", "Club Log"),
                                   ("eqsl", "eqsl_auto", "eQSL"), ("lotw", "lotw_auto", "LoTW (via TQSL)"),
                                   ("udp_wsjtx", "udp_wsjtx", "Local programs (WSJT-X protocol, UDP)"),
                                   ("udp_adif", "udp_adif", "Local programs (ADIF via UDP, e.g. HRD)")):
            k = QCheckBox(text)
            k.setChecked(bool(getattr(z, feld)))
            bereit = dienst.startswith("udp") or logserver.eingerichtet(dienst, z)
            if not bereit:
                k.setText(text + " – account missing (Log → Accounts)")
            if dienst in z.gesperrt:
                k.setText(text + " – disabled after login error")
            self.live[feld] = k
            ll.addWidget(k)
        t = QLabel("Every new QSO goes immediately to the chosen services. The credentials are under Log → "
                   "Accounts; they apply to the station of the active configuration. DCL (DARC) has no upload interface – "
                   "upload the ADIF file there.")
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
        self.knopf_speichern.setText("Save")
        self.knopf_abbrechen.setText("Cancel")
        self.knopf_schliessen = bb.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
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
        kennung = QTableWidgetItem(g.kennung)
        kennung.setToolTip(g.kennung)
        self.tabelle.setItem(r, 1, kennung)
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
        self.tabelle.setItem(r, 4, QTableWidgetItem(verstaerkung_text({k: w for k, w in g.verstaerkung.items()
                                                                        if k not in EIGENE_SPALTEN})))
        if g.kennung.startswith("hackrf:"):
            filt = QCheckBox()
            filt.setChecked(bool(g.verstaerkung.get("bandfilter")))
            filt.setToolTip(self.tabelle.horizontalHeaderItem(5).toolTip())
            self.tabelle.setCellWidget(r, 5, filt)
            self.tabelle.setCellWidget(r, 6, IqZelle(g.verstaerkung, self.tabelle.horizontalHeaderItem(6).toolTip()))
        if g.kennung.split(":", 1)[0] in FREIGABE_ARTEN:
            from hamtoolbox.ui.freigabe_dialog import FreigabeZelle
            self.tabelle.setCellWidget(r, 7, FreigabeZelle(g.name or g.kennung, g.freigabe))

    def _suchen(self, melden: bool = False) -> None:
        """Angeschlossene Geräte eintragen; `melden`: angesteckte Geräte ohne Zugriff erklären (Knopf)."""
        vorhanden = self._kennungen()
        for gef in geraete.suche():
            if gef.kennung not in vorhanden:
                v = {"hackrf": {"lna": 24, "vga": 20, "txvga": 0},
                     "espdr-c5": {"gain": 60, "txpower_db": -6.0}}.get(gef.art, {"gain": 40, "dgain": 42, "txgain": 0})
                self._zeile(Geraet(gef.kennung, "empfang", gef.name, 0.0, v))
        hinweise = geraete.suche_hinweise() if melden else []
        if hinweise:
            QMessageBox.information(self, "Search devices", "\n\n".join(hinweise))

    def _datei(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Choose I/Q file", "",
                                              "I/Q files (*.sigmf-meta *.npy *.cs8 *.wav)")
        if pfad:
            kennung = f"datei:{pfad}"
            if pfad.endswith(".cs8"):
                kennung += "?rate=2000000"
            self._zeile(Geraet(kennung, "empfang", "File", 0.0, {}))

    def _cat(self, zeile: int | None = None, art: str = "cat") -> None:
        """CAT-Transceiver oder Handfunkgerät (`art`) hinzufügen (zeile None) oder die Zeile ändern."""
        if zeile is not None:
            art = self.tabelle.item(zeile, 1).text().split(":", 1)[0]
        if art == "ht":
            from hamtoolbox.ui.handfunk_dialog import HandfunkDialog as CatDialog
        else:
            from hamtoolbox.ui.cat_dialog import CatDialog
        if zeile is None:
            d = CatDialog(parent=self)
        else:
            d = CatDialog(self.tabelle.item(zeile, 1).text().split(":", 1)[1],
                          verstaerkung_aus(self.tabelle.item(zeile, 4).text()), self)
        if not d.exec():
            return
        if zeile is None:
            if d.kennung() in self._kennungen():
                return
            self._zeile(Geraet(d.kennung(), "empfang+senden", d.name.text().strip(), 0.0, d.werte()))
        else:
            self.tabelle.item(zeile, 0).setText(d.name.text().strip())
            self.tabelle.item(zeile, 1).setText(d.kennung())
            self.tabelle.item(zeile, 1).setToolTip(d.kennung())
            self.tabelle.item(zeile, 4).setText(verstaerkung_text(d.werte()))

    def _ok(self) -> None:
        e = self.e
        if not self.profile.alle_pruefen():
            return
        neu = []
        for r in range(self.tabelle.rowCount()):
            v = verstaerkung_aus(self.tabelle.item(r, 4).text())
            filt = self.tabelle.cellWidget(r, 5)
            if isinstance(filt, QCheckBox) and filt.isChecked():
                v["bandfilter"] = 1
            iq = self.tabelle.cellWidget(r, 6)
            if isinstance(iq, IqZelle):
                v.update(iq.werte())
            kennung = self.tabelle.item(r, 1).text()
            zelle = self.tabelle.cellWidget(r, 7)
            alt = e.geraet(kennung)
            fg = zelle.freigaben if zelle is not None else (alt.freigabe if alt else {})
            neu.append(Geraet(kennung=kennung, rolle=self.tabelle.cellWidget(r, 2).currentData(),
                              name=self.tabelle.item(r, 0).text(), ppm=self.tabelle.cellWidget(r, 3).value(),
                              verstaerkung=v, freigabe=fg))
        e.geraete = neu
        e.dienste.ntp_server = self.ntp.text().strip() or "pool.ntp.org"
        e.dienste.wsprnet = self.wsprnet.isChecked()
        e.dienste.updates = self.updates.isChecked()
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
