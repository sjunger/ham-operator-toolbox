# HAM Operator Toolbox

Software für digitale Amateurfunk-Betriebsarten mit Schwerpunkt 13 cm und 6 cm, von 160 m bis 3 cm (DO6SJR, JO31jf).
Ein Fenster, angelehnt an WSJT-X; Geräte: ESP32-C5 (experimentell), HackRF One, CAT-Transceiver.

**Stand: Version 0.9.0.** Betriebsarten: FT8, FT4, JT65, JT4, Q65, MSK144, JTTY, PSK31/63/125, RTTY, Olivia, Feld-Hell, CW-Bake und Tune, SSTV, KG-STV,
DATV (DVB-S, DVB-S2, DVB-T senden und empfangen mit Bild) und ATV (AM-ATV und FM-ATV in Farbe mit Ton, senden
und empfangen). Sendefreigabe nach Genehmigungsklasse (A/E/N, AFuV) und IARU-Bandplan, mit Contest- und
Labor-Modus (Senden über Kabel); bearbeitbare Makros und CQ-Schleife. Bandtabelle mit allen Betriebsarten von 160 m bis 3 cm,
QO-100 mit Bakennachführung. Empfang über ESP32-C5, HackRF One oder I/Q-Datei mit Driftsuche, Band
Activity, Karte, ALL.TXT und PSK Reporter (optional, aus). Senden über HackRF (C5 experimentell) mit
Auto Seq, ADIF-Log mit Logservern, Filtern (gearbeitet, Blacklist, Wish-List, neues DXCC), DXpeditionskalender
(NG3K, DX-World), Meteor-Scatter-, Sporadic-E- und EME-Planung (mit Doppler-Nachführung), FreeDATA (Chat, Dateien, Bilder; kompatibel mit FreeDATA 0.18) und Testgenerator. Alle Betriebsarten sind live mit zwei HackRF One über Kabel
geprüft ([Messprotokoll](docs/messprotokoll-zwei-hackrf.md)). CAT-Transceiver folgen (Phase 4).

Codecs aus WSJT-X (GPL-3.0) für Q65, JT65/JT4, MSK144 und JTTY. Zum Bauen werden gfortran und FFTW
gebraucht (`brew install gcc fftw`). SSTV braucht Pillow und PySSTV (über `pip` installiert), DATV
und ATV brauchen ffmpeg (`brew install ffmpeg`). Auf einem Raspberry Pi graut der Reiter DATV aus, was der Rechner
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
