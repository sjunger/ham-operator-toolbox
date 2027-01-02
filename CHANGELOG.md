# Changelog

All notable changes to this project are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versioning according to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.19.0-beta.8] – 2027-01-02 – Bug fixes: cut-off fields in small windows, rigctld left running

### Fixed
- JS8: in a narrow window the buttons "Send" and "Abort" were squeezed and the row of query buttons was cut off; the column
  "Callsign" could become too narrow to read.
- Meteor-Scatter and Sporadic-E on Windows: the "Antenna" page was cut off at the right edge. In narrow windows the column
  "Name" of the showers is readable again.
- "Band Activity + Waterfall": the controls below the waterfall were squeezed in low windows after changing tabs.
- CAT transceiver: if receiving could not be started (for example on a frequency outside the amateur bands), Hamlib's
  "rigctld" kept running in the background, even after the program was closed. It is now ended.

## [0.19.0-beta.7] – 2027-01-02 – Power limits by licence class, propagation maps in every mode, better fit for small windows

### Added
- Propagation maps (tropo, MUF, aurora) in every mode: "Propagation maps …" in the menu opens them in a window.
- Transverters whose oscillator is above the band ("LO above RF"): the program tunes the CAT transceiver accordingly and
  swaps USB and LSB. Tested with a simulated transceiver only.
- Highest power allowed for your licence class, shown next to the frequency for Germany, the USA,
  Canada, Australia, the United Kingdom and Japan and, per the CEPT country list of the DARC, for about 60 countries,
  also for guests with a CEPT licence. It turns
  red when your known power is higher. The program takes your power from the equipment profile or, for SDRs, from the
  released measurement report. The EME tab compares the power
  entered there, the DATV and ATV views the frequency set there. This is a reminder and does not block transmitting.
- Test bench: after the transmit measurement it also measures what the device emits at its antenna connector while it
  receives and in standby, at the LO frequency, its harmonics and nearby in the band. Limits are on record for Germany,
  the United Kingdom and Japan (Japan: receive only). Tested in simulation only so far.

### Changed
- Long notes next to the band now end with "…" when space is short; the full text is in the tooltip.
- Test bench and release of devices: limits for spurious emissions now follow the country for Japan (Radio Equipment
  Ordinance), the United Kingdom (CEPT ERC/REC 74-01) and Australia (Class Licence 2023). For Canada, whose rules give
  no figures, the ITU limits are used.

### Fixed
- Waterfall: callsigns of stations close together no longer cover each other. They move down a line; if there is no room,
  the newest and most important ones are shown. A double-click hits the callsign you see.
- FT8 workplace: all tabs are always visible. In a narrow window the tab bar wraps into further lines instead of hiding
  tabs behind an arrow.
- macOS: input fields and texts are no longer squeezed in height in small windows (CW beacon, FreeDATA, EME), fields in
  several dialogs use the full width, and wrapped control rows keep their spacing.
- JS8 needed a window at least 1276 pixels wide; the control rows now wrap.
- Hints in input fields (DX-Cluster, DXpeditions, packet connection, JS8 station, band entry) are no longer cut off.
- Waterfall: the labels RX and TX no longer cover each other when both are on the same frequency. A very flat
  waterfall shows only the frequencies, without overlapping labels.
- Closing the program while propagation or radar data is loading no longer writes an error to the log.
- EME tab: it no longer forces the window to a width of more than 1600 pixels, which cut off texts on smaller screens. The
  pages now rearrange when space is short; the Budget and Antenna/Sked pages can be scrolled then.
- Airplane Scatter, Waterfall, Meteor-Scatter, Sporadic-E and Rain Scatter tabs: the controls wrap into further lines in a
  narrow window instead of forcing its width; maps, lists and input fields are then placed below each other.
- Status line: long messages wrap into further lines instead of being cut off.
- Antenna compass: the text line no longer covers the "S". Sky view: labels at the right edge are no longer cut off.
- Operating abroad: the bands per country now come from the DARC CEPT country list as of 2027-01-01. Some bands were missing
  before, for example 20 m above 14.1 MHz for CEPT novices in Hungary.
- DATV and ATV: transmitting now also works with a callsign that contains a slash, such as DO6SJR/P. The picture with
  the callsign is no longer overwritten while another transmission is still reading it.

## [0.19.0-beta.6] – 2027-01-01 – Signed releases, band limits and frequencies for Japan and the United Kingdom

### Added
- Releases are signed with the GPG key of the project. From this version on the program offers only signed versions and
  installs only files that match the signature. GPG is not needed on your computer. README.md tells how to check a
  download by hand.
- Japan: FT8 and FT4 on the frequencies customary there: 144.460, 430.510 and 1296.600 MHz; APRS 9600 Bd on 144.640 MHz.
  They are offered only with a Japanese callsign.
- United Kingdom: 431–432 MHz is blocked within 100 km of Charing Cross, London, also for guests. The program checks this
  with your locator; a 4-character locator is blocked if any part of its square is within the radius.

### Changed
- Japan: the band segments of the ministry (Notice 80/2023, as amended in July 2025) are now checked: CW segments, narrow
  segments (3 kHz, 2 kHz on 30 m) and segments for wide voice and images only. Segments for satellites, EME and repeaters
  are not checked.
- United Kingdom: bands compared with the Ofcom licence booklet of 21 February 2024. Foundation may now use its segments
  on 6 cm; 24.05–24.15 GHz is blocked because it needs the written consent of Ofcom.

### Fixed
- Japan: APRS 1200 Bd is now on 144.660 MHz. Until now the band table had 144.640 MHz, which is the 9600 Bd channel there.
  A frequency you changed yourself is kept.
- Mac: an update now also replaces the manual, README.txt, Change.txt and the licences if the program is still in the
  unzipped folder. Until now only the program itself was replaced.

## [0.19.0-beta.5] – 2027-01-01 – LQ8, ARDOP, FM handhelds, propagation maps and updates from within the program

### Added
- **Update from within the program:** once a day the program looks on GitHub for a new version and shows a green
  button at the bottom right; also in the menu under “Check for updates …”. It shows what is new, downloads the right
  ZIP file, compares its checksum, tests the new version and replaces the program after your click on “Install and
  restart”. If that fails, the old version is put back. Settings and log are kept. Can be switched off in Settings →
  Services. Works for updates from this version on.
- **Several transverters per transceiver (CAT)**, e.g. 28 MHz → 2 m and 70 cm: Settings → Devices → double-click the
  transceiver → “Transverters …”. The program picks the transverter that matches the band and sets the radio to the
  IF; display, log, spots and band limits use the real frequency. Each transverter has its own LO offset and drive
  power. If the program sets the TX power, it does not transmit via a transverter without its own drive power.
  Tested with a simulated transceiver only, not yet with a real transverter.
- **Propagation maps:** new tab “Propagation” with maps for tropo (refractivity of the lower air layers, with a
  forecast up to 24 hours), MUF (highest open band for a 3000 km hop) and aurora (with Kp index). “Automatic” shows
  the map that fits the band. Data: Open-Meteo (CC BY 4.0) and NOAA SWPC; they are loaded only while the tab is
  visible. The tab can be switched off in the menu.
- **ARDOP** (data mode with automatic repeat, modem ardopcf 1.0.4.1.3 built in): connect to a station and exchange
  text, broadcast to all (FEC), ping, heard stations, bandwidth 200 to 2000 Hz. Other programs on the same computer can
  use the modem, for example Pat for Winlink (off by default, port 8515). Tested with two modems over a simulated
  channel, not yet on the air and not yet with Pat.
- **LQ8** (HB9IPH, library lq_lib built in): weak-signal mode like FT8 (15 s, 50 Hz wide) with a contact in four
  transmissions: CQ, call with locator and report, report, 73. Auto Seq follows this sequence; the station that called
  CQ logs when the 73 arrives. Entries for 40 to 10 m with the frequencies from lq8.org. Logged as MFSK/LQ8; LoTW and
  QRZ.com get DATA/LQ8 and eQSL gets MFSK, as lq8.org recommends. Checked against the reference messages of lq_lib
  and with simulated noise, not yet on the air. The start time in the slot (0.5 s, as with FT8) is an assumption.
- **FM handhelds on an audio adapter** (DigiRig Mobile, DigiRig Lite, AIOC): Settings → Devices → “Add FM handheld …”.
  Packet 1200 Bd and APRS, SSTV, and listening. The program keys the radio through the adapter; frequency and FM are
  set at the radio, the status bar shows the expected frequency. Modes that do not fit into an FM channel are blocked.
  Tested with simulated adapters only, not yet with real ones. On Linux run `./install.sh` once more.
- **Licence classes of other countries:** with a callsign from the USA, Canada, Australia, Japan or the United Kingdom
  the profile offers the classes of that country (e.g. Technician, General, Foundation), and the program transmits only
  on the bands, and where the rules say so only with the modes and bandwidths, of that class. Until now these callsigns
  were treated like German classes, and in Japan transmitting was blocked completely. Please check the class in
  Settings → Station. With a callsign from another country the program uses the full-licence bands of the DARC country
  list, if the country is in it. Transmit power limits are not checked. For Japan the JARL band plan is not checked
  segment by segment; the UK table was not checked against the Ofcom booklet.
- The log file now records program version, operating system and a normal end of the program. If the previous run
  ended abnormally, this is noted at the next start, even when `crash.log` is empty.

### Changed
- *Halt Tx* now also stops FreeDATA (and ARDOP) at once and switches off their *Enable TX*.
- Band entries with a converter or transverter are no longer available with the ESP32-C5. With the HackRF they are
  experimental: the program asks before the first transmission.

### Fixed
- Highlighted rows (new DXCC, Wish List, DXpedition, messages to you) now have white text. In light mode the text was
  black on a dark color and hard to read.
- The country file (cty.dat) can be downloaded from country-files.com again; the server had refused the program's
  old identifier.
- Messages that contain your own callsign in angle brackets are now marked as addressed to you.
- **Transceiver (CAT):** closing the connection while a frequency query was still running could cause an error in the
  background or open the connection again. After a restart of the reception, a late answer with the old frequency is
  now discarded.
