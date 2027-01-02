# Offene Punkte HAM Operator Toolbox

Verbindliche Liste der Wünsche und offenen Arbeiten (Stand 25.11.2026). Erledigtes wird hier abgehakt, nicht
gelöscht, bis es im Changelog steht.

## Gerade in Arbeit (25.11.2026)
- [x] Bandnamen ohne doppelte Betriebsart („2 m PACKET“ → „2 m“; Variante nur bei mehreren Einträgen, z. B. „60A“)
- [x] MSK144: Periode 15 s oder 30 s frei wählbar (T/R-Auswahl in der Kopfleiste, 30 s Standard, gilt auf jedem Band)
- [x] APRS weitere Bänder: 70 cm 432,500 MHz (nur Empfang – FM-Signal reicht ins Bakensegment), 2 m ISS 145,825 MHz
      (Kurzwellen-APRS 300 Bd SSB fehlt: andere Modulation)
- [x] Tests und Commit dieser drei Punkte
- [x] **Blacklist sichtbar machen** (Nutzer: „gut versteckt ist doof“): Rechtsklick auf Station (Band Activity,
      RX-Frequenz, Wasserfall) → anrufen / Blacklist / Wish-List; Menü HAM Operator Toolbox → Blacklist und Wish-List … (⌘B);
      Knopf „Blacklist / Wish-List …“. „Heute gearbeitet“ bleibt grau markiert (Nutzer: okay).
- [x] Filterleiste in den Klartext-Arbeitsplätzen geprüft: keine Stationsliste zum Ausblenden → stattdessen Markierung im
      Empfangstext (gearbeitet grau, Blacklist durchgestrichen, Wish-List grün) und Rechtsklick für die Listen

## Als Nächstes (vom Nutzer genannt)
- [x] **Profile** (Nutzer 26.11.): Ausrüstungsprofile (Anlage/Rig, Antenne, Leistung …) und Stations-/Benutzerprofile
      für mehrere Rufzeichen (Rufzeichen, Locator, Klasse, DOK, Logdatei) – umschaltbar wie bei WSJT-X
      – Entscheidung: eigenes Log und eigene Logserver-Zugänge je Rufzeichen; Umschalten nur über das Menü
- [x] **Profile neu** (Nutzer 26.11.: „nicht inhaltlich änderbar, Benutzer und Ausrüstung nicht kombinierbar –
      für Clubstationen unbrauchbar“): Benutzer (Operator) + Station (eigen/Club, Log, Zugänge) + Ausrüstung,
      kombiniert zu Konfigurationen; Editor mit allen Feldern; Umschalten im Menü und in der Fußleiste; engere
      Klasse von Benutzer und Station; ADIF OPERATOR neben STATION_CALLSIGN
      – Nutzer 26.11.: „Neu anlegen geht nicht, es wird alles kaputt geändert“ → behoben: Knopf „Neu“ brach ab;
        Umbenennen/Löschen schrieb alte Formularwerte zurück; Löschen fragt nach; Benutzer ohne Gastland-Präfix
      – Nutzer 26.11.: „OK schließt den Dialog – klicke mich tot“ → Änderungen gelten sofort, Dialog bleibt offen
      – Nutzer 26.11.: „Eingabe hängt, kein Cancel, Zusammenstellung falsch angezeigt“ → Kopie mit „Speichern“
        (bleibt offen) und „Abbrechen“; kein Anwenden beim Tippen; Listen und Auswahl mit Name und Rufzeichen
      – Nutzer 26.11.: Einstieg über Einstellungen → Station soll die Profilansicht sein (nicht die Formulare)
- [x] **Einstellungen „Dienste“ neu ordnen** (Nutzer): PSK Reporter gut sichtbar, dazu Auswahl „Logeinträge live
      übertragen“ je Dienst (QRZ, Club Log, eQSL, LoTW, DCL, UDP) – alles einzeln wählbar
- [x] Wichtige Angaben der aktiven Konfiguration in der Fußleiste (Station, Locator, Klasse, Region, Ausrüstung, Log)
- [x] **Knopf „Log“** (FT8, FT4, Q65, JT65, JT4, MSK144): QSO von Hand loggen, auch ohne 73 (FT2 mit FT2)
- [x] **FT2 (Decodium)**: FT4-Tonfolge mit halber Symboldauer (3,75 s, 167 Hz), Dekodierung über FT4 (gedehnt),
      Frequenzen aus Decodium; Empfindlichkeit mit diesem Decoder ≈ −12,5 dB (FT4 −15); live geprüft (V18, 15/15)
- [x] **APRS-Frequenzen vollständig** (Wikipedia): 10 m 29,250 FM; Kurzwelle 300 Bd SSB 40/30/20 m; 70 cm 432,500
      sendefähig (Kanal im DARC-Bandplan) – in Arbeit 26.11.; LoRa-APRS 433,775 MHz (eigene Modulation) später
- [x] **Bandauswahl aufsteigend nach Frequenz** sortieren – in Arbeit 26.11.
- [x] **Betriebsarten-Auswahl nach Ähnlichkeit** (JS8 hinter FT8/FT4 statt am Ende) – in Arbeit 26.11.
- [x] **Länderspezifische Frequenzen nur im eigenen Land** (laut Rufzeichen), internationale immer – in Arbeit 26.11.
- [x] **PSK Reporter in den Einstellungen leichter auffindbar** – in Arbeit 26.11.
- [x] **IARU-Region (1, 2, 3) in den Einstellungen wählbar** (automatisch aus dem Rufzeichen); Bandgrenzen der
      Regionen 2/3 für die Abstimmung
- [x] **Bandpläne IARU Region 2 und 3** hinterlegt (R2 Sept. 2020, R3 Interim R3-004 vom 3.9.2019), Senden dort frei
- [x] **MSK144: Auswahl 15 s / 30 s** – vorhanden („T/R 30 s“ neben Band, seit 4b58493); App neu starten
- [x] **Rufzeichen mit Präfix (ON/, PD/ …)**: Gastland → CEPT (A: T/R 61-01, E: ECC/REC (05)06, N: nur Empfang),
      Bänder und Bandplan der Region statt AFuV; Suffix (/P, /M) ändert nichts
- [x] Landesregeln der Gastländer: Rechte nach T/R 61-01 / ECC/REC (05)06, Bänder je Klasse aus der DARC-CEPT-Länderliste
      (66 Länder, Stand 26.11.2026; `werkzeuge/gastland_daten.py`) – bei neuer Liste neu erzeugen
- [x] **Betriebsart „Packet“ umbenennen in „APRS/Packet“**
- [x] **Bestätigungsabfrage beim Schließen der App**
- [x] SSTV- und DATV-Dateisenken-Test wackelten: SSTV-VIS-Flanke zwischen zwei ms-Fenstern übersehen (Decoder
      behoben), DATV-Test prüfte die Anzeige vor dem Takt (Test wartet jetzt)
