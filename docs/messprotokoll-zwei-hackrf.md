# Messprotokoll – Tests mit zwei HackRF One (ab 23.11.2026)

Aufbau: HackRF …2e517453 (Senden) → Kabel → 40-dB-Dämpfungsglied → HackRF …2f566163 (Empfang).
Sender immer mit TX-VGA 0 und Verstärker aus, Antennenspeisung aus.

## K1 – LTE-Kalibrierung (23.11.2026)

| HackRF | Träger | Ergebnis |
|---|---|---|
| …2f566163 | 806,0 MHz (Güte 0,67) | +0,302 ppm |
| …2f566163 | 816,0 MHz (Güte 0,83) | +0,348 ppm |
| …2e517453 | – (am Kabel, kein LTE) | +0,39 ppm aus Phase 0 |

Eingetragen: …2f566163 +0,33 ppm, …2e517453 +0,39 ppm.

## J1 – JTTY live, 2320,0915 MHz (23.11.2026, 11:53 UTC)

`werkzeuge/messung/jtty_live.py`, Kette wie in der App (Kanal → USB → JTTY-Dauerempfänger, Aussendung).

| Nachricht | Rahmen | Ergebnis |
|---|---|---|
| CQ DO6SJR CQ | 1 | vollständig nach 4 s |
| DO6SJR 599 JO31 TU | 3 | fortgeschrieben je Rahmen, vollständig |
| DO6SJR TEST JTTY UEBER KABEL 40 DB | 7 | fortgeschrieben je Rahmen, vollständig |

3 von 3 Nachrichten fehlerfrei. Empfangen bei 1648–1652 Hz statt 1500 Hz (offline: genau 1500 Hz):
Restfehler der beiden Kalibrierungen zusammen **+148 Hz = 0,064 ppm** (innerhalb ±0,04 ppm je Gerät),
dazu +4 Hz in 30 s Erwärmung des Senders. Der Decoder fand das Signal trotz ftol 50 Hz.

### Nachtrag zu J1 – Lage der Abstimmungen

In J1 lag die **Empfänger**-Mitte bei 2319,790 MHz (Dial − 300 kHz), also unter der Bandkante, und der
Durchlassbereich des **Senders** (Mitte 2320,1915 MHz, Basisbandfilter 1,75 MHz) reichte bis 2319,32 MHz.
Signal, LO und Spiegel lagen im Band, die Sendeprüfung kannte den Filterbereich aber nicht. Beides ist
korrigiert (Version 0.5.1):

- Sender: Mitte so, dass Mitte ± 875 kHz (+25 kHz Rand) im Band liegt; bei 2320,09 MHz → 2320,900 MHz,
  Signal 808,5 kHz unter der Mitte. `sicherheit.pruefe` prüft den Durchlassbereich mit.
- Empfänger: Mitte **über** der Dial-Frequenz (Dial + 300 kHz), damit die Abstimmung im Band bleibt.
- ESP32-C5: Durchlass 1,1 MHz (DAC-Abbilder ±500 kHz) – an der unteren 13-cm-Kante damit gesperrt.

## J2 – Bandkante und JTTY mit neuer Lage (23.11.2026, 12:15 UTC)

`werkzeuge/messung/tx_bandkante.py`: Sender Mitte 2320,900 MHz, JTTY 13,2 s, TX-VGA 0, 40 dB Kabel.
Empfänger Mitte 2320,4 MHz, 8 MS/s, Filter 6 MHz, Leistung je Bin (977 Hz), ruhend/sendend:

| Bereich | ruhend | sendend |
|---|---|---|
| 2317,0–2319,0 MHz (unter Band) | −15,5 | −15,8 |
| 2319,5–2319,98 MHz (unter Band) | −15,5 | −15,9 |
| 2320,02–2320,08 MHz | −15,5 | −15,9 |
| Signal 2320,0915 MHz (Spitze) | −15,4 | −8,3 |

Unter der Bandkante keine Änderung messbar. Einschränkung: Mit 40 dB Dämpfung und TX-VGA 0 steht das
Signal nur 7 dB über dem Grundrauschen des Empfängers – die Messung zeigt „unter der Nachweisgrenze“,
keinen Abstand in dBc. Für einen dBc-Wert braucht es mehr Pegel am Empfänger (weniger Dämpfung).

