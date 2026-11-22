# Änderungsprotokoll

Alle nennenswerten Änderungen an diesem Projekt werden hier dokumentiert.
Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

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