- [x] **Cabrillo-Export** für Contest-Logs (Logbuch → Cabrillo …, Cabrillo 3.0, Austauschformate, Vorschau)
- [x] **Contest-Austausch beim QSO erfassen** – erledigt 26.11.: Logdialog STX/SRX/DOK/frei, laufende Nummer,
      eigener DOK (MY_DARC_DOK) in den Einstellungen; Contestnachrichten EU VHF und WW Digi mit Auto Seq
- [x] **ADIF vollständiger** (Nutzer): Ausbreitung (PROP_MODE: SAT, EME, MS, AS, ES …), Satellit (SAT_NAME,
      SAT_MODE, FREQ_RX/BAND_RX; QO-100 automatisch), weitere Felder erhalten statt verwerfen – erledigt 26.11.;
      Nutzer: „auch weitere relevante Felder, auch für EME und Scatter“ → PROP_MODE nach Reiter (EME, MS, AS, ES, SAT),
      MS_SHOWER/NR_BURSTS/NR_PINGS, ANT_AZ/ANT_EL, DISTANCE, DXCC/COUNTRY/CONT/CQZ/ITUZ, MY_RIG/MY_ANTENNA,
      NAME/QTH/NOTES, freie Zusatzfelder
- [x] **JS8** (JS8Call) als neue Betriebsart (live geprüft, V17: 16/16) – Entscheidungen 25.11.: Original-Decoder JS8.cpp (JS8Call, GPL-3) nativ
      als libjs8c, Nachrichtenschicht (varicode) nach Python; Submodi Normal, Fast, Turbo, Slow; Umfang vollständig
      (HB/CQ, Gerichtete, @ALLCALL, Abfragen mit Auto-Antwort, Relais, MSG-Postfach, Gruppen); alle JS8-Standard-
      frequenzen 160 m–10 m, 6 m 50,318, 2 m 144,178
- [x] **Liste der Band-/Betriebsart-Kombinationen in den Einstellungen erweiterbar** (Menü HAM Operator Toolbox → Bänder und
      Betriebsarten …, auch aus den Einstellungen) (Hinzufügen, Ändern, Entfernen
      mit Prüfung gegen Bandplan und Klasse; heute nur über `baender.toml`)

## Später
- Reihenfolge (Nutzer 01.01.2027): Die neuen Funktionen gehören mit in die Beta, nicht nur Fehlerbehebungen
- [x] JS8: Mehrfachdekodierung aller Geschwindigkeiten gleichzeitig (Haken „alle dekodieren“)
- [x] JS8: Spots an PSK Reporter (wie JS8Call, mit eingeschaltetem PSK Reporter)
- [x] JS8: @APRSIS-Meldungen an APRS-IS weiterleiten (Nutzer 27.11.) – gemeinsamer APRS-IS-Anschluss, auch
      Empfangs-iGate für Packet/APRS; Passcode aus dem Rufzeichen. Echt geprüft 27.11.: Anmeldung an rotate.aprs2.net
      „verified“, Statusmeldung DO6SJR>APZHOT über einen zweiten Server wiedergefunden (qAC); iGate (LoRa) und JS8 @APRSIS GRID mit je einer
      Positionsmeldung über Kabel → APRS-IS geprüft (V27)
- [x] LoRa APRS (Nutzer 27.11.) – Variante von APRS/Packet, live V26 6/6 über Kabel
- [ ] LoRa APRS: Gegenprobe mit einem echten LoRa-Chip (Gerät noch offen; MeshX kann kein LoRa), 433,775 MHz
      über Kabel, beide Richtungen – bestätigt Weißung, Bitreihenfolge und CRC; bis dahin Annahmen in `modi/lora/conventions.py`
- [x] **WSPR, FST4W, FST4** (Nutzer 26.11.) – live V22 4/4
- [x] **M17** (Nutzer 26.11.) – live V23 (2 m und 70 cm, alle Sprachrahmen bitgenau)
- [x] **DX-Cluster** (Nutzer 27.11.) – Spots im Fenster, Bewertung, Abstimmen per Doppelklick
- [x] **Hörbetrieb SSB/FM/AM** (Nutzer 27.11.) – USB/LSB/AM/FM, Filter, Lautstärke, Rauschsperre, AGC; nur Empfang, Dial im Band
- [x] **CW lesen** (27.11.) – Kern aus KV4P-HT, live V25 auf 40 m und 2 m mit 12/25/40 WpM
- [x] **Rotorsteuerung** (Nutzer 27.11.) – Einstellungen → Geräte, Fenster, Rechtsklick überall, ↻, „folgt dem QSO“;
      gemeinsame Verbindung auch für EME/AS/Meteor. Nur gegen nachgebauten rotctld geprüft (Nutzer hat keinen Rotor)
- [x] **Oberfläche komplett auf Englisch** (Nutzer 27.11., ersetzt die Mehrsprachigkeit): weniger Aufwand, weniger
      fehleranfällig, manche Begriffe auf Englisch verständlicher, einfacher im Benutzersupport. Vor der
      Veröffentlichung auf GitHub erledigen. – Erledigt 27.11.: alles Sichtbare, Log-Ausgaben, Bandtabelle, README und
      CHANGELOG; Code-Namen, Kommentare und interne Doku bleiben Deutsch.
- [x] **CAT-Transceiver** – ausdrücklich zuletzt; Nutzer 30.11.: jetzt beginnen, Test mit Xiegu X6200. Erledigt 01.12.
      für den X6200 (alle Teilpunkte unten); andere Transceiver über Hamlib grundsätzlich möglich, aber nicht geprüft
      – [x] Grundlage: `geraete/cat.py` (rigctld, USB-Audio ↔ I/Q, PTT per CAT), Dialog unter Einstellungen → Geräte,
        geprüft gegen nachgebauten rigctld und nachgebaute Soundkarte (FT8 über CAT gesendet und wieder dekodiert)
      – [x] X6200 angeschlossen (30.11.): nur USB-C → USB-A geht (C → C direkt am Mac nicht); hinter einem Hub
        CH342 „USB Dual_Serial“ (zwei Ports, CAT auf dem zweiten: /dev/cu.usbmodem…13, 19200 Bd, Hamlib 3091)
        und C-Media „USB Audio Device“ (48 kHz). CAT lesend und Empfangsweg geprüft (ohne Senden)
      – [x] Live über Kabel mit Dämpfung (50 dB): X6200 ↔ HackRF mit FT8, Messskript (V28) und in der App (V29)
      – [x] Sendezeitpunkt über die Soundkarte genau bestimmen (DT schwankte −0,4 … +0,1 s, V29): Ausrichtung nach
        DAC-Zeit wie in Minimal-FTx, PTT 1 s vor dem Signal; Sendeverzug-Vorgabe 0 – live nachmessen
      – [x] FT4, PSK31, RTTY über den X6200 in beide Richtungen (V30); X6200 bricht ohne CAT-Verkehr nach ≈ 10 s ab →
        Treiber fragt beim Senden alle 0,5 s den Sendezustand ab
      – [x] JS8 und CW über den X6200 in beide Richtungen; FreeDV X6200 → HackRF ✓ (V30)
      – [x] FreeDV-Empfang über den X6200: lag am zu schwachen HackRF-Signal (TX-VGA 0); mit TX-VGA 30 BER 0
      – [x] Pegelwarnung im Empfang über CAT und S-Meter in der Statuszeile (am X6200: „X6200 S6 (−21 dB)“)
      – [x] Frequenz am Gerät mitführen (Drehknopf → HAM Operator Toolbox, Bandwechsel auf den Eintrag der Betriebsart, außerhalb
        der Bänder Empfang angehalten) – am X6200 geprüft: 21,074 → 21,076 MHz, Bandwechsel auf 20 m FT8
      – [x] Hörbetrieb USB/LSB/AM/FM über CAT: Transceiver demoduliert selbst, HAM Operator Toolbox reicht das Audio durch; am X6200
        geprüft (meldet LSB/USB 2100 Hz, AM 6600 Hz, FM 12000 Hz – rundet auf eigene Filterstufen)
      – [–] FM-Betriebsarten über den Audioweg (Packet FM, M17): für den X6200 nicht nötig – er kann nur KW + 6 m
        (Nutzer 01.12.; Hamlib nennt fälschlich auch 2 m/70 cm). Erst bei einem Transceiver mit 2 m/70 cm wieder aufgreifen
      – [x] Packet 300 Bd (KW-APRS) über den X6200 live in beide Richtungen ✓; beim Senden ALC 0,0, SWR 1,0 (plausibel
        am Dämpfungsglied, aber nicht von festen Werten zu unterscheiden)
      – [x] Senden ohne vorherigen Empfang: Aussendung, FreeDV, FreeDATA und EME-Echo geben dem Treiber die Dial des
        Bandeintrags vor (`dial_vorschlagen`); er nimmt sie, wenn das Signal in den Audiobereich passt
