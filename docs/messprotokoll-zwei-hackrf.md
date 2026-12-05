# Messprotokoll – Tests mit zwei HackRF One (ab 23.11.2026)

Bis 0.18 hieß das Programm „HAM Operator Toolbox“; die Einträge behalten den damaligen Namen (heute: HAM Operator Toolbox).

Aufbau: HackRF …2e517453 (Senden) → Kabel → 40-dB-Dämpfungsglied → HackRF …2f566163 (Empfang).
Sender immer mit TX-VGA 0 und Verstärker aus, Antennenspeisung aus.

## K1 – LTE-Kalibrierung (23.11.2026)

| HackRF | Träger | Ergebnis |
|---|---|---|
| …2f566163 | 806,0 MHz (Güte 0,67) | +0,302 ppm |
| …2f566163 | 816,0 MHz (Güte 0,83) | +0,348 ppm |
| …2e517453 | – (am Kabel, kein LTE) | +0,39 ppm aus Phase 0 |

Eingetragen: …2f566163 +0,33 ppm, …2e517453 +0,39 ppm.

## J1 – JTTY live, 2320,0915 MHz (23.11.2026, 11:53 UTC)

`werkzeuge/messung/jtty_live.py`, Kette wie in der App (Kanal → USB → JTTY-Dauerempfänger, Aussendung).

| Nachricht | Rahmen | Ergebnis |
|---|---|---|
| CQ DO6SJR CQ | 1 | vollständig nach 4 s |
| DO6SJR 599 JO31 TU | 3 | fortgeschrieben je Rahmen, vollständig |
| DO6SJR TEST JTTY UEBER KABEL 40 DB | 7 | fortgeschrieben je Rahmen, vollständig |

3 von 3 Nachrichten fehlerfrei. Empfangen bei 1648–1652 Hz statt 1500 Hz (offline: genau 1500 Hz):
Restfehler der beiden Kalibrierungen zusammen **+148 Hz = 0,064 ppm** (innerhalb ±0,04 ppm je Gerät),
dazu +4 Hz in 30 s Erwärmung des Senders. Der Decoder fand das Signal trotz ftol 50 Hz.

### Nachtrag zu J1 – Lage der Abstimmungen

In J1 lag die **Empfänger**-Mitte bei 2319,790 MHz (Dial − 300 kHz), also unter der Bandkante, und der
Durchlassbereich des **Senders** (Mitte 2320,1915 MHz, Basisbandfilter 1,75 MHz) reichte bis 2319,32 MHz.
Signal, LO und Spiegel lagen im Band, die Sendeprüfung kannte den Filterbereich aber nicht. Beides ist
korrigiert (Version 0.5.1):

- Sender: Mitte so, dass Mitte ± 875 kHz (+25 kHz Rand) im Band liegt; bei 2320,09 MHz → 2320,900 MHz,
  Signal 808,5 kHz unter der Mitte. `sicherheit.pruefe` prüft den Durchlassbereich mit.
- Empfänger: Mitte **über** der Dial-Frequenz (Dial + 300 kHz), damit die Abstimmung im Band bleibt.
- ESP32-C5: Durchlass 1,1 MHz (DAC-Abbilder ±500 kHz) – an der unteren 13-cm-Kante damit gesperrt.

## J2 – Bandkante und JTTY mit neuer Lage (23.11.2026, 12:15 UTC)

`werkzeuge/messung/tx_bandkante.py`: Sender Mitte 2320,900 MHz, JTTY 13,2 s, TX-VGA 0, 40 dB Kabel.
Empfänger Mitte 2320,4 MHz, 8 MS/s, Filter 6 MHz, Leistung je Bin (977 Hz), ruhend/sendend:

| Bereich | ruhend | sendend |
|---|---|---|
| 2317,0–2319,0 MHz (unter Band) | −15,5 | −15,8 |
| 2319,5–2319,98 MHz (unter Band) | −15,5 | −15,9 |
| 2320,02–2320,08 MHz | −15,5 | −15,9 |
| Signal 2320,0915 MHz (Spitze) | −15,4 | −8,3 |

Unter der Bandkante keine Änderung messbar. Einschränkung: Mit 40 dB Dämpfung und TX-VGA 0 steht das
Signal nur 7 dB über dem Grundrauschen des Empfängers – die Messung zeigt „unter der Nachweisgrenze“,
keinen Abstand in dBc. Für einen dBc-Wert braucht es mehr Pegel am Empfänger (weniger Dämpfung).

JTTY-Lauf wie J1 (`jtty_live.py`, Empfänger jetzt Dial + 300 kHz): **3 von 3** vollständig, Signal an der
Filterkante unproblematisch. Empfangen bei 1778–1780 Hz statt 1648 Hz in J1 bei gleichen Sollfrequenzen:
die Ablage hängt von der Abstimmung ab (Auflösung der HackRF-Synthesizer), nicht nur vom Quarzfehler.
Seitenband: USB (Töne steigend; bei vertauschtem Seitenband wäre JTTY nicht dekodierbar).

## A1 – Ablage in Abhängigkeit von der Abstimmung (23.11.2026, ca. 12:35 UTC)

`werkzeuge/messung/abstimm_ablage.py`: unmodulierter Träger, je 2 s gemessen (FFT, ±0,1 Hz), Sender
TX-VGA 0 über 40 dB Kabel. Reihe A variiert die Empfangsmitte, Reihe B die Sendemitte; alle Mitten und der
Sendefilter im Band. Korrektur dabei: Sender +0,39 ppm, Empfänger +0,33 ppm.

| Band | Träger | Reihe A (6 bzw. 3 Mitten) | Reihe B | Mittel |
|---|---|---|---|---|
| 13 cm | 2320,500 MHz | +274 … +299 Hz | +267 … +292 Hz | +285 Hz = **0,123 ppm** |
| 6 cm | 5760,500 MHz | +729 … +743 Hz | +732 … +746 Hz | +738 Hz = **0,128 ppm** |

Die Ablage hängt nicht von der Abstimmung ab und wächst mit der Frequenz: ein Fehler der
Referenzkalibrierung, keine Eigenart der Abstimmung. Die Streuung (±12 Hz auf 13 cm) ist die
Abstimmauflösung (siehe `docs/hackrf.md`). Auf 6 cm war mit LNA 16/VGA 20 kein Träger erkennbar
(HackRF gibt dort wenig ab); gemessen mit LNA 40/VGA 32.

## K2 – LTE-Kalibrierung des Empfängers mit Antenne (23.11.2026)

Die erste Kalibrierung (K1, +0,33 ppm) entstand mit dem Empfänger am Kabel – LTE kam nur schwach über das
Kabel an. Mit Antenne, je LNA 24/VGA 16 und LNA 16/VGA 10:

| Träger | Ergebnisse |
|---|---|
| 796 MHz | +0,204, +0,209 ppm |
| 806 MHz | +0,184, +0,184 ppm |
| 816 MHz | +0,202, +0,206 ppm |
| 2650 MHz | +0,209 ppm (+0,052 bei Güte 0,66 verworfen) |

Mittel **+0,200 ppm** – passt zum Wert aus A1 (0,33 − 0,123 = +0,205 ppm). Eingetragen:
Empfänger …2f566163 **+0,20 ppm**, Sender …2e517453 **+0,395 ppm**.

Kontrolle 13 cm mit +0,205/+0,39 ppm: Ablage −6,4 … +16,7 Hz (nur noch Abstimmauflösung).

Hinweis zu J1/J2: Zwischen J1 (+148 Hz) und J2 (+278 Hz) liegen 23 min; der Unterschied von 0,056 ppm
ist Erwärmung nach dem Einschalten (beide HackRF waren kurz vorher angesteckt).

## L1 – JT4F und JT65C live, 2320,0665 MHz (23.11.2026, 12:40–12:42 UTC)

`werkzeuge/messung/slot_live.py` (Aussendung → Kabel 40 dB → Kanal → SlotSammler → Dekodierer wie in der
App), Sender Mitte 2320,900 MHz, TX-VGA 0, Korrektur +0,395/+0,20 ppm.

| Modus | Ergebnis | S/N | DT | Frequenz (soll 1500 Hz) |
|---|---|---|---|---|
| JT4F | dekodiert | −12 dB | −0,06 s | 1531 Hz |
| JT65C | dekodiert | −2 dB | +0,02 s | 1533 Hz |

Restablage +31 Hz (0,013 ppm) – Abstimmauflösung und Kalibrierunsicherheit.

## L2 – alle Modi mit Zeitraster auf 13 cm (23.11.2026, 12:43–13:03 UTC)

`slot_live.py`, Dial 2320,065 MHz, Audio 1500 Hz, TX-VGA 0, 40 dB Kabel.

| Modus | Ergebnis | S/N | DT | Frequenz |
|---|---|---|---|---|
| FT8 | ✓ | −1 dB | +0,04 s | 1534 Hz |
| FT4 | ✓ | +0 dB | +0,04 s | 1535 Hz |
| Q65-15A / 30A / 30B / 30C | ✓ ✓ ✓ ✓ | +2 / +1 / +1 / +2 dB | +0,03 s | 1533–1537 Hz |
| Q65-60C / 60D / 120E | ✓ ✓ ✓ | +0 / +2 / −6 dB | 0,00 … +0,05 s | 1535 Hz |
| Q65-300A | ✗ | | | |
| JT65A / JT65B | ✓ ✓ | −2 / −2 dB | +0,02 s | 1535–1536 Hz |
| JT4A … JT4E, JT4G | ✓ (alle 6) | −12 … −13 dB | −0,06 s | 1536–1540 Hz |

17 von 18. Q65-300A: offline bis −20 dB dekodierbar, scheitert aber schon an 0,02 Hz/s Drift (Tonabstand
0,29 Hz, 294 s); zwei HackRF halten bei 2,3 GHz keine 0,003 ppm über 5 min. Q65-300 ist deshalb nicht in
der Bandtabelle (für Mikrowelle nicht sinnvoll).

## L3 – SSTV, CW-Bake und Tune (23.11.2026, 13:2x–13:4x UTC)

- SSTV (`sstv_live.py`, Dial 2320,500 MHz): mit TX-VGA 0 nur ≈ 12 dB S/N in der SSTV-Bandbreite – für die
  FM-Demodulation zu wenig; mit TX-VGA 20 ≈ 22 dB. Robot36, Martin M1, Scottie S1, PD120 zunächst nicht
  erkannt: Der VIS-Vorspann lag bei 1984 statt 1900 Hz (Ablage +84 Hz, Erwärmung des Senders), die
  VIS-Erkennung erlaubte nur ±60 Hz. **Behoben:** automatische Frequenzkorrektur (Ablage am Vorspann
  gemessen, bis ±250 Hz, für das ganze Bild abgezogen). Aus dem Mitschnitt alle vier Bilder vollständig;
  erneut live: Robot36 240/240 Zeilen, mittlere Abweichung 12/255 ✓.
- CW-Bake und Tune (`cw_live.py`): 13 cm Dial 2320,100 MHz (TX-VGA 0): Tastung korreliert 0,96 mit der
  Soll-Hüllkurve, Träger S/N +19 dB (50 Hz), Tune bei −432 Hz = −500 + Ablage ✓. 6 cm Dial 5760,050 MHz
  (TX-VGA 20, RX LNA 40/VGA 32): Korrelation 0,98, S/N +26 dB, Tune ✓. Ablage zu diesem Zeitpunkt
  +69 Hz (13 cm) bzw. +150 Hz (6 cm) = 0,03 ppm – gegenüber L1 (0,013 ppm) durch die Erwärmung des
  Senders nach langen Aussendungen gewachsen.
- CW auf 13 cm von 2320,050 auf 2320,100 MHz verlegt: Bei 2320,050 MHz passt der Sendefilter des HackRF
  (±875 kHz) nicht ins Band, die Sendeprüfung sperrt zu Recht.

## L4 – Bänder unter 2,2 GHz: kein Signal (23.11.2026, 13:04–13:15 UTC)

Lauf über die ganze Bandtabelle abgebrochen: 160 m und 80 m ohne Dekodierung. Träger je 3 s (Kabeltest):

| Frequenz | über Rauschen (TX-VGA 0, RX LNA 16/VGA 20) |
|---|---|
| 1,84 / 3,57 / 14,08 / 50,31 / 144,18 MHz | 7–10 dB (= nur Rauschspitzen) |
| 432,18 / 1296,18 MHz | 7 / 6,5 dB |
| 2320,07 MHz | **28 dB** |

Auch mit `hackrf_transfer` auf beiden Seiten (432,275 MHz): 11 dB. Erwartet wären mit 40 dB Dämpfung
≈ 50 dB auf allen Bändern. Verdacht: Der Empfänger ist nicht leitend verbunden (Signal koppelt nur über
die Luft ein – bei 2,3 GHz deutlich besser als bei KW). Zu prüfen am Aufbau.

Gegenprobe mit vertauschten Rollen (vom Nutzer freigegeben; …2f566163 sendet mit `hackrf_transfer`,
TX-VGA 0, …2e517453 empfängt): 432,275 MHz **11,3 dB**, 2320,275 MHz **21,9 dB** über Rauschen – dasselbe
Bild. Die Ursache liegt damit nicht in einem der beiden HackRF, sondern im Verbindungsweg (Kabel,
Adapter, Dämpfungsglied): Verlust steigt zu tiefen Frequenzen stark an, wirkt wie ein Hochpass – typisch
für eine Verbindung ohne Innenleiterkontakt (z. B. RP-SMA auf SMA), die nur kapazitiv koppelt. Am Aufbau
zu prüfen.

**Korrektur zu L4:** Der Verbindungsweg war nicht die Ursache (siehe D1). Der Pegel fällt außerhalb von
2,17–2,74 GHz stark ab, weil beide HackRF dort über ihren Mischer (RFFC5072) senden und empfangen; der
alte Aufbau war in Ordnung.

## D1 – Durchlass und Dämpfungsglieder (23.11.2026, nach 14:40 UTC)

`werkzeuge/messung/durchlass.py`: Träger je 2 s (Kabeltest), Empfänger LNA 24/VGA 20, Pegel in dBFS.
Neuer Aufbau: HackRF – kurzes SMA-Kabel – Dämpfungsglied (2 W, bis 6 GHz) – HackRF.

