# Messprotokoll Phase 0

Board: Waveshare ESP32-C5-WIFI6-KIT-N32R8-U (ESP32-C5HR8 rev v1.2, 48-MHz-Quarz, MAC 10:bd:a3:e6:57:18).
Firmware: esp-sdr-zephyr v0.2.0, App `osmosdr_serial` mit `diag.conf` (Diagnosebus-Ring), Board `esp32c5_devkitc`
mit Overlay `firmware/esp32c5/boards/waveshare_c5_wifi6_kit.overlay`. Host: MacBook (Apple Silicon), native USB direkt.
Werkzeug: `apps/osmosdr_serial/tools/esdr_serial.py`. Antenne: keine (U.FL offen).

## S1 – USB-Durchsatz und Lückenlosigkeit (22.11.2026)

Einstellung: 250 kS/s, 8 bit, LO 2320,065 MHz, RX-Gain 40.

| Lauf | Dauer | Ergebnis |
|---|---|---|
| 1 | 60 s | 14 991 960 Samples = 249,8 kS/s, **kein Indexsprung**, Flags 0x0 |
| 2 | 600 s | erste 478 s lückenlos; dann zwei Lücken: bei Sample 119,55 M (0,55 M Samples = 2,2 s) und bei 129,73 M (31,3 M Samples = 125 s). Firmware meldet `rx_overflows 2` (Ausgabe-Warteschlange voll, Host hat nicht gelesen), `ring_runs 2` |

Bewertung: Die Lücken entstanden auf der Host-Seite (der Mac hat zeitweise nicht gelesen), nicht im Ring.
Ursache offen: Umstecken am USB (Hub) in diesem Zeitraum, Energiesparen/App Nap des Hintergrundprozesses.
| 3 | 600 s | Wiederholung mit `caffeinate -i`, fester Aufbau (C5 nativ allein am zweiten USB-Controller, HackRF + CH343 am Hub): 149 995 080 Samples = **250,0 kS/s, kein Indexsprung**, Flags 0x0, `ring_runs 1`, keine Überläufe |

**S1 bestanden:** 250 kS/s 8 bit laufen am MacBook 10 min lückenlos. Voraussetzung: Mac wach halten (`caffeinate`
bzw. später Energiespar-Sperre in der App) und während des Laufs nicht am USB umstecken.

HackRF am Hub: `hackrf_info` meldet Hardware r10, Firmware v2.4.0, „Hardware does not appear to have been
manufactured by Great Scott Gadgets“ (Nachbau) → eigene Kalibrierung zwingend.

## Kalibrierung des HackRF gegen LTE (22.11.2026, ca. 20:15 UTC)

Werkzeug: `werkzeuge/messung/lte_kalibrierung.py` (PSS-Korrelation, grobe Ablage aus dem zyklischen Präfix,
feine Ablage aus der Phasendrehung zwischen PSS im 5-ms-Abstand). Aufnahmen: `hackrf_transfer`, 20 MS/s, 0,4 s,
LNA 24–32 dB, VGA 16–24 dB, Vorverstärker aus, Antenne am HackRF. Vorher Übersichts-Sweep 700–2700 MHz
(`messdaten/phase0/sweep_lte.csv`): Band 20 und 8 mit 25–32 dB, Band 3/1/7 mit 14–18 dB über dem Rauschen.

| LTE-Träger | Zellgruppe N_ID_2 | PSS-Güte | Ablage in der Aufnahme | Fehler HackRF |
|---|---|---|---|---|
| 806,0 MHz (Band 20, 10 MHz) | 2 | 0,84 | −325,0 Hz | **+0,403 ppm** |
| 816,0 MHz (Band 20, 10 MHz) | 2 | 0,78 | −347,4 Hz | **+0,426 ppm** |
| 2650,0 MHz (Band 7, 20 MHz) | 0 | 0,73 | −936,4 Hz | **+0,353 ppm** |

