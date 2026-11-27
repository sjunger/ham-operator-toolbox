# Änderungsprotokoll

Alle nennenswerten Änderungen an diesem Projekt werden hier dokumentiert.
Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

## [0.15.0] – 2026-11-27 – CW lesen, APRS-IS, LoRa APRS, Rotor

### Hinzugefügt
- **CW lesen** im Arbeitsplatz CW: Morse an der RX-Frequenz (Klick in den Wasserfall) oder am stärksten Ton
  („Ton automatisch suchen“) als Text, mit Tonhöhe und Tempo. Dekoderkern aus dem Projekt KV4P-HT übernommen
  (Goertzel gegen Vergleichsfrequenzen, Tempo nach Einlernphase, Farnsworth, Betriebszeichen); neu: Dauerträger
  (Bake, Tune) zählen nicht als Strich.
- **APRS-IS** (Einstellungen → Dienste, standardmäßig aus; voreingestellt rotate.aprs2.net:14580): Anmeldung mit
  dem eigenen Rufzeichen und dem daraus berechneten Passcode, nur Richtung Internet. Empfangs-iGate für Packet/APRS
  über Funk (qAR; NOGATE, RFONLY, TCPIP, Fremdverkehr und Abfragen bleiben auf Funk, Wiederholungen innerhalb 30 s
  verworfen) und JS8-Gateway wie JS8Call: „@APRSIS GRID“ als Position, „@APRSIS CMD“ als APRS-Nachricht (APJ8CL, qAS).
  Gemeinsamer Anschluss auch für LoRa APRS.
- **LoRa APRS** (experimentell) als Variante von APRS/Packet: 70 cm 433,775 MHz, SF 12, 125 kHz, CR 4/5, Sync-Wort
  0x12, Nutzlast „<\xff\x01“ + TNC2-Text; Senden und Empfangen (Breitkanal 250 kS/s) mit Karte, Nachrichten und
  iGate wie bei AFSK. LoRa-Funkteil aus dem Projekt SatSDR (eigene Umsetzung nach Veröffentlichungen).
  Bit-Konventionen noch nicht gegen einen handelsüblichen LoRa-Chip geprüft.
- **Rotorsteuerung** über Hamlib rotctld, eingerichtet in Einstellungen → Geräte → Rotor („Rotor vorhanden“, Host,
  Port, Parkrichtung); ohne Rotor bleibt alles ausgeblendet. Eine gemeinsame Verbindung im Hintergrund (Abfrage alle
  2 s) für:
  - Fenster HAM Operator Toolbox → Rotor … (Strg+R): Kompassrose mit Ist-Richtung, Ziel und Gegenstation; Ziel per Klick oder
    Eingabe, Stopp, Parken (ohne Park-Befehl des Rotors: Parkrichtung anfahren); „Rotor folgt dem QSO“
  - Rechtsklick „Antenne drehen: kurzer/langer Weg“ in Band Activity, RX-Frequenz, Wasserfall, Klartext-Arbeitsplätzen,
    JS8-Stationsliste, DX-Cluster, DXpeditionen, Logbuch, Packet/APRS-Liste und Karte. Richtung aus dem Locator
    (gehört, Logbuch), sonst aus der Landesmitte nach cty.dat (gekennzeichnet „ca.“)
  - Knopf ↻ neben DX Call/Grid in der Bedienung
  - Mond-, Flugzeug- und Antennennachführung in EME, Airplane Scatter und Meteor/Es (deren eigene rotctld-Felder
    entfallen)

## [0.14.0] – 2026-11-27 – DX-Cluster, Hörbetrieb

### Hinzugefügt
- **DX-Cluster** (Telnet, Einstellungen → Dienste, standardmäßig aus; Knoten frei wählbar, voreingestellt
  dxc.ve7cc.net:23): Anmeldung mit dem eigenen Rufzeichen, Wiederverbinden bei Abbruch. Fenster HAM Operator Toolbox → DX-Cluster
  (Strg+K) mit Land aus cty.dat, Betriebsart aus dem Kommentar und Bewertung wie in der Bandaktivität (Wish-List grün,
  DXpedition violett, neues DXCC blau, gearbeitet grau, Blacklist ausgeblendet); Filter „nur aktuelles Band“ und
  „nur Wish-List, DXpedition, neues DXCC“, Suche. Doppelklick stellt Betriebsart, Band und Dial ein (Digimodi:
  Spot-Frequenz als RX-Audio, DX Call übernommen); Wish-List-Treffer in der Statuszeile.
- **Hörbetrieb USB, LSB, AM, FM** (nur Empfang, Betriebsart „Hören“): Arbeitsplatz mit Wasserfall,
  Filterbreite, Lautstärke, Rauschsperre mit Pegelanzeige und AGC; Ton über den Audioausgang. Bandeinträge von 160 m
  bis 70 cm (SSB-Aktivität, AM, FM-Anruf). Der Dial bleibt so im Amateurband, dass auch das Filter nicht über den
  Bandrand ragt; HAM Operator Toolbox sendet in dieser Betriebsart nie.

### Geändert
- Auswahl von Betriebsart und Band in Gruppen mit kleiner Überschrift und Trennstrich: Schwache Signale, Baken, Text,
  Bild, Daten, Sprache, Fernsehen bzw. Mittelwelle, Kurzwelle, UKW, Mikrowelle, Satellit (JS8 steht jetzt bei Text).

## [0.13.0] – 2026-11-26 – WSPR, FST4W, FST4, M17

### Hinzugefügt
- **M17** (offene digitale Sprache über FM): Kanalkodierung mit der Referenzbibliothek libm17 (LSF mit Rufzeichen,
  Stream-Rahmen, LICH, Faltungscode/Viterbi, Golay), eigenes 4FSK-Modem mit 4800 Bd (RRC, ±2,4 kHz, Pegel- und
  Frequenzablage am Sync-Wort, Rahmenbestätigung und Viterbi-Fehlermaß gegen Fehltreffer im Rauschen), Sprache mit Codec2 3200. Arbeitsplatz
  mit Rufzeichen der Gegenstation, gehörten Stationen, Lautstärke, Ziel (@ALL, Rufzeichen), Quelle Mikrofon oder
  Datei und Sprechtaste (beim Loslassen Ende-Rahmen und EOT). Empfang über einen Breitkanal mit 48 kS/s.
  Bandeinträge: DV-Anruffrequenzen 145,375 MHz und 433,450 MHz. Live über Kabel geprüft (V23).
- **WSPR, FST4W und FST4** über die Originalquellen aus WSJT-X (WSPR-Dekoder `wsprd`, FST4-Kodierer und -Dekoder):
  WSPR und FST4W als Bake mit Tx-Anteil (zufällig, Standard 20 %) und fester Nachricht „Rufzeichen Locator dBm“
  (dBm aus der Leistung der Ausrüstung), FST4 für Langsam-QSOs mit FT8-Nachrichten. Perioden FST4W 2/5/15/30 min,
  FST4 15 s bis 30 min, wählbar im Kopf. WSPR- und FST4W-Einträge auf 160 m bis 23 cm ohne 4 m (dort liegt die WSPR-Frequenz 70,091 MHz außerhalb
  des deutschen Bands; 60 m auf 5,3647 MHz, nicht für Klasse E). Empfangene Baken auf Wunsch an wsprnet.org
  (Einstellungen → Dienste, standardmäßig aus). Live über Kabel geprüft (V22).

### Geändert
- Bandplan 2 m und 70 cm: FM/DV-Simplex (145,1935–145,5935 und 433,3875–433,600 MHz) für digitale Sprache über FM
  geöffnet (bis 12 kHz); Relaiseingaben und -ausgaben bleiben gesperrt.

