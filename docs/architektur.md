# Architektur (Stand 0.8.0)

```
UI-Schicht      ui/hauptfenster  Kopfleiste (Empfänger, Band, Dial, UTC/Periode, NTP)
                                 Reiter: Band Activity · Band Activity + Wasserfall · Wasserfall (breit / schmal
                                         0–5 kHz, Bake, Rufzeichen) · Karte
                                         · JTTY · PSK/RTTY/Olivia · HELL · SSTV · KG-STV · DATV · ATV
                                 Menü: CW-Bake, Contest-Modus, Labor-Modus; Bedienfeld: Tune, Pegel an RX
                ui/makros        Makro-Dialog (F1–F8) und CQ-Schleife; ui/tonausgabe (QtMultimedia, 48 kHz)
                                 rechts: RX Frequency, Tx1–Tx6, Enable/Halt Tx, even/odd, Auto Seq, Hold Tx Freq
Modus-Schicht   modi/ftx         libftx (C++, native/) über ctypes: Dekodieren, Kodieren, GFSK
                modi/ablauf      SlotSammler (zeitrichtige Slots) · Dekodierer (Hintergrund, Driftsuche)
                modi/nachrichten Tx1–Tx6
                modi/sender      Wellenform (GFSK, Testgenerator) · Aussendung (zeitgenau) · Zeitplan
                modi/qso         Auto Seq, Watchdog, Abschluss → Log
                modi/packet/verbindung AX.25 verbindungsorientiert (Zustände, T1/T2, Fenster, Wiederholung)
                modi/packet/g3ruh Packet 9600 Bd G3RUH (Verwürfler, Basisband-FM, Empfänger bei 48 kS/s)
                modi/m17         M17: libm17 (Kanalkodierung), 4FSK-Modem 48 kS/s, Codec2 3200, Sendequelle
                modi/wspr        WSPR über wsprd (WSJT-X) und libwsprc (Kodierung)
                modi/fst4        FST4/FST4W über libfst4c (WSJT-X, Fortran)
                modi/regenscatter Rain Scatter 3 cm (experimentell): Geometrie zur Regenzelle, Pegelabschätzung
                modi/cw_lesen    CW lesen: Dekoderkern aus KV4P-HT (Goertzel, Tempo, Zeichen), CwLeser für das Basisband
                dsp/hoeren       Hörbetrieb: USB/LSB/AM/FM-Demodulator mit AGC und Rauschsperre, Dial-Grenzen
                modi/lora        LoRa-Funkteil aus SatSDR (Kodierung, Chirps, Empfänger mit Synchronisation)
                modi/packet/lora LoRa APRS: Nutzlast <\xff\x01 + TNC2, Phase für den Sender, Empfänger im Breitkanal
                ui/rotor_dienst  gemeinsame Rotorverbindung (rotctld) im Hintergrund für alle Ansichten
                ui/rotor_ansicht Rotorfenster: Kompassrose, Ziel, Gegenstation (kurzer/langer Weg), rotctld im Hintergrund
                dienste/aprsis   APRS-IS: Passcode, Empfangs-iGate, JS8 @APRSIS (GRID/CMD), Verbindung im Hintergrund
                dienste/dxcluster DX-Cluster (Telnet): Anmeldung, Spot-Zeilen, Wiederverbinden
                dienste/wsprnet  Spots an wsprnet.org (wie WSJT-X)
                dienste/regenradar DWD-Regenradar (WMS): Kartenbild, Reflektivität je Punkt
                modi/q65         Q65: Kodierung, 65-FSK, Synchronsuche, QRA-Decoder (native/q65)
                modi/jtty        JTTY über libjttyc (Fortran aus WSJT-X 3.2.0-rc1), Dauerempfang ohne Slots
                modi/jt65        JT65/JT4 über libjtc (Fortran aus WSJT-X, native/jt)
                modi/msk144      MSK144/-30 über libmskc (mskrtd, native/msk), Halbblockraster
                modi/psk         PSK31/63/125: Varicode, BPSK mit Kosinus-Hüllkurve, Empfänger mit AFC und Sperre
                modi/rtty        RTTY: Baudot, phasenstetige FSK, Empfänger mit ATC, UART, AFC
                modi/kgstv       KG-STV: Protokoll, JPEG-Kacheln, MSK/4-FSK-Modem, Sitzung (Bild, Text)
                modi/hell        Feld-Hell: Zeichensatz, getasteter Träger, Spaltenbild, Prüfleser
                modi/olivia      Olivia: Walsh-Hadamard-Code wie fldigi, MFSK, Empfänger mit Block-/Frequenzsuche
                modi/cw          Morse-Tastung mit weichen Flanken, CW-Bake, Tune (500 Hz unter Dial)
                modi/sstv        Decoder (KV4P Desk, AFC ±250 Hz), Encoder (PySSTV) als Phasenverlauf
                modi/datv        DVB-S, DVB-S2 (CCM), DVB-T (2k) mit ffmpeg-Quelle; Prüfempfänger offline;
                                 Empfang fortlaufend (dvbs_strom, dvbs2_strom, dvbt_strom, empfaenger),
                                 C-Kern native/datv
                modi/atv         PAL-FBAS (Farbe, Zeilensprung) und Rasterung; AM-ATV (B/G, Restseitenband,
                                 Ton 5,5 MHz) und FM-ATV (Ton-Unterträger 6,5 MHz); Quelle/Empfang (betrieb)
                modi/packet      AX.25/HDLC, AFSK 1200 über FM, APRS
                modi/freedv      FreeDV 700D/700E/1600 über libcodec2 (Sprache, Textkanal)
                modi/freedata    FreeDATA 0.18: Modem (codec2-Datenmodi, OFDM-Konfigurationen wie das Original),
                                 Rahmen (byte-gleich), Station (ARQ ISS/IRS, Ping, CQ/QRV, Bake, Nachrichten,
                                 Lesebestätigung), funk (USB-Empfang 12 → 8 kS/s, BurstQuelle zum Senden)
                modi/js8         JS8 wie JS8Call: modem (libjs8c = Original JS8.cpp, native/js8), varicode
                                 (Rahmen packen/entpacken, Huffman, JSC-Wörterbuch; gegen das Original geprüft),
                                 protokoll (Puffer, Befehle, AUTO, Relais, Postfach, Sendefolge)
                modi/betriebsarten  Periode, Dauer, Startversatz, Tonabstand, Driftraster je Modus
Planung         himmel/          astro, meteor (wie meteor-scatter.j-lab.io), es (Sporadic-E: Sprung, foEs, Öffnung),
                                 eme (wie eme-explorer.j-lab.io: Mond, Doppler, Libration, Bilanz, Fenster), daten
                                 flugscatter (Airplane Scatter: ADS-B, Sichtbarkeit, Pfadabstand, Doppler, Durchgänge)
Ablauf          empfang.py       Gerät → Spektrum (breit) + Kanal (Dial → 12 kS/s)
DSP-Schicht     dsp/spektrum     FFT, Mittelung, Wasserfallzeilen (thread-sicher)
                dsp/kanal        Mischer + stetiger Polyphasen-Umtaster (blockunabhängig), weiches Nachführen
                dsp/bake         QO-100-Bakennachführung (BPSK quadriert, ±25 kHz)
Geräte-Schicht  geraete/basis    RxQuelle · TxSenke · IqBlock (Sample-Index, Zeitbezug) · Fähigkeiten
                geraete/hackrf   libhackrf (ctypes), mehrere Geräte per Seriennummer, Streams RX/TX, sauberes Umschalten
                geraete/halbduplex  Senden über das Empfangsgerät: Empfang pausieren, senden, fortsetzen
                geraete/rotor    Hamlib rotctld (Azimut, Elevation)
                geraete/cat      CAT-Transceiver über Hamlib rigctld (Frequenz, Modus USB-D, PTT, Leistung) und seine
                                 USB-Soundkarte: Empfangsaudio → analytisches Signal um die Dial (Mitte = Dial, 48 kS/s),
                                 Senden: I/Q → USB-Audio unter eigener Dial, PTT per CAT; nur schmale Signale (≤ 2,8 kHz)
                geraete/esp32c5  eigenes Protokoll zur osmosdr_serial-Firmware, Empfang/Senden
                geraete/datei    Datei-Quelle (SigMF, npy, cs8, I/Q-WAV) und Datei-Senke (SigMF)
                geraete/sicherheit  Sendefreigabe (Amateurbänder der Region; Spiegel und Filterbereich im Band; Labor-Modus),
                                 Empfangsmitte im Band, Kabeltest-Freigabe (Messskripte, Labor-Modus)
                geraete/bandplan Genehmigungsklasse (AFuV Anlage 1; Gastland CEPT), Ort (Land, Region), IARU-R1-Bandplan
                dienste/profile    Benutzer, Stationen (Log, Zugänge), Ausrüstungen → Konfigurationen
                geraete/bandplan_regionen  IARU-Bandpläne und Bandgrenzen der Regionen 2 und 3
Dienste         dienste/         alltxt, adif, pskreporter (optional, aus), konfiguration (TOML), baender (Tabelle mit „experimentell“),
                                 makros (makros.toml), zeit (SNTP,
                                 Zeitraster), standort/staedte (Locator, Koordinaten, Stadt), pfade,
                                 logbuch/logserver, laender (cty.dat), filter, dxpeditionen (NG3K ADXO + DX-World)
```