Teilweise erfasste Träger (Güte < 0,4) wurden verworfen. Ergebnis: Der HackRF läuft **+0,39 ppm ± 0,04 ppm**
zu hoch (LO zu hoch → Signale erscheinen zu tief). Bei 2320 MHz sind das etwa +0,9 kHz, bei 5760 MHz etwa +2,3 kHz.
Die enge Übereinstimmung über drei Träger, zwei Bänder und mindestens zwei Zellen spricht für einen TCXO im
Nachbau. Offen: Drift nach dem Aufwärmen (Wiederholung nach 30 min Betrieb).

## R3/R5/R4 – Empfang eines HackRF-Trägers über Kabel (22.11.2026, 19:15–19:51 UTC)

Aufbau: HackRF → Kabel → 40 dB → Adapterkabel → U.FL des C5. HackRF `-c 127` (unmodulierter Träger) auf
2320,100 MHz, Vorverstärker aus. C5: LO 2320,065 MHz, 250 kS/s 8 bit, Werkzeuge `werkzeuge/messung/c5_rx.py`
und `ton_analyse.py`. Erwartete Tonlage mit HackRF-Fehler (+0,39 ppm = +905 Hz): +35 905 Hz.

**Pegel/Digitalverstärkung.** `esdr_serial.py rx` lässt die Digitalverstärkung auf 24 dB; bei 8 bit kommen dann nur
die Werte 0 und ±1 an (Ton und Spiegel gleich stark). Brauchbar: HF-Gain 40, Digitalverstärkung 30–42 dB (Firmware nimmt
höchstens 42). Ohne Signal rms 5 Zählwerte (−28 dBFS).

| HackRF TX-VGA | Ton über Rauschen (0,95-Hz-Bin) | Spiegel | Pegel C5 |
|---|---|---|---|
| 0 | 29 dB | −4,6 dB (4-bit-Fenster kaum genutzt) | −28 dBFS |
| 10 | 44 dB | −21 dB | −28 dBFS |
| 20 | 54 dB | **−38 dB** | −27 dBFS |
| 30 | 63 dB | −37 dB | −22 dBFS |
| 40 | 67 dB | −37 dB | −15 dBFS |

Arbeitspunkt für weitere Messungen: TX-VGA 30, C5 HF 40 / digital 30.

**Frequenzdrift – Ursache ist der C5, nicht der HackRF.**
- Lauf A (14 × 18 s fast durchgehend Empfang, HackRF sendet 5 min): Ton steigt 36 053 → 37 345 Hz (**+1,3 kHz in 4 min**,
  anfangs 12 Hz/s, am Ende 1–2 Hz/s).
- Lauf B (HackRF sendet 10 min durchgehend, C5 empfängt nur alle 2 min für 4 s): nach dem Abkühlen bleibt der Ton bei
  **36 262 ± 15 Hz** (t = 4…10 min) → der HackRF ist stabil. Innerhalb jeder 4-s-Aufnahme steigt der Ton aber um
  **25–35 Hz/s**: Sobald der C5 empfängt, erwärmt er sich und sein LO sinkt.
- Ablage des kalten C5: Ton +357 Hz über der Erwartung → LO **−0,15 ppm** (zu tief). Nach einigen Minuten Dauerempfang
  zusätzlich etwa −0,56 ppm.

Folgen: Bei 5760 MHz wären das anfangs 60–90 Hz/s und über Minuten mehrere kHz. Für FT8 braucht es (1) Dauerbetrieb des
Empfängers, damit der C5 im Wärmegleichgewicht bleibt, (2) laufende Driftnachführung in der Software, (3) ein Temperatur-
modell wie `--thermal` bei esp32-sdr-trx. Die Chiptemperatur meldet die Firmware noch nicht (`?`): `CONFIG_ESP_SDR_TEMP`
fehlt im Build. Nächster Schritt: Firmware mit Temperatursensor, 30 min Dauerempfang bis zum Gleichgewicht.

## R4 – 30 min Dauerempfang mit Chiptemperatur (22.11.2026, 19:55–20:26 UTC)

