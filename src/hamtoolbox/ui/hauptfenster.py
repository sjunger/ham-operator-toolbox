"""Hauptfenster: Kopfleiste oben, links Reiter (Band Activity, Karte, Wasserfall), rechts Bedienung."""

from __future__ import annotations

import logging
import threading
import time

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QSizePolicy, QSplitter,
                               QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

from hamtoolbox.ui import Teiler
from hamtoolbox import __version__, geraete
from hamtoolbox.dienste import adif, alltxt, baender, konfiguration, pskreporter, zeit
from hamtoolbox.dienste.standort import parse_location
from hamtoolbox.empfang import Empfang
from hamtoolbox.modi.ablauf import Dekodierer, SlotErgebnis, SlotSammler
from hamtoolbox.geraete.basis import TxSenke
from hamtoolbox.geraete import freigabe, sicherheit
from hamtoolbox.geraete.sicherheit import SendeSperre
from hamtoolbox.modi import sender as sendemodul
from hamtoolbox.ui import zustand
from hamtoolbox.modi import betriebsarten as ba
from hamtoolbox.modi import cw
from hamtoolbox.modi.qso import QsoAblauf, QsoDaten
from hamtoolbox.ui.dialoge import BakeDialog, LogDialog, LogVorgaben, TestgeneratorDialog
from hamtoolbox.ui.bedienung import BandActivity, Bedienung
from hamtoolbox.ui.einstellungen_dialog import EinstellungenDialog
from hamtoolbox.dsp.bake import BakenNachfuehrung
from hamtoolbox.dsp.kanal import UsbDemodulator
from hamtoolbox.modi import jtty as jttymodul
from hamtoolbox.modi import hell as hellmodul
from hamtoolbox.modi import kgstv as kgstvmodul
from hamtoolbox.modi.kgstv import modem as kgstv_modem
from hamtoolbox.modi import olivia as oliviamodul
from hamtoolbox.modi import psk as pskmodul
from hamtoolbox.modi import rtty as rttymodul
from hamtoolbox.ui.jtty_ansicht import JttyAnsicht
from hamtoolbox.ui.hell_ansicht import HellAnsicht
from hamtoolbox.ui.kgstv_ansicht import KgstvAnsicht
from hamtoolbox.ui.packet_ansicht import PacketAnsicht
from hamtoolbox.ui.freedv_ansicht import FreedvAnsicht
from hamtoolbox.modi import freedv as freedvmodul
from hamtoolbox.modi import packet as packetmodul
from hamtoolbox.ui.klartext_ansicht import KlartextAnsicht
from hamtoolbox.ui.sstv_ansicht import SstvAnsicht
from hamtoolbox.ui.datv_ansicht import DatvAnsicht
from hamtoolbox.ui.atv_ansicht import AtvAnsicht
from hamtoolbox.modi.sstv import dekoder as sstv_dekoder
from hamtoolbox.modi.sstv import sender as sstv_sender
from hamtoolbox.ui.karte import Karte
from hamtoolbox.ui.kopfleiste import Kopfleiste, familie
from hamtoolbox.ui.wasserfall import Wasserfall

log = logging.getLogger(__name__)


