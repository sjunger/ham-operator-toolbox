# HAM Operator Toolbox

Software für digitale Amateurfunk-Betriebsarten mit Schwerpunkt 13 cm und 6 cm (DO6SJR, JO31jf).
Ein Fenster, angelehnt an WSJT-X; Geräte: ESP32-C5 (experimentell), HackRF One, CAT-Transceiver.

**Stand: Version 0.0.1 – Phase 0 (Analyse und Machbarkeit) abgeschlossen.** Noch keine Anwendung,
nur Dokumentation, Firmware-Grundlagen und Messwerkzeuge.

- [Analyse und Architektur](docs/phase0-analyse.md)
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