| MHz | 30 dB, VGA 20 | 20 dB, VGA 20 | 20 dB, VGA 40 | 10 dB, VGA 40 | 10 dB, VGA 20 |
|---|---|---|---|---|---|
| 1,84 | −78,9 | −78,8 | −61,3 | −60,6 | |
| 3,6 | −81,0 | −82,2 | −62,5 | −59,1 | |
| 7,1 | −82,2 | −80,9 | −62,9 | −58,9 | |
| 14,2 | −82,0 | −80,5 | −61,8 | −51,2 | |
| 21,2 | −81,3 | −80,9 | −61,5 | −51,4 | |
| 28,5 | −80,9 | −80,2 | −63,0 | −50,9 | |
| 50,3 | −83,3 | −81,3 | −63,2 | −50,4 | |
| 144,3 | −77,6 | −72,0 | −54,6 | −41,9 | |
| 432,3 | −71,7 | −61,7 | | | −49,1 |
| 1296,3 | −60,9 | −51,3 | | | −40,0 |
| 2320,3 | −41,6 | −31,0 | | | −17,3 |
| 3400,3 | −61,3 | −52,4 | | | −41,3 |
| 5760,3 | −78,1 | −71,8 | −52,4 | −41,1 | |

Auswertung:
- 30 → 20 dB: +10 ± 1 dB (432–3400 MHz) – die beiden Glieder stimmen zueinander.
- 20 → 10 dB: +11 … +13,7 dB (14 MHz – 5,8 GHz) – das 10-dB-Glied dämpft vermutlich nur ≈ 8 dB.
  Absolutwerte nur mit Bezugsmessung ohne Glied (Buchse-Buchse-Verbinder) bestimmbar.
- Wo sich beim Tausch nichts ändert (KW/6 m/2 m/6 cm bei TX-VGA 20, 160–40 m auch bei VGA 40), überwiegt
  das direkte Übersprechen zwischen den Geräten (USB, Gehäuse) – das Kabelsignal liegt darunter. Unter
  10 MHz gibt der HackRF kaum etwas ab.
- Für Tests: KW bis 2 m mit TX-VGA 40, 70 cm bis 6 cm mit TX-VGA 20 (10-dB-Glied); 13 cm mit VGA 40
  würde den Empfänger übersteuern.

## L5 – alle Bänder, alle Betriebsarten (23.11.2026, 15:04–16:50 UTC)

10-dB-Glied, Empfänger LNA 24/VGA 20. Lauf 1 (160 m – 2 m, TX-VGA 40): **37 von 38** dekodiert;
Lauf 2 (70 cm – 6 cm, TX-VGA 20): **22 von 23**. Nicht dekodiert: 20 m JT65A und 13 cm JT65C.

Ursachen und Behebung (JT65/JT4):
1. Die gemeldete Frequenz wanderte von Minute zu Minute (994 → 312 Hz, unabhängig vom Band): Der VHF-Pfad
   des WSJT-X-Decoders meldet auch Kandidaten ohne Dekodierung (ft = 0) mit dem Text eines früheren
   Kandidaten. Jetzt nur ft ≥ 1 (Tiefensuche ab Güte 3), überlappende schwächere Dekodierungen verworfen.
2. Starke Signale (27 dB S/N) wurden nicht gefunden, weil der Rest der Minute nach dem frühen
   Dekodierzeitpunkt ohne Daten ist – der Decoder schätzt dann ein Rauschniveau nahe null. Jetzt werden
   solche Abschnitte mit Grundrauschen gefüllt (Mitschnitt `slot_live.py --mitschnitt`).

Wiederholung JT65 (16:59–17:04 UTC): **6 von 6** – 20 m JT65A 1509 Hz, 2 m JT65B 1477 Hz, 70 cm JT65B
(231 Hz, Nebenlinie, s. `docs/hackrf.md`), 23 cm JT65C (723 Hz, Nebenlinie), 13 cm JT65C 1546 Hz,
6 cm JT65C 1584 Hz.

**Gesamt: alle Einträge der Bandtabelle von 160 m bis 6 cm live dekodiert** (FT8, FT4, JT65A/B/C, JT4F/G,
Q65-30A/30B/30C/60A–D, MSK144/MSK144-30).

## J3 – JTTY auf allen JTTY-Frequenzen (23.11.2026, 17:06–17:11 UTC)

`jtty_live.py`, „CQ DO6SJR CQ“ (1 Rahmen) und „DO6SJR 599 JO31 TU“ (3 Rahmen), 10-dB-Glied; KW TX-VGA 40,
6 cm TX-VGA 20. 160/80/40/30/20/17/15/12/10 m: **18 von 18** Nachrichten vollständig (1478–1508 Hz);
6 cm (5760,090 MHz): 2 von 2 (1591 Hz, Ablage +91 Hz = 0,016 ppm); 13 cm siehe J1/J2.

## Q1 – QO-100 im Labor (23.11.2026, 17:13 UTC)

`qo100_live.py`: QO-100 auf 13 cm abgebildet („LNB“ 8089,5 MHz → Downlink = Uplink-Frequenz), Bake BPSK
400 Bit/s auf 2400,250 MHz und FT8 auf 2400,0415 MHz, beide mit künstlicher LNB-Ablage +7000 Hz; TX-VGA 0.
Bakennachführung: eingerastet nach 4 s, gemessen +7044,0 … +7044,5 Hz (±0,3 Hz; +44 Hz Geräteablage),
S/N 65–68 dB. FT8 mit weich nachgeführtem Kanal dekodiert bei **1500,0 Hz** (−3 dB, DT +0,03 s) ✓.

## V1 – DATV DVB-S live (23.11.2026, 17:14 UTC)

`datv_live.py`: Testbild (ffmpeg, H.264 640×480, MP2) → DVB-S 333 kS/s FEC 1/2, 2350,000 MHz (Mitte
2350,5 MHz), TX-VGA 0, 10 dB. Empfang 4 s: **792 fehlerfreie TS-Pakete**, Trägerablage +30 Hz; ffprobe:
H.264 640×480, MP2, Dienst „DO6SJR JO31JF“ von DO6SJR; Bild mit Kennung dekodierbar ✓.
MER nur 7,3 dB (offline 27,8 dB) – die Trägernachführung des Prüfempfängers ist für das Phasenrauschen
des HackRF zu träge; für fehlerfreien Empfang genügt es. Unabhängige Gegenprobe (leandvb, MiniTiouner)
und DVB-S2/DVB-T live stehen aus.

## S1/C1 – SSTV, CW-Bake und Tune auf weiteren Bändern (23.11.2026, 17:15–17:25 UTC)

| Band | SSTV Robot36 | CW-Bake (Korrelation) | Tune |
|---|---|---|---|
| 20 m (VGA 40) | 240/240 Zeilen, Abweichung 34/255 (verrauscht) | – | – |
| 2 m (VGA 40) | 1. Versuch kein Bild, 2. Versuch 240/240, 15/255 ✓ | 0,978 ✓ | ✓ |
| 70 cm (VGA 20) | 240/240, 8,6/255 ✓ | 0,980 ✓ | ✓ |
| 23 cm (VGA 20) | – | 0,980 ✓ | ✓ |

## V2 – DVB-S2 und DVB-T live (23.11.2026, ab 17:30 UTC)

`datv_live.py` mit Prüfempfängern (`modi/datv/dvbs2_empfang`, `modi/datv/dvbt_empfang`), 2350,000 MHz,
10-dB-Glied. Mit TX-VGA 0 waren die breiten DATV-Signale nur ≈ 9 dB über dem Rauschen (daher in V1 nur
7,3 dB MER); mit **TX-VGA 20**:

| Norm | Einstellung | Ergebnis | MER | ffprobe |
|---|---|---|---|---|
| DVB-S | 333 kS/s, 1/2 | 584 Pakete fehlerfrei | 18,3 dB | – |
| DVB-S2 | QPSK 1/2, Kurzrahmen, Piloten | **119/119 Rahmen**, 549 Pakete | 17,7 dB | H.264 640×480, MP2, „DO6SJR JO31JF“ |
| DVB-S2 | 8PSK 2/3, Normalrahmen, Piloten | **45/45 Rahmen**, 1284 Pakete | 17,6 dB | H.264, MP2, Dienst ✓ |
| DVB-T | 2 MHz, QPSK 1/2, SI 1/4 | 1752 Pakete fehlerfrei | 11,0 dB | H.264 640×480, MP2, „DO6SJR JO31JF“ |
| DVB-T | 2 MHz, 16QAM 1/2, SI 1/4 | 1288 Pakete fehlerfrei | – | H.264, MP2, Dienst ✓ |

Prüfempfänger: DVB-S2 mit differentieller Kopfsuche, Pilot-Frequenzschätzung, Gold-Entwürfelung, Max-Log-LLR
und Min-Sum-LDPC; DVB-T mit Präfix-Synchronisation, Pilotmuster und Kanalschätzung. Gefundene Fehler:
Frequenzschätzung Kopf-zu-Kopf mehrdeutig bei Normalrahmen (→ Zwischenstufe über Pilotblöcke),
Symbolschlupf durch Taktunterschied (→ jeder Rahmenbeginn einzeln gesucht).
Einschränkung: Sender und Prüfempfänger stammen aus derselben Feder; eine Gegenprobe mit fremdem
Empfänger (leandvb, MiniTiouner, DVB-T-Stick) steht aus.

## V3 – Gegenprobe DATV mit SDRangel (23.11.2026, 18:38–18:45 UTC)

Unabhängiger Empfänger: SDRangel 7.23.2, DATV-Demodulator (leansdr), auf dem unteren HackRF …2f566163
(2350,3 MHz, 2 MS/s, LNA 24/VGA 20, Bias-T aus), Transportstrom per UDP mitgeschnitten. Sender:
`datv_live.py --nur-senden`, 2350,000 MHz, 333 kS/s, TX-VGA 20, 10-dB-Glied, je 15 s.

| Norm | SDRangel-Bericht | Transportstrom (ffprobe) |
|---|---|---|
| DVB-S, QPSK 1/2 | videoDecodeOK, MER 18,5 dB | H.264 640×480, MP2, „DO6SJR JO31JF“; Bild mit Kennung |
| DVB-S2 QPSK 1/2, kurz, Piloten | MODCOD erkannt (QPSK, 1/2), videoDecodeOK, MER 14,2 dB | H.264 640×480, MP2, Dienst ✓ |
| DVB-S2 8PSK 2/3, normal, Piloten | MODCOD erkannt (8PSK, 2/3), videoDecodeOK, MER 14,6 dB | H.264 640×480, MP2, Dienst ✓ |

Damit sind DVB-S und DVB-S2 gegen eine fremde Umsetzung bestätigt (PL-Kopf/MODCOD, Gold-Verwürfelung,
LDPC/BCH, BB-Rahmen, 8PSK-Abbildung und -Verschachtelung). DVB-T: SDRangel hat keinen DVB-T-Empfänger –
Gegenprobe mit einem DVB-T-Stick o. ä. steht aus.

## V4 – Gegenprobe DVB-T mit GNU Radio (23.11.2026, 18:46 UTC)

Unabhängiger Empfänger: GNU Radio 3.10.12 (Homebrew), DVB-T-Empfangskette aus gr-dtv
(`dvbt_ofdm_sym_acquisition` → FFT → `dvbt_demod_reference_signals` → `dvbt_demap` →
`dvbt_symbol_inner_interleaver` → `dvbt_bit_inner_deinterleaver` → `dvbt_viterbi_decoder` →
`dvbt_convolutional_deinterleaver` → `dvbt_reed_solomon_dec` → `dvbt_energy_descramble`),
`werkzeuge/messung/dvbt_gegenprobe_gnuradio.py`, auf den Live-Aufnahmen aus V2 (2 MHz, SI 1/4, FEC 1/2):

| Aufnahme | TS-Pakete | Sync | TEI gesetzt | ffprobe |
|---|---|---|---|---|
| QPSK | 2064 | 100 % | 0 | H.264 640×480, MP2, „DO6SJR JO31JF“ |
| 16QAM | 4272 | 100 % | 0 | H.264 640×480, MP2, Dienst ✓; Bild mit Kennung |

Damit sind **DVB-S, DVB-S2 und DVB-T** gegen fremde Umsetzungen bestätigt.

## T1 – PSK31 und RTTY auf allen Bändern (23.11.2026, 21:52–22:24 UTC)

`werkzeuge/messung/klartext_live.py --tabelle --kabeltest`: alle PSK31- und RTTY-Einträge der
Bandtabelle bis 6 cm (3 cm liegt über dem Bereich des HackRF), oberer HackRF …2e517453 sendet
(TX-VGA 40 bis 2 m, 20 ab 70 cm, Verstärker aus), unterer …2f566163 empfängt (LNA 24/VGA 20), Kette wie in
der App (Kanal → USB → Modem), Text „CQ CQ de DO6SJR DO6SJR JO31jf pse k“, Signal auf Dial + 1500 Hz.

Drei Läufe, dazwischen Korrekturen am Empfänger:

1. 28/29: Text überall richtig, aber 2–4 Müllzeichen nach dem Ende (Rauschsperre zu träge); 80 m RTTY ohne
   erstes Zeichen. → Pegelsperre (schließt sofort, wenn das Signal endet), Sperre bei RTTY je Zeichen,
   längerer Vorspann (PSK 1,5 s, RTTY 1 s Mark + 4 × LTRS); PSK-Taktlage wurde in einer Lage nie neu
   bewertet (behoben).
2. 28/29: kein Müll mehr; 6 cm RTTY mit zwei Fehlern bei 90 Hz Ablage (RTTY hatte noch keine AFC).
   → RTTY-AFC: Fang über das Tonpaar im Spektrum (±100 Hz), fein über die Phasendrehung der Tonfilter.
3. 27/29 (Tabelle): 160 m … 13 cm alle fehlerfrei, ohne Vor- und Nachlauf; 6 cm PSK31 und RTTY verlieren
   das erste Wort.

| Band | Modus | Signal MHz | Ablage Hz (AFC) | Text |
|---|---|---|---|---|
| 160 m | PSK31 | 1,8395 | −4 | ✓ |
| 80 m | PSK31 / RTTY | 3,5815 / 3,5915 | +4 / −1 | ✓ ✓ |
| 40 m | PSK31 / RTTY | 7,0415 / 7,0445 | 0 / +15 | ✓ ✓ |
| 30 m | PSK31 / RTTY | 10,1435 / 10,1465 | −15 / −11 | ✓ ✓ |
| 20 m | PSK31 / RTTY | 14,0715 / 14,0845 | +1 / −19 | ✓ ✓ |
| 17 m | PSK31 / RTTY | 18,1015 / 18,1045 | +7 / −13 | ✓ ✓ |
| 15 m | PSK31 / RTTY | 21,0715 / 21,0845 | −22 / +12 | ✓ ✓ |
| 12 m | PSK31 / RTTY | 24,9215 / 24,9245 | +6 / −2 | ✓ ✓ |
| 10 m | PSK31 / RTTY | 28,1215 / 28,0845 | +8 / +22 | ✓ ✓ |
| 6 m | PSK31 / RTTY | 50,2915 / 50,3015 | +13 / −27 | ✓ ✓ |
| 2 m | PSK31 / RTTY | 144,1395 / 144,1415 | −19 / −13 | ✓ ✓ |
| 70 cm | PSK31 / RTTY | 432,0895 / 432,1415 | +7 / −14 | ✓ ✓ |
| 23 cm | PSK31 / RTTY | 1296,1395 / 1296,1415 | +18 / +22 | ✓ ✓ |
| 13 cm | PSK31 / RTTY | 2320,1395 / 2320,1415 | +58 / +62 | ✓ ✓ |
| 6 cm | PSK31 / RTTY | 5760,1395 / 5760,1415 | +101 / +102 | erstes Wort fehlt |