- **Transceiver (CAT):** messages from rigctld are now read continuously and written to the log. Until now rigctld
  could stall when it had many messages to report.

## [0.19.0-beta.4] – 2027-01-01 – Newer Hamlib on Linux, country file included

### Changed
- README and user manual: the HackRF One is now marked as experimental, like the ESP32-C5.
- **Linux: Hamlib 4.7.2 is included** in the ZIP files, as on Windows and macOS. Newer transceivers such as the
  Yaesu FTX-1 are now in the list on Linux, too; `install.sh` no longer installs the older Hamlib of the system.

### Fixed
- **Country file (cty.dat):** the program now contains a copy and uses it when the download fails. Until now the
  countries (new DXCC, DXCC data in the log) were missing if the server refused the download.
  With an empty or small log, many stations now appear blue (new DXCC); untick “new DXCC” to switch this off.
- **Waterfall labels:** “CQ” was missing in front of the callsign when the calling station was highlighted as new
  DXCC, Wish List, DXpedition or already worked.

## [0.19.0-beta.3] – 2026-12-09 – User manual

### Added
- **User manual as PDF** (`docs/handbuch/HAM-Operator-Toolbox-Manual.pdf`): installation, first start, devices
  and services, the main window, every mode with a picture of its workspace, log and log services, DX cluster,
  propagation tools, bands, profiles, lab mode and help for common problems.
  Every release ZIP contains it as Manual.pdf next to the program.

## [0.19.0-beta.2] – 2026-12-06 – Feedback from the first real CAT test (Yaesu FTX-1)

### Changed
- **Settings are kept:** Hold Tx Freq, Tx even/odd and Auto Seq, and the preferences of the workspaces (e.g. CW
  speed, volume and squelch, SSTV, FreeDV, KG-STV, DATV and ATV settings, waterfall width, DX cluster filters,
  CQ loop) are restored at the next start. Switches that would transmit by themselves (Enable TX, beacons,
  automatic replies and acknowledgements) and rotator tracking always start off.
- **Band change with a CAT transceiver:** changing the band now also tunes the transceiver when reception was not
  started yet – reception starts by itself.
- **Transmitting is visible:** the period bar next to the UTC clock turns red while transmitting.

### Added
- **Open log directory** in the menu HAM Operator Toolbox (as in WSJT-X): opens the folder with ALL.TXT,
  hamtoolbox.log and crash.log in Explorer, Finder or the file manager.

### Fixed
- **Program icon:** the Windows program and the macOS app showed the Python logo instead of the program icon.

## [0.19.0-beta.1] – 2026-12-06 – First beta with packages for Windows, macOS and Linux

### Fixed
- **CAT transceivers:** the model list offered only three Xiegu transceivers. It now lists every transceiver the
  bundled Hamlib knows (over 300, e.g. Yaesu FTX-1, Icom IC-7300); typing part of the name filters the list. A new
  transceiver is named after its model, and the automatic port search starts again with the chosen model. The hints
  in the dialog no longer assume a Xiegu transceiver.
