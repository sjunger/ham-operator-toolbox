# Änderungsprotokoll

Alle nennenswerten Änderungen an diesem Projekt werden hier dokumentiert.
Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

### Hinzugefügt
- Gegenprobe DVB-T mit GNU Radio gr-dtv (`dvbt_gegenprobe_gnuradio.py`): Live-Aufnahmen QPSK und 16QAM
  fehlerfrei dekodiert (0 Pakete mit Fehlermarke), Bild und Dienst ✓.
- Gegenprobe mit SDRangel (DATV-Demodulator): DVB-S und DVB-S2 (QPSK 1/2 kurz, 8PSK 2/3 normal) werden
  von einer fremden Umsetzung dekodiert – MODCOD erkannt, Video/Ton/Dienst im Transportstrom. DVB-S2 ist
  damit nicht mehr nur gegen den eigenen Prüfempfänger getestet. `datv_live.py --nur-senden`.
- Prüfempfänger für DVB-S2 (Kopfsuche, Pilot-Frequenzschätzung, LDPC Min-Sum) und DVB-T (Präfix-Sync,
  Kanalschätzung); `datv_live.py` mit `--norm dvbs|dvbs2|dvbt` und IQ-Mitschnitt. Live: DVB-S2 QPSK 1/2 kurz
  119/119 Rahmen, 8PSK 2/3 normal 45/45, DVB-T QPSK und 16QAM fehlerfrei; ffprobe erkennt Bild, Ton, Dienst.
- DVB-T (EN 300 744, 2k, nicht hierarchisch): QPSK/16QAM/64QAM, Coderaten 1/2 … 7/8, Schutzintervalle
  1/4 … 1/32, Bit- und Symbolverschachtelung, Streu-/Dauer-/TPS-Piloten mit BCH-geschützten TPS;
  2-MHz-Kanal im DATV-Reiter (doppelt umgetastet, Signal mittig). Rückweg für Tests, Rundlauf fehlerfrei.
- HackRF: Sendefilter nach belegtem Bereich (kleinste Stufe ≥ Signal samt Ablage, mindestens 1,75 MHz).
- DVB-S2 (EN 302 307-1, experimentell): CCM mit einem Transportstrom, QPSK (1/4 … 9/10) und 8PSK (3/5 … 9/10),
  Kurz- und Normalrahmen, Piloten wählbar; BB-Rahmen mit CRC-8, BB-Verwürfelung, BCH (t = 12/10/8), LDPC
  über die Tabellen der Norm (aus GNU Radio gr-dtv, GPL-3.0), 8PSK-Bitverschachtelung, PL-Rahmen mit
  π/2-BPSK-Kopf, Piloten und Gold-Verwürfelung; ≈ 8-fache Echtzeit. Paritätsprüfungen für alle Raten;
  Gegenprobe mit einem unabhängigen Empfänger steht noch aus. Im DATV-Reiter wählbar.
- DATV: Reiter „DATV“ (Signalmitte, Symbolrate 125 kS/s … 2 MS/s, Coderate, Testbild oder Videodatei),
  ffmpeg → H.264/MP2 als MPEG-TS mit fester Rate, Rufzeichen eingeblendet und als Dienstname; Empfänger
  für Aufnahmen (Träger aus z⁴, Takt, PLL, Phasenmehrdeutigkeit, Sync-Suche) – Kette offline geprüft,
  ffprobe erkennt H.264 640×480, MP2 und den Dienst „DO6SJR JO31JF“. `werkzeuge/messung/datv_live.py`.
- JT65/JT4: nur echte Dekodierungen übernehmen (ft ≥ 1, Tiefensuche ab Güte 3), überlappende schwächere
  verwerfen – behebt die im Live-Test wandernde Frequenz (994 → 312 Hz) und Fehltreffer.
- Bauen: native Bibliotheken werden neu angelegt statt überschrieben (macOS beendet sonst laufende
  Prozesse mit SIGKILL wegen ungültiger Signatur).
- DATV (Phase 8, Beginn): DVB-S-Kanalkodierung und Modulation nach EN 300 421 (`modi/datv/dvbs`):
  Energieverwischung, RS(204,188) (gegen `reedsolo` geprüft), Forney-Verschachtelung I = 12/M = 17,
  Faltungscode K = 7 mit Punktierung 1/2 … 7/8, QPSK, RRC α = 0,35; vektorisiert, ≈ 6-fache Echtzeit
  bei 333 kS/s. Rückweg (Viterbi, RS-Prüfung) für Tests; Rundlauf aller Coderaten fehlerfrei.