## [0.12.0] – 2026-11-26 – Profile, Packet 9600 und Verbindungen, Rain Scatter, JS8 Multi-Decode, Gastland

### Hinzugefügt
- **Profile** (wie die Konfigurationen von WSJT-X, auch für Clubstationen): drei frei kombinierbare Bausteine –
  **Benutzer** (Operator: Rufzeichen, Name, Klasse, DOK → ADIF OPERATOR), **Station** (eigenes oder Club-Rufzeichen,
  Standort, Klasse, Region, DOK, eigenes Log `hamtoolbox_log_<Name>.adi`, eigene Logserver-Zugänge, PSK Reporter,
  Contest-Zähler → STATION_CALLSIGN) und **Ausrüstung** (Anlage, Antenne, Leistung, Sendegerät → MY_RIG,
  MY_ANTENNA, TX_PWR). Eine **Konfiguration** verbindet Benutzer + Station + Ausrüstung; für die Sendeprüfung gilt
  die engere Klasse von Benutzer und Station. Profilansicht in Einstellungen → Station und unter „Profile
  bearbeiten …“ mit den Reitern Konfigurationen, Benutzer, Stationen, Ausrüstung (Neu, Kopieren, Umbenennen,
  Löschen); jeder Reiter mit Abbrechen und Speichern, „Speichern“ bei Konfigurationen aktiviert sie zugleich,
  Doppelklick ebenso. Umschalten auch im Menü Profile und per Klick in der Fußleiste, die Konfiguration,
  Rufzeichen (mit OP), Locator, Klasse, Region bzw. Gastland, Ausrüstung, Logdatei und Contest-Nummer zeigt.
  Ältere Stationsprofile werden übernommen.
- **Landesregeln im Gastland**: Rechte der deutschen Klassen nach CEPT T/R 61-01 (Klasse A) und ECC/REC (05)06
  (Klasse E, nur in den dort genannten Ländern; Klasse N nie), Bänder je Klasse aus der CEPT-Länderliste des DARC
  (DK5JI; 66 Länder, Stand 26.11.2026). Beispiele: Belgien mit Klasse E als ON/ auf 160–10 m, 6 m, 2 m und 70 cm;
  Frankreich, Italien, Spanien, Norwegen, Schweden, Großbritannien, Irland für Klasse E nur Empfang; Japan ohne
  Gastgenehmigung nur Empfang. Hinweis mit Quelle in der Statuszeile.
- **Contest-Austausch beim QSO** (FT8, FT4, FT2): „Contest aus / EU VHF / WW Digi“ und laufende Nummer in der
  Bedienung. EU VHF mit den WSJT-X-Nachrichten Typ 5 (Rufzeichen-Hash, RS + Nummer + 6-stelliger Locator), WW Digi
  mit Locator; CQ TEST bzw. CQ WW. Auto Seq übernimmt Nummer, RS und Locator; die eigene Nummer zählt weiter.
- **Logdialog mit allen wichtigen ADIF-Feldern**: Reiter Contest (CONTEST_ID, STX/SRX, freier Austausch, DARC_DOK,
  MY_DARC_DOK), Ausbreitung (PROP_MODE nach Reiter/Band vorgeschlagen: SAT bei QO-100 mit SAT_NAME, SAT_MODE,
  FREQ_RX/BAND_RX und Uplink als FREQ; EME mit Mondrichtung als ANT_AZ/ANT_EL; MS mit MS_SHOWER; AS; ES; RS) und
  Weitere (NAME, QTH, OPERATOR, MY_RIG, MY_ANTENNA, NOTES, freie Zusatzfelder). Automatisch DISTANCE sowie
  COUNTRY/CONT/CQZ/ITUZ aus cty.dat. ADIF 3.1.7. Cabrillo: Austausch „RST + DOK“ für DARC-Contests.
- **QSO-Bereich in den Klartext-Arbeitsplätzen** (PSK, RTTY, Olivia und neu auch HELL): Gegenstation, Name, QTH,
  Locator, Rapporte, Beginn (UTC), „Loggen …“ und „Neu“; darunter die früheren QSOs mit der Station („bereits 2×
  gearbeitet“), Name, QTH und Locator aus dem letzten QSO vorgeschlagen. Rufzeichen im Empfangstext markiert (heute
  gearbeitet grau, Blacklist durchgestrichen, Wish-List grün), Rechtsklick für die Listen.
- **Packet Radio 9600 Bd (G3RUH)** über FM auf 70 cm („PACKET-9600“, 430,675 MHz, experimentell): Verwürfler
  x¹⁷+x¹²+1, geformtes Basisband, Sendephase mit 48 kS/s, Empfang über einen eigenen Breitkanal mit 48 kS/s.
- **Packet Radio verbindungsorientiert** (AX.25 2.0, Modulo 8): Terminal im Packet-Arbeitsplatz mit „Verbinden mit …
  über …“, Trennen und „Anrufe annehmen“; SABM/UA/DISC/DM, nummerierte Daten mit RR/REJ, Fenster 4, Wiederholung
  nach T1 (an 300/1200/9600 Bd angepasst), gesammelte Quittungen. Rahmen, die während einer Aussendung anfallen,
  gehen danach gemeinsam hinaus. Monitor zeigt Steuerrahmen (SABM P, I N(S)/N(R), RR …).
- **APRS-Bestätigungen** (Haken im Packet-Arbeitsplatz): Nachrichten an die eigene SSID mit Nummer werden mit ack
  bestätigt, eigene Nachrichten nach 30, 60 und 120 s wiederholt, bis die Bestätigung kommt.
- **JS8: alle Geschwindigkeiten gleichzeitig dekodieren** (Normal, Fast, Turbo, Slow, jede mit eigener Periode; Haken
  „alle dekodieren“, Standard an); **JS8-Spots an PSK Reporter** (gehörte Stationen mit SNR und Locator).
- **Rain Scatter 3 cm (experimentell)** als Reiter bei Q65 auf 3 cm und rechts im CW-Arbeitsplatz auf 3 cm
  (abschaltbar im Menü HAM Operator Toolbox, Gegenstation aus DX Grid, Logeintrag mit PROP_MODE RS): Regenradarkarte des
  Deutschen Wetterdienstes (Reflektivität, Grenzen) mit Städtenamen, Locator-Großfeldern, beiden Stationen und
  Strahlen zur Zelle; Klick wählt die Zelle und übernimmt die dBZ. Außerhalb des DWD-Gebiets Radar von RainViewer
  (weltweit, ohne dBZ). Werte auch von Hand: Azimut und Erhebung beider Stationen zur Zelle (4/3-Erde), Streuwinkel,
  grobe Pegel- und S/N-Abschätzung (bistatische Radargleichung, Rayleigh-Streuung). 3 cm nur über Transverter.
- Messwerkzeuge und Livetests über Kabel mit zwei HackRF: Packet 9600 Bd (V19, 10/10, Gegenprobe mit Direwolf),
  AX.25-Verbindung im Halbduplex mit 1200 und 9600 Bd (V20), FreeDV 700D/700E/1600 ohne Bitfehler (V21).

### Geändert
- Einstellungen in Reitern Station, Geräte und Dienste; unten „Speichern“ und „Abbrechen“ (Station: „Schließen“).
  „Dienste“ mit NTP, PSK Reporter und „Logeinträge live übertragen“ je Dienst (QRZ.com, Club Log, eQSL, LoTW, lokale
  Programme über UDP), jeweils einzeln wählbar.