- **Errors are no longer lost:** an unexpected error is written with all details to `hamtoolbox.log`, and a crash
  inside a bundled library to `crash.log` (both in the program's log folder). The first error also shows a message
  that names the folder; the program keeps running. Before, the Windows program had nowhere to write them.
- **Packages:** the program (Windows: `HAM Operator Toolbox.exe`) now sits at the top of the unpacked folder,
  next to README.txt; everything else it needs is in the subfolder `_internal`.

### Changed
- **Program name HAM Operator Toolbox:** command `ham-operator-toolbox`, Python package `hamtoolbox`,
  environment variable `HAMTOOLBOX_HOME`.

### Added
- **User packages:** `tools/paket_bauen.py` builds a folder per system that starts without Python or other
  installations, and zips it: the program, README.txt (short introduction for each system), Change.txt,
  LICENCE.txt (GPL-3 and the list of contained parts) and the licence texts in `licences/`. The macOS package
  contains HackRF, Hamlib, codec2 and its own ffmpeg, the Linux package codec2 (new enough for FreeDATA). Linux
  gets `install.sh` (system packages, access to HackRF and serial ports, menu entry), Windows a script for a
  desktop shortcut. GitHub Actions builds the packages for Linux x86_64/arm64, macOS and Windows and checks them
  unpacked with `--check`.
- **Self-check:** `--check` lists every bundled library and helper program and whether it was found; on Windows
  it shows the list in a window.
- **Linux and Windows builds** of the native libraries: `native/bauen.sh` now also builds on Linux x86_64 and arm64
  (GCC), `native/bauen_windows.sh` builds the Windows DLLs with MinGW-w64 (cross-compiled or in MSYS2). Native
  libraries load the same way on all platforms. A GitHub Actions workflow builds and tests on Linux x86_64/arm64,
  macOS and Windows.
- **Windows package contents:** `native/bauen_windows.sh` also builds libhackrf (with libusb), libcodec2 and Hamlib
  (rigctld, rigctl, rotctld, rotctl) for Windows from pinned sources and adds their licence texts. HAM Operator Toolbox starts the
  bundled rigctld without a console window.
- **ffmpeg for Windows:** a single static ffmpeg.exe (ffmpeg 9.1 with x264 and zlib, GPL build) for DATV, ATV and
  voice files. HAM Operator Toolbox prefers the bundled ffmpeg and starts ffmpeg and wsprd without console windows on Windows.
- **HackRF without access:** Search devices (Settings → Devices) now reports a HackRF that is plugged in but cannot be
  opened, with what to do: on Windows update the firmware (2017.02.1 or newer installs WinUSB automatically) or
  install WinUSB once with Zadig, on Linux install the udev rule. The open error says the same.
- **Serial ports for CAT on Windows and Linux:** the port list and the port search now show COM ports (Windows) and
  /dev/ttyUSB…/ttyACM… (Linux), USB ports first and sorted naturally (COM9 before COM10); macOS is unchanged.
  The rotator hint in the settings shows the port name of the running system.
- **Release per device and band** for normal operation. Transceivers with CAT need none; SDR and home-built
  transmitters (HackRF, ESP32-C5) without a release transmit in lab mode via cable only. A release needs a measurement
  report; HAM Operator Toolbox rates it against the limits for unwanted emissions (Germany: BNetzA Vfg. 33/2007, USA: 47 CFR
  97.307, elsewhere ITU-R SM.329) and asks for confirmation if they are exceeded. Settings → Devices → Release.
- **Test bench** in lab mode (HAM Operator Toolbox → Test bench …): a second SDR measures LO leakage, image and harmonics of the
  device under test per band, calibrates the HackRF's I/Q and LO correction and stores the report in the device.
- **LO correction per band** for the HackRF (suppresses the LO leakage), next to the I/Q correction under Bands….
- **I/Q correction per band** for the HackRF (Settings → Devices → I/Q correction → Bands…). Above about 1 GHz the
  correction depends on the frequency: the HF value improves 2 m and 70 cm, but makes 13 cm worse. With a value measured
  per band (`werkzeuge/messung/spiegel_zwei_hackrf.py --einmessen`) the image is at −52 … −63 dBc on 2 m … 13 cm.
  Bands without their own value use the general value.

### Fixed
- **JTTY on Linux:** the decoder planned its FFTs for about 30 s (FFTW_MEASURE) before the first decode on Linux
  arm64; planning time is now limited to 0.2 s per plan.
- **JS8 with GCC:** the JS8 library did not build with GCC (missing `<optional>`).
- **Crash on exit (Linux):** JS8 freed its FFT plans while other decoder threads could still use FFTW.

## [0.18.0] – 2026-12-04 – HackRF on HF with band filter and I/Q correction

### Added
- **Band filter** for the HackRF (Settings → Devices, new column): with an external band filter at the transmitter
  output, the HackRF may transmit on bands narrower than its 1.75 MHz filter (160 m to 10 m, 60 m, 4 m). HAM Operator Toolbox then
  puts the HackRF's center (LO) next to the signal so that center, signal and image stay in the band; without the
  tick nothing changes. The HackRF has strong harmonics on HF, so a filter is needed there anyway.
- **I/Q correction** for the HackRF (Settings → Devices, new column): suppresses the transmitter's image. Measured
  over cable: image about −37 dB without, −52 … −60 dB with correction (60 m, 15 m, 6 m). The value is measured
  per HackRF with `werkzeuge/messung/iq_kalibrieren.py` and a receiver with AGC off.

### Changed
- All number fields use a decimal point (e.g. 0.000), independent of the system language.

### Fixed
- CAT: `rigctld` was not found when HAM Operator Toolbox was started from the Dock or Finder (the app does not get the shell's
  PATH); like ffmpeg it is now also looked up in the Homebrew and MacPorts folders.
- CAT: a wrong serial port no longer leaves a hanging `rigctld` behind. If the transceiver does not answer on the
  configured port, HAM Operator Toolbox asks the other USB ports (read only), takes the one that answers and saves it. Adding
  a transceiver searches the port in the background instead of suggesting the first USB port (the X6200 has two;
  CAT is on the second).
- Transmit check: when a transmitter's filter (HackRF 1.75 MHz) is wider than the band, the message now names the
  band and the way out (transceiver via CAT or Lab mode) instead of the frequency of the filter edge.

## [0.17.0] – 2026-12-01 – CAT transceivers (Xiegu X6200)

### Added
- **CAT transceivers** via Hamlib `rigctld` and the transceiver's USB sound card, tested with the Xiegu X6200
  (Hamlib model 3091, HF + 6 m):
  - Settings → Devices → “Add CAT transceiver …”: model, serial port (“Find port” asks the USB ports, read only),
    baud rate, sound cards, TX audio level and power; HAM Operator Toolbox starts `rigctld` itself if wanted; “Test connection”.
  - Behaves like the other devices: receive in USB-D with waterfall and all decoders, transmit with PTT via CAT for
    all narrow modes (up to 2.8 kHz). Live over cable in both directions with FT8, FT4, PSK31, RTTY, JS8, CW,
    FreeDV 700D and Packet 300 Bd, in the measurement scripts and in the running app (Enable Tx, Halt Tx).
  - Transmit timing from the sound card's output time; timed modes open the transceiver one second early, the
    signal starts at least 0.3 s after the confirmed PTT and the PTT drops only after the audio has left the sound
    card – FT8 arrives with DT ≈ 0.
  - While transmitting, HAM Operator Toolbox polls the transmit state every 0.5 s: the X6200 ends a CAT-keyed transmission
    after about 10 s without CAT traffic.
  - Transmitting uses the dial of the band entry, also without receiving first.
  - Turning the transceiver's dial moves HAM Operator Toolbox along (a band change selects the entry of the current mode);
    outside the amateur bands HAM Operator Toolbox does not follow and pauses reception.
  - Listening (USB, LSB, AM, FM) switches the transceiver to that mode and filter width and passes its audio on;
    all other modes put it back into USB-D.
  - Status bar: S-meter of the transceiver, ALC and SWR while transmitting, red warning when the receive audio clips.
  - New dependency: `sounddevice` (PortAudio); Hamlib needed (`brew install hamlib`).

## [0.16.0] – 2026-11-29 – English user interface, ESP32-C5 with espdr firmware

### Added
- **Device `espdr-c5`**: an ESP32-C5 running the espdr firmware of esp32-sdr-trx, next to the unchanged Zephyr
  firmware's device `esp32c5`. The driver loads the firmware into RAM (the flash is untouched) and uses it for both
  directions, half duplex. Receive at 250 kS/s (lower rates decimated), transmit narrowband (±19 kHz) on 2320–2450
  and 5650–5850 MHz by turning I/Q into the firmware's polar records, with an optional thermal model. Needs the espdr
  package (`pip install -e path/to/esp32-sdr-trx`). See [docs/espdr-c5.md](docs/espdr-c5.md).

### Changed
- **User interface in English**: all windows, menus, messages, error messages, log output and the hints of the
  band table. Qt's own texts (OK/Cancel, file dialogs) are no longer translated into German. Band plan segments,
  guest country rules and the CW, EME, meteor and rain scatter views use English terms; decimal points instead of
  commas in frequencies. README and changelog in English.
- English UI, remaining spots found while walking through the running app: table columns and form labels in the
  FreeDATA, JS8, EME, meteor scatter, Sporadic-E and airplane scatter views, compass points (E/SE/NE instead of
  O/SO/NO), hop categories, “e.g.” in input hints, the placeholder `<CALL>` in the standard messages without a
  callsign, dates as YYYY-MM-DD, city names on the rain radar map (the former German names still work as input).
- Settings: the pages scroll on small screens instead of overlapping texts; the CW beacon dialog shows the
  identification and the repetitions in full; the band table no longer shows “RX only” twice for listening entries.
- Workspaces with a header line (PSK/RTTY/Olivia, HELL, Listen, FreeDV, M17, Packet) describe the chosen band right
  away (mode, dial, “– start RX”) instead of “Choose a band with mode …” until reception starts. Filter widths
  in Listen with a decimal point.

### Fixed
- A DXpedition test depended on the current date.

## [0.15.0] – 2026-11-27 – CW decoder, APRS-IS, LoRa APRS, rotator

### Added
- **CW decoder** in the CW workspace: Morse at the RX frequency (click in the waterfall) or at the strongest tone
  (“Find tone automatically”) as text, with pitch and speed. Decoder core taken over from the project KV4P-HT
  (Goertzel against comparison frequencies, speed after a learning phase, Farnsworth, prosigns); new: continuous
  carriers (beacon, tune) do not count as a dash.
- **APRS-IS** (Settings → Services, off by default; preset rotate.aprs2.net:14580): login with your own callsign and
  the passcode calculated from it, only towards the internet. RX iGate for Packet/APRS over the air (qAR; NOGATE,
  RFONLY, TCPIP, third-party traffic and queries stay on RF, repetitions within 30 s discarded) and JS8 gateway like
  JS8Call: “@APRSIS GRID” as position, “@APRSIS CMD” as APRS message (APJ8CL, qAS). Shared connection, also for
  LoRa APRS.
- **LoRa APRS** (experimental) as a variant of APRS/Packet: 70 cm 433.775 MHz, SF 12, 125 kHz, CR 4/5, sync word
  0x12, payload “<\xff\x01” + TNC2 text; transmit and receive (wideband channel 250 kS/s) with map, messages and
  iGate like AFSK. LoRa physical layer from the project SatSDR (own implementation based on publications).
  Bit conventions not yet checked against a commercial LoRa chip.
- **Rotator control** via Hamlib rotctld, set up in Settings → Devices → Rotator (“Rotator present”, host, port,
  park direction); without a rotator everything stays hidden. One shared connection in the background (polled every
  2 s) for:
  - window HAM Operator Toolbox → Rotator … (Ctrl+R): compass rose with actual direction, target and DX station; target by
    click or input, stop, park (rotators without a park command move to the park direction); “Rotator follows the
    QSO”
  - context menu “Turn antenna: short/long path” in Band Activity, RX Frequency, waterfall, text workspaces, JS8
    station list, DX cluster, DXpeditions, log, Packet/APRS list and map. Direction from the locator (heard, log),
    otherwise from the center of the country per cty.dat (marked “approx.”)
  - button ↻ next to DX Call/Grid in the controls
  - moon, aircraft and antenna tracking in EME, Airplane Scatter and Meteor/Es (their own rotctld fields are gone)

## [0.14.0] – 2026-11-27 – DX cluster, listening

### Added
- **DX cluster** (Telnet, Settings → Services, off by default; node selectable, preset dxc.ve7cc.net:23): login with
  your own callsign, reconnect after disconnects. Window HAM Operator Toolbox → DX-Cluster (Ctrl+K) with country from cty.dat,
  mode from the comment and rating like in Band Activity (Wish List green, DXpedition violet, new DXCC blue, worked
  gray, blacklist hidden); filters “current band only” and “only Wish List, DXpedition, new DXCC”, search.
  Double-click sets mode, band and dial (digimodes: spot frequency as RX audio, DX Call taken over); Wish List
  matches in the status bar.
- **Listening USB, LSB, AM, FM** (RX only, mode “Listen”): workspace with waterfall, filter width, volume, squelch
  with level display and AGC; audio via the audio output. Band entries from 160 m to 70 cm (SSB activity, AM, FM
  calling). The dial stays within the amateur band so that the filter does not extend beyond the band edge either;
  HAM Operator Toolbox never transmits in this mode.

### Changed
- Mode and band selection in groups with a small heading and separator: weak signal, beacons, text, image, data,
  voice, TV and MF, HF, VHF/UHF, microwave, satellite (JS8 is now under text).

## [0.13.0] – 2026-11-26 – WSPR, FST4W, FST4, M17

### Added
- **M17** (open digital voice via FM): channel coding with the reference library libm17 (LSF with callsigns, stream
  frames, LICH, convolutional code/Viterbi, Golay), own 4FSK modem with 4800 Bd (RRC, ±2.4 kHz, level and frequency
  offset from the sync word, frame confirmation and Viterbi error metric against false hits in noise), voice with
  Codec2 3200. Workspace with the DX station's callsign, heard stations, volume, destination (@ALL, callsign),
  source microphone or file and PTT (end frame and EOT on release). Reception via a wideband channel with 48 kS/s.
  Band entries: DV calling frequencies 145.375 MHz and 433.450 MHz. Tested live via cable (V23).
- **WSPR, FST4W and FST4** using the original sources from WSJT-X (WSPR decoder `wsprd`, FST4 encoder and decoder):
  WSPR and FST4W as a beacon with TX share (random, default 20 %) and fixed message “callsign locator dBm” (dBm from
  the power of the equipment), FST4 for slow QSOs with FT8 messages. Periods FST4W 2/5/15/30 min, FST4 15 s to
  30 min, selectable in the header. WSPR and FST4W entries on 160 m to 23 cm without 4 m (the WSPR frequency
  70.091 MHz is outside the German band there; 60 m on 5.3647 MHz, not for class E). Received beacons optionally to
  wsprnet.org (Settings → Services, off by default). Tested live via cable (V22).

### Changed
- Band plan 2 m and 70 cm: FM/DV simplex (145.1935–145.5935 and 433.3875–433.600 MHz) opened for digital voice via
  FM (up to 12 kHz); repeater inputs and outputs stay blocked.

## [0.12.0] – 2026-11-26 – Profiles, Packet 9600 and connections, rain scatter, JS8 multi-decode, guest country

### Added
- **Profiles** (like the configurations of WSJT-X, also for club stations): three freely combinable building blocks –
  **operator** (callsign, name, class, DOK → ADIF OPERATOR), **station** (own or club callsign, location, class,
  region, DOK, own log `hamtoolbox_log_<name>.adi`, own log service accounts, PSK Reporter, contest counter →
  STATION_CALLSIGN) and **equipment** (rig, antenna, power, transmitter → MY_RIG, MY_ANTENNA, TX_PWR). A
  **configuration** combines operator + station + equipment; the TX check uses the stricter class of operator and
  station. Profile view in Settings → Station and under “Edit profiles …” with the tabs configurations, operators,
  stations, equipment (new, copy, rename, delete); each tab with Cancel and Save, “Save” on configurations also
  activates it, as does a double-click. Switching also via the Profiles menu and by clicking the footer, which shows
  configuration, callsign (with OP), locator, class, region or guest country, equipment, log file and contest
  number. Older station profiles are taken over.
- **National rules in a guest country**: privileges of the German classes under CEPT T/R 61-01 (class A) and
  ECC/REC (05)06 (class E, only in the countries listed there; class N never), bands per class from the CEPT country
  list of the DARC (DK5JI; 66 countries, as of 2026-11-26). Examples: Belgium with class E as ON/ on 160–10 m, 6 m,
  2 m and 70 cm; France, Italy, Spain, Norway, Sweden, Great Britain, Ireland RX only for class E; Japan RX only
  without a guest license. Note with source in the status bar.
- **Contest exchange during the QSO** (FT8, FT4, FT2): “Contest off / EU VHF / WW Digi” and serial number in the
  controls. EU VHF with the WSJT-X type 5 messages (callsign hash, RS + number + 6-character locator), WW Digi with
  locator; CQ TEST or CQ WW. Auto Seq takes over number, RS and locator; the own number keeps counting.
- **Log dialog with all important ADIF fields**: tabs contest (CONTEST_ID, STX/SRX, free exchange, DARC_DOK,
  MY_DARC_DOK), propagation (PROP_MODE suggested from tab/band: SAT for QO-100 with SAT_NAME, SAT_MODE,
  FREQ_RX/BAND_RX and uplink as FREQ; EME with moon direction as ANT_AZ/ANT_EL; MS with MS_SHOWER; AS; ES; RS) and
  more (NAME, QTH, OPERATOR, MY_RIG, MY_ANTENNA, NOTES, free additional fields). DISTANCE and COUNTRY/CONT/CQZ/ITUZ
  from cty.dat automatically. ADIF 3.1.7. Cabrillo: exchange “RST + DOK” for DARC contests.
- **QSO area in the text workspaces** (PSK, RTTY, Olivia and now also HELL): DX station, name, QTH, locator,
  reports, start (UTC), “Log …” and “New”; below the earlier QSOs with the station (“already worked 2×”), name, QTH
  and locator suggested from the last QSO. Callsigns marked in the received text (worked today gray, blacklist struck
  through, Wish List green), context menu for the lists.
- **Packet radio 9600 Bd (G3RUH)** via FM on 70 cm (“PACKET-9600”, 430.675 MHz, experimental): scrambler
  x¹⁷+x¹²+1, shaped baseband, TX phase at 48 kS/s, reception via an own wideband channel with 48 kS/s.
- **Connected-mode packet radio** (AX.25 2.0, modulo 8): terminal in the packet workspace with “Connect to … via …”,
  disconnect and “Accept calls”; SABM/UA/DISC/DM, numbered data with RR/REJ, window 4, retry after T1 (adapted to
  300/1200/9600 Bd), combined acknowledgements. Frames arising during a transmission go out together afterwards. The
  monitor shows control frames (SABM P, I N(S)/N(R), RR …).
- **APRS acknowledgements** (checkbox in the packet workspace): messages with a number to the own SSID are
  acknowledged with ack, own messages are repeated after 30, 60 and 120 s until the acknowledgement arrives.
- **JS8: decode all speeds at once** (Normal, Fast, Turbo, Slow, each with its own period; checkbox “decode all”,
  default on); **JS8 spots to PSK Reporter** (heard stations with SNR and locator).
- **Rain scatter 3 cm (experimental)** as a tab for Q65 on 3 cm and on the right of the CW workspace on 3 cm (can be
  switched off in the HAM Operator Toolbox menu, DX station from DX Grid, log entry with PROP_MODE RS): rain radar map of the
  German Weather Service (reflectivity, borders) with city names, locator fields, both stations and rays to the cell;
  a click selects the cell and takes over the dBZ. Outside the DWD area radar from RainViewer (worldwide, without
  dBZ). Values also by hand: azimuth and elevation of both stations to the cell (4/3 earth), scattering angle, rough
  level and S/N estimate (bistatic radar equation, Rayleigh scattering). 3 cm only via transverter.
- Measurement tools and live tests via cable with two HackRF: Packet 9600 Bd (V19, 10/10, cross-check with
  Direwolf), AX.25 connection in half duplex with 1200 and 9600 Bd (V20), FreeDV 700D/700E/1600 without bit errors
  (V21).

### Changed
- Settings in tabs Station, Devices and Services; “Save” and “Cancel” at the bottom (Station: “Close”). “Services”
  with NTP, PSK Reporter and “Upload log entries live” per service (QRZ.com, Club Log, eQSL, LoTW, local programs
  via UDP), each selectable individually.
- Qt's own texts in German (“Abbrechen” instead of “Cancel”, yes/no, file dialogs). (Reverted in the English
  interface.)