- QO-100 (Phase 7): Bakennachführung (`dsp/bake`) misst die mittlere Bake (BPSK 400 Bit/s, 10489,750 MHz)
  über Quadrieren auf < 1 Hz, Suchbereich ±25 kHz, rastet nach zwei übereinstimmenden Messungen ein;
  Schalter „Bake“ im Wasserfall führt die Korrektur weich nach (ohne Neuabstimmen). Bandtabelle
  Version 6: QO-100-Einträge mit LNB (9750 MHz), Uplink-Versatz 8089,5 MHz (Senden auf 2400,xxx MHz
  über das zweite Gerät) und Bake; FT8, FT4, Q65-60C, CW, SSTV.
- Bandtabelle: Felder `sende_versatz_mhz` (Duplex/Satellit) und `bake_mhz`.
- `werkzeuge/messung/qo100_live.py`: QO-100 auf 13 cm nachgebildet (Bake + FT8 mit künstlicher LNB-Ablage).
- SSTV (Phase 6): Reiter „SSTV“ mit Live-Bildaufbau, Galerie (PNG im Aufnahmeordner) und Senden eines
  Bildes (Rufzeichen und Text werden eingeblendet). Decoder und Moduszeiten aus KV4P Desk (VIS-Erkennung,
  Schrägkorrektur; Robot36/72, Martin M1/M2, Scottie S1/S2/DX, PD50–PD290), Encoder PySSTV (MIT).
  Gesendet wird als Phasenverlauf (SSTV ist ein FM-Ton, in SSB konstante Hüllkurve). Bandtabelle
  Version 4 mit SSTV von 80 m bis 3 cm und QO-100.
- SSTV: automatische Frequenzkorrektur – Ablage (SSB-Verstimmung, Drift) bis ±250 Hz am VIS-Vorspann
  gemessen und für das Bild abgezogen (live gefunden: +84 Hz).
- Live-Tests `sstv_live.py`, `cw_live.py` (Bake-Tastung per Korrelation, Tune-Frequenz); `jtty_live.py` und
  `slot_live.py` mit Kabeltest und Durchlauf der ganzen Bandtabelle.
- CW auf 13 cm bei 2320,100 MHz (Bandtabelle Version 5).
- Kabeltest auf 60 m: Sendemitte mit 4 bzw. 2 kHz Abstand, wenn das Band für 8 kHz zu schmal ist.
- CW-Bake (Menü „CW-Bake …“): Kennung in Morse (5–40 WpM, weiche Flanken), danach Dauerträger, wiederholt
  bis Halt Tx; die Kennung muss das eigene Rufzeichen enthalten. Betriebsart „CW-<WpM>-<Träger s>“.
- Pegelanzeige „Pegel an RX“: S/N eines Trägers an der RX-Frequenz (50 Hz) mit Maximum, z. B. zum
  Ausrichten von Antennen auf eine Bake.
- Tune-Knopf wie in Minimal-FTx: Dauerträger 500 Hz unter der Dial-Frequenz (außerhalb des
  Digimode-Bereichs), höchstens 20 s, Halt Tx oder erneutes Drücken beendet ihn.
- Bandtabelle Version 3: CW-Einträge (2 m bis 3 cm, QO-100), 3 cm terrestrisch (FT8, Q65-30C, MSK144-30),
  QO-100 FT4/Q65-60C/CW.
- MSK144 (15 s) und MSK144-30 mit dem Original-Code aus WSJT-X (`genmsk_128_90`, Echtzeitdecoder
  `mskrtd`, 36 Dateien) als `libmskc` (`native/msk`); CRC-13 ohne Boost nachgebildet. Decoder im
  Halbblockraster wie WSJT-X, findet Pings ab ≈ 150 ms; Kurznachrichten (40 Bit). Bandtabelle: 6 m
  MSK144, 2 m/70 cm/13 cm MSK144-30. Audio wie WSJT-X: Ton 0 bei 1000 Hz.
- Bandtabelle (Version 2) mit allen Betriebsarten auf den üblichen Frequenzen von 160 m bis 3 cm
  (Grundlage: WSJT-X-Frequenzliste, Region 1; Einträge außerhalb der deutschen Bandgrenzen weggelassen).
  Eine vorhandene Benutzertabelle wird um neue Einträge ergänzt, eigene Änderungen bleiben.
