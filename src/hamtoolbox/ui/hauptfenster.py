"""Hauptfenster: Kopfleiste oben, links Reiter (Band Activity, Karte, Wasserfall), rechts Bedienung."""

from __future__ import annotations

import logging
import threading
import time

from PySide6.QtCore import QByteArray, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMainWindow, QMessageBox, QSplitter, QTabWidget, QVBoxLayout, QWidget

from hamtoolbox import __version__, geraete
from hamtoolbox.dienste import alltxt, baender, konfiguration, pskreporter, zeit
from hamtoolbox.dienste.standort import parse_location
from hamtoolbox.empfang import Empfang
from hamtoolbox.modi.ablauf import Dekodierer, SlotErgebnis, SlotSammler
from hamtoolbox.modi.ftx import PERIODE_S
from hamtoolbox.ui.bedienung import BandActivity, Bedienung
from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
from hamtoolbox.ui.karte import Karte
from hamtoolbox.ui.kopfleiste import Kopfleiste
from hamtoolbox.ui.wasserfall import Wasserfall

log = logging.getLogger(__name__)


class Hauptfenster(QMainWindow):
    _zeit_geprueft = Signal(object)
    _dekodiert = Signal(object)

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
        self._dekodiert.connect(self._ergebnis)
        self.activity.liste.doppelklick.connect(self._uebernehmen)
        self.bedienung.rx_liste.doppelklick.connect(self._uebernehmen)
        self.wasserfall.korrektur.valueChanged.connect(lambda _: self._dial(self._dial_hz()))
        self.wasserfall.korrektur_gewaehlt.connect(lambda k: self.wasserfall.korrektur.setValue(int(round(k))))
        self.wasserfall.driftsuche.toggled.connect(self._driftsuche)
        self.sammler: SlotSammler | None = None
        self.dekodierer: Dekodierer | None = None
        self.psk: pskreporter.Reporter | None = None
        self._psk_takt = QTimer(self)
        self._psk_takt.timeout.connect(self._psk_senden)
        self._psk_takt.start(30_000)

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
        if self.empfang.laeuft:
            self._dekodierung_einrichten()
        self.statusBar().showMessage(f"{b.anzeige}: Dial {b.dial_hz / 1e6:.6f} MHz"
                                     + (f" – {b.hinweis}" if b.hinweis else ""))

    def _dial_hz(self) -> float:
        """Dial am Gerät (bei Konvertern abzüglich LO)."""
        b = self.kopf.aktuelles_band
        return self.kopf.dial.value() * 1e6 - (b.lo_hz if b else 0)

    def _dial(self, hz: float) -> None:
        korrektur = self.wasserfall.korrektur.value()
        if self.empfang.laeuft:
            try:
                self.empfang.setze_dial(hz)
            except geraete.GeraeteFehler as exc:
                self.statusBar().showMessage(str(exc))
        # Der Kanal folgt der Korrektur: Signale, die um +k Hz zu hoch erscheinen, werden zurückgeschoben
        self.empfang.kanal.setze_dial(hz + korrektur)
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
            self.sammler = None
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
        self.empfang.kanal.setze_dial(dial + self.wasserfall.korrektur.value())
        self.wasserfall.driftsuche.setChecked(self.empfang.art == "esp32c5")
        self._dekodierung_einrichten()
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
        for t, y in self.empfang.kanal.abholen_mit_zeit():
            self.wasserfall.schmal_daten(y)
            if self.sammler:
                self.sammler.fuettern(t, y)

    # --- Dekodierung ---------------------------------------------------------------------------
    def _dekodierung_einrichten(self) -> None:
        b = self.kopf.aktuelles_band
        if not b or b.modus not in PERIODE_S:
            self.sammler = None
            return
        if self.dekodierer is None:
            self.dekodierer = Dekodierer(self._dekodiert.emit)
        self.dekodierer.eigen = self.e.station.rufzeichen
        self.dekodierer.driftsuche = self.wasserfall.driftsuche.isChecked()
        self.sammler = SlotSammler(b.modus, self.dekodierer.slot_fertig)

    def _driftsuche(self, an: bool) -> None:
        if self.dekodierer:
            self.dekodierer.driftsuche = an
            if not an:
                self.dekodierer.drift_hz_s = 0.0

    def _ergebnis(self, erg: SlotErgebnis) -> None:
        """Im GUI-Thread: Dekodierungen eines Slots anzeigen, Karte und ALL.TXT fortschreiben."""
        utc = time.strftime("%H%M%S", time.gmtime(erg.beginn))
        eigen = self.e.station.rufzeichen.upper()
        rx = self.bedienung.rx_hz.value()
        drift = f", Drift {erg.drift_hz_s:+.1f} Hz/s" if self.wasserfall.driftsuche.isChecked() else ""
        self.activity.liste.trennlinie(f"—— {time.strftime('%H:%M:%S', time.gmtime(erg.beginn))} {erg.modus} "
                                       f"——  {len(erg.dekodierungen)} Dekodierungen, {erg.rechenzeit_s:.1f} s"
                                       + drift + (f", nur {erg.fuellung:.0%} Daten" if erg.fuellung < 0.95 else ""))
        if self.wasserfall.driftsuche.isChecked():
            self.wasserfall.drift.setText(f"Drift: {erg.drift_hz_s:+.1f} Hz/s")
        dial = self.kopf.dial.value() * 1e6
        zeilen = []
        for d in erg.dekodierungen:
            woerter = d.text.split()
            an_mich = bool(eigen) and eigen in woerter
            art = "an_mich" if an_mich else "cq" if woerter and woerter[0] == "CQ" else ""
            hinweis = ""
            if d.sender and d.locator:
                lage = self.karte.melde_station(d.sender, d.locator, erg.beginn)
                if lage:
                    hinweis = f"{d.sender} {d.locator}: {lage[0]:.0f} km, {lage[1]:.0f}°"
            if d.drift_hz_s:
                hinweis += f"  (Drift {d.drift_hz_s:+.0f} Hz/s)"
            werte = (utc, d.snr_db, d.dt, int(round(d.freq_hz)), d.text)
            self.activity.liste.zeile(*werte, hervorheben=art, daten=d, hinweis=hinweis.strip())
            if an_mich or abs(d.freq_hz - rx) <= 60:
                self.bedienung.rx_liste.zeile(*werte, hervorheben=art, daten=d, hinweis=hinweis.strip())
            zeilen.append(alltxt.zeile(erg.beginn, dial, "Rx", erg.modus, d.snr_db, d.dt, d.freq_hz, d.text))
            reporter = self._psk_reporter()
            if reporter and d.sender:
                reporter.add(d.sender, d.snr_db, dial + d.freq_hz, erg.modus, erg.beginn, d.locator)
        try:
            alltxt.anhaengen(zeilen)
        except OSError:
            log.exception("ALL.TXT nicht schreibbar")

    def _psk_reporter(self) -> pskreporter.Reporter | None:
        """PSK Reporter nur, wenn eingeschaltet, Station vollständig und ein echter Empfänger läuft."""
        if not self.e.dienste.pskreporter or self.empfang.art in ("", "datei"):
            return None
        s = self.e.station
        if self.psk is None or self.psk.receiver.callsign != s.rufzeichen:
            try:
                self.psk = pskreporter.Reporter(pskreporter.Receiver(s.rufzeichen, s.locator[:6]), dry_run=False)
            except pskreporter.ReportError as exc:
                self.statusBar().showMessage(f"PSK Reporter: {exc}")
                self.e.dienste.pskreporter = False
                return None
        return self.psk

    def _psk_senden(self) -> None:
        r = self.psk
        if r is None or not self.e.dienste.pskreporter:
            return

        def senden():
            try:
                n = r.flush()
                if n:
                    log.info("PSK Reporter: %d Meldungen gesendet", n)
            except OSError as exc:
                log.warning("PSK Reporter: Senden fehlgeschlagen: %s", exc)

        threading.Thread(target=senden, daemon=True).start()

    def _uebernehmen(self, d) -> None:
        """Doppelklick auf eine Dekodierung: Gegenstation und RX-Frequenz übernehmen (wie WSJT-X)."""
        if d.sender:
            self.bedienung.dx_ruf.setText(d.sender)
        if d.locator:
            self.bedienung.dx_loc.setText(d.locator)
        self.bedienung.rx_hz.setValue(int(round(d.freq_hz)))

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
