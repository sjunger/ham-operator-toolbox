# Architektur (Stand 0.5.0)

```
UI-Schicht      ui/hauptfenster  Kopfleiste (Empfänger, Band, Dial, UTC/Periode, NTP)
                                 Reiter: Band Activity · Karte · Wasserfall (breit / schmal 0–3 kHz)
                                 rechts: RX Frequency, Tx1–Tx6, Enable/Halt Tx, even/odd, Auto Seq, Hold Tx Freq
Modus-Schicht   modi/ftx         libftx (C++, native/) über ctypes: Dekodieren, Kodieren, GFSK
                modi/ablauf      SlotSammler (zeitrichtige Slots) · Dekodierer (Hintergrund, Driftsuche)
                modi/nachrichten Tx1–Tx6
                modi/sender      Wellenform (GFSK, Testgenerator) · Aussendung (zeitgenau) · Zeitplan
                modi/qso         Auto Seq, Watchdog, Abschluss → Log
                modi/q65         Q65: Kodierung, 65-FSK, Synchronsuche, QRA-Decoder (native/q65)
                modi/jtty        JTTY über libjttyc (Fortran aus WSJT-X 3.2.0-rc1), Dauerempfang ohne Slots
                modi/betriebsarten  Periode, Dauer, Startversatz, Tonabstand, Driftraster je Modus
Ablauf          empfang.py       Gerät → Spektrum (breit) + Kanal (Dial → 12 kS/s)
DSP-Schicht     dsp/spektrum     FFT, Mittelung, Wasserfallzeilen (thread-sicher)
                dsp/kanal        Mischer + stetiger Polyphasen-Umtaster (blockunabhängig)
Geräte-Schicht  geraete/basis    RxQuelle · TxSenke · IqBlock (Sample-Index, Zeitbezug) · Fähigkeiten
                geraete/hackrf   libhackrf (ctypes), mehrere Geräte per Seriennummer, Streams RX/TX
                geraete/esp32c5  eigenes Protokoll zur osmosdr_serial-Firmware, Empfang/Senden
                geraete/datei    Datei-Quelle (SigMF, npy, cs8, I/Q-WAV) und Datei-Senke (SigMF)
                geraete/sicherheit  Sendefreigabe (13 cm, 6 cm; Spiegel eingeschlossen)
Dienste         dienste/         alltxt, adif, pskreporter (optional, aus), konfiguration (TOML), baender (Tabelle mit „experimentell“), zeit (SNTP,
                                 Zeitraster), standort/staedte (Locator, Koordinaten, Stadt), pfade
```

## Regeln

- **Threads:** Geräte liefern Blöcke in ihrem eigenen Thread; Spektrum und Kanal sind thread-sicher.
  Die Oberfläche holt im 100-ms-Takt ab. Kein Gerätezugriff im GUI-Thread außer Start/Stopp/Abstimmen.
- **Zeit:** UTC der Samples aus Sample-Index + Zeitbezug (frühester möglicher Bezug), nicht aus der Host-Uhr je Block.
- **Abstimmung:** Mitte = Dial − Abstand (HackRF 300 kHz bei 2 MS/s, C5 25 kHz bei 250 kS/s), damit Dial und
  FT8-Fenster neben Gleichanteil und bekannten Störlinien liegen. Störlinien (n × 40/48 MHz) werden markiert.
- **Kalibrierung:** je Gerät `ppm` in den Einstellungen (+ = Gerät zu hoch); die Geräteklasse stimmt korrigiert ab.
- **Senden:** nur über `sicherheit.pruefe`; HackRF ohne Vorverstärker und Antennenspeisung; Sender-Stream läuft
  durchgehend (Phase 3), damit Aussendungen zeitgenau beginnen.
- **Rollen:** jedes Gerät hat eine Rolle (Empfang, Senden, beides) – zwei HackRF One sind vorgesehen.

## Dekodierung (Phase 2)

Kanal (Dial + Korrektur → 0 Hz, 12 kS/s, mit UTC je Stück) → SlotSammler → bei 13,9 s (FT8) bzw. 6,3 s (FT4)
Dekodierer-Thread: je Driftannahme entzerren (exp(−jπ·r·(t−t_m)²)), nur oberes Seitenband (FFT-Maske),
reelles Audio → libftx; Ergebnisse je Nachricht zusammengeführt (bestes S/N), Schätzung nachgeführt.
Ergebnis per Qt-Signal in den GUI-Thread → Band Activity, RX Frequency, Karte, ALL.TXT, PSK Reporter.

## Senden (Phase 3)

Takt 200 ms → nächster passender Slot (even/odd) → `Aussendung`: Sendefreigabe, Stream 1 s vor dem Slot
öffnen, Nullen bis Slot + 0,5 s (gezählte Samples minus Geräteverzug `tx_verzug_ms`), Wellenform, Nullen,
Stream schließen → GUI: ALL.TXT, `QsoAblauf.nach_aussendung()`, ggf. Log-Dialog. Ein zweites Gerät als
Empfänger hört die Aussendung mit (Kontrolle). Empfänger und Sender dürfen nicht dasselbe Gerät sein
(Halbduplex an einem Gerät folgt später).