- [x] **Rain Scatter 3 cm** – experimentell: Reiter bei Q65/CW auf 3 cm (Nutzer 26.11.: „sofort einbauen“), PROP_MODE RS;
      Richtungen beider
      Stationen zur Regenzelle (4/3-Erde), Streuwinkel, Pegel und S/N grob (bistatische Radargleichung); Zelle liest
      man aus der DWD-Radarkarte im Reiter (Klick: Zelle und dBZ) oder gibt sie ein (Nutzer 26.11.: Regenkarte zur
      Orientierung). Außerhalb des DWD-Gebiets RainViewer (weltweit, ohne dBZ). Offen: 3-cm-Hardware
- [x] **Karten auch für Tropo, MUF und Aurora** (Nutzer 15.12.2026, vorgemerkt): wie die vorhandenen Karten bei den
      Ausbreitungswerkzeugen. Vorher klären: Datenquellen samt Nutzungsbedingungen (Ideen, ungeprüft: Aurora
      NOAA SWPC, MUF KC2G, Tropo aus Wettermodelldaten) und bei welchen Bändern/Betriebsarten der Reiter erscheint
      Fertig 01.01.2027 (Reiter „Propagation“, dienste/ausbreitung.py). Tropo: Open-Meteo (CC BY 4.0, nur
      nichtkommerziell frei, höchstens alle 3 h geladen, Standort auf ganze Grad gerundet). MUF: selbst gerechnet aus
      NOAA GloTEC; Aurora: NOAA OVATION + Kp (beide gemeinfrei). KC2G nicht benutzt (keine Erlaubnis angegeben), GIRO
      nicht (Weitergabe nur an Kontoinhaber). Offen: Vergleich der Tropo- und MUF-Werte mit echten Öffnungen.
      In den übrigen Betriebsarten als Fenster über das Menü „Propagation maps …“ (01.01.2027)
- [x] **Handfunkgeräte über DigiRig (auch Lite) und AIOC** (01.01.2027, geraete/handfunk.py): Packet 1200 Bd/APRS und SSTV
      senden und empfangen, FM hören. Nur mit Nachbildungen getestet. Offen: Test mit echtem Adapter und Gerät
      (Sendetaste je Adapter, Pegel, Vorlauf); 9600 Bd und M17 gesperrt. Ursprüngliche Notiz:
      Vorher klären: PTT je Adapter (ungeprüft: serielle RTS/DTR-Leitung oder CM108-GPIO), welche Betriebsarten über
      den Mikrofon-/Lautsprecheranschluss gehen (Packet/APRS 1200 Bd, FM-SSTV …; 9600 Bd und M17 fraglich),
      Bandgrenzen ohne Frequenzrückmeldung, Adapter und Gerät zum Testen
- [x] **Reihenfolge (Nutzer 01.01.2027), abgearbeitet:** nach den Handfunkgeräten ARDOP, LQ8, Bandgrenzen weiterer Länder; XARA zurückgestellt
- [x] **ARDOP** (01.01.2027): Modem ardopcf als Hilfsprogramm `hamtoolbox-ardop` (native/ardop, ohne Soundkarte und ohne
      Netzwerkports), Arbeitsplatz mit Verbindung, Rundruf, Ping, Schnittstelle für Pat (nur 127.0.0.1).
      Offen: Livetest mit zwei HackRF über Kabel, Test mit Pat
- [x] **Bandgrenzen weiterer Länder** (01.01.2027): `geraete/landesklassen.py` – nationale Klassen für USA, Kanada,
      Australien, Japan, UK im eigenen Land (statt Gast mit A/E/N); übrige Länder: Bänder der DARC-Länderliste. Offen:
  - [x] UK gegen das Ofcom-Heft OFW611 (21.02.2024, Kopie bei wiki.oarc.uk) geprüft (01.01.2027): Foundation auf 5,7 GHz
        ergänzt, 24,05–24,15 GHz gesperrt. 431–432 MHz im Umkreis von 100 km um London wird anhand des Locators gesperrt
  - [x] Japan je Abschnitt nach der Bekanntmachung 80/2023, Fassung Juli 2025 (01.01.2027); Satelliten-, EME- und
        Relaisabschnitte nur als Hinweis
  - [x] Japanische Frequenzen (01.01.2027): FT8/FT4 auf 144,460, 430,510 und 1296,600 MHz, APRS 1200 Bd auf 144,660
        (war falsch 144,640), 9600 Bd auf 144,640. Offen: andere schmale Betriebsarten auf 70 cm (JT65, MSK144, RTTY,
        SSTV …), dafür keine ausreichend belegte Frequenz (am 01.01.2027 erneut gesucht, auch JARL und Ministerium: nichts); JARL bittet um FT8 auf 7,030–7,037 statt 7,041 MHz
  - [x] Leistungsgrenzen je Band und Klasse (01.01.2027): `geraete/leistungsgrenzen.py`, Anzeige neben der Frequenz, rot bei
        höherer bekannter Leistung (Ausrüstungsprofil bzw. Messprotokoll), keine Sperre. DE, USA,
        Kanada, Australien, UK, Japan nach Landesrecht; alle anderen Länder und Gäste nach der CEPT-Länderliste des DARC
        (im Zweifelsfall maßgeblich, Nutzer 01.01.2027; neu einlesen mit `werkzeuge/gastland_daten.py`); auch im EME-Reiter
        und bei DATV/ATV. OE, HB, F, PA gegen die amtlichen Texte geprüft, gleich bis auf PA 6 m (Liste 120 W bis 50,050 MHz,
        Staatscourant 2024/18998 bis 50,5 MHz; es gilt die Liste). Schreibfehler der Liste, diese Zeilen fehlen in der App:
        Kroatien 6 m, Nordmazedonien 144,035–141,150 MHz, Russland 1,298–1,296994 GHz. Zonen mit 50 W auf 70 cm/33 cm in den USA nur als Hinweis