- `sicherheit.AMATEURBAENDER` (Deutschland, alle Klassen) und `empfangsmitte`: Die Empfängermitte bleibt
  im Amateurband der Dial-Frequenz, auch auf schmalen Bändern (60 m, 30 m, 160 m).
- Kabeltest-Freigabe (`kabeltest=True`, nur Messskripte): Senden über Kabel auf allen Amateurbändern;
  die Sendeprüfung der App (Genehmigung, Filterbereich) bleibt unverändert.

## [0.6.0] – 2026-11-23 – JT65 und JT4

### Hinzugefügt
- JT65A–C und JT4A–G mit dem Original-Code aus WSJT-X (`lib/`, 63 Dateien Fortran/C, GPL-3.0) als
  `libjtc` (`native/jt`): Kodierung (`gen65`, `gen4`), Decoder `jt65_decoder` (Soft-Decision-RS) und
  `jt4_decoder` (Fano, Deep Search mit Gütegrenze). Eigene C-Schnittstelle `hamtoolbox_jt.f90`.
- `modi/jt65`: Modi, Sendesignal (phasenstetige FSK), Dekodierung (JT4 bei 11025 S/s, JT65 bei 12 kS/s).
- Eingebunden in Betriebsarten, Dekodierer (RX-Frequenz ± Toleranz), Testgenerator und ADIF
  (MODE JT65/JT4 mit SUBMODE); Bandtabelle: 13 cm JT4F und JT65C, 6 cm JT4G (experimentell).
- `werkzeuge/wsjtx_abhaengigkeiten.py`: ermittelt die nötigen WSJT-X-Quellen automatisch.
- `werkzeuge/messung/slot_live.py`: Live-Test beliebiger Modi mit Zeitraster mit zwei HackRF.
- Schwellen (Tests): JT65A/B −24 dB, JT65C −22 dB, JT4A −22 dB, JT4F −20 dB; keine Falschdekodierungen.
- Live über Kabel: JT4F und JT65C dekodiert (Messprotokoll L1).

### Hinzugefügt
- `docs/hackrf.md`: Eigenarten des HackRF One (Referenzfehler, Abstimmauflösung ≈ 29 Hz, Aufwärmen, Bandkanten).
- `werkzeuge/messung/abstimm_ablage.py`: Ablage zweier HackRF gegen Sende-/Empfangsmitte messen.
- Messprotokoll A1/K2: Ablage proportional zur Frequenz (0,12 ppm) → Kalibrierung des Empfängers mit
  Antenne neu (+0,20 ppm statt +0,33 ppm), Rest danach ±17 Hz.

## [0.5.1] – 2026-11-23 – Bandkante

### Behoben
- Sendeprüfung: Der ganze Durchlassbereich des Sendegeräts muss im Band liegen (HackRF: Basisbandfilter
  1,75 MHz, ESP32-C5: 1,1 MHz mit DAC-Abbildern). Vorher wurden nur Signal, Mitte und Spiegel geprüft;
  bei 13 cm 2320,09 MHz reichte der Filterbereich des HackRF bis 2319,32 MHz.
- Sendemitte wird bandgerecht gewählt (`sicherheit.sendemitte`), bei 2320,09 MHz → 2320,900 MHz.
- Empfänger-Mitte liegt jetzt über der Dial-Frequenz (Dial + Abstand), damit auch die Empfangsabstimmung
  am unteren Bandrand im Band bleibt.
- HackRF: Basisbandfilter wird beim Senden (1,75 MHz) und Empfangen (0,75 × Rate) ausdrücklich gesetzt.

### Hinzugefügt
- `werkzeuge/messung/tx_bandkante.py`: Aussendung an der Bandkante mit zweitem HackRF messen.
- `werkzeuge/messung/jtty_live.py`: JTTY-Live-Test mit zwei HackRF One (Senden/Empfang über Kabel).
- `docs/messprotokoll-zwei-hackrf.md`: Kalibrierung des zweiten HackRF (+0,33 ppm), JTTY live 3/3 dekodiert.

## [0.5.0] – 2026-11-23 – JTTY