- Qt-eigene Texte auf Deutsch („Abbrechen“ statt „Cancel“, Ja/Nein, Dateidialoge).
- Bandauswahl: Packet-Varianten als Baudrate (1200/300/9600 Bd).

### Behoben
- SSTV: VIS-Kopf wurde übersehen, wenn die Flanke vom Vorspann zum Startbit zwischen zwei Millisekunden-Fenster
  fiel (traf je nach Startversatz etwa jeden vierten Empfang).
- DATV-Test wartete nicht auf die Anzeige (wackelnder Test).

## [0.11.0] – 2026-11-26 – JS8, FT2, Regionen und Gastland, APRS, Airplane Scatter, Cabrillo

### Hinzugefügt
- **JS8 (JS8Call)**: eigener Arbeitsplatz mit Bandaktivität je Frequenz, Anrufliste, Verlauf und Eingabe mit
  Vorschau der Rahmen; Geschwindigkeiten Normal (15 s), Fast (10 s), Turbo (6 s) und Slow (30 s). Decoder und Encoder
  sind das Original `JS8.cpp` aus JS8Call (GPL-3.0) als `libjs8c`. Die Nachrichtenschicht (Varicode,
  Huffman/JSC-Kompression, Heartbeat, Compound-Rufzeichen, gerichtete Rahmen) ist nach Python übertragen und gegen
  das Original geprüft (alle 408 Bau- und 868 Entpackfälle gleich). Protokoll wie JS8Call: mehrteilige
  Nachrichten mit Prüfsumme, HB/CQ, @ALLCALL und Gruppen, Abfragen SNR?, GRID?, INFO?, STATUS?, HEARING?, AGN?, QUERY
  CALL mit AUTO-Antwort (ohne AUTO als Vorschlag im Eingabefeld), Heartbeat-Quittungen im Unterkanal 500 … 1000 Hz,
  Relais (>, *DE*), Postfach (MSG, MSG TO:, QUERY MSGS, QUERY MSG), Sperr- und Nur-Liste für die Automatik, Loggen.
  Gesendet wird erst nach „Senden freigeben“. JS8-Standardfrequenzen 160 m bis 2 m. Live geprüft (V17: 16/16).
  Bauen: `native/bauen.sh` (holt Eigen über `tools/js8_quellen.sh`; braucht FFTW und Boost).
- **FT2** (Decodium, IU8LMC): 3,75 s T/R, 4-GFSK mit 41,67 Hz Tonabstand (167 Hz), 77-Bit-Nachrichten wie FT8/FT4.
  Laut Decodium-Quelltext ist FT2 die FT4-Tonfolge mit halber Symboldauer; gesendet wird die FT4-Phase mit doppeltem
  Takt, dekodiert über den FT4-Decoder auf zeitlich gedehntem Audio (S/N, Frequenz und DT umgerechnet). Frequenzen
  aus Decodium 160 m bis 23 cm (1,25 m nur Region 2), ADIF MFSK/FT2, Log-Knopf und Auto Seq wie FT4. Live geprüft
  (V18: 15/15 Bänder).
- **IARU-Region** in den Einstellungen (automatisch aus dem Rufzeichen oder Region 1/2/3) und **Gastland**: mit Präfix
  (ON/DO6SJR, PD/…) gilt CEPT statt AFuV – Klasse A nach T/R 61-01, Klasse E nach ECC/REC (05)06 mit den
  Bändern und dem Bandplan der Region, Klasse N nur Empfang. Bandpläne Region 2 (IARU R2, September 2020) und
  Region 3 (Interim-Plan R3-004, 3.9.2019) mit Bandgrenzen der Regionen (z. B. 40 m bis 7,3 MHz, 70 cm 420–450 MHz
  in Region 2).
- **Bänder und Betriebsarten bearbeiten** (Menü HAM Operator Toolbox bzw. Einstellungen): Einträge der Bandauswahl
  hinzufügen, ändern, kopieren, entfernen; Filter nach Betriebsart. Jeder Eintrag wird geprüft: Betriebsart bekannt,
  Dial und Audiobereich ganz in einem Amateurfunkband (sonst nicht speicherbar), Bandplan und Genehmigungsklasse
  („nicht angeboten“, „nur Empfang“). Gespeichert in die eigene `baender.toml` (Sicherung `.bak`); gelöschte
  Vorlage-Einträge werden gemerkt (`entfernt`) und kommen mit neuen Vorlagen nicht zurück; Vorlage wiederherstellen.
- **APRS**: 2 m ISS (145,825 MHz), 10 m 29,250 MHz, Kurzwelle 300 Bd AFSK über SSB (40/30/20 m), 70 cm 432,500 MHz
  sendefähig (APRS-Kanal im DARC-Bandplan); länderspezifische Frequenzen (USA, Japan, Australien, Thailand, Tests
  OE/PA) nur im eigenen Land laut Rufzeichen, auch mit Präfix des Gastlands; Bandtabelle-Felder `laender` und
  `bandplan_ausnahme`.
- **Airplane Scatter** (Reiter auf 2 m, 70 cm, 23 cm und 13 cm bei FT8, FT4, FT2, Q65, MSK144, JT65, JT4;
  abschaltbar im Menü HAM Operator Toolbox), nach der Idee von AirScout: Flugzeuge aus ADS-B (freie Netzquelle adsb.lol, Umkreis
  um den Mittelpunkt der Strecke, und/oder eigener Empfänger über dump1090/readsb, SBS-Port 30003), Sichtbarkeit
  von beiden Stationen (4/3-Erdradius), Abstand zum Pfad, bistatischer Doppler, Vorhersage der Durchgänge für
  30 min mit Güte. Karte mit Strecke, Korridor und Flugzeugen, Liste der nächsten Durchgänge, Hinweiston 30 s vorher,
  Rotor folgt der Mitte oder dem Flugzeug (rotctld, Az/El).
- **23 cm: Q65-15A, Q65-30A und MSK144** für kurze Reflexionen. Live geprüft (V16).
- **EME-Echotest** (Reiter EME → Echo, wie WSJT-X „Echo“): Ton senden, eigenes Echo nach der Laufzeit aufnehmen,
  Spektren mitteln; S/N in 2500 Hz, Ablage, −3-dB-Breite gegen die Libration. Live geprüft (V15: 5/5 Zyklen).
- **Cabrillo-Export** (Logbuch → Cabrillo …): Cabrillo 3.0 für Contest-Logs aus Zeitraum (UTC) oder markierten
  QSOs; Austausch Locator, RST + Nummer, RST + Nummer + Locator, RST + Locator oder frei; Vorschau und Hinweise auf
  fehlende Angaben.
- **Blacklist und Wish-List direkt an der Station**: Rechtsklick in Band Activity, RX Frequency oder im Wasserfall
  → anrufen, Blacklist, Wish-List; Menü HAM Operator Toolbox → Blacklist und Wish-List … (⌘B).
- **MSK144: Periode 15 s oder 30 s frei wählbar** (T/R in der Kopfleiste, 30 s Standard).
- Knopf **„Log“** im Arbeitsplatz FT8/FT4/FT2/Q65/JT65/JT4/MSK144: QSO von Hand loggen, auch ohne 73.
- Abfrage beim Schließen von HAM Operator Toolbox (Hinweis, wenn gerade gesendet wird).

### Geändert
- Bandauswahl aufsteigend nach Frequenz, ohne doppelte Betriebsart („2 m“ statt „2 m PACKET“; Varianten nur bei
  mehreren Einträgen eines Bands).
- Betriebsarten nach Ähnlichkeit (FT2 und JS8 hinter FT8/FT4); „Packet“ heißt „APRS/Packet“.
- Einstellungen linksbündig; PSK Reporter mit eigener Zeile.