- [x] **LQ8** (01.01.2027): lq_lib (MIT, native/lq) mit eigenem Aufsatz für Frequenz, Zeit und S/N; QSO in vier
      Aussendungen, 40–10 m, Logdienste nach lq8.org. Töne gleich den 49 Referenznachrichten, Schwelle im Rauschen −21 dB.
      Offen: Livetest mit zwei HackRF über Kabel, Gegenprobe mit qFT8 (auch Startlage 0,5 s – Annahme);
      LQ4/LQ2/LQ16 kann die Bibliothek auch, nicht eingebaut. ADIF-Liste beobachten (dann MFSK/LQ8 überall)
- [ ] **XARA (VARA)** – vom Nutzer zurückgestellt (01.01.2027); ARDOP und LQ8 sind fertig (siehe oben). XARA: offenes, laut
      Projekt VARA-kompatibles Modem (HF/FM), Fork github.com/NR5P/xara (MIT, Rust); VARA selbst ist nicht offen.
      Vorher klären: Rechtslage und ob es mit künftigen VARA-Versionen kompatibel bleibt
- [x] Wasserfall: Rufzeichen dicht beieinander liegender Stationen überlagern sich nicht mehr (01.01.2027): sie rücken
      bis zu fünf Zeilen nach unten, ohne Platz fallen ältere und unwichtigere weg
- [x] Reiterleiste im Arbeitsplatz FT8 & Co. bricht um statt Reiter hinter Pfeilen zu verstecken (01.01.2027, Nutzer:
      „Warum noch offen?“); dabei in der echten Mac-Darstellung gestauchte Felder behoben (CW-Bake, FreeDATA, EME, Dialoge).
      Windows und Linux nicht angesehen; PSK31, Hell und Packet brauchen auf dem Mac rund 830 Pixel Fensterhöhe
- [x] EME-Reiter erzwang rund 1640 Pixel Fensterbreite, sonst abgeschnittene Texte (01.01.2027): Seiten ordnen sich um,
      Fenster bis 1133 Pixel möglich
- [x] Airplane Scatter (1452) und Wasserfall (1314 Pixel) erzwangen ebenfalls Fensterbreite (01.01.2027): Bedienzeile
      bricht um (`ui/umbruch.py`), beide kommen mit rund 1000 Pixeln aus
- [x] Meteor-Scatter (1677), Sporadic-E (1472) und Rain Scatter (1425 Pixel) ebenso angepasst (01.01.2027): höchstens
      1049 Pixel nötig
- [x] Statuszeile unten (01.01.2027): lange Texte brechen um (`ui/statuszeile.py`, bis fünf Zeilen)
- [x] APRS: automatische Bestätigungen (ack) und Wiederholen eigener Nachrichten bis zur Bestätigung (Haken)
- [x] Packet Radio 9600 Bd G3RUH (70 cm, Breitkanal 48 kS/s) – live V19 10/10, Direwolf-Gegenprobe beidseitig
- [x] Packet Radio: verbindungsorientierter Betrieb (AX.25 2.0, Terminal im Packet-Arbeitsplatz) – live V20 mit 1200 und 9600 Bd
- [x] QSO-Bereich mit Logbuch in den Klartext-Arbeitsplätzen (PSK, RTTY, Olivia, HELL): Gegenstation, Name, QTH,
      Locator, Rapporte, Beginn, Loggen/Neu, frühere QSOs („bereits gearbeitet“), Name/QTH aus dem Log vorgeschlagen
- [ ] Veröffentlichung auf GitHub zuerst als **Beta** (Nutzer 05.12.: noch kein Release Candidate; RC erst später;
      Muster 0.19.0-beta.1) –
      Nutzer 27.11.: 1.0.0 verschoben; vorher die übrigen
      offenen Schritte (bis dahin 0.x, zuletzt 0.19.0-beta.8)
      – [x] Programmname **HAM Operator Toolbox** (Nutzer 05.12.): Paket `hamtoolbox`, Befehl
        `ham-operator-toolbox`, `HAMTOOLBOX_HOME`, Kennung `HAM-Operator-Toolbox` gegenüber Diensten. PyPI und
        GitHub frei (05.12.); ähnlich: App „HAM-Toolbox“ (machamradio.com, iOS/macOS). Marken nicht geprüft.
        Repository: github.com/sjunger/ham-operator-toolbox (privat)

- [x] **HackRF auf KW und 4 m senden** (Nutzer 01.12.: „ESP32 und HackRF sollen nutzbar sein“; Entscheidung: mit
      Bandfilter-Haken). Haken „Band filter“ je HackRF unter Einstellungen → Geräte; dann Mitte (LO), Signal und
      Spiegel im Band, Filterbereich darf darüber hinausgehen. Ohne Haken gilt weiter die alte Regel. Live über
      Kabel ohne Labormodus ✓ auf 15, 40, 30 und 60 m (V31)
      – [x] Pegel mit AGC aus neu gemessen (V33): LO-Rest −44 … −46 dB, Spiegel −24 … −26 dB (60 m, 15 m), stabil
      – [x] I/Q-Korrektur eingemessen (V34, 15 m): k = −0,0107 − 0,0094j, Spiegel −37 → etwa −52 dB
      – [x] k gilt auf 60 m und 6 m (V35): ein Wert bringt 15 … 19 dB, fürs Band eingemessen 23 … 33 dB
      – [x] I/Q-Korrektur in der App eintragbar (Einstellungen → Geräte, Spalte „I/Q correction“)
      – [x] 6 m mit AGC aus: Spiegel −28 dB, stabil (V33)
      – [x] Spiegel des HackRF auf 2 m, 70 cm, 23 cm, 13 cm gemessen (V36, 05.12.): ohne Korrektur −36 … −42 dBc,
        LO-Rest −35 … −43 dBc; k aus KW hilft auf 2 m/70 cm (10 … 13 dB), kaum auf 23 cm, verschlechtert 13 cm;
        fürs Band eingemessen −52 … −63 dBc
      – [ ] 6 cm nicht belastbar (Signal 35 dB schwächer, Schätzung ohne Ergebnis) – mit Dämpfungsglied bis 6 GHz wiederholen
      – [x] I/Q-Korrektur je Band in der App (Nutzer 05.12.): Einstellungen → Geräte → „I/Q correction“ → „Bands…“;
        ein leeres Band nimmt den allgemeinen Wert
      – [x] Danach entscheiden (Nutzer 05.12.): Freigabe je Gerät und Band, siehe „Freigabe und Prüfplatz“ unten.
        Bandfilter-Haken für KW bleibt (Grundlage der KW-Freigabe ist dann das Messprotokoll mit Filter).
        Skript vorbereitet (04.12.): `werkzeuge/messung/spiegel_zwei_hackrf.py` – zweiter HackRF ohne AGC, LO-Rest und
        Spiegel je Band ohne/mit `--k`, `--einmessen` für k fürs Band, Quarzversatz wird gesucht, Übersteuerung
        gemeldet; im Nachbau geprüft (Werte exakt wiedergefunden, auch bei 121 kHz Versatz auf 6 cm)