Firmware neu gebaut mit `CONFIG_SENSOR=y`, `CONFIG_ESP_SDR_TEMP=y` (Temperatur über `GET_CAL`, Auflösung 1 °C).
Werkzeug `werkzeuge/messung/c5_drift.py`: 60 Abschnitte à 30 s fast lückenlos, HackRF-Träger 2320,100 MHz durchgehend.
Rohdaten `messdaten/phase0/R4_drift_30min.csv`. Kein Indexsprung in 30 min.

| Zeit | Chiptemperatur | Ton im Basisband | mittlere Drift im 5-min-Fenster |
|---|---|---|---|
| 0,5 min | 29 °C | 36 320 Hz | 0–5 min: **+5,8 Hz/s** (anfangs +12,6) |
| 5,5 min | 31 °C | 37 931 Hz | 5–10 min: +1,7 Hz/s |
| 10,6 min | 32 °C | 38 391 Hz | 10–15 min: +0,9 Hz/s |
| 20,8 min | 32 °C | 38 798 Hz | 15–25 min: +0,5 Hz/s |
| 30,4 min | 32 °C | 39 026 Hz | 25–30 min: **+0,35 Hz/s** |

- Gesamt **+2,7 kHz = 1,17 ppm in 30 min**; das LO des C5 sinkt beim Erwärmen. Kein Gleichgewicht nach 30 min.
- Der Sensor steht ab Minute 8 auf 32 °C, die Frequenz wandert danach noch um 0,8 kHz → Sensor zu grob (1 °C) und/oder misst
  nicht dort, wo der Quarz sitzt. Ein reines Temperaturmodell reicht damit nicht; eine einfache e-Funktion passt nicht
  (mindestens zwei Zeitkonstanten: Minuten und deutlich über 15 min).
- Bezogen auf eine FT8-Aussendung (12,64 s) nach 25 min: ca. 4 Hz bei 2320 MHz, ca. 11 Hz bei 5760 MHz; in den ersten Minuten
  das Zehnfache. FT8-Tonabstand 6,25 Hz.

Folgerung: Ohne Gegenmaßnahme ist FT8 auf 6 cm mit diesem Board nicht verlässlich. Möglichkeiten:
(1) Nachführung aus dem Signal (Bake, Referenzträger oder Frequenzen dekodierter Stationen), (2) Vorwärmen und Dauerbetrieb,
(3) **externer 48-MHz-TCXO** am Modul (Offene Frage 9) – bisher der einzige Weg, der das Problem an der Ursache löst,
(4) Q65 statt FT8 auf 6 cm (driftverträglicher).

## R1 – Empfang auf 6 cm (22.11.2026, ca. 20:35 UTC)

HackRF-Träger jeweils 100 kHz über dem LO des C5 (LO = Frequenz + 65 kHz), Vorverstärker aus, Kabel + 40 dB
(Spezifikation des Dämpfungsglieds bei 5,7 GHz noch offen). C5 digital 42 dB.

| Frequenz | HackRF TX-VGA | C5 HF-Gain | Ton über Rauschen | Spiegel |
|---|---|---|---|---|
| 5760,1 MHz | 30 | 40 | 22 dB (4-bit-Fenster kaum genutzt) | −1 dB |
| 5760,1 MHz | 40 | 50 | 51 dB | −37,8 dB |
| 5760,1 MHz | 40 | 60 | 55 dB | −37,9 dB |
| 5760,1 MHz | aus | 60 | kein Ton (nur Rauschspitze 19 dB) | – |
| 5650,1 MHz | 40 | 60 | 53,5 dB | −37,2 dB |
| 5850,1 MHz | 40 | 60 | 55,2 dB | −36,4 dB |

**Der C5 empfängt das ganze 6-cm-Band (5650–5850 MHz)**, mit gleichem Spiegelabstand wie auf 13 cm. Gegenüber 2320 MHz
braucht es etwa 20 dB mehr HF-Gain (bzw. hat der Aufbau ~20 dB mehr Verlust: HackRF-Ausgang, Kabel, Dämpfungsglied).
Die erwartete Drift beim Erwärmen ist sichtbar: Ton 42,2 → 44,9 kHz in rund 1 min (etwa 2,5-fach gegenüber 2320 MHz).
Aus der ersten Messung: C5-LO bei 30 °C etwa −0,86 ppm (−4,9 kHz bei 5760 MHz).

