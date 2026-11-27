# HAM Operator Toolbox

Software für digitale Amateurfunk-Betriebsarten mit Schwerpunkt 13 cm und 6 cm, von 160 m bis 3 cm (DO6SJR, JO31jf).
Ein Fenster, angelehnt an WSJT-X; Geräte: ESP32-C5 (experimentell), HackRF One, CAT-Transceiver.

**Stand: Version 0.15.0.** Betriebsarten: FT8, FT4, FT2 (Decodium), JT65, JT4, Q65, MSK144, FST4, WSPR und FST4W (Bake, wsprnet.org), JTTY, PSK31/63/125, RTTY, Olivia, Feld-Hell,
CW (Bake mit Pegelverlauf zum Antennenausrichten, CW lesen) und Tune, SSTV, KG-STV, Packet Radio (AX.25/APRS mit Bestätigungen, 300/1200/9600 Bd, Verbindungen mit Terminal; LoRa APRS experimentell; APRS-IS-iGate), FreeDV
(700D/700E/1600), M17 (digitale Sprache über FM), FreeDATA (Chat mit Zustell- und Lesehaken, Dateien, Bilder; kompatibel mit FreeDATA 0.18), JS8 (wie JS8Call:
Chat, gerichtete Nachrichten, Relais, Postfach, alle Geschwindigkeiten gleichzeitig),
DATV (DVB-S, DVB-S2, DVB-T senden und empfangen mit Bild) und ATV (AM-ATV und FM-ATV in Farbe mit Ton), dazu Hörbetrieb
USB/LSB/AM/FM (nur Empfang). Ein
Arbeitsplatz je Betriebsart; Halbduplex an einem Gerät (ein HackRF sendet und empfängt abwechselnd). Sendefreigabe
nach Genehmigungsklasse (A/E/N, AFuV; im Gastland CEPT) und IARU-Bandplan der Region 1, 2 oder 3, mit Contest- und Labor-Modus (Senden über Kabel);
bearbeitbare Makros und CQ-Schleife. Profile wie in WSJT-X (Benutzer, Station mit eigenem Log, Ausrüstung),
auch für Clubstationen. Rain Scatter 3 cm mit Regenradarkarte (experimentell). Bandtabelle mit allen Betriebsarten von 160 m bis 3 cm, QO-100 mit
Bakennachführung. Empfang über ESP32-C5, HackRF One oder I/Q-Datei mit Driftsuche, Band Activity mit Filtern
(gearbeitet, Blacklist, Wish-List, neues DXCC, DXpeditionen), Karte, ALL.TXT und PSK Reporter (optional, aus). Logbuch
mit ADIF und Logservern (QRZ.com, Club Log, eQSL, LoTW, DCL, lokal per UDP), DXpeditionskalender (NG3K, DX-World), DX-Cluster (Telnet), Rotorsteuerung (Hamlib rotctld),
Meteor-Scatter-, Sporadic-E- und EME-Planung (mit Doppler-Nachführung und Rotor). Senden über HackRF (C5
experimentell) mit Auto Seq und Testgenerator. Alle Betriebsarten sind live mit zwei HackRF One über Kabel
geprüft ([Messprotokoll](docs/messprotokoll-zwei-hackrf.md)). CAT-Transceiver folgen (Phase 4).

Codecs aus WSJT-X (GPL-3.0) für Q65, JT65/JT4, MSK144, JTTY, WSPR (wsprd), FST4 und FST4W, JS8-Decoder aus JS8Call
(GPL-3.0), CW-Dekoder aus KV4P-HT, LoRa-Funkteil aus SatSDR (beide eigene Projekte), M17-Kanalkodierung aus libm17 des M17 Project (GPL-2.0-or-later); Sprache für FreeDV und M17 mit libcodec2. Zum Bauen werden
gfortran, FFTW und Boost gebraucht (`brew install gcc fftw boost`); Eigen holt `native/bauen.sh` selbst. SSTV braucht Pillow und PySSTV (über `pip` installiert), DATV
und ATV brauchen ffmpeg (`brew install ffmpeg`). FreeDV braucht libcodec2 (`brew install codec2`),
FreeDATA eine neuere libcodec2 mit DATAC14 und eigenen OFDM-Modi: `tools/codec2_bauen.sh` baut sie aus dem
Quelltext nach `vendor/codec2` (cmake). Auf einem Raspberry Pi graut der Reiter DATV aus, was der Rechner
nicht in Echtzeit schafft; `werkzeuge/messung/datv_leistung.py` misst das ohne Hardware.

## Starten

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
```

```bash
native/bauen.sh
```

```bash
.venv/bin/python tools/make_macos_app.py
```

```bash
.venv/bin/hamtoolbox
```

Tests: `.venv/bin/pytest`. Voraussetzungen: `brew install hackrf` (libhackrf); für den ESP32-C5 die
Firmware aus `firmware/esp32c5/` (siehe dortiges README).

- [Architektur](docs/architektur.md)
- [Analyse Phase 0](docs/phase0-analyse.md)
- [Bericht Phase 0](docs/bericht-phase0.md)
- [Messprotokoll Phase 0](docs/messprotokoll-phase0.md)
- [Messprotokoll zwei HackRF](docs/messprotokoll-zwei-hackrf.md)
- [Eigenarten des HackRF One](docs/hackrf.md)
- [Taktoptionen](docs/taktoptionen.md)

## Messwerkzeuge

Python 3.12 mit NumPy und SciPy in `.venv`. Die C5-Werkzeuge nutzen `esdr_serial.py` aus
esp-sdr-zephyr (`~/zephyr-ws/esp-sdr-ws/esp-sdr-zephyr/apps/osmosdr_serial/tools`, abweichend über
`ESDR_TOOLS`), die FT8-Werkzeuge den Encoder/Decoder aus dem Nachbarprojekt FTx-Decoder.

**Alle Sendewerkzeuge nur über Kabel mit Dämpfung oder im Rahmen der eigenen Genehmigung verwenden.**

## Lizenz

GPL-3.0-or-later (siehe `LICENSE`).

![HAM Operator Toolbox 0.1.0: Breitband-Wasserfall mit ESP32-C5 auf 13 cm](docs/bildschirm-0.1.0.png)
