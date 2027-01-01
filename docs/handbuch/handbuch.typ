// HAM Operator Toolbox – user manual. Build: .venv/bin/python tools/handbuch_bauen.py
// Pictures: .venv/bin/python tools/handbuch_bilder.py (docs/handbuch/bilder/)

#let version = sys.inputs.at("version", default: "dev")
#let akzent = rgb("#1b2a44")

#set document(title: "HAM Operator Toolbox – User Manual", author: "DO6SJR")
#set page(paper: "a4", margin: (x: 2cm, top: 2.2cm, bottom: 2.4cm),
  header: context { if counter(page).get().first() > 2 [
    #set text(8.5pt, fill: gray)
    HAM Operator Toolbox #h(1fr) User Manual · version #version
  ] },
  footer: context { if counter(page).get().first() > 1 [
    #set text(8.5pt, fill: gray)
    #h(1fr) #counter(page).display() #h(1fr)
  ] })
#set text(font: ("Helvetica Neue", "Helvetica", "Arial"), size: 10.5pt, lang: "en")
#set par(justify: true, leading: 0.62em, spacing: 0.9em)
#set heading(numbering: "1.1")
#show heading.where(level: 1): it => { pagebreak(weak: true); v(0.4cm); text(20pt, fill: akzent, it); v(0.3cm) }
#show outline: set heading(numbering: none)
#show heading.where(level: 2): it => { v(0.4cm); text(13.5pt, fill: akzent, it); v(0.1cm) }
#show heading.where(level: 3): it => text(11.5pt, fill: akzent, it)
#show link: set text(fill: rgb("#1a5fb4"))
#set list(indent: 0.4em)
#set enum(indent: 0.4em)

#let bild(datei, unterschrift, breite: 100%) = figure(
  box(stroke: 0.5pt + luma(190), image("bilder/" + datei + ".png", width: breite)),
  caption: unterschrift)
#let hinweis(farbe: rgb("#e8f0fb"), rand: rgb("#1a5fb4"), inhalt) = block(width: 100%, fill: farbe,
  stroke: (left: 3pt + rand), inset: (x: 10pt, y: 8pt), radius: 2pt, inhalt)
#let achtung(inhalt) = hinweis(farbe: rgb("#fdecea"), rand: rgb("#b00020"), inhalt)
#let knopf(t) = box(fill: luma(235), stroke: 0.5pt + luma(170), inset: (x: 4pt, y: 1.5pt), radius: 2pt,
  outset: (y: 1.5pt), text(9.5pt, t))
#let menue(..teile) = teile.pos().map(t => strong(t)).join(" → ")

// --- Title page ------------------------------------------------------------------------------------------------------
#page(header: none, footer: none, margin: 2.5cm)[
  #v(3cm)
  #align(center)[
    #image("../../src/hamtoolbox/resources/hamtoolbox.svg", width: 4.2cm)
    #v(1cm)
    #text(30pt, weight: "bold", fill: akzent)[HAM Operator Toolbox]
    #v(0.2cm)
    #text(16pt)[User Manual]
    #v(0.6cm)
    #text(12pt, fill: gray)[Version #version]
    #v(2.5cm)
    #text(11pt)[Software for digital amateur radio modes from 160 m to 3 cm \
      One window, inspired by WSJT-X \ CAT transceivers · experimental: HackRF One and ESP32-C5]
  ]
  #v(1fr)
  #align(center, text(9.5pt, fill: gray)[
    73 de DO6SJR · #link("https://github.com/sjunger/ham-operator-toolbox") \
    Free software under the GNU General Public License, version 3 or later. It comes without any warranty.
  ])
]

#[
  #set text(9.5pt)
  #set par(leading: 0.5em)
  #show outline.entry.where(level: 1): it => { v(3pt); strong(it) }
  #outline(title: text(20pt, fill: akzent)[Contents], depth: 2, indent: auto)
]

= About this manual

HAM Operator Toolbox brings many amateur radio modes into one program: the weak signal modes of WSJT-X, text and
image modes, packet radio and APRS, digital voice and amateur television. This manual explains how to set the
program up, how the main window works and how to operate each mode. Every chapter has a picture of the window as
you will see it.

You do not have to read everything. If you are new, read chapters 2 to 4 and then the chapter of the mode you want
to use.

#hinweis[
  *Beta version.* HAM Operator Toolbox is a private, non-commercial project and still a beta version. It works for
  the author, but it has not yet been tested widely. If something does not work as described, please report it on
  the project page: #link("https://github.com/sjunger/ham-operator-toolbox/issues").
]

#achtung[
  *Transmitting.* You need a valid amateur radio licence to transmit. You alone are responsible for what you
  transmit. HAM Operator Toolbox only transmits inside the amateur radio bands and checks the band plan and your
  licence class, but it cannot know your local rules in every detail.
]

== What you need

- A computer with *Windows 10 or 11*, a *Mac with Apple Silicon* (M1 or newer) or *Linux* (Ubuntu 24.04, Debian 13,
  Linux Mint 22, a current Raspberry Pi OS 64-bit, or newer).
