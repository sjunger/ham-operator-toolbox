HAM Operator Toolbox {VERSION}
==============================

Software for digital amateur radio modes from 160 m to 3 cm: FT8, FT4, LQ8, Q65, JT65, MSK144, FST4, WSPR, JS8,
PSK, RTTY, Olivia, Hell, CW, SSTV, packet radio and APRS, FreeDV, M17, FreeDATA, ARDOP, DATV and ATV, plus listening
in USB, LSB, AM and FM. Devices: transceivers with CAT (for example Xiegu X6200), FM handhelds on DigiRig or AIOC; experimental: HackRF One and
ESP32-C5.

This program is free software (GNU GPL, version 3 or later, see LICENCE.txt). It comes WITHOUT ANY WARRANTY.
You need a valid amateur radio licence to transmit. You alone are responsible for what you transmit.


What is in this folder
----------------------

  README.txt                 this short introduction
  Manual.pdf                 the user manual with a picture of every workspace
  Change.txt                 what is new in each version
  LICENCE.txt                the licence of this program and of the parts it contains
{DATEIEN}

{INSTALLIEREN}


Starting the program
--------------------
{START}

The first start
---------------

1. Open Settings (menu HAM Operator Toolbox -> Settings ...). On the tab "Station" enter your callsign and
   locator.
2. On the tab "Devices" click "Search devices". Connected HackRF, ESP32-C5 and CAT transceivers are added.
   A CAT transceiver can also be added by hand ("Add CAT transceiver ...").
3. Close Settings, choose the mode and the band at the top of the window and click "Start RX".

More help: Manual.pdf in this folder explains every mode, the log and the log services step by step.

Before you transmit:
- HackRF and ESP32-C5 only transmit on the air after a measurement has shown that their unwanted emissions are
  within the limits (Settings, tab "Devices", column "Release"). Until then they transmit in lab mode only: via cable with
  enough attenuation into a measuring receiver or dummy load, never with an antenna.
- On HF and 4 m the HackRF needs an external band filter.
- Transceivers with CAT transmit with their own filters and need no release.


Your settings and your log
--------------------------

The program tells you when there is a new version. Click the green button at the bottom right (or menu
HAM Operator Toolbox -> Check for updates ...) to download and install it. Own files in this folder are kept,
except inside "_internal" and "licences".

The program keeps your settings and your log (ADIF) in its own folder, not in this one. You can therefore also
replace this folder with a newer version yourself at any time without losing anything:
{ORDNER}

If something does not work
--------------------------

Start the program with the option --check (see above for how to open a command window). It lists every
component it needs and whether it was found. Please include this list and the file hamtoolbox.log from the log
folder when you report a problem.

Project page: https://github.com/sjunger/ham-operator-toolbox
73 de DO6SJR