## [0.10.0] – 2026-11-25 – FreeDATA, FreeDV, Packet, Halbduplex, EME, Arbeitsplätze, Logbuch

### Hinzugefügt

#### Betriebsarten
- **Halbduplex an einem Gerät**: Sender und Empfänger dürfen dasselbe Gerät sein. Vor dem Senden pausiert der
  Empfang, danach läuft er auf derselben Frequenz weiter – für alle Sendewege. Der HackRF wird dabei sauber
  umgeschaltet (Ströme beenden, warten, schließen, frisch öffnen); der direkte Wechsel ließ im Test einen HackRF
  bis zum Neustecken hängen. Live geprüft (V14): FreeDATA-Dialog mit zwei Halbduplex-Stationen über Kabel, Ping,
  Nachricht mit 10-kB-Bild, Lesebestätigung, Antwort.
- **FreeDATA** (Protokoll 0.18, funkt mit Original-FreeDATA-Stationen): eigenes Modem über libcodec2 mit den
  Modi von FreeDATA (Signalisierung DATAC13, Bestätigung DATAC14, Daten DATAC4, OFDM-500, DATAC1, OFDM-2438),
  Rahmen byte-gleich mit dem Original, ARQ mit Geschwindigkeitsstufen, Ping, CQ/QRV, Bake, Stationsliste. Arbeitsplatz
  mit Chat je Gegenstation: ✓✓ zugestellt, blaue ✓✓ gelesen (Lesebestätigung zwischen HAM-Operator-Toolbox-Stationen),
  Anhänge, Bilder auf 640 Pixel als WebP verkleinert und als Vorschau. Senden nur mit „Senden freigeben“.
  Bandvorschläge 80/40/20/17/15/12/10 m in den 2,7-kHz-Segmenten. libcodec2 nach 1.2.0 nötig:
  `tools/codec2_bauen.sh` baut sie nach vendor/codec2. Live geprüft (V13: 9/9 Rahmen über Kabel).
- **Packet Radio** (AX.25, 1200 Bd AFSK nach Bell 202 über FM ±3 kHz), Reiter „Packet“: Monitor der Rahmen mit
  APRS-Auswertung (Position unkomprimiert/komprimiert, Nachricht, Bestätigung, Status), Positionen auf der Karte;
  Senden von UI-Rahmen (Text, APRS-Position aus dem Locator, Status, Nachricht) mit SSID, Ziel und Pfad;
  Positionsbake alle 10–120 min. Empfänger mit drei Entscheidern verschiedener Mark/Space-Gewichtung und
  Takt-PLL. Gegenprobe mit Direwolf in beide Richtungen; im Rauschtest von Direwolf (100 Rahmen) dekodiert
  HAM Operator Toolbox 37, Direwolf selbst 38. Bandtabelle (Version 12): 2 m APRS 144,800 MHz; ADIF-Modus PKT.
  Live über Kabel 10 von 10 Rahmen, Direwolf auf dem live demodulierten Audio ebenfalls 10 von 10 (V11).
- **FreeDV** (digitale Sprache) über libcodec2 (`brew install codec2`, LGPL-2.1, dynamisch geladen), Reiter
  „FreeDV“: Modi 700D, 700E und 1600 als USB um 1500 Hz. Empfang mit Wiedergabe, Synchronisation, SNR,
  Textkanal und Rauschsperre; Senden per Sprechtaste vom Mikrofon oder aus einer Audiodatei, Rufzeichen im
  Textkanal, Testrahmen zur Bitfehlermessung, höchstens 10 Minuten am Stück. Bandtabelle (Version 13): FreeDV
  auf 80/40/20/17/15/12/10 m (IARU-Aktivitätszentren für digitale Sprache, 40/20 m auf 7,177/14,236 MHz).
  Bandplan: neue Art „Sprechfunk“ (alle Betriebsarten und SSB-Segmente, nicht Digimode-Segmente). ADIF
  DIGITALVOICE/FREEDV. Der Starter fragt das Mikrofon mit Begründung an.
- **Arbeitsplatz CW (Bake)**: Wasserfall oben, darunter Bake senden (Kennung, Tempo, Träger, Durchgänge,
  Start/Stopp) und der Pegel an der RX-Frequenz groß mit Maximum und Verlauf über 5 Minuten – zum Ausrichten von
  Antennen. Vorher landete CW in der FT8-Bedienung mit Standardnachrichten.

#### Planung und Ausbreitung
- **EME-Reiter** bei Q65, JT65 und JT4 ab 6 m (abschaltbar im Menü HAM Operator Toolbox), Modell aus dem EME Explorer
  (eme-explorer.j-lab.io), Funktion für Funktion übertragen und gegen dessen JavaScript geprüft:
  - Betrieb: Mondstand, Entfernung, Phase, Laufzeit, Doppler (eigenes Echo und zur Gegenstation), Libration und
    Spreizung, Schwundperiode, Himmelstemperatur, Degradation, empfohlene Betriebsart, Marge und Erfolg je
    Durchgang, Urteil; Dekodierungen.
  - **Doppler-Nachführung** wählbar: aus / eigenes Echo (RX) / Gegenstation (RX und TX, voller Doppler);
    RX weich im Kanal, TX beim Senden.
  - Himmel: Rundblick auf den Mond zentriert mit Mondbahn ±6 h, Sonne, Milchstraße, galaktischem Zentrum, Keule.
  - Bilanz: Yagi-Gruppe oder Spiegel, Leistung, Kabel, LNA, Polarisation, Wolken, Horizont, Gegenstationsklasse;
    Streckendämpfung (Radargleichung), Airmass, Rauschen, Tsys, EIRP, SNR hier/dort, Schwelle, Schwund.
  - Fenster: Mondhöhe ±12 h mit Marge als Farbe, Mond bei der Gegenstation, Auf-/Untergang, bestes Fenster
    (12 h, Knopf für 24 h), DXCC-Gebiete mit Mond über dem Horizont.
  - Antenne/Sked: Azimut/Elevation, Rotor über rotctld mit Mondnachführung im einstellbaren Takt, Gegenstation
    per Locator mit Entfernung, Mondhöhe dort, gemeinsamem Fenster und Doppler; Periodenwahl.
  Stationsdaten werden gespeichert. Echotest folgt später.
- **Meteor-Scatter** (Reiter bei MSK144): Modell, Daten und Darstellung wie meteor-scatter.j-lab.io – Betrieb mit
  Ping-Zeitleiste, Himmel (Radianten, Spurenring, Apex, Mond, Sternbilder, Keule), Ströme mit 24-h-Vorschau,
  Antenne (Dichterose, Empfehlung quer zum Radianten, Yagi, Sektor 500–2200 km bzw. Sporadic-E 900–2300 km mit
  erreichbaren DXCC-Gebieten, Rotor über Hamlib rotctld), Sked (Entfernung, Richtungen, Mittelpunkt, Periode).
  Ströme, Länder und Sternbilder werden von der Microsite geladen und 30 Tage zwischengespeichert.
- **Sporadic-E-Reiter** bei FT8, FT4 und Q65 auf 10, 6, 4 und 2 m (abschaltbar im Menü HAM Operator Toolbox): Entfernung der
  gehörten Stationen über der Zeit (kurz, 1 Sprung bis ≈ 2350 km, 2 Sprünge), Richtung der Öffnung, Untergrenze für
  foEs je Empfang (Sekantengesetz, E-Schicht 110 km), daraus die höchste Frequenz für einen Sprung und welche Bänder
  gehen sollten; Tabelle „foEs nötig“ je Band; grobe Aussicht nach Saison und Tageszeit. Antenne mit Kompass
  (Stationen als Punkte, Öffnungsrichtung, Empfehlung), erreichbare DXCC-Gebiete im Sektor, optional Rotor über
  rotctld; Sked mit Entfernung und Bewertung für einen Sprung.