- A radio: a *transceiver with CAT* and USB sound card (for example Yaesu FTX-1, Icom IC-7300, Xiegu X6200 – over
  300 models are supported), a *HackRF One* (experimental), or an *ESP32-C5* board (experimental).
- An internet connection is helpful (time check, country data, log services, DX cluster) but not required.

== Words used in this manual

/ Dial: the frequency shown at the top of the window – the "suppressed carrier" frequency of the transceiver in
  USB.
/ Audio frequency: the position of a signal above the dial, from 0 to about 3000 Hz. RX and TX in the bottom bar
  are audio frequencies.
/ Slot (period): the time raster of FT8, FT4, Q65 and similar modes, for example 15 seconds for FT8. Stations
  transmit in the *even* or in the *odd* slots.
/ Workspace: the part of the window for one group of modes. It changes when you choose another mode.

= Installation

Download the ZIP file for your computer from the
#link("https://github.com/sjunger/ham-operator-toolbox/releases")[Releases page] – under "Assets" of the newest
version:

#table(columns: (auto, 1fr), stroke: 0.5pt + luma(200), inset: 6pt,
  table.header([*Computer*], [*File*]),
  [Windows 10/11], [`HAM-Operator-Toolbox-<version>-windows-x86_64.zip`],
  [Mac with Apple Silicon], [`HAM-Operator-Toolbox-<version>-macos-arm64.zip`],
  [Linux PC], [`HAM-Operator-Toolbox-<version>-linux-x86_64.zip`],
  [Linux ARM 64-bit (Raspberry Pi)], [`HAM-Operator-Toolbox-<version>-linux-arm64.zip`],
)

Nothing has to be installed: the program and everything it needs are inside the ZIP file. Your settings and your
log are stored in a separate folder, so you can replace the program folder with a newer version at any time
without losing anything.

== Windows

+ Right-click the ZIP file and choose *Extract All …*. Do not start the program inside the ZIP file.
+ Open the extracted folder and double-click *HAM Operator Toolbox.exe*.
+ The program is not signed. If Windows shows "Windows protected your PC", click *More info*, then *Run anyway*.
+ Optional: double-click *Desktop shortcut.bat* to put a shortcut on the desktop.

*Drivers.* The HackRF One gets its driver automatically (firmware 2017.02.1 or newer; otherwise install WinUSB
once with Zadig). A CAT transceiver needs the driver of its USB serial chip if Windows does not find one by itself –
for example Silicon Labs CP210x for many Yaesu and Icom radios, WCH CH342/CH343 for the Xiegu X6200.

*Virus scanner.* Some virus scanners check new programs very thoroughly the first time and may even stop them. If the
program closes right after starting, try again or allow the program folder in your virus scanner.

== macOS

+ Double-click the ZIP file; then double-click *HAM Operator Toolbox.app*.
+ The program is not signed by Apple. macOS says that it cannot check it for malicious software. Click *Done*
  (not "Move to Bin").
+ Open #menue("System Settings", "Privacy & Security"). Scroll down; next to "HAM Operator Toolbox was blocked"
  click *Open Anyway* and enter your password.
+ Double-click the program again and click *Open Anyway*. From now on it starts with a normal double-click.

You may move the app into the folder *Applications*.

== Linux

+ Unzip the ZIP file into a folder of your choice, for example your home folder.
+ Once: open a terminal in this folder and run `./install.sh`. It installs what the program needs (sound, USB
  access for the HackRF, access to serial ports for CAT) and adds HAM Operator Toolbox to the application menu. It
  asks for your password. Log out and in again afterwards.
+ Start HAM Operator Toolbox from the application menu, or in the folder with `"./HAM Operator Toolbox"`.

== Updates

Once a day the program looks for a new version on GitHub. If there is one, a green button *Update* appears at the
bottom right of the main window. You can also look yourself: #menue("HAM Operator Toolbox", "Check for updates …").

+ Click the green button. The window shows what is new.
+ Click *Download update*. You can go on working meanwhile. The program checks the signature and the checksum of the file and tests
  whether the new version runs on your computer.
+ Click *Install and restart*. The program closes, is replaced and starts again; this takes up to a minute. It does
  not do this while a transmission is running.

Your settings and your log are kept. If something goes wrong, the old version is put back. If the program cannot
write to its own folder, it says so; then download the ZIP file as described above and replace the folder yourself.

The daily look is switched off in #menue("Settings", "Services") under *Updates*. Nothing about you or your station
is sent.

== Checking the installation

If something does not start, run the program with the option `--check`. It lists every part it needs and
whether it was found. The README.txt in the program folder explains how to open a command window for this.

= First start

When you start the program for the first time, three things need to be set: your station, your radio and the
mode and band. All settings are in #menue("HAM Operator Toolbox", "Settings …").

== Station: callsign, locator and licence

#bild("einstellungen-station", [Settings, tab Station: configurations made of operator, station and equipment])

The tab *Station* holds *profiles* like WSJT-X: an *operator* (callsign, name, licence class), a *station*
(location, locator, own log) and *equipment* (transmitter, power, antenna). A *configuration* combines one of
each. Most people need only the configuration "Standard".