Ablagen: bis 2 m ±25 Hz (Abstimmstufen beider Geräte, zusammen bis ±30 Hz). Ab 23 cm wächst die Ablage
mit der Frequenz und über die Zeit (6 cm: 44 → 71 → 90 → 101 Hz in 30 min) – ≈ 0,02 ppm Restfehler
zwischen den beiden Geräten nach Stunden Betrieb (Aufwärmen, siehe `docs/hackrf.md`), nicht das Modem.
Bei 100 Hz liegt das Signal am Rand des Fangbereichs (PSK31 ±50 Hz in Schritten, RTTY ±100 Hz); in der
App setzt ein Klick auf die Spur im Wasserfall die RX-Frequenz. Abhilfe für Mikrowelle: ppm neu messen.

Simulation (S/N in 2500 Hz, mit Rauschen vor und nach dem Signal, Rauschsperre an): PSK31 fehlerfrei bis
−6 dB (ohne Sperre bis −8 dB), PSK63 −3 dB, PSK125 −2 dB; RTTY 45 Bd ≥ 95 % Zeichen bis −3 dB. AFC-Fang
PSK31 ±50 Hz (auch an der Fehlrast ±Baud/2), RTTY ±90 Hz. Im reinen Rauschen (120 s) keine Ausgabe.

## T2 – Gegenprobe RTTY mit SDRangel (23.11.2026, 22:30–22:55 UTC)

Unabhängiger Empfänger: SDRangel 7.23.2, RTTY-Demodulator (ITA2, 45,45 Bd, 170 Hz, Mark oben, Unshift on
Space), Zeichen per UDP mitgeschnitten.

- **Datei (ohne Funk):** HAM-Operator-Toolbox-RTTY als IQ-Datei (48 kS/s, Signal +1 kHz) über eine Dateiquelle →
  SDRangel dekodiert fehlerfrei „RYRYRY CQ CQ DE DO6SJR DO6SJR JO31JF PSE K 599 001 73“ (mehrfach in
  Schleife). Damit stimmen Baudot-Code, Umschaltung, Bitlänge, Stoppbits und Polarität mit einer fremden
  Umsetzung überein.
- **Live über Kabel** (`klartext_live.py --nur-senden`, 2320,1415 MHz, TX-VGA 20): SDRangel auf dem unteren
  HackRF liefert nur Bruchstücke („DE DS…R“). Ein FileSink-Mitschnitt desselben Empfangs ist dagegen in
  Ordnung – der HAM-Operator-Toolbox-Empfänger liest ihn fehlerfrei. Im Dateitest dekodiert SDRangel bei +1 kHz
  Kanalablage, bei +14 kHz nicht; live gelang es auch nahe der Mitte nicht zuverlässig. Ursache liegt im
  Live-Empfangsweg von SDRangel, nicht im Sendesignal.
- **SDRangel als Sender** (24.11.2026, 23:02–23:07 UTC; oberer HackRF, Mitte 2320,9 MHz, Filter 1,75 MHz,
  VGA 20, Kanal −758,5 kHz → 2320,1415 MHz soll), Empfang mit HAM Operator Toolbox auf dem unteren HackRF:
  - SDRangel sendet tatsächlich bei **2320,15187 MHz** (+10,37 kHz, ≈ 4,5 ppm; im Band, Filterbereich ab
    2320,035 MHz). Im Breitband-Mitschnitt gefunden; HAM-Operator-Toolbox-Empfänger danach auf diese Frequenz gestellt.
  - **PSK31-Modulator → HAM Operator Toolbox:** „CQ CQ de DO6SJR DO6SJR JO31jf pse k“ samt CR/LF davor und danach
    fehlerfrei, Restablage < 0,5 Hz. Varicode, Zeichentrennung, Phasenlage und Hüllkurve stimmen überein.
  - **RTTY-Modulator → HAM Operator Toolbox:** „RYRYRY CQ CQ DE DO6SJR DO6SJR JO31JF PSE K 599“ richtig; danach
    „PPQ UE“ statt „001 73“ – SDRangel sendet nach einem Leerzeichen kein neues FIGS (bei
    `unshiftOnSpace` 1 und 0 gleich), ein Empfänger mit Unshift on Space liest die Ziffern dann als
    Buchstaben. Baudot-Code, Bitlänge und Polarität stimmen.

  - **Mit Schalter „Unshift on Space“ aus** (`klartext_live.py --ohne-usos`, 24.11.2026, 23:15 UTC):
    „RYRYRY CQ CQ DE DO6SJR DO6SJR JO31JF PSE K 599 001 73“ vollständig richtig. (Ein Lauf davor brach bei
    „JO“ ab: der Sender wurde nach 18 s abgeschaltet, SDRangel beginnt mit einigen Sekunden Verzug; der Rest
    kam zu Beginn des nächsten Laufs.)

Ergebnis: PSK31 in beide Richtungen bzw. gegen SDRangel bestätigt (SDRangel → HAM Operator Toolbox live), RTTY
HAM Operator Toolbox → SDRangel (Datei) und SDRangel → HAM Operator Toolbox (live) bestätigt; die Ziffern nach Leerzeichen
liest HAM Operator Toolbox mit „Unshift on Space“ aus richtig.

Hinweis: Ein PATCH mit `logEnabled` und Dateiname am RTTY-Demodulator ließ SDRangel abstürzen; nach dem
Neustart war der gespeicherte Zustand (FileInput, AudioInput) unverändert.

## T3 – Olivia auf allen Bändern (24.11.2026, nach 23:20 UTC)

`klartext_live.py --tabelle --kabeltest --nur-modi OLIVIA-8-250,OLIVIA-16-500,OLIVIA-32-1000`: alle
Olivia-Einträge bis 6 cm, oberer HackRF sendet (TX-VGA 40 bis 2 m, 20 ab 70 cm, Verstärker aus), unterer
empfängt, Text „CQ CQ de DO6SJR DO6SJR JO31jf pse k“, Signalmitte auf Dial + 1500 Hz.

| Band | Modus | Ablage (Raster 15,6 Hz) | Sync (σ) | Text |
|---|---|---|---|---|
| 80 m, 40 m, 30 m | 8/250 | +16 / 0 / −16 Hz | 21 | ✓ ✓ ✓ |
| 20 m | 32/1000 | −16 Hz | 21 | ✓ |
| 17 m, 15 m, 12 m, 10 m | 8/250 | 0 / −16 / 0 / +16 Hz | 20–22 | ✓ ✓ ✓ ✓ |
| 6 m, 2 m, 70 cm, 23 cm | 16/500 | +16 / 0 / 0 / 0 Hz | 19–20 | ✓ ✓ ✓ ✓ |
| 13 cm | 16/500 | +31 Hz | 21 | ✓ |
| 6 cm | 16/500 | +47 Hz | 19 | ✓ |

**14 von 14 fehlerfrei**, auch 6 cm (Geräteablage; Olivia sucht ±4 Tonabstände). Simulation (S/N in
2500 Hz, Rauschen vor und nach dem Signal): 8/250 bis −15 dB, 16/500 und 32/1000 bis −13 dB fehlerfrei;
im reinen Rauschen (120 s) keine Ausgabe. Eine Gegenprobe mit einer fremden Umsetzung (fldigi) steht aus –
SDRangel hat kein Olivia; Kodierung und Tonlage folgen dem Quelltext von fldigi (`pj_mfsk.h`).

## T4 – Gegenprobe Olivia mit fldigi (24.11.2026)

Unabhängige Umsetzung: fldigi 4.2.13 (Homebrew), eigene Konfiguration, Audio „File I/O only“ (keine
Ausgabe, kein Funkgerät), gesteuert über XML-RPC (Modus, Träger 1500 Hz, Empfangstext) und das Menü
File → Audio → Playback / TX generate. Dateien mit 8 kS/s, Text jeweils zweimal hintereinander.

| Richtung | Modus | Ergebnis |
|---|---|---|
| HAM Operator Toolbox → fldigi | 32/1000 | „HAM TOOLBOX OLIVIA 32/1000 TEST de DO6SJR JO31jf 0123456789 pse k“ zweimal vollständig ✓ |
| HAM Operator Toolbox → fldigi | 8/250 | zweite Wiederholung vollständig; Anfang fehlte, solange nur ein Leerblock vorweg ging |
| fldigi → HAM Operator Toolbox | 8/250 | „FLDIGI OLIVIA 8/250 TEST de DO6SJR JO31jf pse k“ vollständig ✓ |

Damit sind Walsh-Kodierung, Verwürfelung, Bitverteilung, Gray-Kodierung, Tonlage und Symboltakt gegen
fldigi bestätigt. Angepasst nach der Probe:
- Sender: drei Leerblöcke vorweg (fldigi rastet erst nach 2–3 Blöcken ein) und zwei danach (fldigi gibt
  einen Block erst mit dem folgenden aus).
- Empfänger: Der Block, der vor der vollständigen Lagemessung endet, wird nachträglich ausgegeben (fldigi
  beginnt sofort mit Text); bei pendelnder Lage wird aus beste−1 … beste+1 der Block mit der höchsten Güte
  genommen. Liegen vor einer fldigi-Aussendung mehrere Sekunden Rauschen, fehlt das erste Zeichen – wie
  bei fldigi selbst.

Wiederholung nach den Änderungen (24.11.2026, mittags; drei Leerblöcke vorweg, zwei danach, neue
Blockauswahl): `klartext_live.py --tabelle --kabeltest` mit allen Olivia-Einträgen 80 m … 6 cm –
**14 von 14 fehlerfrei**, Synchronisation 18–23 σ. Ablage auf 6 cm jetzt −31 Hz (am Vorabend +47 Hz):
Die Restablage zwischen den beiden HackRF wandert über Stunden.

## T5 – Feld-Hell live und gegen fldigi (24.11.2026, 12:15–12:40 UTC)

**Live** (`klartext_live.py --tabelle --kabeltest --nur-modi HELL`, ausgewertet mit dem Prüfleser
`hell.lesen`): erster Lauf **12 von 12** Bändern 80 m … 6 cm fehlerfrei. Nach der Anpassung des
Zeichensatzes (s. u.) 11 von 12: 6 cm unlesbar. Messung mit `durchlass.py`: Ablage jetzt +325 Hz auf 6 cm
und +127 Hz auf 13 cm – dieselbe Verschiebung von ≈ 0,056 ppm zwischen den beiden HackRF, dazu ±8 Hz
Wandern der Linie während der Aussendung (vorher eine Größenordnung weniger). Feld-Hell filtert ±180 Hz,
das Signal lag außerhalb; Olivia 16/500 rastete um ganze Töne versetzt ein (Suchbereich ±125 Hz) und
lieferte Unsinn. Mit nachgeführter Kalibrierung (Sender +0,451 statt +0,395 ppm) 6 cm wieder fehlerfrei.
Ursache ist der Referenztakt der Geräte, nicht die Modems.

**Gegenprobe mit fldigi 4.2.13** (FELDHELL, Träger 1500 Hz, Wiedergabe bzw. Aufnahme über File → Audio):
- fldigi → HAM Operator Toolbox: Bild des HAM-Operator-Toolbox-Empfängers lesbar: „FLDIGI FELD HELL TEST DE DO6SJR JO31JF
  0123456789“ ✓. fldigis Zeichen belegen nur ≈ 11 der 14 Elemente je Spalte, darüber/darunter frei.
- HAM Operator Toolbox → fldigi: zunächst lesbar, aber oberste Punktzeile abgeschnitten („T“ wie „I“), weil unsere
  Zeichen alle 14 Elemente füllten. Zeichensatz angepasst (Punkte auf Elemente 2 … 12, wie fldigi):
  fldigi zeigt „HAM TOOLBOX FELD HELL TEST DE DO6SJR JO31JF 0123456789“ vollständig ✓.

Simulation (S/N in 2500 Hz): Prüfleser fehlerfrei bis −10 dB, Buchstaben bis ≈ −12 dB erkennbar.

## K3 – Neue Kalibrierung nach Drift (24.11.2026, 13:35–13:50 UTC)

Anlass: T5 – die beiden HackRF lagen 0,056 ppm weiter auseinander als am Vortag (6 cm +325 Hz).

Empfänger …2f566163 mit Antenne gegen LTE (`lte_kalibrierung.py`, LNA 24/VGA 16, Verstärker aus):

| Träger | Ergebnis |
|---|---|
| 796 MHz | +0,108 ppm |
| 806 MHz | +0,094, +0,092 ppm |
| 816 MHz | +0,135 ppm |
| 2650 MHz | +0,116 ppm |

Mittel **+0,11 ppm** (Vortag +0,20). Danach Kabel zurück; Sender …2e517453 über Kabel gegen den Empfänger
(`durchlass.py`, TX-VGA 20) auf 432,3 / 1296,3 / 2320,3 / 5760,3 MHz: mit +0,395 ppm −18 / −49 / −49 /
−125 Hz → Ausgleichsgerade −0,022 ppm → **+0,373 ppm**. Kontrolle mit +0,373/+0,11: +12 / −18 / −3 Hz
(Abstimmauflösung). 6 cm Hell und Olivia 16/500 danach fehlerfrei.

Folgerung: Die Referenzen beider Geräte wandern über einen Tag um ≈ 0,1 ppm; auf 6 cm sind das ≈ 600 Hz.
Für Mikrowelle vor Messreihen kurz mit `durchlass.py` prüfen.

Hinweis: Die Einstellungsdatei der App war am 24.11. um 00:11 durch eine Prüfung mit dem Hauptfenster
überschrieben worden (behoben, siehe Changelog); sie wurde mit den neuen Werten wiederhergestellt.

## T6 – KG-STV (24.11.2026)

**Gegenprobe mit dem Originalprogramm** (KG-STV 1.0.1 von JJ0OBZ): sechs Aufnahmen aus der Sammlung des
Projekts multiplatform-KGSTV (nur lokal verwendet, nicht im Repository), dekodiert mit `modi/kgstv`:

| Aufnahme | Ergebnis |
|---|---|
| MSK, Text | „TEST3>The Quick Brown Fox Jumps Over The Lazy Dog 0123456789“, CRC ✓ |
| 4-FSK, Text | dasselbe ✓ |
| MSK ohne / mit Faltungscode, Bild | Rufzeichen „TEST3“, **300/300** Kacheln |
| 4-FSK ohne / mit Faltungscode, Bild | Rufzeichen „TEST3“, **300/300** Kacheln |

Die Datenmenge der Originalkacheln (112 365 Bit) entspricht unserer Kodierung desselben Bildes (112 457 Bit,
sc = 10); das Bild stimmt inhaltlich mit dem Referenzbild überein (mittlere Abweichung 13 Stufen in
detailreichen Kacheln, flache Flächen nahezu gleich – vermutlich eine etwas anders skalierte Vorlage).
4-FSK: Die Phasendifferenz an den Symbolgrenzen ließ in der MP3-Aufnahme ≈ 1 % Symbolfehler; mit kohärenter
Entscheidung (alle Abtastwerte je Symbol, Phasennachführung) fehlerfrei.

**Simulation** (S/N in 2500 Hz, 100 Kacheln): MSK ohne Fehlerschutz 100/100 ab 10 dB; MSK CONV 88/100 bei
4 dB; 4-FSK ohne Fehlerschutz 96/100 bei 16 dB; 4-FSK CONV 71/100 bei 10 dB. 4-FSK verkraftet ±150 Hz Ablage.

**Live über Kabel** (`klartext_live.py --nur-modi KG-STV`, Rufzeichen + 40 Kacheln + Kurznachricht,
TX-VGA 40 bis 2 m, 20 ab 70 cm):

| Einstellung | Ergebnis |
|---|---|
| MSK | 40 m … 6 cm vollständig; 80 m 39/40 Kacheln |
| 4-FSK | 10 m … 13 cm vollständig; 15/20/40 m 35–39/40; 80 m nichts; 6 cm 14/40 (Ablage +103 Hz, Wandern) |
| 4-FSK + CONV | 40 m, 20 m vollständig; 6 cm 38/40; 80 m 30/40 |

4-FSK ohne Fehlerschutz braucht ≈ 16 dB; unter 10 MHz ist der HackRF-Pegel klein und das Übersprechen
zwischen den Geräten hoch (siehe L4), auf 6 cm wandert die Frequenz. Für schwache Signale CONV wählen.

## V5 – DATV-Empfang in Echtzeit mit Bild (24.11.2026)

`datv_live.py --strom`: Sender wie V2 (ffmpeg-Testbild H.264 640×480 + MP2, 2350,000 MHz, TX-VGA 20,
Verstärker aus, Kabel mit 10-dB-Glied, Kalibrierung K3); Empfänger ist der fortlaufende Empfänger der App
(`DvbsStrom` mit C-Kern, Bild über ffmpeg) in Echtzeit am unteren HackRF (LNA 16, VGA 20), Signal neben
der Gerätemitte. Je 20 s:

| Einstellung | Empfangsrate | Pakete | fehlerhaft | Bilder | MER | Ablage | verworfene Blöcke |
|---|---|---|---|---|---|---|---|
| 333 kS/s, FEC 1/2 | 2,664 MS/s | 4068 | 0 | 468 | 14,5–21,5 dB | ±8 Hz | 0 |
| 1000 kS/s, FEC 2/3 | 4 MS/s | 16 378 | 0 | 489 | 11,0–14,4 dB | −9 … +44 Hz | 0 |
| 250 kS/s, FEC 7/8 | 2 MS/s | 5353 | 0 | 487 | 14,5–21,9 dB | ±9 Hz | 0 |

Je Lauf eine Akquise, Sync durchgehend, RS musste nichts korrigieren. Mitgeschnittener Transportstrom
(ffprobe): H.264 640×480, MP2, Dienst „DO6SJR JO31JF“; dekodiertes Bild mit Kennung und Zeitstempel ✓.
Gegenüber V1 (MER 7,3 dB mit der trägen Offline-PLL bei TX-VGA 0) hier dauernd ≥ 11 dB.

## V6 – DVB-S2 und DVB-T in Echtzeit mit Bild (24.11.2026)

`datv_live.py --strom`, Aufbau wie V5 (2350,000 MHz, Kabel mit 10-dB-Glied, Verstärker aus). DVB-T ab dem
dritten Lauf mit Sender und Empfänger als getrennte Prozesse (`--nur-senden` / `--nur-empfangen`). Je 20 s:

| Norm | Einstellung | TX-VGA | Ergebnis | Bilder | MER |
|---|---|---|---|---|---|
| DVB-S2 | QPSK 1/2, kurz, Piloten, 333 kS/s | 20 | 797/797 Rahmen, 3684 Pakete | 457 | 14,6–20,9 dB |
| DVB-S2 | 8PSK 2/3, normal, Piloten, 1 MS/s | 20 | 827/827 Rahmen, 23 621 Pakete | 447 | 11,9–14,3 dB |
| DVB-T | QPSK 1/2, SI 1/4 | 20 | 16 601 Pakete, 0 fehlerhaft | 490 | 8,4 dB |
| DVB-T | 16QAM 1/2, SI 1/8 | 20 | 36 874 Pakete, 40 fehlerhaft (0,1 %) | 489 | 10,3 dB |
| DVB-T | 16QAM 2/3, SI 1/8 | 30 (RX-LNA 8) | 49 169 Pakete, 0 fehlerhaft | 490 | 11,2 dB |

Gefunden und behoben:
- 16QAM 2/3 scheiterte zuerst bei MER 10,3 dB: harte Entscheidungen brauchen ≈ 12,5 dB → weiche
  Entscheidungen (Max-Log-LLR, Viterbi mit int8-Werten), ≈ 2 dB Gewinn.
- Danach rastete DVB-T im reinen Empfangsprozess nicht ein: der Gleichanteil des Empfängers (45 dB über dem
  Rauschboden) lag nach dem Mischen knapp neben dem Signal und überdeckte die Präfix-Korrelation →
  Gleichanteil-Sperre vor dem Mischer.
- 16QAM brach nach ≈ 6 s ab: der DVB-T-Modulator (RS-Kodierung in Python) schaffte nur 0,7–1× Echtzeit,
  `DatvQuelle` füllte dann mit Nullen auf → RS-Kodierung im C-Kern, Modulator 5×.
- 10 dB mehr Sendepegel brachten nur 1 dB MER: die Strecke ist durch den Sender begrenzt (Gleichanteil in
  Bandmitte bei DVB-T, IQ-Fehler), nicht durch Rauschen.

## V7 – DATV nach der C-Umstellung (24.11.2026)

Aufbau wie V5/V6 (2350,000 MHz, Kabel mit 10-dB-Glied, Verstärker aus); Empfang mit C-Vorstufe, 16-Bit-Viterbi,
C-LDPC und C-Zellauswertung. Je 20 s:

| Norm | Einstellung | Ergebnis | Bilder | MER | Ablage |
|---|---|---|---|---|---|
| DVB-S | 333 kS/s, 1/2, TX-VGA 20 | 4068 Pakete, 0 fehlerhaft | 469 | 14,0–18,1 dB | −313 Hz |
| DVB-S2 | 8PSK 2/3, normal, 1 MS/s, TX-VGA 20 | 896/896 Rahmen, 25 593 Pakete | 486 | 11,6–12,7 dB | −288 Hz |
| DVB-T | 16QAM 2/3, SI 1/8, TX-VGA 30, LNA 8 | 49 157 Pakete, 0 fehlerhaft | 490 | 19,3 dB | −285 Hz |

DVB-T erreicht jetzt 19,3 dB MER statt 11,2 dB (V6): die C-Vorstufe sperrt den Gleichanteil des Empfängers
wirksamer. Die Ablage von ≈ −300 Hz in allen drei Läufen ist Drift der beiden HackRF gegenüber K3 (≈ 0,12 ppm);
die C-Vorstufe misst eine vorgegebene Ablage in den Tests auf ±5 Hz.

## K4 – Neue Kalibrierung (24.11.2026, nach V7)

Anlass: In V7 lagen die beiden HackRF ≈ 300 Hz auf 13 cm auseinander (≈ 0,12 ppm Drift gegenüber K3).

Empfänger …2f566163 mit Antenne gegen LTE (`lte_kalibrierung.py`, LNA 24/VGA 16, Verstärker und Bias aus):

| Träger | Ergebnis |
|---|---|
| 796 MHz | +0,268 ppm |
| 806 MHz | +0,245 ppm |
| 816 MHz | +0,280 ppm |
| 2650 MHz | +0,188 ppm |

Mittel **+0,245 ppm** (K3 +0,11). Danach Kabel zurück; Sender …2e517453 über Kabel gegen den Empfänger
(`durchlass.py`, TX-VGA 20) auf 432,3 / 1296,3 / 2320,3 / 5760,3 MHz: mit +0,373 ppm +27 / +12 / +50 / +150 Hz
→ Ausgleichsgerade +0,025 ppm → **+0,398 ppm**. Kontrolle mit +0,398/+0,245: −3 / −11 / −3 / +12 Hz
(Abstimmauflösung). In die Einstellungen der App eingetragen (Sicherung `einstellungen.toml.vor-k4`).

## V8 – ATV analog: AM-ATV und FM-ATV (24.11.2026, nach K4)

Aufbau wie K4: Sender …2e517453 (+0,398 ppm) → Kabel mit 10-dB-Dämpfungsglied → Empfänger …2f566163
(+0,245 ppm), Verstärker und Bias aus, TX-VGA 20, RX LNA 16 / VGA 20. Quelle: ffmpeg-Testbild mit Rufzeichen,
Empfänger der App (`AtvEmpfang`) in Echtzeit, `werkzeuge/messung/atv_live.py`.

| Art | Träger | belegt | Rate | Dauer | Pegel RX | Bilder | verworfen |
|---|---|---|---|---|---|---|---|
| AM-ATV (PAL B/G, Ton 5,5 MHz) | 434,250 MHz | 433,000–439,850 MHz | 10 MS/s | 20 s | −25 dBFS | 761 | 0 |
| FM-ATV (Ton-Unterträger 6,5 MHz) | 2340,000 MHz | 2331,05–2348,95 MHz | 20 MS/s | 20 s | −6 dBFS | 543 | 0 |
| FM-ATV | 1280,000 MHz | 1271,05–1288,95 MHz | 20 MS/s | 20 s | −22 dBFS | 518 | 0 |

Alle Bilder mit lesbarem Rufzeichen; AM-ATV bei −25 dBFS sichtbar verrauscht. Die FM-Sendequelle schaffte
zunächst nur 462 von 500 Vollbildern (39 ms je Vollbild); nach dem Zwischenspeichern von Bild-, Ton- und
Unterträger (ganzzahlige Schwingungen je Vollbild) 24 ms (AM 8 ms). Kontrolle FM-ATV 2340 MHz, 10 s:
253 Vollbilder gesendet, 380 Bilder empfangen.

## V9 – ATV-Empfang in Farbe und mit Ton (24.11.2026)

Aufbau wie V8 (K4, Kabel mit 10-dB-Glied, TX-VGA 20). Testbild testsrc2 (Farbbalken) mit Rufzeichen, Ton 1 kHz.

| Art | Träger | Dauer | Pegel RX | Bilder | Farbe | Ton (stärkste Frequenz) | verworfen |
|---|---|---|---|---|---|---|---|
| AM-ATV | 434,250 MHz | 15 s | −25 dBFS | 503 | ja | 1000 Hz über 14,9 s | 0 |
| FM-ATV | 2340,000 MHz | 15 s | −5 dBFS | 264 | ja | 1000 Hz über 14,9 s | 0 |
| FM-ATV (nach Korrektur) | 2340,000 MHz | 10 s | −5 dBFS | 173 | ja | 1000 Hz über 10,0 s | 0 |

Farbbalken in Farbton und Sättigung richtig; AM-ATV bei −25 dBFS verrauscht. Im ersten FM-Lauf erschienen bewegte
Teile doppelt: Bei 20 MS/s mit Farbe schafft der Bildfaden rund 17 Bilder/s, und es wurden Halbbilder
verschiedener Zeitpunkte gepaart. Seitdem werden nur Halbbilder aus demselben Abschnitt gepaart, sonst wird das
neueste Halbbild zeilenverdoppelt – danach ohne Doppelbilder.

## V10 – ATV mit Videodatei (Ton) und FM-Preemphase CCIR 405 (24.11.2026)

Aufbau wie V9. Quelle: Videodatei (testsrc2 720 × 576, Ton 440 Hz, AAC), Ton über einen zweiten ffmpeg-Prozess.

| Art | Träger | Dauer | Pegel RX | Bilder | Farbe | Ton (stärkste Frequenz) | verworfen |
|---|---|---|---|---|---|---|---|
| AM-ATV | 434,250 MHz | 15 s | −25 dBFS | 498 | ja | 440 Hz über 15,0 s | 0 |
| FM-ATV, Preemphase CCIR 405-1 | 2340,000 MHz | 15 s | −5 dBFS | 258 | ja | 440 Hz über 14,9 s | 0 |

Ton der Datei statt 1-kHz-Testton erkannt; FM-Bild mit Preemphase und Deemphase ohne Fehler.

## V11 – Packet Radio (AX.25, AFSK 1200 über FM) (24.11.2026)

Aufbau wie V8–V10 (K4, Kabel mit 10-dB-Glied), TX-VGA 40, RX LNA 24 / VGA 20. `werkzeuge/messung/packet_live.py`:
10 Aussendungen auf 144,800 MHz (FM ±3 kHz, belegt 144,7945–144,8055 MHz, je 0,67–0,73 s), abwechselnd
APRS-Position und APRS-Nachricht von DO6SJR-7 über WIDE1-1.

| Empfänger | Rahmen fehlerfrei |
|---|---|
| HAM Operator Toolbox (Kanal der App, FM/AFSK-Empfänger) | 10 von 10 |
| Direwolf 1.8.1 (`atest`) auf dem live demodulierten FM-Audio | 10 von 10 |

Offline-Gegenprobe vorher: HAM Operator Toolbox → Direwolf 5/5, Direwolf → HAM Operator Toolbox 2/2; Rauschtest von Direwolf
(`gen_packets -n 100`): Direwolf 38, HAM Operator Toolbox 37 Rahmen.

## V12 – EME-Doppler-Nachführung, Q65-60A auf 2 m (25.11.2026)