## Freigabe und Prüfplatz (Nutzer 05.12.2026)
Selbstbau ist die DNA des Amateurfunks: SDR und Selbstbaugeräte sollen auch im normalen Betrieb nutzbar sein, der
Labormodus wird zum Prüfplatz für alles, was nicht per CAT gesteuert wird.
- [x] Grenzwerte nachgeschlagen: `docs/grenzwerte-nebenaussendungen.md` (DE Vfg. 33/2007 im Original, ITU-R SM.329-12
      im Original, USA 47 CFR 97.307; übrige Länder nach ITU)
- [x] Freigabe je Gerät und Band (`geraete/freigabe.py`): CAT-Funkgeräte ohne Freigabe; HackRF, ESP32-C5 ohne
      Freigabe nur im Labormodus. Freigabe nur mit Messprotokoll; überschrittene Grenzwerte erst nach Bestätigung.
      Sendepegel im Betrieb höchstens wie bei der Messung (txvga/txgain/txpower_db)
- [x] Einstellungen → Geräte → Spalte „Release“: Protokolle ansehen, von Hand eintragen, Bänder freigeben
- [x] LO-Korrektur je Band im HackRF (Gleichanteil gegen das LO-Übersprechen), unter „Bands…“ neben I/Q
- [x] Prüfplatz im Labormodus (HAM Operator Toolbox → Test bench …): Prüfling + Messempfänger, je Band LO-Rest, Spiegel und
      Oberwellen (soweit in Amateurbändern), I/Q- und LO-Korrektur einmessen, Bewertung gegen die Grenzwerte,
      Speichern ins Gerät; im Nachbau getestet
- [x] Prüfplatz live mit zwei HackRF (V37, 05.12.): 2 m … 13 cm brauchbar, Korrekturen senken Spiegel und LO-Rest
      um etwa 24 dB, Oberwellen ≤ −53 dBc; Fenster live auf 2 m (Warnband, Speichern, Sperre ohne Freigabe)
- [ ] Ausgangsleistung (PEP) des HackRF je Band messen (Leistungsmesser) – Voraussetzung für eine echte Freigabe
- [ ] 6 cm mit Dämpfungsglied/Kabel bis 6 GHz wiederholen
- [x] Wackelnder Test `test_datv_reiter_empfaengt_bild_aus_datei[3]` behoben (05.12.): wartet jetzt auch auf Sync –
      an der Nahtstelle der Dateischleife fängt sich der Empfänger kurz neu
- [x] Oberwellen außerhalb der Amateurbänder (Nutzer 05.12.: „Ja, nur Prüfplatz“): dort darf der Messempfänger
      außerhalb abstimmen – nur Empfang, über Kabel. Oberwellen jenseits seines Empfangsbereichs (HackRF: 6 GHz)
      bleiben „nicht gemessen“. Warnhinweis (Nutzer 05.12.): in der Startbestätigung, als oranges Band im Prüfplatz,
      solange der Empfänger außerhalb abgestimmt ist, im Verlauf und in der Ergebnisspalte
- [x] Empfang und Bereitschaft im Prüfplatz messen (01.01.2027): LO-Frequenz, Vielfache und Umgebung im Band (etwa ±4 MHz),
      Pegel bezogen auf den Sendeton; im Nachbau geprüft. Das übrige Spektrum wird nicht abgesucht
  - [ ] Live mit zwei HackRF über Kabel (ESP32-C5 danach)
- [x] Grenzwerte für Nebenaussendungen (01.01.2027): Japan mit eigener Tabelle, UK und Australien belegt (Zahlen wie ITU),
      Kanada ohne eigene Zahlen (ITU als Richtschnur). Übrige Länder: ITU, nicht einzeln geprüft

## Architektur, Installer und Update (Nutzer 05.12.2026)
Ziel: auf Raspberry Pi 4 und Windows nutzbar, „normale“ Anwender installieren mit einem Klick und aktualisieren aus
der App heraus (Releases auf GitHub).
- [x] Architekturentscheidung (Nutzer 05.12.: „Python + gezielt C“): Python + PySide6 bleibt, Engpässe nach Messung
      auf dem Pi 4 gezielt nach C, Nuitka optional. Ausgangspunkt der Entscheidung: Stand: 40 700 Zeilen Python (Oberfläche,
      Ablauf, Teile der DSP), 88 700 Zeilen C/C++/Fortran schon nativ (Decoder FT8/FT4, Q65, JT65/JT4, MSK144, JS8,
      WSPR, FST4, JTTY, M17, DATV-Kerne). Vorschlag offen: Python + PySide6 behalten, auf dem Pi 4 messen und die
      Engpässe gezielt nach C verlagern; Nuitka als Option (übersetzt den Python-Code als Ganzes nach C)
- [x] Native Bibliotheken plattformunabhängig laden (src/hamtoolbox/nativ.py: .dylib/.so/.dll, unter Windows
      os.add_dll_directory für die mitgelieferten DLLs)
- [x] Windows: eigene Bibliotheken als .dll (native/bauen_windows.sh: MinGW-w64 quer von macOS/Linux oder direkt in
      MSYS2; FFTW, libgfortran, libstdc++ … werden mit eingesammelt). Exporte gegen macOS geprüft; auf einem echten
      Windows noch nicht gelaufen (kein Windows-Rechner; dafür GitHub Actions, .github/workflows/bauen.yml)
- [x] Windows: HackRF (libhackrf 2026.01.3 + libusb 1.0.30), codec2 (Stand 310777b wie für FreeDATA) und Hamlib
      4.7.2 (rigctld/rigctl/rotctld/rotctl) mitliefern – native/windows/fremd.sh, aus festen Quellständen mit
      Prüfsumme (libusb und Hamlib zusätzlich Signatur der Betreuer geprüft), Lizenztexte in _native/lizenzen.
      Mitgeliefertes rigctld hat Vorrang und startet ohne Konsolenfenster. Exporte gegen den Python-Code geprüft
- [x] Serielle Ports für CAT auf allen Systemen (pyserial: Windows COM…, Linux /dev/ttyUSB…/ttyACM…, macOS
      /dev/cu.… wie bisher); USB zuerst, natürlich sortiert (Portsuche X6200: COM10 vor COM9)
- [x] Rotor-Hinweis in den Einstellungen nennt den Port je System (macOS /dev/cu.usbserial-…, Linux /dev/ttyUSB0,
      Windows COM3)