### Hinzugefügt
- JTTY (WSJT-X 3.2.0-rc1, Tastatur-zu-Tastatur ohne UTC-Raster): Original-Fortrancode aus
  WSJT-X (`lib/jtty`, GPL-3.0) unter `native/jtty`, mit gfortran und FFTW als `libjttyc` gebaut;
  eigene C-Schnittstelle (`hamtoolbox_jtty.f90`: Kodieren, Audio, fortlaufendes Dekodieren, Meldungen).
- `modi/jtty`: Kodierung mit Normalisierung, Sendesignal (4-GFSK, BT 2,0), Dauerempfänger mit
  fortgeschriebenen Mehrrahmen-Nachrichten, Funktionstasten-Vorlagen wie WSJT-X.
- Reiter „JTTY“: Empfangstext (Nachrichten wachsen Rahmen für Rahmen, ✓ beim Ende-Bit), Sendezeile,
  F1–F8, Gegenstation (Doppelklick), Austausch; sofortiges Senden über das Sendegerät; Kontrolle der
  eigenen Aussendung; ALL.TXT.
- Stetige USB-Demodulation (komplexer Bandpass) für den Dauerempfang.
- Bandtabelle: 13 cm und 6 cm JTTY (experimentell, Frequenzen frei gewählt).
- `native/bauen.sh` baut beide Bibliotheken (JTTY nur mit gfortran).

### Hinweise
- JTTY ist ein Release-Kandidat; das Format kann sich bis zur Freigabe ändern. Vorgemerkt: eigene
  Umsetzung, sobald der Standard fest ist.
- Der JTTY-Decoder sucht um die RX-Frequenz (± 50 Hz); die App koppelt sie an das RX-Feld.

### Geprüft
- 55 Tests (u. a. Rundlauf bis −12 dB, Mehrrahmen-Nachricht mit Fortschreibung, Senden aus der
  Oberfläche über die Datei-Senke). Live-Test JTTY steht aus (ab 23.11. mit zwei HackRF One).

## [0.4.0] – 2026-11-22 – Q65 (aus Phase 5 vorgezogen)

### Hinzugefügt
- Q65 in allen Perioden (15, 30, 60, 120, 300 s) und Untermodi A–E: Kodierung wie WSJT-X
  (`genq65`, RR73-Sonderfall), 65-FSK phasenstetig, Senden über HackRF/C5/Datei-Senke.
- Q65-Demodulator: Symbolspektren im Achtel-Symbol-Raster, Synchronsuche über die
  22 Synchronsymbole, Fast-Fading-Wahrscheinlichkeiten und QRA-Decoder (Codec aus WSJT-X,
  GPL-3.0, `native/q65`, in libftxc gebaut); Startversatz 1 s ab 60-s-Perioden.
- `modi/betriebsarten`: Periode, Dauer, Startversatz, Tonabstand, Bandbreite und Driftraster je
  Modus; Slot-Ablauf, Driftsuche (Raster = Tonabstand/Dauer), Zeitplan und Sender nutzen sie.
- Bandtabelle: 13 cm Q65-30B/Q65-60C, 6 cm Q65-30C/Q65-60D (experimentell, Frequenzen nach
  Bandplan prüfen); Testgenerator mit Q65-Modi.

### Gemessen
- Ohne Vorwissen (AP) 50-%-Schwelle: Q65-15A ≈ −18,5 dB, Q65-30A ≈ −21 dB (WSJT-X mit AP-Listen
  ≈ 3 dB besser; AP und Mittelung sind ein Ausbaupunkt).
- Live über Kabel: Q65-30B aus der App über HackRF, ESP32-C5 dekodiert 2 von 3 (+6/+7 dB,
  DT +0,1 s, Drift +1,4/+2,0 Hz/s); die erste Aussendung fiel in die Anlaufphase des C5.
- 47 Tests grün.

## [0.3.0] – 2026-11-22 – Phase 3: FT8/FT4 senden

### Hinzugefügt
- Senden über ein gewähltes Sendegerät (Kopfleiste „Sender“): HackRF One (Hauptweg), ESP32-C5
  (experimentell), Datei-Senke. Signal 100 kHz unter der HackRF-Mitte, damit LO-Durchgriff und
  Spiegel auf 13 cm im Band bleiben; Sendefreigabe für alle belegten Frequenzen.