Aufbau wie zuvor: HackRF …2e517453 sendet, HackRF …2f566163 empfängt, Kabel mit Dämpfung, TX-VGA 0, Verstärker aus.
Skript `werkzeuge/messung/eme_doppler_live.py`, Dial 144,116 MHz, Ton 1000 Hz, Locator JO31jf, Gegenstation FN20.
Ein Kabel hat keinen Doppler: der Sender bildet ihn für einen Simulationszeitpunkt mit großem Doppler nach
(01.12.2026 10:52 UTC, Mond 264°/+11°, Echo −326 Hz, Weg zur Gegenstation −181 Hz) – auch als Rampe über die
Aussendung, wie er am Mond weiterläuft. Der Empfänger läuft wie in der App (Kanal → SlotSammler → Q65) und wird
mit `eme.versatz` jede Sekunde weich nachgeführt.


| Fall | Ablauf | TX-Versatz Hz | RX-Nachführung Hz | Erwartung Hz | gemessen Hz | Fehler Hz | S/N dB |
|---|---|---|---|---|---|---|---|
| 0 | Bezug ohne Doppler | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +1 |
| 1 | Echo, ohne Nachführung | -326.6 | +0.0 | -326.6 | -326.7 | -0.0 | +2 |
| 2 | Echo, RX nachgeführt | -326.9 | -326.9 | +0.0 | +0.0 | +0.0 | +2 |
| 3 | Gegenstation → ich, RX nachgeführt | -184.6 | -184.6 | +0.0 | +0.0 | +0.0 | +2 |
| 4 | ich → Gegenstation, TX vorab korrigiert | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +2 |

Ergebnis: 5 von 5 dekodiert, Abweichung gegen den Bezug höchstens 0,1 Hz.

Gefundene Fehler (behoben, vor der hier gezeigten Messung):
1. **Kanal nicht phasenstetig.** Der Mischer rechnete die Phase aus Frequenz × Abtastzahl seit Beginn; jede weiche
   Nachführung ließ sie springen (bei 200 s Laufzeit fast eine Umdrehung je 0,004 Hz). Q65 verlor das Signal.
   Betraf auch die Bakennachführung bei QO-100. Jetzt läuft die Phase mit der jeweils gültigen Frequenz weiter
   (`tests/test_kanal_nachfuehrung.py`).
2. **Senden ohne Doppler-Rampe.** Q65-60A verträgt schon 0,8 Hz Drift je Durchgang nicht (Mitschnitt offline:
   ohne Driftkorrektur keine Dekodierung, mit 0,0138 Hz/s einwandfrei). Die Vorkorrektur beim Senden gilt jetzt
   zur Mitte der Aussendung und läuft als Rampe mit (`_eme_tx_fuer`).

## V13 – FreeDATA (Protokoll 0.18), alle Modi über Kabel (25.11.2026)

Aufbau wie zuvor: HackRF …2e517453 sendet, HackRF …2f566163 empfängt, Kabel mit Dämpfung, TX-VGA 0, Verstärker aus.
Skript `werkzeuge/messung/freedata_live.py`, Dial 3,6025 MHz (USB, Signal 230 … 2770 Hz darüber). Gesendet über den
Sendepfad der App (Modulator → BurstQuelle), empfangen über den Empfangspfad der App (Kanal → USB-Demodulator →
funk.Empfaenger), gedeutet mit `rahmen.zerlegen`. libcodec2 aus dem Quelltext (codec2 310777b, `tools/codec2_bauen.sh`).

| Rahmen | Modus | Dauer s | Ergebnis | gedeutet als | S/N dB |
|---|---|---|---|---|---|
| CQ | signalling | 2.20 | ✓ | CQ | 6 |
| Bake | signalling | 2.20 | ✓ | BEACON | 10 |
| Ping an DO6SJR | signalling | 2.20 | ✓ | PING | 9 |
| ARQ öffnen an DO6SJR | signalling | 2.20 | ✓ | ARQ_SESSION_OPEN | 10 |
| Burst-Bestätigung (DATAC14) | signalling_ack | 0.69 | ✓ | ARQ_BURST_ACK | 2 |
| Daten Stufe 0 (datac4, 47 B) | datac4 | 5.39 | ✓ | ARQ_BURST_FRAME | 9 |
| Daten Stufe 1 (data_ofdm_500, 112 B) | data_ofdm_500 | 3.74 | ✓ | ARQ_BURST_FRAME | 13 |
| Daten Stufe 2 (datac1, 503 B) | datac1 | 4.40 | ✓ | ARQ_BURST_FRAME | 9 |
| Daten Stufe 3 (data_ofdm_2438, 1206 B) | data_ofdm_2438 | 5.40 | ✓ | ARQ_BURST_FRAME | 19 |

9 von 9 fehlerfrei.

Rahmen byte-gleich mit FreeDATA 0.18.2 (Referenz aus dem Original-Code, `tests/daten/freedata_referenz.json`); der
ARQ-Ablauf (Öffnen, Info, Bursts, Bestätigungen, Stufen) ist im Audiokanal-Prüfstand geprüft. Ein ARQ-Dialog über Funk
braucht Halbduplex an einem Gerät (folgt).

## V14 – Halbduplex an einem Gerät, FreeDATA-Dialog über Kabel (25.11.2026)

Beide HackRF sind je eine vollständige Station (Empfang → Kanal → USB → funk.Empfaenger → Station; Senden über
`Halbduplex`: Empfang pausiert, BurstQuelle, Empfang fortgesetzt), Kabel mit 40 dB Dämpfung, TX-VGA 0, 3,6025 MHz.
Skript `werkzeuge/messung/freedata_arq_live.py` (A = …2e517453 DO6SJR, B = …2f566163 DL1ABC).

Erster Versuch (direkter Wechsel stop_tx → start_rx am offenen Gerät): nach ≈ 40 Umschaltungen brach die Strecke um
≈ 40 dB ein, in beiden Richtungen und auf allen Bändern, auch für Skripte ohne Halbduplex; erst Abziehen und Einstecken
beider HackRF half (Träger danach wieder 50–53 dB über dem Rauschen im 30-Hz-Bin, `strecke_traeger.py`).
Behoben: `HackRF.umschalten()` beendet alle Ströme, wartet bis `hackrf_is_streaming` endet, schließt das Gerät und
öffnet es für die andere Richtung frisch.

Danach (zwei Läufe, zusammen 60 Umschaltungen, Strecke vorher und nachher 46–49 dB):

| Ablauf | Ergebnis | Dauer s |
|---|---|---|
| Ping A→B mit Antwort | ✓ | 5 |
| Nachricht A→B mit Bild (1500 B) | ✓ | 24 |
| Lesebestätigung B→A | ✓ | 17 |
| Antwort B→A | ✓ | 17 |

Umschaltungen RX/TX: A 11, B 11.

| Ablauf | Ergebnis | Dauer s |
|---|---|---|
| Ping A→B mit Antwort | ✓ | 5 |
| Nachricht A→B mit Bild (10612 B) | ✓ | 80 |
| Lesebestätigung B→A | ✓ | 17 |
| Antwort B→A | ✓ | 17 |

Umschaltungen RX/TX: A 19, B 19.

Damit ist der vollständige FreeDATA-ARQ-Dialog (Öffnen, Info, Bursts in Stufe 3, Schlussbestätigung, Lesebestätigung) live geprüft.

## V15 – EME-Echotest im Prüfbetrieb über Kabel (25.11.2026)

HackRF …2e517453 sendet den Ton (1500 Hz, 2,304 s) über den Sendepfad der App, HackRF …2f566163 empfängt über
`Empfang` → Kanal; Zyklen, Fenster und Auswertung mit `hamtoolbox.modi.echo.Ablauf` wie im Reiter EME → Echo. Prüfbetrieb:
Laufzeit 0, Empfangsfenster während der Aussendung. Dial 144,116 MHz, TX-VGA 0, Kabel mit 40 dB Dämpfung. Strecke
vorher 47–50 dB (`strecke_traeger.py`). Skript `werkzeuge/messung/echo_live.py`.

| Zyklus | S/N dB (2500 Hz) | gemittelt | Ablage Hz | Breite Hz | erkannt |
|---|---|---|---|---|---|
| 1 | +34.6 | +34.6 | -17.58 | 0.73 | ✓ |
| 2 | +34.9 | +34.7 | -17.58 | 0.73 | ✓ |
| 3 | +35.1 | +34.9 | -17.58 | 0.73 | ✓ |
| 4 | +34.9 | +34.9 | -17.94 | 0.73 | ✓ |
| 5 | +34.7 | +34.8 | -17.94 | 0.73 | ✓ |

5 von 5 erkannt.

Die Ablage (−17,6 … −17,9 Hz) ist der Frequenzunterschied der beiden HackRF auf 144 MHz (≈ −0,12 ppm Restfehler der
Kalibrierung); beim echten Echo senden und empfangen dieselben Oszillatoren, dieser Anteil fällt weg. Breite 0,73 Hz
(zwei Bins) wie bei einem Kabel ohne Libration. Laufzeit, Doppler und Libration sind mit nachgebildetem Mond in
`tests/test_echo.py` geprüft; ein echtes Echo braucht Antenne und Endstufe.

## V16 – Airplane Scatter: neue 23-cm-Einträge Q65-15A, Q65-30A, MSK144 (25.11.2026)

`werkzeuge/messung/slot_live.py --tabelle --kabeltest --baender "23 cm"`, TX-VGA 0, ppm wie K4 (TX +0,398, RX +0,245).

| Lauf | Q65-15A (1296,1600) | Q65-30A (1296,1650) | MSK144 (1296,3700) |
|---|---|---|---|
| 1 (≈ 25 min nach dem Neustecken beider HackRF) | ✗ | ✗ | ✓ +12 dB |
| 2 (≈ 2 min später) | ✓ +9 dB, −13 Hz | ✓ +11 dB, −10 Hz | – |

Lauf 1 bei Q65 vermutlich Wandern der frisch eingesteckten Oszillatoren (auf 1,3 GHz schon wenige Hz während der
Aussendung; MSK144 ist dagegen unempfindlich). Die Vorhersage (ADS-B, Geometrie, Durchgänge) ist mit echten
Netzdaten im Reiter geprüft; ein Funktest über Flugzeuge braucht Antennen.

## V17 – JS8 (JS8Call): Abfrage und mehrteilige Nachricht, alle Geschwindigkeiten (25.11.2026)

`werkzeuge/messung/js8_live.py --kabeltest --baender "20 m,2 m"`, TX-VGA 0, ppm wie K4 (TX +0,398, RX +0,245). Sender
DO6SJR über Sendefolge und `Aussendung` (ein Rahmen je Periode), Empfänger DL0TST über Kanal → SlotSammler →
libjs8c → Protokoll mit AUTO. Geprüft: alle Rahmen dekodiert, Antwort des Empfängers, Nachricht (Prüfsumme) im
Postfach. S/N in der Skala von JS8Call (rund 7 dB unter dem S/N in 2500 Hz).

| Band | Submodus | Gesendet | Rahmen | S/N dB (min) | Antwort beim Empfänger | ✓ |
|---|---|---|---|---|---|---|
| 20 m | Normal | DL0TST SNR? | 1/1 | 33 | DO6SJR SNR +33 | ✓ |
| 20 m | Normal | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 33 | DO6SJR ACK | ✓ |
| 20 m | Fast | DL0TST SNR? | 1/1 | 29 | DO6SJR SNR +29 | ✓ |
| 20 m | Fast | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 28 | DO6SJR ACK | ✓ |
| 20 m | Turbo | DL0TST SNR? | 1/1 | 20 | DO6SJR SNR +20 | ✓ |
| 20 m | Turbo | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 19 | DO6SJR ACK | ✓ |
| 20 m | Slow | DL0TST SNR? | 1/1 | 36 | DO6SJR SNR +36 | ✓ |
| 20 m | Slow | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 36 | DO6SJR ACK | ✓ |
| 2 m | Normal | DL0TST SNR? | 1/1 | 34 | DO6SJR SNR +34 | ✓ |
| 2 m | Normal | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 33 | DO6SJR ACK | ✓ |
| 2 m | Fast | DL0TST SNR? | 1/1 | 28 | DO6SJR SNR +28 | ✓ |
| 2 m | Fast | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 28 | DO6SJR ACK | ✓ |
| 2 m | Turbo | DL0TST SNR? | 1/1 | 20 | DO6SJR SNR +20 | ✓ |
| 2 m | Turbo | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 18 | DO6SJR ACK | ✓ |
| 2 m | Slow | DL0TST SNR? | 1/1 | 36 | DO6SJR SNR +36 | ✓ |
| 2 m | Slow | DL0TST MSG HELLO FROM HAM TOOLBOX 73 | 3/3 | 36 | DO6SJR ACK | ✓ |

16 von 16 vollständig.

## V18 – FT2 (Decodium) auf allen FT2-Frequenzen (26.11.2026)

`werkzeuge/messung/slot_live.py --tabelle --kabeltest --nur-modi FT2`, TX-VGA 0, ppm wie K4 (TX +0,398, RX +0,245).
Aussendung über die App-Kette (FT4-Phase mit doppeltem Takt), Empfang Kanal → SlotSammler → FT4-Decoder auf gedehntem
Audio. 15 von 15 Bändern der Region 1 dekodiert; 1,25 m (nur Region 2) wird in Region 1 zu Recht gesperrt.

| Band | Modus | Dial MHz | Ergebnis | S/N dB | DT s | Ablage Hz |
|---|---|---|---|---|---|---|
| 160 m | FT2 | 1.8430 | ✓ | +7 | +0.04 | +3 |
| 80 m | FT2 | 3.5680 | ✓ | +6 | +0.04 | -12 |
| 60 m | FT2 | 5.3600 | ✓ | +6 | +0.03 | +3 |
| 40 m | FT2 | 7.0620 | ✓ | +6 | +0.04 | +2 |
| 30 m | FT2 | 10.1440 | ✓ | +7 | +0.03 | -17 |
| 20 m | FT2 | 14.0840 | ✓ | +6 | +0.03 | -10 |
| 17 m | FT2 | 18.1080 | ✓ | +7 | +0.03 | -3 |
| 15 m | FT2 | 21.1440 | ✓ | +7 | +0.03 | +5 |
| 12 m | FT2 | 24.9230 | ✓ | +6 | +0.04 | +16 |
| 10 m | FT2 | 28.1840 | ✓ | +7 | +0.03 | +7 |
| 6 m | FT2 | 50.3160 | ✓ | +7 | +0.02 | +2 |
| 4 m | FT2 | 70.1570 | ✓ | +6 | +0.03 | -2 |
| 2 m | FT2 | 144.1770 | ✓ | +7 | +0.03 | -23 |
| 1,25 m | FT2 | 222.1770 | gesperrt | | | |
| 70 cm | FT2 | 432.1770 | ✓ | +7 | +0.03 | +14 |
| 23 cm | FT2 | 1296.1770 | ✓ | +7 | +0.04 | +7 |

