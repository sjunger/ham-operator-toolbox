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

## Nebenlinien unterhalb 2,17 GHz (Mischerpfad)

Gemessen mit `durchlass.py` (Träger, TX-VGA 20, 10 dB Kabel, 23.11.2026): neben dem Träger eine feste
Nebenlinie

| Träger | Nebenlinie | Abstand |
|---|---|---|
| 432,0665 / 432,1755 MHz | −1292 / −1262 Hz | −27 / −28 dBc |
| 1296,0665 / 1296,1755 MHz | −766 Hz | −30 dBc |
| 2320,0665 MHz | keine (bis −50 dBc) | – |

Für digitale Betriebsarten ist eine Kopie 30 dB unter dem Signal ohne Bedeutung; in den Live-Tests hat der
Decoder aber mehrmals die Kopie statt des Hauptsignals gemeldet (70 cm JT65B bei 231 Hz, 23 cm FT8/JT65C/JT4F
bei ≈ 720 Hz statt 1500 Hz) – der Text war richtig, die Frequenz nicht. Für Messungen auf 70/23 cm deshalb
die Lage über das Spektrum prüfen; auf 13 cm (direkte Abstimmung) tritt das nicht auf.

## Pegel abhängig von der Frequenz

Mit TX-VGA 20 und 10–30 dB Dämpfung: um 2,3 GHz am stärksten, darunter und bei 6 cm 20–40 dB schwächer
(Mischerpfad bei Sender und Empfänger). Unter 10 MHz überwiegt das direkte Übersprechen zwischen zwei
benachbarten Geräten (USB, Gehäuse). Für Tests: KW bis 2 m TX-VGA 40, 70 cm bis 6 cm TX-VGA 20.