- Zeitgenaue Aussendung: Stream öffnet 1 s vor dem Slot, Beginn über die Zahl gelieferter Samples,
  0,5 s nach Slotbeginn; Einstieg in einen laufenden eigenen Slot bis 2 s (FT8) bzw. 1 s (FT4).
- Enable Tx, Halt Tx (sofort), Tx even/odd, Tx1–Tx6, Hold Tx Freq, Sendepegel (TX-VGA).
- Auto Seq wie WSJT-X (CQ rufen und antworten; RR73/RRR/73), Doppelklick ruft die Station in der
  Gegenperiode an; Watchdog nach 20 Aussendungen ohne Fortschritt.
- Log-Dialog nach vollständigem QSO, Eintrag in `hamtoolbox_log.adi` (ADIF 3.1).
- ALL.TXT mit Tx-Zeilen.
- Kontrolle jeder Aussendung: hört ein zweites Gerät (z. B. ESP32-C5 über Kabel) die eigene
  Aussendung, zeigt die App S/N, DT und Frequenz.
- Testgenerator (Menü): Nachricht, Audiofrequenz, Frequenzversatz, Drift, S/N, Anzahl, Slots.
- Sicherheitsabfrage vor dem ersten Senden auf einem experimentellen Band je Sitzung; Senden nur
  mit Rufzeichen; Halt beim Beenden.

### Geändert
- DT nach WSJT-X-Konvention (bezogen auf 0,5 s nach Slotbeginn).

### Geprüft
- 38 Tests (Wellenform dekodierbar, Zeitplan, Auto Seq beide Richtungen, Watchdog, Sendesperre,
  Senden aus der Oberfläche über Datei-Senke, Sendepegel).
- Live über Kabel: HackRF sendet CQ aus der App, ESP32-C5 hört mit: 3 von 3 Aussendungen bestätigt
  (−13/−8/−7 dB, DT +0,1 s, richtige even-Slots).

## [0.2.0] – 2026-11-22 – Phase 2: FT8/FT4-Empfang

### Hinzugefügt
- FT8/FT4-Dekodierung mit libftx (C++, aus Minimal-FTx) über eine C-Schnittstelle
  (`native/libftx`, Bau mit `native/bauen.sh`), Encoder/GFSK für Testsignale und Phase 3.
- Slot-Ablauf: Basisband mit Zeitstempeln, zeitrichtige Slots, Dekodierung im Hintergrund
  kurz nach Ende der Aussendung (FT8 bei 13,9 s).
- Driftsuche für driftende Empfänger (ESP32-C5): 1-Hz/s-Raster bis ±20 Hz/s um die
  nachgeführte Schätzung; gemessen: libftx verträgt ±0,5 Hz/s Restdrift. Driftanzeige.
- Frequenzkorrektur in Hz; Shift-Klick auf ein bekanntes Signal im Breitband stellt sie ein.
  Bei Driftsuche wird bis 5,5 kHz dekodiert, Schmalbandansicht 0–5 kHz.
- Saubere USB-Demodulation (nur oberes Seitenband des Basisbands).
- Band Activity mit Slot-Trennern, Hervorhebung von CQ und Meldungen an mich, Entfernung und
  Richtung im Tooltip; RX Frequency (±60 Hz um RX und an mich); Doppelklick übernimmt
  Gegenstation, Locator und RX-Frequenz (Tx1–Tx6 folgen).
- Karte: gehörte Stationen aus den Dekodierungen.
- ALL.TXT im Stil von WSJT-X.
- PSK Reporter (IPFIX, aus FTx-Decoder): in den Einstellungen einschaltbar, standardmäßig aus;
  nur für echte Empfänger, gesammelt und höchstens alle 2 min gesendet.
- ADIF-Baustein (`dienste/adif.py`, ADIF 3.1, Bänder bis 1,25 cm); das Eintragen von QSOs folgt
  mit dem Senden in Phase 3.
- Datei-Quelle mit Zeitbezug (`?t0=…&echtzeit=0`) für reproduzierbare Tests.
- macOS: Name „HAM Operator Toolbox“ in der Menüleiste, App-Symbol, Starter `tools/make_macos_app.py`.

### Geändert
- ESP32-C5: Digitalverstärkung standardmäßig 42 dB (mit 36 dB rastert das 4-bit-Fenster zu grob).