- **DXpeditionskalender** (Menü HAM Operator Toolbox → DXpeditionen …, ⌘D): angekündigte und laufende DXpeditionen aus
  NG3K ADXO (ng3k.com) und den Meldungen von DX-World (dx-world.net), nach Rufzeichen zusammengeführt und einen Tag
  zwischengespeichert. Zustand QRV/kommend/angekündigt, Suche, „nur QRV“, Häkchen bei schon geloggten Rufzeichen.
  Abweichende Frequenzen aus den Ankündigungen (z. B. „planned FT8 QRGs: 7056, 10131 …“, Fox/Hound) als Knöpfe:
  ein Klick stellt Betriebsart, Band und Dial ein. Dekodierte DXpeditionen werden in Band Activity und Wasserfall
  violett hervorgehoben und mit Ton gemeldet (je Rufzeichen höchstens alle 10 Minuten), solange sie auf Band und
  Betriebsart nicht im Log stehen; abschaltbar in der Filterleiste. Wasserfall-Beschriftungen zeigen jetzt auch die
  Farben für Wish-List, neues DXCC und gearbeitet.

#### Logbuch und Filter
- **Logbuch** (Menü HAM Operator Toolbox → Logbuch …, ⌘L, in jeder Betriebsart): alle QSOs mit Upload-Status, Suche, ADIF-Export
  (Auswahl oder alle sichtbaren) und -Import (ohne Doppel), Löschen. Upload-Status in den ADIF-Standardfeldern
  (QRZCOM_QSO_UPLOAD_STATUS, CLUBLOG_QSO_UPLOAD_STATUS, EQSL_QSL_SENT, LOTW_QSL_SENT, DCL_QSL_SENT samt Datum).
- **Logserver:** QRZ.com Logbook (API-Schlüssel), Club Log (Realtime mit Anwendungsschlüssel; nach Anmeldefehler
  abgeschaltet, damit Club Log die IP nicht sperrt), eQSL (POST, Zugangsdaten nicht in der URL), LoTW über das
  installierte TQSL; DCL als ADIF-Datei für den Upload auf dcl.darc.de (keine öffentliche Schnittstelle). Je Dienst
  „jedes neue QSO sofort hochladen“; Hochladen von Auswahl oder allen noch offenen QSOs im Logbuch.
- **Lokale Logprogramme:** WSJT-X-UDP-Protokoll (Heartbeat, QSO Logged, Logged ADIF; Log4OM, N1MM, GridTracker,
  JTAlert → Ham Radio Deluxe, DXKeeper) und ADIF über UDP (z. B. QSO-Weiterleitung des HRD Logbook).
- **Filter in Band Activity:** am UTC-Tag gearbeitet und auf Band/Betriebsart gearbeitet je markieren (grau),
  ausblenden oder zeigen; nur CQ; Mindest-SNR; neues DXCC hervorheben (blau). Blacklist (ausblenden, Anrufe an
  mich nie) und Wish-List (gold, Signalton, Statusmeldung) mit Rufzeichen/Mustern (VK0*, */P), dxcc:3D2 bzw.
  dxcc:Fiji und loc:JO. Gilt auch für die Beschriftungen im Wasserfall. DXCC-Zuordnung über die Länderdatei
  cty.dat (country-files.com), 30 Tage zwischengespeichert. Einstellungen werden gespeichert.

#### Oberfläche
- **Neue Bedienung der Kopfleiste** (zwei Zeilen): Betriebsart und Band als getrennte Auswahlen. Die Betriebsart
  fasst Varianten zusammen (Q65, JT65, JT4, MSK144, Olivia …), die Bandauswahl zeigt nur die Bänder dieser
  Betriebsart (mit Variante, „nur Empfang“, „exp.“); beim Wechsel der Betriebsart bleibt das Band, wenn möglich.
  DATV und ATV stehen in der Betriebsartauswahl (Frequenz im Reiter). Große Frequenzanzeige: Mausrad über einer
  Ziffer verstellt diese Stelle, Klick wählt die Stelle (↑/↓/←/→), Doppelklick oder Eingabetaste für die direkte
  Eingabe; Marken „EXPERIMENTELL“ und „NUR EMPFANG“, Hinweis des Bandeintrags daneben.
- **Arbeitsplatz je Betriebsart** statt eines wechselnden letzten Reiters: FT8/FT4/Q65/JT65/JT4/MSK144 mit
  Reitern links (Band Activity, Band Activity + Wasserfall, Wasserfall, Karte; bei MSK144 zusätzlich
  Meteor-Scatter) und dem QSO-Feld rechts; PSK/RTTY/Olivia, HELL, JTTY, FreeDV, SSTV und KG-STV mit Wasserfall
  oben und der Ansicht darunter; Packet mit Monitor und APRS-Karte; DATV und ATV ganzflächig. Trennlinien je
  Arbeitsplatz gemerkt (Einstellungen), sinnvolle Anfangsaufteilung.
- **Sendeleiste** unten für alle Betriebsarten: Halt Tx, Tune, Sendepegel, RX-/TX-Audio (nur wo sinnvoll), Pegel an
  RX, Sendezustand.
- Reiter je Betriebsart: Sichtbar sind immer Band Activity, Band Activity + Wasserfall, Wasserfall und Karte, dazu
  nur der Reiter der gewählten Betriebsart, der beim Wechsel geöffnet wird (FT8 & Co.: Band Activity +
  Wasserfall, sofern nicht schon ein allgemeiner Reiter offen ist).
- Reiter „Band Activity + Wasserfall“ an zweiter Stelle (Reihenfolge: Band Activity, Band Activity + Wasserfall,
  Wasserfall, Karte): Wasserfall oben, Liste unten, Trennlinie verschiebbar, keine Ansicht klappt auf null
  zusammen. Beide Ansichten gibt es nur einmal; sie wandern in den gewählten Reiter.
- Rufzeichen im Wasserfall: Dekodierte Stationen werden an ihrer Frequenz beschriftet (CQ grün, Anruf an mich
  rot) und wandern mit dem Wasserfall nach unten (Schmal- und Breitbandansicht).
- Doppelklick auf eine beschriftete Station im Wasserfall übernimmt sie wie in Band Activity (Gegenstation,
  RX-Frequenz, Anruf in der Gegenperiode).
- **Trennleisten** mit drei gut sichtbaren Griffpunkten statt des einzelnen Punkts.

### Behoben
- **Empfangskanal phasenstetig bei weicher Nachführung** (EME-Doppler, QO-100-Bakennachführung): die Phase
  sprang bei jeder Frequenzänderung, Q65 verlor das Signal. Gefunden im Live-Test V12.
- **EME-Senden mit Doppler-Rampe**: die Vorkorrektur gilt zur Mitte der Aussendung und läuft als Rampe mit; sonst
  käme bei der Gegenstation bis 0,8 Hz Drift je Durchgang an, die Q65-60A nicht verträgt.
- Packet: Bedienzeilen nutzen die Breite (Felder wachsen, Knöpfe in natürlicher Breite), Tabellenspalten nicht
  mehr zusammengequetscht; die Karte passt ihren Ausschnitt bei jeder Größenänderung neu ein (Doppelklick: zurück)
  und liegt nicht mehr bündig an der Fensterkante.