15 von 16 dekodiert.

## V19 – Packet Radio 9600 Bd G3RUH über FM (26.11.2026)

Aufbau wie V11 (Kabel mit 10-dB-Glied), ppm wie K4 (TX +0,398, RX +0,245), TX-VGA 40, RX LNA 24 / VGA 20.
`werkzeuge/messung/packet_live.py --baud 9600 --frequenz 430.675 --anzahl 10`: 10 Aussendungen „PACKET-9600“
(FM ±3 kHz, rund 16 kHz breit, je 0,35 s), abwechselnd APRS-Position und APRS-Nachricht von DO6SJR-7 über WIDE1-1.
Sendephase mit 48 kS/s, Empfang über den Breitkanal der App (48 kS/s, Durchlass 12 kHz) und den G3RUH-Empfänger.

| Empfänger | Rahmen fehlerfrei |
|---|---|
| HAM Operator Toolbox (Breitkanal 48 kS/s, G3RUH) | 10 von 10 |

Gegenprobe mit Direwolf 1.8.1 (offline, Basisband 48 kHz): HAM Operator Toolbox → Direwolf (`atest -B 9600`) 5 von 5;
Direwolf (`gen_packets -B 9600 -r 48000`) → HAM Operator Toolbox 3 von 3 (dieselben 3 Rahmen, die Direwolf aus seiner eigenen
Datei liest). Verwürfler und NRZI-Reihenfolge passen damit zu Direwolf.

## V20 – Packet Radio verbindungsorientiert (AX.25 2.0), Halbduplex über Kabel (26.11.2026)

Aufbau wie V19 (Kabel mit 10-dB-Glied, TX-VGA 40, RX LNA 24 / VGA 20, ppm wie K4). Jede Seite ist eine
vollständige Station an einem HackRF im Wechselbetrieb wie in V14 (A = …2e517453 DO6SJR-1, B = …2f566163 DL1ABC,
„Anrufe annehmen“ an). `werkzeuge/messung/packet_verbindung_live.py`: A verbindet, schickt 568 Bytes (5 I-Rahmen,
Fenster 4), B antwortet mit 38 Bytes, A trennt.

Erster Versuch: B dekodierte nichts. Ursache im Messskript: die Sendequelle meldete „fertig“, sobald sie das letzte
Stück abgegeben hatte; das Abschalten schnitt den noch im Gerätepuffer liegenden Rahmenschluss (FCS, Flags) ab.
Behoben mit 0,4 s Stille danach und dem Ende-Signal des Geräts (wie `Aussendung` in der App).

| Ablauf | 1200 Bd, 144,800 MHz | 9600 Bd, 430,675 MHz |
|---|---|---|
| Verbindungsaufbau (SABM → UA) | ✓ 2 s | ✓ 2 s |
| Text A→B, 568 B (4 + 1 I-Rahmen, RR) | ✓ 10 s | ✓ 6 s |
| Antwort B→A, 38 B | ✓ 3 s | ✓ 3 s |
| Abbau (DISC → UA) | ✓ 2 s | ✓ 2 s |

Gesendet A: 1 SABM, 5 I, 1 RR, 1 DISC; B: 2 UA, 1 I, 2 RR – keine Wiederholung, kein REJ. Umschaltungen je Seite 5.

## V21 – FreeDV 700D, 700E, 1600 über Kabel (26.11.2026)

Aufbau wie V19, 3,630 MHz, ppm wie K4. `werkzeuge/messung/freedv_live.py --sekunden 30 --txvga 20`: Sender wie in
der App (`FreedvQuelle` mit Testrahmen und Textkanal „DO6SJR JO31jf HAM Operator Toolbox FreeDV Test“, Gerätemitte 100 kHz
neben dem Signal), Empfang wie in der App (Kanal → USB → `FreedvEmpfaenger`). Gezählt wird bis zum Ende der
Aussendung.

| Modus | Sync nach | SNR (Modem) | Bits | Bitfehler | Textkanal |
|---|---|---|---|---|---|
| 700D | 0,3 s | 9 dB* | 38 142 | 0 | ✓ |
| 700E | 0,3 s | 11 dB* | 40 424 | 0 | ✓ |
| 1600 | 0,5 s | 22 dB | 41 728 | 0 | – (mit Testrahmen ohne Text) |

\* Der SNR-Schätzer von 700D/700E sättigt bei rund 10 dB (offline ohne Rauschen ebenso).

Erste Läufe zeigten 1–3 % Bitfehler. Die Aufnahme des Kanals (offline reproduzierbar) ergab: während der
Aussendung kein Fehler; die Fehler entstanden erst nach dem Abschalten, solange das Modem noch synchron Rauschen
dekodierte. Das Skript zählt seither nur bis zum Ende der Aussendung. Lücken im Empfangsstrom: keine.

## V22 – WSPR, FST4W, FST4 über Kabel (26.11.2026)

Aufbau wie V19 (Kabel mit 10-dB-Glied), ppm wie K4. `werkzeuge/messung/slot_live.py --kabeltest`: Aussendung über die
App-Kette (`Aussendung`, Phase aus `betriebsarten.phase12`), Empfang über Kanal → SlotSammler → Dekodierer der App
(WSPR: Originaldekoder `wsprd`; FST4/FST4W: `fst4_decode` aus WSJT-X).

| Modus | Dial MHz | Audio Hz | Nachricht | Ergebnis | S/N dB | DT s | empfangen Hz |
|---|---|---|---|---|---|---|---|
| WSPR | 14,0956 | 1500 | DO6SJR JO31 10 | ✓ | +32 | +0,00 | 1509,0 (Mitte der Töne) |
| FST4W-120 | 14,0956 | 1500 | DO6SJR JO31 10 | ✓ | +30 | +0,03 | 1506,9 (Ton 0) |
| FST4-60 | 1,8366 | 800 | CQ DO6SJR JO31 | ✓ | +32 | +0,04 | 808,0 (Ton 0) |
| FST4-15 | 1,8366 | 800 | CQ DO6SJR JO31 | ✓ | +33 | +0,04 | 808,0 (Ton 0) |

4 von 4 dekodiert. Die Ablage von 7–9 Hz ist die Restablage der beiden HackRF (V18: −23 … +16 Hz je Band).

## V23 – M17 über Kabel (26.11.2026)

Aufbau wie V19 (Kabel mit 10-dB-Glied, TX-VGA 40, RX LNA 24 / VGA 20, ppm wie K4).
`werkzeuge/messung/m17_live.py --sekunden 5`: Sender wie in der App (`M17Quelle`: Präambel, LSF DO6SJR → @ALL,
125 Sprachrahmen Codec2 3200 aus einem Testsignal, Ende-Rahmen, EOT), Empfang über den Breitkanal der App
(48 kS/s) und `M17Empfaenger`.

| Frequenz | Rahmen | Sprachrahmen bitgenau | Rufzeichen | Ende-Kennung | Fehlermaß höchstens |
|---|---|---|---|---|---|
| 145,375 MHz | 126 von 126 | 125 von 125 | DO6SJR → @ALL | ✓ | 3,3 |
| 433,450 MHz | 126 von 126 | 125 von 125 | DO6SJR → @ALL | ✓ | 6,8 |

Erster Lauf: alle Sprachrahmen richtig, aber vor dem LSF und nach dem EOT einige aus Rauschen „dekodierte“ Rahmen
(Fehlermaß um 45, echte Rahmen < 7). Seither verwirft der Empfänger Rahmen mit einem Fehlermaß über 30 und gibt nach
zwei solchen die Synchronisation auf.

## V24 – Hörbetrieb USB/LSB/AM/FM über Kabel (27.11.2026)

Aufbau wie V23 (RX LNA 24 / VGA 20, ppm wie K4). `werkzeuge/messung/hoeren_live.py --wav-ordner …`: Der Sender
schickt je 4 s Testtöne, der Empfänger demoduliert wie in der App (Kanal 12 kS/s bzw. Breitkanal 48 kS/s →
`hoeren.Demodulator`). SSB: gleichzeitig 1000 Hz im richtigen und 1700 Hz im falschen Seitenband.

| Art | Dial MHz | TX-VGA | Ton Hz (soll) | Gegenseitenband | Pegel im Filter / Rauschen | Rauschsperre |
|---|---|---|---|---|---|---|
| USB | 144,300 | 40 | 990 (1000) | −55 dB | −4 / −77 dB | trennt |
| LSB | 7,100 | 20 | 1020 (1000) | −59 dB | −21 / −76 dB | trennt |
| AM | 7,195 | 20 | 800 (800) | – | −19 / −72 dB | trennt |
| FM | 145,500 | 40 | 1000 (1000) | – | +1 / −70 dB | trennt |

4 von 4. Die Ablage von 10–20 Hz bei SSB ist der Abstimmfehler des HackRF (wie V18). Das Skript maß im ersten Lauf das
Seitenband nur ±1,5 Hz um die Sollfrequenz und meldete deshalb −27/−17 dB; ausgewertet sind hier die
aufgenommenen WAVs mit ±40 Hz (seither auch im Skript).

## V25 – CW lesen über Kabel (27.11.2026)

Aufbau wie V24 (TX-VGA 0). `werkzeuge/messung/cw_live.py 7.010 144.050 --kabeltest --modus CW-<WpM>-3`: Bake
„VVV DE DO6SJR JO31JF“ mit 3 s Träger, Empfang über den Kanal der App, gelesen mit `CwLeser` am festen Ton und mit
automatischer Tonsuche.

| Tempo | 7,010 MHz (Ablage +1,5 Hz) | 144,050 MHz (Ablage −17 Hz) | Tastung (Korrelation) | S/N Träger (50 Hz) |
|---|---|---|---|---|
| 12 WpM | ✓ fest und automatisch | ✓ fest und automatisch | 0,987 / 0,986 | +51 / +50 dB |
| 25 WpM | ✓ fest und automatisch | ✓ fest und automatisch | 0,974 / 0,973 | +51 / +50 dB |
| 40 WpM | ✓ fest und automatisch | ✓ fest und automatisch | 0,970 / 0,969 | +51 / +50 dB |

Die Kennung kam in allen 12 Fällen richtig an. Der 3-s-Träger erschien dabei als „T“ am Ende und halbierte die
Tempoanzeige (6/12,6/20 WpM); seither zählen Töne über 1 s (und über 8 Punktlängen) nicht als Strich. Die
Korrektur ist mit Kunstsignalen geprüft (`tests/test_cw_lesen.py`), nicht erneut über Kabel.

## V26 – LoRa APRS über Kabel (27.11.2026)

Aufbau wie V25 (TX-VGA 40, RX LNA 24 / VGA 20). `werkzeuge/messung/packet_live.py --lora --frequenz 433.775
--anzahl 6`: Sender wie in der App (`packet.vorbereiten` → Phase 500 kS/s → Wellenform), Empfang über den Breitkanal
der App (250 kS/s) und `LoraAprsEmpfaenger` (SF 12, 125 kHz, CR 4/5, Sync-Wort 0x12).

| Pakete | Inhalt | Ergebnis | S/N (letztes) | Ablage | CRC-Fehler |
|---|---|---|---|---|---|
| 6 (je 2,5–2,8 s) | abwechselnd Position DO6SJR-7 und Nachricht an DL1ABC | 6 von 6 fehlerfrei | +15,4 dB | +14 Hz | 0 |

Sender und Empfänger stammen aus demselben Code; die Bit-Konventionen gegenüber handelsüblichen LoRa-Chips
(Weißung, Bitreihenfolge, CRC) sind damit noch nicht bestätigt.

## V27 – APRS-IS: iGate und JS8-Gateway mit je einer Positionsmeldung (27.11.2026)

`werkzeuge/messung/aprsis_live.py --rufzeichen DO6SJR --locator JO31jf`: je eine Meldung über Kabel empfangen und wie
in der App an rotate.aprs2.net weitergegeben; eine zweite, nur lesende Verbindung (Filter b/DO6SJR*) bestätigt sie.

| Weg | über Kabel | an APRS-IS | im Netz gesehen |
|---|---|---|---|
| iGate (LoRa APRS 433,775 MHz) | DO6SJR-7>APZHOT,WIDE1-1:!5113.75N/00647.50E-… | …,WIDE1-1,qAR,DO6SJR:… | ✓ unverändert |
| JS8 20 m Normal „@APRSIS GRID JO31JF“ | 2 Rahmen, +27/+26 dB | DO6SJR>APJ8CL,qAS,DO6SJR:=5113.75N/00647.50EG#JS8 JO31JF | ✓ als …,TCPIP*,qAC,T2PERTH |

Beim JS8-Weg schreibt der Server den Pfad um, weil Absender und angemeldetes Rufzeichen gleich sind (eigene Meldung
des Clients → qAC); für fremde Absender bleibt qAS. Der erste Durchlauf dekodierte JS8 nicht (Empfänger im Skript ohne
`oeffnen()` neu gestartet); die Wiederholung lief durch. Die Vergleichsprüfung im Skript verglich zuerst auch den Pfad
und meldete deshalb ✗; seither Absender und Inhalt.

## V28 – CAT-Transceiver Xiegu X6200 über Kabel (30.11.2026)

Erster Test mit einem CAT-Transceiver. Xiegu X6200 über USB-C → USB-A (C → C direkt am Mac wird nicht erkannt): CAT über
rigctld (Hamlib 3091, zweiter Port des CH342, 19200 Bd), Audio über die C-Media-Soundkarte des Geräts (48 kHz).
Aufbau: X6200 (0,5 W, Tuner aus) → −40 dB / 25 W → −10 dB → HackRF One. `werkzeuge/messung/slot_live.py --cat …
--dial 21074000 --kabeltest FT8`, FT8 „CQ DO6SJR JO31“ bei 1500 Hz auf 15 m.

| Richtung | Empfang | S/N | DT | Ablage |
|---|---|---|---|---|
| HackRF (TX-VGA 0) → X6200 (CAT, USB-D, Filter 2100 Hz) | ✓ | +4 dB | +0,11 s | +1,8 Hz |
| X6200 (0,5 W, Audiopegel 50 %) → HackRF (LNA 0, VGA 10) | ✓ | −7 dB | +1,05 s | −0,5 Hz |
| wie oben, mit `tx_verzug_ms` 950, HackRF LNA 8 / VGA 16 | ✓ | −6 dB | +0,09 s | +1,0 Hz |
| wie oben, Audiopegel 20 % | ✓ | −5 dB | +0,12 s | +1,8 Hz |
| HackRF → X6200 wie Zeile 1, AGC des X6200 aus | ✓ | +4 dB | +0,11 s | +0,8 Hz |