## T1/T2/T8 – Erste Aussendungen des C5 (22.11.2026, 21:30–21:40 UTC)

Werkzeug `werkzeuge/messung/c5_tx.py` (CPU-getaktetes Senden, 125 kS/s × 4 = 500 kS/s DAC, Ton bei LO + 30 kHz,
Bandsperre 2320–2450/5650–5850 MHz, Abschalten auch bei Abbruch, Kontrolle über `tx_samples` der Firmware).
Alle Aussendungen nur in Kabel + 40 dB + HackRF.

- **Versehentliche Kurzaussendung:** Beim Prüfen der Bandsperre 1 s Ton auf 2400,030 MHz (Amplitude 20/127, TX-Stufe 0),
  unangekündigt, nur ins Kabel.
- **2320 MHz: keine Aussendung möglich.** Die Bibliothek (v0.2.0, `tx_range()` in `lib/esp_sdr/src/esp_sdr_paced.c`) lässt
  am C5 nur 2400–5900 MHz zu und lehnt den Start ab. Das erste Skript bemerkte das nicht und schrieb 63 s Daten, die die Firmware
  nicht abnahm; der HackRF empfing nichts. Für 2320 MHz muss diese Grenze in einem eigenen Patch gesenkt und das Senden dort
  erst gemessen werden.
- **2420 MHz, Amplitude 20/127, TX-Stufe 0, 8 s:** gesendet 995 905 Samples (7,97 s). HackRF bei 2419,9 MHz, 2 MS/s.

| Größe | Wert |
|---|---|
| Ton über Rauschen (HackRF, 122-Hz-Bins) | 57 dB |
| Ablage am Anfang (nach HackRF-Korrektur) | −2,7 kHz (−1,1 ppm) |
| **Drift während der Aussendung** | **−259 Hz/s, 2,1 kHz in 8 s** (Erwärmung des Sendezweigs) |
| LO-Durchgriff (2420,000 MHz) | −47 dBc |
| Spiegel (2419,970 MHz) | −47 dBc |
| **Replik Ton − 500 kHz** (2419,53 MHz) | **−17 dBc** |
| Replik Ton + 500 kHz (2420,53 MHz) | −24 dBc |

Die Repliken bei Ton ± 500 kHz sind Abbilder der DAC-Rate (500 kS/s), nur durch den Halteglied-Abfall gedämpft. Sie fehlen in
der Aufnahme vor Sendebeginn, stammen also vom C5. Ihre Dämpfung wächst, je näher das Signal am LO liegt (bei 1,5 kHz Ablage
rechnerisch etwa −50 dBc), dann rücken aber LO-Durchgriff und Spiegel (−47 dBc) bis auf wenige kHz an das Signal heran.

Folgen für FT8 über den C5:
- Die Sendedrift (−259 Hz/s bei 2,4 GHz, etwa −620 Hz/s bei 5,76 GHz) macht FT8 ohne Gegenmaßnahme unmöglich (3,3 kHz in
  12,6 s). Nötig: Vorkorrektur der Frequenz während der Aussendung nach einem gemessenen Verlauf (wie `--thermal` bei
  esp32-sdr-trx), am besten in der Firmware; zusätzlich TCXO prüfen.
- Repliken und Spiegel brauchen eine bewusste Wahl der Ablage vom LO, eine bessere Interpolation in der Firmware und einen
  Bandpass vor jeder Abstrahlung.

## T8 – Sendedrift im FT8-Takt (22.11.2026, 20:37:45–20:39:43 UTC)

Werkzeug `werkzeuge/messung/c5_tx_takt.py`: 8 Perioden, je 12,64 s Senden ab Sekunde 0,5 einer Viertelminute (Tastgrad 84 %,
schlimmer als im QSO mit 50 %), 2420,030 MHz, Amplitude 20/127, TX-Stufe 0. Jede Periode laut Firmware 12,61 s gesendet.
HackRF durchgehend (`messdaten/phase0/T8_takt_2420.cs8`, Verlauf je 0,25 s in `T8_takt_2420_verlauf.npy`).
Ablagen relativ zu 2420,030 MHz, HackRF-Fehler herausgerechnet.