### Geprüft
- 28 Tests (u. a. Referenzaufnahme, Rundlauf FT8/FT4, Drift 6 Hz/s, Ende-zu-Ende über die
  Oberfläche). Live: HackRF sendet FT8 über Kabel, ESP32-C5 empfängt in der App: 3 von 4
  Aussendungen dekodiert (−17 … −12 dB, Ablage ≈ +3 kHz, Drift +8 → +3 Hz/s); die erste fiel in
  die Anlaufminute des C5.

## [0.1.0] – 2026-11-22 – Phase 1: Grundgerüst und Firmware-Basis

### Hinzugefügt
- Ein-Fenster-Oberfläche (PySide6): Kopfleiste mit Empfänger, Band, Dial-Frequenz, UTC-Uhr mit
  Periodenanzeige (even/odd) und NTP-Zustand; Reiter Band Activity, Karte, Wasserfall; rechts
  RX Frequency, Tx1–Tx6 (Standardnachrichten), Bedienknöpfe (Senden ab Phase 3 gesperrt).
- Wasserfall: Breitband (ganzer Ausschnitt, Dial-/RX-Marker, Störlinien n × 40/48 MHz) und Schmalband
  0–3 kHz ab Dial; Klick setzt die RX-Frequenz; Pegel folgen dem Rauschboden.
- Offline-Karte mit Maidenhead-Feldern, eigenem Standort und gehörten Stationen (Entfernung, Richtung).
- Einstellungen: Rufzeichen, Standort (Locator, Koordinaten oder Stadt), Geräte mit Rolle,
  Kalibrierung (ppm) und Verstärkung, NTP-Server; letzte Auswahl und Fenster werden gespeichert.
- Bandtabelle als bearbeitbare TOML-Datei im Konfigurationsordner; FT8/FT4 auf 13 cm, 6 cm und
  QO-100 als „experimentell“ gekennzeichnet.
- Geräteschicht: HackRF One über libhackrf (mehrere Geräte per Seriennummer, durchgehende
  RX-/TX-Streams, Vorverstärker und Antennenspeisung immer aus), ESP32-C5 (eigene Umsetzung des
  seriellen Protokolls, Empfang 250 kS/s, Temperatur, experimentelles Senden), Datei-Quelle und
  -Senke (SigMF, npy, cs8, I/Q-WAV), Sendefreigabe 13 cm/6 cm einschließlich Spiegel.
- DSP: Spektrum/Wasserfall, stetiger Schmalbandkanal (Dial → 12 kS/s, blockunabhängig).
- Firmware: `firmware/esp32c5/bauen.sh` (Arbeitsbereich, Patches, Bau, Flashen) und README.
- Tests (19) einschließlich nachgebildetem ESP32-C5 und Oberfläche ohne Bildschirm;
  Live-Prüfung mit ESP32-C5 und HackRF auf 13 cm.
- Doku `docs/architektur.md`.

## [0.0.1] – 2026-11-22 – Phase 0: Analyse und Machbarkeit

### Hinzugefügt
- Analyse der Nachbarprojekte und der ESP32-SDR-Projekte, Stack- und Architekturvorschlag
  (`docs/phase0-analyse.md`).
- Messprotokoll mit ESP32-C5 (Waveshare ESP32-C5-WIFI6-KIT-N32R8-U) und HackRF One
  (`docs/messprotokoll-phase0.md`), Bewertung der Taktoptionen (`docs/taktoptionen.md`),
  Abschlussbericht mit Firmware-Konzept (`docs/bericht-phase0.md`).
- Board-Overlay und Konfiguration für den Waveshare ESP32-C5 unter esp-sdr-zephyr v0.2.0
  (`firmware/esp32c5/boards/`), Patch für den Sendebereich ab 2300 MHz (`firmware/esp32c5/patches/`).
- Messwerkzeuge (`werkzeuge/messung/`): C5-Empfang, Driftlog, Testaussendungen mit Bandsperre,
  Aussendungen im FT8-Takt, Spektrum-/Oberwellenmessung, Tonanalyse, LTE-Kalibrierung des HackRF,
  FT8-Testgenerator über HackRF, FT8-Empfang und -Dekodierung mit dem C5.

### Festgelegt
- Lizenz GPL-3.0-or-later, Oberfläche PySide6, Decoder libftx.
- FT8/FT4 auf 13 cm und 6 cm experimentell; zwei HackRF One (Senden/Empfangen); ESP32-C5 als
  experimenteller Empfänger; ESP32-S3 entfällt.