- Band selection: packet variants as baud rate (1200/300/9600 Bd).

### Fixed
- SSTV: the VIS header was missed when the edge from the leader to the start bit fell between two millisecond
  windows (hit about every fourth reception depending on the start offset).
- DATV test did not wait for the display (flaky test).

## [0.11.0] – 2026-11-26 – JS8, FT2, regions and guest country, APRS, Airplane Scatter, Cabrillo

### Added
- **JS8 (JS8Call)**: own workspace with band activity per frequency, call list, history and input with frame
  preview; speeds Normal (15 s), Fast (10 s), Turbo (6 s) and Slow (30 s). Decoder and encoder are the original
  `JS8.cpp` from JS8Call (GPL-3.0) as `libjs8c`. The message layer (varicode, Huffman/JSC compression, heartbeat,
  compound callsigns, directed frames) is ported to Python and checked against the original (all 408 packing and
  868 unpacking cases equal). Protocol like JS8Call: multi-part messages with checksum, HB/CQ, @ALLCALL and groups,
  queries SNR?, GRID?, INFO?, STATUS?, HEARING?, AGN?, QUERY CALL with AUTO reply (without AUTO as a suggestion in
  the input field), heartbeat acknowledgements in the subchannel 500 … 1000 Hz, relay (>, *DE*), inbox (MSG,
  MSG TO:, QUERY MSGS, QUERY MSG), block and allow lists for automation, logging. Transmission only after “Enable
  TX”. JS8 standard frequencies 160 m to 2 m. Tested live (V17: 16/16). Build: `native/bauen.sh` (fetches Eigen via
  `tools/js8_quellen.sh`; needs FFTW and Boost).
- **FT2** (Decodium, IU8LMC): 3.75 s T/R, 4-GFSK with 41.67 Hz tone spacing (167 Hz), 77-bit messages like
  FT8/FT4. According to the Decodium source FT2 is the FT4 tone sequence with half the symbol duration; transmitted
  is the FT4 phase at double clock, decoded by the FT4 decoder on time-stretched audio (S/N, frequency and DT
  converted). Frequencies from Decodium 160 m to 23 cm (1.25 m only Region 2), ADIF MFSK/FT2, log button and Auto
  Seq like FT4. Tested live (V18: 15/15 bands).
- **IARU region** in the settings (automatically from the callsign or Region 1/2/3) and **guest country**: with a
  prefix (ON/DO6SJR, PD/…) CEPT applies instead of the German ordinance – class A under T/R 61-01, class E under
  ECC/REC (05)06 with the bands and the band plan of the region, class N RX only. Band plans Region 2 (IARU R2,
  September 2020) and Region 3 (interim plan R3-004, 2019-09-03) with the band limits of the regions (e.g. 40 m up to
  7.3 MHz, 70 cm 420–450 MHz in Region 2).
- **Edit bands and modes** (HAM Operator Toolbox menu or Settings): add, change, copy, remove entries of the band selection;
  filter by mode. Each entry is checked: mode known, dial and audio range completely within an amateur band
  (otherwise it cannot be saved), band plan and license class (“not offered”, “RX only”). Saved in your own
  `baender.toml` (backup `.bak`); deleted default entries are remembered (`entfernt`) and do not come back with new
  defaults; restore default.
- **APRS**: 2 m ISS (145.825 MHz), 10 m 29.250 MHz, HF 300 Bd AFSK via SSB (40/30/20 m), 70 cm 432.500 MHz
  transmittable (APRS channel in the DARC band plan); country-specific frequencies (USA, Japan, Australia, Thailand,
  trials OE/PA) only in the own country per callsign, also with the guest country's prefix; band table fields
  `laender` and `bandplan_ausnahme`.
- **Airplane scatter** (tab on 2 m, 70 cm, 23 cm and 13 cm for FT8, FT4, FT2, Q65, MSK144, JT65, JT4; can be switched
  off in the HAM Operator Toolbox menu), after the idea of AirScout: aircraft from ADS-B (free network source adsb.lol, area
  around the path midpoint, and/or own receiver via dump1090/readsb, SBS port 30003), visibility from both stations
  (4/3 earth radius), distance to the path, bistatic Doppler, forecast of the passes for 30 min with quality. Map
  with path, corridor and aircraft, list of the next passes, notification sound 30 s before, rotator follows the
  midpoint or the aircraft (rotctld, Az/El).
- **23 cm: Q65-15A, Q65-30A and MSK144** for short reflections. Tested live (V16).
- **EME echo test** (tab EME → Echo, like WSJT-X “Echo”): transmit a tone, record your own echo after the delay,
  average the spectra; S/N in 2500 Hz, offset, −3 dB width against libration. Tested live (V15: 5/5 cycles).
- **Cabrillo export** (Log → Cabrillo …): Cabrillo 3.0 for contest logs from a period (UTC) or selected QSOs;
  exchange locator, RST + number, RST + number + locator, RST + locator or free; preview and notes on missing data.
- **Blacklist and Wish List directly at the station**: context menu in Band Activity, RX Frequency or the waterfall
  → call, blacklist, Wish List; menu HAM Operator Toolbox → Blacklist and Wish List … (⌘B).
- **MSK144: period 15 s or 30 s freely selectable** (T/R in the header, 30 s default).
- Button **“Log”** in the workspace FT8/FT4/FT2/Q65/JT65/JT4/MSK144: log a QSO by hand, also without 73.
- Confirmation when closing HAM Operator Toolbox (notice while transmitting).

### Changed
- Band selection in ascending frequency, without repeating the mode (“2 m” instead of “2 m PACKET”; variants only
  with several entries of a band).
- Modes ordered by similarity (FT2 and JS8 after FT8/FT4); “Packet” is called “APRS/Packet”.
- Settings left-aligned; PSK Reporter on its own line.

## [0.10.0] – 2026-11-25 – FreeDATA, FreeDV, Packet, half duplex, EME, workspaces, log

### Added