## Regeln

- **Threads:** Geräte liefern Blöcke in ihrem eigenen Thread; Spektrum und Kanal sind thread-sicher.
  Die Oberfläche holt im 100-ms-Takt ab. Kein Gerätezugriff im GUI-Thread außer Start/Stopp/Abstimmen.
- **Zeit:** UTC der Samples aus Sample-Index + Zeitbezug (frühester möglicher Bezug), nicht aus der Host-Uhr je Block.
- **Abstimmung:** Mitte = Dial + Abstand (HackRF 300 kHz bei 2 MS/s, C5 25 kHz bei 250 kS/s), damit Dial und
  FT8-Fenster neben Gleichanteil und bekannten Störlinien liegen; die Mitte bleibt im Amateurband
  (`sicherheit.empfangsmitte`). Störlinien (n × 40/48 MHz) werden markiert.
- **Bandgrenzen:** Kein Gerät wird außerhalb des Amateurbands abgestimmt – beim Senden muss der ganze
  Filterbereich (HackRF ≥ 1,75 MHz, C5 1,1 MHz) im Band liegen (`sicherheit.sendemitte`).
- **Kalibrierung:** je Gerät `ppm` in den Einstellungen (+ = Gerät zu hoch); die Geräteklasse stimmt korrigiert ab.
- **Senden:** nur über `sicherheit.pruefe`; HackRF ohne Vorverstärker und Antennenspeisung; Sender-Stream läuft
  durchgehend (Phase 3), damit Aussendungen zeitgenau beginnen.