| Periode | Chiptemp. vorher | Ablage Anfang | Ablage Ende | Änderung in 12,6 s | Drift erste 2 s | Drift letzte 4 s |
|---|---|---|---|---|---|---|
| 0 | 31 °C | −2 591 Hz | −5 521 Hz | −2 930 Hz | −378 Hz/s | −188 Hz/s |
| 1 | 36 °C | −5 216 | −7 718 | −2 502 | −262 | −167 |
| 2 | 37 °C | −7 291 | −9 275 | −1 984 | −222 | −133 |
| 3 | 38 °C | −8 786 | −10 404 | −1 617 | −199 | −109 |
| 4 | 39 °C | −9 946 | −11 350 | −1 404 | −180 | −99 |
| 5 | 40 °C | −10 862 | −12 082 | −1 221 | −166 | −83 |
| 6 | 40 °C | −11 564 | −12 723 | −1 160 | −166 | −83 |
| 7 | 40 °C | −12 174 | −13 273 | −1 099 | −163 | −66 |

- In 2 min wandert der Sender um **−10,7 kHz (−4,4 ppm)**, die Pausen von 2,4 s holen nur 0,3–0,5 kHz zurück.
- Innerhalb einer Aussendung bleiben nach 2 min noch **≈ −1,1 kHz in 12,6 s**, gekrümmt (schneller am Anfang).
- Bei 5760 MHz entspräche das etwa −2,6 kHz je Aussendung und −27 kHz in 2 min.

Bewertung: Für FT8 (Tonabstand 6,25 Hz; Gegenstationen mit WSJT-X erwarten eine Drift von höchstens wenigen Hz je
Aussendung) müsste eine Vorkorrektur den Verlauf auf etwa 1/500 genau treffen. Das ist mit einem Modell aus Zeit und einem
1-°C-Sensor nicht realistisch (esp32-sdr-trx erreichte beim S3 etwa Faktor 5–10). **Ohne stabile Taktquelle (TCXO bzw.
externer 48-MHz-Takt) ist FT8-Senden mit dem C5 nicht machbar.** Q65 (z. B. Q65-60 mit größerem Tonabstand und
Drifttoleranz) wäre weniger empfindlich, braucht aber ebenfalls eine Vorkorrektur.

## Option B – 10 min Dauersenden (22.11.2026, 20:50–21:00 UTC)

C5 sendet 600 s ohne Pause (laut Firmware 599,97 s), 2420,030 MHz, Amplitude 20/127, TX-Stufe 0; Start mit warmem Chip
nach T8. HackRF durchgehend (`TB_dauer_2420.cs8`, Verlauf je 1 s in `TB_dauer_2420_verlauf.npy`). Ablage relativ zu 2420,030 MHz.

| Zeit | Ablage | Drift (Minutenmittel) | Streuung um die Gerade |
|---|---|---|---|
| 0 s | −2,8 kHz | 0. min −137 Hz/s | 367 Hz |
| 60 s | −11,5 kHz | 1. min −57 Hz/s | 94 Hz |
| 120 s | −14,9 kHz | 2.–3. min unruhig (+6 / −9 Hz/s) | 126 / 41 Hz |
| 300 s | −15,9 kHz | 5. min −9,2 Hz/s | 9 Hz |
| 500 s | −17,3 kHz | 8. min −5,2 Hz/s | 7 Hz |
| 590 s | −17,7 kHz | 9. min **−4,0 Hz/s** | 3 Hz |

- Gesamt −14,9 kHz (−6,2 ppm) in 10 min. Nach 10 min noch **−4 Hz/s = −42 Hz je 12,6 s** bei 2420 MHz (≈ −100 Hz bei 5760 MHz).
- Das Ziel (< 0,1–0,2 Hz/s) wird nicht erreicht. **Option B allein reicht nicht.**
- Nach einigen Minuten wird der Verlauf glatt (3–9 Hz Streuung je Minute um eine Gerade). Mit einem zweiten Empfänger, der die
  eigene Aussendung mithört und laufend nachregelt (geschlossene Schleife), wären wenige Hz je Aussendung denkbar – aufwendig.