- Ansichten passten sich beim Öffnen nicht an: Der gespeicherte Reiter des FT8-Arbeitsplatzes holte sich beim
  Start den Wasserfall aus dem Arbeitsplatz der gespeicherten Betriebsart (z. B. FreeDV ohne Wasserfall); die Aufteilung
  wurde vor dem Auslegen des Fensters berechnet und das falsche Verhältnis gespeichert. Formulare stehen jetzt links
  und wachsen mit (macOS setzte sie zentriert und schmal); FreeDV zweispaltig (Empfang | Senden), der Wasserfall
  bekommt die übrige Höhe.
- Fenster wurde beim Wechsel der Betriebsart breiter als der Bildschirm: die Mindestbreite richtet sich jetzt nur
  nach dem sichtbaren Arbeitsplatz bzw. Reiter (vorher nach dem breitesten, z. B. dem HELL-Bild mit 1800 Pixeln);
  das HELL-Bild liegt in einem Rollbereich, lange Statusmeldungen und Hinweise verbreitern nicht mehr.
- Aufteilungen der Arbeitsplätze werden als Anteile gemerkt und bei jedem Wechsel der Betriebsart auf die aktuelle
  Größe umgerechnet; Ansichten mit festem Inhalt (FreeDV) bekommen ihre natürliche Höhe, der Wasserfall den Rest.
- FreeDV: Absturz beim Loslassen der Sprechtaste (Kanal wurde geschlossen, während der Sendefaden noch zugriff);
  jetzt erst Gerät stoppen, Zugriffe mit Sperre.
- Fenster öffnet maximiert und setzt die Aufteilungen passend zur Bildschirmgröße.

## [0.9.0] – 2026-11-24 – ATV, DATV-Empfang, Bandplan, Makros

### Hinzugefügt
- **ATV (analog)**, Reiter „ATV“:
  - AM-ATV nach PAL B/G in Farbe (Negativmodulation, Restseitenband, FM-Ton 5,5 MHz; 70 cm Bildträger
    434,250 MHz, belegt 6,85 MHz). Das FBAS wird mit 20 MS/s erzeugt und auf 10 MS/s dezimiert.
  - FM-ATV (PAL-FBAS, Ton-Unterträger 6,5 MHz, Hub ±2 MHz, belegt 17,9 MHz; 13 cm und 23 cm) mit
    Video-Preemphase nach CCIR 405-1 (625 Zeilen), im Reiter abschaltbar.
  - Quelle: Testbild, Standbild oder Video über ffmpeg mit eingeblendetem Rufzeichen; Ton aus der Videodatei,
    bei Testbild und Standbild ein 1-kHz-Ton (Preemphase 50 µs, ±50 kHz Hub).
  - Empfang in Echtzeit: Zeilen- und Bildsynchronisation, PAL-Farbdekoder (Burstphase, V-Schalter,
    Farbregelung, Verzögerungsleitung), Ton über FFT-Kanalwahl mit Deemphase und Wiedergabe über QtMultimedia;
    Farbe, Ton und Lautstärke im Reiter schaltbar. Vollbilder nur aus zeitlich benachbarten Halbbildern.
  - Live über Kabel: AM-ATV 434,25 MHz, FM-ATV 2340 und 1280 MHz in Farbe mit Ton, ohne verworfene Blöcke
    (Messprotokoll V8–V10, `werkzeuge/messung/atv_live.py`).
- **DATV-Empfang** im Reiter DATV mit Bild über ffmpeg, Kennzahlen und wahlweisem Mitschnitt des Transportstroms:
  - DVB-S (`dvbs_strom`): Taktnachführung ohne Symbolverlust, Neuakquise, Polarität über die Sync-Bytes,
    nicht korrigierbare Pakete mit Fehlerbit (TEI).
  - DVB-S2 (`dvbs2_strom`): Rahmenverfolgung mit Taktschlupf, Ablage über die Kopfphase; Anzeige der Rahmen
    mit LDPC-Erfolg.
  - DVB-T (`dvbt_strom`): Symbollage und Ablage aus dem Schutzintervall, Dauer- und Streupiloten.
  - Weiche Entscheidungen für DVB-S und DVB-T (rund 2 dB Gewinn), Reed-Solomon-Korrektur.
  - Live über Kabel ohne fehlerhaftes Paket: DVB-S 333 kS/s 1/2, 1 MS/s 2/3, 250 kS/s 7/8; DVB-S2 QPSK 1/2 und
    8PSK 2/3; DVB-T QPSK 1/2 und 16QAM 2/3 (Messprotokoll V5–V7).
- **C-Kern `native/datv`** (`libdatvc`, über `native/bauen.sh`): Viterbi, QPSK-PLL, Reed-Solomon (Korrektur und
  Kodierung), Vorstufe, LDPC Min-Sum, DVB-T-Zellauswertung, BCH, CRC-8. `werkzeuge/messung/datv_leistung.py`
  misst die Echtzeitfaktoren ohne Hardware; auf einem Raspberry Pi graut der Reiter DATV aus, was nicht in
  Echtzeit geht (`HAMTOOLBOX_RECHNER=pi4|pi5|voll`, vorläufig).
- **Sendefreigabe nach Genehmigungsklasse und Bandplan** (`geraete/bandplan.py`):
  - Bänder und höchste Bandbreite je Klasse A, E, N nach AFuV Anlage 1 (BGBl. 2024 I Nr. 175); Klasse in
    Einstellungen → Station (Vorgabe A).
  - Segmente des IARU-Region-1-Bandplans (KW und UKW bis 3 cm, Novi Sad 2020) mit Bandbreite und Art
    (Telegrafie, Digimodes, Bild, Fernsehen); Fernsehen braucht den Träger in einem ATV-/DATV-Segment, die Breite
    begrenzt die AFuV (FM-Fernsehen auf 23 cm bis 18 MHz).
  - Die Bandliste bietet nur Einträge an, die der Bandplan vorsieht; wo die eigene Klasse nicht senden darf,
    steht „nur Empfang“.
  - Contest-Modus (Menü, wird gespeichert): Segmentaufteilung nur als Empfehlung, z. B. Feld-Hell auf den
    Frequenzen des Feld Hell Club; Baken-, Relais-, FM- und Satelliten-Downlink-Segmente bleiben gesperrt.
  - Labor-Modus (Menü, nur bis zum Beenden): Senden nur über Kabel, Bandplan und Klasse entfallen, die
    Aussendung bleibt in einem Amateurfunkband.
- **Makros** bearbeitbar (PSK/RTTY/Olivia, HELL, JTTY): Dialog „Makros …“ für F1–F8, gespeichert in
  `makros.toml`. HELL hat jetzt ebenfalls F1–F8.
- **CQ-Schleife** (PSK/RTTY/Olivia, HELL): F1 wiederholt mit Pause und Höchstzahl; hält bei Stopp/Halt Tx und bei
  Textempfang, sobald jemand das eigene Rufzeichen sendet.
- Bandtabelle (Version 11): Feld-Hell auf 160, 80, 40, 30, 17, 12 m nach Bandplan (80/40 m in den Bereichen des
  DARC-Hell-Contests), 20/15/10/6 m auf den Frequenzen des Feld Hell Club (nur im Contest-Modus).

### Geändert
- Sendefreigabe: alle Amateurfunkbänder in Deutschland statt nur 13 cm und 6 cm; Bandgrenzen nach AFuV 2024
  (6 m 50,0–52,0 MHz, 9 cm 3400–3475 MHz). Die Prüfung von Signal, Spiegel und Filterbereich im Band bleibt.