+ Open the tab *Operators*, enter your *callsign*, your *name*, your licence *class* and, if you have one, your DOK. The class decides on which
  bands the program lets you transmit (German classes A, E and N; with a callsign from the USA,
  Canada, Australia, Japan or the United Kingdom the classes of that country; with a CEPT licence abroad the rules of
  the guest country). The program blocks transmitting outside your bands. It shows your
  power limit but does not enforce it.
+ Open the tab *Stations* and enter the *location* – a locator such as JO31JF – and the *IARU region* (1: Europe,
  Africa, Middle East; 2: Americas; 3: Asia-Pacific). Each station has its own *log file*.
+ Click *Save*.

Club stations and portable operation: create more operators, stations or equipment and combine them into further
configurations. The active configuration is shown at the bottom right of the main window; a click there switches it.

== Devices: your radio

#bild("einstellungen-geraete", [Settings, tab Devices with a CAT transceiver and a HackRF One])

Click *Search devices*. Connected HackRF One, ESP32-C5 boards and CAT transceivers are found and added. Each device
has a *role*: *Receive*, *Transmit* or *Receive + Transmit*.

=== CAT transceiver

#bild("cat-dialog", [Setting up a CAT transceiver (here a Yaesu FTX-1)], breite: 70%)

A transceiver with CAT (computer control) and a USB sound card is the easiest way to start. HAM Operator Toolbox
switches frequency, mode and PTT through CAT and sends and receives audio through the transceiver's USB sound card.
Click *Add CAT transceiver …* (or double-click an existing one):

+ *Hamlib model*: type part of the name, for example `FTX-1` or `IC-7300`, and pick your radio from the list.
+ *Serial port*: click *Find port*. The program tries all serial ports. Yaesu radios often have two ports; CAT
  normally runs on the one called "Enhanced".
+ *Baud rate*: the same value as in the CAT menu of your transceiver.
+ *Sound input (RX)* and *Sound output (TX)*: the USB sound card of the transceiver ("USB Audio Device" or
  similar). Part of the name is enough.
+ Click *Test connection*. A green tick with the frequency and the mode (for example "PKTUSB") means it works.

#hinweis[
  *In the transceiver.* For transmitting, the program switches the transceiver to USB data mode (DATA-U, PKTUSB).
  In the menu of the transceiver the audio source for data mode must be *USB*. Set the output power on the
  transceiver itself, unless you tick "set before each transmission".
]

=== Transverters

A transverter moves another band to your transceiver, for example 2 m to 28 MHz. Double-click the transceiver in the
table and click *Transverters …*. Choose a band, click *Add* and check the line: *RF from* and *RF to* are the range on
the air, *Radio from (IF)* is the frequency on the transceiver that belongs to *RF from*. You can enter several
transverters, for example one for 2 m and one for 70 cm.

Then simply select the band. For 144.174 MHz the program sets the transceiver to 28.174 MHz; display, log and spots
show 144.174 MHz. Switching the cable or the transverter is up to you. The frequency on the transceiver must lie in an
amateur band, too: with a 28 MHz IF, 2 m works up to 145.7 MHz.

Most transverters have their oscillator below the band. If yours has it above the band, tick *LO above RF*. The radio
frequency then falls when the band frequency rises, and the program swaps USB and LSB on the transceiver. The
transceiver must support the data mode on LSB via CAT. This has only been tested with a simulated transceiver.

#achtung[
  Too much drive power destroys a transverter. Set the permitted power on the transceiver before you transmit. If the
  transceiver accepts its power via CAT, enter it under *Drive power*. If "set before each transmission" is ticked,
  the program does not transmit via a transverter without this value.
]

=== FM handheld with DigiRig or AIOC

A handheld radio on an audio adapter works for *Packet 1200 Bd*, *APRS*, *SSTV* and listening. Supported adapters:
DigiRig Mobile, DigiRig Lite and AIOC. Plug in the adapter, click *Add FM handheld …* and

+ choose the *Adapter*. Leave *PTT port* on "find automatically" unless several adapters are connected.
+ check the *sound input* and *sound output*: the sound card of the adapter, not the microphone of the computer.
+ click *Check adapter* (nothing is transmitted), then *Test PTT …* with a dummy load: the radio must show that it
  transmits for one second.

#bild("handfunk-dialog", [Setting up a handheld radio with an audio adapter], breite: 70%)

There is no CAT, so the program cannot tune the radio. *Set the frequency and FM at the radio yourself*; the status
bar shows what to set, for example "set the radio to 144.8000 MHz FM". Band limits are checked against the frequency
in the program, not against the radio.

Switch off power saving, VOX and tone squelch at the radio, open the squelch and turn the volume to about half. Start
with a low *TX audio level* and raise it until other stations decode you reliably. If the beginning of a transmission
is cut off, raise *Delay after PTT*. 9600 Bd, M17 and all SSB modes such as FT8 are blocked with a handheld.

=== HackRF One and ESP32-C5 (experimental)