## R8 (erster Versuch) – FT8 vom HackRF, Empfang mit dem C5 (22.11.2026, 21:06–21:14 UTC)

Werkzeuge: `ft8_hackrf.py` (FT8-GFSK direkt im Basisband mit dem Encoder von FTx-Decoder, Start zum Slot),
`ft8_c5_rx.py` (ein Slot, AFC + Drift über Signalschwerpunkt), `ft8_c5_dauer.py` (Dauerempfang über mehrere Slots,
Driftsuche über die Costas-Synchronisation). Nachricht „CQ DO6SJR JO31“, Dial 2320,065 MHz + 1500 Hz, HackRF TX-VGA 20,
C5-LO 2320,040 MHz. Signal 35–47 dB über dem Rauschen (7,6-Hz-Bins).

| Versuch | Ergebnis |
|---|---|
| Einzelslot 1, ohne Driftausgleich | keine Dekodierung; Signal wandert im Slot um ≈ +12 Hz/s (≈ 160 Hz) |
| derselbe, Drift quadratisch herausgerechnet | **dekodiert: −19 dB, DT 0,5, 1504 Hz, „CQ DO6SJR JO31“** |
| 3 Einzelslots, Driftsuche über Synchronisation | Slot 1 (−11 dB) und Slot 3 (−17 dB) dekodiert, Slot 2 nicht |
| Dauerempfang 7 Slots, HackRF in Slot 0/3/6 | Slot 3 dekodiert (−10 dB), Slot 0 und 6 nicht |

Befunde:
- Die Kette HackRF → Kabel → C5 → FTx-Decoder funktioniert grundsätzlich; die Ablage des C5 (+2,2 … +2,7 ppm nach den
  TX-Versuchen) findet die AFC sicher.
- Die Dekodierung gelingt nur in etwa der Hälfte der Slots, obwohl das Signal sehr stark ist. Ursachen noch offen:
  (1) Frequenzverlauf im Slot nicht glatt genug für ein Polynom (Erwärmung beim Start von Empfang/Aussendung),
  (2) Zeitbezug: Beginn der Aussendung schwankt zwischen etwa 0,3 und 1,8 s nach Slotbeginn (Startverzug von
  `hackrf_transfer` und Zeitzuordnung der C5-Aufnahme über die Host-Uhr), (3) angezeigtes S/N (−10 … −19 dB) liegt weit
  unter dem, was der Pegel erwarten lässt → Verzerrung durch Restdrift und/oder 4-bit-Abtastung.
- Für Phase 2 heißt das: Decoder mit Driftschätzung je Kandidat (wie WSJT-X’ Drift-Kompensation), Zeitstempel der Samples
  aus dem Sample-Index statt aus der Host-Uhr, und ein HackRF-Sender, der zum Slot ohne Startverzug beginnt (dauerhaft
  laufender Stream statt `hackrf_transfer` je Slot).

## T1 auf 2320 MHz mit Patch (22.11.2026, ca. 21:25 UTC)

Firmware mit Patch `firmware/esp32c5/patches/0001-c5-sendebereich-ab-2300-mhz.patch` (Sendebereich C5 ab 2300 MHz).
C5: LO 2320,065 MHz, Ton +30 kHz, Amplitude 20/127, TX-Stufe 0, 8 s (laut Firmware 7,97 s gesendet). HackRF bei
2319,965 MHz, 2 MS/s.

| Größe | 2320 MHz | zum Vergleich 2420 MHz |
|---|---|---|
| Ton | 2320,0921 MHz (−2,9 kHz, C5 warm), 58,5 dB über Rauschen | −2,7 kHz, 57 dB |
| LO-Durchgriff | −38 dBc | −47 dBc |
| Spiegel | −41 dBc | −47 dBc |
| Replik −500 kHz / +500 kHz | −20 / −25 dBc | −17 / −24 dBc |

**Der C5 sendet auf 2320 MHz**, LO-Durchgriff und Spiegel sind dort etwa 6–9 dB schlechter als bei 2420 MHz.