- **Rollen:** jedes Gerät hat eine Rolle (Empfang, Senden, beides) – zwei HackRF One sind vorgesehen.

## Dekodierung (Phase 2)

Kanal (Dial + Korrektur → 0 Hz, 12 kS/s, mit UTC je Stück) → SlotSammler → bei 13,9 s (FT8) bzw. 6,3 s (FT4)
Dekodierer-Thread: je Driftannahme entzerren (exp(−jπ·r·(t−t_m)²)), nur oberes Seitenband (FFT-Maske),
reelles Audio → libftx; Ergebnisse je Nachricht zusammengeführt (bestes S/N), Schätzung nachgeführt.
Ergebnis per Qt-Signal in den GUI-Thread → Band Activity, RX Frequency, Karte, ALL.TXT, PSK Reporter.

## Senden (Phase 3)

Takt 200 ms → nächster passender Slot (even/odd) → `Aussendung`: Sendefreigabe, Stream 1 s vor dem Slot
öffnen, Nullen bis Slot + 0,5 s (gezählte Samples minus Geräteverzug `tx_verzug_ms`), Wellenform, Nullen,
Stream schließen → GUI: ALL.TXT, `QsoAblauf.nach_aussendung()`, ggf. Log-Dialog. Ein zweites Gerät als
Empfänger hört die Aussendung mit (Kontrolle). Empfänger und Sender dürfen nicht dasselbe Gerät sein
(Halbduplex an einem Gerät folgt später).

## Weitere Betriebsarten (0.6–0.8)

- **JT65/JT4, MSK144:** Original-Fortran aus WSJT-X über eigene C-Schnittstellen (`native/jt`, `native/msk`),
  Abhängigkeiten ermittelt `werkzeuge/wsjtx_abhaengigkeiten.py`. Dekodiert wird im Dekodierer-Thread wie FT8.