These software defined radios receive and transmit directly. In the table you can set the *error in ppm* (frequency
correction), the *gain* and the *band filter*: on HF and 4 m the HackRF transmits only when an external band filter
is fitted.

#achtung[
  HackRF and ESP32-C5 transmit on the air only after a measurement has shown that their unwanted emissions are
  within the limits (column *Release*). Until then they transmit in *lab mode* only – via cable with enough
  attenuation into a dummy load or measuring receiver, never with an antenna (see chapter "Lab mode").
]

=== I/Q file

*Add I/Q file …* adds a recording (`.sigmf-meta`, `.npy`, `.cs8`, `.wav`) as a receiver. This is useful to test the
program without a radio – the pictures in this manual were made that way.

== Services

#bild("einstellungen-dienste", [Settings, tab Services])

The tab *Services* collects everything that uses the internet. All of it is optional and switched off except the
time check and the look for new versions:

- *Time*: the program checks the computer clock against an NTP server. FT8 and similar modes need a clock that is
  correct to within about one second; the result is shown at the top right ("Time: +12 ms").
- *Updates*: looks for a new version once a day; see the chapter "Installation".
- *PSK Reporter* and *wsprnet.org*: report the stations you receive.
- *DX cluster* and *APRS-IS*: see the chapters "DX cluster" and "Packet radio and APRS".
- *Upload log entries live*: each new QSO goes immediately to QRZ.com, Club Log, eQSL, LoTW or local programs.

== Choosing mode and band

Close Settings. At the top of the main window choose the *mode* (for example FT8) and then the *band*. The dial
frequency is set to the usual frequency of the mode on that band. Click *Start RX*.

#hinweis[
  With a CAT transceiver, changing the band also tunes the transceiver – even if reception was not started yet;
  reception then starts by itself.
]

= The main window

#bild("ft8-hauptfenster", [The main window in FT8 with received stations])

== Header

- *Receiver* and *Transmitter*: the devices from Settings. *Start RX* starts and stops reception.
- *Mode* and *Band*: the band list shows only the bands of the chosen mode. Entries you may not transmit on with
  your licence class are marked "RX only"; a gray *RX ONLY* label then appears next to the band.
  Entries with a country code, such as "70 cm JA", are offered only in that country. In the United Kingdom 431–432 MHz
  is blocked within 100 km of London; the program checks this with your locator.
- Next to the frequency you see the highest power allowed for your licence class, for example "max 75 W PEP". It turns
  red when the power in your equipment profile is higher. The EME tab (page _Budget_) does the same with the power
  entered there, the DATV and ATV views with the frequency set there. Orange means: check it yourself, because the limit
  applies to the radiated power or because your licence must allow the higher power. This is a reminder, it does not
  block transmitting. It is available for the national licence classes of Germany, the USA, Canada, Australia, the
  United Kingdom and Japan. For other countries and for guests with a CEPT licence it follows the CEPT country list of
  the DARC (about 60 countries).
- *Dial*: the frequency display. Turn the mouse wheel over a digit to change it, or type a frequency.
- *Clock and period bar*: UTC time, even or odd slot and the second within the slot. The bar turns *red* while
  the program transmits.
- *Time*: result of the time check (green: fine; yellow or red: correct the computer clock).

== Tabs on the left

- *Band Activity*: all decoded messages of the band. Each slot starts with a gray line with time and number of
  decodes.
- *Band Activity + Waterfall* and *Waterfall*: the spectrum above the dial. The green line marks the RX
  frequency, the red line the TX frequency. Click into the waterfall to set the RX frequency; the TX frequency
  follows unless *Hold Tx Freq* is on. Double-click a callsign written in the waterfall to answer that station,
  right-click it for the station menu (Blacklist, Wish List). Callsigns close together move down a line. If there is
  no room left, older ones and less important ones are not written; the Band Activity list always shows all of them.
- *Map*: the stations you heard, with their locators.
- Depending on band and mode further tabs appear: *Meteor-Scatter*, *Sporadic-E*, *EME*, *Airplane Scatter* and
  *Rain Scatter* (see chapter "Propagation tools").

#bild("ft8-wasserfall", [Band Activity with waterfall: decoded callsigns are written into the waterfall])

In a narrow window the tab bar wraps into further lines, so that all tabs stay visible:

#bild("ft8-schmal", [Narrow window: the tabs in two lines], breite: 80%)

== Colors in Band Activity

#table(columns: (auto, 1fr), stroke: 0.5pt + luma(200), inset: 6pt,
  table.cell(fill: rgb("#1f5f2b"), text(white)[green]), [a station calling CQ],
  table.cell(fill: rgb("#8b1c1c"), text(white)[red]), [a station calling *you*],
  table.cell(fill: rgb("#c9a227"))[gold], [a station on your Wish List],
  table.cell(fill: rgb("#7b4fa0"), text(white)[violet]), [a DXpedition from the DXpedition calendar],
  table.cell(fill: rgb("#2a62c9"), text(white)[blue]), [a DXCC entity you have never worked],
  table.cell(fill: luma(200))[gray], [already worked (today, or on this band in this mode)],
)