#### Modes
- **Half duplex on one device**: transmitter and receiver may be the same device. Reception pauses before
  transmitting and continues on the same frequency afterwards – for all transmit paths. The HackRF is switched over
  cleanly (stop streams, wait, close, open freshly); the direct change made a HackRF hang until it was replugged in
  the test. Tested live (V14): FreeDATA dialog with two half-duplex stations via cable, ping, message with a 10 kB
  image, read receipt, reply.
- **FreeDATA** (protocol 0.18, works with original FreeDATA stations): own modem via libcodec2 with the FreeDATA
  modes (signalling DATAC13, acknowledgement DATAC14, data DATAC4, OFDM-500, DATAC1, OFDM-2438), frames byte-identical
  to the original, ARQ with speed levels, ping, CQ/QRV, beacon, station list. Workspace with chat per DX station:
  ✓✓ delivered, blue ✓✓ read (read receipt between HAM Operator Toolbox stations), attachments, images reduced to 640 pixels as
  WebP and shown as preview. Transmit only with “Enable TX”. Band suggestions 80/40/20/17/15/12/10 m in the 2.7 kHz
  segments. libcodec2 newer than 1.2.0 needed: `tools/codec2_bauen.sh` builds it into vendor/codec2. Tested live
  (V13: 9/9 frames via cable).
- **Packet radio** (AX.25, 1200 Bd AFSK per Bell 202 via FM ±3 kHz), tab “Packet”: frame monitor with APRS parsing
  (position uncompressed/compressed, message, acknowledgement, status), positions on the map; transmitting UI frames
  (text, APRS position from the locator, status, message) with SSID, destination and path; position beacon every
  10–120 min. Receiver with three slicers of different mark/space weighting and a clock PLL. Cross-check with
  Direwolf in both directions; in Direwolf's noise test (100 frames) HAM Operator Toolbox decodes 37, Direwolf itself 38. Band
  table (version 12): 2 m APRS 144.800 MHz; ADIF mode PKT. Live via cable 10 of 10 frames, Direwolf on the live
  demodulated audio also 10 of 10 (V11).
- **FreeDV** (digital voice) via libcodec2 (`brew install codec2`, LGPL-2.1, loaded dynamically), tab “FreeDV”:
  modes 700D, 700E and 1600 as USB around 1500 Hz. Reception with playback, sync, SNR, text channel and squelch;
  transmission by PTT from the microphone or an audio file, callsign in the text channel, test frames for bit error
  measurement, at most 10 minutes at a time. Band table (version 13): FreeDV on 80/40/20/17/15/12/10 m (IARU centres
  of activity for digital voice, 40/20 m on 7.177/14.236 MHz). Band plan: new type “voice” (all modes and SSB
  segments, not digimode segments). ADIF DIGITALVOICE/FREEDV. The launcher asks for microphone access with a reason.
- **CW workspace (beacon)**: waterfall at the top, below transmit beacon (identification, speed, carrier,
  repetitions, start/stop) and the level at the RX frequency in large print with maximum and history over 5 minutes
  – for aligning antennas. Before, CW ended up in the FT8 controls with standard messages.

#### Planning and propagation
- **EME tab** for Q65, JT65 and JT4 from 6 m (can be switched off in the HAM Operator Toolbox menu), model from the EME Explorer
  (eme-explorer.j-lab.io), ported function by function and checked against its JavaScript:
  - Operation: moon position, distance, phase, delay, Doppler (own echo and to the DX station), libration and
    spread, fading period, sky temperature, degradation, recommended mode, margin and success per period, verdict;
    decodes.
  - **Doppler tracking** selectable: off / own echo (RX) / DX station (RX and TX, full Doppler); RX smoothly in the
    channel, TX when transmitting.
  - Sky: all-round view centered on the moon with moon path ±6 h, sun, Milky Way, galactic center, beam.
  - Budget: Yagi group or dish, power, cable, LNA, polarization, clouds, horizon, DX station class; path loss (radar
    equation), airmass, noise, Tsys, EIRP, SNR here/there, threshold, fading.
  - Window: moon elevation ±12 h with margin as color, moon at the DX station, rise/set, best window (12 h, button for
    24 h), DXCC entities with the moon above the horizon.
  - Antenna/Sked: azimuth/elevation, rotator via rotctld with moon tracking at an adjustable interval, DX station by
    locator with distance, moon elevation there, common window and Doppler; period selection.
  Station data are saved. Echo test followed later.
- **Meteor scatter** (tab for MSK144): model, data and display like meteor-scatter.j-lab.io – operation with ping
  timeline, sky (radiants, trail ring, apex, moon, constellations, beam), showers with 24 h preview, antenna (density
  rose, recommendation across the radiant, Yagi, sector 500–2200 km or Sporadic-E 900–2300 km with reachable DXCC
  entities, rotator via Hamlib rotctld), sked (distance, directions, midpoint, period). Showers, countries and
  constellations are loaded from the microsite and cached for 30 days.
- **Sporadic-E tab** for FT8, FT4 and Q65 on 10, 6, 4 and 2 m (can be switched off in the HAM Operator Toolbox menu): distance of
  the heard stations over time (short, 1 hop up to ≈ 2350 km, 2 hops), direction of the opening, lower limit for foEs
  per reception (secant law, E layer 110 km), from that the highest frequency for one hop and which bands should
  work; table “foEs needed” per band; rough outlook by season and time of day. Antenna with compass (stations as
  dots, direction of the opening, recommendation), reachable DXCC entities in the sector, optional rotator via
  rotctld; sked with distance and rating for one hop.
- **DXpedition calendar** (menu HAM Operator Toolbox → DXpeditions …, ⌘D): announced and running DXpeditions from NG3K ADXO
  (ng3k.com) and the reports of DX-World (dx-world.net), merged by callsign and cached for one day. Status
  QRV/upcoming/announced, search, “QRV only”, check mark for callsigns already logged. Deviating frequencies from the
  announcements (e.g. “planned FT8 QRGs: 7056, 10131 …”, Fox/Hound) as buttons: a click sets mode, band and dial.
  Decoded DXpeditions are highlighted in violet in Band Activity and waterfall and announced with a sound (at most
  every 10 minutes per callsign) as long as they are not in the log on band and mode; can be switched off in the
  filter bar. Waterfall labels now also show the colors for Wish List, new DXCC and worked.

#### Log and filters
- **Log** (menu HAM Operator Toolbox → Log …, ⌘L, in every mode): all QSOs with upload status, search, ADIF export (selection or
  all visible) and import (without duplicates), delete. Upload status in the ADIF standard fields
  (QRZCOM_QSO_UPLOAD_STATUS, CLUBLOG_QSO_UPLOAD_STATUS, EQSL_QSL_SENT, LOTW_QSL_SENT, DCL_QSL_SENT with date).
- **Log services:** QRZ.com Logbook (API key), Club Log (realtime with application key; disabled after a login error
  so that Club Log does not block the IP), eQSL (POST, credentials not in the URL), LoTW via the installed TQSL; DCL
  as ADIF file for upload on dcl.darc.de (no public interface). Per service “upload every new QSO immediately”;
  uploading a selection or all pending QSOs in the log.
- **Local logging programs:** WSJT-X UDP protocol (heartbeat, QSO Logged, Logged ADIF; Log4OM, N1MM, GridTracker,
  JTAlert → Ham Radio Deluxe, DXKeeper) and ADIF via UDP (e.g. QSO forwarding of HRD Logbook).
- **Filters in Band Activity:** worked on the UTC day and worked on band/mode, each mark (gray), hide or show; CQ
  only; minimum SNR; highlight new DXCC (blue). Blacklist (hide, calls to me never) and Wish List (gold, sound,
  status message) with callsigns/patterns (VK0*, */P), dxcc:3D2 or dxcc:Fiji and loc:JO. Applies to the waterfall
  labels too. DXCC assignment via the country file cty.dat (country-files.com), cached for 30 days. Settings are
  saved.

#### User interface
- **New header** (two rows): mode and band as separate selections. The mode combines variants (Q65, JT65, JT4,
  MSK144, Olivia …), the band selection shows only the bands of this mode (with variant, “RX only”, “exp.”); when
  changing the mode the band is kept if possible. DATV and ATV are in the mode selection (frequency in the tab). Large
  frequency display: the mouse wheel over a digit changes this position, a click selects the position (↑/↓/←/→),
  double-click or Enter for direct input; markers “EXPERIMENTAL” and “RX ONLY”, hint of the band entry next to it.
- **Workspace per mode** instead of a changing last tab: FT8/FT4/Q65/JT65/JT4/MSK144 with tabs on the left (Band
  Activity, Band Activity + Waterfall, Waterfall, Map; for MSK144 additionally Meteor Scatter) and the QSO panel on
  the right; PSK/RTTY/Olivia, HELL, JTTY, FreeDV, SSTV and KG-STV with the waterfall at the top and the view below;
  Packet with monitor and APRS map; DATV and ATV full area. Splitter positions remembered per workspace (settings),
  sensible initial layout.
- **TX bar** at the bottom for all modes: Halt Tx, Tune, TX level, RX/TX audio (only where useful), level at RX, TX
  status.
- Tabs per mode: Band Activity, Band Activity + Waterfall, Waterfall and Map are always visible, plus only the tab of
  the selected mode, which opens when switching (FT8 & co.: Band Activity + Waterfall, unless a general tab is
  already open).
- Tab “Band Activity + Waterfall” in second place (order: Band Activity, Band Activity + Waterfall, Waterfall, Map):
  waterfall at the top, list at the bottom, movable splitter, no view collapses to zero. Both views exist only once;
  they move into the selected tab.
- Callsigns in the waterfall: decoded stations are labelled at their frequency (CQ green, call to me red) and move
  down with the waterfall (narrow and wideband view).
- Double-clicking a labelled station in the waterfall takes it over like in Band Activity (DX station, RX frequency,
  call in the opposite period).
- **Splitters** with three clearly visible grip points instead of a single dot.

### Fixed
- **RX channel phase-continuous during smooth tracking** (EME Doppler, QO-100 beacon tracking): the phase jumped
  with every frequency change, Q65 lost the signal. Found in live test V12.
