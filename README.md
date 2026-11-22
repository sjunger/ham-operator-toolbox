# HAM Operator Toolbox

Software für digitale Amateurfunk-Betriebsarten mit Schwerpunkt 13 cm und 6 cm (DO6SJR, JO31jf).
Ein Fenster, angelehnt an WSJT-X; Geräte: ESP32-C5 (experimentell), HackRF One, CAT-Transceiver.

**Stand: Version 0.5.0 – FT8, FT4, Q65 und JTTY (Empfang und Senden).** Empfang (ESP32-C5, HackRF One, I/Q-Datei) mit
Driftsuche, Band Activity, Karte, ALL.TXT, PSK Reporter (optional, aus); Senden über HackRF (C5
experimentell) mit Auto Seq, ADIF-Log und Testgenerator. Digitalbetrieb auf 13/6 cm ist experimentell.
Q65-Codec und JTTY aus WSJT-X (GPL-3.0); JTTY braucht gfortran (`brew install gcc fftw`).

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
- [Messprotokoll](docs/messprotokoll-phase0.md)
- [Taktoptionen](docs/taktoptionen.md)

## Messwerkzeuge

Python 3.12 mit NumPy und SciPy in `.venv`. Die C5-Werkzeuge nutzen `esdr_serial.py` aus
esp-sdr-zephyr (`~/zephyr-ws/esp-sdr-ws/esp-sdr-zephyr/apps/osmosdr_serial/tools`, abweichend über
`ESDR_TOOLS`), die FT8-Werkzeuge den Encoder/Decoder aus dem Nachbarprojekt FTx-Decoder.

**Alle Sendewerkzeuge nur über Kabel mit Dämpfung oder im Rahmen der eigenen Genehmigung verwenden.**

## Lizenz

GPL-3.0-or-later (siehe `LICENSE`).

![HAM Operator Toolbox 0.1.0: Breitband-Wasserfall mit ESP32-C5 auf 13 cm](docs/bildschirm-0.1.0.png)