While your log is still empty or small, most stations are a new DXCC entity and appear blue instead of green. Untick
*new DXCC* above the list if you do not want this.

The filters above the list decide what is shown: worked stations *mark*, *hide* or *show*; *CQ only*; a minimum
S/N. *Blacklist / Wish List …* edits the two lists; a right-click on a callsign adds it.

== Bottom bar

The bar at the bottom is the same in every mode:

- *Halt Tx* stops a running transmission at once. *Tune* sends a carrier for at most 20 seconds, 500 Hz below
  the dial, to tune an antenna tuner.
- *TX level*: gain of the transmitter (HackRF).
- *RX* and *TX*: audio frequency for receiving and transmitting. *Hold Tx Freq* keeps the TX frequency when you
  answer a station on another frequency.
- *Level at RX*: the S/N at the RX frequency, continuously – useful to align an antenna on a beacon.

The status line at the very bottom shows what the program is doing and the active configuration.

== The menu

The menu *HAM Operator Toolbox* contains Settings, *Bands and modes …*, *Log …*, Blacklist and Wish List,
*DXpeditions …*, *DX-Cluster …*, *Open log directory*, *CW beacon …*, *Contest mode*, *Lab mode*, *Test bench …*,
the *Test generator …* and the switches for the propagation tabs. The menu *Profiles* switches the
configuration.

Switches like Hold Tx Freq, Tx even/odd, Auto Seq and the preferences of each workspace are kept for the next
start. Switches that would transmit by themselves (Enable Tx, beacons, automatic replies) always start off.

= FT8 and FT4

#bild("ft4", [FT4 on 20 m])

FT8 (15 s slots) and FT4 (7.5 s slots) are the most used weak signal modes. HAM Operator Toolbox works like WSJT-X.

== A QSO step by step

+ Watch *Band Activity*. A green line is a station calling CQ.
+ *Double-click* the line. The program takes over callsign and locator (DX Call, DX Grid), sets the RX frequency
  and fills the six *standard messages* Tx1 to Tx6.
+ Click *Enable Tx*. With *Auto Seq* on, the program sends the next message in the next suitable slot: your call
  with locator, then the report, R+report, RR73 and 73.
+ After the last message the program asks whether to log the QSO. *Log* logs it by hand at any time.

To call CQ yourself: click a free spot in the waterfall (with *Hold Tx Freq* off the TX frequency follows), or
type the TX frequency in the bottom bar; select *Tx6* (CQ) and click
*Enable Tx*. *Tx even/1st* or *Tx odd/2nd* decides in which slots you transmit; when you answer a station, the
program chooses the opposite slot of that station.

*Halt Tx* stops at once. *Enable Tx* switches off automatically after many transmissions without an answer.

== Contest

The field *Contest off* switches the messages to *EU VHF* (report, serial number and 6-character locator) or *WW
Digi* (locator as exchange). Auto Seq takes over the received number. #menue("HAM Operator Toolbox", "Contest mode")
treats the band plan segments only as a recommendation. The log exports Cabrillo files.

== FT2

FT2 (from the Decodium project) is a fast variant with shorter slots. It works like FT4.

#bild("ft2", [FT2])

== LQ8

LQ8 (by HB9IPH) has the same 15 second slots as FT8 and is 50 Hz wide, but a contact needs only four transmissions:

#table(columns: 2, [*Message*], [*Meaning*],
  [CQ DL1ABC JO62], [general call (Tx6)],
  [DL1ABC K1ABC FN42 -11], [answer with locator and report (Tx1)],
  [K1ABC DL1ABC R-07], [report back (Tx3)],
  [DL1ABC K1ABC 73], [confirmation (Tx5)])

Double-click a station that calls CQ, then *Enable Tx*; Auto Seq does the rest. If you called CQ, your report is repeated
until the 73 arrives, then the log window opens. If the other station repeats its report after your 73, it did not hear
you: switch on *Enable Tx* once more. There are no contest messages. Reports are limited to -26 to +5 dB.

#bild("lq8", [LQ8 on 20 m])

LQ8 is new. It uses 7.084, 10.146, 14.084, 18.106, 21.084, 24.925 and 28.084 MHz; on 14.084 MHz there is also FT2. Both
stations need a program with LQ8.

= Q65, JT65, JT4 and FST4

These modes reach further than FT8 with longer slots (30 to 120 seconds). They are used for VHF/UHF/microwave
long distance, EME (moonbounce) and scatter. Operation is the same as FT8: double-click, Enable Tx, Auto Seq.

#bild("q65", [Q65-60A on 2 m])

- *Q65*: sub-modes A to E with different tone spacing for different Doppler spreads; 15 to 120 s slots.
- *JT65* (A, B, C) and *JT4* (F, G): the classic EME modes.
- *FST4*: like FT8 but with selectable periods (choose the period next to the band).

#bild("jt65", [JT65B on 2 m])

= MSK144 (meteor scatter)

#bild("msk144", [MSK144 with 30 s periods on 2 m])