- [x] Windows: ffmpeg mitliefern – native/windows/ffmpeg.sh baut ein statisches ffmpeg.exe (33 MB, nur
      Windows-Systembibliotheken): ffmpeg 9.1 (signiert), x264 stable (fester Commit), zlib 1.4 (signiert); GPL-Bau
      (passt zu GPL-3 von HAM Operator Toolbox). Benötigte Bausteine in der Bau-Konfiguration geprüft (x264, MP2, MPEG-TS, H.264/
      HEVC/MPEG-2, PNG/JPEG, lavfi, scale/overlay/fps/setsar). Mitgeliefertes ffmpeg hat Vorrang; ffmpeg und wsprd
      ohne Konsolenfenster
- [x] Windows: HackRF-Treiber WinUSB – kein eigener Treiber nötig: die HackRF-Firmware meldet sich seit Commit
      5138486 (Juli 2016, ab Release 2017.02.1) als WinUSB-Gerät (WCID), Windows 8/10/11 richtet den Treiber selbst
      ein. HAM Operator Toolbox erkennt angesteckte HackRF ohne Zugriff (libhackrf zählt sie ohne Seriennummer) und erklärt bei
      „Search devices“ und beim Öffnen den Weg: Firmware aktualisieren oder WinUSB einmal mit Zadig; unter Linux die
      udev-Regel (apt install hackrf)
- [x] Windows-Bau auf MSYS2 UCRT64 umgestellt (01.01.2027): MINGW64 hat kein gfortran, FFTW und Boost mehr, der
      CI-Lauf 53060919498 scheiterte daran. Lauf 53063395175 ist grün, `--check` im Windows-Paket ohne Fehler
- [ ] Windows: Tests auf echtem Windows (auch mit HackRF alter Firmware); querübersetzt ohne OpenMP (Homebrews MinGW hat kein libgomp), MSYS2 mit
- [x] Linux allgemein auf PC-Hardware (Nutzer 05.12.: wichtiger als der Pi 4): x86_64 und arm64 in Docker
      (Ubuntu 24.04) gebaut und getestet. Gefunden und behoben: JS8 baute mit GCC nicht (<optional>), JTTY plante
      seine FFTs unter Linux arm64 rund 30 s lang (Zeitgrenze je Plan 0,2 s), Speicherzugriffsfehler beim Beenden
      (JS8 gab seine FFTW-Pläne frei, während andere Decoder-Fäden noch FFTW nutzten). amd64 lief nur emuliert
      (Docker auf Apple Silicon): dort scheitert allein der ATV-Rundlauf, weil die Emulation ein Vollbild in 0,25 s
      statt 0,04 s moduliert – auf echter x86-Hardware über GitHub Actions gegenprüfen