## T3 – Oberwellen bei 2320 MHz (22.11.2026, ca. 21:55 UTC)

Werkzeug `werkzeuge/messung/c5_tx_messen.py`. C5-Ton 2320,095 MHz, TX-Stufe 0, je 6 s. HackRF-Pegel in dBFS, unkalibriert;
Grundwelle mit LNA 16/VGA 20, Oberwelle mit LNA 40/VGA 40 (nominal 44 dB mehr Verstärkung, hier herausgerechnet).

| Amplitude | Grundwelle | 2. Oberwelle 4640,18 MHz | 2. Oberwelle, geschätzt |
|---|---|---|---|
| 20/127 | −15,0 dBFS | −50,9 dBFS (18 dB über Rauschen) | ≈ **−80 dBc** |
| 80/127 | −9,6 dBFS (nur +5,4 dB bei +12 dB Amplitude → Kompression im C5 oder HackRF; Rauschboden +13 dB) | −38,0 dBFS | ≈ **−72 dBc** |

Grenzen: Frequenzgang von HackRF, Kabel und Dämpfungsglied bei 4,6 GHz unbekannt (wahrscheinlich mehr Verlust → wahre
Oberwelle eher höher), Unsicherheit ±10 dB. Nicht geprüft, ob der HackRF-Eingang selbst eine Oberwelle erzeugt.
**3. Oberwelle (6960 MHz) nicht messbar:** `hackrf_transfer` lässt nur bis 6000 MHz zu (dabei zweimal 6 s ohne Messung gesendet).
Oberwellen von 5760 MHz liegen ebenfalls außerhalb des HackRF.

## T1 auf 5760 MHz (22.11.2026, ca. 22:00 UTC)

C5: LO 5760,065 MHz, Ton +30 kHz, Amplitude 20/127, TX-Stufe 0, 6 s (5,97 s gesendet). HackRF LNA 24/VGA 24:
Linie bei 5760,0715 MHz, **51 dB über Rauschen**. Nach Abzug des HackRF-Fehlers −21 kHz (−3,7 ppm, C5 warm vom Senden).
**Der C5 sendet auf 6 cm.**

## S4 – Systemzeit (22.11.2026, ca. 22:02 UTC)

`sntp`: time.apple.com +0,9 ms, ptbtime1.ptb.de +2,6 ms, pool.ntp.org +0,5 ms (jeweils ±20–30 ms). Für FT8/FT4 ausreichend.

## R6 – Linie bei 2320,000 MHz, Ring an/aus (22.11.2026, ca. 22:05 UTC)

HackRF hört bei 2319,9 MHz mit (LNA 40/VGA 40), C5 erst ruhend, dann mit laufendem Empfangsring. Die Linie bei genau
2320,0000 MHz steht in beiden Fällen bei **49 dB** über dem Rauschen, die Ring-Pads ändern nichts. Bewertung: Der HackRF
selbst erzeugt sie (Takt 40 MHz × 58) und führt sie über das Kabel auch dem C5 zu – das erklärt, warum der C5 die Linie
mit angeschlossenem HackRF 10 dB stärker sah (38 statt 28 dB). Ein kleinerer Anteil (28 dB ohne HackRF) stammt vom C5.
Für den Betrieb: Linie bei 2320,000 MHz in der Anzeige markieren; sie liegt 65 kHz unter der FT8-Frequenz.

## Nebenbefund R6 – Spur bei 2320,000 MHz

In beiden Läufen die stärksten Linien bei **−64,94 kHz** (= 2320,000 MHz, 58 × 40 MHz) und deren Spiegel bei
+64,94 kHz, ca. 28 dB über dem Mittel, ohne Antenne. In Lauf 3 (HackRF am Hub angeschlossen, nicht aktiv)
38 dB bei −64,94 kHz und eine Linie nahe 0 Hz mit 35,6 dB – möglicher Einfluss des neuen Aufbaus, wird geprüft. Bestätigt die Vorhersage (Quarz-/Pad-Takt-Oberwelle).
Vergleich Ring an/aus und mit 48-MHz-Bezug folgt.
