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
