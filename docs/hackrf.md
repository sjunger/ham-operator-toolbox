# HackRF One – Eigenarten für HAM Operator Toolbox

Gemessen mit zwei HackRF One (r10, PortaPack mit TCXO, Firmware 2.4.0), siehe
`docs/messprotokoll-zwei-hackrf.md`.

## Frequenzgenauigkeit

- **Referenzfehler je Gerät** (TCXO): +0,20 und +0,395 ppm. Er wirkt proportional zur Frequenz
  (13 cm: ≈ 0,9 kHz, 6 cm: ≈ 2,3 kHz) und wird über die **ppm-Einstellung je Gerät** ausgeglichen
  (`[[geraete]] ppm` in `einstellungen.toml`). Einen zusätzlichen festen Versatz in Hz braucht es nicht:
  Die Messung zeigt keinen von der Frequenz unabhängigen Anteil.
- **Kalibrieren** gegen LTE (`werkzeuge/messung/lte_kalibrierung.py`) **nur mit Antenne** am
  zu messenden HackRF, nach 15–20 min Aufwärmen. Über Kabel/Dämpfungsglied ist LTE zu schwach
  (Fehlmessung um 0,13 ppm).
- **Aufwärmen:** in den ersten ≈ 30 min nach dem Einstecken wandert die Frequenz um ≈ 0,05 ppm.
- **Abstimmauflösung:** Im Bereich 2170–2740 MHz stimmt der MAX2837 direkt ab, Schrittweite ≈ 29 Hz
  (40 MHz × 4/3 ÷ 2²⁰ × 3/4). Je nach Mittenfrequenz bleiben bis ±15 Hz Rest; gemessen ±12 Hz.
  Auf 6 cm (Mischer RFFC5072 + ZF) gemessen ±7 Hz. Für FT8/JTTY/Q65 unerheblich.

## Lage der Abstimmung (Bandkanten)

- Sendefilter (Basisband) 1,75 MHz: Mitte ± 875 kHz muss im Band liegen (`sicherheit.sendemitte`).
  Bei 13 cm 2320,0xx MHz liegt die Sendemitte deshalb bei 2320,900 MHz.
- Empfänger: Mitte 300 kHz über der Dial-Frequenz.
- Der Sendepegel bei 5,7 GHz ist deutlich kleiner als bei 2,3 GHz (über 40 dB Kabel mit TX-VGA 0 nur
  mit hoher Empfängerverstärkung messbar).