class Hauptfenster(QMainWindow):
    _zeit_geprueft = Signal(object)
    _dekodiert = Signal(object)
    _tx_ende = Signal(object)
    _bake_gemessen = Signal(object)
    _jtty_meldung = Signal(object)
    _himmel_geladen = Signal(object)
    _upload_fertig = Signal(str, object, object)       # Dienst, Logbuch-Indizes, Ergebnisse
    _laender_geladen = Signal(object)
    _dxped_geladen = Signal(object)
    _js8_dekodiert = Signal(object)                    # (Submodus, [Empfangen], Dial)
    _cat_frequenz = Signal(float)                      # am CAT-Transceiver eingestellte Frequenz (Hz)
    _cluster_spot = Signal(object)                     # dxcluster.Spot (aus dem Verbindungsfaden)
    _cluster_zustand = Signal(str)
    _aprsis_zustand = Signal(str)                      # aus dem APRS-IS-Faden

    def __init__(self, e: konfiguration.Einstellungen | None = None, ntp_pruefen: bool = True):
        super().__init__()
        self.e = e or konfiguration.lade()
        # Nur Einstellungen aus der Datei beim Schließen zurückschreiben – mit übergebenen Einstellungen
        # (Tests, Messskripte, Prüfungen) bleibt die Datei des Nutzers unangetastet.
        self._sitzung_speichern = e is None
        from hamtoolbox.dienste import profile as profilmodul
        profilmodul.einrichten(self.e)               # Stations- und Ausrüstungsprofile, Logdatei des Profils
        self.setWindowTitle(f"HAM Operator Toolbox {__version__}")
        sicherheit.FREIGABE.klasse = self.e.station.klasse or "A"
        sicherheit.FREIGABE.labor = False                # Labor-Modus gilt nur, bis die App beendet wird
        sicherheit.FREIGABE.contest = bool(self.e.sitzung.contest)
        self.resize(1400, 860)
        self.empfang = Empfang(fft=self.e.anzeige.spektrum_fft)
        try:
            self.baender = baender.lade()
        except baender.BandFehler as exc:
            QMessageBox.warning(self, "Band table", f"{exc}\nUsing the default table.")
            self.baender = baender.lade_text(baender.vorlage_text())

        zentral = QWidget()
        lay = QVBoxLayout(zentral)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kopf = Kopfleiste()
        lay.addWidget(self.kopf)
        # Arbeitsplätze: je Betriebsart eine eigene, feste Aufteilung (Trennlinien je Arbeitsplatz gemerkt).
        # Wasserfall, Band Activity und Karte gibt es nur einmal; sie wandern in den aktiven Arbeitsplatz.
        self.stapel = QStackedWidget()
        from hamtoolbox.ui.umbruch import UmbruchReiter
        self.reiter = UmbruchReiter()                   # linke Reiter des Arbeitsplatzes FT8 & Co.
        self.activity = BandActivity()
        self.karte = Karte()
        self.wasserfall = Wasserfall(zeilen=self.e.anzeige.wasserfall_zeilen)
        self.wasserfall.setze_pegel(self.e.anzeige.wasserfall_min_db, self.e.anzeige.wasserfall_max_db)
        self._seite_ba, self._seite_wf, self._seite_karte = self._platz(), self._platz(), self._platz()
        self._seite_ba.layout().addWidget(self.activity)
        self._seite_wf.layout().addWidget(self.wasserfall)
        self._seite_karte.layout().addWidget(self.karte)
        self.karte_seite = self._seite_karte
        self._kombi = Teiler(Qt.Orientation.Vertical)
        self._kombi.setChildrenCollapsible(False)       # keine Ansicht auf null Höhe zusammenklappen
        self._kombi_groessen: list[int] | None = None
        self.reiter.addTab(self._seite_ba, "Band Activity")
        self.reiter.addTab(self._kombi, "Band Activity + Waterfall")
        self.reiter.addTab(self._seite_wf, "Waterfall")
        self.reiter.addTab(self._seite_karte, "Map")
        from hamtoolbox.ui.meteor_ansicht import MeteorAnsicht
        self.meteor = MeteorAnsicht()
        self.reiter.addTab(self.meteor, "Meteor-Scatter")
        self.es = MeteorAnsicht(es=True)
        self.reiter.addTab(self.es, "Sporadic-E")
        from hamtoolbox.ui.eme_ansicht import EmeAnsicht
        self.eme = EmeAnsicht()
        self.eme.setze_station(self.e.eme)
        self.reiter.addTab(self.eme, "EME")
        from hamtoolbox.ui.flugscatter_ansicht import FlugscatterAnsicht
        self.flug = FlugscatterAnsicht()
        self.flug.setze_einstellung(self.e.flugscatter)
        self.reiter.addTab(self.flug, "Airplane Scatter")
        from hamtoolbox.ui.regenscatter_ansicht import RegenscatterAnsicht
        self.regen = RegenscatterAnsicht(self.e.station.locator)          # Q65: Reiter; CW: rechts im Arbeitsplatz
        self._regen_seite = self._platz()
        self._regen_seite.layout().addWidget(self.regen)
        self.reiter.addTab(self._regen_seite, "Rain Scatter")
        from hamtoolbox.ui.ausbreitung_ansicht import AusbreitungsAnsicht
        self.ausbreitung = AusbreitungsAnsicht()
        self._ab_seite = self._platz()                                     # leer, solange die Karten im Fenster sind
        self._ab_seite.layout().addWidget(self.ausbreitung)
        self._ab_fenster = None
        self.reiter.addTab(self._ab_seite, "Propagation")
        self._regen_platz_cw = self._platz()
        self._regen_platz_cw.hide()
        self.reiter.currentChanged.connect(self._reiter_gewechselt)
        self.jtty = JttyAnsicht()
        self.klartext = KlartextAnsicht()
        self.klartext_empf = None          # PSK-, RTTY-, Olivia-, Hell- oder Packet-Empfänger
        self._letzte_packet: set[bytes] = set()
        self.hell = HellAnsicht()
        self.sstv = SstvAnsicht()
        self.kgstv = KgstvAnsicht()
        self.packet = PacketAnsicht()
        self.freedv = FreedvAnsicht()
        from hamtoolbox.ui.m17_ansicht import M17Ansicht
        self.m17a = M17Ansicht()
        self._m17_tx = None
        from hamtoolbox.ui.hoer_ansicht import HoerAnsicht
        self.hoera = HoerAnsicht()
        self._hoer = None                   # Demodulator im Hörbetrieb
        self._cw_leser = None               # CwLeser bei Betriebsart CW
        from hamtoolbox.ui.freedata_ansicht import FreedataAnsicht
        self.freedata = FreedataAnsicht()
        self._fd = None                     # (Station, Empfänger) solange ein FreeDATA-Band gewählt ist
        self._fd_tx = None                  # Sendegerät, solange „Senden freigeben“ gilt
        from hamtoolbox.ui.ardop_ansicht import ArdopAnsicht
        self.ardop = ArdopAnsicht()
        self._ardop = None                  # Station (mit Modem), solange ein ARDOP-Band gewählt ist
        self._ardop_tx = None               # (Sendegerät, Art), solange „Enable TX“ gilt
        from hamtoolbox.ui.cw_ansicht import CwAnsicht
        self.cwa = CwAnsicht()
        from hamtoolbox.ui.js8_ansicht import Js8Ansicht
        self.js8 = Js8Ansicht(self.e.js8)
        self._js8 = None                    # (Protokoll, Sendefolge) solange ein JS8-Band gewählt ist
        self._js8_tx = None                 # Sendegerät, solange „Senden freigeben“ gilt
        self._js8_hb_zuletzt = 0.0
        self._freedv_tx: tuple | None = None          # (Gerät, FreedvQuelle, Mikrofon oder None, Zeitgeber)
        self._freedv_ton = None                       # Tonausgabe während des Empfangs
        self.sstv_dek: sstv_dekoder.SstvDekoder | None = None
        self.datv = DatvAnsicht()
        self._datv: tuple | None = None   # (Gerät, Quelle) während einer DATV-Sendung
        self._datv_rx: tuple | None = None  # (Gerät, DatvEmpfang, Bildnummer) während des DATV-Empfangs
        self._datv_takt = QTimer(self)
        self._datv_takt.timeout.connect(self._datv_empfang_anzeigen)
        self.atv = AtvAnsicht()
        self._atv: tuple | None = None      # (Gerät, AtvQuelle) während einer ATV-Sendung
        self._atv_rx: tuple | None = None   # (Gerät, AtvEmpfang, Bildnummer) während des ATV-Empfangs
        self._atv_takt = QTimer(self)
        self._atv_takt.timeout.connect(self._atv_empfang_anzeigen)
        self.bedienung = Bedienung()
        self.bedienung.dx_loc.textChanged.connect(       # Rain Scatter: Gegenstation aus DX Grid
            lambda t: self.regen.gegen.setText(t.strip()) if t.strip() else None)
        self._arbeitsplaetze_bauen()
        from hamtoolbox.ui import formulare_ausrichten
        formulare_ausrichten(self.stapel)
        from hamtoolbox.ui.umbruch import hoehe_sichern
        for ansicht in (self.cwa, self.js8, self.freedata, self.ardop, self.packet, self.jtty, self.klartext, self.hell,
                        self.sstv, self.kgstv, self.freedv, self.m17a, self.hoera, self.datv, self.atv):
            hoehe_sichern(ansicht)
        lay.addWidget(self.stapel, 1)
        lay.addWidget(self._sendeleiste_bauen())
        self.setCentralWidget(zentral)

        from hamtoolbox.ui.statuszeile import Statuszeile
        self.setStatusBar(Statuszeile(self))
        menue = self.menuBar().addMenu("HAM Operator Toolbox")
        self.profil_menue = self.menuBar().addMenu("Profiles")
        self.profil_menue.aboutToShow.connect(self._profil_menue_fuellen)
        from PySide6.QtWidgets import QMenu, QToolButton
        self._profil_anzeige = QToolButton()                    # Fußleiste: aktive Konfiguration, Klick schaltet um
        self._profil_anzeige.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._profil_anzeige.setAutoRaise(True)
        self._profil_anzeige.setToolTip("Switch configuration or edit profiles")
        self._fuss_menue = QMenu(self._profil_anzeige)
        self._fuss_menue.aboutToShow.connect(lambda: self._konfig_menue(self._fuss_menue))
        self._profil_anzeige.setMenu(self._fuss_menue)
        self.statusBar().addPermanentWidget(self._profil_anzeige)
        einst = QAction("Settings …", self)
        einst.setMenuRole(QAction.MenuRole.PreferencesRole)
        einst.triggered.connect(self.einstellungen)
        menue.addAction(einst)
        baender_aktion = QAction("Bands and modes …", self)
        baender_aktion.triggered.connect(self.baender_bearbeiten)
        menue.addAction(baender_aktion)
        test = QAction("Test generator …", self)
        test.triggered.connect(self.testgenerator)
        menue.addAction(test)
        logbuch_aktion = QAction("Log …", self)
        logbuch_aktion.setShortcut("Ctrl+L")
        logbuch_aktion.triggered.connect(self.logbuch_zeigen)
        menue.addAction(logbuch_aktion)
        ordner_aktion = QAction("Open log directory", self)     # wie WSJT-X: ALL.TXT, hamtoolbox.log, crash.log
        ordner_aktion.triggered.connect(self.log_ordner_oeffnen)
        menue.addAction(ordner_aktion)
        listen_aktion = QAction("Blacklist and Wish List …", self)
        listen_aktion.setShortcut("Ctrl+B")
        listen_aktion.triggered.connect(lambda: self.activity._listen())
        menue.addAction(listen_aktion)
        dxped_aktion = QAction("DXpeditions …", self)
        dxped_aktion.setShortcut("Ctrl+D")
        dxped_aktion.triggered.connect(self.dxpeditionen_zeigen)
        menue.addAction(dxped_aktion)
        cluster_aktion = QAction("DX-Cluster …", self)
        cluster_aktion.setShortcut("Ctrl+K")
        cluster_aktion.triggered.connect(self.dxcluster_zeigen)
        menue.addAction(cluster_aktion)
        self.rotor_aktion = QAction("Rotator …", self)
        self.rotor_aktion.setShortcut("Ctrl+R")
        self.rotor_aktion.triggered.connect(self.rotor_zeigen)
        menue.addAction(self.rotor_aktion)
        karten_aktion = QAction("Propagation maps …", self)
        karten_aktion.setShortcut("Ctrl+P")
        karten_aktion.setToolTip("Maps for tropo, MUF and aurora, in every mode")
        karten_aktion.triggered.connect(self.ausbreitung_zeigen)
        menue.addAction(karten_aktion)
        from hamtoolbox.ui.rotor_ansicht import RotorFenster
        from hamtoolbox.ui.rotor_dienst import RotorDienst
        self.rotor_dienst = RotorDienst(self)
        self._rotor_fenster = RotorFenster(self.e.rotor, self.rotor_dienst)
        self._menue_zusatz = lambda m, ruf, loc: self.rotor_menue(m, ruf, loc)
        for ansicht in (self.js8, self.packet, self.karte):
            ansicht.menue_zusatz = self._menue_zusatz
        self._rotor_folgen_takt = QTimer(self)                  # „Rotor folgt dem QSO“: erst nach 1,5 s Ruhe
        self._rotor_folgen_takt.setSingleShot(True)
        self._rotor_folgen_takt.timeout.connect(self._rotor_folgt_qso)
        self._rotor_zuletzt_gefolgt: tuple[str, str] | None = None
        for feld in (self.bedienung.dx_ruf, self.bedienung.dx_loc):
            feld.textChanged.connect(lambda _t: self._rotor_fenster.isVisible() and self._rotor_gegenstation())
            feld.textChanged.connect(lambda _t: self.e.rotor.folgt_qso and self._rotor_folgen_takt.start(1500))
        self.bedienung.rotor_knopf.clicked.connect(lambda: self._rotor_zur_gegenstation(melden=True))
        from hamtoolbox.ui.dxcluster_ansicht import DXClusterFenster
        self._cluster_fenster = DXClusterFenster()
        self._cluster_fenster.menue_zusatz = self._menue_zusatz
        self._cluster_fenster.abstimmen.connect(self._cluster_abstimmen)
        self._cluster = None
        self._cluster_gemeldet: dict[str, float] = {}
        self._cluster_spot.connect(self._cluster_neu)
        self._cat_frequenz.connect(self._cat_folgen)
        self._cluster_zustand.connect(self._cluster_fenster.setze_zustand)
        self._log_fenster = None
        self._log_pfad = (adif.datei(), getattr(self.e, "station_aktiv", ""))
        self._upload_fertig.connect(self._upload_ergebnis)
        bake = QAction("CW beacon …", self)
        bake.triggered.connect(self.bake)
        menue.addAction(bake)
        self.contest_aktion = QAction("Contest mode (band plan as recommendation only)", self)
        self.contest_aktion.setCheckable(True)
        self.contest_aktion.setChecked(sicherheit.FREIGABE.contest)
        self.contest_aktion.setToolTip("Transmit also outside the band plan segments of the mode, e.g. Feld-Hell "
                                       "on the contest frequencies of the Feld Hell Club. Bands, license class and bandwidth "
                                       "under the German amateur radio ordinance as well as beacon, repeater and FM segments still apply.")
        self.contest_aktion.toggled.connect(self._contest)
        menue.addAction(self.contest_aktion)
        self.labor_aktion = QAction("Lab mode (transmit via cable only)", self)
        self.labor_aktion.setCheckable(True)
        self.labor_aktion.toggled.connect(self._labor)
        menue.addAction(self.labor_aktion)
        self.pruefplatz_aktion = QAction("Test bench … (lab mode)", self)
        self.pruefplatz_aktion.setToolTip("Measure unwanted emissions of a transmitter per band with a second SDR and "
                                          "calibrate its corrections – the basis for releasing it for normal operation")
        self.pruefplatz_aktion.setEnabled(False)
        self.pruefplatz_aktion.triggered.connect(self.pruefplatz)
        menue.addAction(self.pruefplatz_aktion)
        self.es_aktion = QAction("Sporadic-E tab (FT8/FT4/Q65 on 10/6/4/2 m)", self)
        self.es_aktion.setCheckable(True)
        self.es_aktion.setChecked(self.e.sitzung.es_reiter)
        self.es_aktion.toggled.connect(self._es_reiter)
        menue.addAction(self.es_aktion)
        self.eme_aktion = QAction("EME tab (Q65/JT65/JT4 from 6 m)", self)
        self.eme_aktion.setCheckable(True)
        self.eme_aktion.setChecked(self.e.sitzung.eme_reiter)
        self.eme_aktion.toggled.connect(self._eme_reiter)
        menue.addAction(self.eme_aktion)
        self.as_aktion = QAction("Airplane scatter tab (2 m to 13 cm)", self)
        self.as_aktion.setCheckable(True)
        self.as_aktion.setChecked(self.e.sitzung.as_reiter)
        self.as_aktion.toggled.connect(self._as_reiter)
        menue.addAction(self.as_aktion)
        self.rs_aktion = QAction("Rain scatter tab (Q65/CW on 3 cm, experimental)", self)
        self.rs_aktion.setCheckable(True)
        self.rs_aktion.setChecked(self.e.sitzung.rs_reiter)
        self.rs_aktion.toggled.connect(self._rs_reiter)
        menue.addAction(self.rs_aktion)
        self.ab_aktion = QAction("Propagation tab (maps for tropo, MUF and aurora)", self)
        self.ab_aktion.setCheckable(True)
        self.ab_aktion.setChecked(self.e.sitzung.ausbreitung_reiter)
        self.ab_aktion.toggled.connect(self._ausbreitung_reiter)
        menue.addAction(self.ab_aktion)
        update_aktion = QAction("Check for updates …", self)
        update_aktion.setMenuRole(QAction.MenuRole.ApplicationSpecificRole)
        update_aktion.triggered.connect(lambda: self.update_zeigen())
        menue.addAction(update_aktion)
        ueber = QAction("About HAM Operator Toolbox", self)
        ueber.setMenuRole(QAction.MenuRole.AboutRole)
        ueber.triggered.connect(self.ueber)
        menue.addAction(ueber)

        self.kopf.setze_msk_periode(self.e.sitzung.msk_periode)
        self.kopf.msk_periode_geaendert.connect(lambda p: setattr(self.e.sitzung, "msk_periode", p))
        self.bedienung.anteil.setValue(self.e.sitzung.wspr_anteil)
        self.bedienung.anteil.valueChanged.connect(lambda v: setattr(self.e.sitzung, "wspr_anteil", v))
        self.kopf.setze_fst4_periode("FST4", self.e.sitzung.fst4_periode)
        self.kopf.setze_fst4_periode("FST4W", self.e.sitzung.fst4w_periode)
        self.kopf.fst4_periode_geaendert.connect(
            lambda fam, p: setattr(self.e.sitzung, "fst4w_periode" if fam == "FST4W" else "fst4_periode", p))
        self.kopf.band_gewaehlt.connect(self._band)
        self.kopf.sondermodus.connect(self._reiter_fuer)
        self.kopf.dial_geaendert.connect(self._dial)
        self.kopf.empfaenger_gewaehlt.connect(self._empfaenger)
        self.kopf.empfang_umschalten.connect(self._empfang)
        self.wasserfall.rx_audio_gewaehlt.connect(lambda f: self.bedienung.rx_hz.setValue(int(f)))
        self.bedienung.rx_audio_geaendert.connect(lambda _: self._marker())
        self.bedienung.rx_audio_geaendert.connect(
            lambda f: setattr(self.dekodierer, "f_rx", float(f)) if self.dekodierer else None)
        self.bedienung.tx_audio_geaendert.connect(lambda _: self._marker())
        self.bedienung.tx_audio_geaendert.connect(lambda _: self._leistung_zeigen())
        self._zeit_geprueft.connect(self.kopf.zeige_zeitpruefung)
        self._dekodiert.connect(self._ergebnis)
        self.activity.liste.doppelklick.connect(self._uebernehmen)
        self.wasserfall.station_gewaehlt.connect(self._uebernehmen)
        self.bedienung.rx_liste.doppelklick.connect(self._uebernehmen)
        self.activity.liste.rechtsklick.connect(self._stationsmenue)
        self.activity.filter_geaendert.connect(self._zugaenge_speichern)     # Filter und Listen sofort sichern
        self.bedienung.rx_liste.rechtsklick.connect(self._stationsmenue)
        self.wasserfall.station_rechtsklick.connect(self._stationsmenue)
        self.wasserfall.korrektur.valueChanged.connect(lambda _: self._dial(self._dial_hz()))
        self.wasserfall.korrektur_gewaehlt.connect(lambda k: self.wasserfall.korrektur.setValue(int(round(k))))
        self.wasserfall.driftsuche.toggled.connect(self._driftsuche)
        self.sammler: SlotSammler | None = None
        self._breit = self._breit_empf = None          # Packet 9600 Bd: Breitkanal 48 kS/s
        self.dekodierer: Dekodierer | None = None
        self.psk: pskreporter.Reporter | None = None
        # --- Senden (Phase 3) ---
        self.qso = QsoAblauf(self.e.station.rufzeichen, self.e.station.locator)
        self.aussendung: sendemodul.Aussendung | None = None
        self.tx_geraet: TxSenke | None = None
        self._tx_kennung = ""
        self._experimentell_bestaetigt: set[str] = set()
        self._testauftraege: list[dict] = []
        self._bake: dict | None = None
        self._pegel_puffer = np.zeros(0, np.complex64)
        self._letzte_tx: tuple[float, str] | None = None
        self._tx_ende.connect(self._aussendung_fertig)
        self._bake_gemessen.connect(self._bake_messung)
        self.baken_nf: BakenNachfuehrung | None = None
        self.jtty_empf: jttymodul.JttyEmpfaenger | None = None
        self._usb = UsbDemodulator()
        self._jtty_meldung.connect(self._jtty_empfangen)
        self.jtty.senden.connect(self._jtty_senden)
        self.jtty.stopp.connect(self.halt_tx)
        self.klartext.senden.connect(self._klartext_senden)
        self.hell.senden.connect(self._klartext_senden)
        self.klartext.schleife.senden_fn = self._klartext_senden
        self.hell.schleife.senden_fn = self._klartext_senden
        self.klartext.schleife.meldung.connect(self.statusBar().showMessage)
        self.hell.schleife.meldung.connect(self.statusBar().showMessage)
        self.hell.stopp.connect(self.halt_tx)
        self.klartext.stopp.connect(self.halt_tx)
        self.klartext.loggen.connect(lambda: self._klartext_loggen(self.klartext))
        self.hell.loggen.connect(lambda: self._klartext_loggen(self.hell))
        for ansicht in (self.klartext, self.hell):
            ansicht.qso.logbuch_fn = self._logsaetze
        self.klartext.einstellungen_geaendert.connect(self._klartext_einstellen)
        self.klartext.marker.bewerten = self._klartext_bewerten
        self.activity.filter_geaendert.connect(self.klartext.markierung_erneuern)
        self.klartext.station_rechtsklick.connect(
            lambda ruf, pos: self._stationsmenue(type("Station", (), {"sender": ruf, "klartext": True})(), pos))
        self.bedienung.rx_audio_geaendert.connect(
            lambda f: self.klartext_empf.setze_frequenz(float(f)) if self.klartext_empf else None)
        self.sstv.senden.connect(self._sstv_senden)
        self.kgstv.bild_senden.connect(self._kgstv_bild_senden)
        self.kgstv.text_senden.connect(self._kgstv_text_senden)
        self.kgstv.stopp.connect(self.halt_tx)
        self.packet.senden.connect(self._packet_senden)
        self.freedv.ptt.connect(self._freedv_ptt)
        self.m17a.ptt.connect(self._m17_ptt)
        self.hoera.filter_geaendert.connect(self._hoer_filter)
        self.hoera.agc.toggled.connect(lambda an: setattr(self._hoer, "agc", an) if self._hoer else None)
        self.freedata.freigabe_geaendert.connect(self._fd_freigabe)
        self.ardop.freigabe_geaendert.connect(self._ardop_freigabe)
        self.ardop.bandbreite_geaendert.connect(lambda hz: self._ardop and self._ardop.setze_bandbreite(hz))
        self.ardop.schnittstelle_geaendert.connect(self._ardop_schnittstelle)
        self.js8.freigabe_geaendert.connect(self._js8_freigabe)
        self.js8.senden.connect(self._js8_text_senden)
        self.js8.abbrechen.connect(self._js8_abbrechen)
        self.js8.heartbeat.connect(lambda: self._js8_heartbeat(von_hand=True))
        self.js8.cq.connect(self._js8_cq)
        self.js8.submodus_geaendert.connect(lambda _: self._js8_submodus())
        self.js8.einstellung_geaendert.connect(self._einstellungen_merken_js8)
        self.js8.offset_gewaehlt.connect(lambda f: (self.bedienung.rx_hz.setValue(f), self.bedienung.tx_hz.setValue(f)))
        self._js8_dekodiert.connect(self._js8_ergebnis)
        self.js8.loggen.connect(self._js8_loggen)
        self.bedienung.log_qso.clicked.connect(self._loggen_von_hand)
        self.bedienung.contest.setCurrentIndex(max(0, self.bedienung.contest.findData(self.e.contest.art)))
        self.bedienung.nummer.setValue(max(1, self.e.contest.naechste_nr))
        self.bedienung.contest.currentIndexChanged.connect(lambda _i: self._contest_art(True))
        self.bedienung.nummer.valueChanged.connect(lambda _v: self._contest_art(True))
        self._contest_art(False)
        self._profil_zeigen()
        self.cwa.starten.connect(self._bake_starten)
        self.cwa.stopp.connect(self.halt_tx)
        self.cwa.lesen_geaendert.connect(self._cw_lesen_einrichten)
        self.bedienung.rx_hz.valueChanged.connect(self._cw_lesen_ton)
        self.meteor.periode_gewaehlt.connect(lambda erste: (self.bedienung.gerade if erste
                                                             else self.bedienung.ungerade).setChecked(True))
        self._himmel_geladen.connect(self.meteor.setze_daten)
        self._himmel_geladen.connect(self.es.setze_daten)
        self._himmel_geladen.connect(self.eme.setze_daten)
        self.eme.periode_gewaehlt.connect(lambda erste: (self.bedienung.gerade if erste
                                                          else self.bedienung.ungerade).setChecked(True))
        self.eme.doppler_geaendert.connect(self._eme_doppler)
        self.eme.station_geaendert.connect(self._leistung_eme)
        for a in (self.datv, self.atv):
            a.frequenz.valueChanged.connect(lambda _: self._leistung_zeigen())
            a.frequenz.valueChanged.connect(lambda _: self._ausbreitung_tv())
        self.eme.echo_start.connect(self._echo_starten)
        self.eme.echo_stopp.connect(self._echo_stoppen)
        self._echo_lauf: threading.Event | None = None
        self._echo_sammler = None
        self._eme_takt = QTimer(self)
        self._eme_takt.timeout.connect(self._eme_doppler)
        self._eme_takt.start(1000)
        self.es.periode_gewaehlt.connect(lambda erste: (self.bedienung.gerade if erste
                                                         else self.bedienung.ungerade).setChecked(True))
        self.activity.setze_regeln(self.e.filter)
        self._laender = None
        self._gearbeitet = None
        self._gearbeitet_stand: tuple = ()
        self._laender_geladen.connect(lambda l: (setattr(self, "_laender", l), setattr(self, "_gearbeitet_stand", ()),
                                                 self._baender_anbieten()))
        self._cluster_einrichten()                     # DX-Cluster nur, wenn eingeschaltet
        self._aprsis = None
        self._aprsis_zustand.connect(lambda t: self.statusBar().showMessage(f"APRS-IS: {t}", 8000))
        self._aprsis_einrichten()                      # APRS-IS nur, wenn eingeschaltet
        self._rotor_einrichten()                       # Rotor nur, wenn in Einstellungen → Geräte vorhanden
        from hamtoolbox.dienste.dxpeditionen import Kalender
        self._dxped = Kalender()
        self._dxped_fenster = None
        self._dxped_gemeldet: dict[str, float] = {}
        self._dxped_geladen.connect(self._dxped_uebernehmen)
        threading.Thread(target=self._himmel_laden, args=(ntp_pruefen,), daemon=True, name="himmelsdaten").start()
        self.freedv.modus_geaendert.connect(lambda: self._dekodierung_einrichten() if self.empfang.laeuft
                                            else self._kopfzeile())
        self.packet.stopp.connect(self.halt_tx)
        self.sstv.stopp.connect(self.halt_tx)
        self.datv.starten.connect(self._datv_starten)
        self.datv.stoppen.connect(self._datv_stoppen)
        self.datv.empfangen.connect(self._datv_empfang_starten)
        self.datv.empfang_stoppen.connect(self._datv_empfang_stoppen)
        self.atv.starten.connect(self._atv_starten)
        self.atv.stoppen.connect(self._atv_stoppen)
        self.atv.empfangen.connect(self._atv_empfang_starten)
        self.atv.empfang_stoppen.connect(self._atv_empfang_stoppen)
        self.bedienung.rx_audio_geaendert.connect(
            lambda f: setattr(self.jtty_empf, "f0", float(f)) if self.jtty_empf else None)
        self.bedienung.enable_tx.toggled.connect(self._enable_tx)
        self.bedienung.halt_tx.clicked.connect(self.halt_tx)
        self.bedienung.tune.toggled.connect(self._tune)
        self.bedienung.auto_seq.toggled.connect(lambda an: setattr(self.qso, "auto_seq", an))
        self.bedienung.dx_ruf.textEdited.connect(lambda t: setattr(self.qso.qso, "dx", t.strip().upper()))
        self.bedienung.txvga.valueChanged.connect(self._txvga)
        self.kopf.sender.currentIndexChanged.connect(lambda _: self._sender_gewaehlt())
        self._sende_takt = QTimer(self)
        self._sende_takt.timeout.connect(self._senden_planen)
        self._sende_takt.timeout.connect(self._js8_takt)
        self._sende_takt.start(200)
        self._psk_takt = QTimer(self)
        self._psk_takt.timeout.connect(self._psk_senden)
        self._psk_takt.start(30_000)

        self.bedienung.rx_hz.setValue(int(self.e.sitzung.rx_audio_hz))
        self.bedienung.tx_hz.setValue(int(self.e.sitzung.tx_audio_hz))
        bed, sitz = self.bedienung, self.e.sitzung      # Schalter der letzten Sitzung
        bed.hold.setChecked(sitz.hold_tx)
        (bed.gerade if sitz.tx_gerade else bed.ungerade).setChecked(True)
        bed.auto_seq.setChecked(sitz.auto_seq)
        self._station_uebernehmen()
        self._geraete_liste()
        self._baender_anbieten()
        # gespeicherten Reiter nur übernehmen, wenn er zur Betriebsart passt (sonst wählt die Betriebsart)
        if 0 <= self.e.sitzung.reiter < self.reiter.count() and self.reiter.isTabVisible(self.e.sitzung.reiter):
            self.reiter.setCurrentIndex(self.e.sitzung.reiter)
        # Fenstergeometrie wird nicht mehr übernommen: Beim Öffnen füllt das Fenster den Bildschirm (zeigen())

        # CAT-Transceiver: S-Meter im Empfang, ALC/SWR beim Senden, Warnung bei übersteuertem Empfangsaudio
        self._cat_anzeige = QLabel("")
        self._cat_anzeige.setVisible(False)
        self.statusBar().addPermanentWidget(self._cat_anzeige)
        self._cat_uebersteuert = (0, 0.0)                 # (Zählerstand, bis wann die Warnung steht)
        self._cat_takt = QTimer(self)
        self._cat_takt.timeout.connect(self._cat_anzeigen)
        self._cat_takt.start(500)
        self._labor_anzeige = QLabel("LAB MODE – transmit via cable only")
        self._labor_anzeige.setStyleSheet("color:white; background:#b00020; font-weight:bold; padding:1px 6px")
        self._labor_anzeige.setVisible(False)
        self.statusBar().addPermanentWidget(self._labor_anzeige)
        self._pruefmodus_anzeigen()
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
        self.statusBar().showMessage(f"HAM Operator Toolbox {__version__} – ready")
        self._update_einrichten(ntp_pruefen)
        zustand.herstellen(self._merkbare(), self.e.sitzung.bedienelemente)
        self._rx_mit_band = True     # ab jetzt startet ein Bandwechsel den Empfang eines CAT-Transceivers

    # --- Update ----------------------------------------------------------------------------------
    def _update_einrichten(self, netz: bool) -> None:
        """Knopf in der Fußzeile (nur sichtbar, wenn es etwas Neues gibt), tägliche Suche, Ergebnis des letzten
        Austauschs. Gesucht wird nur im fertigen Paket; aus dem Quelltext nur über das Menü."""
        from PySide6.QtWidgets import QPushButton
        from hamtoolbox.dienste import aktualisieren
        from hamtoolbox.ui.regenscatter_ansicht import _Holer
        self._update_neu = None
        self._update_fenster = None
        self._beenden_ohne_frage = False
        self._update_knopf = QPushButton()
        self._update_knopf.setStyleSheet("color:white; background:#1b7f3b; font-weight:bold; padding:1px 8px")
        self._update_knopf.clicked.connect(lambda: self.update_zeigen(self._update_neu))
        self._update_knopf.hide()
        self.statusBar().addPermanentWidget(self._update_knopf)
        self._update_holer = _Holer(self)
        self._update_holer.fertig.connect(self._update_gesucht)
        o = aktualisieren.ort()
        if o is None:
            return
        erg = aktualisieren.ergebnis()
        if erg and erg.get("ok"):
            self.statusBar().showMessage(f"Updated from {erg.get('vorher')} to {erg.get('version')}", 30000)
        elif erg:
            QTimer.singleShot(1500, lambda: QMessageBox.warning(
                self, "Update", f"The update to version {erg.get('version')} could not be installed: "
                f"{erg.get('fehler')}\n\nVersion {__version__} is still in place."))
        threading.Thread(target=aktualisieren.aufraeumen, args=(o,), daemon=True, name="update-aufraeumen").start()
        if netz:
            self._update_takt = QTimer(self)
            self._update_takt.timeout.connect(self._update_suchen)
            self._update_takt.start(3600 * 1000)
            QTimer.singleShot(20000, self._update_suchen)        # nicht beim Start stören

    def _update_suchen(self) -> None:
        from hamtoolbox.dienste import aktualisieren
        d = self.e.dienste
        if d.updates and abs(time.time() - d.update_geprueft) >= aktualisieren.PRUEFEN_ALLE_S:
            self._update_holer.starten("suche", aktualisieren.suchen)

    def _update_gesucht(self, _art: str, erg) -> None:
        if isinstance(erg, Exception):
            log.info("Update check failed: %s", erg)
            return
        self.e.dienste.update_geprueft = time.time()
        self._update_neu = erg
        self._update_knopf.setVisible(erg is not None)
        if erg is not None:
            self._update_knopf.setText(f"Update: {erg.version}")
            self._update_knopf.setToolTip("A new version is available – click to see what is new")

    def update_zeigen(self, neu=None) -> None:
        from hamtoolbox.ui.update_dialog import UpdateDialog
        if self._update_fenster is None or not self._update_fenster.isVisible():
            self._update_fenster = UpdateDialog(self._update_einsetzen, neu, self)
            self._update_fenster.gefunden.connect(lambda n: self._update_gesucht("suche", n))
        self._update_fenster.show()
        self._update_fenster.raise_()
        self._update_fenster.activateWindow()

    def _update_einsetzen(self, plandatei) -> str | None:
        """Austausch anstoßen und die App beenden; nie während einer Aussendung."""
        from PySide6.QtWidgets import QApplication
        from hamtoolbox.dienste import aktualisieren
        if self._datv or self._atv or (self.aussendung and self.aussendung.laeuft):
            return "A transmission is running. Please stop it first."
        try:
            aktualisieren.starten(plandatei)
        except OSError as exc:
            return f"The update could not be started: {exc}"
        self._beenden_ohne_frage = True
        self.close()
        QApplication.quit()
        return None

    def log_ordner_oeffnen(self) -> None:
        """Log-Ordner im Explorer/Finder/Dateimanager öffnen."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from hamtoolbox.dienste import pfade
        ordner = pfade.log_dir()
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(ordner))):
            QMessageBox.information(self, "Log directory", f"The log directory is:\n{ordner}")

    def _merkbare(self) -> dict:
        """Bedienelemente, die über einen Neustart erhalten bleiben. Nicht hierher: was von selbst sendet (Enable
        TX, Baken, HB/AUTO, CQ beantworten, APRS-Bestätigungen), den Rotor bewegt, Testbetrieb, und was Band oder Gerät ohnehin setzen."""
        w, c, k = self.wasserfall, self._cluster_fenster, self.klartext       # Band-Activity-Filter: e.filter
        el = {
            "wasserfall_breit": w.breit_knopf, "wasserfall_schmal": w.schmal_knopf,
            "cluster_nur_band": c.nur_band, "cluster_nur_besondere": c.nur_besondere,
            "cw_wpm": self.cwa.wpm, "cw_traeger": self.cwa.traeger, "cw_anzahl": self.cwa.anzahl,
            "cw_ton_auto": self.cwa.ton_auto,
            "hoeren_lautstaerke": self.hoera.lautstaerke, "hoeren_sperre": self.hoera.sperre,
            "hoeren_agc": self.hoera.agc,
            "klartext_sperre": k.sperre, "klartext_afc": k.afc, "klartext_usos": k.usos,
            "klartext_cq_pause": k.schleife.pause, "klartext_cq_anzahl": k.schleife.anzahl,
            "hell_cq_pause": self.hell.schleife.pause, "hell_cq_anzahl": self.hell.schleife.anzahl,
            "packet_ssid": self.packet.ssid,
            "sstv_modus": self.sstv.modus,
            "kgstv_modulation": self.kgstv.modulation, "kgstv_faltung": self.kgstv.faltung,
            "kgstv_skala": self.kgstv.skala,
            "freedv_modus": self.freedv.modus, "freedv_sperre": self.freedv.sperre,
            "freedv_lautstaerke": self.freedv.lautstaerke,
            "m17_lautstaerke": self.m17a.lautstaerke,
            "freedata_bandbreite": self.freedata.bandbreite,
            "ardop_bandbreite": self.ardop.bandbreite, "ardop_fec": self.ardop.fec_modus,
            "ardop_schnittstelle": self.ardop.schnittstelle, "ardop_port": self.ardop.port,
            "atv_art": self.atv.art, "atv_ton": self.atv.ton, "atv_preemphase": self.atv.preemphase,
            "atv_rx_farbe": self.atv.rx_farbe, "atv_rx_ton": self.atv.rx_ton, "atv_lautstaerke": self.atv.lautstaerke,
            "meteor_elemente": self.meteor.elemente, "es_elemente": self.es.elemente,
            "eme_doppler": self.eme.doppler,
        }
        for name in ("symbolrate", "norm", "rahmen", "piloten", "t_mod", "t_schutz", "fec"):
            el["datv_" + name] = getattr(self.datv, name)
        return el

    def _himmel_laden(self, netz: bool) -> None:
        """Meteorströme, Länder und Sternbilder (Microsite) sowie die DXCC-Länderdatei (cty.dat), je 30 Tage
        zwischengespeichert, im Hintergrund laden."""
        from hamtoolbox.dienste import laender
        from hamtoolbox.himmel import daten
        try:
            self._himmel_geladen.emit(daten.laden(netz=netz))
        except Exception:  # Anzeige ohne Daten statt Absturz
            log.exception("Sky data could not be loaded")
        try:
            self._laender_geladen.emit(laender.laden(netz=netz))
        except Exception:
            log.exception("Country file could not be loaded")
        self._dxped_holen(netz)

    def _dxped_holen(self, netz: bool, erzwingen: bool = False) -> None:
        """DXpeditionskalender (NG3K ADXO, DX-World), einen Tag zwischengespeichert."""
        from hamtoolbox.dienste import dxpeditionen
        try:
            self._dxped_geladen.emit(dxpeditionen.laden(netz=netz, erzwingen=erzwingen))
        except Exception:
            log.exception("DXpedition calendar could not be loaded")
            self._dxped_geladen.emit(self._dxped)

    def _dxped_uebernehmen(self, k) -> None:
        self._dxped = k
        if self._dxped_fenster is not None:
            self._dxped_fenster_fuellen()

    def _dxped_fenster_fuellen(self) -> None:
        from hamtoolbox.dienste import adif
        from hamtoolbox.ui.kopfleiste import familie
        modi = {familie(b.modus) for b in self.kopf._baender}
        pfad = adif.datei()
        gearbeitet = {r.get("CALL", "").upper() for r in (adif.lesen(pfad) if pfad.exists() else [])}
        self._dxped_fenster.setze_kalender(self._dxped, modi, gearbeitet)

    def dxpeditionen_zeigen(self) -> None:
        from hamtoolbox.ui.dxped_ansicht import DXpeditionFenster
        if self._dxped_fenster is None:
            self._dxped_fenster = DXpeditionFenster()
            self._dxped_fenster.menue_zusatz = self._menue_zusatz
            self._dxped_fenster.abstimmen.connect(self._dxped_abstimmen)
            self._dxped_fenster.neu_laden.connect(
                lambda: threading.Thread(target=self._dxped_holen, args=(True, True), daemon=True,
                                         name="dxpeditionen").start())
        self._dxped_fenster_fuellen()
        self._dxped_fenster.show()
        self._dxped_fenster.raise_()

    # --- Rotor -------------------------------------------------------------------------------------
    @property
    def rotor_aktiv(self) -> bool:
        return self.e.rotor.aktiv and self.rotor_dienst.verbunden

    def _rotor_einrichten(self) -> None:
        """Rotor nach Einstellungen → Geräte verbinden oder trennen; Rotorfunktionen ein- oder ausblenden."""
        r = self.e.rotor
        if r.aktiv:
            self.rotor_dienst.verbinden(r.host, r.port)
        else:
            self.rotor_dienst.trennen()
            self._rotor_fenster.hide()
        self.rotor_aktion.setVisible(r.aktiv)
        self.rotor_aktion.setEnabled(r.aktiv)
        for ansicht in (self.eme, self.flug, self.meteor):
            ansicht.setze_rotor(self.rotor_dienst if r.aktiv else None)
        self.bedienung.rotor_knopf.setVisible(r.aktiv)
        self._rotor_fenster.aktualisieren()

    def rotor_drehen(self, az: float, wer: str = "") -> None:
        """Antenne drehen (Rechtsklickmenüs, Knopf an DX Call, Rotor folgt dem QSO)."""
        if not self.rotor_aktiv:
            return
        self.rotor_dienst.fahren(az, 0.0, wer)
        self._rotor_fenster.zeige_ziel(az)
        self.statusBar().showMessage(f"Rotator → {az:.0f}°" + (f" ({wer})" if wer else ""), 5000)

    def locator_fuer(self, ruf: str) -> str:
        """Zuletzt bekannter Locator einer Station: gehört (Karte: FT8, JS8, APRS …), sonst aus dem Logbuch."""
        from hamtoolbox.dienste.filter import _basis
        ruf = ruf.strip().upper()
        basis = (_basis(ruf) or ruf).upper()
        for k in (ruf, basis):
            if k in self.karte.gehoert:
                return self.karte.gehoert[k][0]
        try:
            saetze = self._logsaetze()
        except OSError:
            saetze = []
        for r in reversed(saetze):
            call = str(r.get("CALL", r.get("call", ""))).upper()
            loc = str(r.get("GRIDSQUARE", r.get("gridsquare", ""))).strip()
            if loc and (call == ruf or (_basis(call) or call).upper() == basis):
                return loc
        return ""

    def rotor_menue(self, menue, ruf: str = "", locator: str = "", gebiet=None) -> None:
        """Bei eingerichtetem Rotor „Antenne drehen: kurzer/langer Weg“ ans Kontextmenü hängen. Richtung aus dem
        Locator (angegeben, gehört oder im Logbuch), sonst aus der Landesmitte (cty.dat)."""
        if not self.rotor_aktiv:
            return
        from hamtoolbox.ui.rotor_ansicht import richtung_zu
        if not locator and ruf:
            locator = self.locator_fuer(ruf)
        if gebiet is None and ruf and self._laender is not None:
            gebiet = self._laender.gebiet(ruf)
        w = richtung_zu(self.e.station.locator, locator, gebiet)
        if w is None:
            return
        kurz, lang, km, quelle = w
        zusatz = "" if quelle == "Locator" else f" (approx., {quelle})"
        menue.addSeparator()
        a = menue.addAction(f"Turn antenna: short path {kurz:.0f}°, {km:.0f} km{zusatz}")
        a.triggered.connect(lambda: self.rotor_drehen(kurz, ruf))
        b = menue.addAction(f"Turn antenna: long path {lang:.0f}°")
        b.triggered.connect(lambda: self.rotor_drehen(lang, f"{ruf} long path".strip()))

    def _rotor_zur_gegenstation(self, melden: bool = False) -> bool:
        """Antenne zur Gegenstation der Bedienung (DX Call/Grid; ohne Grid: gehört, Logbuch, Landesmitte)."""
        from hamtoolbox.ui.rotor_ansicht import richtung_zu
        b = self.bedienung
        ruf, loc = b.dx_ruf.text().strip().upper(), b.dx_loc.text().strip()
        if not self.rotor_aktiv or not (ruf or loc):
            return False
        gebiet = self._laender.gebiet(ruf) if ruf and self._laender is not None else None
        w = richtung_zu(self.e.station.locator, loc or (self.locator_fuer(ruf) if ruf else ""), gebiet)
        if w is None:
            if melden:
                self.statusBar().showMessage(f"Rotator: direction to {ruf or loc} unknown", 5000)
            return False
        self.rotor_drehen(w[0], ruf + ("" if w[3] == "Locator" else f", ca., {w[3]}"))
        return True

    def _rotor_folgt_qso(self) -> None:
        b = self.bedienung
        paar = (b.dx_ruf.text().strip().upper(), b.dx_loc.text().strip().upper())
        if not self.e.rotor.folgt_qso or len(paar[1]) < 4 or paar == self._rotor_zuletzt_gefolgt:
            return
        if self._rotor_zur_gegenstation():
            self._rotor_zuletzt_gefolgt = paar

    def rotor_zeigen(self) -> None:
        if not self.e.rotor.aktiv:
            return
        self._rotor_gegenstation()
        f = self._rotor_fenster
        f.aktualisieren()
        f.show()
        f.raise_()

    def _rotor_gegenstation(self) -> None:
        b = self.bedienung
        self._rotor_fenster.setze_gegenstation(self.e.station.locator, b.dx_ruf.text(), b.dx_loc.text())

    # --- DX-Cluster ----------------------------------------------------------------------------
    def dxcluster_zeigen(self) -> None:
        b = self.kopf.aktuelles_band
        self._cluster_fenster.aktuelles_band = adif.band(b.dial_hz) if b else ""
        self._cluster_fenster.show()
        self._cluster_fenster.raise_()

    def _cluster_einrichten(self) -> None:
        """Verbindung nach den Einstellungen (Dienste) auf- oder abbauen."""
        from hamtoolbox.dienste import dxcluster
        d = self.e.dienste
        soll = (d.dxcluster_adresse, self.e.station.rufzeichen) if d.dxcluster and self.e.station.rufzeichen else None
        ist = (f"{self._cluster.host}:{self._cluster.port}", self._cluster.rufzeichen) if self._cluster else None
        if soll and ist and dxcluster.adresse(soll[0]) == (self._cluster.host, self._cluster.port) \
                and soll[1].upper() == ist[1]:
            return
        if self._cluster is not None:
            self._cluster.stoppen()
            self._cluster = None
            self._cluster_fenster.setze_zustand("Off")
        if soll:
            try:
                self._cluster = dxcluster.ClusterVerbindung(soll[0], soll[1], self._cluster_spot.emit,
                                                            self._cluster_zustand.emit)
            except ValueError as exc:
                self._cluster_fenster.setze_zustand(str(exc))
                return
            self._cluster.starten()

    def _aprsis_einrichten(self) -> None:
        """APRS-IS nach den Einstellungen (Dienste) verbinden oder trennen."""
        from hamtoolbox.dienste import aprsis
        d = self.e.dienste
        ruf = self.e.station.rufzeichen.strip().upper()
        soll = (aprsis.adresse(d.aprsis_adresse), ruf) if d.aprsis and aprsis.gueltiger_ruf(ruf) else None
        ist = ((self._aprsis.host, self._aprsis.port), self._aprsis.rufzeichen) if self._aprsis else None
        if soll == ist:
            return
        if self._aprsis is not None:
            self._aprsis.stoppen()
            self._aprsis = None
        if soll:
            self._aprsis = aprsis.AprsIs(d.aprsis_adresse, ruf, self._aprsis_zustand.emit, __version__)
            self._aprsis.starten()

    def _aprsis_melden(self, zeile: str | None) -> None:
        if self._aprsis is not None and zeile and self._aprsis.senden(zeile):
            self.statusBar().showMessage(f"APRS-IS ← {zeile}", 5000)

    def _cluster_neu(self, sp) -> None:
        """Spot bewerten (Wish-List, DXpedition, neues DXCC, gearbeitet) und ins Fenster; Wish-List-Treffer melden."""
        from hamtoolbox.dienste import filter as filtermodul
        land = ""
        if self._laender is not None:
            g = self._laender.gebiet(sp.dx)
            land = g.name if g else ""
        modus = adif._adif_modus(sp.betriebsart) if sp.betriebsart else ("", "")
        bew = filtermodul.bewerten(sp.dx, sp.kommentar, 0, adif.band(sp.freq_hz), modus[1] or modus[0],
                                   self.e.station.rufzeichen, sp.locator, self.e.filter, self._gearbeitet_aktuell(),
                                   self._laender, self._dxped.finde(sp.dx))
        if not bew.zeigen:
            return                                        # z. B. Blacklist
        self._cluster_fenster.spot(sp, land, bew.art, bew.grund)
        if bew.art in ("wunsch", "dxped") and time.time() - self._cluster_gemeldet.get(sp.dx, 0.0) > 600:
            self._cluster_gemeldet[sp.dx] = time.time()
            self.statusBar().showMessage(f"DX cluster: {sp.dx} {sp.freq_hz / 1e3:.1f} kHz {sp.betriebsart} – "
                                         f"{bew.grund}", 30000)

    def _cluster_abstimmen(self, sp) -> None:
        """Doppelklick im DX-Cluster: Betriebsart, Band und Frequenz einstellen (Digimodi: Standard-Dial des Bands,
        Spot-Frequenz als RX-Audio)."""
        from hamtoolbox.ui.kopfleiste import familie
        band = adif.band(sp.freq_hz)
        fam = sp.betriebsart
        passend = [b for b in self.baender if b.lo_hz == 0 and adif.band(b.dial_hz) == band and
                   0 <= sp.freq_hz - b.dial_hz <= 4_000 and not ba.ist_hoeren(b.modus)
                   and (not fam or familie(b.modus) == fam)]
        if not fam and passend:
            fam = familie(passend[0].modus)
        if not fam:
            self.statusBar().showMessage(f"DX cluster: mode of {sp.dx} on {sp.freq_hz / 1e3:.1f} kHz unknown")
            return
        dial = passend[0].dial_hz if passend else sp.freq_hz
        if not self.kopf.abstimmen(fam, dial):
            self.statusBar().showMessage(f"DX cluster: {fam} is not available on {sp.freq_hz / 1e6:.3f} MHz in the "
                                         "band list")
            return
        if passend and 0 < sp.freq_hz - dial <= 4_000:
            self.bedienung.rx_hz.setValue(int(round(sp.freq_hz - dial)))
        if hasattr(self.bedienung, "dx_ruf") and familie(fam) in ("FT8", "FT4", "FT2", "LQ8", "Q65", "JT65", "JT4", "MSK144",
                                                                   "FST4"):
            self.bedienung.dx_ruf.setText(sp.dx)
        self.statusBar().showMessage(f"DX cluster: {sp.dx} – {fam} set to {dial / 1e6:.6f} MHz")

    def _dxped_abstimmen(self, fam: str, dial_hz: float) -> None:
        if self.kopf.abstimmen(fam, dial_hz):
            self.statusBar().showMessage(f"{fam} set to dial {dial_hz / 1e6:.6f} MHz (DXpedition)")
        else:
            self.statusBar().showMessage(f"{fam} is not available on {dial_hz / 1e6:.3f} MHz in the band list")

    def _klartext_bewerten(self, ruf: str) -> str | None:
        """Markierung eines Rufzeichens im Klartext-Empfang (Blacklist, Wish-List, heute gearbeitet)."""
        from hamtoolbox.dienste import filter as filtermodul
        r = self.e.filter
        laender = getattr(self, "_laender", None)
        if any(filtermodul.trifft(x, ruf, "", laender) for x in r.blacklist if x.strip()):
            return "blacklist"
        if any(filtermodul.trifft(x, ruf, "", laender) for x in r.wunschliste if x.strip()):
            return "wunsch"
        if r.tag_markieren:
            g = self._gearbeitet_aktuell()
            if g is not None and filtermodul._basis(ruf) in g.tag:
                return "tag"
        return None

    def _gearbeitet_aktuell(self):
        """Gearbeitete Stationen aus dem Logbuch; neu gelesen, wenn sich Logdatei oder UTC-Tag geändert haben."""
        from hamtoolbox.dienste import adif, filter as filtermodul
        pfad = adif.datei()
        tag = time.strftime("%Y%m%d", time.gmtime())
        stand = (pfad.stat().st_mtime if pfad.exists() else 0.0, tag, self._laender is not None)
        if stand != self._gearbeitet_stand:
            saetze = adif.lesen(pfad) if pfad.exists() else []
            self._gearbeitet = filtermodul.gearbeitet_aus_log(saetze, tag, self._laender)
            self._gearbeitet_stand = stand
        return self._gearbeitet

    def zeigen(self) -> None:
        """Fenster auf die nutzbare Fläche des Bildschirms bringen (maximiert, kein Vollbild); die Aufteilungen
        werden danach zur tatsächlichen Größe gesetzt."""
        self.showMaximized()
        QTimer.singleShot(0, self._ansichten_anpassen)

    def _ansichten_anpassen(self) -> None:
        self._aufteilung_anwenden(self._ap_name)
        if self.wasserfall.parent() is self._kombi:
            self._kombi_aufteilen()

    # --- Arbeitsplätze ---------------------------------------------------------------------------
    @staticmethod
    def _platz() -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        return w

    def _teiler(self, richtung, *teile: QWidget, staerken: tuple[int, ...] = ()) -> QSplitter:
        t = Teiler(richtung)
        t.setChildrenCollapsible(False)
        for w in teile:
            t.addWidget(w)
        for i, s in enumerate(staerken):
            t.setStretchFactor(i, s)
        return t

    def _arbeitsplaetze_bauen(self) -> None:
        """Ein Arbeitsplatz je Betriebsartengruppe. Platzhalter nehmen Wasserfall bzw. Karte auf, wenn der
        Arbeitsplatz aktiv wird."""
        V, H = Qt.Orientation.Vertical, Qt.Orientation.Horizontal
        self._wf_platz: dict[str, QWidget] = {}
        self._karte_platz: dict[str, QWidget] = {}
        self._ap: dict[str, QSplitter | QWidget] = {}

        def mit_wf(name: str, ansicht: QWidget, wf_anteil: int = 2, ansicht_anteil: int = 3) -> QSplitter:
            self._wf_platz[name] = self._platz()
            return self._teiler(V, self._wf_platz[name], ansicht, staerken=(wf_anteil, ansicht_anteil))

        self._ap["slot"] = self._teiler(H, self.reiter, self.bedienung, staerken=(3, 2))
        self._ap["jtty"] = mit_wf("jtty", self.jtty)
        self._ap["klartext"] = mit_wf("klartext", self.klartext)
        self._ap["hell"] = mit_wf("hell", self.hell)
        self._ap["sstv"] = mit_wf("sstv", self.sstv, 1, 4)
        self._ap["kgstv"] = mit_wf("kgstv", self.kgstv, 1, 4)
        self._ap["freedv"] = mit_wf("freedv", self.freedv, 1, 0)    # Zuwachs an den Wasserfall
        self._ap["m17"] = mit_wf("m17", self.m17a, 1, 1)
        self._ap["hoeren"] = mit_wf("hoeren", self.hoera, 2, 1)
        cw_mit_regen = QWidget()                     # CW-Ansicht, rechts daneben Rain Scatter (nur 3 cm)
        zeile = QHBoxLayout(cw_mit_regen)
        zeile.setContentsMargins(0, 0, 0, 0)
        zeile.addWidget(self.cwa, 3)
        zeile.addWidget(self._regen_platz_cw, 2)
        self._ap["cw"] = mit_wf("cw", cw_mit_regen, 1, 1)
        self._ap["freedata"] = mit_wf("freedata", self.freedata, 3, 7)
        self._ap["ardop"] = mit_wf("ardop", self.ardop, 3, 7)
        self._ap["js8"] = mit_wf("js8", self.js8, 1, 3)
        self._karte_platz["packet"] = self._platz()
        self._karte_platz["packet"].layout().setContentsMargins(0, 6, 8, 6)   # nicht bündig an der Fensterkante
        self._ap["packet"] = self._teiler(H, self.packet, self._karte_platz["packet"], staerken=(3, 2))
        self._ap["datv"] = self.datv
        self._ap["atv"] = self.atv
        for w in self._ap.values():
            self.stapel.addWidget(w)
        self._ap_name = "slot"
        self._stapel_groesse(self._ap["slot"])

    def _sendeleiste_bauen(self) -> QWidget:
        """Leiste unten für alle Betriebsarten: Halt Tx, Tune, Sendepegel, Sendezustand, RX-/TX-Audio, Pegel an
        RX. Die Felder stammen aus der Bedienung und werden hier angeordnet."""
        b = self.bedienung
        leiste = QFrame()
        leiste.setFrameShape(QFrame.Shape.StyledPanel)
        lay = QHBoxLayout(leiste)
        lay.setContentsMargins(6, 3, 6, 3)
        b.halt_tx.setStyleSheet("QPushButton { background:#8b1c1c; color:white; font-weight:bold; padding:3px 12px; }")
        lay.addWidget(b.halt_tx)
        lay.addWidget(b.tune)
        lay.addSpacing(10)
        lay.addWidget(QLabel("TX level"))
        lay.addWidget(b.txvga)
        self._audio_teile = [QLabel("RX"), b.rx_hz, QLabel("TX"), b.tx_hz, b.hold]
        lay.addSpacing(10)
        for w in self._audio_teile:
            lay.addWidget(w)
        lay.addSpacing(10)
        lay.addWidget(QLabel("Level at RX"))
        b.pegel_balken.setMaximumWidth(220)
        lay.addWidget(b.pegel_balken)
        lay.addWidget(b.pegel_text)
        lay.addSpacing(10)
        lay.addWidget(b.sendezustand, 1)
        self.sendeleiste = leiste
        return leiste

    def _arbeitsplatz(self, name: str) -> None:
        """Arbeitsplatz zeigen: gemeinsame Ansichten hineinholen, Trennlinien des vorigen merken."""
        self._aufteilung_merken(self._ap_name)
        ap = self._ap[name]
        if name == "slot":
            self._seite_karte.layout().addWidget(self.karte)
            self._reiter_gewechselt(self.reiter.currentIndex(), erzwingen=True)
        else:
            if name in self._wf_platz:
                self._wf_platz[name].layout().addWidget(self.wasserfall)
            if name in self._karte_platz:
                self._karte_platz[name].layout().addWidget(self.karte)
        self.wasserfall.show()
        self.karte.show()
        self.stapel.setCurrentWidget(ap)
        self._stapel_groesse(ap)
        if isinstance(ap, QSplitter):
            QTimer.singleShot(0, lambda: self._aufteilung_anwenden(name))
        self._ap_name = name
        # RX-/TX-Audio nur, wo die Betriebsart eine Audiofrequenz kennt
        mit_audio = name in ("slot", "jtty", "klartext", "hell", "cw", "js8")
        for w in self._audio_teile:
            w.setVisible(mit_audio)

    def _stapel_groesse(self, aktiv: QWidget, stapel: QStackedWidget | QTabWidget | None = None) -> None:
        """Nur die sichtbare Seite bestimmt die Mindestgröße. QStackedWidget und QTabWidget nehmen sonst die
        größte aller Seiten, und das Fenster wird breiter als der Bildschirm."""
        stapel = stapel or self.stapel
        I, P = QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        for i in range(stapel.count()):
            w = stapel.widget(i)
            w.setSizePolicy(P, P) if w is aktiv else w.setSizePolicy(I, I)
            w.updateGeometry()
        stapel.updateGeometry()

    #: Anfangsaufteilung je Arbeitsplatz (Anteile); „inhalt“: die Ansicht bekommt ihre natürliche Höhe, der
    #: Wasserfall den Rest
    GRUNDAUFTEILUNG = {"slot": (60, 40), "jtty": (35, 65), "klartext": (35, 65), "hell": (35, 65), "sstv": (20, 80),
                       "kgstv": (20, 80), "freedv": "inhalt", "packet": (60, 40),
                       "cw": (45, 55), "freedata": (30, 70), "ardop": (30, 70), "js8": (25, 75)}

    def _laenge(self, ap: QSplitter) -> int:
        return ap.width() if ap.orientation() == Qt.Orientation.Horizontal else ap.height()

    def _aufteilung_merken(self, name: str) -> None:
        """Trennlinien als Anteile (0 … 1) merken – unabhängig von der Fenstergröße."""
        ap = self._ap.get(name)
        if self.GRUNDAUFTEILUNG.get(name) == "inhalt":
            return                 # Ansicht mit festem Inhalt: immer natürliche Höhe, Rest für den Wasserfall
        if isinstance(ap, QSplitter) and ap.isVisible() and self._laenge(ap) >= 200:
            groessen = ap.sizes()
            gesamt = sum(groessen)
            if gesamt > 100 and min(groessen) > 20:
                self.e.sitzung.aufteilung[name] = [round(g / gesamt, 4) for g in groessen]

    def _aufteilung_anwenden(self, name: str, versuch: int = 0) -> None:
        ap = self._ap.get(name)
        if not isinstance(ap, QSplitter) or self._ap_name != name:
            return
        if self._laenge(ap) < 200 and versuch < 20:
            # noch nicht ausgelegt (beim Start): später, sonst entsteht ein falsches Verhältnis
            QTimer.singleShot(50, lambda: self._aufteilung_anwenden(name, versuch + 1))
            return
        if self.GRUNDAUFTEILUNG.get(name) == "inhalt":
            self._grundaufteilung(name)
            return
        gesamt = max(self._laenge(ap), 300)
        anteile = self.e.sitzung.aufteilung.get(name)
        if anteile and len(anteile) == ap.count():
            if max(anteile) > 1.5:                       # ältere Einstellungen in Pixeln: verwerfen
                self.e.sitzung.aufteilung.pop(name, None)
                self._grundaufteilung(name)
                return
            if min(anteile) > 0.03:
                ap.setSizes([int(gesamt * a) for a in anteile])
                return
        self._grundaufteilung(name)

    def _grundaufteilung(self, name: str) -> None:
        ap = self._ap.get(name)
        if not isinstance(ap, QSplitter):
            return
        gesamt = max(self._laenge(ap), 300)
        vorgabe = self.GRUNDAUFTEILUNG.get(name, (1,) * ap.count())
        if vorgabe == "inhalt":
            ansicht = ap.widget(ap.count() - 1)
            hoehe = min(max(ansicht.sizeHint().height(), ansicht.minimumSizeHint().height()), int(gesamt * 0.6))
            ap.setSizes([gesamt - hoehe, hoehe])
            return
        ap.setSizes([int(gesamt * a / sum(vorgabe)) for a in vorgabe])

    def _reiter_gewechselt(self, i: int, erzwingen: bool = False) -> None:
        seite = self.reiter.widget(i)
        if seite is not None:
            self._stapel_groesse(seite, self.reiter)
        if self._ap_name != "slot" and not erzwingen:
            return              # Wasserfall gehört gerade einem anderen Arbeitsplatz (z. B. Reiter beim Start)
        if seite is self._kombi:
            self._kombi.insertWidget(0, self.wasserfall)
            self._kombi.insertWidget(1, self.activity)
            self._kombi.setStretchFactor(0, 11)
            self._kombi.setStretchFactor(1, 9)
            self.activity.setMinimumHeight(120)
            # Aufteilung erst, wenn der Reiter seine Größe hat (beim Start ist er noch nicht ausgelegt)
            QTimer.singleShot(0, self._kombi_aufteilen)
        else:
            if self.wasserfall.parent() is self._kombi and min(self._kombi.sizes()) >= 120:
                self._kombi_groessen = self._kombi.sizes()
            if seite is self._seite_ba:
                self._seite_ba.layout().addWidget(self.activity)
            elif seite is self._seite_wf:
                self._seite_wf.layout().addWidget(self.wasserfall)
        self.activity.show()
        self.wasserfall.show()

    def _kombi_aufteilen(self) -> None:
        if self.wasserfall.parent() is not self._kombi:
            return
        if self._kombi_groessen and min(self._kombi_groessen) >= 120:
            self._kombi.setSizes(self._kombi_groessen)
        else:
            h = max(400, self._kombi.height())
            self._kombi.setSizes([int(h * 0.55), int(h * 0.45)])

    # --- Einstellungen und Station -------------------------------------------------------------
    def _station_uebernehmen(self) -> None:
        s = self.e.station
        from hamtoolbox.geraete import bandplan as bp
        bp.ORT.locator = s.locator
        if hasattr(self, "regen"):
            self.regen.eigen.setText(s.locator)
        if hasattr(self, "jtty"):
            self.jtty.eigen, self.jtty.locator = s.rufzeichen, s.locator
            self.klartext.eigen, self.klartext.locator = s.rufzeichen, s.locator
            self.hell.eigen, self.hell.locator = s.rufzeichen, s.locator
            self.cwa.setze_station(s.rufzeichen, s.locator)
        if hasattr(self, "sstv"):
            self.sstv.eigen = s.rufzeichen
        if hasattr(self, "meteor"):
            try:
                ort = parse_location(s.standort_text or s.locator)
                self.meteor.setze_standort(ort.latitude, ort.longitude, s.locator)
                self.es.setze_standort(ort.latitude, ort.longitude, s.locator)
                self.ausbreitung.setze_standort(ort.latitude, ort.longitude)
                self.eme.setze_standort(ort.latitude, ort.longitude, s.locator)
                self.flug.setze_standort(ort.latitude, ort.longitude)
            except ValueError:
                pass
        if hasattr(self, "packet"):
            self.packet.eigen, self.packet.locator = s.rufzeichen, s.locator
        if hasattr(self, "freedv") and not self.freedv.text_tx.text():
            self.freedv.text_tx.setText(f"{s.rufzeichen} {s.locator[:6]}".strip())
        self.bedienung.setze_station(s.rufzeichen, s.locator)
        if hasattr(self, "qso"):
            self.qso.eigen, self.qso.locator = s.rufzeichen, s.locator
        try:
            ort = parse_location(s.standort_text or s.locator)
            self.karte.setze_station(ort.latitude, ort.longitude)
        except ValueError:
            pass

    def _geraete_liste(self) -> None:
        freigabe.setze(self.e.geraete)                # Sendefreigabe je Gerät und Band (nicht im Labormodus)
        eintraege = [(g.kennung, g.name or g.kennung) for g in self.e.geraete if "empfang" in g.rolle]
        if not eintraege:
            eintraege = [(g.kennung, g.name) for g in geraete.suche() if g.empfang]
            for kennung, name in eintraege:
                if not self.e.geraet(kennung):
                    v = {"lna": 24, "vga": 20, "txvga": 0} if kennung.startswith("hackrf") else {}
                    self.e.geraete.append(konfiguration.Geraet(kennung, "empfang", name, 0.0, v))
        self.kopf.setze_geraete(eintraege, self.e.sitzung.empfaenger)
        sender_liste = [(g.kennung, g.name or g.kennung) for g in self.e.geraete if "senden" in g.rolle]
        self.kopf.setze_sender(sender_liste, self.e.sitzung.sender)
        self._pegel_anzeigen(self.kopf.sender.currentData() or "")
        if not self.e.sitzung.empfaenger and eintraege:
            self.e.sitzung.empfaenger = eintraege[0][0]

    def einstellungen(self) -> None:
        vorher = (self.e.station.rufzeichen, self.e.station.klasse, self.e.konfig_aktiv)
        d = EinstellungenDialog(self.e, self)
        if d.exec():
            if self.aussendung and self.aussendung.laeuft and \
                    vorher != (self.e.station.rufzeichen, self.e.station.klasse, self.e.konfig_aktiv):
                self.halt_tx()                       # nicht mit geändertem Rufzeichen weitersenden
            konfiguration.speichere(self.e)
            self._geraete_liste()
            self._profil_uebernehmen()           # Station, Klasse, Region/Land, Bänder, Contest, Fußleiste
            self._cluster_einrichten()
            self._aprsis_einrichten()
            self._rotor_einrichten()

    # --- Profile ----------------------------------------------------------------------------
    def _profil_menue_fuellen(self) -> None:
        self._konfig_menue(self.profil_menue)

    def _konfig_menue(self, m) -> None:
        """Konfigurationen (Benutzer + Station + Ausrüstung) zum Umschalten, dazu „Profile bearbeiten …“."""
        from hamtoolbox.dienste import profile as pm
        m.clear()
        m.addSection("Configuration")
        for k in self.e.konfigurationen:
            b, st = pm.benutzer(self.e, k.benutzer), pm.station(self.e, k.station)
            ruf = st.rufzeichen if st else ""
            op = b.rufzeichen if b else ""
            zusatz = ruf + (f", OP {op}" if op and op != ruf else "")
            a = m.addAction(f"{k.name}" + (f"  ({zusatz})" if zusatz and zusatz != k.name else "")
                            + f" – {k.ausruestung}")
            a.setCheckable(True)
            a.setChecked(k.name == self.e.konfig_aktiv)
            a.triggered.connect(lambda _c=False, n=k.name: self._konfig_wechseln(n))
        m.addSeparator()
        m.addAction("Edit profiles …", self._profile_verwalten)

    def _konfig_wechseln(self, name: str) -> None:
        from hamtoolbox.dienste import profile as pm
        if name == self.e.konfig_aktiv:
            return
        if self.aussendung and self.aussendung.laeuft:
            QMessageBox.information(self, "Profiles", "The configuration is not switched during a transmission.")
            return
        self.halt_tx()
        pm.wechseln(self.e, name)
        konfiguration.speichere(self.e)
        self._geraete_liste()
        self._profil_uebernehmen()
        self.statusBar().showMessage(f"Configuration “{name}”: {pm.beschreibung(self.e)}, log {adif.datei().name}")

    def _profil_uebernehmen(self) -> None:
        """Nach einem Profilwechsel: Station, Klasse, Region, Bänder, Contest und Anzeige neu setzen."""
        sicherheit.FREIGABE.klasse = self.e.station.klasse or "A"
        self._station_uebernehmen()
        self._angebot_stand = None
        self._baender_anbieten()
        self.bedienung.contest.blockSignals(True)
        self.bedienung.contest.setCurrentIndex(max(0, self.bedienung.contest.findData(self.e.contest.art)))
        self.bedienung.contest.blockSignals(False)
        self.bedienung.nummer.blockSignals(True)
        self.bedienung.nummer.setValue(max(1, self.e.contest.naechste_nr))
        self.bedienung.nummer.blockSignals(False)
        self._contest_art(False)
        if self._log_fenster is not None and self._log_pfad != (adif.datei(), self.e.station_aktiv):
            self._log_fenster.close()                        # anderes Log bzw. andere Zugänge
            self._log_fenster = None
        self._log_pfad = (adif.datei(), self.e.station_aktiv)
        self._einstellungen_merken_js8()
        self._profil_zeigen()
        self._leistung_zeigen()

    def _profil_zeigen(self) -> None:
        """Fußleiste: wichtige Angaben der aktiven Konfiguration."""
        from hamtoolbox.dienste import profile as pm
        from hamtoolbox.geraete import bandplan as bp
        from hamtoolbox.geraete import landesklassen
        st = self.e.station
        teile = [pm.beschreibung(self.e)]
        if st.locator:
            teile.append(st.locator)
        klasse = st.klasse or "A"
        if bp.ORT.eigen and ":" not in klasse:            # ältere Einstellung A/E/N im Land mit eigenen Klassen
            klasse = landesklassen.passend(bp.ORT.land, klasse)
        teile.append(landesklassen.anzeige(klasse))
        ort = f", {bp.ORT.land}" if bp.ORT.eigen else f", guest country {bp.ORT.land}"
        teile.append(f"Region {bp.ORT.region}" + (ort if bp.ORT.land != "DL" else ""))
        teile.append(f"Equipment: {self.e.ausruestung_aktiv}")
        teile.append(f"Log: {adif.datei().name}")
        if self.e.contest.art:
            teile.append(f"Contest {self.e.contest.contest_id or self.e.contest.art} No. {self.e.contest.naechste_nr}")
        self._profil_anzeige.setText(" · ".join(teile) + " ▾")
        if not hasattr(self, "_profil_tipp"):
            self._profil_tipp = self._profil_anzeige.toolTip()
        ort_text = getattr(self, "_ort_text", "")
        self._profil_anzeige.setToolTip("\n\n".join(x for x in (ort_text, self._profil_tipp) if x))

    def _profile_verwalten(self, reiter: int = 0) -> None:
        """Profile bearbeiten (Kopie); „Speichern“ übernimmt, der Dialog bleibt offen."""
        from hamtoolbox.ui.profil_dialog import ProfilDialog
        d = ProfilDialog(self.e, [(g.kennung, g.name or g.kennung) for g in self.e.geraete if "senden" in g.rolle],
                         self, reiter, speichern=self._profile_speichern)
        d.exec()

    def _profile_speichern(self, neu) -> None:
        """Gespeicherte Profile aus dem Editor übernehmen, aktive Konfiguration anwenden, dauerhaft speichern."""
        from hamtoolbox.dienste import profile as pm
        vorher = (self.e.station.rufzeichen, self.e.station.klasse, self.e.konfig_aktiv)
        pm.uebernehmen(self.e, neu)
        if self.aussendung and self.aussendung.laeuft and \
                vorher != (self.e.station.rufzeichen, self.e.station.klasse, self.e.konfig_aktiv):
            self.halt_tx()                                   # nicht mit geändertem Rufzeichen weitersenden
        konfiguration.speichere(self.e)
        self._geraete_liste()
        self._profil_uebernehmen()
        self.statusBar().showMessage(f"Profiles saved – active: {pm.beschreibung(self.e)}")

    def baender_bearbeiten(self) -> None:
        """Bandtabelle bearbeiten (Hinzufügen, Ändern, Entfernen mit Prüfung gegen Bandplan und Klasse)."""
        from hamtoolbox.ui.baender_dialog import BaenderDialog
        d = BaenderDialog(self.baender, sicherheit.FREIGABE.klasse, sicherheit.FREIGABE.contest, self)
        if d.exec() and d.geaendert:
            self.baender = list(d.baender)
            self._baender_anbieten()
            self.statusBar().showMessage(f"Band table saved ({len(self.baender)} entries)")

    def _eigenes_land(self) -> tuple[str | None, str | None]:
        """DXCC-Hauptpräfix und Kontinent des eigenen Rufzeichens (cty.dat; ohne Daten: unbekannt)."""
        return self._eigener_ort()[:2]

    def _eigener_ort(self) -> tuple[str | None, str | None, bool]:
        """Wie `_eigenes_land`, dazu: eigenes Land (True) oder Gastbetrieb (False)."""
        ruf = self.e.station.rufzeichen
        if not ruf:
            return None, None, False
        l = getattr(self, "_laender", None)
        if l is None:
            if not hasattr(self, "_laender_lokal"):
                from hamtoolbox.dienste import laender as laendermodul
                try:
                    self._laender_lokal = laendermodul.laden(netz=False)
                except Exception:  # Datei fehlt oder ist kaputt: Land unbekannt
                    self._laender_lokal = None
            l = self._laender_lokal
        return baender.orte(ruf, l)

    def _ort_anzeigen(self) -> None:
        """Gastland/Region in der Statuszeile (nur wenn nicht Deutschland, Region 1)."""
        from hamtoolbox.geraete import bandplan as bp
        text = kurz = ""                          # kurz: passt in die Statuszeile; alles steht im Tooltip des Profils
        if bp.ORT.land != "DL" and bp.ORT.eigen:
            from hamtoolbox.geraete import gastland, landesklassen
            kurz = landesklassen.beschreibung(bp.ORT.land, self.e.station.klasse or "A", hinweis=False)
            text = (landesklassen.beschreibung(bp.ORT.land, self.e.station.klasse or "A")
                    or f"Own country {bp.ORT.land}: "
                    + (f"bands per {gastland.quelle()}" if gastland.baender(bp.ORT.land, "A") else
                       "national rules not on record – bands of the region as an approximation")) + " (your national rules take precedence)"
        elif bp.ORT.land != "DL":
            from hamtoolbox.geraete import gastland, landesklassen
            klasse = self.e.station.klasse or "A"
            cept = landesklassen.im_ausland(klasse)
            text = gastland.recht(bp.ORT.land, cept)[1] if cept else \
                f"{landesklassen.anzeige(klasse)}: no guest privileges on record – RX only"
            text += " (regulations of the guest country take precedence)"
        if bp.ORT.region != 1:
            text += (" – " if text else "") + f"IARU region {bp.ORT.region}"
            if bp.ORT.region not in bp.REGIONEN_MIT_BANDPLAN:
                text += ": band plan not yet available, RX only"
        if text and getattr(self, "_ort_text", "") != text:
            self.statusBar().showMessage(kurz or text, 30000)
        self._ort_text = text
        if hasattr(self, "_profil_anzeige"):
            self._profil_zeigen()

    def _baender_anbieten(self) -> None:
        """Bandliste nach Land (Rufzeichen), Bandplan und Genehmigungsklasse; im Labor-Modus alle Einträge
        des eigenen Lands."""
        angebot, nur_empfang = [], {}
        praefix, kontinent, eigen = self._eigener_ort()
        # Ort der Aussendung: Land (Gastland bei Präfix) und IARU-Region (Einstellung oder aus dem Land)
        from hamtoolbox.geraete import bandplan as bp
        bp.ORT.land, bp.ORT.eigen = praefix or "DL", eigen
        bp.ORT.locator = self.e.station.locator
        bp.ORT.region = self.e.station.region or bp.region_aus(praefix, kontinent)
        self._ort_anzeigen()
        for b in baender.fuer_land(self.baender, praefix, kontinent):
            if not b.lo_hz and sicherheit.amateurband(b.dial_hz) is None:
                continue                           # Band gibt es in dieser Region nicht
            if sicherheit.FREIGABE.labor:
                angebot.append(b)
                continue
            anbieten, grund = sendemodul.sendebewertung(b, sicherheit.FREIGABE.klasse, sicherheit.FREIGABE.contest)
            if anbieten:
                angebot.append(b)
                if grund:
                    nur_empfang[b.schluessel] = grund
        stand = ([b for b in angebot], dict(nur_empfang), bp.ORT.land, bp.ORT.region, bp.ORT.eigen)
        if stand == getattr(self, "_angebot_stand", None):
            return                       # unverändert: Bandwahl nicht neu auslösen (laufende Aussendung)
        self._angebot_stand = stand
        self._nur_empfang = nur_empfang
        aktiv = self.kopf.aktuelles_band.schluessel if self.kopf.aktuelles_band else self.e.sitzung.band
        self.kopf.setze_baender(angebot, aktiv, nur_empfang)
        self._leistung_zeigen()

    def _contest(self, an: bool) -> None:
        """Contest-Modus: Bandplan-Segmente nur als Empfehlung; AFuV und gesperrte Segmente gelten weiter."""
        sicherheit.FREIGABE.contest = self.e.sitzung.contest = an
        self._pruefmodus_anzeigen()
        self._baender_anbieten()

    def _pruefmodus_anzeigen(self) -> None:
        f = sicherheit.FREIGABE
        self._labor_anzeige.setVisible(f.labor or f.contest)
        if f.labor:
            self._labor_anzeige.setText("LAB MODE – transmit via cable only")
            self._labor_anzeige.setStyleSheet("color:white; background:#b00020; font-weight:bold; padding:1px 6px")
        else:
            self._labor_anzeige.setText("Contest mode – band plan as recommendation")
            self._labor_anzeige.setStyleSheet("color:black; background:#ffb300; font-weight:bold; padding:1px 6px")
        titel = f"HAM Operator Toolbox {__version__}"
        if f.labor:
            titel += " – LAB MODE (transmit via cable only)"
        elif f.contest:
            titel += " – contest mode"
        self.setWindowTitle(titel)

    def _labor(self, an: bool) -> None:
        """Labor-Modus: Senden nur über Kabel; Bandplan und Klasse entfallen, die Bänder bleiben."""
        if an == sicherheit.FREIGABE.labor:
            return
        if an:
            antwort = QMessageBox.warning(
                self, "Lab mode",
                "<b>Enable lab mode?</b><br><br>"
                "Transmit only via cable with sufficient attenuation into a measuring receiver or dummy load – "
                "<b>no antenna</b> on the transmitter.<br><br>"
                "Band plan and license class are not checked; all entries of the band table "
                "are offered. The transmission stays within an amateur radio band.<br><br>"
                "Lab mode ends when HAM Operator Toolbox is closed.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if antwort != QMessageBox.StandardButton.Yes:
                self.labor_aktion.blockSignals(True)
                self.labor_aktion.setChecked(False)
                self.labor_aktion.blockSignals(False)
                return
        self.halt_tx()
        sicherheit.FREIGABE.labor = an
        self.pruefplatz_aktion.setEnabled(an)
        self._pruefmodus_anzeigen()
        self._baender_anbieten()
        self._leistung_zeigen()

    def pruefplatz(self) -> None:
        """Prüfplatz öffnen: Empfang und Sendegerät der Hauptansicht freigeben, damit der Prüfplatz beide SDR nutzt."""
        from hamtoolbox.ui.pruefplatz_dialog import PruefplatzDialog
        if not sicherheit.FREIGABE.labor:
            return
        self.halt_tx()
        if self.empfang.laeuft:
            self.kopf.start.setChecked(False)
        if self.tx_geraet:
            try:
                self.tx_geraet.schliessen()
            except Exception:
                log.exception("Transmitter could not be closed")
            self.tx_geraet = None

        def speichern():
            if self._sitzung_speichern:              # übergebene Einstellungen (Tests) nicht in die Datei schreiben
                konfiguration.speichere(self.e)
            freigabe.setze(self.e.geraete)

        PruefplatzDialog(self.e, speichern, self).exec()

    def ueber(self) -> None:
        QMessageBox.about(self, "About HAM Operator Toolbox",
                          f"<b>HAM Operator Toolbox {__version__}</b><br>Digital modes for amateur radio, 160 m to 3 cm.<br>"
                          "Copyright Stefan Junger – more information &amp; imprint: "
                          "<a href='https://j-lab.io'>j-lab.io</a><br><br>License GPL-3.0-or-later. "
                          "Contains map data from Natural Earth (public domain).")

    # --- Band, Frequenz, Gerät -----------------------------------------------------------------
    #: Bänder mit Reiter Airplane Scatter
    AS_BAENDER = ("2 m", "70 cm", "23 cm", "13 cm")
    #: Bänder mit Sporadic-E-Reiter (bei FT8, FT4, Q65)
    ES_BAENDER = ("10 m", "6 m", "4 m", "2 m")

    def _reiter_fuer(self, betriebsart: str, band: str = "") -> None:
        """Reiter zur Betriebsart einblenden und wählen; die Reiter anderer Betriebsarten ausblenden.
        Band Activity, Band Activity + Wasserfall, Wasserfall und Karte bleiben immer sichtbar."""
        from hamtoolbox.ui.kopfleiste import familie
        fam = familie(betriebsart)
        zuordnung = {"JTTY": "jtty", "PSK31": "klartext", "PSK63": "klartext", "PSK125": "klartext",
                     "RTTY": "klartext", "Olivia": "klartext", "HELL": "hell", "SSTV": "sstv", "KG-STV": "kgstv",
                     "APRS/Packet": "packet", "FreeDV": "freedv", "M17": "m17", "Listen": "hoeren", "DATV": "datv", "ATV": "atv", "CW": "cw",
                     "FreeDATA": "freedata", "ARDOP": "ardop", "JS8": "js8"}
        name = zuordnung.get(fam, "slot")
        # Meteor-Scatter-Planung nur bei MSK144 (Reiter links im Arbeitsplatz FT8 & Co.)
        ms = fam == "MSK144"
        # Sporadic-E (abschaltbar im Menü) bei FT8/FT4/Q65 auf den Es-Bändern
        es = self.e.sitzung.es_reiter and fam in ("FT8", "FT4", "FT2", "LQ8", "Q65") and band in self.ES_BAENDER
        from hamtoolbox.himmel import eme as ememodell
        em = self.e.sitzung.eme_reiter and fam in ("Q65", "JT65", "JT4") and band in ememodell.BAND_INDEX
        fl = self.e.sitzung.as_reiter and fam in ("FT8", "FT4", "FT2", "Q65", "MSK144", "JT65", "JT4") and \
            band in self.AS_BAENDER
        rs = self.e.sitzung.rs_reiter and fam in ("Q65", "CW") and band == "3 cm"
        self._rs_cw = rs and fam == "CW"
        ziel = self._regen_platz_cw if self._rs_cw else self._regen_seite
        if self.regen.parent() is not ziel:
            ziel.layout().addWidget(self.regen)
            self.regen.setze_ausrichtung(self._rs_cw)          # rechts im CW-Arbeitsplatz: Karte unten
        self._regen_platz_cw.setVisible(self._rs_cw)
        for seite, an in ((self.meteor, ms), (self.es, es), (self.eme, em), (self.flug, fl),
                          (self._regen_seite, rs and not self._rs_cw),
                          (self._ab_seite, self.e.sitzung.ausbreitung_reiter
                           and not (self._ab_fenster is not None and self._ab_fenster.isVisible()))):
            if not an and self.reiter.currentWidget() is seite:
                self.reiter.setCurrentWidget(self._kombi)
            self.reiter.setTabVisible(self.reiter.indexOf(seite), an)
        if ms and self.reiter.currentWidget() not in (self._kombi, self.meteor):
            self.reiter.setCurrentWidget(self._kombi)
        self._arbeitsplatz(name)
        self._ausbreitung_tv()

    def _ausbreitung_tv(self) -> None:
        """DATV und ATV haben keinen Bandeintrag: die Karte richtet sich nach der dort eingestellten Frequenz."""
        ansicht = {"datv": getattr(self, "datv", None), "atv": getattr(self, "atv", None)}.get(self._ap_name)
        if ansicht is not None:
            self.ausbreitung.setze_frequenz(ansicht.frequenz.value() * 1e6)

    def _eme_doppler(self) -> None:
        """EME-Doppler nachführen (RX im Kanal, TX beim nächsten Senden), solange der EME-Reiter gilt."""
        aktiv = self.reiter.isTabVisible(self.reiter.indexOf(self.eme)) and self.e.eme.doppler != "aus"
        rx, tx = self.eme.doppler_versatz(self.kopf.dial.value() * 1e6) if aktiv else (0.0, 0.0)
        if abs(rx - getattr(self, "_eme_rx", 0.0)) >= 0.5 or abs(tx - getattr(self, "_eme_tx", 0.0)) >= 0.5:
            self._eme_rx, self._eme_tx = rx, tx
            # weich: ohne den Umtaster neu anzulegen, damit die Dekodierung nicht gestört wird
            self.empfang.kanal.setze_dial_weich(self.kopf.dial.value() * 1e6 + self.wasserfall.korrektur.value() + rx)

    def _eme_tx_fuer(self, t_mitte: float) -> tuple[float, float]:
        """EME-TX-Versatz zur Zeit t_mitte und seine Änderung (Hz/s) für die Rampe; (0, 0) ohne Nachführung."""
        if not (self.reiter.isTabVisible(self.reiter.indexOf(self.eme)) and self.e.eme.doppler != "aus"):
            return 0.0, 0.0
        f = self.kopf.dial.value() * 1e6
        tx0 = self.eme.doppler_versatz(f, t_mitte - 15)[1]
        tx1 = self.eme.doppler_versatz(f, t_mitte + 15)[1]
        return self.eme.doppler_versatz(f, t_mitte)[1], (tx1 - tx0) / 30

    # --- EME-Echotest -----------------------------------------------------------------------------
    def _echo_starten(self, ton_hz: float, kabel: bool) -> None:
        """Echotest starten (GUI-Faden): Empfang, Sendefreigabe und Gerät prüfen, dann Zyklen im Hintergrund."""
        from hamtoolbox.geraete.halbduplex import Halbduplex
        def nein(text):
            self.eme.echo_melden("ende", text)
        b = self.kopf.aktuelles_band
        if not self.empfang.laeuft:
            return nein("Start receiving first.")
        if not (b and self.reiter.isTabVisible(self.reiter.indexOf(self.eme))):
            return nein("Choose an EME band with Q65/JT65/JT4.")
        if self._echo_lauf is not None or (self.aussendung and self.aussendung.laeuft):
            return nein("Already transmitting.")
        if not self._sendefreigabe():
            return nein("TX not enabled.")
        geraet = self._sendegeraet()
        if geraet is None:
            return nein("No transmitter.")
        halb = isinstance(geraet[0], Halbduplex)
        if kabel and halb:
            return nein("Testing via cable needs separate transmit and receive devices.")
        self._echo_lauf = threading.Event()
        threading.Thread(target=self._echo_lauf_faden, args=(geraet, ton_hz, kabel, halb, self._echo_lauf),
                         daemon=True, name="eme-echo").start()

    def _echo_stoppen(self) -> None:
        if self._echo_lauf is not None:
            self._echo_lauf.set()

    def _echo_lauf_faden(self, geraet, ton_hz: float, kabel: bool, halb: bool, stopp: threading.Event) -> None:
        from hamtoolbox.himmel import eme
        from hamtoolbox.modi import echo
        from hamtoolbox.modi.freedata import funk
        dev, art = geraet
        meld = self.eme.echo_melden

        def senden(audio8k, dauer_s):
            # Ton auf nominaler Frequenz (keine EME-Vorkorrektur), Prüfungen wie bei jeder Aussendung
            tx_dial = self._tx_dial_hz() - getattr(self, "_eme_tx", 0.0)
            von, bis = tx_dial + ton_hz - 50, tx_dial + ton_hz + 50
            labor = sicherheit.FREIGABE.labor
            if not labor:
                sicherheit.betrieb(von, bis, 100, "cw")
            rate = sendemodul.RATE_SENDEN.get(art, 2_000_000.0)
            durchlass = sendemodul.DURCHLASS_HZ.get(art, 1_750_000.0)
            mitte = sicherheit.sendemitte(von, bis, tx_dial + ton_hz - sendemodul.ABLAGE_HZ.get(art, -100_000.0),
                                          durchlass, kabeltest=labor, bandfilter=self._tx_bandfilter())
            sicherheit.pruefe(mitte, von, bis, durchlass, kabeltest=labor,
                              bandfilter=self._tx_bandfilter())
            q = funk.BurstQuelle(audio8k, rate, tx_dial - mitte)
            try:
                if hasattr(dev, "dial_vorschlagen"):
                    dev.dial_vorschlagen(tx_dial)
                dev.starte_senden(mitte, rate, q, beim_ende=q.fertig.set, belegt_hz=(von, bis), kabeltest=labor)
                q.fertig.wait(dauer_s + 3)
            finally:
                dev.stoppe_senden()

        def mond(t):
            z = eme.zustand(t, self.eme.lat, self.eme.lon, self.e.eme)
            f = self.kopf.dial.value() * 1e6 + ton_hz
            return z.delay, eme.doppler_hz(t, self.eme.lat, self.eme.lon, f), z.spread

        ablauf = echo.Ablauf(senden, lambda s: setattr(self, "_echo_sammler", s), mond, meld, ton_hz,
                             umschalten_s=0.6 if halb else 0.05, kabel=kabel,
                             rx_versatz=lambda: getattr(self, "_eme_rx", 0.0))
        try:
            ablauf.lauf(stopp)
        except (SendeSperre, ValueError, geraete.GeraeteFehler) as exc:
            meld("ende", f"Echo test aborted: {exc}")
        except Exception as exc:  # Faden: Fehler melden statt still zu enden
            log.exception("Echo test")
            meld("ende", f"Echo test aborted: {exc}")
        finally:
            self._echo_lauf = None

    def _stationsmenue(self, daten, pos) -> None:
        """Rechtsklick auf eine Station (Band Activity, RX-Frequenz, Wasserfall): anrufen, Blacklist, Wish-List."""
        from hamtoolbox.dienste.filter import _basis
        from hamtoolbox.ui.bedienung import stationsmenue
        ruf = getattr(daten, "sender", "")
        if not ruf:
            return
        r = self.e.filter
        aktion = stationsmenue(self, ruf, r, pos, zusatz=lambda m: self.rotor_menue(m, ruf, getattr(daten, "locator", "")))
        basis = _basis(ruf) or ruf
        if aktion == "anrufen":
            if getattr(daten, "klartext", False):
                self.klartext.gegen.setText(ruf)
            else:
                self._uebernehmen(daten)
            return
        if aktion == "blacklist":
            r.blacklist.append(basis)
            r.wunschliste = [x for x in r.wunschliste if x.strip().upper() != basis.upper()]
            text = f"{basis} is on the blacklist and hidden (Ctrl+B to edit)"
        elif aktion == "wunsch":
            r.wunschliste.append(basis)
            r.blacklist = [x for x in r.blacklist if x.strip().upper() != basis.upper()]
            text = f"{basis} is on the Wish List"
        elif aktion == "entfernen_blacklist":
            r.blacklist = [x for x in r.blacklist if x.strip().upper() != basis.upper()]
            text = f"{basis} removed from the blacklist"
        elif aktion == "entfernen_wunsch":
            r.wunschliste = [x for x in r.wunschliste if x.strip().upper() != basis.upper()]
            text = f"{basis} removed from the Wish List"
        else:
            return
        self.activity.setze_regeln(r)
        self.activity.filter_geaendert.emit()
        self.klartext.markierung_erneuern()
        self.statusBar().showMessage(text)

    def _rs_reiter(self, an: bool) -> None:
        self.e.sitzung.rs_reiter = an
        b = self.kopf.aktuelles_band
        if b is not None:
            self._reiter_fuer(b.modus, b.basis)

    def _ausbreitung_reiter(self, an: bool) -> None:
        self.e.sitzung.ausbreitung_reiter = an
        b = self.kopf.aktuelles_band
        if b is not None:
            self._reiter_fuer(b.modus, b.basis)

    def ausbreitung_zeigen(self) -> None:
        """Ausbreitungskarten: im Arbeitsplatz FT8 & Co. der Reiter, sonst (auch bei abgeschaltetem Reiter) ein eigenes
        Fenster. Dieselbe Ansicht zieht um, damit nichts doppelt geladen wird."""
        offen = self._ab_fenster is not None and self._ab_fenster.isVisible()
        if not offen and self._ap_name == "slot" and self.reiter.isTabVisible(self.reiter.indexOf(self._ab_seite)):
            self.reiter.setCurrentWidget(self._ab_seite)
            return
        if self._ab_fenster is None:
            from hamtoolbox.ui.ausbreitung_ansicht import AusbreitungsFenster
            self._ab_fenster = AusbreitungsFenster()
            self._ab_fenster.geschlossen.connect(self._ausbreitung_zurueck)
        if not offen:
            self._ab_fenster.layout().addWidget(self.ausbreitung)
            i = self.reiter.indexOf(self._ab_seite)
            if self.reiter.currentIndex() == i:
                self.reiter.setCurrentWidget(self._kombi)
            self.reiter.setTabVisible(i, False)
        self.ausbreitung.show()
        self._ab_fenster.show()
        self._ab_fenster.raise_()

    def _ausbreitung_zurueck(self) -> None:
        self._ab_seite.layout().addWidget(self.ausbreitung)
        self.reiter.setTabVisible(self.reiter.indexOf(self._ab_seite), self.e.sitzung.ausbreitung_reiter)

    def _as_reiter(self, an: bool) -> None:
        self.e.sitzung.as_reiter = an
        b = self.kopf.aktuelles_band
        if b is not None:
            self._reiter_fuer(b.modus, b.basis)

    def _eme_reiter(self, an: bool) -> None:
        self.e.sitzung.eme_reiter = an
        b = self.kopf.aktuelles_band
        if b is not None:
            self._reiter_fuer(b.modus, b.basis)
        self._eme_doppler()

    def _es_reiter(self, an: bool) -> None:
        self.e.sitzung.es_reiter = an
        b = self.kopf.aktuelles_band
        if b is not None:
            self._reiter_fuer(b.modus, b.basis)

    def _band(self, b: baender.Band) -> None:
        self._reiter_fuer(b.modus, b.basis)
        if ba.ist_bake(b.modus):                  # WSPR/FST4W: Leistung aus der Ausrüstung (ohne Angabe 10 mW)
            from hamtoolbox.dienste import profile as pm
            from hamtoolbox.modi import wspr as wsprmodul
            ap = pm.ausruestung_profil(self.e)
            self.bedienung.setze_bake(True, wsprmodul.dbm_aus_watt(ap.leistung_w if ap and ap.leistung_w else 0.01))
        elif self.bedienung.bake:
            self.bedienung.setze_bake(False)
        self.qso.lq8 = ba.ist_lq8(b.modus)
        self.bedienung.setze_lq8(self.qso.lq8)
        self.es.setze_frequenz(b.dial_hz / 1e6)
        self.ausbreitung.setze_frequenz(b.dial_hz)
        self.eme.setze_band(b.name, b.modus)
        self.flug.setze_frequenz(b.dial_hz + 1_500.0)
        if ba.ist_freedata(b.modus):
            self._fd_einrichten(b)          # Station auch ohne laufenden Empfang (Verlauf, Freigabe)
        else:
            self._fd_beenden()
        if ba.ist_ardop(b.modus):
            self._ardop_einrichten(b)
        else:
            self._ardop_beenden()
        if ba.ist_js8(b.modus):
            self._js8_einrichten(b)
        else:
            self._js8_beenden()
        self.e.sitzung.band = b.schluessel
        if self.empfang.laeuft and self._lo_hindernis(self.kopf.empfaenger.currentData(), b):
            self.statusBar().showMessage(self._lo_hindernis(self.kopf.empfaenger.currentData(), b))
            self.kopf.start.setChecked(False)
        self._dial(b.abstimm_hz)
        if ba.ist_msk(b.modus):
            # MSK144 wie WSJT-X: Ton 0 bei 1000 Hz (Signalmitte 1500 Hz, belegt ≈ 2,4 kHz)
            self.bedienung.rx_hz.setValue(1000)
            self.bedienung.tx_hz.setValue(1000)
        self._kopfzeile()
        if self.empfang.laeuft:
            self._dekodierung_einrichten()
        self.statusBar().showMessage(f"{b.anzeige}: Dial {b.dial_hz / 1e6:.6f} MHz" + self._zf_text()
                                     + (f" – {b.hinweis}" if b.hinweis else ""))
        if self._rx_mit_band_noetig():
            # CAT-Transceiver: der Bandwechsel soll das Gerät mitnehmen, auch wenn der Empfang noch aus ist
            QTimer.singleShot(0, lambda: self._rx_mit_band_noetig() and self.kopf.start.setChecked(True))

    def _zf_text(self) -> str:
        """Zusatz für die Statuszeile, wenn der CAT-Transceiver über einen Transverter empfängt."""
        t = getattr(self.empfang.geraet, "tv", None)
        if t is None:
            return ""
        return f" – via {t.name} transverter, radio on {t.zf(self._dial_hz()) / 1e6:.6f} MHz"

    def _rx_mit_band_noetig(self) -> bool:
        """Bandwechsel im sichtbaren Fenster bei gestopptem Empfang eines CAT-Transceivers."""
        return (getattr(self, "_rx_mit_band", False) and self.isVisible() and not self.empfang.laeuft
                and str(self.kopf.empfaenger.currentData() or "").startswith(("cat:", "ht:")))

    def _tx_dial_hz(self) -> float:
        """Dial am Sendegerät: QO-100 sendet auf Downlink − 8089,5 MHz (Versatz aus der Bandtabelle)."""
        b = self.kopf.aktuelles_band
        d = self.kopf.dial.value() * 1e6 + getattr(self, "_eme_tx", 0.0)    # EME: Doppler vorab korrigiert
        return b.sende_dial_hz(d) if b else d

    def _dial_hz(self) -> float:
        """Dial am Gerät (bei Konvertern abzüglich LO)."""
        b = self.kopf.aktuelles_band
        return self.kopf.dial.value() * 1e6 - (b.lo_hz if b else 0)

    @staticmethod
    def _lo_hindernis(kennung: str, b, senden: bool = False) -> str | None:
        """Transverter und Konverter (Oszillator im Bandeintrag): am ESP32-C5 nicht vorgesehen. QO-100 sendet direkt
        auf dem Uplink (eigener Versatz), dort zählt der Oszillator nur beim Empfang."""
        if b is None or not b.lo_hz or (senden and b.sende_versatz_hz):
            return None
        if str(kennung or "").split(":", 1)[0] in ("esp32c5", "espdr-c5"):
            return f"{b.anzeige} uses a transverter or converter; this is not available with the ESP32-C5."
        return None

    def _dial(self, hz: float) -> None:
        korrektur = self.wasserfall.korrektur.value()
        if self.empfang.laeuft:
            try:
                self.empfang.setze_dial(hz)
            except geraete.GeraeteFehler as exc:
                self.statusBar().showMessage(str(exc))
        # Der Kanal folgt der Korrektur: Signale, die um +k Hz zu hoch erscheinen, werden zurückgeschoben;
        # ebenso der EME-Doppler (nur im Kanal, das Gerät bleibt auf dem Dial)
        self.empfang.kanal.setze_dial(hz + korrektur + getattr(self, "_eme_rx", 0.0))
        self._marker()
        self._leistung_zeigen()

    def _cat_folgen(self, hz: float) -> None:
        """Am CAT-Transceiver wurde eine andere Frequenz eingestellt: Dial (und wenn nötig den Bandeintrag der
        Betriebsart) nachführen. Außerhalb der Amateurbänder folgt die App nicht; der Treiber hält dann die
        Empfangsdaten an, bis das Gerät wieder in einem Band steht."""
        name = getattr(self.empfang.geraet, "name", "Transceiver")
        if sicherheit.amateurband(hz) is None:
            self.statusBar().showMessage(f"{name} tuned to {hz / 1e6:.6f} MHz – outside the amateur bands, "
                                         "reception paused")
            return
        b = self.kopf.aktuelles_band
        if b is not None and b.lo_hz:                 # Konverter (QO-100, LNB): Gerät zeigt die ZF, nicht folgen
            return
        if abs(hz - self._dial_hz()) < 1.0:
            return
        if b is not None and adif.band(hz) == adif.band(b.dial_hz):
            self.kopf.dial.setValue(hz / 1e6)
        elif not self.kopf.abstimmen(familie(b.modus) if b else self.kopf.modus.currentText(), hz):
            self.kopf.dial.setValue(hz / 1e6)
            self.statusBar().showMessage(f"{name} tuned to {hz / 1e6:.6f} MHz – no entry for "
                                         f"{self.kopf.modus.currentText()} on this band in the band table")
            return
        self.statusBar().showMessage(f"{name} tuned to {hz / 1e6:.6f} MHz")

    def _tx_bandfilter(self) -> bool:
        """Hat das gewählte Sendegerät ein externes Bandfilter (Haken unter Einstellungen → Geräte)?"""
        kennung = self.kopf.sender.currentData() or ""
        einst = self.e.geraet(kennung) if kennung else None
        return bool(einst and einst.verstaerkung.get("bandfilter"))

    def _cat_port_uebernehmen(self, geraet, kennung: str) -> None:
        """Hat der CAT-Treiber den Transceiver an einem anderen Port gefunden, diesen in die Einstellungen übernehmen."""
        neu = getattr(geraet, "port_korrigiert", None)
        einst = self.e.geraet(kennung) if kennung else None
        if not neu or einst is None or einst.verstaerkung.get("port") == neu:
            return
        einst.verstaerkung["port"] = neu
        konfiguration.speichere(self.e)
        geraet.port_korrigiert = None
        self.statusBar().showMessage(f"{einst.name or kennung}: transceiver found on {neu} – serial port saved")

    def _cat_geraet(self):
        """Der CAT-Transceiver, der gerade empfängt oder sendet (oder None)."""
        for g in (self.empfang.geraet, getattr(self.tx_geraet, "geraet", self.tx_geraet)):
            if g is not None and hasattr(g, "s_meter_db"):
                return g
        return None

    def _cat_anzeigen(self) -> None:
        g = self._cat_geraet()
        if g is None or not (g.empfaengt or g.sendet):
            self._cat_anzeige.setVisible(False)
            return
        jetzt = time.monotonic()
        zaehler, bis = self._cat_uebersteuert
        if g.rx_uebersteuert > zaehler:
            bis = jetzt + 5.0
        self._cat_uebersteuert = (g.rx_uebersteuert, bis)
        from hamtoolbox.geraete.cat import s_stufe
        if g.sendet:
            teile = [f"{g.name} TX"]
            if g.alc is not None:
                teile.append(f"ALC {g.alc:.2f}")
            if g.swr is not None:
                teile.append(f"SWR {g.swr:.1f}")
            text, stil = " · ".join(teile), "color:white; background:#a05a00; padding:1px 6px"
        elif jetzt < bis:
            text = f"{g.name}: RX audio clipping – lower " + ("the volume at the radio" if hasattr(g, "einstellen_text")
                                                                else "RF gain or AF level at the transceiver")
            stil = "color:white; background:#b00020; font-weight:bold; padding:1px 6px"
        else:
            s = g.s_meter_db
            text = f"{g.name} {s_stufe(s)} ({s:+.0f} dB)" if s is not None else f"{g.name}"
            if getattr(g, "einstellen_text", ""):                     # Handfunkgerät ohne CAT
                text += f": {g.einstellen_text}"
            stil = "padding:1px 6px"
        self._cat_anzeige.setText(text)
        self._cat_anzeige.setStyleSheet(stil)
        self._cat_anzeige.setToolTip("S-meter of the transceiver (dB relative to S9) via CAT; while transmitting ALC "
                                     "and SWR as reported by the transceiver")
        self._cat_anzeige.setVisible(True)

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
            self.klartext_empf = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            self._kopfzeile()
            self.statusBar().showMessage("Receive stopped")
            return
        self._datv_empfang_stoppen()                  # das Empfangsgerät kann nur einer nutzen
        self._atv_empfang_stoppen()
        kennung = self.kopf.empfaenger.currentData()
        einst = self.e.geraet(kennung) if kennung else None
        if not einst:
            QMessageBox.information(self, "Receive", "No receiver set up (Settings → Devices).")
            self.kopf.start.setChecked(False)
            return
        b = self.kopf.aktuelles_band
        grund = self._lo_hindernis(einst.kennung, b)
        if grund:
            QMessageBox.information(self, "Receive", grund)
            self.kopf.start.setChecked(False)
            return
        dial = self.kopf.dial.value() * 1e6 - (b.lo_hz if b else 0)
        if self.tx_geraet is not None and self._tx_kennung == einst.kennung:
            # dasselbe Gerät war zum Senden offen: freigeben, damit der Empfang es öffnen kann (Halbduplex)
            from hamtoolbox.geraete.halbduplex import Halbduplex
            if not isinstance(self.tx_geraet, Halbduplex):
                self.tx_geraet.schliessen()
            self.tx_geraet = None
        try:
            self.empfang.starte(einst, dial)
        except Exception as exc:  # Gerätefehler verständlich anzeigen
            log.exception("Receiving could not be started")
            QMessageBox.warning(self, "Receive", str(exc))
            self.kopf.start.blockSignals(True)
            self.kopf.start.setChecked(False)
            self.kopf.start.setText("Start RX")
            self.kopf.start.blockSignals(False)
            return
        self.empfang.kanal.setze_dial(dial + self.wasserfall.korrektur.value())
        self.wasserfall.driftsuche.setChecked(self.empfang.art in ("esp32c5", "espdr-c5"))
        if hasattr(self.empfang.geraet, "bei_frequenz"):      # CAT-Transceiver: Drehknopf am Gerät → App
            self.empfang.geraet.bei_frequenz = self._cat_frequenz.emit
            self._cat_port_uebernehmen(self.empfang.geraet, kennung)
        self._dekodierung_einrichten()
        self._marker()
        self.statusBar().showMessage(f"RX: {einst.name or kennung}, center {self.empfang.mitte_hz / 1e6:.6f} MHz, "
                                     f"{self.empfang.rate / 1e3:.0f} kS/s" + self._zf_text())

    # --- Takt ----------------------------------------------------------------------------------
    def _takt(self) -> None:
        b = self.kopf.aktuelles_band
        sendet = bool((self.aussendung and self.aussendung.sendet) or self._datv or self._atv or self._freedv_tx
                      or self._echo_lauf is not None)
        self.kopf.takt(ba.periode(b.modus) if b and ba.bekannt(b.modus) else 15.0, sendet)

    def _anzeigen(self) -> None:
        if not self.empfang.laeuft:
            return
        for z in self.empfang.spektrum.abholen():
            self.wasserfall.breit_zeile(z, self.empfang.spektrum.fft)
        neu = self.empfang.kanal.abholen_mit_zeit()
        if neu:
            self._pegel_puffer = np.concatenate([self._pegel_puffer] + [y for _, y in neu])[-6000:]
            if len(self._pegel_puffer) >= 3000:
                werte = cw.pegel_db(self._pegel_puffer, float(self.bedienung.rx_hz.value()))
                self.bedienung.zeige_pegel(*werte)
                if self._ap_name == "cw":
                    self.cwa.zeige_pegel(*werte)
        breit = getattr(self, "_breit", None)
        if breit is not None and self._breit_empf is not None:
            if breit.dial_hz != self.empfang.kanal.dial_hz:
                breit.setze_dial(self.empfang.kanal.dial_hz)       # folgt Dial und Korrektur
            for _t, y in breit.abholen_mit_zeit():
                self._breit_empf.zufuehren(y)
            if self._breit_empf is self._hoer:                         # Hörbetrieb FM
                self._hoer_ton(None)
            if hasattr(self._breit_empf, "ton_holen_48k"):             # M17: Anzeige und Sprache
                self.m17a.zeige_stand(self._breit_empf.stand)
                a = self._breit_empf.ton_holen_48k()
                if len(a) and self._freedv_ton is not None and not self._m17_tx:
                    self._freedv_ton.schreiben(a, self.m17a.lautstaerke.value() / 100)
        if self._cw_leser is not None and neu:                               # CW lesen
            text = "".join(self._cw_leser.zufuehren(y) for _, y in neu)
            k = self._cw_leser.kern
            self.cwa.zeige_lesen(text, k.ton_hz, k.wpm, k.an)
        if self._hoer is not None and self._hoer.rate == 12_000 and neu:     # Hörbetrieb USB/LSB/AM
            self._hoer_ton(np.concatenate([y for _, y in neu]))
        for t, y in neu:
            if self._echo_sammler is not None:
                self._echo_sammler.fuettern(t, y)
            self.wasserfall.schmal_daten(y)
            if self.sammler:
                self.sammler.fuettern(t, y)
            if self.jtty_empf:
                self.jtty_empf.zufuehren(self._usb(y), t)
            if self.klartext_empf:
                self.klartext_empf.zufuehren(self._usb(y))
            if self.sstv_dek:
                self.sstv_dek.verarbeiten(self._usb(y))
        if isinstance(self.klartext_empf, freedvmodul.FreedvEmpfaenger) and neu:
            st = self.klartext_empf.stand
            self.freedv.zeige_stand(st.sync, st.snr_db, st.text, st.bits, st.bitfehler)
            a = self.klartext_empf.ton_holen()
            if self._freedv_ton is not None and not self._freedv_tx:
                self._freedv_ton.schreiben(a, self.freedv.lautstaerke.value() / 100)
        if self.klartext_empf and neu and hasattr(self.klartext_empf, "zustand"):
            z = self.klartext_empf.zustand
            b = self.kopf.aktuelles_band
            self.klartext.kopf.setText(f"{b.modus if b else ''}: {z.freq_hz:.0f} Hz, quality {z.qualitaet:.2f} "
                                       f"{'● signal' if z.offen else '○ no signal'}")

    # --- Dekodierung ---------------------------------------------------------------------------
    def _bake_einrichten(self) -> None:
        """Bakennachführung für Bänder mit Bake (QO-100) an den Empfang hängen."""
        b = self.kopf.aktuelles_band
        if self.baken_nf and self.baken_nf.verarbeite in self.empfang.beobachter:
            self.empfang.beobachter.remove(self.baken_nf.verarbeite)
        self.baken_nf = None
        hat_bake = bool(b and b.bake_hz)
        self.wasserfall.bake.setEnabled(hat_bake)
        if not hat_bake:
            self.wasserfall.bake.setChecked(False)
            return
        self.baken_nf = BakenNachfuehrung(b.bake_hz - b.lo_hz, self._bake_gemessen.emit)
        self.empfang.beobachter.append(self.baken_nf.verarbeite)

    def _bake_messung(self, m) -> None:
        """Im GUI-Thread: Bakenmessung anzeigen und – falls eingeschaltet – die Korrektur nachführen."""
        if not m.eingerastet:
            self.wasserfall.info.setText(f"Beacon: not found (S/N {m.snr_db:.0f} dB)")
            return
        self.wasserfall.info.setText(f"Beacon: {m.ablage_hz:+.0f} Hz (smoothed {m.geglaettet_hz:+.0f} Hz), "
                                     f"S/N {m.snr_db:.0f} dB")
        if self.wasserfall.bake.isChecked():
            k = int(round(m.geglaettet_hz))
            if abs(k - self.wasserfall.korrektur.value()) >= 2:
                self.wasserfall.korrektur.blockSignals(True)
                self.wasserfall.korrektur.setValue(k)
                self.wasserfall.korrektur.blockSignals(False)
                # weich nachführen: kein Neuabstimmen des Geräts, kein Neustart des Kanals
                self.empfang.kanal.setze_dial_weich(self._dial_hz() + k)

    def _kopfzeile(self) -> None:
        """Kopfzeile der Arbeitsplätze mit eigener Zeile (Hören, Klartext, HELL, M17, FreeDV, Packet) zum
        gewählten Band, auch ohne laufenden Empfang („– start RX“). Fehlende Bibliotheken meldet die Einrichtung
        des Empfangs danach selbst."""
        b = self.kopf.aktuelles_band
        if not b:
            return
        mhz = b.dial_hz / 1e6
        rest = "" if self.empfang.laeuft else " – start RX"
        if ba.ist_hoeren(b.modus):
            self.hoera.kopf.setText(f"Listen {b.modus.upper()} – {self.hoera.breite.currentText()}, RX only" + rest)
        elif ba.ist_m17(b.modus):
            self.m17a.kopf.setText(f"M17 – FM, channel {mhz:.4f} MHz (4FSK 4800 Bd, Codec2 3200)" + rest)
        elif freedvmodul.ist_freedv(b.modus):
            self.freedv.kopf.setText(f"FreeDV {self.freedv.modus.currentText()} – USB, dial {mhz:.4f} MHz "
                                     "(modem around 1500 Hz)" + rest)
        elif packetmodul.ist_packet(b.modus):
            if packetmodul.ist_lora(b.modus):
                text = f"LoRa APRS – SF 12, 125 kHz, CR 4/5, channel {mhz:.4f} MHz"
            elif packetmodul.ist_9600(b.modus):
                text = f"Packet 9600 Bd G3RUH, FM – channel {mhz:.4f} MHz"
            elif packetmodul.ist_kw(b.modus):
                text = f"Packet 300 Bd AFSK, SSB (tones 1600/1800 Hz) – dial USB {mhz:.4f} MHz"
            else:
                text = f"Packet 1200 Bd AFSK, FM – channel {mhz:.4f} MHz"
            self.packet.kopf.setText(text + rest)
        elif ba.ist_klartext(b.modus):
            ansicht = self.hell if ba.ist_hell(b.modus) else self.klartext
            ansicht.kopf.setText(f"{b.modus} – USB, dial {mhz:.4f} MHz, signal at the RX frequency above dial" + rest)

    def _dekodierung_einrichten(self) -> None:
        self._kopfzeile()
        b0 = self.kopf.aktuelles_band
        if hasattr(self.empfang.geraet, "setze_empfangsmodus") and not (b0 and ba.ist_hoeren(b0.modus)):
            try:
                self.empfang.geraet.setze_empfangsmodus(None)        # CAT: zurück in den Datenbetrieb (USB-D)
            except geraete.GeraeteFehler as exc:
                self.statusBar().showMessage(str(exc))
        self._cw_lesen_einrichten()
        self._breit_loesen()
        self._bake_einrichten()
        b = self.kopf.aktuelles_band
        if b and hasattr(self.empfang.geraet, "setze_betriebsart"):       # Handfunkgerät: Ton oder FM weitergeben
            self.empfang.geraet.setze_betriebsart(b.modus)
        if b and ba.ist_sstv(b.modus):
            if self.sstv_dek is None:
                self.sstv_dek = sstv_dekoder.SstvDekoder(12_000)
                self.sstv_dek.bei_beginn = lambda bild: self.sstv.bild_beginn(bild.modus.name)
                self.sstv_dek.bei_zeilen = lambda bild: (self.sstv.bild_zeigen(bild.als_rgb())
                                                         if bild.zeilen % 16 == 0 else None)
                self.sstv_dek.bei_fertig = lambda bild: self.sstv.bild_fertig(bild.als_rgb(), bild.modus.name,
                                                                               bild.vollstaendig)
                self._usb = UsbDemodulator()
            self.sammler = None
            return
        self.sstv_dek = None
        if b and ba.ist_hoeren(b.modus):
            self.sammler = None
            self.klartext_empf = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            self._hoer_einrichten(b)
            return
        if b and ba.ist_m17(b.modus):
            from hamtoolbox.dsp.kanal import Kanal
            from hamtoolbox.modi import m17 as m17modul
            self.sammler = None
            self.klartext_empf = None
            if not m17modul.verfuegbar():
                self.m17a.kopf.setText("libm17c or libcodec2 missing (native/bauen.sh, brew install codec2)")
                return
            self._breit_empf = m17modul.M17Empfaenger()          # 4FSK 4800 Bd: Breitkanal mit 48 kS/s
            self._breit = Kanal(self.empfang.kanal.dial_hz, 48_000, 12_000)
            self.empfang.beobachter.append(self._breit.verarbeite)
            if self._freedv_ton is None:
                from hamtoolbox.ui.tonausgabe import TonAusgabe
                try:
                    self._freedv_ton = TonAusgabe()
                except Exception as exc:  # kein Audioausgang: Anzeige trotzdem
                    log.warning("M17: audio output not possible: %s", exc)
            return
        if not (b and freedvmodul.ist_freedv(b.modus)):
            self._freedv_ton_stoppen()
        if b and freedvmodul.ist_freedv(b.modus):
            self.sammler = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            if not freedvmodul.verfuegbar():
                self.freedv.kopf.setText("libcodec2 missing (brew install codec2)")
                self.klartext_empf = None
                return
            if isinstance(self.klartext_empf, freedvmodul.FreedvEmpfaenger):
                self.klartext_empf.beenden()
            self.klartext_empf = freedvmodul.FreedvEmpfaenger(self.freedv.modus_name(),
                                                              testrahmen=self.freedv.testrahmen.isChecked(),
                                                              rauschsperre=self.freedv.sperre.isChecked())
            self._usb = UsbDemodulator()
            if self._freedv_ton is None:
                from hamtoolbox.ui.tonausgabe import TonAusgabe
                try:
                    self._freedv_ton = TonAusgabe()
                except Exception as exc:  # kein Audioausgang: Anzeige trotzdem
                    log.warning("FreeDV: audio output not possible: %s", exc)
            return
        if not (b and ba.ist_freedata(b.modus)):
            self._fd_beenden()
        if b and ba.ist_freedata(b.modus):
            self.sammler = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            self._fd_einrichten(b)
            return
        if not (b and ba.ist_ardop(b.modus)):
            self._ardop_beenden()
        if b and ba.ist_ardop(b.modus):
            self.sammler = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            self._ardop_einrichten(b)
            return
        if b and ba.ist_js8(b.modus):
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            self.klartext_empf = None
            self._js8_einrichten(b)
            from hamtoolbox.modi.js8 import modem as js8modem
            if not js8modem.verfuegbar():
                self.js8.kopf.setText("libjs8c missing – run tools/js8_quellen.sh and native/bauen.sh")
                self.sammler = None
                return
            if self.e.js8.mehrfach:                    # alle Geschwindigkeiten, jede mit ihrer Periode
                from hamtoolbox.modi.ablauf import MehrfachSammler
                self.sammler = MehrfachSammler([SlotSammler(f"JS8-{k}", self._js8_slot) for k in js8modem.SUBMODI])
            else:
                self.sammler = SlotSammler(f"JS8-{self.e.js8.submodus}", self._js8_slot)
            return
        if b and packetmodul.ist_packet(b.modus):
            self.sammler = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            from hamtoolbox.modi.packet.afsk import AfskEmpfaenger
            self.packet.setze_baud(9600 if packetmodul.ist_9600(b.modus) else 300 if packetmodul.ist_kw(b.modus)
                                   or packetmodul.ist_lora(b.modus)
                                   else 1200)
            if packetmodul.ist_lora(b.modus):
                from hamtoolbox.dsp.kanal import Kanal
                from hamtoolbox.modi.packet import lora
                self.klartext_empf = None                   # LoRa: eigener Breitkanal mit 250 kS/s
                self._breit_empf = lora.LoraAprsEmpfaenger(self._packet_empfangen)
                self._breit = Kanal(self.empfang.kanal.dial_hz, lora.RATE_EMPFANG, 75_000)
                self.empfang.beobachter.append(self._breit.verarbeite)
            elif packetmodul.ist_9600(b.modus):
                from hamtoolbox.dsp.kanal import Kanal
                from hamtoolbox.modi.packet.g3ruh import G3ruhEmpfaenger
                self.klartext_empf = None                   # 9600 Bd: eigener Breitkanal mit 48 kS/s
                self._breit_empf = G3ruhEmpfaenger(self._packet_empfangen)
                self._breit = Kanal(self.empfang.kanal.dial_hz, 48_000, 12_000)
                self.empfang.beobachter.append(self._breit.verarbeite)
            elif packetmodul.ist_kw(b.modus):
                self.klartext_empf = AfskEmpfaenger(self._packet_empfangen, fm=False, p=packetmodul.parameter(b.modus))
                self._usb = UsbDemodulator()
            else:
                self.klartext_empf = AfskEmpfaenger(self._packet_empfangen)
                self._usb = lambda y: y                     # FM: komplexes Basisband um die Kanalmitte
            return
        if b and kgstvmodul.ist_kgstv(b.modus):
            self.sammler = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            sitzung = kgstvmodul.Sitzungsempfang(self.kgstv.kachel, self.kgstv.nachricht, self.kgstv.fertig)
            self.klartext_empf = kgstv_modem.Empfaenger(sitzung.rahmen)
            self._usb = UsbDemodulator()
            return
        if b and ba.ist_klartext(b.modus):
            self.sammler = None
            if self.jtty_empf:
                self.jtty_empf.beenden()
                self.jtty_empf = None
            self._klartext_einrichten(b.modus)
            return
        self.klartext_empf = None
        if b and ba.ist_jtty(b.modus):
            self.sammler = None
            if self.jtty_empf is None:
                if not jttymodul.verfuegbar():
                    self.statusBar().showMessage("JTTY library missing (native/bauen.sh with gfortran)")
                    return
                self.jtty_empf = jttymodul.JttyEmpfaenger(self._jtty_meldung.emit,
                                                          f0=float(self.bedienung.rx_hz.value()))
                self._usb = UsbDemodulator()
            return
        if self.jtty_empf:
            self.jtty_empf.beenden()
            self.jtty_empf = None
        if not b or not ba.bekannt(b.modus):
            self.sammler = None
            return
        if self.dekodierer is None:
            self.dekodierer = Dekodierer(self._dekodiert.emit)
        self.dekodierer.eigen = self.e.station.rufzeichen
        self.dekodierer.driftsuche = self.wasserfall.driftsuche.isChecked()
        self.dekodierer.f_rx = float(self.bedienung.rx_hz.value())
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
                                       f"——  {len(erg.dekodierungen)} decodes, {erg.rechenzeit_s:.1f} s"
                                       + drift + (f", only {erg.fuellung:.0%} data" if erg.fuellung < 0.95 else ""))
        if self.wasserfall.driftsuche.isChecked():
            self.wasserfall.drift.setText(f"Drift: {erg.drift_hz_s:+.1f} Hz/s")
        dial = self.kopf.dial.value() * 1e6
        zeilen = []
        from hamtoolbox.dienste import adif, filter as filtermodul
        gearbeitet = self._gearbeitet_aktuell()
        modus_adif = adif._adif_modus(erg.modus)
        modus_adif = modus_adif[1] or modus_adif[0]
        for d in erg.dekodierungen:
            woerter = d.text.split()
            an_mich = bool(eigen) and eigen in [w.strip("<>") for w in woerter]
            dxped = self._dxped.finde(d.sender) if d.sender else None
            bew = filtermodul.bewerten(d.sender, d.text, d.snr_db, adif.band(dial + d.freq_hz), modus_adif, eigen,
                                       d.locator, self.e.filter, gearbeitet, self._laender, dxped)
            art = bew.art
            if art == "dxped":
                # je Rufzeichen höchstens alle 10 Minuten melden
                if time.time() - self._dxped_gemeldet.get(d.sender, 0.0) > 600:
                    self._dxped_gemeldet[d.sender] = time.time()
                    self.statusBar().showMessage(f"DXpedition {d.sender} ({dxped.gebiet}): {d.text}")
                    if self.e.filter.wunsch_ton:
                        QApplication.beep()
            elif bew.wunsch:
                self.statusBar().showMessage(f"Wish List: {d.sender} – {d.text}")
                if self.e.filter.wunsch_ton:
                    QApplication.beep()
            hinweis = ""
            if d.sender and d.locator:
                lage = self.karte.melde_station(d.sender, d.locator, erg.beginn)
                if lage:
                    hinweis = f"{d.sender} {d.locator}: {lage[0]:.0f} km, {lage[1]:.0f}°"
            if d.drift_hz_s:
                hinweis += f"  (Drift {d.drift_hz_s:+.0f} Hz/s)"
            if bew.grund and bew.zeigen:
                hinweis = (bew.grund + "  " + hinweis).strip()
            werte = (utc, d.snr_db, d.dt, int(round(d.freq_hz)), d.text)
            if bew.zeigen:
                self.activity.liste.zeile(*werte, hervorheben=art, daten=d, hinweis=hinweis.strip())
            if bew.zeigen and (d.sender or woerter):
                kurz = (("CQ " if woerter[:1] == ["CQ"] else "") + d.sender) if d.sender else " ".join(woerter[:2])
                self.wasserfall.station(d.freq_hz, kurz, art, d)
            if ba.ist_msk(erg.modus):
                self.meteor.ping(erg.beginn + d.dt, d.snr_db, d.sender, d.text)
            if self.reiter.isTabVisible(self.reiter.indexOf(self.eme)):
                self.eme.dekodierung(erg.beginn + d.dt, d.snr_db, d.dt, d.sender, d.text)
            if self.reiter.isTabVisible(self.reiter.indexOf(self.es)) and d.sender and d.locator:
                self.es.bericht(erg.beginn + d.dt, d.snr_db, d.sender, d.locator, dial / 1e6)
            if an_mich or abs(d.freq_hz - rx) <= 60:
                self.bedienung.rx_liste.zeile(*werte, hervorheben=art, daten=d, hinweis=hinweis.strip())
            zeilen.append(alltxt.zeile(erg.beginn, dial, "Rx", erg.modus, d.snr_db, d.dt, d.freq_hz, d.text))
            reporter = None if ba.ist_bake(erg.modus) else self._psk_reporter()     # Baken: wsprnet.org
            if reporter and d.sender:
                reporter.add(d.sender, d.snr_db, dial + d.freq_hz, erg.modus, erg.beginn, d.locator)
        try:
            alltxt.anhaengen(zeilen)
        except OSError:
            log.exception("ALL.TXT not writable")
        self._wsprnet_melden(erg, dial)
        self._kontrolle_eigene_aussendung(erg)
        if self.qso.auf_dekodierungen(erg.dekodierungen, erg.beginn, dial):
            self._qso_anzeigen()
            if self.qso.lq8 and self.qso.fertig:          # LQ8: vollständig mit dem empfangenen 73
                self.bedienung.enable_tx.setChecked(False)
                QTimer.singleShot(0, self._loggen)

    def _wsprnet_melden(self, erg, dial: float) -> None:
        """WSPR/FST4W: empfangene Baken an wsprnet.org (nur eingeschaltet, mit Rufzeichen, echter Empfänger)."""
        if not (ba.ist_bake(erg.modus) and erg.dekodierungen and self.e.dienste.wsprnet) or \
                self.empfang.art in ("", "datei") or not self.e.station.rufzeichen or not self.e.station.locator:
            return
        from hamtoolbox.dienste import wsprnet
        s = self.e.station
        spots = [wsprnet.spot_daten(d, erg.beginn, dial, erg.modus, s.rufzeichen, s.locator)
                 for d in erg.dekodierungen if d.sender]
        wsprnet.melden(spots, lambda ok, fehler: log.info("wsprnet: %d reported %s", ok, fehler))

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
                    log.info("PSK Reporter: %d reports sent", n)
            except OSError as exc:
                log.warning("PSK Reporter: sending failed: %s", exc)

        threading.Thread(target=senden, daemon=True).start()

    def _uebernehmen(self, d) -> None:
        """Doppelklick auf eine Dekodierung: Gegenstation anrufen, RX-Frequenz übernehmen (wie WSJT-X).
        Gesendet wird in der Gegenperiode der angeklickten Station; Tx1 wird gewählt."""
        if d.sender:
            self.bedienung.dx_ruf.setText(d.sender)
        if d.locator:
            self.bedienung.dx_loc.setText(d.locator)
        self.bedienung.rx_hz.setValue(int(round(d.freq_hz)))
        if d.sender and d.sender != self.e.station.rufzeichen.upper():
            self.qso.anrufen(d, d.slot_beginn, self.kopf.dial.value() * 1e6)
            if d.slot_beginn:
                b = self.kopf.aktuelles_band
                periode = ba.periode(b.modus) if b and ba.bekannt(b.modus) else 15.0
                dx_gerade = int(round(d.slot_beginn / periode)) % 2 == 0
                (self.bedienung.ungerade if dx_gerade else self.bedienung.gerade).setChecked(True)
            self._qso_anzeigen()

    # --- Senden --------------------------------------------------------------------------------
    def _contest_art(self, speichern: bool = False) -> None:
        """Contest-Betrieb (FT8/FT4/FT2): Nachrichtenart und nächste laufende Nummer übernehmen und merken."""
        art = self.bedienung.contest.currentData() or ""
        self.e.contest.art = art if art in ("eu_vhf", "ww_digi") else ""
        self.e.contest.naechste_nr = self.bedienung.nummer.value()
        if self.e.contest.art and not self.e.contest.contest_id:
            self.e.contest.contest_id = {"eu_vhf": "EU-VHF", "ww_digi": "WW-DIGI"}[self.e.contest.art]
        self.qso.contest, self.qso.naechste_nr = self.e.contest.art, self.e.contest.naechste_nr
        self.bedienung.contest_art = self.e.contest.art
        self.bedienung.nummer.setVisible(bool(self.e.contest.art) and not self.bedienung.lq8)
        self.bedienung.nachrichten_erneuern()
        if speichern:
            self._einstellungen_merken_js8()

    def _qso_anzeigen(self) -> None:
        q = self.qso.qso
        self.bedienung.nr_qso = q.stx
        self.bedienung.dx_ruf.setText(q.dx)
        self.bedienung.dx_loc.setText(q.dx_locator)
        if q.rst_gesendet:
            self.bedienung.rapport.setValue(int(q.rst_gesendet))
        self.bedienung.nachrichten_erneuern()
        self.bedienung.setze_tx_index(self.qso.tx)

    def _sender_gewaehlt(self) -> None:
        self.e.sitzung.sender = self.kopf.sender.currentData() or ""
        self._pegel_anzeigen(self.e.sitzung.sender)
        self._leistung_zeigen()

    def _sendeleistung(self, hz: float) -> tuple[float, str]:
        """Bekannte Sendeleistung (W, Herkunft): Messprotokoll der Gerätefreigabe, sonst Ausrüstungsprofil (nur, wenn es
        zum gewählten Sender gehört oder keinen nennt); 0 = unbekannt."""
        from hamtoolbox.dienste import profile as pm
        kennung = self.kopf.sender.currentData() or ""
        geraet = self.e.geraet(kennung) if kennung else None
        band = sicherheit.amateurband(hz)
        if geraet and band and freigabe.braucht_freigabe(kennung):
            p = (geraet.freigabe or {}).get(band[2], {})
            return (10 ** (float(p["pep_dbm"]) / 10) / 1e3, "measurement report of the transmitter") \
                if p.get("freigegeben") and "pep_dbm" in p else (0.0, "")
        ap = pm.ausruestung_profil(self.e)
        if ap is None or not ap.leistung_w or (ap.sender and kennung and ap.sender != kennung):
            return 0.0, ""
        return float(ap.leistung_w), f"equipment profile “{ap.name}”"

    def _leistung_text(self, hz: float, traeger: bool, watt: float | None = None,
                       am_tv: bool = False) -> tuple[str, str, str]:
        """(Text, Tooltip, Stand) zur höchsten erlaubten Leistung bei `hz`; leer, wenn nichts hinterlegt ist. `watt`: eigene
        Angabe statt der bekannten Sendeleistung."""
        import datetime

        from hamtoolbox.geraete import bandplan as bp
        from hamtoolbox.geraete import leistungsgrenzen as lg
        g = None if sicherheit.FREIGABE.labor else lg.grenze(
            hz, self.e.station.klasse or "A", bp.ORT.land, bp.ORT.eigen, bp.ORT.region, traeger,
            datetime.datetime.now().weekday() >= 5, am_tv)
        if g is None:
            return "", "", ""
        if watt is not None:
            return lg.anzeige(g, watt)
        kennung = self.kopf.sender.currentData() or ""
        return lg.anzeige(g, *self._sendeleistung(hz), unbekannt=(
            "It comes from the measurement report once the transmitter is released for this band."
            if kennung and freigabe.braucht_freigabe(kennung) else
            "Enter it under Profiles → Edit profiles … → Equipment → Power."))

    def _leistung_zeigen(self) -> None:
        """Höchste erlaubte Leistung für Band und Klasse in der Kopfzeile, bei EME und bei DATV/ATV; Warnung, wenn die
        bekannte darüber liegt. Nur ein Hinweis: gesendet werden darf trotzdem."""
        self._leistung_eme()
        from hamtoolbox.modi.atv.modulation import AM
        self.datv.leistung.zeige(*self._leistung_text(self.datv.frequenz.value() * 1e6, True))
        self.atv.leistung.zeige(*self._leistung_text(self.atv.frequenz.value() * 1e6, True,
                                                     am_tv=self.atv.parameter().art == AM))
        b = self.kopf.aktuelles_band
        if b is None or ba.ist_hoeren(b.modus) or b.schluessel in getattr(self, "_nur_empfang", {}):
            self.kopf.setze_leistung("")
            return
        fest = ba.feste_audio(b.modus)
        # Frequenz in der Luft: bei Duplex (QO-100) die Uplink-, sonst die angezeigte Frequenz (auch mit Konverter)
        hz = self.kopf.dial.value() * 1e6 - b.sende_versatz_hz + (0.0 if fest else float(self.bedienung.tx_hz.value()))
        traeger = ba.art(b.modus) in ("cw", "fmdv", "tv") or (packetmodul.ist_packet(b.modus)
                                                                and not packetmodul.ist_kw(b.modus))
        self.kopf.setze_leistung(*self._leistung_text(hz, traeger))

    def _leistung_eme(self) -> None:
        """EME-Reiter: die dort eingetragene Leistung gegen die Grenze auf dem EME-Band."""
        from hamtoolbox.himmel import eme
        st = self.e.eme
        hz = eme.BANDS[st.band].f * 1e6
        self.eme.leistung.zeige(*self._leistung_text(hz, st.modus == "cw", float(st.leistung_w)))

    def _pegel_anzeigen(self, kennung: str) -> None:
        einst = self.e.geraet(kennung)
        self.bedienung.txvga.blockSignals(True)
        self.bedienung.txvga.setValue(int((einst.verstaerkung if einst else {}).get("txvga", 0)))
        self.bedienung.txvga.blockSignals(False)

    def _txvga(self, wert: int) -> None:
        einst = self.e.geraet(self.kopf.sender.currentData() or "")
        if einst:
            einst.verstaerkung["txvga"] = int(wert)
        if self.tx_geraet and hasattr(self.tx_geraet, "setze_verstaerkung"):
            self.tx_geraet.setze_verstaerkung({"txvga": int(wert)})

    def _sendegeraet(self) -> tuple[TxSenke, str] | None:
        """Sendegerät öffnen (einmal je Auswahl). Halbduplex mit dem Empfänger wird abgelehnt."""
        kennung = self.kopf.sender.currentData() or ""
        if not kennung:
            QMessageBox.information(self, "Transmit", "No transmitter selected (header “Transmitter”; set the role in "
                                    "Settings to “Transmit”).")
            return None
        grund = self._lo_hindernis(kennung, self.kopf.aktuelles_band, senden=True)
        if grund:
            QMessageBox.information(self, "Transmit", grund)
            return None
        if self.empfang.laeuft and kennung == self.kopf.empfaenger.currentData():
            # Halbduplex an einem Gerät: senden über das Empfangsgerät, Empfang währenddessen pausiert
            from hamtoolbox.geraete.halbduplex import Halbduplex
            if not isinstance(self.empfang.geraet, TxSenke):
                QMessageBox.warning(self, "Transmit", f"{kennung} cannot transmit")
                return None
            if not isinstance(self.tx_geraet, Halbduplex) or self.tx_geraet.geraet is not self.empfang.geraet:
                if self.tx_geraet and not isinstance(self.tx_geraet, Halbduplex):
                    self.tx_geraet.schliessen()
                self.tx_geraet, self._tx_kennung = Halbduplex(self.empfang), kennung
            return self.tx_geraet, kennung.split(":", 1)[0]
        from hamtoolbox.geraete.halbduplex import Halbduplex
        if isinstance(self.tx_geraet, Halbduplex):        # Empfang läuft nicht mehr: eigenes Sendegerät öffnen
            self.tx_geraet = None
        if self.tx_geraet is None or self._tx_kennung != kennung:
            if self.tx_geraet:
                self.tx_geraet.schliessen()
            einst = self.e.geraet(kennung)
            d = geraete.erzeuge(kennung, einst.ppm if einst else 0.0, einst.verstaerkung if einst else {})
            if not isinstance(d, TxSenke):
                QMessageBox.warning(self, "Transmit", f"{kennung} cannot transmit")
                return None
            self.tx_geraet, self._tx_kennung = d, kennung
        return self.tx_geraet, kennung.split(":", 1)[0]

    def _sendefreigabe(self, bandeintrag: bool = True) -> bool:
        """Rufzeichen vorhanden; bei experimentellen Bändern einmal je Sitzung bestätigen. `bandeintrag=False`
        (DATV, ATV mit eigener Frequenz): der Eintrag der Kopfleiste zählt nicht, geprüft wird beim Senden."""
        if not self.e.station.rufzeichen:
            QMessageBox.information(self, "Transmit", "No transmission without a callsign (Settings → Station).")
            return False
        if not bandeintrag:
            return True
        b = self.kopf.aktuelles_band
        grund = getattr(self, "_nur_empfang", {}).get(b.schluessel) if b else None
        if grund and not sicherheit.FREIGABE.labor:
            QMessageBox.information(self, "Transmit", f"{b.anzeige}: RX only – {grund}.")
            return False
        hackrf_lo = bool(b and b.lo_hz and not b.sende_versatz_hz           # Transverter am HackRF: nur experimentell
                         and str(self.kopf.sender.currentData() or "").startswith("hackrf:"))
        if b and (b.experimentell or hackrf_lo) and b.schluessel not in self._experimentell_bestaetigt:
            antwort = QMessageBox.question(
                self, "Experimental transmission",
                f"<b>{b.anzeige}</b> is experimental.<br><br>"
                "Transmit only via cable with attenuation or within your license (band, power), "
                "after spurious emissions have been checked. The HackRF transmits without amplifier; power "
                "via the TX level.<br><br>Enable TX?")
            if antwort != QMessageBox.StandardButton.Yes:
                return False
            self._experimentell_bestaetigt.add(b.schluessel)
        return True

    def _enable_tx(self, an: bool) -> None:
        if an and not self._sendefreigabe():
            self.bedienung.enable_tx.setChecked(False)
            return
        self.qso.senden_an = an
        if an:
            self.qso.ohne_fortschritt = 0
            self.qso.tx = self.bedienung.tx_index

    def _datv_starten(self, par, datei, f_sig: float) -> None:
        """DVB-S senden: ffmpeg → Modulator → Sendegerät (Signal 500 kHz neben der Gerätemitte)."""
        from hamtoolbox.modi.datv.sender import DatvQuelle, ffmpeg_befehl
        if self._datv or self._atv or (self.aussendung and self.aussendung.laeuft):
            self.datv.zustand.setText("Already transmitting – stop first")
            return
        if not self._sendefreigabe(bandeintrag=False):
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        from hamtoolbox.geraete.hackrf import tx_filter_hz
        from hamtoolbox.modi.datv.dvbt import DvbtParameter
        # DVB-S/S2: 500 kHz neben der Gerätemitte; DVB-T (OFDM): mittig, der Gleichanteil trifft nur einen Träger
        ablage = 0.0 if isinstance(par, DvbtParameter) else -500_000.0
        mitte = f_sig - ablage
        von, bis = f_sig - par.bandbreite / 2, f_sig + par.bandbreite / 2
        labor = sicherheit.FREIGABE.labor
        try:
            sicherheit.betrieb(von, bis, par.bandbreite, "tv")          # Klasse, Bandplan (nicht im Labor)
            sicherheit.pruefe(mitte, von, bis, durchlass_hz=tx_filter_hz(mitte, (von, bis)), kabeltest=labor)
        except SendeSperre as exc:
            QMessageBox.warning(self, "DATV", str(exc))
            return
        s = self.e.station
        quelle = DatvQuelle(par, ablage, befehl=ffmpeg_befehl(par, s.rufzeichen, s.locator[:6].upper(), datei))
        try:
            geraet[0].starte_senden(mitte, quelle.rate, quelle, belegt_hz=(von, bis), kabeltest=labor)
        except Exception as exc:  # Gerät oder Freigabe
            quelle.beenden()
            QMessageBox.warning(self, "DATV", str(exc))
            return
        self._datv = (geraet[0], quelle)
        self.datv.zustand.setText(f"Transmitting DVB-S {f_sig / 1e6:.3f} MHz, {par.symbolrate / 1e3:.0f} kS/s, FEC "
                                  f"{par.coderate}")
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.bedienung.sendezustand.setText("DATV transmitting")

    def _datv_stoppen(self) -> None:
        if not self._datv:
            return
        geraet, quelle = self._datv
        self._datv = None
        quelle.beenden()
        try:
            geraet.stoppe_senden()
        except Exception:
            log.exception("DATV: stopping failed")
        self.datv.zustand.setText("Stopped")
        self.bedienung.sendezustand.setStyleSheet("")
        self.bedienung.sendezustand.setText("DATV stopped")

    # --- DATV-Empfang --------------------------------------------------------------------------
    def _datv_empfang_starten(self, par, f_sig: float, mitschnitt: bool) -> None:
        """DVB-S/S2/T empfangen: eigenes Empfangsgerät der Kopfleiste, Signal neben der Gerätemitte, Bild über ffmpeg."""
        from hamtoolbox.dienste import pfade
        from hamtoolbox.geraete.basis import RxQuelle
        from hamtoolbox.modi.datv import nativ
        from hamtoolbox.modi.datv.empfaenger import Abstimmung, DatvEmpfang, abstimmung
        self._datv_empfang_stoppen()
        self._atv_empfang_stoppen()                   # das Empfangsgerät kann nur einer nutzen
        if not nativ.verfuegbar():
            QMessageBox.warning(self, "DATV", "DATV receive needs the C core: run native/bauen.sh.")
            return
        kennung = self.kopf.empfaenger.currentData()
        einst = self.e.geraet(kennung) if kennung else None
        if not einst:
            QMessageBox.information(self, "DATV", "No receiver set up (Settings → Devices).")
            return
        if self.empfang.laeuft:
            self.kopf.start.setChecked(False)         # Gerät für den DATV-Empfang freigeben
        d = emp = None
        try:
            d = geraete.erzeuge(einst.kennung, einst.ppm, einst.verstaerkung)
            if not isinstance(d, RxQuelle):
                raise geraete.GeraeteFehler(f"{einst.kennung} cannot receive")
            d.oeffnen()
            if einst.kennung.startswith("datei:"):
                a = Abstimmung(d.mitte_hz, d.rate, f_sig - d.mitte_hz)
            else:
                a = abstimmung(par, f_sig)
                band = sicherheit.amateurband(a.mitte_hz)
                if not band or not band[0] <= f_sig - par.bandbreite / 2 <= f_sig + par.bandbreite / 2 <= band[1]:
                    raise geraete.GeraeteFehler(f"RX center {a.mitte_hz / 1e6:.3f} MHz or signal is not "
                                                "completely within an amateur radio band")
            ts = None
            if mitschnitt:
                ordner = pfade.aufnahmen_dir() / "datv"
                ordner.mkdir(parents=True, exist_ok=True)
                ts = ordner / f"{time.strftime('%Y%m%d_%H%M%S', time.gmtime())}_{f_sig / 1e6:.3f}MHz.ts"
            emp = DatvEmpfang(par, a, ts)
            d.starte_empfang(a.mitte_hz, a.rate, emp.block)
        except Exception as exc:  # Gerät, ffmpeg oder Bandgrenze verständlich melden
            log.exception("DATV receive could not be started")
            if emp:
                emp.beenden()
            if d:
                try:
                    d.schliessen()
                except Exception:
                    log.exception("DATV: device could not be closed")
            QMessageBox.warning(self, "DATV", str(exc))
            return
        self._datv_rx = (d, emp, 0)
        self.datv.empfang_gestartet()
        self.datv.rx_werte.setText(f"RX {f_sig / 1e6:.3f} MHz (device center {a.mitte_hz / 1e6:.3f} MHz, "
                                   f"{a.rate / 1e6:g} MS/s) – searching for signal …")
        self._datv_takt.start(200)

    def _datv_empfang_anzeigen(self) -> None:
        if not self._datv_rx:
            return
        d, emp, letzte = self._datv_rx
        nr, bild = emp.bild()
        if bild is not None and nr != letzte:
            self.datv.zeige_bild(bild)
            self._datv_rx = (d, emp, nr)
        st = emp.stand
        teile = [("● Sync" if st.sync else "○ searching for signal")]
        if st.sync:
            teile.append(f"MER {st.mer_db:.1f} dB, offset {st.ablage_hz - emp.abst.ablage_hz:+.0f} Hz")
        if st.rahmen_ok:
            teile.append(f"Frames {st.rahmen_ok}/{st.rahmen} (LDPC), packets {st.pakete}")
        else:
            teile.append(f"Packets {st.pakete} (errors {st.fehlerhaft}, corrected bytes {st.korrigiert})")
        teile.append(f"TS {emp.ts_rate / 1e3:.0f} kbit/s, pictures {nr}")
        if emp.verworfen or emp.luecken:
            teile.append(f"discarded blocks {emp.verworfen}, gaps {emp.luecken}")
        if emp.ts_datei:
            teile.append(f"Recording: {emp.ts_datei.name}")
        self.datv.rx_werte.setText(" · ".join(teile))

    def _datv_empfang_stoppen(self) -> None:
        self._datv_takt.stop()
        if not self._datv_rx:
            return
        d, emp, _ = self._datv_rx
        self._datv_rx = None
        try:
            d.stoppe_empfang()
            d.schliessen()
        except Exception:
            log.exception("DATV: receive could not be stopped")
        emp.beenden()
        self.datv.empfang_beendet()

    # --- ATV (analog) ---------------------------------------------------------------------------
    def _atv_starten(self, par, datei, f_traeger: float) -> None:
        """AM-/FM-ATV senden: ffmpeg → PAL-FBAS → Modulator → Sendegerät."""
        from hamtoolbox.geraete.hackrf import tx_filter_hz
        from hamtoolbox.modi.atv.betrieb import AtvQuelle, ffmpeg_befehl, ton_befehl
        from hamtoolbox.modi.atv.modulation import FM
        from hamtoolbox.modi.datv.empfaenger import FFMPEG_FEHLT, ffmpeg_pfad
        if self._atv or self._datv or (self.aussendung and self.aussendung.laeuft):
            self.atv.zustand.setText("Already transmitting – stop first")
            return
        if not self._sendefreigabe(bandeintrag=False):
            return
        ffmpeg = ffmpeg_pfad()
        if not ffmpeg:
            QMessageBox.warning(self, "ATV", FFMPEG_FEHLT + ".")
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        mitte = par.mitte(f_traeger)
        von, bis = par.belegt(f_traeger)
        labor = sicherheit.FREIGABE.labor
        try:
            sicherheit.betrieb(von, bis, par.bandbreite, "fmtv" if par.art == FM else "tv", traeger_hz=f_traeger)
            sicherheit.pruefe(mitte, von, bis, durchlass_hz=tx_filter_hz(mitte, (von, bis)), kabeltest=labor)
        except SendeSperre as exc:
            QMessageBox.warning(self, "ATV", str(exc))
            return
        s = self.e.station
        quelle = None
        try:
            from hamtoolbox.modi.atv.modulation import Modulator
            breite = Modulator(par).breite
            quelle = AtvQuelle(par, ffmpeg_befehl(ffmpeg, breite, s.rufzeichen, s.locator[:6].upper(), datei),
                               tonbefehl=ton_befehl(ffmpeg, datei) if par.ton else None)
            geraet[0].starte_senden(mitte, quelle.rate, quelle, belegt_hz=(von, bis), kabeltest=labor)
        except Exception as exc:  # Gerät, ffmpeg oder Freigabe verständlich melden
            log.exception("ATV: transmitting could not be started")
            if quelle:
                quelle.beenden()
            QMessageBox.warning(self, "ATV", str(exc))
            return
        self._atv = (geraet[0], quelle)
        self.atv.zustand.setText(f"Transmitting {par.art} {f_traeger / 1e6:.3f} MHz (occupied {von / 1e6:.3f}–{bis / 1e6:.3f} MHz, "
                                 f"{par.rate / 1e6:g} MS/s)")
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.bedienung.sendezustand.setText("ATV transmitting")

    def _atv_stoppen(self) -> None:
        if not self._atv:
            return
        geraet, quelle = self._atv
        self._atv = None
        quelle.beenden()
        try:
            geraet.stoppe_senden()
        except Exception:
            log.exception("ATV: stopping failed")
        self.atv.zustand.setText("Stopped")
        self.bedienung.sendezustand.setStyleSheet("")
        self.bedienung.sendezustand.setText("ATV stopped")

    def _atv_empfang_starten(self, par, f_traeger: float) -> None:
        """ATV empfangen: Empfangsgerät der Kopfleiste auf dieselbe Mitte wie beim Senden."""
        from hamtoolbox.geraete.basis import RxQuelle
        from hamtoolbox.modi.atv.betrieb import AtvEmpfang
        self._atv_empfang_stoppen()
        self._datv_empfang_stoppen()
        kennung = self.kopf.empfaenger.currentData()
        einst = self.e.geraet(kennung) if kennung else None
        if not einst:
            QMessageBox.information(self, "ATV", "No receiver set up (Settings → Devices).")
            return
        if self.empfang.laeuft:
            self.kopf.start.setChecked(False)         # Gerät für den ATV-Empfang freigeben
        mitte = par.mitte(f_traeger)
        von, bis = par.belegt(f_traeger)
        d = emp = None
        try:
            band = sicherheit.amateurband(mitte)
            if not einst.kennung.startswith("datei:") and (not band or not band[0] <= von <= bis <= band[1]):
                raise geraete.GeraeteFehler(f"RX center {mitte / 1e6:.3f} MHz or signal is not "
                                            "completely within an amateur radio band")
            d = geraete.erzeuge(einst.kennung, einst.ppm, einst.verstaerkung)
            if not isinstance(d, RxQuelle):
                raise geraete.GeraeteFehler(f"{einst.kennung} cannot receive")
            d.oeffnen()
            emp = AtvEmpfang(par, farbe=self.atv.rx_farbe.isChecked(), ton=self.atv.rx_ton.isChecked())
            d.starte_empfang(mitte, par.rate, emp.block)
        except Exception as exc:  # Gerät oder Bandgrenze verständlich melden
            log.exception("ATV receive could not be started")
            if emp:
                emp.beenden()
            if d:
                try:
                    d.schliessen()
                except Exception:
                    log.exception("ATV: device could not be closed")
            QMessageBox.warning(self, "ATV", str(exc))
            return
        self._atv_ton = None
        if self.atv.rx_ton.isChecked():
            from hamtoolbox.ui.tonausgabe import TonAusgabe
            try:
                self._atv_ton = TonAusgabe()
            except Exception as exc:  # kein Audiogerät: Bild trotzdem
                log.warning("ATV: audio output not possible: %s", exc)
        self._atv_rx = (d, emp, 0)
        self.atv.rx_start.setEnabled(False)
        self.atv.rx_werte.setText(f"RX {par.art} {f_traeger / 1e6:.3f} MHz (device center {mitte / 1e6:.3f} MHz, "
                                  f"{par.rate / 1e6:g} MS/s) – searching for sync …")
        self._atv_takt.start(100)

    def _atv_empfang_anzeigen(self) -> None:
        if not self._atv_rx:
            return
        d, emp, letzte = self._atv_rx
        nr, bild = emp.bild()
        if bild is not None and nr != letzte:
            self.atv.zeige_bild(bild)
            self._atv_rx = (d, emp, nr)
        if getattr(self, "_atv_ton", None):
            self._atv_ton.schreiben(emp.ton_holen(), self.atv.lautstaerke.value() / 100)
        st = emp.stand
        teile = ["● picture" if st.bilder else "○ searching for sync", f"Level {st.pegel_db:.1f} dBFS",
                 f"Fields {st.halbbilder}, frames {st.bilder}"]
        if st.bilder:
            teile.append("color" if st.farbe else "black and white")
        if self.atv.rx_ton.isChecked():
            teile.append(f"Audio {20 * np.log10(st.ton_pegel + 1e-6):.0f} dB" + ("" if getattr(self, "_atv_ton", None)
                                                                             else " (no audio output)"))
        if st.verworfen:
            teile.append(f"discarded blocks {st.verworfen}")
        self.atv.rx_werte.setText(" · ".join(teile))

    def _atv_empfang_stoppen(self) -> None:
        if not hasattr(self, "_atv_takt"):
            return
        self._atv_takt.stop()
        if not self._atv_rx:
            return
        d, emp, _ = self._atv_rx
        self._atv_rx = None
        if getattr(self, "_atv_ton", None):
            self._atv_ton.stoppen()
            self._atv_ton = None
        try:
            d.stoppe_empfang()
            d.schliessen()
        except Exception:
            log.exception("ATV: receive could not be stopped")
        emp.beenden()
        self.atv.empfang_beendet()

    def halt_tx(self) -> None:
        """Sofort aufhören zu senden."""
        self._packet_warten = []                       # wartende Packet-Rahmen verwerfen
        for ansicht in ("freedata", "ardop"):          # Datenstationen: Freigabe weg, laufenden Burst beenden
            if hasattr(self, ansicht):
                getattr(self, ansicht).freigabe.setChecked(False)
        if getattr(self, "_burst_quelle", None) is not None:
            self._burst_quelle.beenden()
        self._echo_stoppen()
        if getattr(self, "_js8", None) is not None:
            self._js8[1].abbrechen()
        if getattr(self, "_m17_tx", None):
            self._m17_stoppen(sofort=True)
        if getattr(self, "_freedv_tx", None):
            self._freedv_stoppen()
        if hasattr(self, "klartext"):
            self.klartext.schleife.stoppen("Halt Tx")
            self.hell.schleife.stoppen("Halt Tx")
            self.packet.bake_stoppen()
        self._datv_stoppen()
        self._atv_stoppen()
        self._testauftraege.clear()
        if self._bake:
            self.cwa.zeige_zustand("Beacon stopped")
        self._bake = None
        self.bedienung.tune.blockSignals(True)
        self.bedienung.tune.setChecked(False)
        self.bedienung.tune.blockSignals(False)
        self.qso.senden_an = False
        self.bedienung.enable_tx.setChecked(False)
        if self.aussendung and self.aussendung.laeuft:
            self.aussendung.abbrechen()
        self.bedienung.sendezustand.setText("Halt Tx")

    def _senden_planen(self) -> None:
        """Im 200-ms-Takt: rechtzeitig vor dem nächsten passenden Slot eine Aussendung anlegen."""
        if self.aussendung and self.aussendung.laeuft:
            return
        test = bool(self._testauftraege)
        if not (self.qso.senden_an or test):
            return
        b = self.kopf.aktuelles_band
        if not b or not ba.bekannt(b.modus):
            return
        modus = self._testauftraege[0]["modus"] if test else b.modus
        jetzt = time.time()
        if not test and ba.ist_bake(modus):
            self._bake_planen(modus, jetzt)
            return
        if test and self._testauftraege[0]["jeder_slot"]:
            gerade = (int(jetzt // ba.periode(modus)) + 1) % 2 == 0
        else:
            gerade = self._testauftraege[0]["gerade"] if test else self.bedienung.gerade.isChecked()
        slot = sendemodul.spaetester_einstieg(jetzt, modus, gerade)
        if slot is None:
            slot = sendemodul.naechster_sendeslot(jetzt, modus, gerade)
            if slot + ba.startversatz(modus) - jetzt > sendemodul.VORLAUF_S + 0.8:
                return  # noch zu früh
        geraet = self._sendegeraet()
        if geraet is None:
            self.halt_tx()
            return
        dial = self._tx_dial_hz()
        if test:
            t = self._testauftraege.pop(0)
            auftrag = sendemodul.Auftrag(t["text"], modus, dial, t["audio"], slot, versatz_hz=t["versatz"],
                                         drift_hz_s=t["drift"], snr_db=t["snr"])
        else:
            self.qso.tx = self.bedienung.tx_index
            text = self.bedienung.tx_text[self.qso.tx].text().strip().upper()
            # EME-Vorkorrektur: Doppler zur Mitte der Aussendung und als Rampe über die Aussendung, sonst kommt
            # bei der Gegenstation eine Drift an (Q65-60A verträgt schon < 1 Hz je Durchgang nicht)
            tx_mitte, tx_drift = self._eme_tx_fuer(slot + ba.startversatz(modus) + ba.dauer(modus) / 2)
            auftrag = sendemodul.Auftrag(text, modus, dial - getattr(self, "_eme_tx", 0.0) + tx_mitte,
                                         float(self.bedienung.tx_hz.value()), slot, drift_hz_s=tx_drift)
        einst = self.e.geraet(self._tx_kennung)
        verzug = float((einst.verstaerkung if einst else {}).get("tx_verzug_ms", 0)) / 1000.0
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, verzug,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, test)))
        except (SendeSperre, ValueError) as exc:
            self.halt_tx()
            QMessageBox.warning(self, "Transmit", str(exc))
            return
        self.aussendung.starte()
        self._letzte_tx = (slot, auftrag.text)
        self.bedienung.sendezustand.setText(f"Transmitting {time.strftime('%H:%M:%S', time.gmtime(slot))}: {auftrag.text}")
        self.bedienung.sendezustand.setStyleSheet("color:#ff6b6b; font-weight:bold")
        self.statusBar().showMessage(f"Transmit: {auftrag.text} on {auftrag.signal_hz / 1e6:.6f} MHz "
                                     f"({geraet[1]}, TX-VGA {self.bedienung.txvga.value()})")

    def _bake_planen(self, modus: str, jetzt: float) -> None:
        """WSPR/FST4W: je Periode einmal auslosen (Tx-Anteil), dann rechtzeitig die Aussendung anlegen."""
        import random
        per = ba.periode(modus)
        slot = (int(jetzt // per) + 1) * per
        if slot + ba.startversatz(modus) - jetzt > sendemodul.VORLAUF_S + 0.8:
            return
        if getattr(self, "_bake_slot", None) != slot:
            self._bake_slot = slot
            self._bake_senden_jetzt = random.random() * 100 < self.bedienung.anteil.value()
            if not self._bake_senden_jetzt:
                self.bedienung.sendezustand.setText(f"RX {time.strftime('%H:%M', time.gmtime(slot))} "
                                                    f"(TX share {self.bedienung.anteil.value()} %)")
        if not self._bake_senden_jetzt:
            return
        self._bake_senden_jetzt = False                   # je Periode höchstens einmal
        geraet = self._sendegeraet()
        if geraet is None:
            self.halt_tx()
            return
        text = self.bedienung.tx_text[5].text().strip().upper()
        auftrag = sendemodul.Auftrag(text, modus, self._tx_dial_hz(), float(self.bedienung.tx_hz.value()), slot)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "wspr")))
        except (SendeSperre, ValueError) as exc:
            self.halt_tx()
            QMessageBox.warning(self, "Transmit", str(exc))
            return
        self.aussendung.starte()
        self.bedienung.sendezustand.setText(f"Transmitting {time.strftime('%H:%M', time.gmtime(slot))}: {text}")
        self.bedienung.sendezustand.setStyleSheet("color:#ff6b6b; font-weight:bold")

    def _aussendung_fertig(self, daten) -> None:
        aussendung, test = daten
        self._cat_port_uebernehmen(getattr(aussendung.geraet, "geraet", aussendung.geraet), self._tx_kennung)
        self.bedienung.sendezustand.setStyleSheet("")
        a = aussendung.auftrag
        if aussendung.fehler:
            self.bedienung.sendezustand.setText(f"Error: {aussendung.fehler}")
            self.halt_tx()
            QMessageBox.warning(self, "Transmit", aussendung.fehler)
            return
        richtung = "Tx" if not aussendung.abgebrochen.is_set() else "TX aborted"
        self.bedienung.sendezustand.setText(f"{richtung} {time.strftime('%H:%M:%S', time.gmtime(a.slot_beginn))}: "
                                            f"{a.text}")
        try:
            alltxt.anhaengen([alltxt.zeile(a.slot_beginn, a.dial_hz, "Tx", a.modus, 0, 0.0, a.audio_hz, a.text)])
        except OSError:
            log.exception("ALL.TXT not writable")
        if test == "jtty":
            self.jtty.zustand.setText(f"Sent: {a.text}")
            return
        if test == "klartext":
            ansicht = self.hell if ba.ist_hell(a.modus) else self.klartext
            ansicht.zustand.setText("Sent" if not aussendung.abgebrochen.is_set() else "Aborted")
            ansicht.schleife.ausgesendet(aussendung.abgebrochen.is_set())
            return
        if test == "packet":
            self.packet.zustand.setText("Sent" if not aussendung.abgebrochen.is_set() else "Aborted")
            warten, self._packet_warten = getattr(self, "_packet_warten", []), []
            if warten and not aussendung.abgebrochen.is_set():
                QTimer.singleShot(300, lambda: self._packet_senden(warten))     # Empfänger der Gegenstation frei
            return
        if test == "kgstv":
            self.kgstv.zustand.setText("Sent" if not aussendung.abgebrochen.is_set() else "Aborted")
            return
        if test == "sstv":
            self.sstv.zustand.setText("Sent" if not aussendung.abgebrochen.is_set() else "Aborted")
            return
        if test == "wspr":
            self.bedienung.sendezustand.setText("Sent" if not aussendung.abgebrochen.is_set() else "Aborted")
            return
        if test == "tune":
            self.bedienung.tune.blockSignals(True)
            self.bedienung.tune.setChecked(False)
            self.bedienung.tune.blockSignals(False)
            self.bedienung.sendezustand.setText("Tune finished")
            return
        if test == "bake":
            if self._bake and not aussendung.abgebrochen.is_set():
                self._bake["rest"] -= 1
                if self._bake["rest"] != 0:
                    QTimer.singleShot(1000, self._bake_senden)
                    return
            self._bake = None
            self.bedienung.sendezustand.setText("Beacon finished")
            self.cwa.zeige_zustand("Beacon finished")
            return
        if test or aussendung.abgebrochen.is_set():
            return
        self.qso.nach_aussendung()
        if not self.qso.senden_an:
            self.bedienung.enable_tx.setChecked(False)
        if self.qso.fertig:
            self._loggen()

    # --- Logbuch -------------------------------------------------------------------------------
    def logbuch_zeigen(self) -> None:
        from hamtoolbox.dienste import logbuch
        from hamtoolbox.ui.log_ansicht import LogFenster
        if self._log_fenster is None:
            self._log_fenster = LogFenster(logbuch.Logbuch.standard(), self.e.logserver, self.e.station.rufzeichen,
                                           locator=self.e.station.locator, cabrillo_vorgabe=self.e.cabrillo)
            self._log_fenster.zugaenge_geaendert.connect(self._zugaenge_speichern)
            self._log_fenster.menue_zusatz = self._menue_zusatz
        self._log_fenster.neu_laden()
        self._log_fenster.show()
        self._log_fenster.raise_()

    def _zugaenge_speichern(self) -> None:
        if self._sitzung_speichern:
            try:
                konfiguration.speichere(self.e)
            except OSError:
                log.exception("Settings could not be saved")

    def _qso_eintragen(self, q) -> None:
        """QSO ins Logbuch; danach automatisch an die eingeschalteten Logserver und lokalen Programme."""
        from hamtoolbox.dienste import logbuch, logserver
        if hasattr(q, "operator") and not q.operator:
            q.operator = self.e.station.operator          # Clubstation: ADIF OPERATOR neben STATION_CALLSIGN
        lb = logbuch.Logbuch.standard()
        satz = logbuch.aus_qso(q)
        try:
            lb.hinzufuegen(satz)
        except OSError as exc:
            QMessageBox.warning(self, "Log", f"Log file not writable: {exc}")
            return
        index = len(lb.lesen()) - 1
        self.statusBar().showMessage(f"QSO with {q.rufzeichen} logged ({lb.pfad})")
        self.klartext.markierung_erneuern()
        if self._log_fenster is not None:
            self._log_fenster.neu_laden()
        dienste = logserver.automatisch(self.e.logserver)
        if not dienste:
            return
        z, ruf = self.e.logserver, self.e.station.rufzeichen

        def lauf() -> None:
            for d in dienste:
                self._upload_fertig.emit(d, [index], logserver.senden(d, z, [satz], ruf))
        threading.Thread(target=lauf, daemon=True, name="upload-auto").start()

    def _upload_ergebnis(self, dienst: str, idx: list, erg: list) -> None:
        from hamtoolbox.dienste import logbuch
        if dienst in logbuch.DIENSTE and erg and all(e.ok for e in erg):
            logbuch.Logbuch.standard().status_setzen(idx, dienst)
        if any(e.abschalten for e in erg) and dienst not in self.e.logserver.gesperrt:
            self.e.logserver.gesperrt.append(dienst)
            self._zugaenge_speichern()
            QMessageBox.warning(self, "Log services", f"{erg[0].meldung}\n\nAutomatic upload to this service is "
                                "disabled until the credentials have been checked (Log → Accounts).")
        if erg:
            self.statusBar().showMessage(erg[-1].meldung)
        if self._log_fenster is not None:
            self._log_fenster.neu_laden()

    def _log_vorgaben(self, modus: str, q=None) -> LogVorgaben:
        """Vorschläge für den Logdialog: Contest, eigener DOK und Anlage, Ausbreitung nach Reiter und Band
        (EME, Airplane Scatter, Sporadic-E, Meteor Scatter, Satellit QO-100), Antennenrichtung, Länderdaten."""
        st = self.e.station
        from hamtoolbox.dienste import profile as pm
        ap = pm.ausruestung_profil(self.e)
        v = LogVorgaben(contest_id=self.e.contest.contest_id if self.e.contest.art else "",
                        eigener_dok=st.dok, anlage=st.anlage, antenne=st.antenne, operator=st.operator,
                        leistung_w=ap.leistung_w if ap else 0.0,
                        laender=getattr(self, "_laender", None) or getattr(self, "_laender_lokal", None))
        b = self.kopf.aktuelles_band
        aktuell = self.reiter.currentWidget() if hasattr(self, "reiter") else None
        sichtbar = lambda w: self.reiter.isTabVisible(self.reiter.indexOf(w))   # noqa: E731
        if b is not None and (b.sende_versatz_hz or "QO-100" in b.name):
            audio = q.freq_hz - b.dial_hz if q is not None and q.freq_hz else float(self.bedienung.tx_hz.value())
            v.prop_mode, v.sat_name, v.sat_mode = "SAT", "QO-100", "SX"
            v.freq_rx_hz = b.dial_hz + audio if not (q is not None and q.freq_hz) else q.freq_hz
            v.freq_tx_hz = b.sende_dial_hz(b.dial_hz) + audio
        elif (sichtbar(self._regen_seite) and aktuell is self._regen_seite) or \
                (getattr(self, "_rs_cw", False) and self._ap_name == "cw"):
            v.prop_mode = "RS"
        elif sichtbar(self.eme) and (aktuell is self.eme or self.e.eme.doppler != "aus"):
            v.prop_mode = "EME"
            z = getattr(self.eme, "z", None)
            if z is not None:
                v.ant_az, v.ant_el = round(z.mond.az, 1), round(z.mond.alt, 1)
        elif sichtbar(self.flug) and aktuell is self.flug:
            v.prop_mode = "AS"
        elif sichtbar(self.es) and aktuell is self.es:
            v.prop_mode = "ES"
        elif ba.ist_msk(modus) or (sichtbar(self.meteor) and aktuell is self.meteor):
            v.prop_mode = "MS"
            if self.meteor.strom_liste.rowCount() and self.meteor.strom_liste.item(0, 1):
                v.ms_shower = self.meteor.strom_liste.item(0, 1).text()
        return v

    def _contest_nummer_weiter(self, q) -> None:
        """Nach dem Logeintrag: verwendete eigene Nummer verbraucht → nächste."""
        if self.e.contest.art and str(getattr(q, "stx", "")).isdigit() and int(q.stx) >= self.e.contest.naechste_nr:
            self.bedienung.nummer.setValue(int(q.stx) + 1)        # speichert über _contest_art

    def _loggen_von_hand(self) -> None:
        """Knopf „Log“ (FT8, FT4, Q65, JT65, JT4, MSK144): QSO auch ohne 73 loggen – nur auf Wunsch. Fehlt der
        laufende QSO-Stand, kommen DX Call, Grid und Rapport aus der Bedienung."""
        from dataclasses import replace as _ersetzen
        q = self.qso.qso
        dx = self.bedienung.dx_ruf.text().strip().upper()
        if dx and dx != q.dx:
            q = QsoDaten(dx=dx, dx_locator=self.bedienung.dx_loc.text().strip(),
                         rst_gesendet=f"{self.bedienung.rapport.value():+03d}", beginn=time.time(),
                         freq_hz=self.kopf.dial.value() * 1e6 + self.bedienung.tx_hz.value(),
                         stx=f"{self.e.contest.naechste_nr:03d}" if self.e.contest.art else "")
        elif not q.dx:
            self.statusBar().showMessage("Log: no DX Call – call a station first or enter the DX Call")
            return
        else:
            q = _ersetzen(q)
        b = self.kopf.aktuelles_band
        m = b.modus if b else "FT8"
        d = LogDialog(q, m, self.e.station.rufzeichen, self.e.station.locator, self, self._log_vorgaben(m, q))
        if d.exec():
            eintrag = d.qso()
            self._qso_eintragen(eintrag)
            self._contest_nummer_weiter(eintrag)
            self.qso.log_erledigt()

    def _loggen(self) -> None:
        b = self.kopf.aktuelles_band
        m = b.modus if b else "FT8"
        d = LogDialog(self.qso.qso, m, self.e.station.rufzeichen, self.e.station.locator, self,
                      self._log_vorgaben(m, self.qso.qso))
        if d.exec():
            eintrag = d.qso()
            self._qso_eintragen(eintrag)
            self._contest_nummer_weiter(eintrag)
        self.qso.log_erledigt()

    # --- JTTY ---------------------------------------------------------------------------------
    def _jtty_empfangen(self, m) -> None:
        self.jtty.meldung(m)
        if self._letzte_tx and m.text == self._letzte_tx[1] and m.fertig:
            self.jtty.zustand.setText(f"Check ✓ own transmission received at {m.freq_hz:.0f} Hz")
        if m.fertig:
            try:
                alltxt.anhaengen([alltxt.zeile(m.t_utc or time.time(), self.kopf.dial.value() * 1e6, "Rx", "JTTY",
                                               0, 0.0, m.freq_hz, m.text)])
            except OSError:
                log.exception("ALL.TXT not writable")

    # --- PSK/RTTY -----------------------------------------------------------------------------
    def _klartext_einrichten(self, modus: str) -> None:
        f = float(self.bedienung.rx_hz.value())
        melden = self.klartext.zeichen
        if ba.ist_hell(modus):
            self.klartext_empf = hellmodul.HellEmpfaenger(self.hell.spalte, hellmodul.modus_aus_name(modus), f)
        elif ba.ist_psk(modus):
            self.klartext_empf = pskmodul.PskEmpfaenger(melden, pskmodul.modus_aus_name(modus), f)
        elif ba.ist_olivia(modus):
            self.klartext_empf = oliviamodul.OliviaEmpfaenger(melden, oliviamodul.modus_aus_name(modus), f)
        else:
            self.klartext_empf = rttymodul.RttyEmpfaenger(melden, rttymodul.modus_aus_name(modus), f)
        self._usb = UsbDemodulator()
        self._klartext_einstellen()

    def _klartext_einstellen(self) -> None:
        e = self.klartext_empf
        if e is None:
            return
        if isinstance(e, pskmodul.PskEmpfaenger):
            e.afc = self.klartext.afc.isChecked()
            e.sperre = 0.4 if self.klartext.sperre.isChecked() else 0.0
        elif isinstance(e, hellmodul.HellEmpfaenger):
            return
        elif isinstance(e, oliviamodul.OliviaEmpfaenger):
            e.sperre = 11.0 if self.klartext.sperre.isChecked() else 5.0   # ohne Sperre: schwächere Synchronisation
        else:
            e.afc = self.klartext.afc.isChecked()
            e.umgekehrt = self.klartext.umkehren.isChecked()
            e.unshift_on_space = self.klartext.usos.isChecked()
            e.sperre = 0.55 if self.klartext.sperre.isChecked() else 0.0

    def _klartext_senden(self, text: str) -> bool:
        """PSK, RTTY, Olivia oder Hell sofort senden (kein Zeitraster); True, wenn die Aussendung läuft."""
        self.klartext.eigen, self.klartext.locator = self.e.station.rufzeichen, self.e.station.locator
        self.hell.eigen, self.hell.locator = self.e.station.rufzeichen, self.e.station.locator
        b = self.kopf.aktuelles_band
        ansicht = self.hell if b and ba.ist_hell(b.modus) else self.klartext
        if self.aussendung and self.aussendung.laeuft:
            ansicht.zustand.setText("Still transmitting – please wait or stop")
            return False
        if not b or not ba.ist_klartext(b.modus):
            ansicht.zustand.setText("Choose a band with PSK31/63/125, RTTY, Olivia or HELL")
            return False
        if ba.ist_hell(b.modus):
            norm = hellmodul.normalisieren(text)
        elif ba.ist_psk(b.modus):
            norm = pskmodul.normalisieren(text)
        elif ba.ist_olivia(b.modus):
            norm = oliviamodul.normalisieren(text)
        else:
            norm = rttymodul.normalisieren(text)
        if not norm.strip():
            return False
        if not self._sendefreigabe():
            return False
        geraet = self._sendegeraet()
        if geraet is None:
            return False
        auftrag = sendemodul.Auftrag(norm, b.modus, self._tx_dial_hz(), float(self.bedienung.tx_hz.value()),
                                     time.time() + sendemodul.VORLAUF_S + 0.2)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "klartext")))
        except (SendeSperre, ValueError) as exc:
            QMessageBox.warning(self, "Transmit", str(exc))
            return False
        self.aussendung.starte()
        if ansicht is self.klartext:
            self.klartext.zeichen(("\n" if not self.klartext.empfang.toPlainText().endswith("\n") else "") + norm,
                                  eigene=True)
        ansicht.zustand.setText(f"Transmitting {b.modus}: {norm} ({self.aussendung.wellenform.dauer:.0f} s) …")
        return True

    def _logsaetze(self) -> list[dict]:
        """Logsätze für „bereits gearbeitet“ (kurz zwischengespeichert, neu nach jedem Eintrag oder Logwechsel)."""
        from hamtoolbox.dienste import logbuch
        pfad = adif.datei()
        stand = (pfad, pfad.stat().st_mtime, pfad.stat().st_size) if pfad.exists() else (pfad, 0.0, 0)
        if getattr(self, "_logsaetze_stand", None) != stand:
            self._logsaetze_stand = stand
            self._logsaetze_cache = logbuch.Logbuch(pfad).lesen() if pfad.exists() else []
        return self._logsaetze_cache

    def _klartext_loggen(self, ansicht=None) -> None:
        """QSO-Bereich der Klartext-Arbeitsplätze (PSK, RTTY, Olivia, HELL) ins Log."""
        ansicht = ansicht or self.klartext
        b = self.kopf.aktuelles_band
        q = ansicht.qso.daten(self.kopf.dial.value() * 1e6 + self.bedienung.rx_hz.value())
        m = b.modus if b else ("HELL" if ansicht is self.hell else "PSK31")
        v = self._log_vorgaben(m, q)
        v.name, v.qth = ansicht.qso.name.text().strip(), ansicht.qso.qth.text().strip()
        d = LogDialog(q, m, self.e.station.rufzeichen, self.e.station.locator, self, v)
        if d.exec():
            self._qso_eintragen(d.qso())
            ansicht.qso.neu()

    def _jtty_senden(self, text: str) -> None:
        """JTTY sofort senden (kein Zeitraster)."""
        self.jtty.eigen, self.jtty.locator = self.e.station.rufzeichen, self.e.station.locator
        if self.aussendung and self.aussendung.laeuft:
            self.jtty.zustand.setText("Still transmitting – please wait or stop")
            return
        b = self.kopf.aktuelles_band
        if not b or not ba.ist_jtty(b.modus):
            self.jtty.zustand.setText("Choose a band with mode JTTY")
            return
        if not self._sendefreigabe():
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        try:
            _, norm = jttymodul.kodieren(text)
        except (ValueError, RuntimeError) as exc:
            self.jtty.zustand.setText(str(exc))
            return
        dial = self._tx_dial_hz()
        auftrag = sendemodul.Auftrag(norm, "JTTY", dial, float(self.bedienung.tx_hz.value()),
                                     time.time() + sendemodul.VORLAUF_S + 0.2)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "jtty")))
        except (SendeSperre, ValueError) as exc:
            QMessageBox.warning(self, "Transmit", str(exc))
            return
        self.aussendung.starte()
        self._letzte_tx = (auftrag.slot_beginn, norm)
        self.jtty.meldung(jttymodul.JttyMeldung(-1, norm, auftrag.audio_hz, 0.0, True, auftrag.slot_beginn),
                          eigene=True)
        self.jtty.zustand.setText(f"Transmitting: {norm}")

    def _kontrolle_eigene_aussendung(self, erg: SlotErgebnis) -> None:
        """Hört ein Empfänger die eigene Aussendung (Kabel, zweites Gerät), wird sie bestätigt."""
        if not self._letzte_tx or abs(self._letzte_tx[0] - erg.beginn) > 1:
            return
        for d in erg.dekodierungen:
            if d.text == self._letzte_tx[1]:
                self.bedienung.sendezustand.setText(
                    f"Check ✓ own transmission received: {d.snr_db:+d} dB, DT {d.dt:+.1f} s, {d.freq_hz:.0f} Hz")
                return

    def _sstv_senden(self, bild, modus_name: str) -> None:
        """SSTV-Bild sofort senden (ohne Zeitraster)."""
        if self.aussendung and self.aussendung.laeuft:
            self.sstv.zustand.setText("Still transmitting – please wait or stop")
            return
        b = self.kopf.aktuelles_band
        if not b or not ba.ist_sstv(b.modus):
            self.sstv.zustand.setText("Choose a band with mode SSTV")
            return
        if not self._sendefreigabe():
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        text = sstv_sender.vorbereiten(bild, modus_name)
        dial = self._tx_dial_hz()
        auftrag = sendemodul.Auftrag(text, "SSTV", dial, 0.0, time.time() + sendemodul.VORLAUF_S + 0.2)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "sstv")))
        except (SendeSperre, ValueError) as exc:
            QMessageBox.warning(self, "SSTV", str(exc))
            return
        self.aussendung.starte()
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.sstv.zustand.setText(f"Transmitting {modus_name} ({sstv_sender.dauer_s(modus_name):.0f} s) …")

    # --- KG-STV -------------------------------------------------------------------------------
    def _kgstv_bild_senden(self, bild, sc: int, fsk4: bool, faltung: bool) -> None:
        self.kgstv.eigen = self.e.station.rufzeichen
        if not self.e.station.rufzeichen:
            self.kgstv.zustand.setText("Callsign missing (Settings)")
            return
        self._kgstv_senden(kgstvmodul.rahmen_bild(bild, self.e.station.rufzeichen, sc, fsk4, faltung))

    def _kgstv_text_senden(self, text: str, fsk4: bool, faltung: bool) -> None:
        if not self.e.station.rufzeichen:
            self.kgstv.zustand.setText("Callsign missing (Settings)")
            return
        rahmen = kgstvmodul.rahmen_text(self.e.station.rufzeichen, text, fsk4, faltung)
        self.kgstv.nachricht(f"(sent) {self.e.station.rufzeichen.upper()}>{text}")
        self._kgstv_senden(rahmen)

    # --- FreeDV -------------------------------------------------------------------------------
    # --- FreeDATA ------------------------------------------------------------------------------------
    def _fd_einrichten(self, b) -> None:
        from hamtoolbox.modi.freedata import funk, modem, station
        ok, grund = modem.verfuegbar()
        if not ok:
            self.freedata.kopf.setText(grund)
            self.klartext_empf = None
            return
        s = self.e.station
        if self._fd is None or self._fd[0].fabrik.ruf != f"{s.rufzeichen.upper()}-0":
            self._fd_beenden()
            emp = funk.Empfaenger(lambda e: st.empfangen(e), station.GRUNDMODI)
            st = station.Station(s.rufzeichen or "N0CALL", s.locator or "JJ00aa", self._fd_senden,
                                 self.freedata.melden, emp.setze_modi, darf_senden=lambda: self._fd_tx is not None)
            self._fd = (st, emp)
            self.freedata.setze_station(st)
        self.klartext_empf = self._fd[1]
        self._usb = UsbDemodulator()
        self.freedata.kopf.setText(f"FreeDATA – USB, dial {b.dial_hz / 1e6:.4f} MHz, signal 230 … 2770 Hz "
                                   f"(Station {self._fd[0].fabrik.ruf}, {self._fd[0].fabrik.grid})"
                                   + ("" if self.empfang.laeuft else " – start RX"))

    def _fd_beenden(self) -> None:
        if self._fd is not None:
            st, emp = self._fd
            self.freedata.freigabe.setChecked(False)
            self.freedata.setze_station(None)
            if self.klartext_empf is emp:
                self.klartext_empf = None
            emp.beenden()
            self._fd = None

    def _fd_freigabe(self, an: bool) -> None:
        """„Senden freigeben“: Rufzeichen, Band und Sendegerät hier (GUI-Faden) prüfen; gesendet wird dann aus den
        Fäden der Station."""
        if not an:
            self._fd_tx = None
            return
        b = self.kopf.aktuelles_band
        ok = bool(b and ba.ist_freedata(b.modus)) and self._sendefreigabe()
        geraet = self._sendegeraet() if ok else None
        if geraet is None:
            self.freedata.freigabe.blockSignals(True)
            self.freedata.freigabe.setChecked(False)
            self.freedata.freigabe.blockSignals(False)
            return
        self._fd_tx = geraet
        if self._fd is not None:
            self._fd[0].nachholen()

    def _fd_senden(self, mode, rahmen: list[bytes]) -> None:
        """Aus einem Faden der Station: Burst modulieren, über das Sendegerät senden, bis zum Ende warten."""
        from hamtoolbox.modi.freedata import funk, modem
        if self._fd_tx is None or self._fd is None:
            self.freedata.melden("fehler", {"text": "TX not enabled – transmission suppressed"})
            return
        geraet, art = self._fd_tx
        emp = self._fd[1]
        if not hasattr(self, "_fd_mod"):
            self._fd_mod = modem.Modulator()
        audio = self._fd_mod.burst(mode, rahmen)
        emp.sendet.set()
        try:
            self._burst_senden(geraet, art, audio, modem.RATE, *funk.belegt(mode))
        except (SendeSperre, ValueError) as exc:
            self.freedata.melden("fehler", {"text": f"TX blocked: {exc}"})
        finally:
            emp.sendet.clear()

    def _burst_senden(self, geraet, art: str, audio, rate_ein: int, u: float, o: float) -> None:
        """Fertigen Burst (Ton um 1500 Hz) als USB-Signal senden und bis zum Ende warten. Aus Fäden der Stationen;
        prüft Band und Sendemitte und löst sonst SendeSperre/ValueError aus."""
        from hamtoolbox.modi.freedata import funk
        dial = self._tx_dial_hz()
        von, bis = dial + u, dial + o
        labor = sicherheit.FREIGABE.labor
        if not labor:
            sicherheit.betrieb(von, bis, o - u, "digital")
        rate = sendemodul.RATE_SENDEN.get(art, 2_000_000.0)
        durchlass = sendemodul.DURCHLASS_HZ.get(art, 1_750_000.0)
        mitte = sicherheit.sendemitte(von, bis, dial + 1_500.0 - sendemodul.ABLAGE_HZ.get(art, -100_000.0),
                                      durchlass, kabeltest=labor, bandfilter=self._tx_bandfilter())
        sicherheit.pruefe(mitte, von, bis, durchlass, kabeltest=labor, bandfilter=self._tx_bandfilter())
        self._burst_quelle = quelle = funk.BurstQuelle(audio, rate, dial - mitte, rate_ein)
        try:
            if hasattr(geraet, "dial_vorschlagen"):
                geraet.dial_vorschlagen(dial)
            geraet.starte_senden(mitte, rate, quelle, beim_ende=quelle.fertig.set, belegt_hz=(von, bis),
                                 kabeltest=labor)
            quelle.fertig.wait(quelle.dauer_s + 5)
            time.sleep(0.15)
        finally:
            self._burst_quelle = None
            geraet.stoppe_senden()

    # --- ARDOP -----------------------------------------------------------------------------------
    def _ardop_einrichten(self, b) -> None:
        """Modem und Station anlegen (auch ohne laufenden Empfang) und an den Empfangston hängen."""
        from hamtoolbox.modi.ardop import modem, station
        ok, grund = modem.verfuegbar()
        if not ok:
            self.ardop.kopf.setText(grund)
            self.klartext_empf = None
            return
        s = self.e.station
        ruf = (s.rufzeichen or "N0CALL").upper()
        if self._ardop is None or (self._ardop.ruf, self._ardop.locator) != (ruf, s.locator or "JJ00aa"):
            self._ardop_beenden()
            self._ardop = station.Station(ruf, s.locator or "JJ00aa", self._ardop_senden, self.ardop.melden,
                                          lambda: self._ardop_tx is not None, self.ardop.bandbreite.currentData())
            self.ardop.setze_station(self._ardop)
            self._ardop_schnittstelle()
        self.klartext_empf = self._ardop
        self._usb = UsbDemodulator()
        self.ardop.kopf.setText(f"ARDOP – USB, dial {b.dial_hz / 1e6:.4f} MHz, signal around 1500 Hz "
                                f"(Station {ruf})" + ("" if self.empfang.laeuft else " – start RX"))

    def _ardop_beenden(self) -> None:
        if self._ardop is not None:
            st = self._ardop
            self.ardop.freigabe.setChecked(False)
            self.ardop.setze_station(None)
            if self.klartext_empf is st:
                self.klartext_empf = None
            self._ardop = None
            st.beenden()

    def _ardop_freigabe(self, an: bool) -> None:
        geraet = None
        if an:
            b = self.kopf.aktuelles_band
            ok = bool(b and ba.ist_ardop(b.modus)) and self._sendefreigabe()
            geraet = self._sendegeraet() if ok else None
            if geraet is None:
                self.ardop.freigabe.blockSignals(True)
                self.ardop.freigabe.setChecked(False)
                self.ardop.freigabe.blockSignals(False)
                return
            if not self.empfang.laeuft:             # ohne Empfangston steht die Uhr des Modems
                self.kopf.start.setChecked(True)
        self._ardop_tx = geraet
        if self._ardop is not None:
            self._ardop.setze_freigabe(an)

    def _ardop_schnittstelle(self) -> None:
        if self._ardop is None:
            return
        self._ardop.bruecke_schliessen()
        if self.ardop.schnittstelle.isChecked():
            port = self.ardop.port.value()
            try:
                self._ardop.bruecke_oeffnen(port)
            except OSError as exc:
                self.ardop.melden("fehler", {"text": f"Port {port} or {port + 1} cannot be used: {exc.strerror}"})

    def _ardop_senden(self, pcm, rahmen: str) -> None:
        """Aus einem Faden der Station; Fehler zeigt die Station an."""
        from hamtoolbox.modi.ardop import modem, station
        if self._ardop_tx is not None:
            self._burst_senden(*self._ardop_tx, pcm, modem.RATE, *station.belegt(rahmen))

    # --- JS8 ------------------------------------------------------------------------------------
    def _js8_einrichten(self, b) -> None:
        """Station (Protokoll, Sendefolge, Postfach) zum eigenen Rufzeichen anlegen; bleibt über Bandwechsel."""
        from hamtoolbox.dienste import pfade
        from hamtoolbox.modi.js8 import protokoll as js8p
        s = self.e.station
        ruf, grid = (s.rufzeichen or "").upper(), (s.locator or "")
        if self._js8 is None or self._js8[0].rufzeichen != ruf or self._js8[0].grid != grid:
            pf = js8p.Postfach(pfade.config_dir() / "js8_postfach.json")
            pr = js8p.Protokoll(ruf, grid, self.e.js8, pf)
            pr.eingabe_belegt = lambda: bool(self.js8.eingabe.toPlainText().strip())
            sf = js8p.Sendefolge(ruf, grid, self.e.js8)
            self._js8 = (pr, sf)
            self.js8.protokoll = pr
            self.js8.vorschau_fn = lambda text, gewaehlt: sf.vorschau(text, gewaehlt)
            self.js8.aktualisieren()
        sm = self.e.js8.submodus
        self.js8.kopf.setText(f"JS8 {sm} – USB, dial {b.dial_hz / 1e6:.3f} MHz, station {ruf or '(callsign missing)'}"
                              f" {grid[:4]}" + ("" if self.empfang.laeuft else " – start RX"))

    def _js8_beenden(self) -> None:
        if self._js8 is not None:
            self.js8.freigabe.setChecked(False)
            self._js8[1].abbrechen()
            self._js8 = None
            self.js8.protokoll = None

    def _js8_freigabe(self, an: bool) -> None:
        if not an:
            self._js8_tx = None
            return
        b = self.kopf.aktuelles_band
        ok = bool(b and ba.ist_js8(b.modus)) and self._sendefreigabe()
        geraet = self._sendegeraet() if ok else None
        if geraet is None:
            self.js8.freigabe.blockSignals(True)
            self.js8.freigabe.setChecked(False)
            self.js8.freigabe.blockSignals(False)
            return
        self._js8_tx = geraet

    def _js8_submodus(self) -> None:
        b = self.kopf.aktuelles_band
        if b and ba.ist_js8(b.modus):
            self._js8_einrichten(b)
            if self.empfang.laeuft:
                self._dekodierung_einrichten()

    def _einstellungen_merken_js8(self) -> None:
        try:
            konfiguration.speichere(self.e)
        except OSError:
            log.exception("Settings could not be saved")

    def _js8_slot(self, slot) -> None:
        """Periode vollständig (GUI-Faden): im Hintergrund dekodieren."""
        sm = ba.js8_submodus(slot.modus)
        dial = self.kopf.dial.value() * 1e6
        f_qso = int(self.bedienung.rx_hz.value())

        def lauf():
            from hamtoolbox.modi.ablauf import entzerren
            from hamtoolbox.modi.js8 import modem as js8modem
            try:
                erg = js8modem.dekodiere(entzerren(slot.daten, 0.0, 0.0), sm, 200, 3000, f_qso)
            except Exception:  # Faden: Fehler protokollieren statt still zu enden
                log.exception("JS8 decoding")
                return
            self._js8_dekodiert.emit((sm, erg, dial, slot.beginn))

        threading.Thread(target=lauf, daemon=True, name="js8-dekodieren").start()

    def _js8_ergebnis(self, daten) -> None:
        sm, liste, dial, beginn = daten
        if self._js8 is None:
            return
        pr, _ = self._js8
        zeilen = []
        for e in liste:
            ev = pr.empfangen(e.rahmen, e.typ, e.snr_db, e.freq_hz, e.dt, sm, dial, e.guete)
            if ev is not None:
                zeilen.append(alltxt.zeile(beginn, dial, "Rx", f"JS8{sm[0]}", e.snr_db, e.dt, e.freq_hz, ev.text))
        if zeilen:
            try:
                alltxt.anhaengen(zeilen)
            except OSError:
                log.exception("ALL.TXT not writable")
        self._js8_ereignisse(pr.verarbeiten())
        self._js8_spots(pr, dial, beginn)
        self.js8.aktualisieren()

    def _js8_spots(self, pr, dial: float, beginn: float) -> None:
        """Gehörte JS8-Stationen an PSK Reporter melden (wie JS8Call), nur mit eingeschaltetem PSK Reporter."""
        reporter = self._psk_reporter()
        if reporter is None:
            return
        import re
        for cd in pr.rufe.values():
            if cd.zeit < pr.jetzt() - 5 or "<" in cd.ruf:            # nur in diesem Durchgang gehört
                continue
            grid = cd.grid.strip().upper()[:6]
            grid = grid if re.fullmatch(r"[A-R]{2}\d{2}([A-X]{2})?", grid) else ""
            reporter.add(cd.ruf, int(cd.snr), dial + cd.offset, "JS8", beginn, grid)

    def _js8_ereignisse(self, ereignisse) -> None:
        from hamtoolbox.modi.js8 import protokoll as js8p
        for e in ereignisse:
            off = e.befehl.offset if e.befehl else None
            if e.art == "gerichtet":
                b = e.befehl
                if b is not None and b.an == "@APRSIS" and self.e.dienste.aprsis_js8 \
                        and self.empfang.art not in ("", "datei"):
                    from hamtoolbox.dienste import aprsis
                    self._aprsis_melden(aprsis.js8_zeile(b.von, b.befehl, b.text, self.e.station.rufzeichen))
                if e.an_mich:
                    self.js8.verlauf_zeile(e.text, hervor=True, offset=off)
            elif e.art == "antwort":
                if self._js8_tx is None:
                    self.js8.zustand.setText(f"Reply not sent (TX not enabled): {e.text}")
                    continue
                if not e.sofort:
                    self.js8.vorschlagen(e.text)
                    continue
                if self.e.js8.antwort_bestaetigen and QMessageBox.question(
                        self, "JS8 – automatic reply", f"Reply automatically?\n\n{e.text}") \
                        != QMessageBox.StandardButton.Yes:
                    continue
                self._js8[1].einreihen(js8p.Aussendung(e.text, offset=e.offset, prioritaet=e.prioritaet,
                                                       nach_senden=e.nach_senden))
            elif e.art == "postfach":
                self.js8.verlauf_zeile(e.text, hervor=True, offset=off)
                self.js8.postfach_zaehlen()
                self.statusBar().showMessage(f"JS8: {e.text}")
            elif e.art in ("hinweis", "quittung"):
                self.js8.verlauf_zeile(e.text, offset=off)

    def _js8_text_senden(self, text: str, gewaehlt: str) -> None:
        from hamtoolbox.modi.js8 import protokoll as js8p
        if self._js8 is None:
            self.js8.zustand.setText("Choose a band with mode JS8")
            return
        if self._js8_tx is None:
            self.js8.zustand.setText("“Enable TX” first – message not sent")
            self.js8.eingabe.setPlainText(text)
            return
        self._js8[1].einreihen(js8p.Aussendung(text, gewaehlt=gewaehlt, prioritaet=js8p.HOCH))
        self.js8.zustand.setText(f"Queued: {text}")

    def _js8_heartbeat(self, von_hand: bool = False) -> None:
        from hamtoolbox.modi.js8 import protokoll as js8p
        if self._js8 is None or self._js8_tx is None:
            if von_hand:
                self.js8.zustand.setText("“Enable TX” first")
            return
        pr, sf = self._js8
        tx = int(self.bedienung.tx_hz.value())
        f = tx if tx <= 1000 else js8p.hb_frequenz(pr)
        sf.einreihen(js8p.Aussendung(f"{pr.rufzeichen}: HEARTBEAT {pr.grid[:4]}".strip(), offset=f,
                                     prioritaet=js8p.NIEDRIG + 1))
        self._js8_hb_zuletzt = time.time()
        self.js8.zustand.setText(f"Heartbeat queued ({f} Hz)")

    def _js8_cq(self) -> None:
        from hamtoolbox.modi.js8 import protokoll as js8p
        if self._js8 is None or self._js8_tx is None:
            self.js8.zustand.setText("“Enable TX” first")
            return
        self.js8.abwaehlen()
        self._js8[1].einreihen(js8p.Aussendung(f"CQ CQ CQ {self._js8[0].grid[:4]}".strip(), prioritaet=js8p.HOCH))

    def _js8_loggen(self, ruf: str) -> None:
        """QSO mit der gewählten Station: Rapport aus der Anrufliste, Locator falls bekannt."""
        c = self._js8[0].rufe.get(ruf) if self._js8 else None
        q = QsoDaten(dx=ruf, dx_locator=c.grid if c else "", beginn=c.zeit if c else time.time(),
                     rst_gesendet=f"{c.snr:+03d}" if c and c.snr > -60 else "",
                     freq_hz=self.kopf.dial.value() * 1e6 + (c.offset if c else self.bedienung.tx_hz.value()))
        d = LogDialog(q, "JS8", self.e.station.rufzeichen, self.e.station.locator, self, self._log_vorgaben("JS8", q))
        if d.exec():
            self._qso_eintragen(d.qso())

    def _js8_abbrechen(self) -> None:
        if self._js8 is not None:
            self._js8[1].abbrechen()
        if self.aussendung and self.aussendung.laeuft and ba.ist_js8(self.aussendung.auftrag.modus):
            self.aussendung.abbrechen()
        self.js8.zustand.setText("Aborted")

    def _js8_takt(self) -> None:
        """200-ms-Takt: Puffer schließen, automatischer Heartbeat, nächsten Rahmen rechtzeitig vor der Periode
        aussenden (JS8 sendet in jeder Periode, ohne gerade/ungerade)."""
        if self._js8 is None:
            return
        pr, sf = self._js8
        jetzt = time.time()
        sendet = bool(self.aussendung and self.aussendung.laeuft)
        pr.sendet = sendet
        if jetzt - getattr(self, "_js8_verarbeitet", 0.0) >= 1.0:
            self._js8_verarbeitet = jetzt
            self._js8_ereignisse(pr.verarbeiten())
        e = self.e.js8
        if e.hb_betrieb and e.hb_intervall_min and self._js8_tx is not None and \
                jetzt - self._js8_hb_zuletzt >= e.hb_intervall_min * 60 and sf.leer():
            self._js8_heartbeat()
        if self._js8_tx is None or sf.leer() or sendet:
            return
        modus = f"JS8-{e.submodus}"
        periode, start = ba.periode(modus), ba.startversatz(modus)
        slot = (int(jetzt // periode) + 1) * periode
        if slot + start - jetzt < sendemodul.VORLAUF_S + 0.2:
            slot += periode
        if slot + start - jetzt > sendemodul.VORLAUF_S + 0.8:
            return                       # noch zu früh
        x = sf.naechster()
        if x is None:
            return
        rahmen, klartext, auftrag_js8 = x
        audio = float(auftrag_js8.offset if auftrag_js8 and auftrag_js8.offset else self.bedienung.tx_hz.value())
        geraet, art = self._js8_tx
        auftrag = sendemodul.Auftrag(f"{rahmen.text}:{rahmen.art}", modus, self._tx_dial_hz(), audio, slot)
        einst = self.e.geraet(self._tx_kennung)
        verzug = float((einst.verstaerkung if einst else {}).get("tx_verzug_ms", 0)) / 1000.0
        try:
            self.aussendung = sendemodul.Aussendung(geraet, art, auftrag, verzug,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "js8")))
        except (SendeSperre, ValueError) as exc:
            sf.abbrechen()
            self.js8.zustand.setText(f"TX blocked: {exc}")
            return
        self.aussendung.starte()
        letzter = bool(rahmen.art & 2)
        from hamtoolbox.modi.js8.protokoll import EOT
        self.js8.verlauf_zeile(klartext + (f" {EOT}" if letzter else ""), eigene=True, offset=int(audio))
        self.js8.zustand.setText(f"Transmitting {time.strftime('%H:%M:%S', time.gmtime(slot))} ({int(audio)} Hz): "
                                 f"{klartext}")
        if letzter:
            pr.letzte_aussendung = sf.text_gesendet
            if auftrag_js8 and auftrag_js8.nach_senden:
                auftrag_js8.nach_senden()

    def _m17_ptt(self, an: bool) -> None:
        if not an:
            self._m17_stoppen()
            return
        try:
            self._m17_starten()
        except Exception as exc:  # Gerät, Freigabe, Rufzeichen oder Datei verständlich melden
            log.exception("M17: transmitting could not be started")
            QMessageBox.warning(self, "M17", str(exc))
            self.m17a.ptt_loesen()
            self._m17_stoppen(sofort=True)

    def _m17_starten(self) -> None:
        from hamtoolbox.modi import m17 as m17modul
        from hamtoolbox.modi.datv.empfaenger import ffmpeg_pfad
        self.m17a.ptt_loesen()                         # erst nach erfolgreichem Start wieder eindrücken
        b = self.kopf.aktuelles_band
        if not b or not ba.ist_m17(b.modus):
            self.m17a.zustand.setText("Choose a band with mode M17")
            return
        if not m17modul.verfuegbar():
            raise OSError("libm17c or libcodec2 missing")
        if not self.e.station.rufzeichen:
            raise ValueError("No transmission without a callsign (Settings → Station)")
        if not self._sendefreigabe():
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        dial = self._tx_dial_hz()
        von, bis = dial - m17modul.BANDBREITE_HZ / 2, dial + m17modul.BANDBREITE_HZ / 2
        labor = sicherheit.FREIGABE.labor
        if not labor:
            sicherheit.betrieb(von, bis, m17modul.BANDBREITE_HZ, "fmdv")
        art = geraet[1]
        rate = sendemodul.RATE_SENDEN.get(art, 2_000_000.0)
        durchlass = sendemodul.DURCHLASS_HZ.get(art, 1_750_000.0)
        mitte = sicherheit.sendemitte(von, bis, dial - sendemodul.ABLAGE_HZ.get(art, -100_000.0), durchlass,
                                      kabeltest=labor, bandfilter=self._tx_bandfilter())
        sicherheit.pruefe(mitte, von, bis, durchlass, kabeltest=labor,
                          bandfilter=self._tx_bandfilter())
        datei = None
        if self.m17a.quelle.currentIndex() == 1:
            if not self.m17a.datei:
                raise ValueError("No audio file chosen")
            from hamtoolbox.modi import freedv as freedvmodul2
            datei = freedvmodul2.sprache_aus_datei(self.m17a.datei, ffmpeg_pfad() or "ffmpeg")
        ziel = self.m17a.ziel.text().strip().upper() or "@ALL"
        quelle = m17modul.M17Quelle(self.e.station.rufzeichen, ziel, rate, dial - mitte, datei_sprache=datei)
        mikro = self._mikrofon_starten(quelle) if datei is None else None
        geraet[0].starte_senden(mitte, rate, quelle, belegt_hz=(von, bis), kabeltest=labor)
        zeit = QTimer(self)
        zeit.setSingleShot(True)
        zeit.timeout.connect(lambda: (self.m17a.zustand.setText("Stopped automatically after 10 minutes"),
                                      self._m17_stoppen()))
        zeit.start(10 * 60 * 1000)
        self._m17_tx = (geraet[0], quelle, mikro, zeit)
        self.m17a.senden.blockSignals(True)
        self.m17a.senden.setChecked(True)
        self.m17a.senden.blockSignals(False)
        self.m17a.zustand.setText(f"Transmitting M17 {self.e.station.rufzeichen} → {ziel} on {dial / 1e6:.4f} MHz "
                                  f"({'file' if datei is not None else 'microphone'}) …")
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.bedienung.sendezustand.setText("M17 transmitting")

    def _m17_stoppen(self, sofort: bool = False) -> None:
        """Sprechtaste los: Ende-Rahmen und EOT senden, dann das Gerät stoppen."""
        if not self._m17_tx:
            self.m17a.ptt_loesen()
            return
        geraet, quelle, mikro, zeit = self._m17_tx
        self._m17_tx = None
        zeit.stop()
        if mikro:
            mikro[1].stop()
            mikro[0].stop()
        quelle.ende_anfordern()

        def aus() -> None:
            try:
                geraet.stoppe_senden()
            except Exception:
                log.exception("M17: stopping failed")
            quelle.beenden()
            self.m17a.zustand.setText("Receiving")
            self.bedienung.sendezustand.setStyleSheet("")
            self.bedienung.sendezustand.setText("M17 stopped")
        if sofort:
            aus()
        else:
            QTimer.singleShot(500, aus)                   # Ende-Rahmen, EOT und Gerätepuffer hinaus lassen
        self.m17a.ptt_loesen()

    def _freedv_ton_stoppen(self) -> None:
        if getattr(self, "_freedv_ton", None) is not None:
            self._freedv_ton.stoppen()
            self._freedv_ton = None

    def _freedv_ptt(self, an: bool) -> None:
        if not an:
            self._freedv_stoppen()
            return
        try:
            self._freedv_starten()
        except Exception as exc:  # Gerät, Freigabe, Bibliothek oder Datei verständlich melden
            log.exception("FreeDV: transmitting could not be started")
            QMessageBox.warning(self, "FreeDV", str(exc))
            self.freedv.ptt_loesen()
            self._freedv_stoppen()

    def _freedv_starten(self) -> None:
        from hamtoolbox.modi.datv.empfaenger import ffmpeg_pfad
        self.freedv.ptt_loesen()                       # erst nach erfolgreichem Start wieder eindrücken
        b = self.kopf.aktuelles_band
        if self._freedv_tx or self._datv or self._atv or (self.aussendung and self.aussendung.laeuft):
            self.freedv.zustand.setText("Already transmitting – stop first")
            return
        if not b or not freedvmodul.ist_freedv(b.modus):
            self.freedv.zustand.setText("Choose a band with mode FREEDV")
            return
        if not freedvmodul.verfuegbar():
            raise OSError("libcodec2 missing (brew install codec2)")
        if not self._sendefreigabe():
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        modus = self.freedv.modus_name()
        dial = self._tx_dial_hz()
        u, o = freedvmodul.BELEGT[modus]
        von, bis = dial + u - 50, dial + o + 50
        labor = sicherheit.FREIGABE.labor
        if not labor:
            sicherheit.betrieb(von, bis, o - u, "sprache")
        art = geraet[1]
        rate = sendemodul.RATE_SENDEN.get(art, 2_000_000.0)
        durchlass = sendemodul.DURCHLASS_HZ.get(art, 1_750_000.0)
        # Gerätemitte wie bei den übrigen Aussendungen neben dem Signal (HackRF: 100 kHz darüber)
        mitte = sicherheit.sendemitte(von, bis, dial + 1_500.0 - sendemodul.ABLAGE_HZ.get(art, -100_000.0),
                                      durchlass, kabeltest=labor, bandfilter=self._tx_bandfilter())
        sicherheit.pruefe(mitte, von, bis, durchlass, kabeltest=labor,
                          bandfilter=self._tx_bandfilter())
        datei = None
        if self.freedv.quelle.currentIndex() == 1:
            if not self.freedv.datei:
                raise ValueError("No audio file chosen")
            datei = freedvmodul.sprache_aus_datei(self.freedv.datei, ffmpeg_pfad() or "ffmpeg")
        s = self.e.station
        text = self.freedv.text_tx.text().strip() or f"{s.rufzeichen} {s.locator[:6]}".strip()
        quelle = freedvmodul.FreedvQuelle(modus, rate, dial - mitte, text, self.freedv.testrahmen.isChecked(),
                                          datei_sprache=datei)
        mikro = None
        if datei is None and not self.freedv.testrahmen.isChecked():
            mikro = self._mikrofon_starten(quelle)
        if hasattr(geraet[0], "dial_vorschlagen"):
            geraet[0].dial_vorschlagen(dial)
        geraet[0].starte_senden(mitte, rate, quelle, belegt_hz=(von, bis), kabeltest=labor)
        zeit = QTimer(self)
        zeit.setSingleShot(True)
        zeit.timeout.connect(lambda: (self.freedv.zustand.setText("Stopped automatically after 10 minutes"),
                                      self._freedv_stoppen()))
        zeit.start(10 * 60 * 1000)
        self._freedv_tx = (geraet[0], quelle, mikro, zeit)
        self.freedv.senden.blockSignals(True)
        self.freedv.senden.setChecked(True)
        self.freedv.senden.blockSignals(False)
        herkunft = "test frames" if self.freedv.testrahmen.isChecked() else ("file" if datei is not None else "microphone")
        self.freedv.zustand.setText(f"Transmitting FreeDV {self.freedv.modus.currentText()} on {dial / 1e6:.4f} MHz USB "
                                    f"({herkunft}) …")
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.bedienung.sendezustand.setText("FreeDV transmitting")

    def _mikrofon_starten(self, quelle):
        """Mikrofon mit 8 kHz mono; die Abholung im 50-ms-Takt speist die Sendequelle."""
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        fmt = QAudioFormat()
        fmt.setSampleRate(freedvmodul.MODEM_RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        geraet = QMediaDevices.defaultAudioInput()
        if geraet.isNull():
            raise OSError("No microphone found")
        src = QAudioSource(geraet, fmt)
        io = src.start()
        takt = QTimer(self)

        def abholen() -> None:
            daten = bytes(io.readAll().data()) if io else b""
            if daten:
                quelle.sprache_zufuehren(np.frombuffer(daten[:len(daten) // 2 * 2], "<i2"))
        takt.timeout.connect(abholen)
        takt.start(50)
        return (src, takt)

    def _freedv_stoppen(self) -> None:
        if not self._freedv_tx:
            self.freedv.ptt_loesen()
            return
        geraet, quelle, mikro, zeit = self._freedv_tx
        self._freedv_tx = None
        zeit.stop()
        if mikro:
            mikro[1].stop()
            mikro[0].stop()
        try:
            geraet.stoppe_senden()                     # erst das Gerät, dann die Quelle (sie gibt Speicher frei)
        except Exception:
            log.exception("FreeDV: stopping failed")
        quelle.beenden()
        self.freedv.ptt_loesen()
        self.freedv.zustand.setText("Receiving")
        self.bedienung.sendezustand.setStyleSheet("")
        self.bedienung.sendezustand.setText("FreeDV stopped")

    # --- Packet -------------------------------------------------------------------------------
    # --- CW lesen ------------------------------------------------------------------------------
    def _cw_lesen_einrichten(self) -> None:
        """Bei Betriebsart CW: Morse an der RX-Frequenz (oder automatisch am stärksten Ton) lesen."""
        from hamtoolbox.modi import cw as cwmodul
        from hamtoolbox.modi.cw_lesen import CwLeser
        b = self.kopf.aktuelles_band
        if not (b and cwmodul.ist_cw(b.modus)):
            self._cw_leser = None
            return
        ton = None if self.cwa.ton_auto.isChecked() else float(self.bedienung.rx_hz.value())
        self._cw_leser = CwLeser(ton)

    def _cw_lesen_ton(self, hz: int) -> None:
        if self._cw_leser is not None and not self.cwa.ton_auto.isChecked():
            self._cw_leser.setze_ton(float(hz))

    # --- Hörbetrieb (nur Empfang) ----------------------------------------------------------------
    def _hoer_einrichten(self, b) -> None:
        """Demodulator für USB/LSB/AM (aus dem 12-kS/s-Kanal) bzw. FM (Breitkanal 48 kS/s) und Tonausgabe."""
        from hamtoolbox.dsp import hoeren
        art = b.modus.upper()
        if self.hoera.art.currentText() != art:
            self.hoera.setze_art(art)
        geraet = self.empfang.geraet
        cat = hasattr(geraet, "setze_empfangsmodus")
        if cat:
            # CAT-Transceiver demoduliert selbst (USB/LSB/AM/FM mit Filterbreite); sein Audio kommt wie ein USB-Signal
            # an und wird nur noch auf die Audiobandbreite begrenzt (Rauschsperre, AGC, Lautstärke wie sonst)
            geraet.setze_empfangsmodus(art, self.hoera.breite_hz)
            audio = {"AM": self.hoera.breite_hz / 2, "FM": 3_000.0}.get(art, self.hoera.breite_hz)
            self._hoer = hoeren.Demodulator("USB", min(max(audio, 1_000.0), 4_500.0))
        else:
            self._hoer = hoeren.Demodulator(art, self.hoera.breite_hz)
        self._hoer.agc = self.hoera.agc.isChecked()
        self._hoer.zufuehren = self._hoer_fm_puffer
        self._hoer_fm = []
        if art == "FM" and not cat:
            from hamtoolbox.dsp.kanal import Kanal
            self._breit_empf = self._hoer
            self._breit = Kanal(self.empfang.kanal.dial_hz, 48_000, 12_000)
            self.empfang.beobachter.append(self._breit.verarbeite)
        if self._freedv_ton is None:
            from hamtoolbox.ui.tonausgabe import TonAusgabe
            try:
                self._freedv_ton = TonAusgabe()
            except Exception as exc:  # kein Audioausgang: Pegel trotzdem
                log.warning("Listen: audio output not possible: %s", exc)
        self._kopfzeile()

    def _hoer_fm_puffer(self, y) -> None:
        self._hoer_fm.append(y)

    def _hoer_ton(self, z) -> None:
        d = self._hoer
        if d is None:
            return
        if z is None:
            if not self._hoer_fm:
                return
            z = np.concatenate(self._hoer_fm)
            self._hoer_fm = []
        a = d(z, self.hoera.sperre_db)
        self.hoera.zeige_pegel(d.pegel_db)
        if self._freedv_ton is not None and len(a):
            self._freedv_ton.schreiben(a, self.hoera.lautstaerke.value() / 100)

    def _hoer_filter(self, _art: str, breite: int) -> None:
        b = self.kopf.aktuelles_band
        if not (b and ba.ist_hoeren(b.modus)):
            return
        self.kopf.dial_grenzen(b, breite)                # breiteres Filter: Dial weiter vom Bandrand weg
        self._kopfzeile()
        if self.empfang.laeuft:
            self._dekodierung_einrichten()

    def _breit_loesen(self) -> None:
        """Breitkanal (Packet 9600 Bd) vom Empfang abnehmen."""
        breit = getattr(self, "_breit", None)
        if breit is not None and breit.verarbeite in self.empfang.beobachter:
            self.empfang.beobachter.remove(breit.verarbeite)
        self._breit = self._breit_empf = None
        self._hoer = None

    def _packet_empfangen(self, r) -> None:
        a = self.packet.rahmen(r)
        quelle = str(r.quelle)
        if a.art == "Position" and a.lat is not None:
            from hamtoolbox.modi.packet import aprs
            self.karte.melde_station(quelle, aprs.locator_aus(a.lat, a.lon), time.time())
        if self._letzte_packet and r.kodieren() in self._letzte_packet:
            self.packet.zustand.setText("Check ✓ own transmission received")
        elif self.e.dienste.aprsis_igate and self.empfang.art not in ("", "datei"):
            from hamtoolbox.dienste import aprsis
            self._aprsis_melden(aprsis.igate_zeile(r.text(), self.e.station.rufzeichen))
        try:
            alltxt.anhaengen([alltxt.zeile(time.time(), self.kopf.dial.value() * 1e6, "Rx",
                                           (self.kopf.aktuelles_band.modus if self.kopf.aktuelles_band else "PACKET"),
                                           0, 0.0, 0.0,
                                           r.text())])
        except OSError:
            log.exception("ALL.TXT not writable")

    def _packet_senden(self, rahmen) -> None:
        """AX.25-Rahmen senden (FM, Kanalmitte = Dial). Läuft gerade eine Aussendung, warten sie und gehen danach
        gemeinsam hinaus (Quittungen und Daten der Verbindung gehen sonst verloren)."""
        self.packet.eigen, self.packet.locator = self.e.station.rufzeichen, self.e.station.locator
        if self.aussendung and self.aussendung.laeuft:
            self._packet_warten = getattr(self, "_packet_warten", []) + list(rahmen)
            self.packet.zustand.setText(f"Still transmitting – {len(self._packet_warten)} frames waiting")
            return
        b = self.kopf.aktuelles_band
        if not b or not packetmodul.ist_packet(b.modus):
            self.packet.zustand.setText("Choose a band with mode PACKET")
            return
        if not self._sendefreigabe():
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        auftrag = sendemodul.Auftrag(packetmodul.vorbereiten(rahmen, b.modus), b.modus, self._tx_dial_hz(), 0.0,
                                     time.time() + sendemodul.VORLAUF_S + 0.2)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "packet")))
        except (SendeSperre, ValueError) as exc:
            QMessageBox.warning(self, "Packet", str(exc))
            return
        self.aussendung.starte()
        self._letzte_packet = {r.kodieren() for r in rahmen}
        for r in rahmen:
            self.packet.rahmen(r, eigene=True)
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.packet.zustand.setText(f"Transmitting ({packetmodul.dauer_s(rahmen, b.modus):.1f} s) …")

    def _kgstv_senden(self, rahmen) -> None:
        """KG-STV sofort senden (ohne Zeitraster)."""
        if self.aussendung and self.aussendung.laeuft:
            self.kgstv.zustand.setText("Still transmitting – please wait or stop")
            return
        b = self.kopf.aktuelles_band
        if not b or not kgstvmodul.ist_kgstv(b.modus):
            self.kgstv.zustand.setText("Choose a band with mode KG-STV")
            return
        if not self._sendefreigabe():
            return
        geraet = self._sendegeraet()
        if geraet is None:
            return
        text = kgstvmodul.vorbereiten(rahmen)
        auftrag = sendemodul.Auftrag(text, kgstvmodul.MODUS, self._tx_dial_hz(), 0.0,
                                     time.time() + sendemodul.VORLAUF_S + 0.2)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "kgstv")))
        except (SendeSperre, ValueError) as exc:
            QMessageBox.warning(self, "KG-STV", str(exc))
            return
        self.aussendung.starte()
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.kgstv.zustand.setText(f"Transmitting ({kgstvmodul.dauer_s(rahmen):.0f} s) …")

    def _tune(self, an: bool) -> None:
        """Tune: Dauerträger 500 Hz unter der Dial-Frequenz, höchstens 20 s (wie Minimal-FTx)."""
        if not an:
            if self.aussendung and self.aussendung.laeuft and self.aussendung.auftrag.modus == "TUNE":
                self.aussendung.abbrechen()
            return
        def zurueck(text: str) -> None:
            self.bedienung.tune.blockSignals(True)
            self.bedienung.tune.setChecked(False)
            self.bedienung.tune.blockSignals(False)
            if text:
                self.bedienung.sendezustand.setText(text)
        if self.aussendung and self.aussendung.laeuft:
            zurueck("Tune only after the current transmission")
            return
        b = self.kopf.aktuelles_band
        if b is None or not self._sendefreigabe():
            zurueck("")
            return
        geraet = self._sendegeraet()
        if geraet is None:
            zurueck("")
            return
        self.bedienung.enable_tx.setChecked(False)      # kein Senden im Raster während Tune
        dial = self._tx_dial_hz()
        auftrag = sendemodul.Auftrag("TUNE", "TUNE", dial, -cw.TUNE_UNTER_HZ, time.time() + sendemodul.VORLAUF_S + 0.2)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "tune")))
        except (SendeSperre, ValueError) as exc:
            zurueck("")
            QMessageBox.warning(self, "Tune", str(exc))
            return
        self.aussendung.starte()
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.bedienung.sendezustand.setText(f"Tune: carrier on {(dial - cw.TUNE_UNTER_HZ) / 1e6:.6f} MHz (max. "
                                            f"{cw.TUNE_S:.0f} s)")

    def bake(self) -> None:
        """CW-Bake starten: Kennung + Träger, wiederholt bis Halt Tx oder Zahl der Durchgänge."""
        d = BakeDialog(self.e.station.rufzeichen, self.e.station.locator, self.bedienung.tx_hz.value(), self)
        if not d.exec():
            return
        self._bake_starten(d.text.text().strip().upper(), d.modus, d.anzahl.value(), float(d.audio.value()))

    def _bake_starten(self, text: str, modus: str, anzahl: int, audio: float | None = None) -> None:
        if not self._sendefreigabe():
            return
        self._bake = dict(text=text, modus=modus, audio=float(self.bedienung.tx_hz.value()) if audio is None else audio,
                          rest=anzahl or -1)
        self.bedienung.pegel_max_zuruecksetzen()
        self._bake_senden()

    def _bake_senden(self) -> None:
        if not self._bake:
            return
        if self.aussendung and self.aussendung.laeuft:
            QTimer.singleShot(500, self._bake_senden)
            return
        geraet = self._sendegeraet()
        b = self.kopf.aktuelles_band
        if geraet is None or b is None:
            self._bake = None
            return
        dial = self._tx_dial_hz()
        k = self._bake
        auftrag = sendemodul.Auftrag(k["text"], k["modus"], dial, k["audio"], time.time() + sendemodul.VORLAUF_S + 0.2)
        try:
            self.aussendung = sendemodul.Aussendung(geraet[0], geraet[1], auftrag, 0.0,
                                                    beim_ende=lambda a: self._tx_ende.emit((a, "bake")))
        except (SendeSperre, ValueError) as exc:
            self._bake = None
            QMessageBox.warning(self, "CW beacon", str(exc))
            return
        self.aussendung.starte()
        self.bedienung.sendezustand.setStyleSheet("color:#b00020")
        self.bedienung.sendezustand.setText(f"Beacon: {k['text']} ({k['modus']})"
                                            + ("" if k["rest"] < 0 else f", {k['rest']} left"))
        self.cwa.zeige_zustand(self.bedienung.sendezustand.text())

    def testgenerator(self) -> None:
        b = self.kopf.aktuelles_band
        d = TestgeneratorDialog(self.e.station.rufzeichen, self.e.station.locator, self.bedienung.tx_hz.value(),
                                b.modus if b else "FT8", self)
        if not d.exec() or not self._sendefreigabe():
            return
        for _ in range(d.anzahl.value()):
            self._testauftraege.append(dict(
                text=d.text.text().strip().upper(), modus=d.modus.currentText(), audio=float(d.audio.value()),
                versatz=float(d.versatz.value()), drift=d.drift.value(),
                snr=float(d.snr.value()) if d.snr_an.isChecked() else None,
                gerade=d.gerade.currentIndex() == 0, jeder_slot=d.gerade.currentIndex() == 2))
        self.statusBar().showMessage(f"Test generator: {d.anzahl.value()} transmission(s) scheduled")

    def _ntp_pruefen(self) -> None:
        server = self.e.dienste.ntp_server
        threading.Thread(target=lambda: self._zeit_geprueft.emit(zeit.pruefe(server)), daemon=True).start()

    # --- Ende ----------------------------------------------------------------------------------
    def closeEvent(self, ereignis) -> None:  # noqa: N802 (Qt-API)
        from PySide6.QtGui import QGuiApplication
        if self.isVisible() and QGuiApplication.platformName() != "offscreen" and not self._beenden_ohne_frage:
            sendet = bool(self.aussendung and self.aussendung.laeuft)
            antwort = QMessageBox.question(
                self, "Quit HAM Operator Toolbox",
                "Really quit HAM Operator Toolbox?" + ("\n\nA transmission is running and will be aborted." if sendet
                                                 else ""),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if antwort != QMessageBox.StandardButton.Yes:
                ereignis.ignore()
                return
        self.halt_tx()
        self._ardop_beenden()
        if getattr(self, "_cluster", None) is not None:
            self._cluster.stoppen()
            self._cluster = None
        if getattr(self, "_rotor_fenster", None) is not None:
            self.rotor_dienst.trennen()
            self._rotor_fenster.close()
        if getattr(self, "_ab_fenster", None) is not None:
            self._ab_fenster.close()
        if getattr(self, "_aprsis", None) is not None:
            self._aprsis.stoppen()
            self._aprsis = None
        self._datv_empfang_stoppen()
        self._atv_empfang_stoppen()
        self._freedv_ton_stoppen()
        if self.jtty_empf:
            self.jtty_empf.beenden()
            self.jtty_empf = None
        if self.tx_geraet:
            try:
                self.tx_geraet.schliessen()
            except Exception:
                log.exception("Transmitter could not be closed")
        self.empfang.stoppe()
        s = self.e.sitzung
        s.rx_audio_hz = float(self.bedienung.rx_hz.value())
        s.tx_audio_hz = float(self.bedienung.tx_hz.value())
        s.hold_tx = self.bedienung.hold.isChecked()
        s.tx_gerade = self.bedienung.gerade.isChecked()
        s.auto_seq = self.bedienung.auto_seq.isChecked()
        zustand.merken(self._merkbare(), s.bedienelemente)
        s.reiter = self.reiter.currentIndex()
        self._aufteilung_merken(self._ap_name)
        s.fenster_geometrie = bytes(self.saveGeometry().toBase64()).decode()
        if self._sitzung_speichern:
            try:
                konfiguration.speichere(self.e)
            except OSError:
                log.exception("Settings could not be saved")
        super().closeEvent(ereignis)
