# ESP32-C5-Firmware

Board: Waveshare ESP32-C5-WIFI6-KIT-N32R8-U (ESP32-C5-WROOM-1U, 48-MHz-Quarz, U.FL).
Grundlage: [esp-sdr-zephyr](https://github.com/cyber-murmel/esp-sdr-zephyr) **v0.2.0** (GPL-3.0), App
`osmosdr_serial` mit `diag.conf` (lückenloser Empfang über den Diagnosebus-Ring), Board
`esp32c5_devkitc` mit Overlay.

| Datei | Zweck |
|---|---|
| `bauen.sh` | Arbeitsbereich einrichten (einmalig, ~4 GB in `~/zephyr-ws` und `~/zephyr-sdk-1.0.1`), Patches anwenden, bauen, optional flashen |
| `boards/waveshare_c5_wifi6_kit.overlay` | Konsole auf UART0 (CH343-Buchse), USB-Serial-JTAG für die App frei, DevKitC-Vorgaben auf den Ring-Pins (GPIO 0, 7) und auf USB (TWAI GPIO 13/14) abgeschaltet, Chiptemperatur an |
| `boards/waveshare_c5_wifi6_kit.conf` | `CONFIG_SENSOR`, `CONFIG_ESP_SDR_TEMP` |
| `patches/0001-c5-sendebereich-ab-2300-mhz.patch` | Sendebereich des C5 ab 2300 statt 2400 MHz (13-cm-Band) |

```bash
firmware/esp32c5/bauen.sh
```

```bash
firmware/esp32c5/bauen.sh flashen /dev/cu.usbmodem5C932071271
```

Nach dem Flashen meldet die Konsole (CH343, 115200 Bd) `osmosdr_serial 0.2.0`. HAM Operator Toolbox spricht den
**nativen** USB-Port an (Espressif 303a:1001). macOS fragt beim ersten Anstecken, ob das Zubehör
verbunden werden darf.

**Wichtig:** An den Stiften GPIO 0, 1, 3, 4, 5, 7, 10 und 23 darf nichts angeschlossen sein – der
Empfangsring schaltet sie mit bis zu 40 MHz.

## Eigenschaften (gemessen in Phase 0)

- Empfang lückenlos 250 kS/s (8 bit), 13 cm und 6 cm; Arbeitspunkt HF-Gain 40 (13 cm) bzw. 50–60 (6 cm),
  Digitalverstärkung 30–42 dB (die App setzt 36 dB).
- Senden (experimentell, CPU-getaktet 125 kS/s × 4) auf 2320, 2420 und 5760 MHz; starke thermische Drift,
  DAC-Repliken bei ±500 kHz −17…−25 dBc – vor Abstrahlung Filter nötig.

## Geplant (siehe docs/bericht-phase0.md)

Eigene App mit Zeitstempeln aus dem Sample-Index, Betriebsart „Tonfolge“ (GFSK-NCO auf dem Chip),
Bandsperre und Watchdog in der Firmware, besserer Interpolation gegen die 500-kHz-Repliken.