Richtung 1 lief mit eingeschalteter AGC des X6200 (Nutzer); Hamlib liest AGC, Vorverstärker, Abschwächer und
Kompressor beim X6200 nur als 0, per CAT also nicht prüfbar. PTT nach jeder Aussendung wieder aus, Frequenz und
Modus unverändert, rigctld beendet. Der Sendeweg des X6200 hat knapp 1 s Verzug (Audiopuffer, Umschaltung); seither
`tx_verzug_ms` = 950 als Vorgabe für CAT-Transceiver (Aussendungen mit Zeitraster beginnen so viel früher); damit
DT +0,09 s wie in Richtung 1. Mehr Empfangsverstärkung am HackRF (−7 → −6 dB), 20 % statt 50 % Audiopegel (−5 dB) und
AGC aus (+4 dB wie mit AGC) änderten die gemeldeten S/N-Werte kaum – Erklärung siehe unten.

**Einordnung der S/N-Werte:** Die S/N-Angabe des FT8-Dekoders (libftx) sättigt bei starken Signalen um 0 dB – schon
in den HackRF-Tests oben meldete er −1 dB bzw. −3 dB bei einem tatsächlichen Abstand von 65 dB. Die Werte +4/−5 dB
sagen hier also nichts über die Signalgüte. Gemessen am aufgezeichneten Slot (12 kS/s, Dial bei 0 Hz):
- Richtung 1, AGC aus: FT8-Töne etwa 29 dB je Bin über dem Empfängerrauschen des X6200; das Rauschen im Durchlass
  steigt während der Aussendung nur um etwa 1 dB.
- Richtung 2: FT8-Töne etwa 47 dB je Bin über dem Rauschboden, das Signal ist sauber. Während der Aussendung steigt
  der Rauschboden aber über den ganzen Kanal (−5 … +5 kHz, auch im unteren Seitenband) um etwa 30 dB –
  breitbandiges HF-Rauschen, kein Audio: Sendernebenrauschen des X6200 oder Übersteuerung des HackRF bei −23 dBm
  am Eingang (unterscheidbar mit mehr Dämpfung). Für den Betrieb unkritisch.

## V29 – X6200 in der laufenden App (30.11.2026)

HAM Operator Toolbox im Testordner (eigenes HAMTOOLBOX_HOME), Aufbau wie V28. Gerät über Einstellungen → Geräte → „Add CAT
transceiver …“ angelegt; „Test connection“: ✓ 21.074000 MHz, PKTUSB 2100 Hz; HAM Operator Toolbox startet und beendet rigctld
selbst. FT8 auf 15 m (21,074 MHz), Tx6 „CQ DO6SJR JO31“, Enable Tx im geraden Slot.

| Receiver | Transmitter | Slot (UTC) | Empfang | S/N | DT | Freq |
|---|---|---|---|---|---|---|
| X6200 | HackRF (TX-VGA 0, Labormodus) | 21:09:30 | ✓ „Check ✓ own transmission received“ | +3 dB | 0,1 s | 1500 Hz |
| HackRF (LNA 8, VGA 16) | X6200 (0,5 W) | 21:10:30 | ✓ (Einstieg in den laufenden Slot) | −4 dB | +0,6 s | 1503 Hz |
| HackRF | X6200 | 21:11:00 | ✓ | −6 dB | −0,4 s | 1502 Hz |
| HackRF | X6200 | 21:11:30 | mit Halt Tx nach wenigen Sekunden abgebrochen, PTT sofort aus | | | |

Empfang über den X6200 mit Spektrum, Wasserfall (Durchlass des Geräts sichtbar) und Pegelanzeige; Bandwechsel,
Halbduplex, Enable Tx und Halt Tx wie mit HackRF. Nach dem Beenden rigctld beendet, X6200 mit PTT aus.

Befunde:
- DT schwankt beim Senden über den X6200: im Messskript +0,09 s, in der App −0,4 s (gleicher Vorlauf 950 ms). Der
  Audioweg (PortAudio-Puffer beim Öffnen des Ausgangs) hat offenbar keinen festen Verzug; der Zeitpunkt sollte aus der
  Ausgabezeit der Soundkarte (DAC-Zeit im Rückruf) bestimmt werden statt aus einem festen Vorlauf.
- Im Wasserfall des HackRF ist während jeder Aussendung des X6200 der breitbandige Anstieg des Rauschbodens zu sehen
  (V28).
- Gefunden und behoben: Der Dialog schlug als seriellen Port einen Bluetooth-Lautsprecher vor; jetzt USB-Ports zuerst,
  Vorschlag der USB-Soundkarte, Knopf „Find port“ (fragt die USB-Ports nur lesend ab, fand /dev/cu.usbmodem…13).
- Der Labormodus lässt sich nicht im Hintergrund schalten (zwei Menüs „HAM Operator Toolbox“ in der Menüleiste); der Nutzer hat ihn
  von Hand eingeschaltet. Beim X6200 als Sender ist er nicht nötig (Sendeprüfung wie im Betrieb: Band, Bandplan,
  Klasse).

**Nachtrag – Sendezeitpunkt nach DAC-Zeit (30.11.2026, 21:24 UTC):** Der CAT-Treiber legt das Sendeaudio jetzt selbst
auf die geplante Uhrzeit (Ausgabezeit der Soundkarte aus PortAudio, wie Minimal-FTx mit ALSA), Aussendungen mit
Zeitraster schalten die PTT 1 s vor dem Signal (der X6200 bestätigt „Senden“ nach 0,5–1 s), Sendeverzug 0.
`slot_live.py --tx cat:X6200 … tx_verzug_ms=0`: ✓ ±0 dB, **DT +0,03 s**, 1502,3 Hz. Der feste Vorlauf von 950 ms ist
damit überflüssig; die Schwankung kam aus CAT-Befehlen, PTT und dem Öffnen der Ausgabe, nicht aus dem X6200.

## V30 – X6200: Sendung bricht nach ≈ 10 s ab (30.11.2026)

Bei PSK31 X6200 → HackRF fehlte wiederholt das Ende des Textes (89–94 %), RTTY und FT8/FT4 fielen kaum auf.
`werkzeuge/messung/cat_zeitlinie.py` zeichnet je eine PSK31-Aussendung (11,1 s) auf: Ereignisse des Treibers (CAT,
PTT, Soundkarte, Signal an der Buchse aus der DAC-Zeit), Sendezustand per CAT-Abfrage, HF-Hüllkurve am HackRF.
Zeiten relativ zum geplanten Signalbeginn:

| Lauf | PTT ein | HF beginnt | Signal an der Buchse | HF endet | PTT aus | Text |
|---|---|---|---|---|---|---|
| rigctld läuft, CAT-Abfrage alle 100 ms | −0,79 s | −0,67 s | 0,000 … 11,104 s | +11,13 s | +11,76 s | vollständig |
| rigctld startet in der Aussendung, mit Abfrage | −0,40 s | −0,35 s | +0,60 … 11,71 s | +11,75 s | +12,35 s | vollständig |
| rigctld läuft, **ohne** Abfrage | −0,77 s | −0,68 s | +0,23 … 11,33 s | **+9,48 s** | +11,98 s | Ende fehlt |

**Ergebnis:** Der X6200 beendet eine per CAT getastete Sendung nach etwa 10 s von selbst, wenn währenddessen kein
CAT-Verkehr kommt (Schutz gegen hängende PTT). Minimal-FTx fragt das Gerät ständig ab und war deshalb nicht
betroffen. Seither fragt der Treiber während des Sendens alle 0,5 s den Sendezustand ab (`PTT_HALTEN_S`) und
protokolliert, falls der Transceiver trotzdem abbricht. Der X6200 sendet 50–100 ms nach der bestätigten PTT; das Signal
liegt frühestens 0,3 s danach an der Buchse (`PTT_MINDEST_S`), sonst beginnt es entsprechend später, aber vollständig.
Die Frequenzablage von −20 Hz am HackRF ist dessen Abstimmraster (der X6200 sah den HackRF umgekehrt +22 Hz).

Bestätigung mit `klartext_live.py` (rigctld startet in der Aussendung, keine Abfrage im Skript, nur die des Treibers):
PSK31 X6200 → HackRF ✓ 100 % „CQ CQ de DO6SJR DO6SJR JO31jf pse k“, 1480,1 Hz (`--rx-ablage -20`).

Serie 15 m (FT4 21,140, PSK31 21,070, RTTY 21,083 MHz):

| Betriebsart | HackRF → X6200 | X6200 → HackRF |
|---|---|---|
| FT4 | ✓ +4 dB, DT +0,11 s | ✓ +4 dB, DT +0,02 s |
| PSK31 | ✓ 100 % (+22,7 Hz) | ✓ 100 % nach der Korrektur (vorher 89–94 %) |
| RTTY 45 Bd | ✓ 100 % | ✓ 100 % |

JS8, CW und FreeDV (je eine Aussendung je Richtung; `js8_live.py --nur-snr`, `cw_live.py --ohne-tune`,
`freedv_live.py --modi 700D --sekunden 15`):

| Betriebsart | HackRF → X6200 | X6200 → HackRF |
|---|---|---|
| JS8 Normal 21,078 MHz | ✓ +10 dB, DT +0,10 s | ✓ **+30 dB**, DT +0,02 s |
| CW-Bake 20 WpM 21,040 MHz | ✓ gelesen, Tastung r = 0,980, Träger S/N +36 dB (50 Hz) | ✓ gelesen, r = 0,907, S/N +61 dB |
| FreeDV 700D 21,180 MHz | ✗ Sync nach 0,6 s, aber BER 18 %, SNR −1,8 dB | ✓ Sync 1,8 s, SNR 6,4 dB, BER 1,9·10⁻⁴, Text ✓ |

Mit der Sendezustandsabfrage kommt der X6200 jetzt mit +30 dB an (JS8); die früheren −5 … −7 dB bei FT8 (V28) kamen
vom Abbruch nach ≈ 10 s.

FreeDV HackRF → X6200 geklärt: Rauschminderung, Notch und AGC am X6200 waren aus, keine Übersteuerung (Spitze 0,097
von 1,0), Takt der Soundkarte +4 … +8 ppm (60 s gemessen). Das Signal lag nur ≈ 4 dB über dem Empfängerrauschen
(Modem-SNR −1,9 dB): der HackRF gibt auf KW mit TX-VGA 0 sehr wenig ab, FreeDV verteilt die Leistung über 1 kHz
bei kleinerem Mittelpegel. Mit **TX-VGA 30**: ✓ Sync 0,4 s, SNR 9,6 dB, **BER 0**, Text ✓ (Spitze 0,75).
Damit alle Betriebsarten der Serie (FT8, FT4, PSK31, RTTY, JS8, CW, FreeDV) über den X6200 in beide Richtungen ✓.

Nachtrag – Frequenz am Gerät mitführen (30.11.2026, ohne Senden): App im Testordner, Empfang über den X6200 auf 15 m FT8.
Drehknopf 21,074 → 21,076 MHz: HAM Operator Toolbox folgt Schritt für Schritt (Abfrage alle 0,5 s). Bandwechsel am Gerät über
18,100 auf 14,074 MHz: HAM Operator Toolbox wechselt auf den FT8-Eintrag auf 20 m, Dial 14,074 MHz, Wasserfall und Slots laufen weiter.

Nachtrag – Hörbetrieb über CAT (01.12.2026, ohne Senden): Treiber schaltet den X6200 im Empfang um, Modus per CAT
zurückgelesen: LSB 2700 → LSB 2100 Hz, AM 6000 → AM 6600 Hz, FM 11000 → FM 12000 Hz, USB 2700 → USB 2100 Hz (der X6200
rundet auf seine Filterstufen); Audio kommt in jedem Modus an, danach zurück auf PKTUSB.

Nachtrag – Packet 300 Bd (KW-APRS) über CAT (01.12.2026): 20 m, USB-Dial 14,0996 MHz, Töne 1600/1800 Hz, je ein
APRS-Rahmen „DO6SJR-7>APZHOT,WIDE1-1:!5113.75N/00647.50E-HAM Operator Toolbox Test 01“ (2,0 s).

| Richtung | Ergebnis |
|---|---|
| HackRF (TX-VGA 30) → X6200 | ✓ 1/1 fehlerfrei |
| X6200 (0,5 W) → HackRF | ✓ 1/1 fehlerfrei; X6200 meldet beim Senden ALC 0,0, SWR 1,0 |

Ohne vorherigen Empfang wählte der Treiber die Dial 14,0998 MHz (Signal bei ≈ 1500 Hz Audio) statt 14,0996 MHz –
HF-Frequenz richtig, andere Audiotöne.

## V31 – HackRF mit Bandfilter-Haken auf 15 m, ohne Labormodus (01.12.2026)

Sendeprüfung wie in der App (Klasse A, kein Labormodus, keine Kabeltest-Freigabe), HackRF mit `bandfilter=1`
(`slot_live.py --bandfilter`), TX-VGA 30, Empfang über den X6200 (CAT), Aufbau wie V28.

| Signal | LO (Mitte) | Spiegel | Band | Empfang |
|---|---|---|---|---|
| FT8 21,0755 MHz | 21,1755 MHz | 21,2754 … 21,2756 MHz | 15 m 21,000–21,450 MHz | ✓ +4 dB, DT +0,11 s, 1499,2 Hz |

Ohne Haken sperrt die Freigabe mit „This transmitter cannot transmit on 15 m …“.

Schmale Bänder, LO dicht neben dem Signal (gleicher Aufbau, je eine FT8-Aussendung):

| Band | Signal | LO (Mitte) | Spiegel | Empfang |
|---|---|---|---|---|
| 40 m 7,000–7,200 | 7,0755 MHz | 7,0836 MHz | 7,0916 … 7,0918 MHz | ✓ +4 dB, DT +0,11 s |
| 30 m 10,100–10,150 | 10,1375 MHz | 10,12945 MHz | 10,1213 … 10,1215 MHz | ✓ +3 dB, DT +0,11 s |
| 60 m 5,3515–5,3665 | 5,3585 MHz | 5,3606 MHz (2 kHz neben dem Signal) | 5,3626 … 5,3628 MHz | ✓ +4 dB, DT +0,11 s |

