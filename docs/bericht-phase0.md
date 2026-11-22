# Bericht Phase 0 – Analyse und Machbarkeit

Stand 22.11.2026 · DO6SJR · Einzelheiten: [Analyse](phase0-analyse.md), [Messprotokoll](messprotokoll-phase0.md),
[Taktoptionen](taktoptionen.md)

## Ergebnis in Kürze

| Frage | Antwort |
|---|---|
| Empfängt der ESP32-C5 lückenlos? | **Ja.** Diagnosebus-Ring von esp-sdr-zephyr v0.2.0, 250 kS/s, 10 min ohne Lücke am MacBook. |
| Empfängt er auf 13 cm und 6 cm? | **Ja**, 2320 MHz und 5650/5760/5850 MHz, Spiegel −37 dB. |
| Sendet er auf 13 cm und 6 cm? | **Ja**, 2320 (mit Patch), 2420 und 5760 MHz. |
| Ist er frequenzstabil genug für FT8? | **Nein.** Beim Empfang +1,17 ppm in 30 min, beim Senden im FT8-Takt −4,4 ppm in 2 min und bis −1,1 kHz je Aussendung bei 2,4 GHz. |
| Ist das Sendesignal sauber? | Teilweise: LO-Durchgriff/Spiegel −38…−47 dBc, **DAC-Repliken bei ±500 kHz nur −17…−25 dBc**, 2. Oberwelle ≈ −72…−80 dBc (grob). Vor Abstrahlung Filter nötig. |
| FT8 über die Kette HackRF → C5 → Decoder? | Grundsätzlich ja („CQ DO6SJR JO31“ dekodiert), aber nur mit Driftnachführung und nicht in jedem Slot. |
| Zeit | Systemzeit des MacBook ±3 ms gegen NTP. |

## Festlegungen (mit DO6SJR)

- Lizenz **GPL-3.0-or-later**; Oberfläche **PySide6** (ein Fenster); Decoder **libftx** (C++) mit FTx-Decoder als Referenz.
- **FT8/FT4 auf 13 cm und 6 cm: experimentell** (Kennzeichnung in Bandtabelle und Oberfläche).
- **Zwei HackRF One**: HackRF #1 sendet, HackRF #2 empfängt (und hört die eigene Aussendung mit). Auswahl per Seriennummer.
- **ESP32-C5**: Empfänger, experimentell; Senden nur für Versuche, bis das Taktproblem gelöst ist (TCXO-Versuch an
  einem zweiten Board).
- **ESP32-S3 entfällt** (Board ohne U.FL, löst das Taktproblem nicht).

## Firmware-Konzept ESP32-C5 (Phase 1)

Grundlage: esp-sdr-zephyr v0.2.0 als west-Abhängigkeit (fest versioniert), eigene Zephyr-App `firmware/esp32c5/app`,
Board `esp32c5_devkitc` + Overlay `firmware/esp32c5/boards/waveshare_c5_wifi6_kit.overlay`, Patches unter
`firmware/esp32c5/patches/` (bisher: Sendebereich ab 2300 MHz).

| Baustein | Inhalt | Herkunft |
|---|---|---|
| Transport | USB-Serial-JTAG (nativ), Rahmen mit CRC32 und **Sample-Index**, Steuerbefehle als Anfragen | osmosdr_serial (esdr_proto) als Vorlage |
| Empfang | Diagnosebus-Ring 40 MS/s 4+4 bit → 250 kS/s (wahlweise 62,5 kS/s), **Digitalverstärkung sinnvoll vorbelegt** (30–42 dB statt 24 dB) | esp_sdr_diag |
| Zeitstempel | Sample-Index + periodische Zuordnung zur Host-Zeit (Regression), statt Host-Uhr je Aufnahme | neu |
| Temperatur | Chiptemperatur in jedem Statusrahmen | `CONFIG_ESP_SDR_TEMP` |
| Senden (experimentell) | CPU-getaktetes Senden 125 kS/s × 4; Betriebsart „Tonfolge“: Symbole, Baud, Tonabstand, BT, Startzeit als Sample-Index, GFSK-NCO auf dem Chip; Frequenzvorkorrektur aus einem Driftmodell | esp_sdr_paced + neu |
| Sicherheit | Bandsperre in der Firmware (2320–2450, 5650–5850 MHz für alle belegten Linien), Watchdog (Senden aus nach 500 ms ohne Daten), Sendedauer begrenzt, Rückmeldung „gesendet n Samples“ | neu |
| Verbesserungen | höhere Interpolation bzw. bessere Filter gegen die 500-kHz-Repliken; I/Q-Vorverzerrung (Spiegel/LO) | neu, zu messen |

## HackRF-Konzept (Phase 1)

- Anbindung über libhackrf (ctypes) oder SoapySDR; **durchgehende Streams** für RX und TX, keine Prozessstarts je Slot.
- Startzeit der Aussendung über den TX-Stream (Nullen bis zum Slot), damit DT stimmt.
- Kalibrierung je Gerät gegen LTE (`werkzeuge/messung/lte_kalibrierung.py`; HackRF #1: +0,39 ppm), Korrektur über die
  ppm-Einstellung des HackRF.
- Leistungsgrenze in der Software (Klasse E: 5 W PEP) bezogen auf die angeschlossene Endstufe.

## Offene Punkte nach Phase 0

- Oberwellen auf 6 cm und die 3. Oberwelle auf 13 cm: Messmittel fehlt (HackRF bis 6 GHz).
- Spezifikation des 40-dB-Dämpfungsglieds bei 5,7 GHz; Filter für 13/6 cm; Leistungsmesser.
- Zweiter HackRF One; zweites C5-Board für den TCXO-Versuch.
- FT8-Dekodierung: Driftschätzung je Kandidat im Decoder (Phase 2), Schwellenkurve R8, Drifttoleranz R9.
- Stand von Minimal-FTx (Sicherung vom 05.10.2026 verwendet).

## Werkzeuge (werkzeuge/messung/)

`c5_rx.py`, `c5_drift.py`, `c5_tx.py`, `c5_tx_takt.py`, `c5_tx_messen.py`, `ton_analyse.py`, `lte_kalibrierung.py`,
`ft8_hackrf.py`, `ft8_c5_rx.py`, `ft8_c5_dauer.py`. Rohdaten liegen in `messdaten/` (nicht im Git, mehrere GB).