- DATV-Prüfempfänger 20- bis 50-mal schneller (C-Kern), alle schneller als Echtzeit; DATV-Senden mit
  RS-Kodierung im C-Kern, DVB-T 16QAM jetzt 5× Echtzeit (vorher lief der Vorrat leer).
- SSTV: belegter Bereich 1000–2400 Hz über Dial (vorher 0–2400 Hz).
- Kalibrierung K4 der beiden HackRF (Sender +0,398 ppm, Empfänger +0,245 ppm).

### Behoben
- DATV und ATV: Die Sendefreigabe prüft die eigene Frequenz statt des Bandeintrags der Kopfleiste (vorher konnte
  „nur Empfang“ oder „experimentell“ des gewählten Bandes DATV blockieren).
- Unbenutzte Importe und Variablen entfernt.

## [0.8.0] – 2026-11-24 – PSK, RTTY, Olivia, Feld-Hell, KG-STV

### Hinzugefügt
- KG-STV (digitale Standbilder nach JJ0OBZ): eigene Umsetzung nach der übersetzten und nachgeprüften
  Protokollbeschreibung des Projekts multiplatform-KGSTV (G0ORX u. a.). 1200 Baud, MSK (1200/1800 Hz) oder
  4-FSK, Kopf mit Faltungscode K = 7, CRC-16/AUG-CCITT, Verwürfelung, Bild 320 × 240 in 300 JPEG-Kacheln
  (Standardtabellen, Skala wie im Original), Rufzeichen und Kurznachrichten. Empfänger: Sync-Suche,
  Frequenzablage aus der Sync-Folge, MSK über die Phasendifferenz je Symbol, 4-FSK kohärent mit
  Phasennachführung. Gegen sechs Aufnahmen des Originalprogramms geprüft: Text und je 300/300 Kacheln
  (MSK/4-FSK, mit und ohne Faltungscode). Reiter „KG-STV“ (Empfangsbild, Kurznachrichten, Senden von Bild
  oder Text), Bandtabelle Version 10 (SSTV-Frequenzen, QO-100 10489,625 MHz), `werkzeuge/kgstv_datei.py`
  (Aufnahme → PNG). Live: Messprotokoll T6.
- Feld-Hell (Hellschreiber): 2,5 Zeichen/s, 7 Spalten zu 14 Elementen (245 Elemente/s), getasteter Träger
  mit weichen Flanken; Zeichensatz 5 × 7 auf 11 Elementen wie fldigi. Reiter „HELL“ mit laufendem
  Empfangsbild (Doppeldruck), Sendezeile und Makros. Prüfleser `hell.lesen` für Tests und Messungen
  (fehlerfrei bis −10 dB). Bandtabelle Version 9 (80 m … 6 cm), ADIF MODE HELL. Live (Messprotokoll T5)
  12/12, Gegenprobe mit fldigi in beiden Richtungen bestanden.
- Olivia T/B (Töne 2…256, Bandbreite 125…2000 Hz; Bandtabelle 8/250, 16/500, 32/1000): Kodierung nach
  fldigi (`pj_mfsk.h`, GPL-3.0): 7-Bit-Zeichen als Walsh-Funktionen (Hadamard 64), Verwürfelung
  0xE257E6D0291574EC mit Versatz 13, Bitverteilung über 64 Symbole, Gray-Kodierung; Töne mit Fenster
  1 − cos über zwei Symbolabstände, ±90°-Phasensprünge. Empfänger: FFT im Viertelsymbolraster, weiche Bits,
  Hadamard-Dekodierung, Suche über 128 Blocklagen und ±4 Tonabstände mit Mittelung, Ausgabe erst bei
  deutlicher Synchronisation. Simulation: 8/250 bis −15 dB, 16/500 und 32/1000 bis −13 dB fehlerfrei.
  Reiter heißt jetzt „PSK/RTTY/Olivia“; Bandtabelle Version 8; ADIF MODE OLIVIA, SUBMODE „OLIVIA 8/250“.
  Live (Messprotokoll T3): 14 von 14 Bändern 80 m … 6 cm fehlerfrei.
- Gegenprobe Olivia mit fldigi 4.2.13 (Messprotokoll T4): fldigi liest unser 32/1000 und 8/250, wir lesen
  fldigis 8/250. Danach: drei Leerblöcke vor und zwei nach dem Text, erster Block wird nachgeholt.
- PSK31, PSK63 und PSK125 (BPSK nach G3PLX, Varicode aus SDRangel, GPL-3.0): Sendesignal mit
  Kosinus-Hüllkurve bei Phasensprüngen (PSK31 ≈ 60 Hz breit); Empfänger mit Symboltakt aus dem
  Amplitudenmaximum, AFC (Fang ±50 Hz über das Spektrum des quadrierten Signals, erkennt die Fehlrast bei
  ±Baud/2), Rauschsperre aus Phasengüte und Pegel. Simulation: PSK31 fehlerfrei bis −6 dB (S/N in 2,5 kHz).
- RTTY (Baudot/ITA2, 1,5 Stoppbits, Mark oben): 45,45 Bd/170 Hz, RTTY-50, RTTY-75, wählbare Shift
  („RTTY-50-425“); phasenstetige FSK mit weichen Tonwechseln; Empfänger mit ATC, UART mit Start-/Stoppbit-
  prüfung, Unshift on Space, AFC (Fang ±100 Hz über das Tonpaar, fein über die Phasendrehung der
  Tonfilter), Umkehren. Simulation: ≥ 95 % Zeichen bis −3 dB.
- Reiter „PSK/RTTY“: fortlaufender Empfangstext (eigene Aussendungen rot), Sendezeile, Makros F1–F8,
  Gegenstation per Doppelklick, Rapport, Loggen; Schalter Rauschsperre, AFC, Umkehren.
- Bandtabelle Version 7: PSK31 160 m … 3 cm und QO-100, RTTY 80 m … 3 cm und QO-100.
- ADIF: PSK31/63/125 als MODE PSK mit SUBMODE, RTTY als MODE RTTY.
- `werkzeuge/messung/klartext_live.py`: Live-Test mit zwei HackRF über die ganze Bandtabelle;
  `--nur-senden`/`--nur-empfangen` für Gegenproben mit anderen Programmen.
- Gegenprobe mit SDRangel (Messprotokoll T2): SDRangel dekodiert unser RTTY fehlerfrei (IQ-Datei);
  HAM Operator Toolbox dekodiert live das PSK31 von SDRangel fehlerfrei und dessen RTTY bis auf die
  Ziffernumschaltung nach Leerzeichen (SDRangel sendet kein neues FIGS).
- Schalter „Unshift on Space“ im Reiter PSK/RTTY (Vorgabe an): ausschalten für Gegenstationen, die nach
  einem Leerzeichen kein neues FIGS senden – Ziffern erscheinen sonst als Buchstaben („PPQ“ statt „001“).
  Live mit dem RTTY-Sender von SDRangel geprüft: mit Schalter aus „599 001 73“ richtig. `klartext_live.py --ohne-usos`.
  Live (Messprotokoll T1): 160 m … 13 cm fehlerfrei, 6 cm mit 100 Hz Geräteablage ohne erstes Wort.

### Geändert
- Sendeprüfung: belegter Bereich je Betriebsart (`betriebsarten.belegt`); PSK und RTTY werden auf ihre
  Mitte abgestimmt, nicht auf Ton 0.
- Kalibrierung neu (Messprotokoll K3): Empfänger …2f566163 +0,11 ppm, Sender …2e517453 +0,373 ppm.