MSK144 decodes the short pings of meteor trails. Choose *T/R 15 s* or *T/R 30 s* next to the band; the period
applies on every band. The tab *Meteor-Scatter* shows the active meteor showers and the best time and direction.

= WSPR and FST4W (beacons)

#bild("wspr", [WSPR on 20 m with three received beacons])

WSPR (2-minute periods) and FST4W are beacon modes: stations send their callsign, locator and power, receivers
report them to wsprnet.org. *TX share* decides in how many periods you transmit (20 % is common); otherwise you
receive. The power comes from the equipment profile. Reports to wsprnet.org are switched on in Settings → Services.

= Text modes: PSK31, RTTY, Olivia, Hell and JTTY

#bild("psk31", [PSK31: received text with macros below])

The text modes share one workspace: waterfall at the top, received text in the middle, the QSO fields and macros
at the bottom.

+ Click the signal in the waterfall. The text appears in the large field.
+ Double-click a callsign in the text to take it over into *DX station*.
+ The buttons *F1 CQ* to *F8 Call* send macros; *Macros …* edits them. Type free text in the bottom line and press
  Enter.
+ *CQ loop* repeats F1 with a pause until somebody answers your callsign (or after the maximum number).
+ *Log …* logs the QSO with name, QTH, locator and reports.

Options: *Squelch* prints only when a signal is detected; *AFC* follows the signal; for RTTY *Reverse* swaps mark
and space and *Unshift on Space* returns to letters after a space.

#bild("rtty", [RTTY 45 baud])

#bild("olivia", [Olivia 32/1000 – very robust, but slow])

*Feld-Hell* prints the text as a picture, like a fax line – the eye reads it even through noise.

#bild("hell", [Feld-Hell])

*JTTY* (from WSJT-X 3.2, release candidate) is a keyboard mode with the error correction of FT8, without a time
raster.

#bild("jtty", [JTTY])

= CW

#bild("cw", [CW: beacon with level history and CW decoder])

The CW workspace has a *beacon* for antenna alignment and a *CW decoder*:

- *Transmit CW beacon*: identification text, speed (WpM), carrier time and repetitions. *Level at the RX
  frequency* shows the strength and a history of the last minutes – turn the antenna to the maximum.
- *CW decoder*: decodes the signal at the RX frequency. *Find tone automatically* searches the strongest tone.

= SSTV and KG-STV (pictures)

#bild("sstv", [SSTV: a received picture in Martin M1])

*SSTV* receives pictures in Robot 36/72, Martin M1/M2, Scottie S1/S2/DX and PD 50 to 290 and detects the mode
from the VIS code. To transmit, click *Choose image …*, choose the mode and click *Transmit*; callsign and text
are written into the picture.

#bild("kgstv", [KG-STV])

*KG-STV* transmits digital still pictures with error correction (MSK or 4-FSK). It survives weak signals better
than SSTV but needs longer.

= Packet radio and APRS

#bild("packet", [APRS on 2 m with received positions on the map])

Choose a band with mode PACKET (2 m APRS 144.800 MHz, 1200 Bd FM; 300 Bd on HF; 9600 Bd on 70 cm; LoRa APRS
experimental on 70 cm).

- The list shows all received frames, the map the positions.
- *Send position* sends your position (center of your locator) with comment. *Position beacon every … min*
  repeats it – not more often than every 10 to 30 minutes for fixed stations.
- *Message to*: APRS messages with acknowledgement (*APRS acknowledgements*).
- *Connection (terminal)*: AX.25 connections to mailboxes or other stations, *Accept calls* lets others connect.
- *APRS-IS* (Settings → Services): forwards heard frames to the internet as receive-only iGate.

= JS8

#bild("js8", [JS8: band activity, callsigns and messages])

JS8 works like JS8Call: keyboard chat with FT8 robustness, directed messages, relay and an inbox. *decode all*
receives Normal, Fast, Turbo and Slow at the same time. *HB* sends heartbeats, *AUTO* answers queries (SNR?,
GRID?, INFO?) automatically. Nothing is transmitted unless *Enable TX* is on.

= FreeDATA

#bild("freedata", [FreeDATA: heard stations, chat and files])

FreeDATA is compatible with FreeDATA 0.18: chat with delivery and read receipts, files and pictures, sent with
automatic repeat (ARQ). Choose a station from *Heard stations* or type its callsign, then write the message.
*Beacon every … min* and *answer CQ* are optional. Nothing is transmitted unless *Enable TX* is on.

= ARDOP

ARDOP is a data mode with automatic repeat (ARQ), known from Winlink. Both stations must use the same dial frequency in
USB; the signal lies around 1500 Hz. The frequencies in the band table are only suggestions.

#bild("ardop", [ARDOP: connection, text and heard stations])

+ Start reception, then tick *Enable TX*. Only then the program answers calls and pings.
+ Type the callsign of the DX station and click *Connect*. *Bandwidth* is the largest bandwidth you allow.
+ Type text and press Enter. The line below the buttons shows how many bytes are still waiting.
+ *Disconnect* ends the connection properly, *Abort* at once.

