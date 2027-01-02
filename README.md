# HAM Operator Toolbox

> **About this project:** HAM Operator Toolbox is a private, non-commercial project. I wrote it for my
> own needs at the station, and I am happy to share it with other radio amateurs. It is a **beta version**:
> it works for me, but it has not yet been tested widely, so expect rough edges. If you find a bug or
> have an idea, please tell me – preferably as an
> [issue on GitHub](https://github.com/sjunger/ham-operator-toolbox/issues). 73 de DO6SJR

Software for digital amateur radio modes from 160 m to 3 cm (from DO6SJR).
One window, inspired by WSJT-X; devices: CAT transceivers; experimental: HackRF One and ESP32-C5.

**[Download](#download)** · **Status: version 0.19.0-beta.7.** Modes: FT8, FT4, FT2 (Decodium), LQ8, JT65, JT4, Q65, MSK144, FST4, WSPR and FST4W (beacon,
wsprnet.org), JTTY, PSK31/63/125, RTTY, Olivia, Feld-Hell, CW (beacon with level history for antenna alignment, CW
decoder) and Tune, SSTV, KG-STV, packet radio (AX.25/APRS with acknowledgements, 300/1200/9600 Bd, connections with
terminal; LoRa APRS experimental; APRS-IS iGate), FreeDV (700D/700E/1600), M17 (digital voice via FM), FreeDATA
(chat with delivery and read receipts, files, images; compatible with FreeDATA 0.18), ARDOP (text, broadcast, modem interface for Winlink programs), JS8 (like JS8Call: chat,
directed messages, relay, inbox, all speeds at once), DATV (DVB-S, DVB-S2, DVB-T transmit and receive with picture)
and ATV (AM-ATV and FM-ATV in color with sound), plus listening USB/LSB/AM/FM (RX only). One workspace per mode;
half duplex on one device (one HackRF transmits and receives alternately). TX permission by license class (A/E/N,
German amateur radio ordinance AFuV; national classes in the USA, Canada, Australia, Japan and the UK; CEPT in a guest
country) and IARU band plan of Region 1, 2 or 3, with contest
mode and a separate lab mode (see below); editable macros and CQ loop. Profiles like in WSJT-X (operator, station with
its own log, equipment), also for club stations. Rain scatter 3 cm with rain radar map (experimental). Band table
with all modes from 160 m to 3 cm, QO-100 with beacon tracking. Reception via ESP32-C5, HackRF One or I/Q file with
drift search, Band Activity with filters (worked, blacklist, Wish List, new DXCC, DXpeditions), map, ALL.TXT and
PSK Reporter (optional, off). Log with ADIF and log services (QRZ.com, Club Log, eQSL, LoTW, DCL, local via UDP),
DXpedition calendar (NG3K, DX-World), DX cluster (Telnet), rotator control (Hamlib rotctld), meteor scatter,
Sporadic-E and EME planning (with Doppler tracking and rotator). Transmitting via HackRF and ESP32-C5 (both experimental) with Auto
Seq and test generator. All modes have been tested live with two HackRF One via cable
([measurement log, German](docs/messprotokoll-zwei-hackrf.md)). CAT transceivers via Hamlib rigctld and their USB
sound card for all narrow modes and listening, tested with the Xiegu X6200. FM handhelds on a DigiRig or AIOC adapter
for Packet 1200 Bd, APRS and SSTV (not yet tested with real adapters). The HackRF transmits on HF and 4 m
when an external band filter is fitted (Band filter tick), with I/Q correction against its image.

Codecs from WSJT-X (GPL-3.0) for Q65, JT65/JT4, MSK144, JTTY, WSPR (wsprd), FST4 and FST4W, JS8 decoder from JS8Call
(GPL-3.0), CW decoder from KV4P-HT and LoRa physical layer from SatSDR (both own projects), M17 channel coding from
libm17 of the M17 Project (GPL-2.0-or-later), ARDOP modem ardopcf (MIT), LQ8 from lq_lib (MIT); voice for FreeDV and M17 with libcodec2.

## Download

**[Download the program from the Releases page](https://github.com/sjunger/ham-operator-toolbox/releases)** –
under “Assets” of the newest version, pick the ZIP file for your computer:

| Computer | File |
|---|---|
| Windows 10/11 | `HAM-Operator-Toolbox-<version>-windows-x86_64.zip` |
| Mac with Apple Silicon (M1 or newer) | `HAM-Operator-Toolbox-<version>-macos-arm64.zip` |
| Linux PC | `HAM-Operator-Toolbox-<version>-linux-x86_64.zip` |
| Linux ARM 64-bit | `HAM-Operator-Toolbox-<version>-linux-arm64.zip` |

- **Windows:** the program is not signed. If Windows shows “Windows protected your PC”, click “More info”, then
  “Run anyway”.
- **macOS:** the program is not signed by Apple. The first time, open System Settings → Privacy & Security and
  click “Open Anyway” (step by step in README.txt).
- **Linux:** needs Ubuntu 24.04, Debian 13, Linux Mint 22, a current Raspberry Pi OS (64-bit) or newer. Run
  `./install.sh` once.

Every ZIP file contains the **user manual** (Manual.pdf) next to the program. You can also
[read it here](docs/handbuch/HAM-Operator-Toolbox-Manual.pdf).

**Updates:** the program tells you when there is a new version and can download and install it (menu “Check for
updates …”). Up to and including 0.19.0-beta.4 please download the new ZIP file yourself.

**Signature:** releases after 0.19.0-beta.5 come with `SHA256SUMS` and `SHA256SUMS.asc`, signed with the GPG key
`D1A9 6594 1B2C 6561 C142  8183 8088 1365 E265 FC05` ([public key](src/hamtoolbox/data/release-key.asc)). The program
checks this itself before an update. To check a download by hand:
`gpg --verify SHA256SUMS.asc SHA256SUMS`, then `sha256sum -c SHA256SUMS --ignore-missing`
(macOS: `shasum -a 256 -c SHA256SUMS --ignore-missing`).

## Getting started

Unpack the downloaded ZIP file into a folder of your choice and double-click the program at the top of that folder – no
installation, no Python, no developer tools. The included README.txt explains each step, including the optional
install script on Linux (system packages, device access, menu entry) and the desktop shortcut on Windows.

The **[user manual (PDF)](docs/handbuch/HAM-Operator-Toolbox-Manual.pdf)** shows every workspace with a picture and
explains setup, devices, all modes, the log and the log services.

## Lab mode

Lab mode is meant for measurements and tests on the bench, not for operation on the air. It is switched on in the
menu HAM Operator Toolbox → Lab mode (transmit via cable only), after a warning that has to be confirmed, and always
ends when the program is closed. While it is on, the window title and the header show “LAB MODE – transmit via cable
only”.

- Transmit only via cable with sufficient attenuation into a measuring receiver or a dummy load – never with an
  antenna connected.
- Band plan and license class are not checked and all entries of the band table are offered; every transmission
  still stays inside an amateur radio band.
- SDR and home-built transmitters (HackRF, ESP32-C5) without a release for normal operation can only transmit in lab
  mode.
- The test bench (HAM Operator Toolbox → Test bench …) is only available in lab mode: a second SDR measures LO
  leakage, image and harmonics of the device under test per band, plus its emissions while receiving and in standby,
  calibrates the HackRF's I/Q and LO correction and stores the measurement report that a release for normal operation
  needs.

## ESP32-C5

A single ESP32-C5 board (Waveshare ESP32-C5-WIFI6-KIT) works as an experimental receiver and narrowband transmitter
on 13 cm and 6 cm. HAM Operator Toolbox supports two firmware versions; the first one is recommended.

1. **espdr firmware from [esp32-sdr-trx](https://github.com/sjunger/esp32-sdr-trx) (recommended)** – the ESP32-C5
   port by DO6SJR of Jochen Hammes' ESP32-S3 transceiver
   [jochenhammes/esp32-sdr-trx](https://github.com/jochenhammes/esp32-sdr-trx). Device `espdr-c5` in HAM Operator
   Toolbox. The program loads the firmware into the board's RAM each time it opens it, the flash stays untouched.
   Receive 2.2 to 2.6 and 4.9 to 5.95 GHz as a gapless 250 kS/s stream; transmit 2320 to 2450 and 5650 to 5850 MHz,
   narrowband (about ±19 kHz around the centre): FM, SSB, CW, FT8, RTTY and packet. Both USB ports of the board must
   be connected. Setup and details: [ESP32-C5 with the espdr firmware](docs/espdr-c5.md).
2. **Zephyr firmware in [`firmware/esp32c5/`](firmware/esp32c5/)** – based on
   [esp-sdr-zephyr](https://github.com/cyber-murmel/esp-sdr-zephyr) v0.2.0, flashed onto the board once. Device
   `esp32c5`. Gapless reception at 250 kS/s on 13 cm and 6 cm; transmitting is experimental (strong thermal drift,
   replicas at ±500 kHz – a filter is needed before anything is radiated).

With either firmware the C5 transmits only in lab mode until it has a release for normal operation (see above).

## Building from source (developers)

Only needed to work on the program itself. Building needs gfortran, FFTW
and Boost (`brew install gcc fftw boost`; Debian/Ubuntu: `apt install gfortran cmake ninja-build libfftw3-dev
libboost-dev`); `native/bauen.sh` fetches Eigen itself and builds on macOS and on Linux (x86_64 and arm64). Windows
DLLs: `native/bauen_windows.sh`, either cross-compiled with MinGW-w64 (`brew install mingw-w64`) or natively in MSYS2
UCRT64. It also builds what Windows lacks: libhackrf with libusb, libcodec2 (the version FreeDATA needs) and Hamlib
(rigctld, rigctl, rotctld, rotctl) and a static ffmpeg.exe (GPL build with x264; needs `nasm`), with their
licence texts. The result in `dist/windows/_native` goes to
`src/hamtoolbox/_native` on Windows. On Windows 8/10/11 the HackRF gets its WinUSB driver automatically (firmware 2017.02.1 or newer);
older firmware needs an update or WinUSB once via Zadig – HAM Operator Toolbox says so under Search devices. SSTV needs Pillow and PySSTV
(installed via `pip`), DATV and ATV need ffmpeg (`brew install ffmpeg`). FreeDV needs libcodec2
(`brew install codec2`), FreeDATA a newer libcodec2 with DATAC14 and its own OFDM modes: `tools/codec2_bauen.sh`
builds it from source into `vendor/codec2` (cmake). CAT transceivers need Hamlib (`brew install hamlib`; the ZIP files
contain version 4.7.2). On a Raspberry Pi the DATV tab grays out what the computer cannot
do in real time; `werkzeuge/messung/datv_leistung.py` measures this without hardware.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
```

```bash
native/bauen.sh
```

```bash
.venv/bin/python tools/make_macos_app.py
```

```bash
.venv/bin/ham-operator-toolbox
```

Tests: `.venv/bin/pytest`. Requirements: `brew install hackrf` (libhackrf); for the ESP32-C5 see the section ESP32-C5 above.

Internal documentation (in German):

- [Architecture](docs/architektur.md)
- [Analysis phase 0](docs/phase0-analyse.md)
- [Report phase 0](docs/bericht-phase0.md)
- [Measurement log phase 0](docs/messprotokoll-phase0.md)
- [Measurement log two HackRF](docs/messprotokoll-zwei-hackrf.md)
- [Peculiarities of the HackRF One](docs/hackrf.md)
- [ESP32-C5 with the espdr firmware](docs/espdr-c5.md) (in English)
- [Clock options](docs/taktoptionen.md)

## Measurement tools

Python 3.12 with NumPy and SciPy in `.venv`. The C5 tools use `esdr_serial.py` from esp-sdr-zephyr
(`~/zephyr-ws/esp-sdr-ws/esp-sdr-zephyr/apps/osmosdr_serial/tools`, or via `ESDR_TOOLS`), the FT8 tools the
encoder/decoder from the related project FTx-Decoder.

**Use all transmitting tools only via cable with attenuation or within your own license.**

## License

GPL-3.0-or-later (see `LICENSE`).

![HAM Operator Toolbox: FT8 on 2 m with Band Activity and waterfall](docs/bildschirm.png)
