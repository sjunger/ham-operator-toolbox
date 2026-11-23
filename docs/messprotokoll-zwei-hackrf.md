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