- [x] Linux: FreeDATA braucht ein codec2 nach 1.2.0 (Ubuntu hat 1.2.0) – liegt jetzt im Linux-Paket
- [ ] Linux-Test mit echter Hardware (HackRF, CAT, Soundkarte) steht aus
- [ ] Raspberry Pi 4/5 (Nice-to-have, aber nicht unwichtig): ganz am Ende messen, dann Engpässe gezielt nach C
- [ ] Release-Pakete statt Installer (Nutzer 05.12.2026): je System ein ZIP – entpacken, Programm starten; ggf.
      Install-Skript (Fehlendes nachinstallieren, Desktop-Symbol); README.txt (kurze Einführung), Change.txt,
      LICENCE.txt. Zielgruppe: Funkamateure mit oft nur rudimentären Computerkenntnissen. Entscheidungen 05.12.:
      erst umbenennen, dann Paketbau; macOS unsigniert mit Schritt-für-Schritt-Anleitung „Dennoch öffnen“;
      Windows-Paket über GitHub Actions (privates Repository, vor dem ersten Push bestätigen). Werkzeug PyInstaller.
      Stand 05.12.: es gibt noch kein Anwenderpaket – nur die nativen Bibliotheken; siehe Bestandsaufnahme unten
      - [x] Alle: Python, PySide6/Qt, numpy/scipy … mit PyInstaller einpacken (Anwender installieren kein Python)
            – Stand 05.12.: `tools/paket_bauen.py` (onedir) baut Programm, Anwenderordner und ZIP
            (HAM-Operator-Toolbox-<Version>-<System>-<Arch>.zip). macOS-Paket fertig (ZIP 102 MB): HackRF, Hamlib,
            codec2, eigenes ffmpeg, `--check` 17/17 OK nach dem Entpacken, keine Benutzerpfade. HTTPS: das
            mitgelieferte OpenSSL sucht Zertifikate am Homebrew-Bauort – fehlen sie, nimmt das Programm die des
            Systems (/etc/ssl/cert.pem). Linux- und Windows-Paket baut und prüft die CI
      - [x] Länderdatei cty.dat (01.01.2027): country-files.com lehnt genau die Kennung „HAM-Operator-Toolbox“ ab
            (403; mit anderen Kennungen 200). Vorlage liegt jetzt bei (`data/cty.dat`, VER20250115 aus WSJT-X, laut
            Debian MIT, © Jim Reisert AD1C) und gilt, solange der Abruf scheitert
            Erledigt 01.01.2027 (Nutzer): Kennung jetzt „hamtoolbox/<Version>“, damit lädt das Programm wieder
            (VER20261231). Eine Anfrage an AD1C ist nicht nötig (Nutzer)
      - [x] macOS: FFTW, libgfortran, libgomp, libquadmath, libhackrf/libusb, codec2, Hamlib und ffmpeg sind im Paket
            (Prüfung auf einem Mac ohne Homebrew: eigener Punkt unten)
      - [x] Linux: FFTW, libgfortran, codec2 und Hamlib im Paket; ffmpeg, libportaudio2, Qt-Systembibliotheken, HackRF mit
            udev-Regel und Gruppe dialout (serielle Ports) – install.sh (apt) für Debian/Ubuntu/Raspberry Pi OS
      - [ ] Windows: Bibliotheken, Hamlib, ffmpeg, codec2, HackRF fertig (dist/windows/_native); Desktop-Symbol per
            Skript; SmartScreen-Warnung bei unsignierter EXE in README.txt erklären; X6200 (CH342) USB-Treiber prüfen
      - [x] README.txt (je System), Change.txt (aus CHANGELOG.md), LICENCE.txt (GPL-3 + Liste der fremden Teile),
            licences/ mit allen Lizenztexten; Linux install.sh (apt, dialout/plugdev, Menüeintrag), Windows
            „Desktop shortcut.bat“; `--check` zeigt unter Windows ein Fenster
      - [ ] Linux install.sh und Windows-Verknüpfung auf echten Systemen ausprobieren. Linux-Paket bringt codec2
            (fester Stand, native/linux/fremd.sh) mit; HackRF und ffmpeg kommen per install.sh aus apt
      - [x] CI baut die Pakete für Linux x86_64/arm64, macOS und Windows, prüft sie entpackt mit `--check` und
            stellt die ZIP-Dateien als Artefakte bereit (paket-…); codec2 überall im selben festen Stand
      - [x] Download für Anwender über GitHub Releases (Nutzer 05.12.: Artefakte findet niemand): Versions-Tag v…
            → CI legt das Release mit den vier geprüften ZIP-Dateien an (Text aus CHANGELOG, „-beta“ als
            Pre-release); README hat oben einen Abschnitt „Download“
      - [x] Erste Beta online (06.12.2026): Pre-release „0.18.0-beta“ mit den vier geprüften Paketen aus CI-Lauf
            47586688563 (Programm zeigt noch 0.18.0); Repository seit 06.12. öffentlich
      - [x] **Paketaufbau intuitiv (Nutzer 06.12.):** EXE (Windows) bzw. Startprogramm (Linux) gehört in den
            obersten Ordner neben README.txt, nicht in den Unterordner „HAM Operator Toolbox“ – Nutzer lesen ungern
            und übersehen sie sonst; alles Übrige in einem Unterordner (_internal). README.txt, install.sh,
            Desktop shortcut.bat und CI-Prüfung anpassen; danach Version 0.19.0-beta.1 mit sauberer Nummer
            → umgesetzt (lokal geprüft mit macOS-Paket und nachgestelltem Windows-/Linux-Ordner)
      - [x] Release „v0.19.0-beta.4“ (01.01.2027, Latest, CI-Lauf 53066777952):
            Hamlib 4.7.2 für Linux, Länderdatei, CQ im Wasserfall, UCRT64
      - [x] Release „v0.19.0-beta.3“ (09.12.2026, Latest, CI-Lauf 48359179705, macOS-Job nach Runner-Engpass
            neu gestartet): Benutzerhandbuch als Manual.pdf in jedem ZIP
      - [x] Release „v0.19.0-beta.2“ (06.12.2026, Latest, CI-Lauf 47703777759): Rückmeldungen vom FTX-1-Test (Sendebalken, Zustände, Bandwechsel
        mit CAT, Programmsymbol, Log-Ordner im Menü)
      - [x] Release „v0.19.0-beta.1“ (06.12.2026, Latest, CI-Lauf 47663765148): EXE ganz oben, CAT mit allen
            Hamlib-Modellen, Fehlerprotokoll; Windows-ZIP heruntergeladen und Aufbau geprüft
      - [ ] Windows-Test auf echtem Rechner durch den Nutzer (06.12. mittags): Start, Oberfläche, Breite
            – [x] Programm startet unter Windows
            – [x] **CAT: nur drei Xiegu-Modelle wählbar** (Nutzer mit Yaesu FTX-1: „völlig unbrauchbar“) → alle
              Hamlib-Modelle aus `rigctld -l` (312, FTX-1 = 1051), Tippen filtert, Name folgt dem Modell, Portsuche
              startet nach Modellwechsel neu; Texte ohne Xiegu-Annahmen (lokal, kommt mit 0.19.0-beta.1)
            – [x] FTX-1 am echten Gerät (Nutzer 06.12. abends): Verbindung COM8/38400, PKTUSB, Senden auf 10 m
              und 15 m laut Protokoll
            – [x] Nutzerwünsche 06.12.: Periodenbalken rot beim Senden; Hold Tx Freq, Tx even/odd, Auto Seq und
              Vorlieben der Arbeitsplätze speichern (nichts, was von selbst sendet); Bandwechsel stimmt den
              CAT-Transceiver auch ohne „Start RX“ ab (Empfang startet dann); Programmsymbol statt Python-Logo
              (EXE, macOS-App); Menüpunkt „Open log directory“ wie WSJT-X
            – [x] Linux: Hamlib 4.7.2 im Paket (01.01.2027, native/linux/fremd.sh, statisch gebunden) statt 4.5.5 aus
              dem System; FTX-1 in der Liste. Im Container geprüft, mit echtem Transceiver noch nicht
            – [ ] **Abstürze unter Windows** (Nutzer 06.12.: nach Bandwechsel, beim Speichern des Geräts, …) –
              Ursache offen; neu: Fehler mit Traceback in hamtoolbox.log, harte Abstürze in crash.log
              (%LOCALAPPDATA%\HAM Operator Toolbox\logs), Meldung mit Ordner beim ersten Fehler
              – Protokolle 06.12. abends (Abstürze beim Start): crash.log leer, kein Traceback → Prozess von außen
                beendet, vermutlich Virenscanner (Nutzer); weiter beobachten
              – 01.01.2027 auf dem Mac gesucht (Hamlib-Dummy, nachgebildete Soundkarte, rund 600 Bandwechsel und
                130-mal Einstellungen gespeichert): Absturz NICHT nachgestellt. Behoben: Fehler im Abfragefaden beim
                Schließen, verspätete alte Frequenz nach Neustart, nicht abgeholte rigctld-Meldungen (rigctld konnte
                stehen bleiben). Ob das die Windows-Abstürze waren, ist offen; neu im Protokoll: Version, System,
                reguläres Ende bzw. Hinweis auf abgebrochenen letzten Lauf
              – 02.01.2027 auf dem Windows-Rechner von GitHub gesucht (tools/absturz_suchen.py, echte Oberfläche,
                Hamlib-Dummy, nachgebildete Soundkarte; 16 Läufe zu 50 s, rund 490 Bandwechsel, 119-mal Einstellungen
                gespeichert; dazu das Paket beta.7 zehnmal gestartet und geschlossen): Absturz NICHT nachgestellt.
                Stapelüberlauf in den Dekodern geprüft und für Windows ausgeschlossen (in den Tests reichen 600 KB).
                Behoben: nach gescheitertem Empfangsstart blieb rigctld auch nach dem Programmende laufen.
                Dort nicht prüfbar: echter Transceiver am USB, echte Soundkarte (PortAudio), Virenscanner des Nutzers.
                Nächster Schritt: Protokolle eines Absturzes mit beta.7 (hamtoolbox.log, crash.log)
              – Code 139 am Ende der lokalen Tests: Qt/PySide räumt beim Beenden übrig gebliebene Testfenster ab; die
                Tests enden jetzt ohne dieses Aufräumen. Beim Beenden der App selbst (18 Läufe, Mac, ohne Bildschirm)
                trat es nicht auf
      - [x] Repository öffentlich (06.12.), vorher geprüft: alter Name, Zugangsdaten, Pfade; E-Mail in allen
            Commits durch die GitHub-Noreply-Adresse ersetzt
      - [ ] macOS-Paket auf einem Mac ohne Homebrew prüfen (Zertifikate, Bibliotheken, „Dennoch öffnen“)
      - [x] Windows mit echter Oberfläche in der CI (02.01.2027): Breitentests und tools/ansicht_pruefen.py (alle Betriebsarten
            und Unterseiten, 1000/1366 px bei 100 %, 1000/1093 px bei 125 %, Segoe UI), Bilder als Artefakt „ansicht-windows“.
            Gefunden und behoben: JS8, Seite „Antenna“, Band Activity + Waterfall. Mindestbreite FT8 dort 1123–1126 px
      - [ ] Windows: Mindestbreite des Fensters auf echtem Rechner prüfen (1366/1400 px, Skalierung 100 % und 125 %);
            der CI-Test misst mit fester 12-px-Schrift, weil Qt ohne Bildschirm unter Windows eine viel breitere
            Ersatzschrift nimmt (dort FT8 1679 px statt 1113 px)
      - [x] Handbuch mit Screenshots als PDF, im Repository bereitgestellt (Nutzer 05.12.2026): Einrichtung,
            Geräte, jede Betriebsart mit Bild des Arbeitsplatzes, Log/Logserver; englisch wie die Software
            (07.12.2026: docs/handbuch/HAM-Operator-Toolbox-Manual.pdf, 44 Seiten; Quelle handbuch.typ mit Typst,
            Bilder aus tools/handbuch_bilder.py, Bau mit tools/handbuch_bauen.py)