To send text to everyone without a connection, tick *Broadcast to all (FEC)*. Nobody confirms a broadcast; *repeat*
makes it more robust.

*Winlink:* tick *Let other programs on this computer use the modem* and enter the same port (8515) as ARDOP modem in the
Winlink program, for example Pat. In that program switch off its own transmit control (PTT): the program keys the radio.
Set the frequency of the Winlink station here. The interface is reachable from this computer only.

= Digital voice: FreeDV and M17

#bild("freedv", [FreeDV 700D on 20 m])

*FreeDV* (700D, 700E, 1600) is digital voice on HF in USB. Choose the microphone as *Source*; *Transmit (PTT)*
switches between transmit and receive (at most 10 minutes at a time). *Test frames* measure the bit error rate.

#bild("m17", [M17 on 2 m])

*M17* is digital voice via FM on 2 m and 70 cm (Codec2 3200). *Destination* is `@ALL`, a callsign or a reflector
module.

= Listening: USB, LSB, AM and FM

#bild("hoeren", [Listening in USB])

Choose a band with mode USB, LSB, AM or FM. The program demodulates and plays the audio; filter width, volume,
squelch and AGC are below the waterfall. This mode only receives – it never transmits.

= Amateur television: DATV and ATV

#bild("datv", [DATV: settings on the left, received picture on the right])

*DATV* transmits and receives DVB-S, DVB-S2 and DVB-T. Set signal center, symbol rate, code rate and so on on the
left; choose a video file or the test pattern as source. Callsign and locator are inserted into the picture.

#bild("atv", [ATV: AM-ATV and FM-ATV in color with sound])

*ATV* is analog television: AM-ATV (PAL B/G with vestigial sideband) and FM-ATV, in color with sound.

#achtung[
  DATV and ATV occupy several MHz. Transmit only where the band plan allows wide signals and – with HackRF – only
  after the release measurement or in lab mode via cable.
]

= Log and log services

#bild("log", [The log])

#menue("HAM Operator Toolbox", "Log …") (Ctrl+L) shows all QSOs. Type into the search field to filter by callsign,
band, mode, locator or date. The log is an ADIF file per station (`hamtoolbox_log.adi`).

- *Export ADIF …* and *Import ADIF …* exchange the log with other programs.
- *Upload* sends selected or all new QSOs to QRZ.com, Club Log, eQSL or LoTW; the columns show the state.
- *DCL file …* creates the file for the DARC Community Logbook; *Cabrillo …* the contest log.
- *Accounts …* holds the credentials for the log services:

#bild("log-dienste", [Accounts for the log services and local logging programs], breite: 80%)

*Local logging programs*: each new QSO can go via UDP to programs like Log4OM, N1MM, GridTracker or JTAlert
(WSJT-X protocol) or as ADIF to HRD Logbook.

= DX cluster and DXpeditions

#bild("dxcluster", [DX cluster with highlighted spots])

#menue("HAM Operator Toolbox", "DX-Cluster …") (Ctrl+K) connects to a DX cluster (switch it on in Settings →
Services). Spots are colored like Band Activity: Wish List, DXpedition, new DXCC, already worked. A double-click
sets mode, band and frequency – transmitting stays limited to what band plan and licence allow.

#menue("HAM Operator Toolbox", "DXpeditions …") (Ctrl+D) shows the DXpedition calendar from NG3K and DX-World.
DXpeditions are marked violet in Band Activity and announced with a sound as long as they are not in your log.

= Propagation tools

Depending on mode and band, extra tabs appear next to the waterfall. They can be switched off in the menu.

== Map

#bild("karte", [Map with the stations heard in FT8])

== Meteor scatter and Sporadic-E

#bild("meteor", [Meteor-Scatter: showers, hourly rates and antenna direction])

*Meteor-Scatter* shows the active showers, their expected rates and the best direction for your antenna.
*Sporadic-E* (FT8, FT4, Q65 on 10, 6, 4 and 2 m) evaluates decodes with locators: when stations beyond 900 km
appear, an opening is likely; the table shows the maximum usable frequency.

#bild("es", [Sporadic-E on 6 m])

== EME

#bild("eme", [EME: moon position, Doppler, path loss and windows])

The *EME* tab (Q65, JT65, JT4 from 6 m) shows the moon position, Doppler shift, degradation and common windows with
the DX station. *Doppler tracking* corrects RX and TX frequency; with a rotator the antenna can follow the moon.

== Airplane and rain scatter

#bild("flug", [Airplane Scatter: aircraft near the path to the DX station])

*Airplane Scatter* (2 m to 13 cm) shows aircraft close to the path to the DX station, from ADS-B data, and warns
before a good pass. *Rain Scatter* (3 cm, experimental) shows a rain radar map with the common volume.

== Propagation maps

The tab *Propagation* in the FT8 workplace shows a map of the current conditions. In all other modes, such as CW, PSK
or SSTV, open the same maps in a window with #menue("HAM Operator Toolbox", "Propagation maps …"). *Automatic* picks the map for the
band: MUF on HF, aurora on 6 m and 4 m, tropo from 2 m up. Move the mouse over the map to read the value at a locator.
A double-click returns to the original section.

