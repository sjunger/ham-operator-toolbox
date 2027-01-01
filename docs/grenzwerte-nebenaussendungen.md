# Grenzwerte für unerwünschte Aussendungen (Stand 01.01.2027)

Grundlage für die Freigabe von Geräten je Band (Prüfplatz im Labormodus). Alle Werte beziehen sich auf die Leistung am
Antennenanschluss. „Wer weniger streng ist, gilt“ bedeutet: zulässig ist der **höhere** der beiden Leistungswerte.

## Deutschland – BNetzA Vfg. 33/2007 (zu § 16 Abs. 4 AFuV)

Quelle (gelesen im Original): <https://www.bundesnetzagentur.de/DE/Fachthemen/Telekommunikation/Frequenzen/SpezielleAnwendungen/Amateurfunk/DL_Vfg_AFu/Vfg33_2007.pdf?__blob=publicationFile&v=2>

Gilt für Anlagen, die nicht unter das Funkanlagenrecht fallen – also Selbstbau und vom Funkamateur veränderte Geräte.

| Frequenz der unerwünschten Aussendung | Dämpfung gegenüber max. PEP | alternativ höchstens |
|---|---|---|
| 0,15 … 1,7 MHz | 60 dB | 0,25 µW (−36 dBm) |
| 1,7 … 35 MHz | 40 dB | 0,25 µW (−36 dBm) |
| 35 … 50 MHz | 40 dB + 129,1·lg(f/35 MHz) | 0,25 µW (−36 dBm) |
| 50 … 1000 MHz | 60 dB | 0,25 µW (−36 dBm) |
| > 1000 MHz … 40 GHz | 50 dB | 1 µW (−30 dBm) |

Der jeweils höhere Leistungswert ist zulässig. Gemessen wird am Antennenanschluss mit dem im Betrieb verwendeten
Zubehör (z. B. Tiefpass), Modulation repräsentativ (Einton bei AM/FM, Zweiton bei SSB), Einzelheiten nach EN 301 783-1.
Bereitschaft/Empfang: höchstens 2 nW (−57 dBm) bis 1 GHz, 20 nW (−47 dBm) darüber.

## International – ITU-R SM.329-12 (= RR Anhang 3), Kategorie A

Quelle (gelesen im Original): <https://www.itu.int/dms_pubrec/itu-r/rec/sm/R-REC-SM.329-12-201209-S!!PDF-E.pdf>

| Bereich | Dämpfung | entspricht |
|---|---|---|
| Amateurfunk unter 30 MHz | 43 + 10·lg(PEP), oder 50 dB – das weniger strenge | höchstens max(−13 dBm, PEP − 50 dB) |
| ab 30 MHz („alle übrigen Dienste“) | 43 + 10·lg(P), oder 70 dBc – das weniger strenge | höchstens max(−13 dBm, P − 70 dB) |

Nebenaussendungsbereich: ab 250 % der notwendigen Bandbreite vom Mittelpunkt. Bezugsbandbreiten: 10 kHz (0,15 … 30 MHz),
100 kHz (30 MHz … 1 GHz), 1 MHz (über 1 GHz). Für kleine Leistungen ist der ITU-Wert deutlich lockerer als der deutsche
(−13 dBm statt −36 dBm).

## USA – 47 CFR § 97.307

Quelle: <https://www.law.cornell.edu/cfr/text/47/97.307> (Fassung 14.01.2026; eCFR war nicht abrufbar)

| Bereich | Grenzwert (mittlere Leistung) |
|---|---|
| unter 30 MHz (installiert nach 01.01.2003) | 43 dB unter der Grundaussendung |
| 30 … 225 MHz | 60 dB unter der Grundaussendung; bei ≤ 25 W: höchstens 25 µW und 40 dB, aber nicht unter 10 µW nötig |
| über 225 MHz | keine Zahl; „so weit wie praktisch möglich“ verringern |

## Japan – Funkanlagenverordnung (無線設備規則), Anlage 3

Quelle (gelesen im Original, e-Gov): <https://laws.e-gov.go.jp/law/325M50080000018>, Nr. 2 (1), 10 und 41; Tabelle nach der
Sendefrequenz. Hier nur die Spalte für den Nebenaussendungsbereich:

| Sendefrequenz | Leistung | höchstens |
|---|---|---|
| bis 30 MHz (Nr. 41, Amateurfunk) | bis 5 W | 50 µW (−13 dBm) |
| | über 5 W | 50 mW **und** 50 dB unter PEP |
| 30 … 335,4 MHz und 335,4 … 470 MHz (Nr. 10) | bis 1 W | 50 µW |
| | 1 … 50 W | 60 dB unter der Trägerleistung |
| | über 50 W | 50 µW oder 70 dB unter der Trägerleistung |
| über 960 MHz | bis 10 W | 50 µW |
| | über 10 W | 50 µW oder 70 dB unter der Trägerleistung |

Das Programm setzt die PEP als Leistung ein. Zwischen 1 W und 50 W ist Japan oberhalb von 30 MHz strenger als die ITU.
Nicht geprüft: die Werte für den Außerbandbereich (näher als 250 % der Bandbreite) und Satellitenfunk (Nr. 42).

## Vereinigtes Königreich – CEPT ERC/REC 74-01, Anhang 6, Tabelle 16

Quelle (gelesen im Original, Ausgabe Oktober 2021): <https://docdb.cept.org/download/3487>. Zahlen wie ITU: bis 30 MHz
43 + 10·lg(PEP) oder 50 dB, darüber 43 + 10·lg(P) oder 70 dBc, jeweils das weniger strenge. Die Lizenz (OFW611, 21.02.2024)
nennt keine Zahlen, sondern verbietet Störungen. Dass der Ofcom-Leitfaden (14.10.2025) auf diese Tabelle verweist, stammt nur aus
einem Suchauszug; ofcom.org.uk sperrt automatische Abrufe. Ausnahme, nicht eingebaut: SSB von Mobilstationen unter 30 MHz 43 dB.

## Australien – Amateur Stations Class Licence 2023, Abschnitt 15

Quelle (gelesen im Original): <https://www.legislation.gov.au/F2023L01648>; gleichlautend Abschnitt 11 der Determination 2025
(F2025L01087). Zahlen wie ITU; gelesen wurde die Fassung vom 12.12.2023.

## Kanada – ISED RBR-4

Quelle (gelesen, Ausgabe 3, Juli 2022): RBR-4 Abschnitt 11 nennt keine Grenzwerte für Nebenaussendungen, nur Störungsfreiheit
(Abschnitt 8). HAM Operator Toolbox nimmt die ITU-Werte als Richtschnur.

## Andere Länder

Nicht einzeln geprüft. Sie folgen in der Regel RR Anhang 3; HAM Operator Toolbox nimmt dort die ITU-Werte.

## Empfang und Bereitschaft

| Regelwerk | bis 1 GHz | über 1 GHz | Quelle |
|---|---|---|---|
| Deutschland | 2 nW (−57 dBm) | 20 nW (−47 dBm) | Vfg. 33/2007 |
| Vereinigtes Königreich | −57 dBm | −47 dBm | CEPT ERC/REC 74-01, Tabelle 16, Nr. 6.1.7 |
| Japan (nur Empfänger) | 4 nW (−54 dBm) | 4 nW | Funkanlagenverordnung, Artikel 24 |
| ITU, USA, Kanada, Australien | – | – | keine Zahl hinterlegt |

Der Prüfplatz misst den Prüfling im Empfang und in Bereitschaft auf der LO-Frequenz, ihren Vielfachen bis zur fünften und im
Amateurband ringsum (etwa ±4 MHz). Maßstab ist der Sendeton mit der eingetragenen PEP, der Frequenzgang des Messempfängers
ist nicht berücksichtigt. Jede Stelle wird mit zwei Abstimmungen gemessen, damit eigene Linien des Messempfängers
herausfallen. Das übrige Spektrum wird nicht abgesucht, der Bericht ersetzt also keine vollständige Messung.

## Was das für den HackRF heißt (V36, TX-VGA 20)

Der HackRF sendet nur wenige mW. Für ihn entscheidet meist der feste Pegel (−36 dBm bzw. −30 dBm in Deutschland), nicht
der dBc-Wert. Dazu muss die Sendeleistung (PEP) am Ausgang bekannt sein – der Prüfplatz fragt sie ab bzw. misst sie.