- [x] Update aus der App (01.01.2027): GitHub-Releases prüfen (täglich, abschaltbar), Änderungen anzeigen, passendes ZIP
      laden, SHA-256 prüfen, Probelauf der neuen Version, Austausch mit Rückweg, Neustart (dienste/aktualisieren.py).
      Auf dem Mac mit zwei echten Paketen durchgespielt (lokaler Server statt GitHub). Ab der Version nach beta.4 nutzbar
- [x] Update mit echten Paketen auf dem Mac und unter Linux arm64 (Ubuntu 24.04 in Docker, ohne Bildschirm) durchgespielt
      (01.01.2027; lokaler Server, Testschlüssel): laden, Unterschrift, Probelauf, Austausch, Neustart, Aufräumen;
      auf dem Mac auch App allein zwischen fremden Dateien. Ohne Unterschrift nicht angeboten; fremder Schlüssel und
      vertauschtes ZIP abgelehnt, nichts verändert
- [ ] Update noch testen: echtes Windows (Virenscanner, gesperrte Dateien, lange Pfade), Linux mit Arbeitsoberfläche und
      x86_64, Mac im Ordner „Programme“ (macOS kann nach Erlaubnis fragen) und über GitHub mit dem echten Schlüssel
- [ ] Update-Pakete mit eigenem Schlüssel signieren (Nutzer 01.01.2027: GPG). Gebaut: dienste/signatur.py (Prüfung ohne
      installiertes GPG), tools/release_signieren.py (unterschreibt SHA256SUMS auf dem Rechner des Nutzers). Offen:
      – Schlüssel des Nutzers (RSA 4096, D1A96594…E265FC05, gültig bis 2037) liegt bei; Sicherung des geheimen Teils
        macht der Nutzer
      – danach jedes Release nach dem Bau unterschreiben, vorher wird es nicht angeboten
      – die Prüfung macht die ALTE Version: wirksam erst für Updates ab der ersten Version mit Schlüssel
- [x] Mac: das Update tauscht auch Manual.pdf, README.txt, Change.txt, LICENCE.txt und licences/, wenn die App noch im
      entpackten Paketordner liegt (01.01.2027); in „Programme“ weiterhin nur die App
- [x] Erst nach der Umbenennung (erledigt 05.12.: HAM Operator Toolbox)

- [x] **Mehrere Transverter je CAT-Gerät** (01.01.2027): HF-Bereich → ZF, LO-Ablage und Steuerleistung je Transverter,
      automatische Wahl nach Frequenz, Bandprüfung auf HF und ZF (ZF muss selbst im Amateurband liegen, bei 28 MHz ZF
      also bis 145,7 bzw. 433,7 MHz). Nur mit nachgebildetem Transceiver getestet. Rest siehe nächster Punkt:
      offen ist der Live-Test
- [ ] **Transverter-Offset in der Frequenzliste prüfen/ausbauen** (Nutzer 05.12.2026: „Gibt es schon ein Offset für
      Transverter?“). Stand: je Eintrag der Bandtabelle „Converter oscillator“ (`lo_mhz`) – das Gerät stimmt auf
      Dial − LO ab, beim Empfang und Senden; dazu „TX offset (satellite)“ (`sende_versatz_mhz`, QO-100). Offen:
      – Transverter **je Gerät mehrere, je Zielband einer** (Nutzer 05.12.: „einmal je Gerät reicht nicht“ – am Xiegu
        X6200 ein Transverter 10 m → 2 m und 70 cm, also ZF 10 m mit je eigenem LO für 2 m und für 70 cm). Je Eintrag:
        Zielband(e), LO, ZF-Bereich, ggf. Kehrlage; die Bandliste nutzt automatisch den passenden Transverter des
        gewählten Geräts (CAT-Gerät stimmt auf die ZF ab, Anzeige/Log/Spots auf der HF)
      – **Vorgabe Nutzer 01.01.2027:** am HackRF Transverter nur experimentell (Nachfrage vor dem
        Senden), am ESP32-C5 gar keine (Empfang und Senden gesperrt) – beides umgesetzt
      – [x] LO oberhalb der HF am CAT-Transceiver (01.01.2027): Haken „LO above RF“, Gerät auf LSB-Datenbetrieb; nur mit
        nachgebautem Transceiver geprüft. Ob der X6200 PKTLSB über Hamlib annimmt, ist offen. Bandeinträge mit
        `lo_mhz` (HackRF) weiter nur mit LO unterhalb
      – Bandgrenzen-Prüfung auf der HF-Frequenz statt der ZF; Sendefreigabe am X6200 auf 10 m nur als ZF
      – Hinweis zur Sendeleistung an der ZF (Transverter-Eingang), Live-Test mit X6200 + Transverter

## Tests, die noch ausstehen
- [x] FreeDV live über die HackRF-Kabelstrecke (V21: 700D, 700E, 1600 ohne Bitfehler)
- [x] Neue Oberfläche in der laufenden App durchprobieren (Arbeitsplätze, Filter, DXpeditionen, Airplane Scatter,
      EME-Echo, FreeDATA, JS8) – 29.11.: alle Arbeitsplätze, Unterreiter und Dialoge als Bild durchgesehen (keine
      Ausnahme), App im Testordner bedient; übersehene deutsche Wörter, Datumsformat, Städtenamen, abgeschnittene
      Felder behoben. Bedienung mit echtem Empfang (Dekodierungen, Rechtsklick auf Stationen) nicht abgedeckt
- [x] Kopfzeile „Choose a band with mode …“ stand in HELL, FreeDV, Hören, Packet, PSK/RTTY/Olivia auch bei
      gewähltem Band, bis der Empfang lief – Nutzer 29.11.: beheben; jetzt Band, Dial und „– start RX“ sofort
- [x] macOS-Menü: Alternativeintrag „Beenden und Fenster beibehalten“ (⌥) kommt von macOS in Systemsprache – Nutzer 29.11.: ignorieren
- [ ] Logserver-Uploads gegen die echten Dienste (QRZ.com, Club Log, eQSL, LoTW/TQSL)
- [ ] Mit Funkaufbau zwischen zwei Stationen (Nutzer meldet, wenn vorhanden): FreeDATA-Dialog über Funk, Gegenprobe
      mit Original-FreeDATA, Gegenprobe JS8 mit Original-JS8Call, echtes Mondecho, Airplane Scatter über Flugzeuge
- [ ] Raspberry Pi 4/5 ganz am Ende; danach DATV-Grenzen in `leistung.py` anpassen; auf dem Pi
      `tools/codec2_bauen.sh` ausführen (FreeDATA)
