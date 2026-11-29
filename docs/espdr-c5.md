# ESP32-C5 with the espdr firmware (device `espdr-c5`)

HAM Operator Toolbox drives an ESP32-C5 in two ways, side by side:

| Device ID | Firmware | Driver |
|---|---|---|
| `esp32c5:/dev/cu.usbmodem…` | HAM Operator Toolbox's Zephyr firmware (`firmware/esp32c5/`, in the flash) | `geraete/esp32c5.py`, unchanged |
| `espdr-c5:/dev/cu.usbmodem…` | the espdr firmware of [esp32-sdr-trx](https://github.com/sjunger/esp32-sdr-trx) (`firmware-c5/`), loaded into RAM | `geraete/espdr_c5.py` |

The espdr driver loads its firmware into the C5's RAM over the board's USB-UART bridge each time it opens the
board; the flash keeps whatever it holds (a reset brings the Zephyr firmware back). Both USB ports of the board must
be connected: the USB-UART bridge loads, the native port streams. Device search lists every C5 port under both IDs.

## Install

The protocol is not copied into HAM Operator Toolbox; it comes from the `espdr` package of esp32-sdr-trx (Zero-Clause BSD):

```bash
.venv/bin/pip install -e /path/to/esp32-sdr-trx
```

```bash
make -C /path/to/esp32-sdr-trx/firmware-c5 images
```

The second command builds the firmware images (ESP-IDF v5.5, see `firmware-c5/README.md` there). Without the
package the device reports "The espdr package of esp32-sdr-trx is missing".

## What it does

| | |
|---|---|
| Receive | 2.2 to 2.6 and 4.9 to 5.95 GHz; the firmware's gapless stream at 250 kS/s, lower rates (125 to 15.625 kS/s) decimated in the driver; gaps marked from the sample index |
| Transmit | 2320 to 2450 and 5650 to 5850 MHz; narrowband only (within about ±19 kHz of the centre) |
| Duplex | half duplex; the transmitter image receives as well, so switching needs no new load |

The firmware transmits polar records (a frequency offset and a gain code, 40 000 a second), not I/Q. The driver
turns HAM Operator Toolbox's I/Q into such records. That carries FM, SSB, CW, FT8, RTTY and packet; ATV, DATV and anything wider
than ±19 kHz do not fit, nor more than 18 dB of envelope range. The signal therefore sits on the transmit centre
(offset 0 Hz instead of the Zephyr driver's −30 kHz).

## Settings

In `einstellungen.toml`, under the device:

```toml
[[geraete]]
kennung = "espdr-c5:/dev/cu.usbmodem1101"
rolle = "empfang+senden"
ppm = -4.22                       # the board's crystal at the thermal model's turning point
[geraete.verstaerkung]
gain = 60                         # receive gain index 0..89; below about 60 SSB speech breaks up
txpower_db = -6.0                 # transmit level, 0 .. -17.9 dB
thermal_model = "/path/to/esp32-sdr-trx/firmware-c5/thermal-example-fm-rtty.json"
```

The thermal model corrects the carrier's drift while transmitting. esp32-sdr-trx has two for the measured board:
`thermal-example.json` for SSB and `thermal-example-fm-rtty.json` for constant-envelope modes (FM, RTTY). For another
board, fit its own (`firmware-c5/README.md`, "Thermal correction"); without a model the carrier falls by several kHz
in the first minutes. The user interface has no field for these settings yet.

## Measured

With a HackRF over cable and 40 dB, through the driver itself (2026-11-29):

| | Result |
|---|---|
| Open | the transmitter image loaded and running after 9.4 s |
| Receive, 250 kS/s | 3.95 s without a gap, the HackRF's carrier at 2320.1 MHz 83 dB above the noise |
| Transmit, 2350 MHz | FM test tone 1000.0 Hz, deviation 2531 Hz (2500 sent), SINAD 21.3 dB, 0 underruns |
| Carrier | without a thermal model and with ppm 0: 5.7 kHz low, falling by 3.7 kHz in 5 s |
| A strong carrier, centre 2320.090 MHz | there from the start: 82 dB above the floor (floor −40.4 dB); coming 3 s after the start: the watch starts the run once, after that the same 82 dB |
| A carrier 60 kHz from the centre, later | the floor rises 4.5 dB, no restart, the carrier 62 dB above it |

## Strong signals and the receive window

The C5 delivers its samples with 4 bits through a ring whose window the firmware sets from the level when a run
starts. A strong signal that comes later wraps the samples and lifts the noise floor across the whole band. The
driver watches the floor (the median of each 10 ms block's spectrum): 10 dB above its baseline for 0.3 s starts the
run again (at most every 2 s), the firmware measures the window anew, and the gap is marked in the stream.

Even with the right window, a strong signal costs dynamic range: the floor rises with the window (about 16 dB for a
carrier 80 dB up), so weak signals next to a very strong one are lost. The C5 has about 80 dB from the strongest
signal to the floor.

## Limits

The C5's own limits, measured in esp32-sdr-trx (`firmware-c5/README.md`):

* **Drift:** the carrier drifts strongly while transmitting, on 6 cm more than on 13 cm.
* **SSB reception:** only partly intelligible.
* **RTTY:** not yet decoded from its own transmission.
* **Testing so far:** one board, macOS only. Receive works from the user interface; transmit and a real mode (FT8)
  are not yet tested from it.
* **Open:** in the user interface a later carrier started the run five times instead of once (one in a script
  through the same driver); not explained yet.