- **PSK/RTTY/Olivia/Hell:** sofort senden wie JTTY; die Audiofrequenz ist die Signalmitte
  (`betriebsarten.belegt`). Empfang im GUI-Takt aus dem USB-Audio (12 kS/s), Zeichen bzw. Spalten direkt in
  den Reiter.
- **KG-STV:** Sitzung (Rufzeichen, 300 Kacheln, Ende) als Phasenverlauf mit Audio 0 Hz wie SSTV; Empfang
  über `kgstv.modem.Empfaenger` → `Sitzungsempfang` → Reiter, Bilder im Aufnahmeordner `kgstv`.
- **CW-Bake/Tune:** Wellenform mit Hüllkurve (`betriebsarten.huellkurve12`) über die normale `Aussendung`.
- **SSTV:** Bild → Frequenzverlauf → Phase (12 kS/s) → Aussendung; Empfang aus dem 12-kS/s-Kanal.
- **QO-100:** Bandeintrag mit LNB-Ablage, Uplink-Versatz und Bake; die Bakennachführung hört am
  Empfangsstrom mit (`empfang.beobachter`) und korrigiert den Kanal weich.
- **DATV:** `DatvQuelle` erzeugt aus dem ffmpeg-Transportstrom fortlaufend IQ (DVB-S/S2 mit 500 kHz Ablage,
  DVB-T mittig, doppelt umgetastet) und speist das Sendegerät direkt. Empfang (DVB-S, DVB-S2, DVB-T):
  `DatvEmpfang`
  nimmt die IQ-Blöcke des Empfangsgeräts in eine Warteschlange; ein Rechenfaden führt `DvbsStrom`
  (rationales Umtasten auf 4 Samples je Symbol, RRC, grobe Ablage aus der 4. Potenz, Taktnachführung über
  absolute Abtastlage, PLL, Akquise über Phasenlage/Polarität/Punktierungsphase, Viterbi, Entschachtelung,
  RS-Korrektur, Entwürfelung; DVB-S2 mit Rahmenverfolgung und LDPC aus `dvbs2_empfang`, DVB-T mit
  OFDM-Symbolverfolgung, weichen Werten und demselben FEC-Rückweg) und gibt die TS-Pakete an ffmpeg, das RGB-Bilder liefert; die Oberfläche holt
  das neueste Bild alle 200 ms ab. Zeitkritisch ist alles im C-Kern `native/datv` (`libdatvc`, ctypes,
  `modi/datv/nativ`): Vorstufe (Gleichanteil-Sperre, Oszillator, Polyphasen-Umtaster, RRC; Skalarprodukte mit
  8 Teilsummen für SIMD/NEON), Viterbi (weich, 16 Bit, komplementäre Zweigkosten des DVB-Codes), QPSK-PLL,
  RS(204,188) (Korrektur und Kodierung), LDPC Min-Sum, DVB-T-Zellauswertung (LLR, Entschachtelung), BCH,
  CRC-8. Die Python-Fassungen bleiben als Referenz (Tests vergleichen beide); die fortlaufenden Empfänger
  brauchen den Kern. `modi/datv/leistung` kennt die Grenzen des Rechners (Raspberry Pi 4/5, erkannt über
  /proc/device-tree/model, vorläufig): der Reiter graut aus, was nicht in Echtzeit geht.
- **ATV (analog):** `AtvQuelle` liest Rohbilder (RGB, 520 bzw. 1040 × 576) aus ffmpeg, `FbasErzeuger` baut
  daraus PAL-FBAS (Farbträgerphase über den absoluten Sample-Index, PAL-Folge nach 4 Vollbildern zwischen-
  gespeichert), der Modulator macht AM-ATV bei 10 MS/s (Bildträger 2,175 MHz unter der Gerätemitte) bzw.
  FM-ATV bei 20 MS/s. Empfang: Hüllkurve bzw. FM-Diskriminator → `Rasterung` (Zeilen- und Bildsync, Halbbild 1/2
  über den Abstand zum ersten Bildsynchronimpuls) → Schwarzweißbild. Bandplan: Fernsehen braucht den Träger in
  einem ATV-/DATV-Segment, die Breite begrenzt die AFuV (70 cm 7 MHz, 23 cm FM 18 MHz, ab 13 cm 20 MHz).
