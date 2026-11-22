# Änderungsprotokoll

Alle nennenswerten Änderungen an diesem Projekt werden hier dokumentiert.
Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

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