Pegel von LO-Rest und Spiegel auf 60 m (`werkzeuge/messung/bandfilter_pegel.py`, eine FT8-Aussendung, X6200 mit AGC aus
nacheinander auf Signal, LO und Spiegel gestimmt, je 3 s, Leistung bei 1500 Hz Audio): LO-Rest **−21 dB**, Spiegel
**−3 dB** relativ zum Signal, Rauschen ohne Aussendung −9 dB. Der Spiegelwert ist ungewöhnlich hoch und noch nicht
gesichert (Rohdaten nicht gespeichert; mögliche Messartefakte durch das starke Signal 2,6 kHz neben der Abstimmung des
X6200). Prüfen: Spiegel spiegelverkehrt? Vergleich mit 15 m (LO 100 kHz neben dem Signal).

**Geklärt (zwei weitere Aussendungen mit Rohdaten):**

| Band | LO-Abstand | LO-Rest | Spiegel | Tonfolge im Spiegel |
|---|---|---|---|---|
| 60 m | 2 kHz | −21,2 dB | −2,5 dB | FT8-Folge zu 100 % spiegelverkehrt |
| 15 m | 100 kHz | −19,0 dB | −1,5 dB | FT8-Folge zu 100 % spiegelverkehrt |

Der Spiegel ist echt (spiegelverkehrte Tonfolge, unabhängig vom LO-Abstand): Der HackRF strahlt auf KW Signal und
Spiegel fast gleich stark ab – praktisch keine Spiegelunterdrückung. Mit Bandfilter-Haken liegt der Spiegel zwar im
Band, ist aber ein vollwertiges zweites Signal; für den Betrieb an einer Antenne so nicht brauchbar. Betrifft auch die
früheren KW-Tests im Labormodus (Spiegel dort nicht beachtet). Noch offen: Verhalten auf 6 m und höher.

## V32 – HackRF: Spiegel auf KW schwankt, I/Q-Korrektur nicht machbar (01.12.2026)

Versuch, den Spiegel des HackRF auf 15 m mit einer Vorverzerrung (x − k·x̄)/(1 + |k|) aufzuheben
(`werkzeuge/messung/iq_kalibrieren.py`, Dauerton 21,0755 MHz, LO 21,1755 MHz, Spiegel 21,2755 MHz, TX-VGA 30,
Bandfilter-Haken, ohne Labormodus; X6200 mit AGC aus hört auf den Spiegel).

- Das digitale Sendesignal von HAM Operator Toolbox ist sauber (Spiegel −191 dB); der Spiegel entsteht im HackRF.
- Kalibrierung (Phase, Betrag, fein): kein k besser als k = 0; mit k = 0 am Anfang −23,7 dB, nach ≈ 45 s −11,8 dB.
- Zeitverlauf (`--verlauf`, 60 s, alle 2 s Signal und Spiegel): Signal stabil 72–74 dB, **Spiegel springt
  zwischen −36 und −8 dB** von Messung zu Messung, ohne Trend. Erklärung: zwei Spiegelanteile mit wechselnder Phase
  (HackRF unter 2,15 GHz: zwei Mischstufen mit getrennten Oszillatoren). Die FT8-Werte −1,5 … −2,5 dB (V31) passen
  dazu (Spitzen).

Ergebnis: Eine feste I/Q-Korrektur kann nur einen Anteil aufheben – mit diesem HackRF auf KW nicht machbar. Die
Vorverzerrung bleibt im Treiber (k = 0, wirkungslos), das Skript als Messwerkzeug.

**6 m** (gleicher Aufbau ohne Bandfilter-Haken – das Filter passt dort ins Band; Ton 50,3145 MHz, LO 50,900 MHz,
Spiegel 51,4855 MHz, 60 s): Signal stabil, **Spiegel springt zwischen −37 und −7 dB** (unten Rauschboden des X6200).
Also nicht KW-spezifisch. Vermutung (nicht gemessen): betrifft alle Bereiche, in denen der HackRF über seine zweite
Mischstufe sendet (unter 2,15 GHz und über 2,75 GHz); 13 cm (2,32–2,45 GHz, direkt aus dem I/Q-Modulator) könnte sauber
sein. Messbar mit zwei HackRF: der Empfänger sieht Signal und Spiegel gleichzeitig im Breitband.

## Berichtigung zu V31 (Pegel) und V32 (01.12.2026)

Die AGC des X6200 stand bei allen Pegelmessungen von V31 und V32 auf **Auto** (Nutzer, am Display gesehen). Im
Protokoll stand „AGC aus“ – das war nicht geprüft (Hamlib liest die AGC beim X6200 nur als 0). Mit AGC regelt der
X6200 nach jedem Umstimmen nach; gemessen wurde 0,25 … 0,6 s danach. Daher **nicht belastbar**:

- die Spiegelpegel −1,5 … −2,5 dB (V31) und LO-Rest −19 … −21 dB,
- die Schwankungen −37 … −7 dB auf 15 m und 6 m (V32) – können das Nachregeln der AGC sein,
- das Ergebnis „I/Q-Korrektur nicht machbar“.

Gültig bleibt: der Spiegel existiert (Tonfolge spiegelverkehrt), alle Dekodierergebnisse. Neu zu messen mit AGC aus
(am Display bestätigt) oder mit zwei HackRF (Signal und Spiegel gleichzeitig im Breitband, ohne AGC). Auch frühere
Pegelangaben über den X6200 im Empfang (V28–V30: „AGC aus“) beruhten auf einer ungeprüften Annahme.

## V33 – Spiegel des HackRF mit AGC aus (01.12.2026)

Aufbau wie V31: HackRF (TX-VGA 30, Bandfilter-Haken) → −10 dB → −40 dB → X6200. Am Display vom Nutzer bestätigt: AGC aus,
Vorverstärker und Dämpfung aus, USB.

| Band | Messung | LO-Rest | Spiegel |
|---|---|---|---|
| 60 m (Dial 5,357 MHz) | FT8, je 3 s | −45,5 dB | −26,0 dB |
| 15 m (Dial 21,074 MHz) | FT8, je 3 s | −43,9 dB | −23,6 dB |
| 15 m | Dauerton 30 s, alle 2,2 s | – | −23,2 … −23,5 dB (zweimal −21,8 dB) |
| 6 m (Dial 50,313 MHz) | Dauerton 30 s, alle 2,2 s | – | −27,6 … −28,0 dB (zweimal −26 dB) |

Der Spiegel ist **stabil**. Die Schwankungen aus V32 (−37 … −7 dB) kamen von der AGC. Das Signal kommt auf allen
Bändern mit fast genau demselben Pegel an (79,2/79,3 dB, FT8 100,8/100,9 dB). Vermutlich begrenzt der Audioweg des
X6200. Dann ist das echte Signal stärker, und die Werte sind eine **obere Grenze** für den Spiegel: Er liegt
mindestens 22 dB unter dem Signal. Eine I/Q-Korrektur lässt sich damit sinnvoll einmessen.

## V34 – I/Q-Vorverzerrung des HackRF eingemessen, 15 m (01.12.2026)

Aufbau wie V33 (AGC, Vorverstärker, Dämpfung am X6200 aus). Nachtrag zu V33: Das Signal war im Audioweg des X6200
übersteuert (Spitze 1,0, über 120 000 Proben am Anschlag); die Spiegelwerte dort sind nur eine obere Grenze. Ein
erster Einmessversuch mit Startwert aus diesem Verhältnis (|k| ≈ 0,07) fand nichts – alle Versuche verstärkten den
Spiegel.

Neues Verfahren (`iq_kalibrieren.py`): nur die Spiegelleistung bei k, k ± r, k ± jr messen; da sie quadratisch in k
ist, folgt k direkt, ohne Bezug auf das Signal. Drei Schritte, etwa 20 s Dauerton auf 21,0755 MHz:

| Schritt | r | k |
|---|---|---|
| 1 | 0,050 | −0,0115 − 0,0114j |
| 2 | 0,005 | −0,0096 − 0,0100j |
| 3 | 0,005 | −0,0107 − 0,0094j |

Ergebnis: **Spiegel um 14,6 dB schwächer** (gemessen −25,1 → −39,7 dB gegenüber dem übersteuerten Signal). Die
Schritte stimmen auf ±0,001 überein. |k| = 0,014 bedeutet: Der Spiegel liegt ohne Korrektur in Wahrheit bei etwa
−37 dB (das übersteuerte Signal täuschte −25 dB vor), mit Korrektur bei etwa −52 dB. Das Signal verliert rechnerisch
0,1 dB. Offen: ob k auf anderen Bändern, bei anderem TX-VGA und über die Zeit gleich bleibt.

## V35 – k aus 15 m auf 60 m und 6 m geprüft (01.12.2026)

Aufbau wie V34. Je etwa 10 s Dauerton: Spiegel ohne Korrektur, mit dem k aus V34 (−0,0107 − 0,0094j) und nach einem
Schätzschritt für das Band (`iq_kalibrieren.py --pruefen`). Pegel relativ zum übersteuerten Signal, Verbesserung
gegenüber ohne Korrektur:

| Band | ohne | mit k aus 15 m | k fürs Band | mit k fürs Band |
|---|---|---|---|---|
| 15 m (V34) | −25,1 dB | −14,6 dB | −0,0107 − 0,0094j | −14,6 dB |
| 60 m | −27,4 dB | −15,2 dB | −0,0113 − 0,0113j | −32,7 dB |
| 6 m | −29,2 dB | −19,1 dB | −0,0103 − 0,0104j | −22,6 dB |

Ein k gilt für alle drei Bänder (Phase −135 … −139°, Betrag 0,014 … 0,016) und bringt dort 15 … 19 dB. Fürs Band
eingemessen sind es 23 … 33 dB. Mittelwert der drei Bänder: k ≈ −0,0108 − 0,0104j. Über die Zeit ist k über etwa eine
Stunde (V34 → V35) stabil.

## V36 – Spiegel und LO-Rest auf 2 m … 6 cm mit zweitem HackRF (05.12.2026)

Sender HackRF …2e517453 (TX-VGA 20, Vorverstärker aus) → Kabel, 10 dB Dämpfung → Empfänger HackRF …2f566163 (keine AGC,
LNA 16, VGA 16; 13 cm mit LNA 0, weil der erste Lauf übersteuerte). Skript `werkzeuge/messung/spiegel_zwei_hackrf.py`
mit `--k=-0.0108,-0.0104 --einmessen`. Frequenzversatz beider Quarze +0,14 … +0,17 ppm. Pegel relativ zum Signal:

| Band | LO-Rest | Spiegel ohne | mit k aus KW (V35) | k fürs Band | mit k fürs Band |
|---|---|---|---|---|---|
| 2 m | −43 dB | −36,4 dB | −49,2 dB | −0,0078 − 0,0123j | −63,4 dB |
| 70 cm | −42 dB | −36,3 dB | −46,4 dB | −0,0090 − 0,0140j | −52,1 dB |
| 23 cm | −40 dB | −39,4 dB | −44,1 dB | −0,0054 − 0,0091j | −60,4 dB |
| 13 cm | −35 … −43 dB | −41,8 dB | −33,9 dB (schlechter) | −0,0020 + 0,0068j | −59,3 dB |
| 6 cm | −32 … −44 dB | −32,5 … −36,9 dB | −32,0 … −32,5 dB | nicht eingemessen | – |

Ergebnis:
- Ohne Korrektur liegt der Spiegel auf allen Bändern bei −32 … −42 dBc, der LO-Rest bei etwa −40 … −43 dBc
  (auf 13 cm und 6 cm schwankend).
- Das k aus KW hilft auf 2 m und 70 cm (10 … 13 dB), auf 23 cm nur 4 dB und verschlechtert 13 cm um 8 dB. k hängt also
  ab etwa 1 GHz von der Frequenz ab; fürs Band eingemessen sind −52 … −63 dBc erreichbar.
- 6 cm: Signal 35 dB schwächer als auf den anderen Bändern, die Schätzung von k lief ins Leere, Werte zwischen zwei
  Läufen bis 11 dB verschieden. Nicht belastbar; ob Dämpfungsglied und Kabel bis 6 GHz taugen, ist offen.

## V37 – Prüfplatz live (05.12.2026)

Aufbau wie V36: Sender HackRF …2e517453 (TX-VGA 20, Vorverstärker aus) → 10 dB Dämpfung → Messempfänger HackRF
…2f566163 (LNA 16, VGA 16; 13 cm LNA 0). Prüfplatz (`src/hamtoolbox/pruefplatz.py`) mit Einmessen der I/Q- und
LO-Korrektur je Band; 2 m zusätzlich über das Prüfplatz-Fenster (Start, Faden, Warnband, Speichern ins Gerät).
Ausgangsleistung nicht gemessen, mit −25 dBm angenommen (nur für die Bewertung). Pegel relativ zum Signal, „<“ =
unter der Messgrenze (Rauschen des Messempfängers + 10 dB, Rauschen etwa −68 … −71 dBc):

| Band | k (I/Q) | d (LO) | LO-Rest | Spiegel | 2f | 3f | 4f | 5f | Dauer |
|---|---|---|---|---|---|---|---|---|---|
| 2 m | −0,0080 − 0,0128j | −0,0007 − 0,0054j | < −60 | < −60 | −53 … −55 | < −59 | < −59 | < −59 | 37 s |
| 70 cm | −0,0074 − 0,0146j | −0,0010 − 0,0072j | −57,4 | −54,3 | −58,9 | < −60 | < −60 | < −60 | |
| 23 cm | −0,0051 − 0,0096j | −0,0046 − 0,0078j | < −56 | < −58 | < −61 | < −61 | < −61 | > 6 GHz | |
| 13 cm | −0,0027 + 0,0069j | −0,0102 + 0,0055j | < −61 | < −60 | −58,3 | > 6 GHz | > 6 GHz | > 6 GHz | 34 s |
| 6 cm | – | – | < −28 | < −28 | > 6 GHz | | | | |

- Mit den Korrekturen sinken Spiegel und LO-Rest auf 2 m um 23,5 bzw. 24,9 dB (LO-Rest V36 ohne Korrektur −43 dBc).
- k stimmt mit V36 überein (2 m −0,0078 − 0,0123j, 13 cm −0,0020 + 0,0068j); die LO-Korrektur ist neu.
- 6 cm: Rauschen schon bei −38 dBc (Signal zu schwach), Schätzung verworfen – wie V36 nicht belastbar.
- Oberwellen außerhalb der Bänder (288, 577, 721 MHz …) gemessen; Warnband und Verlauf zeigen das Abstimmen an.
- Alle Werte halten die deutschen Grenzen bei der angenommenen Leistung weit ein (Reserve > 40 dB). Für eine echte
  Freigabe muss die Ausgangsleistung gemessen werden.