### Behoben
- Hauptfenster: Beim Schließen werden die Einstellungen nur noch zurückgeschrieben, wenn sie aus der
  Datei geladen wurden. Ein mit übergebenen Einstellungen geöffnetes Fenster (Prüfskript) hatte am
  24.11.2026 die Einstellungsdatei mit Standardwerten überschrieben. Regressionstest ergänzt.
- SSTV: Der Decoder im Hauptfenster bekam seit dem Einbau von PSK/RTTY kein Audio mehr (Einrückungsfehler,
  lief nur bei aktivem PSK/RTTY-Empfänger). Regressionstest ergänzt.

## [0.7.0] – 2026-11-23 – MSK144, CW, SSTV, QO-100, DATV, Bandtabelle

### Hinzugefügt
- MSK144 (15 s) und MSK144-30 mit dem Original-Code aus WSJT-X (`genmsk_128_90`, Echtzeitdecoder
  `mskrtd`, 36 Dateien) als `libmskc` (`native/msk`); CRC-13 ohne Boost nachgebildet. Decoder im
  Halbblockraster wie WSJT-X, findet Pings ab ≈ 150 ms; Kurznachrichten (40 Bit). Audio wie WSJT-X:
  Ton 0 bei 1000 Hz.
- CW-Bake (Menü „CW-Bake …“): Kennung in Morse (5–40 WpM, weiche Flanken), danach Dauerträger, wiederholt
  bis Halt Tx; die Kennung muss das eigene Rufzeichen enthalten. Betriebsart „CW-<WpM>-<Träger s>“.
- Tune-Knopf wie in Minimal-FTx: Dauerträger 500 Hz unter der Dial-Frequenz (außerhalb des
  Digimode-Bereichs), höchstens 20 s, Halt Tx oder erneutes Drücken beendet ihn.
- Pegelanzeige „Pegel an RX“: S/N eines Trägers an der RX-Frequenz (50 Hz) mit Maximum, z. B. zum
  Ausrichten von Antennen auf eine Bake.
- SSTV (Phase 6): Reiter „SSTV“ mit Live-Bildaufbau, Galerie (PNG im Aufnahmeordner) und Senden eines
  Bildes (Rufzeichen und Text werden eingeblendet). Decoder und Moduszeiten aus KV4P Desk (VIS-Erkennung,
  Schrägkorrektur; Robot36/72, Martin M1/M2, Scottie S1/S2/DX, PD50–PD290), Encoder PySSTV (MIT).
  Gesendet wird als Phasenverlauf (SSTV ist ein FM-Ton, in SSB konstante Hüllkurve). Automatische
  Frequenzkorrektur: Ablage bis ±250 Hz am VIS-Vorspann gemessen und abgezogen.
- QO-100 (Phase 7): Bakennachführung (`dsp/bake`) misst die mittlere Bake (BPSK 400 Bit/s, 10489,750 MHz)
  über Quadrieren auf < 1 Hz, Suchbereich ±25 kHz, rastet nach zwei übereinstimmenden Messungen ein;
  Schalter „Bake“ im Wasserfall führt die Korrektur weich nach (ohne Neuabstimmen). Einträge mit LNB
  (9750 MHz), Uplink-Versatz 8089,5 MHz (Senden auf 2400,xxx MHz über das zweite Gerät) und Bake.
- DATV (Phase 8): Reiter „DATV“ (Signalmitte, Symbolrate 125 kS/s … 2 MS/s, Coderate, Testbild oder
  Videodatei); ffmpeg → H.264/MP2 als MPEG-TS mit fester Rate, Rufzeichen eingeblendet und als Dienstname.
  - DVB-S (EN 300 421): Energieverwischung, RS(204,188), Forney-Verschachtelung, Faltungscode K = 7 mit
    Punktierung 1/2 … 7/8, QPSK, RRC α = 0,35; ≈ 6-fache Echtzeit bei 333 kS/s.
  - DVB-S2 (EN 302 307-1, CCM, ein Transportstrom): QPSK 1/4 … 9/10, 8PSK 3/5 … 9/10, Kurz- und
    Normalrahmen, Piloten wählbar; BCH, LDPC über die Tabellen der Norm (aus GNU Radio gr-dtv,
    GPL-3.0), PL-Rahmen mit π/2-BPSK-Kopf und Gold-Verwürfelung; ≈ 8-fache Echtzeit.
  - DVB-T (EN 300 744, 2k, nicht hierarchisch): QPSK/16QAM/64QAM, Coderaten 1/2 … 7/8, Schutzintervalle
    1/4 … 1/32, Streu-/Dauer-/TPS-Piloten; 2-MHz-Kanal im DATV-Reiter.
  - Prüfempfänger für Aufnahmen (DVB-S, DVB-S2 mit LDPC Min-Sum, DVB-T mit Kanalschätzung).
  - Live über Kabel: DVB-S, DVB-S2 QPSK 1/2 kurz 119/119 Rahmen, 8PSK 2/3 normal 45/45, DVB-T QPSK und
    16QAM fehlerfrei. Gegenprobe mit fremden Empfängern bestanden: SDRangel (DVB-S, DVB-S2) und
    GNU Radio gr-dtv (DVB-T, 0 Pakete mit Fehlermarke).
- Bandtabelle (Version 6) mit allen Betriebsarten auf den üblichen Frequenzen von 160 m bis 3 cm
  (Grundlage: WSJT-X-Frequenzliste, Region 1; Einträge außerhalb der deutschen Bandgrenzen weggelassen):
  FT8, FT4, JT65, JT4, Q65, MSK144, JTTY, CW, SSTV, 3 cm terrestrisch und QO-100. Neue Felder
  `sende_versatz_mhz` (Duplex/Satellit) und `bake_mhz`. Eine vorhandene Benutzertabelle wird um neue
  Einträge ergänzt, eigene Änderungen bleiben.
- `sicherheit.AMATEURBAENDER` (Deutschland, alle Klassen) und `empfangsmitte`: Die Empfängermitte bleibt
  im Amateurband der Dial-Frequenz, auch auf schmalen Bändern (60 m, 30 m, 160 m).
- Kabeltest-Freigabe (`kabeltest=True`, nur Messskripte): Senden über Kabel auf allen Amateurbändern;
  die Sendeprüfung der App (Genehmigung, Filterbereich) bleibt unverändert.
- Live-Testwerkzeuge für zwei HackRF One (`werkzeuge/messung/`): `slot_live.py` (ganze Bandtabelle),
  `jtty_live.py`, `cw_live.py`, `sstv_live.py`, `qo100_live.py`, `datv_live.py`, `durchlass.py`
  (Dämpfungsglieder), `dvbt_gegenprobe_gnuradio.py`. Ergebnisse in `docs/messprotokoll-zwei-hackrf.md`.

### Geändert
- HackRF: Sendefilter nach belegtem Bereich (kleinste Stufe ≥ Signal samt Ablage, mindestens 1,75 MHz).
- CW auf 13 cm bei 2320,100 MHz, damit der Filterbereich im Band liegt.

### Behoben
- JT65/JT4: nur echte Dekodierungen übernehmen (ft ≥ 1, Tiefensuche ab Güte 3), überlappende schwächere
  verwerfen, Lücken im Mitschnitt mit Rauschen füllen – behebt die im Live-Test wandernde Frequenz
  (994 → 312 Hz) und Fehltreffer.
- Bauen: native Bibliotheken werden neu angelegt statt überschrieben (macOS beendet sonst laufende
  Prozesse mit SIGKILL wegen ungültiger Signatur).
- Kabeltest auf 60 m: Sendemitte mit 4 bzw. 2 kHz Abstand, wenn das Band für 8 kHz zu schmal ist.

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