#bild("ausbreitung", [Propagation: MUF map on 20 m])

- *Tropo*: how strongly the lower air layers bend radio waves. From "enhanced" on, VHF and UHF often reach beyond the
  usual range. The second list shows the forecast for up to 24 hours. The weather model only knows coarse layers, so
  thin inversions can be missing. Data only inside the dashed frame around your location.
- *MUF*: the highest band that is open for a hop of 3000 km. The value belongs to the *midpoint* of the hop: for a
  station 3000 km away, look halfway. By day, absorption can still close the lower bands.
- *Aurora*: strength of the aurora with the Kp index. For contacts via aurora turn the antenna towards the aurora,
  usually north, and use CW, SSB or a mode for distorted signals.

The maps need the internet and are loaded only while the tab or window is visible. For the tropo map the program asks
Open-Meteo for the weather around your location, rounded to whole degrees. Weather data by Open-Meteo.com (CC BY 4.0);
aurora and ionosphere data by NOAA SWPC. Switch the tab off with #menue("HAM Operator Toolbox", "Propagation tab").

= Bands and modes

#bild("baender", [Bands and modes: the band table])

#menue("HAM Operator Toolbox", "Bands and modes …") shows the band table: every combination of band and mode with
its dial frequency. *Add …*, *Change …* and *Remove* edit it; each entry is checked against the band plan and your
licence class. Transverters behind a CAT transceiver belong to the device, not to this table (see *Transverters*
in the chapter on devices). For other converters an entry can have an oscillator frequency (*converter
oscillator*) – not with the ESP32-C5, and experimental with the HackRF; QO-100 entries have a transmit offset. *Restore default* returns to the original table.

= Profiles

#bild("profile", [Profiles: configurations, operators, stations and equipment])

#menue("Profiles") opens the same profiles as Settings → Station. A configuration combines operator, station and
equipment. Each station has its own log. Switch the configuration in the menu or with a click on the bottom right
of the main window.

= Lab mode

Lab mode is meant for measurements on the bench, not for operation on the air.

- Switch it on in #menue("HAM Operator Toolbox", "Lab mode (transmit via cable only)") after confirming a warning.
  It always ends when the program is closed.
- While it is on, the window title and the status line show "LAB MODE – transmit via cable only".
- Band plan and licence class are not checked; every transmission still stays inside an amateur radio band.
- HackRF and ESP32-C5 without a release transmit only in lab mode.
- The *test bench* (#menue("HAM Operator Toolbox", "Test bench … (lab mode)")) uses a second SDR to measure LO leakage, image
  and harmonics of the device under test per band, calibrates the I/Q correction of the HackRF and stores the
  measurement report a release needs. It can also measure what the device emits while it receives and in standby.

#achtung[
  In lab mode transmit only via cable with sufficient attenuation into a measuring receiver or dummy load – never
  with an antenna connected.
]

= When something goes wrong

== Log files

#menue("HAM Operator Toolbox", "Open log directory") opens the folder with
- `hamtoolbox.log` – what the program did, with all details of errors,
- `crash.log` – details if the program closed unexpectedly,
- `ALL.TXT` – every decoded message, like in WSJT-X.

Please attach `hamtoolbox.log` and `crash.log` when you report a problem.

== Common problems

#table(columns: (auto, 1fr), stroke: 0.5pt + luma(200), inset: 6pt,
  table.header([*Problem*], [*What to do*]),
  [No decodes], [Check the clock ("Time" at the top right must be green). Check the band and that *Start RX* is
    on. With a CAT transceiver: is the right USB sound card selected?],
  [CAT test fails], [Check model, serial port and baud rate (same as in the transceiver menu). Try *Find port*.
    Install the USB driver of the transceiver. Close other programs that use the same port.],
  [Transceiver does not transmit audio], [In the transceiver menu set the audio source for data mode (DATA-U,
    PKTUSB) to USB. Check *TX audio level* in the CAT settings.],
  [The program closes right after starting], [Probably the virus scanner: start again or allow the program folder.
    Look into `crash.log`.],
  [Windows shows "Windows protected your PC"], [Click *More info*, then *Run anyway*.],
  [macOS says the app cannot be opened], [System Settings → Privacy & Security → *Open Anyway*.],
)

== Reporting a problem

Report problems and ideas on #link("https://github.com/sjunger/ham-operator-toolbox/issues"). Please describe
what you did, what you expected and what happened, and attach the log files and, if possible, a screenshot.

= Licence

HAM Operator Toolbox is free software under the GNU General Public License, version 3 or later. It comes without any
warranty. It contains codecs from WSJT-X (GPL-3.0) for Q65, JT65/JT4, MSK144, JTTY, WSPR, FST4 and FST4W, the JS8
decoder from JS8Call (GPL-3.0), M17 channel coding from libm17 (GPL-2.0-or-later), ARDOP modem ardopcf (MIT), LQ8 from lq_lib (MIT), libcodec2 for FreeDV and M17 and
Hamlib for CAT. The licence texts of all parts are in the folder `licences` next to the program.