- **EME transmission with Doppler ramp**: the pre-correction applies to the middle of the transmission and runs as
  a ramp; otherwise up to 0.8 Hz drift per period would arrive at the DX station, which Q65-60A does not tolerate.
- Packet: control rows use the width (fields grow, buttons at natural width), table columns no longer squeezed; the
  map refits its view on every resize (double-click: back) and no longer sits flush with the window edge.
- Views did not adapt when opening: the saved tab of the FT8 workspace took the waterfall from the workspace of the
  saved mode at startup (e.g. FreeDV without waterfall); the layout was computed before the window was laid out and
  the wrong ratio saved. Forms are now left-aligned and grow (macOS centered them narrowly); FreeDV in two columns
  (receive | transmit), the waterfall gets the remaining height.
- The window became wider than the screen when changing the mode: the minimum width now depends only on the visible
  workspace or tab (previously on the widest, e.g. the HELL image with 1800 pixels); the HELL image is in a scroll
  area, long status messages and hints no longer widen the window.
- Workspace layouts are remembered as proportions and converted to the current size on every mode change; views
  with fixed content (FreeDV) get their natural height, the waterfall the rest.
- FreeDV: crash when releasing the PTT (the channel was closed while the transmit thread still accessed it); now
  stop the device first, accesses with a lock.
- The window opens maximized and sets the layouts to fit the screen size.

## [0.9.0] – 2026-11-24 – ATV, DATV reception, band plan, macros

### Added
- **ATV (analog)**, tab “ATV”:
  - AM-ATV per PAL B/G in color (negative modulation, vestigial sideband, FM sound 5.5 MHz; 70 cm video carrier
    434.250 MHz, occupies 6.85 MHz). The CVBS is generated at 20 MS/s and decimated to 10 MS/s.
  - FM-ATV (PAL CVBS, sound subcarrier 6.5 MHz, deviation ±2 MHz, occupies 17.9 MHz; 13 cm and 23 cm) with video
    pre-emphasis per CCIR 405-1 (625 lines), can be switched off in the tab.
  - Source: test pattern, still image or video via ffmpeg with the callsign overlaid; sound from the video file, with
    test pattern and still image a 1 kHz tone (pre-emphasis 50 µs, ±50 kHz deviation).
  - Real-time reception: line and frame sync, PAL color decoder (burst phase, V switch, color control, delay line),
    sound via FFT channel selection with de-emphasis and playback via QtMultimedia; color, sound and volume
    switchable in the tab. Frames only from temporally adjacent fields.
  - Live via cable: AM-ATV 434.25 MHz, FM-ATV 2340 and 1280 MHz in color with sound, without discarded blocks
    (measurement log V8–V10, `werkzeuge/messung/atv_live.py`).
- **DATV reception** in the DATV tab with picture via ffmpeg, key figures and optional recording of the transport
  stream:
  - DVB-S (`dvbs_strom`): clock tracking without symbol loss, reacquisition, polarity via the sync bytes,
    uncorrectable packets with error bit (TEI).
  - DVB-S2 (`dvbs2_strom`): frame tracking with clock slip, offset via the header phase; display of frames with LDPC
    success.
  - DVB-T (`dvbt_strom`): symbol position and offset from the guard interval, continual and scattered pilots.
  - Soft decisions for DVB-S and DVB-T (about 2 dB gain), Reed-Solomon correction.
  - Live via cable without erroneous packets: DVB-S 333 kS/s 1/2, 1 MS/s 2/3, 250 kS/s 7/8; DVB-S2 QPSK 1/2 and 8PSK
    2/3; DVB-T QPSK 1/2 and 16QAM 2/3 (measurement log V5–V7).
- **C core `native/datv`** (`libdatvc`, via `native/bauen.sh`): Viterbi, QPSK PLL, Reed-Solomon (correction and
  encoding), front end, LDPC min-sum, DVB-T cell evaluation, BCH, CRC-8. `werkzeuge/messung/datv_leistung.py`
  measures the real-time factors without hardware; on a Raspberry Pi the DATV tab grays out what cannot run in real
  time (`HAMTOOLBOX_RECHNER=pi4|pi5|voll`, preliminary).
- **TX permission by license class and band plan** (`geraete/bandplan.py`):
  - Bands and maximum bandwidth per class A, E, N per the German amateur radio ordinance AFuV annex 1
    (BGBl. 2024 I No. 175); class in Settings → Station (default A).
  - Segments of the IARU Region 1 band plan (HF and VHF up to 3 cm, Novi Sad 2020) with bandwidth and type (CW,
    digimodes, image, television); television needs the carrier in an ATV/DATV segment, the width is limited by the
    AFuV (FM television on 23 cm up to 18 MHz).
  - The band list only offers entries the band plan provides for; where the own class may not transmit it says
    “RX only”.
  - Contest mode (menu, saved): segment division only as a recommendation, e.g. Feld-Hell on the frequencies of the
    Feld Hell Club; beacon, repeater, FM and satellite downlink segments stay blocked.
  - Lab mode (menu, only until quitting): transmit only via cable, band plan and class do not apply, the transmission
    stays within an amateur band.
- **Macros** editable (PSK/RTTY/Olivia, HELL, JTTY): dialog “Macros …” for F1–F8, saved in `makros.toml`. HELL now
  also has F1–F8.
- **CQ loop** (PSK/RTTY/Olivia, HELL): F1 repeated with pause and maximum count; stops on Stop/Halt Tx and on
  received text as soon as someone sends your own callsign.
- Band table (version 11): Feld-Hell on 160, 80, 40, 30, 17, 12 m per band plan (80/40 m in the ranges of the DARC
  Hell contest), 20/15/10/6 m on the frequencies of the Feld Hell Club (contest mode only).

### Changed
- TX permission: all amateur bands in Germany instead of only 13 cm and 6 cm; band limits per AFuV 2024 (6 m
  50.0–52.0 MHz, 9 cm 3400–3475 MHz). The check of signal, image and filter range within the band remains.
- DATV test receivers 20 to 50 times faster (C core), all faster than real time; DATV transmission with RS encoding
  in the C core, DVB-T 16QAM now 5× real time (previously the buffer ran empty).
- SSTV: occupied range 1000–2400 Hz above dial (previously 0–2400 Hz).
- Calibration K4 of the two HackRF (transmitter +0.398 ppm, receiver +0.245 ppm).

### Fixed
- DATV and ATV: the TX permission checks the own frequency instead of the band entry of the header (previously “RX
  only” or “experimental” of the selected band could block DATV).
- Unused imports and variables removed.

## [0.8.0] – 2026-11-24 – PSK, RTTY, Olivia, Feld-Hell, KG-STV

### Added
- KG-STV (digital still images after JJ0OBZ): own implementation based on the translated and verified protocol
  description of the project multiplatform-KGSTV (G0ORX et al.). 1200 baud, MSK (1200/1800 Hz) or 4-FSK, header with
  convolutional code K = 7, CRC-16/AUG-CCITT, scrambling, image 320 × 240 in 300 JPEG tiles (standard tables, scale
  as in the original), callsign and short messages. Receiver: sync search, frequency offset from the sync sequence,
  MSK via the phase difference per symbol, 4-FSK coherent with phase tracking. Checked against six recordings of the
  original program: text and 300/300 tiles each (MSK/4-FSK, with and without convolutional code). Tab “KG-STV”
  (received image, short messages, transmitting image or text), band table version 10 (SSTV frequencies, QO-100
  10489.625 MHz), `werkzeuge/kgstv_datei.py` (recording → PNG). Live: measurement log T6.
- Feld-Hell (Hellschreiber): 2.5 characters/s, 7 columns of 14 elements (245 elements/s), keyed carrier with soft
  edges; character set 5 × 7 on 11 elements like fldigi. Tab “HELL” with running received image (double print),
  transmit line and macros. Test reader `hell.lesen` for tests and measurements (error-free down to −10 dB). Band
  table version 9 (80 m … 6 cm), ADIF MODE HELL. Live (measurement log T5) 12/12, cross-check with fldigi in both
  directions passed.
- Olivia T/B (tones 2…256, bandwidth 125…2000 Hz; band table 8/250, 16/500, 32/1000): encoding per fldigi
  (`pj_mfsk.h`, GPL-3.0): 7-bit characters as Walsh functions (Hadamard 64), scrambling 0xE257E6D0291574EC with
  offset 13, bit spreading over 64 symbols, Gray coding; tones with 1 − cos window over two symbol periods, ±90°
  phase steps. Receiver: FFT on a quarter-symbol grid, soft bits, Hadamard decoding, search over 128 block positions
  and ±4 tone spacings with averaging, output only after clear sync. Simulation: 8/250 error-free down to −15 dB,
  16/500 and 32/1000 down to −13 dB. Tab now called “PSK/RTTY/Olivia”; band table version 8; ADIF MODE OLIVIA,
  SUBMODE “OLIVIA 8/250”. Live (measurement log T3): 14 of 14 bands 80 m … 6 cm error-free.
- Cross-check Olivia with fldigi 4.2.13 (measurement log T4): fldigi reads our 32/1000 and 8/250, we read fldigi's
  8/250. After that: three empty blocks before and two after the text, the first block is recovered.
- PSK31, PSK63 and PSK125 (BPSK after G3PLX, varicode from SDRangel, GPL-3.0): transmit signal with cosine envelope
  at phase reversals (PSK31 ≈ 60 Hz wide); receiver with symbol clock from the amplitude maximum, AFC (capture
  ±50 Hz via the spectrum of the squared signal, detects false lock at ±baud/2), squelch from phase quality and
  level. Simulation: PSK31 error-free down to −6 dB (S/N in 2.5 kHz).
- RTTY (Baudot/ITA2, 1.5 stop bits, mark high): 45.45 Bd/170 Hz, RTTY-50, RTTY-75, selectable shift
  (“RTTY-50-425”); phase-continuous FSK with soft tone changes; receiver with ATC, UART with start/stop bit check,
  unshift on space, AFC (capture ±100 Hz via the tone pair, fine via the phase rotation of the tone filters), reverse.
  Simulation: ≥ 95 % characters down to −3 dB.
