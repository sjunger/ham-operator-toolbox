# Architektur (Stand 0.1.0, Phase 1)

```
UI-Schicht      ui/hauptfenster  Kopfleiste (Empfänger, Band, Dial, UTC/Periode, NTP)
                                 Reiter: Band Activity · Karte · Wasserfall (breit / schmal 0–3 kHz)
                                 rechts: RX Frequency, Tx1–Tx6, Enable/Halt Tx, even/odd, Auto Seq, Hold Tx Freq
Modus-Schicht   modi/            Phase 1: Standardnachrichten; ab Phase 2 Decoder/Encoder als Plugins
Ablauf          empfang.py       Gerät → Spektrum (breit) + Kanal (Dial → 12 kS/s)
DSP-Schicht     dsp/spektrum     FFT, Mittelung, Wasserfallzeilen (thread-sicher)
                dsp/kanal        Mischer + stetiger Polyphasen-Umtaster (blockunabhängig)
Geräte-Schicht  geraete/basis    RxQuelle · TxSenke · IqBlock (Sample-Index, Zeitbezug) · Fähigkeiten
                geraete/hackrf   libhackrf (ctypes), mehrere Geräte per Seriennummer, Streams RX/TX
                geraete/esp32c5  eigenes Protokoll zur osmosdr_serial-Firmware, Empfang/Senden
                geraete/datei    Datei-Quelle (SigMF, npy, cs8, I/Q-WAV) und Datei-Senke (SigMF)
                geraete/sicherheit  Sendefreigabe (13 cm, 6 cm; Spiegel eingeschlossen)
Dienste         dienste/         konfiguration (TOML), baender (Tabelle mit „experimentell“), zeit (SNTP,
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
