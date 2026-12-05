# HAM Operator Toolbox

Software for digital amateur radio modes from 160 m to 3 cm (DO6SJR, JO31jf).
One window, inspired by WSJT-X; devices: ESP32-C5 (experimental), HackRF One, CAT transceivers.

**Status: version 0.18.0.** Modes: FT8, FT4, FT2 (Decodium), JT65, JT4, Q65, MSK144, FST4, WSPR and FST4W (beacon,
wsprnet.org), JTTY, PSK31/63/125, RTTY, Olivia, Feld-Hell, CW (beacon with level history for antenna alignment, CW
decoder) and Tune, SSTV, KG-STV, packet radio (AX.25/APRS with acknowledgements, 300/1200/9600 Bd, connections with
terminal; LoRa APRS experimental; APRS-IS iGate), FreeDV (700D/700E/1600), M17 (digital voice via FM), FreeDATA
(chat with delivery and read receipts, files, images; compatible with FreeDATA 0.18), JS8 (like JS8Call: chat,
directed messages, relay, inbox, all speeds at once), DATV (DVB-S, DVB-S2, DVB-T transmit and receive with picture)
and ATV (AM-ATV and FM-ATV in color with sound), plus listening USB/LSB/AM/FM (RX only). One workspace per mode;
half duplex on one device (one HackRF transmits and receives alternately). TX permission by license class (A/E/N,
German amateur radio ordinance AFuV; CEPT in a guest country) and IARU band plan of Region 1, 2 or 3, with contest
and lab mode (transmitting via cable); editable macros and CQ loop. Profiles like in WSJT-X (operator, station with
its own log, equipment), also for club stations. Rain scatter 3 cm with rain radar map (experimental). Band table
with all modes from 160 m to 3 cm, QO-100 with beacon tracking. Reception via ESP32-C5, HackRF One or I/Q file with
drift search, Band Activity with filters (worked, blacklist, Wish List, new DXCC, DXpeditions), map, ALL.TXT and
PSK Reporter (optional, off). Log with ADIF and log services (QRZ.com, Club Log, eQSL, LoTW, DCL, local via UDP),
DXpedition calendar (NG3K, DX-World), DX cluster (Telnet), rotator control (Hamlib rotctld), meteor scatter,
Sporadic-E and EME planning (with Doppler tracking and rotator). Transmitting via HackRF (C5 experimental) with Auto
Seq and test generator. All modes have been tested live with two HackRF One via cable
([measurement log, German](docs/messprotokoll-zwei-hackrf.md)). CAT transceivers via Hamlib rigctld and their USB
sound card for all narrow modes and listening, tested with the Xiegu X6200. The HackRF transmits on HF and 4 m
when an external band filter is fitted (Band filter tick), with I/Q correction against its image.

Codecs from WSJT-X (GPL-3.0) for Q65, JT65/JT4, MSK144, JTTY, WSPR (wsprd), FST4 and FST4W, JS8 decoder from JS8Call
(GPL-3.0), CW decoder from KV4P-HT and LoRa physical layer from SatSDR (both own projects), M17 channel coding from
libm17 of the M17 Project (GPL-2.0-or-later); voice for FreeDV and M17 with libcodec2.

## Getting started

Download the package for your computer from the Releases page (Windows, macOS, Linux x86_64 or arm64), unpack the
ZIP file into a folder of your choice and start the program in that folder – no installation, no Python, no
developer tools. The included README.txt explains each step, including the optional install script (desktop icon,
drivers on Linux). Packages come with the first beta release.

## Building from source (developers)

Only needed to work on the program itself. Building needs gfortran, FFTW
and Boost (`brew install gcc fftw boost`; Debian/Ubuntu: `apt install gfortran cmake ninja-build libfftw3-dev
libboost-dev`); `native/bauen.sh` fetches Eigen itself and builds on macOS and on Linux (x86_64 and arm64). Windows
DLLs: `native/bauen_windows.sh`, either cross-compiled with MinGW-w64 (`brew install mingw-w64`) or natively in MSYS2
MINGW64. It also builds what Windows lacks: libhackrf with libusb, libcodec2 (the version FreeDATA needs) and Hamlib
(rigctld, rigctl, rotctld, rotctl) and a static ffmpeg.exe (GPL build with x264; needs `nasm`), with their
licence texts. The result in `dist/windows/_native` goes to
`src/hamtoolbox/_native` on Windows. On Windows 8/10/11 the HackRF gets its WinUSB driver automatically (firmware 2017.02.1 or newer);
older firmware needs an update or WinUSB once via Zadig – HAM Operator Toolbox says so under Search devices. SSTV needs Pillow and PySSTV
(installed via `pip`), DATV and ATV need ffmpeg (`brew install ffmpeg`). FreeDV needs libcodec2
(`brew install codec2`), FreeDATA a newer libcodec2 with DATAC14 and its own OFDM modes: `tools/codec2_bauen.sh`
builds it from source into `vendor/codec2` (cmake). CAT transceivers need Hamlib (`brew install hamlib`). On a Raspberry Pi the DATV tab grays out what the computer cannot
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

Tests: `.venv/bin/pytest`. Requirements: `brew install hackrf` (libhackrf); for the ESP32-C5 the firmware from
`firmware/esp32c5/` (see the README there), or the espdr firmware of esp32-sdr-trx as device `espdr-c5`
([ESP32-C5 with the espdr firmware](docs/espdr-c5.md)).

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