- Tab “PSK/RTTY”: continuous received text (own transmissions red), transmit line, macros F1–F8, DX station by
  double-click, report, logging; switches squelch, AFC, reverse.
- Band table version 7: PSK31 160 m … 3 cm and QO-100, RTTY 80 m … 3 cm and QO-100.
- ADIF: PSK31/63/125 as MODE PSK with SUBMODE, RTTY as MODE RTTY.
- `werkzeuge/messung/klartext_live.py`: live test with two HackRF over the whole band table;
  `--nur-senden`/`--nur-empfangen` for cross-checks with other programs.
- Cross-check with SDRangel (measurement log T2): SDRangel decodes our RTTY error-free (IQ file); HAM Operator Toolbox decodes
  SDRangel's PSK31 live error-free and its RTTY except for the figures shift after spaces (SDRangel sends no new
  FIGS).
- Switch “Unshift on Space” in the PSK/RTTY tab (default on): switch off for DX stations that send no new FIGS after
  a space – figures otherwise appear as letters (“PPQ” instead of “001”). Checked live with the RTTY transmitter of
  SDRangel: with the switch off “599 001 73” correct. `klartext_live.py --ohne-usos`. Live (measurement log T1):
  160 m … 13 cm error-free, 6 cm with 100 Hz device offset without the first word.

### Changed
- TX check: occupied range per mode (`betriebsarten.belegt`); PSK and RTTY are tuned to their center, not to tone 0.
- New calibration (measurement log K3): receiver …2f566163 +0.11 ppm, transmitter …2e517453 +0.373 ppm.

### Fixed
- Main window: on closing, the settings are only written back if they were loaded from the file. A window opened
  with settings passed in (test script) had overwritten the settings file with default values on 2026-11-24.
  Regression test added.
- SSTV: the decoder in the main window received no audio since PSK/RTTY was added (indentation error, ran only with
  an active PSK/RTTY receiver). Regression test added.

## [0.7.0] – 2026-11-23 – MSK144, CW, SSTV, QO-100, DATV, band table

### Added
- MSK144 (15 s) and MSK144-30 with the original code from WSJT-X (`genmsk_128_90`, real-time decoder `mskrtd`,
  36 files) as `libmskc` (`native/msk`); CRC-13 reimplemented without Boost. Decoder on a half-block grid like
  WSJT-X, finds pings from ≈ 150 ms; short messages (40 bit). Audio like WSJT-X: tone 0 at 1000 Hz.
- CW beacon (menu “CW beacon …”): identification in Morse (5–40 WpM, soft edges), then a continuous carrier,
  repeated until Halt Tx; the identification must contain your own callsign. Mode “CW-<WpM>-<carrier s>”.
- Tune button like in Minimal-FTx: continuous carrier 500 Hz below the dial frequency (outside the digimode range),
  at most 20 s, Halt Tx or pressing again ends it.
- Level display “Level at RX”: S/N of a carrier at the RX frequency (50 Hz) with maximum, e.g. for aligning
  antennas on a beacon.
- SSTV (phase 6): tab “SSTV” with live picture build-up, gallery (PNG in the recordings folder) and transmitting an
  image (callsign and text overlaid). Decoder and mode timings from KV4P Desk (VIS detection, slant correction;
  Robot36/72, Martin M1/M2, Scottie S1/S2/DX, PD50–PD290), encoder PySSTV (MIT). Transmitted as a phase
  progression (SSTV is an FM tone, constant envelope in SSB). Automatic frequency correction: offset up to ±250 Hz
  measured at the VIS leader and removed.
- QO-100 (phase 7): beacon tracking (`dsp/bake`) measures the middle beacon (BPSK 400 bit/s, 10489.750 MHz) by
  squaring to < 1 Hz, search range ±25 kHz, locks after two matching measurements; switch “Beacon” in the waterfall
  tracks the correction smoothly (without retuning). Entries with LNB (9750 MHz), uplink offset 8089.5 MHz
  (transmitting on 2400.xxx MHz via the second device) and beacon.
- DATV (phase 8): tab “DATV” (signal center, symbol rate 125 kS/s … 2 MS/s, code rate, test pattern or video file);
  ffmpeg → H.264/MP2 as MPEG-TS with fixed rate, callsign overlaid and as service name.
  - DVB-S (EN 300 421): energy dispersal, RS(204,188), Forney interleaving, convolutional code K = 7 with
    puncturing 1/2 … 7/8, QPSK, RRC α = 0.35; ≈ 6× real time at 333 kS/s.
  - DVB-S2 (EN 302 307-1, CCM, one transport stream): QPSK 1/4 … 9/10, 8PSK 3/5 … 9/10, short and normal frames,
    pilots selectable; BCH, LDPC via the tables of the standard (from GNU Radio gr-dtv, GPL-3.0), PL frames with
    π/2-BPSK header and Gold scrambling; ≈ 8× real time.
  - DVB-T (EN 300 744, 2k, non-hierarchical): QPSK/16QAM/64QAM, code rates 1/2 … 7/8, guard intervals
    1/4 … 1/32, scattered/continual/TPS pilots; 2 MHz channel in the DATV tab.
  - Test receivers for recordings (DVB-S, DVB-S2 with LDPC min-sum, DVB-T with channel estimation).
  - Live via cable: DVB-S, DVB-S2 QPSK 1/2 short 119/119 frames, 8PSK 2/3 normal 45/45, DVB-T QPSK and 16QAM
    error-free. Cross-check with third-party receivers passed: SDRangel (DVB-S, DVB-S2) and GNU Radio gr-dtv
    (DVB-T, 0 packets with error flag).
- Band table (version 6) with all modes on the usual frequencies from 160 m to 3 cm (basis: WSJT-X frequency list,
  Region 1; entries outside the German band limits omitted): FT8, FT4, JT65, JT4, Q65, MSK144, JTTY, CW, SSTV, 3 cm
  terrestrial and QO-100. New fields `sende_versatz_mhz` (duplex/satellite) and `bake_mhz`. An existing user table
  is supplemented with new entries, own changes are kept.
- `sicherheit.AMATEURBAENDER` (Germany, all classes) and `empfangsmitte`: the receiver center stays in the amateur
  band of the dial frequency, also on narrow bands (60 m, 30 m, 160 m).
- Cable test permission (`kabeltest=True`, measurement scripts only): transmitting via cable on all amateur bands;
  the TX check of the app (license, filter range) is unchanged.
- Live test tools for two HackRF One (`werkzeuge/messung/`): `slot_live.py` (whole band table), `jtty_live.py`,
  `cw_live.py`, `sstv_live.py`, `qo100_live.py`, `datv_live.py`, `durchlass.py` (attenuators),
  `dvbt_gegenprobe_gnuradio.py`. Results in `docs/messprotokoll-zwei-hackrf.md`.

### Changed
- HackRF: transmit filter by occupied range (smallest step ≥ signal including offset, at least 1.75 MHz).
- CW on 13 cm at 2320.100 MHz so that the filter range is within the band.

### Fixed
- JT65/JT4: only take over real decodes (ft ≥ 1, deep search from quality 3), discard overlapping weaker ones, fill
  gaps in the recording with noise – fixes the frequency wandering in the live test (994 → 312 Hz) and false hits.
- Build: native libraries are created anew instead of overwritten (otherwise macOS kills running processes with
  SIGKILL because of an invalid signature).
- Cable test on 60 m: transmitter center with 4 or 2 kHz spacing if the band is too narrow for 8 kHz.

## [0.6.0] – 2026-11-23 – JT65 and JT4

### Added
- JT65A–C and JT4A–G with the original code from WSJT-X (`lib/`, 63 Fortran/C files, GPL-3.0) as `libjtc`
  (`native/jt`): encoding (`gen65`, `gen4`), decoders `jt65_decoder` (soft-decision RS) and `jt4_decoder` (Fano, deep
  search with quality limit). Own C interface `hamtoolbox_jt.f90`.
- `modi/jt65`: modes, transmit signal (phase-continuous FSK), decoding (JT4 at 11025 S/s, JT65 at 12 kS/s).
- Integrated into modes, decoder (RX frequency ± tolerance), test generator and ADIF (MODE JT65/JT4 with SUBMODE);
  band table: 13 cm JT4F and JT65C, 6 cm JT4G (experimental).
- `werkzeuge/wsjtx_abhaengigkeiten.py`: determines the required WSJT-X sources automatically.
- `werkzeuge/messung/slot_live.py`: live test of any timed modes with two HackRF.
- Thresholds (tests): JT65A/B −24 dB, JT65C −22 dB, JT4A −22 dB, JT4F −20 dB; no false decodes.
- Live via cable: JT4F and JT65C decoded (measurement log L1).
- `docs/hackrf.md`: peculiarities of the HackRF One (reference error, tuning resolution ≈ 29 Hz, warm-up, band
  edges).
- `werkzeuge/messung/abstimm_ablage.py`: measure the offset of two HackRF against transmit/receive center.
- Measurement log A1/K2: offset proportional to frequency (0.12 ppm) → receiver recalibrated with antenna (+0.20 ppm
  instead of +0.33 ppm), remainder afterwards ±17 Hz.

## [0.5.1] – 2026-11-23 – Band edge

### Fixed
- TX check: the whole passband of the transmitter must be within the band (HackRF: baseband filter 1.75 MHz,
  ESP32-C5: 1.1 MHz with DAC images). Previously only signal, center and image were checked; at 13 cm 2320.09 MHz the
  HackRF's filter range reached down to 2319.32 MHz.
- The transmitter center is chosen to fit the band (`sicherheit.sendemitte`), at 2320.09 MHz → 2320.900 MHz.
- The receiver center is now above the dial frequency (dial + spacing) so that RX tuning at the lower band edge also
  stays within the band.
- HackRF: the baseband filter is set explicitly when transmitting (1.75 MHz) and receiving (0.75 × rate).

### Added
- `werkzeuge/messung/tx_bandkante.py`: measure a transmission at the band edge with a second HackRF.
- `werkzeuge/messung/jtty_live.py`: JTTY live test with two HackRF One (transmit/receive via cable).
- `docs/messprotokoll-zwei-hackrf.md`: calibration of the second HackRF (+0.33 ppm), JTTY live 3/3 decoded.