JTTY-Lauf wie J1 (`jtty_live.py`, Empfänger jetzt Dial + 300 kHz): **3 von 3** vollständig, Signal an der
Filterkante unproblematisch. Empfangen bei 1778–1780 Hz statt 1648 Hz in J1 bei gleichen Sollfrequenzen:
die Ablage hängt von der Abstimmung ab (Auflösung der HackRF-Synthesizer), nicht nur vom Quarzfehler.
Seitenband: USB (Töne steigend; bei vertauschtem Seitenband wäre JTTY nicht dekodierbar).

## A1 – Ablage in Abhängigkeit von der Abstimmung (23.11.2026, ca. 12:35 UTC)

`werkzeuge/messung/abstimm_ablage.py`: unmodulierter Träger, je 2 s gemessen (FFT, ±0,1 Hz), Sender
TX-VGA 0 über 40 dB Kabel. Reihe A variiert die Empfangsmitte, Reihe B die Sendemitte; alle Mitten und der
Sendefilter im Band. Korrektur dabei: Sender +0,39 ppm, Empfänger +0,33 ppm.

| Band | Träger | Reihe A (6 bzw. 3 Mitten) | Reihe B | Mittel |
|---|---|---|---|---|
| 13 cm | 2320,500 MHz | +274 … +299 Hz | +267 … +292 Hz | +285 Hz = **0,123 ppm** |
| 6 cm | 5760,500 MHz | +729 … +743 Hz | +732 … +746 Hz | +738 Hz = **0,128 ppm** |

Die Ablage hängt nicht von der Abstimmung ab und wächst mit der Frequenz: ein Fehler der
Referenzkalibrierung, keine Eigenart der Abstimmung. Die Streuung (±12 Hz auf 13 cm) ist die
Abstimmauflösung (siehe `docs/hackrf.md`). Auf 6 cm war mit LNA 16/VGA 20 kein Träger erkennbar
(HackRF gibt dort wenig ab); gemessen mit LNA 40/VGA 32.

## K2 – LTE-Kalibrierung des Empfängers mit Antenne (23.11.2026)

Die erste Kalibrierung (K1, +0,33 ppm) entstand mit dem Empfänger am Kabel – LTE kam nur schwach über das
Kabel an. Mit Antenne, je LNA 24/VGA 16 und LNA 16/VGA 10:

| Träger | Ergebnisse |
|---|---|
| 796 MHz | +0,204, +0,209 ppm |
| 806 MHz | +0,184, +0,184 ppm |
| 816 MHz | +0,202, +0,206 ppm |
| 2650 MHz | +0,209 ppm (+0,052 bei Güte 0,66 verworfen) |

Mittel **+0,200 ppm** – passt zum Wert aus A1 (0,33 − 0,123 = +0,205 ppm). Eingetragen:
Empfänger …2f566163 **+0,20 ppm**, Sender …2e517453 **+0,395 ppm**.

Kontrolle 13 cm mit +0,205/+0,39 ppm: Ablage −6,4 … +16,7 Hz (nur noch Abstimmauflösung).

Hinweis zu J1/J2: Zwischen J1 (+148 Hz) und J2 (+278 Hz) liegen 23 min; der Unterschied von 0,056 ppm
ist Erwärmung nach dem Einschalten (beide HackRF waren kurz vorher angesteckt).

## L1 – JT4F und JT65C live, 2320,0665 MHz (23.11.2026, 12:40–12:42 UTC)

`werkzeuge/messung/slot_live.py` (Aussendung → Kabel 40 dB → Kanal → SlotSammler → Dekodierer wie in der
App), Sender Mitte 2320,900 MHz, TX-VGA 0, Korrektur +0,395/+0,20 ppm.

| Modus | Ergebnis | S/N | DT | Frequenz (soll 1500 Hz) |
|---|---|---|---|---|
| JT4F | dekodiert | −12 dB | −0,06 s | 1531 Hz |
| JT65C | dekodiert | −2 dB | +0,02 s | 1533 Hz |

Restablage +31 Hz (0,013 ppm) – Abstimmauflösung und Kalibrierunsicherheit.
