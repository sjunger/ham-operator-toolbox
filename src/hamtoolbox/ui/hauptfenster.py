"""Hauptfenster: Kopfleiste oben, links Reiter (Band Activity, Karte, Wasserfall), rechts Bedienung."""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QByteArray, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMainWindow, QMessageBox, QSplitter, QTabWidget, QVBoxLayout, QWidget

from hamtoolbox import __version__, geraete
from hamtoolbox.dienste import baender, konfiguration, zeit
from hamtoolbox.dienste.standort import parse_location
from hamtoolbox.empfang import Empfang
from hamtoolbox.ui.bedienung import BandActivity, Bedienung
from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
from hamtoolbox.ui.karte import Karte
from hamtoolbox.ui.kopfleiste import Kopfleiste
from hamtoolbox.ui.wasserfall import Wasserfall

log = logging.getLogger(__name__)


class Hauptfenster(QMainWindow):
    _zeit_geprueft = Signal(object)

    def __init__(self, e: konfiguration.Einstellungen | None = None, ntp_pruefen: bool = True):
        super().__init__()
        self.e = e or konfiguration.lade()
        self.setWindowTitle(f"HAM Operator Toolbox {__version__}")
        self.resize(1400, 860)
        self.empfang = Empfang(fft=self.e.anzeige.spektrum_fft)
        try:
            self.baender = baender.lade()
        except baender.BandFehler as exc:
            QMessageBox.warning(self, "Bandtabelle", f"{exc}\nEs wird die Vorlage verwendet.")
            self.baender = baender.lade_text(baender.vorlage_text())

        zentral = QWidget()
        lay = QVBoxLayout(zentral)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kopf = Kopfleiste()
        lay.addWidget(self.kopf)
        teiler = QSplitter(Qt.Orientation.Horizontal)
        self.reiter = QTabWidget()
        self.activity = BandActivity()
        self.karte = Karte()
        self.wasserfall = Wasserfall(zeilen=self.e.anzeige.wasserfall_zeilen)
        self.wasserfall.setze_pegel(self.e.anzeige.wasserfall_min_db, self.e.anzeige.wasserfall_max_db)
        self.reiter.addTab(self.activity, "Band Activity")
        self.reiter.addTab(self.karte, "Karte")
        self.reiter.addTab(self.wasserfall, "Wasserfall")
        teiler.addWidget(self.reiter)
        self.bedienung = Bedienung()
        teiler.addWidget(self.bedienung)
        teiler.setStretchFactor(0, 3)
        teiler.setStretchFactor(1, 2)
        lay.addWidget(teiler, 1)
        self.setCentralWidget(zentral)

        menue = self.menuBar().addMenu("HAM Operator Toolbox")
        einst = QAction("Einstellungen …", self)
        einst.setMenuRole(QAction.MenuRole.PreferencesRole)
        einst.triggered.connect(self.einstellungen)
        menue.addAction(einst)
        ueber = QAction("Über HAM Operator Toolbox", self)
        ueber.setMenuRole(QAction.MenuRole.AboutRole)
        ueber.triggered.connect(self.ueber)
        menue.addAction(ueber)

        self.kopf.band_gewaehlt.connect(self._band)
        self.kopf.dial_geaendert.connect(self._dial)
        self.kopf.empfaenger_gewaehlt.connect(self._empfaenger)
        self.kopf.empfang_umschalten.connect(self._empfang)
        self.wasserfall.rx_audio_gewaehlt.connect(lambda f: self.bedienung.rx_hz.setValue(int(f)))
        self.bedienung.rx_audio_geaendert.connect(lambda _: self._marker())
        self.bedienung.tx_audio_geaendert.connect(lambda _: self._marker())
        self._zeit_geprueft.connect(self.kopf.zeige_zeitpruefung)

        self.bedienung.rx_hz.setValue(int(self.e.sitzung.rx_audio_hz))
        self.bedienung.tx_hz.setValue(int(self.e.sitzung.tx_audio_hz))
        self._station_uebernehmen()
        self._geraete_liste()
        self.kopf.setze_baender(self.baender, self.e.sitzung.band)
        self.reiter.setCurrentIndex(self.e.sitzung.reiter)
        if self.e.sitzung.fenster_geometrie:
            self.restoreGeometry(QByteArray.fromBase64(self.e.sitzung.fenster_geometrie.encode()))

        self._uhr = QTimer(self)
        self._uhr.timeout.connect(self._takt)
        self._uhr.start(100)
        self._anzeige = QTimer(self)
        self._anzeige.timeout.connect(self._anzeigen)
        self._anzeige.start(100)
        if ntp_pruefen and self.e.dienste.ntp_pruefen:
            self._ntp_pruefen()
            self._ntp = QTimer(self)
            self._ntp.timeout.connect(self._ntp_pruefen)
            self._ntp.start(15 * 60 * 1000)
        self.statusBar().showMessage(f"HAM Operator Toolbox {__version__} – bereit")

    # --- Einstellungen und Station -------------------------------------------------------------
    def _station_uebernehmen(self) -> None:
        s = self.e.station
        self.bedienung.setze_station(s.rufzeichen, s.locator)
        try:
            ort = parse_location(s.standort_text or s.locator)
            self.karte.setze_station(ort.latitude, ort.longitude)
        except ValueError:
            pass

    def _geraete_liste(self) -> None:
        eintraege = [(g.kennung, g.name or g.kennung) for g in self.e.geraete if "empfang" in g.rolle]
        if not eintraege:
            eintraege = [(g.kennung, g.name) for g in geraete.suche() if g.empfang]
            for kennung, name in eintraege:
                if not self.e.geraet(kennung):
                    v = {"lna": 24, "vga": 20, "txvga": 0} if kennung.startswith("hackrf") else {}
                    self.e.geraete.append(konfiguration.Geraet(kennung, "empfang", name, 0.0, v))
        self.kopf.setze_geraete(eintraege, self.e.sitzung.empfaenger)
        if not self.e.sitzung.empfaenger and eintraege:
            self.e.sitzung.empfaenger = eintraege[0][0]

    def einstellungen(self) -> None:
        d = EinstellungenDialog(self.e, self)
        if d.exec():
            konfiguration.speichere(self.e)
            self._station_uebernehmen()
            self._geraete_liste()

    def ueber(self) -> None:
        QMessageBox.about(self, "Über HAM Operator Toolbox",
                          f"<b>HAM Operator Toolbox {__version__}</b><br>Digitale Betriebsarten für 13 cm und 6 cm.<br>"
                          "Copyright Stefan Junger – Weitere Informationen &amp; Impressum: "
                          "<a href='https://j-lab.io'>j-lab.io</a><br><br>Lizenz GPL-3.0-or-later. "
                          "Enthält Kartendaten von Natural Earth (gemeinfrei).")

    # --- Band, Frequenz, Gerät -----------------------------------------------------------------
    def _band(self, b: baender.Band) -> None:
        self.e.sitzung.band = b.schluessel
        self._dial(b.abstimm_hz)
        self.statusBar().showMessage(f"{b.anzeige}: Dial {b.dial_hz / 1e6:.6f} MHz"
                                     + (f" – {b.hinweis}" if b.hinweis else ""))

    def _dial(self, hz: float) -> None:
        if self.empfang.laeuft:
            try:
                self.empfang.setze_dial(hz)
            except geraete.GeraeteFehler as exc:
                self.statusBar().showMessage(str(exc))
        else:
            self.empfang.kanal.setze_dial(hz)
        self._marker()

    def _marker(self) -> None:
        b = self.kopf.aktuelles_band
        dial = self.kopf.dial.value() * 1e6 - (b.lo_hz if b else 0)
        self.wasserfall.stoerlinien_hz = self.empfang.stoerlinien()
        self.wasserfall.setze_frequenzen(dial, self.bedienung.rx_hz.value(), self.bedienung.tx_hz.value())

    def _empfaenger(self, kennung: str) -> None:
        self.e.sitzung.empfaenger = kennung
        if self.empfang.laeuft:
            self._empfang(False)
            self._empfang(True)

    def _empfang(self, an: bool) -> None:
        if not an:
            self.empfang.stoppe()
            self.statusBar().showMessage("Empfang gestoppt")
            return
        kennung = self.kopf.empfaenger.currentData()
        einst = self.e.geraet(kennung) if kennung else None
        if not einst:
            QMessageBox.information(self, "Empfang", "Kein Empfangsgerät eingerichtet (Einstellungen → Geräte).")
            self.kopf.start.setChecked(False)
            return
        b = self.kopf.aktuelles_band
        dial = self.kopf.dial.value() * 1e6 - (b.lo_hz if b else 0)
        try:
            self.empfang.starte(einst, dial)
        except Exception as exc:  # Gerätefehler verständlich anzeigen
            log.exception("Empfang lässt sich nicht starten")
            QMessageBox.warning(self, "Empfang", str(exc))
            self.kopf.start.blockSignals(True)
            self.kopf.start.setChecked(False)
            self.kopf.start.setText("Empfang starten")
            self.kopf.start.blockSignals(False)
            return
        self._marker()
        self.statusBar().showMessage(f"Empfang: {einst.name or kennung}, Mitte {self.empfang.mitte_hz / 1e6:.6f} MHz, "
                                     f"{self.empfang.rate / 1e3:.0f} kS/s")

    # --- Takt ----------------------------------------------------------------------------------
    def _takt(self) -> None:
        b = self.kopf.aktuelles_band
        self.kopf.takt(zeit.PERIODE_S.get(b.modus if b else "FT8", 15.0))

    def _anzeigen(self) -> None:
        if not self.empfang.laeuft:
            return
        for z in self.empfang.spektrum.abholen():
            self.wasserfall.breit_zeile(z, self.empfang.spektrum.fft)
        self.wasserfall.schmal_daten(self.empfang.kanal.abholen())

    def _ntp_pruefen(self) -> None:
        server = self.e.dienste.ntp_server
        threading.Thread(target=lambda: self._zeit_geprueft.emit(zeit.pruefe(server)), daemon=True).start()

    # --- Ende ----------------------------------------------------------------------------------
    def closeEvent(self, ereignis) -> None:  # noqa: N802 (Qt-API)
        self.empfang.stoppe()
        s = self.e.sitzung
        s.rx_audio_hz = float(self.bedienung.rx_hz.value())
        s.tx_audio_hz = float(self.bedienung.tx_hz.value())
        s.reiter = self.reiter.currentIndex()
        s.fenster_geometrie = bytes(self.saveGeometry().toBase64()).decode()
        try:
            konfiguration.speichere(self.e)
        except OSError:
            log.exception("Einstellungen konnten nicht gespeichert werden")
        super().closeEvent(ereignis)