## [0.5.0] – 2026-11-23 – JTTY

### Added
- JTTY (WSJT-X 3.2.0-rc1, keyboard-to-keyboard without UTC timing): original Fortran code from WSJT-X (`lib/jtty`,
  GPL-3.0) under `native/jtty`, built with gfortran and FFTW as `libjttyc`; own C interface (`hamtoolbox_jtty.f90`:
  encoding, audio, continuous decoding, messages).
- `modi/jtty`: encoding with normalization, transmit signal (4-GFSK, BT 2.0), continuous receiver with updated
  multi-frame messages, function key templates like WSJT-X.
- Tab “JTTY”: received text (messages grow frame by frame, ✓ at the end bit), transmit line, F1–F8, DX station
  (double-click), exchange; immediate transmission via the transmitter; check of the own transmission; ALL.TXT.
- Continuous USB demodulation (complex bandpass) for continuous reception.
- Band table: 13 cm and 6 cm JTTY (experimental, frequencies freely chosen).
- `native/bauen.sh` builds both libraries (JTTY only with gfortran).

### Notes
- JTTY is a release candidate; the format may change until release. Planned: own implementation once the standard
  is fixed.
- The JTTY decoder searches around the RX frequency (± 50 Hz); the app couples it to the RX field.

### Tested
- 55 tests (including round trip down to −12 dB, multi-frame message with updates, transmitting from the user
  interface via the file sink). Live test JTTY pending (from 23.11. with two HackRF One).

## [0.4.0] – 2026-11-22 – Q65 (brought forward from phase 5)

### Added
- Q65 in all periods (15, 30, 60, 120, 300 s) and submodes A–E: encoding like WSJT-X (`genq65`, RR73 special case),
  65-FSK phase-continuous, transmitting via HackRF/C5/file sink.
- Q65 demodulator: symbol spectra on an eighth-symbol grid, sync search over the 22 sync symbols, fast-fading
  probabilities and QRA decoder (codec from WSJT-X, GPL-3.0, `native/q65`, built into libftxc); start offset 1 s from
  60 s periods.
- `modi/betriebsarten`: period, duration, start offset, tone spacing, bandwidth and drift grid per mode; slot
  sequence, drift search (grid = tone spacing/duration), schedule and transmitter use them.
- Band table: 13 cm Q65-30B/Q65-60C, 6 cm Q65-30C/Q65-60D (experimental, check frequencies against the band plan);
  test generator with Q65 modes.

### Measured
- Without prior knowledge (AP) 50 % threshold: Q65-15A ≈ −18.5 dB, Q65-30A ≈ −21 dB (WSJT-X with AP lists ≈ 3 dB
  better; AP and averaging are a point for extension).
- Live via cable: Q65-30B from the app via HackRF, ESP32-C5 decodes 2 of 3 (+6/+7 dB, DT +0.1 s, drift +1.4/+2.0 Hz/s);
  the first transmission fell into the warm-up phase of the C5.
- 47 tests green.

## [0.3.0] – 2026-11-22 – Phase 3: transmitting FT8/FT4

### Added
- Transmitting via a selected transmitter (header “Transmitter”): HackRF One (main path), ESP32-C5 (experimental),
  file sink. Signal 100 kHz below the HackRF center so that LO leakage and image stay within the band on 13 cm; TX
  permission for all occupied frequencies.
- Precisely timed transmission: the stream opens 1 s before the slot, start via the number of delivered samples,
  0.5 s after slot start; joining an own running slot up to 2 s (FT8) or 1 s (FT4).
- Enable Tx, Halt Tx (immediately), Tx even/odd, Tx1–Tx6, Hold Tx Freq, TX level (TX-VGA).
- Auto Seq like WSJT-X (calling CQ and replying; RR73/RRR/73), double-click calls the station in the opposite
  period; watchdog after 20 transmissions without progress.
- Log dialog after a complete QSO, entry in `hamtoolbox_log.adi` (ADIF 3.1).
- ALL.TXT with Tx lines.
- Check of every transmission: if a second device (e.g. ESP32-C5 via cable) hears the own transmission, the app shows
  S/N, DT and frequency.
- Test generator (menu): message, audio frequency, frequency offset, drift, S/N, count, slots.
- Confirmation before the first transmission on an experimental band per session; transmitting only with a
  callsign; halt on quitting.

### Changed
- DT per WSJT-X convention (relative to 0.5 s after slot start).

### Tested
- 38 tests (waveform decodable, schedule, Auto Seq both directions, watchdog, TX block, transmitting from the user
  interface via file sink, TX level).
- Live via cable: HackRF transmits CQ from the app, ESP32-C5 listens: 3 of 3 transmissions confirmed
  (−13/−8/−7 dB, DT +0.1 s, correct even slots).

## [0.2.0] – 2026-11-22 – Phase 2: FT8/FT4 reception

### Added
- FT8/FT4 decoding with libftx (C++, from Minimal-FTx) via a C interface (`native/libftx`, build with
  `native/bauen.sh`), encoder/GFSK for test signals and phase 3.
- Slot sequence: baseband with time stamps, correctly timed slots, decoding in the background shortly after the end
  of the transmission (FT8 at 13.9 s).
- Drift search for drifting receivers (ESP32-C5): 1 Hz/s grid up to ±20 Hz/s around the tracked estimate; measured:
  libftx tolerates ±0.5 Hz/s residual drift. Drift display.
- Frequency correction in Hz; shift-click on a known signal in the wideband view sets it. With drift search decoding
  up to 5.5 kHz, narrowband view 0–5 kHz.
- Clean USB demodulation (only the upper sideband of the baseband).
- Band Activity with slot separators, highlighting of CQ and messages to me, distance and bearing in the tooltip; RX
  Frequency (±60 Hz around RX and to me); double-click takes over DX station, locator and RX frequency (Tx1–Tx6
  follow).
- Map: heard stations from the decodes.
- ALL.TXT in the style of WSJT-X.
- PSK Reporter (IPFIX, from FTx-Decoder): can be enabled in the settings, off by default; only for real receivers,
  collected and sent at most every 2 min.
- ADIF module (`dienste/adif.py`, ADIF 3.1, bands up to 1.25 cm); logging QSOs follows with transmitting in phase 3.
- File source with time reference (`?t0=…&echtzeit=0`) for reproducible tests.
- macOS: name “HAM Operator Toolbox” in the menu bar, app icon, launcher `tools/make_macos_app.py`.

### Changed
- ESP32-C5: digital gain 42 dB by default (with 36 dB the 4-bit window quantizes too coarsely).

### Tested
- 28 tests (including reference recording, round trip FT8/FT4, drift 6 Hz/s, end-to-end via the user interface).
  Live: HackRF transmits FT8 via cable, ESP32-C5 receives in the app: 3 of 4 transmissions decoded (−17 … −12 dB,
  offset ≈ +3 kHz, drift +8 → +3 Hz/s); the first fell into the warm-up minute of the C5.

## [0.1.0] – 2026-11-22 – Phase 1: framework and firmware base

### Added
- Single-window user interface (PySide6): header with receiver, band, dial frequency, UTC clock with period display
  (even/odd) and NTP status; tabs Band Activity, Map, Waterfall; on the right RX Frequency, Tx1–Tx6 (standard
  messages), control buttons (transmitting locked until phase 3).
- Waterfall: wideband (whole span, dial/RX markers, spurious lines n × 40/48 MHz) and narrowband 0–3 kHz from dial;
  a click sets the RX frequency; levels follow the noise floor.
- Offline map with Maidenhead fields, own location and heard stations (distance, bearing).
- Settings: callsign, location (locator, coordinates or city), devices with role, calibration (ppm) and gain, NTP
  server; last selection and window are saved.
- Band table as an editable TOML file in the configuration folder; FT8/FT4 on 13 cm, 6 cm and QO-100 marked as
  “experimental”.
- Device layer: HackRF One via libhackrf (several devices by serial number, continuous RX/TX streams, preamplifier
  and antenna power always off), ESP32-C5 (own implementation of the serial protocol, reception 250 kS/s,
  temperature, experimental transmitting), file source and sink (SigMF, npy, cs8, I/Q WAV), TX permission 13 cm/6 cm
  including image.
- DSP: spectrum/waterfall, continuous narrowband channel (dial → 12 kS/s, independent of block size).
- Firmware: `firmware/esp32c5/bauen.sh` (workspace, patches, build, flashing) and README.
- Tests (19) including an emulated ESP32-C5 and the user interface without a screen; live check with ESP32-C5 and
  HackRF on 13 cm.
- Documentation `docs/architektur.md`.

## [0.0.1] – 2026-11-22 – Phase 0: analysis and feasibility

### Added
- Analysis of the related projects and the ESP32 SDR projects, stack and architecture proposal
  (`docs/phase0-analyse.md`).
- Measurement log with ESP32-C5 (Waveshare ESP32-C5-WIFI6-KIT-N32R8-U) and HackRF One
  (`docs/messprotokoll-phase0.md`), evaluation of the clock options (`docs/taktoptionen.md`), final report with
  firmware concept (`docs/bericht-phase0.md`).
- Board overlay and configuration for the Waveshare ESP32-C5 under esp-sdr-zephyr v0.2.0 (`firmware/esp32c5/boards/`),
  patch for the transmit range from 2300 MHz (`firmware/esp32c5/patches/`).
- Measurement tools (`werkzeuge/messung/`): C5 reception, drift log, test transmissions with band lock, transmissions
  in FT8 timing, spectrum/harmonics measurement, tone analysis, LTE calibration of the HackRF, FT8 test generator via
  HackRF, FT8 reception and decoding with the C5.

### Decided
- License GPL-3.0-or-later, user interface PySide6, decoder libftx.
- FT8/FT4 on 13 cm and 6 cm experimental; two HackRF One (transmit/receive); ESP32-C5 as experimental receiver;
  ESP32-S3 dropped.
