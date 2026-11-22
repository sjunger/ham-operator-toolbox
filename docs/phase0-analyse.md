# HAM Operator Toolbox – Analyse vor Phase 0

Stand: 22.11.2026 · Grundlage: lokale Nachbarprojekte, esp-sdr (ESPARGOS, Stand 14.11.2026),
esp-web-sdr, esp-sdr-zephyr **v0.2.0** (17.11.2026), esp32-sdr-trx (main und `research/iq-tx`, Stand 04.10.2026).
Noch ohne eigene Messung: Alles mit „laut …“ stammt aus der Doku des jeweiligen Projekts und wird in Phase 0 geprüft.

---

## 1. Nachbarprojekte: was übernommen wird

| Projekt | Technik | Übernahme in HAM Operator Toolbox |
|---|---|---|
| **SatSDR** | Python 3.12, PySide6, pyqtgraph, NumPy/SciPy, hatchling, PyInstaller | **Grundgerüst der App.** Hauptfenster-Muster, `IQSource`-Abstraktion mit Zeitstempel je Block, Datei-Quelle (SigMF/IQ-WAV), Weltkarte (`map_widget.py`, `coastlines.json` Natural Earth), Städteliste (`cities.csv`), Standortwahl Locator/Koordinaten/Stadt, Zeitprüfung (`core/timecheck.py`), Hamlib-`rigctld`-Anbindung inkl. FTX-1 (Modell 1051, als eigener Prozess), Decoder-Plugin-API (Entry Points, API-Version, Eingang Audio oder I/Q, Ereignisse), SSTV-Encoder/-Decoder, macOS-App-Bau, `THIRD_PARTY.md`. |
| **KV4P Desk** | PySide6, sounddevice, pyserial | Audio-Ein/Ausgabe über sounddevice, Threading-Regel „Seriell und Audio nie im GUI-Thread“, PTT-Sicherheitsregel („kein Codepfad darf PTT gesetzt lassen“), Logbuch, SSTV über pysstv als Gegenprobe. |
| **FTx-Decoder** (Python) | NumPy/SciPy, GPLv3 | **Referenz-Decoder/-Encoder** FT8/FT4/FT2 inkl. OSD, A-priori, Subtraktion; SoapySDR per ctypes ohne Python-Bindings (`soapy.py`) für den HackRF; PSK-Reporter-Client (standardmäßig aus); Benchmark-Werkzeuge (Schwelle −20 dB bei 56 % für FT8). |
| **Minimal-FTx** (nur als Sicherung `_Pi4_Handheld/Sicherungen/Minimal-FTx_2026-10-05_1729.tar.gz`) | C++17, Qt 6, libftx, GPLv3 | **`libftx` als schneller Decoder** (Port des Python-Decoders, ~0,7 s je FT8-Zyklus auf dem Pi 4 mit 4 Kernen, findet mehr als der exakte Weg). Außerdem als Vorlage: WSJT-X-artige Reiter (Activity, RX Freq, Wasserfall, Bedienung), `QsoMessages` (Tx1–Tx6), Auto-Sequenz, `AdifLog`, `AllTxtLog`, Kenwood-CAT für den QMX, `TimeSync`. |
| **2g4-Monitor** | Python, asyncio, aiohttp, Web-UI | ESP32-C5 mit ESPARGOS-Firmware bereits im Einsatz: serielles Protokoll (`SYNC`, `INFO`, `SPEC`, CRC32), Portsuche nach USB-VID, Befehls-Positivliste, Bandplan-Raster 13 cm/6 cm nach DARC. **Messwerte, die schon vorliegen:** Spiegelunterdrückung des C5 27–29 dB, Faltung bei zu breitem Analogfilter, Empfang laut Hersteller getestet 2200–2650 und 5180–5800 MHz. Übernahme: Bandplan-Daten, Positivlisten-Prinzip, optional als zusätzliches Gerät „C5 (ESPARGOS) – nur Breitbandspektrum“. |

**Folgerung Lizenz:** FTx-Decoder und libftx stehen unter GPLv3 (sie folgen WSJT-X). Sobald HAM Operator Toolbox sie nutzt, ist das Gesamtwerk ohnehin GPL. Der Vorteil von 0BSD (esp32-sdr-trx) entfällt damit, und esp-sdr-zephyr (GPL-3.0) kann ohne Nachteil Firmware-Basis werden. **Vorschlag: GPL-3.0-or-later für das ganze Projekt.**

---

## 2. Stack, Verzeichnisstruktur, Plugin-Schnittstelle

### Stack (Begründung kurz)

| Schicht | Wahl | Warum |
|---|---|---|
| App | **Python 3.12, PySide6, pyqtgraph, NumPy/SciPy** | gleicher Stack wie SatSDR und KV4P Desk; ein natives Fenster (Vorgabe), läuft auf macOS, Windows und Pi; Karte, Wasserfall, Plugin-System und CAT existieren schon. |
| FT8/FT4-Decoder | **libftx (C++) als Python-Erweiterung** (nanobind/pybind11), Python-FTx-Decoder als Referenz in den Tests | Python-Decoder braucht 2,3–5 s je Slot, für FT4 (7,5 s) und spätere Mehrfachdekodierung zu knapp; libftx ist zeilengleich prüfbar (`--exact`). ft8_lib wäre MIT, aber schwächer (kein OSD/AP) – kein Grund zu wechseln. |
| HackRF | SoapySDR per ctypes (aus FTx-Decoder), für Messskripte zusätzlich `hackrf_transfer` | keine Python-Bindings, Versionsunabhängigkeit. |
| CAT | Hamlib `rigctld` (aus SatSDR); direkter Fallback Kenwood (QMX, aus Minimal-FTx), CI-V (X6200), Yaesu-ASCII (FTX-1) | Hamlib-Unterstützung des FTX-1 ist „Beta“. |
| Audio | sounddevice (PortAudio) | KV4P Desk, plattformneutral. |
| Konfiguration | TOML (`bands.toml`, `settings.toml` im Benutzerverzeichnis) | wie 2g4-Monitor/SatSDR. |
| ESP32-C5-Firmware | **Zephyr, eigene App auf `lib/esp_sdr` von esp-sdr-zephyr** (west-Modul als Abhängigkeit, kein Fork) | einzige Codebasis mit lückenlosem C5-RX **und** C5-TX (siehe Abschnitt 4). |
| ESP32-S3 | esp32-sdr-trx unverändert (rtl_tcp für RX, `transmit.h`-Protokoll für TX) | funktioniert, Referenz. |

### Verzeichnisstruktur

```
HAM Operator Toolbox/
├── pyproject.toml · README.md · CHANGELOG.md · LICENSE · THIRD_PARTY.md · CLAUDE.md
├── src/hamtoolbox/
│   ├── __init__.py            Versionsnummer (eine Quelle)
│   ├── app.py, __main__.py
│   ├── ui/                    main_window, kopfleiste (Gerät/Band/Modus/Frequenz/UTC/Periode/Zeitsync),
│   │                          reiter/{band_activity, karte, wasserfall}, rx_frequenz, sendesteuerung (Tx1–Tx6,
│   │                          Enable/Halt, even/odd, Auto Seq, Hold Tx Freq), einstellungen
│   ├── modi/                  basis.py (Plugin-API), registry.py, ftx/ (FT8+FT4), q65/, jt65/, sstv/, …
│   ├── dsp/                   kanal.py (Mischer/NCO, Dezimierung → 12 kS/s), resample.py, spektrum.py,
│   │                          drift.py (Offset-/Driftnachführung), wellenform.py (Tonfolge → Audio/I/Q/Polar)
│   ├── geraete/               basis.py (RxSource, TxSink, RigControl, AudioDevice, Fähigkeiten), registry.py,
│   │                          esp32c5/, esp32s3/, hackrf/, rig/ (rigctld, kenwood, civ, yaesu), audio/, datei/
│   ├── dienste/               config, baender, zeit (NTP-Prüfung, Slot-Takt), adif, ereignisbus, locator, pfade
│   └── data/                  baender.toml, coastlines.json, cities.csv, bandplan_13cm_6cm.toml
├── native/libftx/             aus Minimal-FTx übernommen, + Python-Anbindung
├── firmware/esp32c5/          Zephyr-App (west.yml zieht esp-sdr-zephyr in fester Version), protokoll.md
├── werkzeuge/messung/         Phase-0-Skripte (Aufnahme, Ton-/Spur-Analyse, Driftlog, Bericht)
├── tests/                     Encoder/Decoder gegen Referenz-WAVs, Loopback Datei→Datei, Geräte-Mocks
└── docs/                      architektur.md, messbericht-phase0.md, firmware-konzept.md
```

### Plugin-Schnittstelle (Entwurf)

Kern der Idee: Ein Modus beschreibt seine Aussendung **geräteunabhängig**. Die DSP-Schicht setzt sie in das um,
was das Gerät annimmt (Audio für CAT-Geräte, I/Q für HackRF/C5, Frequenzverlauf für die S3-Polarmodulation,
oder nur die Symbolfolge, wenn die C5-Firmware den Ton selbst erzeugt).

```python
@dataclass(frozen=True)
class SlotTakt:            # None bei Modi ohne Zeitraster (SSTV, RTTY)
    periode_s: float       # FT8 15, FT4 7.5, Q65 15/30/60/120/300
    start_versatz_s: float # FT8/FT4 0.5
    dauer_s: float         # FT8 12.64, FT4 5.04

@dataclass(frozen=True)
class EmpfangsBedarf:
    art: Literal["audio", "iq"]
    rate_hz: float         # FT8/FT4: 12000 (Audio, USB-Demodulation 0–3 kHz)
    bandbreite_hz: float

# Sendesignal – eine von drei Formen, vom Modus geliefert
@dataclass
class Tonfolge:            # FSK-Modi: FT8/FT4/Q65/JT65/JT4/RTTY
    symbole: np.ndarray    # Tonnummern
    baud: float; tonabstand_hz: float; bt: float | None  # GFSK-Glättung, None = harte FSK
@dataclass
class AudioSignal: samples: np.ndarray; rate_hz: float    # SSTV, PSK31 …
@dataclass
class IqSignal:    samples: np.ndarray; rate_hz: float    # DATV, breite Modi

class Betriebsart(ABC):
    api_version = 1
    name: str                                   # "FT8"
    takt: SlotTakt | None
    empfang: EmpfangsBedarf
    def decoder(self, ctx) -> Decoder: ...      # process(block, t_utc) → Ereignisse "dekodiert"
    def encoder(self, ctx) -> Encoder: ...      # nachricht → Tonfolge | AudioSignal | IqSignal
    def nachrichten(self, ctx) -> list[str]: ...# Tx1–Tx6 aus Rufzeichen/Locator/Rapport
    def ablauf(self, ctx) -> QsoAblauf | None   # Auto-Sequenz (Zustandsautomat)
    def panels(self, ctx) -> list[PanelSpec]    # optionale eigene UI-Teile

class TxSink(ABC):
    formen: set[type]                           # z. B. {Tonfolge, IqSignal} beim C5
    def senden(self, signal, start_utc: float, frequenz_hz: float) -> TxAuftrag: ...
    def abbrechen(self) -> None                 # Halt Tx, muss immer wirken
```

Plugins melden sich über die Entry-Point-Gruppe `hamtoolbox.modi` an (wie `satsdr.decoders`). Empfangsseitig
liefert jede `RxSource` Blöcke mit **Sample-Index und UTC-Zeit der ersten Probe**; Lücken sind am Index
sichtbar, der Slot-Puffer füllt sie mit Nullen und meldet das.

---

## 3. Messplan Phase 0

### Aufbau

```
 HackRF One ──SMA── [Dämpfung 40…60 dB, für ≥6 GHz] ──SMA/u.FL── ESP32-C5
     │ USB                                                    │ USB (Serial/JTAG)
     └──────────────────── MacBook ───────────────────────────┘
```

- Nur über Kabel, nichts abstrahlen. Board-Antenne ab bzw. Antennenweg umgeschaltet (C5-Zero: HF-Schalter laut Board-Datei).
- Vor jeder TX-Messung: niedrigste DAC-Amplitude, Dämpfung ≥ 40 dB. HackRF-Eingang verträgt höchstens −5 dBm.
- **Oberwellen-Kontrolle des Messgeräts:** Jede gefundene Nebenlinie bei zwei Dämpfungswerten messen (+10 dB).
  Echte Aussendung fällt 1:1, im HackRF selbst entstandene Produkte fallen 2:1 bzw. 3:1.
- **Referenz zuerst kalibrieren:** Der HackRF hat ohne externe 10-MHz-Referenz einige ppm Ablage
  (bei 5760 MHz leicht ±50 kHz und mehr). Kalibrierung gegen einen **LTE-Träger** (Band 7, 2620–2690 MHz, ±0,05 ppm);
  esp-sdr-zephyr kann dieselbe LTE-Kalibrierung auch direkt auf dem C5 (`esp_sdr_lte_calibrate`), das ist eine Gegenprobe.
- Firmware für Phase 0: vorhandene Apps von esp-sdr-zephyr v0.2.0 (`osmosdr_serial` mit `tools/esdr_serial.py rx/tx`,
  `micropython` für Tonversuche). Eigene Firmware entsteht erst in Phase 1.
- Alle Messungen als Skript unter `werkzeuge/messung/`, Rohdaten als SigMF mit Metadaten (Board, Temperatur, Einstellungen).

### Messgrößen

**System**

| Nr. | Messung | Verfahren | Ziel / Kriterium |
|---|---|---|---|
| S1 | USB-Durchsatz am MacBook | `esdr_serial.py rx --rate 250000` 60 s und 10 min, direkt und über Hub; Index-Sprünge zählen | 250 kS/s 8 bit ohne Lücke (laut Doku unter Linux erreicht, macOS ungetestet) |
| S2 | Host-TX-Rate | `esdr_serial.py tx --rate 125000/250000`, Unterläufe | 125 kS/s zuverlässig (laut Doku), 250 kS/s widersprüchlich |
| S3 | Takt C5 ↔ Host | Sample-Index gegen Host-Uhr über 30 min, lineare Regression | Abweichung in ppm; daraus Zeitstempel je Block |
| S4 | Systemzeit | NTP-Abweichung (`sntp`/`chronyc`) | < 50 ms für FT8/FT4 |

**Empfang C5** (HackRF sendet CW bzw. FT8)

| Nr. | Messung | Verfahren | Ziel |
|---|---|---|---|
| R1 | Abstimmbarkeit | LO 2320,000 / 2320,065 / 2400 / 2450 / 5650 / 5760,065 / 5850 MHz; HackRF-Ton ±50 kHz; Empfang ja/nein, Pegel | 2320 und 5760 MHz empfangen (C5 hat kein Lock-Flag, nur Messung zeigt es) |
| R2 | Lückenlosigkeit | Diagnosebus-Ring → 250 kS/s, 10 min, Indexsprünge, Phasenkontinuität eines CW-Tons | 0 Lücken |
| R3 | Frequenzablage | CW vom kalibrierten HackRF, Ablage in Hz und ppm, bei 2320 und 5760 MHz | Kalibrierwert je Board |
| R4 | Drift | 30 min Kaltstart, Ablage alle 10 s, Chiptemperatur mitloggen | Hz/min, Temperaturmodell |
| R5 | Pegel/Dynamik | 4+4-bit-Fenster (`lsb`) × Gain-Index (40…60) gegen Eingangspegel; Übersteuerung, Rauschboden | Arbeitspunkt; Gain ≥ 48 übersteuert laut Doku |
| R6 | Spurs | Leerlauf-Spektrum ±125 kHz um 2320,065/5760,065; Quarzoberwellen n·48 MHz (**5760,000 = 120 × 48 MHz**, 2304/2352 MHz) | Spur-Tabelle für die Anzeige |
| R7 | Spiegel/DC | Ton bei +f und −f, DC-Spitze | Spiegelabstand (bekannt 27–29 dB), Lage des FT8-Fensters neben DC |
| R8 | FT8-Dekodierschwelle | FT8-Testsignal (eigener Encoder) über HackRF, Rauschen digital addiert (−10 … −24 dB S/N), 25 Slots je Stufe | Kurve wie im FTx-Benchmark, Abstand zu Audio-Referenz |
| R9 | Drifttoleranz | FT8 mit künstlicher Drift 0…±5 Hz/Slot vom HackRF | Grenze des Decoders |

**Senden C5** (HackRF empfängt mit 2–10 MS/s, Mitte = Sendefrequenz + 200 kHz, damit dessen DC außen liegt)

| Nr. | Messung | Verfahren | Ziel |
|---|---|---|---|
| T1 | Träger 2320/5760 MHz | Paced-TX mit konstantem I/Q (DC), dann Ton +50 kHz | erreicht? Ablage? (paced laut Doku 2400–5900 MHz – **2320 ist ungeprüft**) |
| T2 | Spiegel und LO-Durchgriff | Ton bei +f; Linien bei −f und 0 | dBc; Doku: Spiegel −32 dBc bei Amplitude 50×15 |
| T3 | Oberwellen | 2320: H2 4640 MHz messbar, H3 6960 MHz **jenseits des HackRF**; 5760: H2 11,5 GHz **nicht messbar** | Für 6 cm braucht es ein anderes Messmittel oder ein Filter mit Datenblattwerten |
| T4 | Kompression | Amplitude stufenweise, Ausgang und H3 | Doku: H3 −16 dBc bei 400×15, −46 dBc bei 50×15 → Arbeitspunkt |
| T5 | Ton-Auflösung und Phasenkontinuität | FT8-Tonleiter (8 Töne, 6,25 Hz) und FT4 (20,833 Hz) per NCO; Phase über Symbolgrenzen | Tonabstand auf ±0,1 Hz, keine Phasensprünge |
| T6 | Spektrum einer FT8-Aussendung | 12,64 s GFSK, belegte Bandbreite, Nebenaussendungen ±100 kHz | ≈ 50 Hz belegt, Sockel dokumentiert |
| T7 | Dekodierbarkeit | Aufnahme durch libftx/FTx-Decoder; DT und Frequenz | Dekodierung mit DT ≈ 0 |
| T8 | Stabilität/thermische Drift | 20 min T/R-Wechsel 15 s, Ablage je Aussendung, Chiptemperatur | Hz innerhalb 12,6 s (bei 5760 MHz mal 2,5 gegenüber 13 cm!), Modell nach `--thermal` |
| T9 | Leistung | relativ in dB über HackRF, absolut nur mit Leistungsmesser (falls vorhanden) | Stufen, Linearität |
| T10 | Umschaltung RX↔TX | Zeit zwischen letztem RX-Sample und erstem TX-Sample und zurück; Startzeitpunkt gegen UTC | < 100 ms, Start ±20 ms (laut Doku S3 ca. 150 µs Umschaltung) |
| T11 | Fallback-Ton | ROM-Testton (`rom_start_tx_tone_step` / Vendor-CW) mit kHz-Offset | Auflösung nur 1 kHz → für FT8 nicht direkt brauchbar; nur Notlösung |

**ESP32-S3 (Referenz, esp32-sdr-trx)**: R1–R4, R6 (Spurs 2400/2440 MHz und **2320,000 = 58 × 40 MHz**), T1, T3, T6–T8 mit Polarmodulation (FT8 als Frequenzverlauf), damit beide Wege verglichen werden. esp32-sdr-trx ist unter macOS ungetestet und braucht ein Board mit zwei USB-Anschlüssen.

**HackRF als Gegenstation**: TX-Pegel an Dämpfung, eigene Ablage nach LTE-Kalibrierung, FT8-Testgenerator (Datei → `hackrf_transfer`, Startzeit nur auf ca. ±50 ms genau; für DT-Messungen ein Zeitmarker im Signal).

Ergebnis: `docs/messbericht-phase0.md` mit Tabellen, Diagrammen und dem Firmware-Konzept.

---

## 4. esp32-sdr-trx, eSpDR, esp-sdr, esp-sdr-zephyr: Übertragbarkeit auf den C5

| | esp32-sdr-trx / eSpDR | esp-sdr (ESPARGOS) | **esp-sdr-zephyr v0.2.0** |
|---|---|---|---|
| Lizenz | 0BSD | GPL-3.0 | GPL-3.0 |
| Aufbau | Bare-Metal, ins RAM geladen; `startup.S`, `vectors.S`, **`transmit.S` in Xtensa-Assembler**; zwei Kerne im Wechsel; Dezimator mit **S3-SIMD** (`ee.vmulas`) | ESP-IDF, ein Code für viele Chips | Zephyr-Modul, Bibliothek `lib/esp_sdr`, viele Apps, SoapySDR-Modul |
| C5-RX | nein | **nur Bursts** (bis 16 380 Samples); der C61-Weg für lückenlosen Empfang (CTRL-Bit 17) liefert auf dem C5 laut Code-Kommentar nur kurze, unvollständige Schnappschüsse | **lückenlos**: Diagnosebus → GPIO-Matrix → PARLIO → GDMA-Ring, 40 MS/s mit 4+4 bit, CPU dezimiert, **250 kS/s über USB 60 s ohne Indexsprung** gemessen |
| C5-TX | nein | nein | **Replay** (DAC-Engine, 80/40 MS/s, Schleife ohne Naht) und **Paced** (CPU-getaktet, 125 kS/s × 4 = 500 kS/s DAC, laut Doku **2400–5900 MHz**); Halbduplex |
| Frequenz | S3-PLL: 30 MHz × (32 + W/65536), Schritt 458 Hz, Register bekannt | ganze MHz | ganze MHz + kHz-Offset; Restfehler einige 100 Hz → Feinabstimmung digital |
| Schwächen am C5 | – | – | Kein Lock-Flag, Bandgrenzen nicht vermessen; nur **ein** Board (Waveshare C5-Zero, 48-MHz-Quarz, kein PSRAM) getestet; Diagnosebus belegt GPIO 0, 1, 3, 4, 5, 7, 10, 23; 4-bit-Fenster begrenzt die Dynamik; Leistungsstufen des Vendor-Tons wirkungslos; „Firmware kann die Analogwerte dauerhaft verändern“ |

**Was vom S3-Code auf den C5 übertragbar ist:** nicht der Code (anderer Kern – RISC-V statt Xtensa, ein Kern statt zwei,
kein SIMD, andere Register des Funkteils, kein 5/6-Teiler, eine Capture-Bank statt vier). Übertragbar sind die
**Verfahren**: Dezimator-Entwurf mit CIC-Ausgleich (`design_taps.py`), Paketformat mit Sample-Index, Fehlerrückkopplung,
das **Thermikmodell** (`thermal.py`), Host-Werkzeuge, rtl_tcp-Brücke, Messskripte.

**Polarmodulation auf dem C5:** würde verlangen, das gebrochene PLL-Wort des C5 zu finden (der C5 hat ein anderes
Analog-Layout, die S3-Formel gilt nicht). Aufwand: Reverse Engineering, Wochen, ungewisser Ausgang. Dagegen liefert
**Paced-I/Q mit einem NCO auf dem Chip** exakt phasenkontinuierliches GFSK mit mHz-Auflösung, ohne den 458-Hz-Quantisierungssockel
des S3 (−69 dBc/Hz bei 1–2 kHz). Der Preis sind Spiegel und LO-Durchgriff (−30 dBc-Bereich), die man messen und
mit einer I/Q-Vorverzerrung auf dem Host verringern kann. **Vorschlag: Am C5 ist der I/Q-Weg der Hauptweg auch für FT8;
die Polarmodulation bleibt dem S3 vorbehalten.** Das weicht von der Vorgabe ab und ist eine der offenen Fragen.

**Codebasis:** C5-Firmware = eigene Zephyr-App auf `lib/esp_sdr` (fest versioniert per west). Inhalt:
lückenloser RX (Ring → 250 kS/s, wahlweise 62,5 kS/s), TX-Befehl „Tonfolge“ (Symbole, Baud, Tonabstand, BT, Offset,
**Startzeit als Sample-Index**) mit NCO + GFSK im Chip, allgemeiner I/Q-Eingang 125 kS/s für andere Modi,
Frequenzsperre 2320–2450 / 5650–5850 MHz in der Firmware, Watchdog (TX aus nach 500 ms ohne Daten),
Temperatur. **Aufwand: mittel** (geschätzt 2–4 Wochen für Phase 1) statt hoch für einen Port des S3-Codes.

**Größte Risiken:** (1) 2320 MHz-TX am C5 nicht belegt; (2) Dynamik der 4+4-bit-Abtastung;
(3) thermische Drift bei 5760 MHz während der Aussendung – beim S3 auf 13 cm schon 20–200 Hz/s in den ersten Sekunden,
bei 6 cm 2,5-fach. FT8 verträgt nur wenige Hz je Aussendung; Q65 deutlich mehr.

---

## 4a. Das C5-Board: Waveshare ESP32-C5-WIFI6-KIT-N32R8-U(M)

Quellen: Waveshare-Schaltplan `ESP32-C5-WIFI6-KIT-NXRX-Schematic.pdf`, Espressif-Datenblatt ESP32-C5-WROOM-1/1U v1.3.

| Punkt | Befund |
|---|---|
| Modul | ESP32-C5-WROOM-1U-N32R8: 32 MB Flash, 8 MB PSRAM (beide Quad-SPI, im Modul), **48-MHz-Quarz** |
| Antenne | Anschluss am Modul für externe Antenne (1U) → für den Kabelaufbau ein Adapterkabel auf SMA nötig |
| USB | zwei USB-C: **nativ** (USB-Serial-JTAG, GPIO13/14) und **UART** über CH343P mit Auto-Download (DTR/RTS) |
| Bordperipherie | WS2812-LED an GPIO27 (Strapping, 10 k Pull-up), BOOT an GPIO28, RESET an CHIP_PU, Akku-Messung an GPIO6 (Teiler 200 k/100 k), 32,768-kHz-Quarz **nicht bestückt** (GPIO0/1 frei) |
| Pads für den Diagnosebus-Ring (GPIO 0, 1, 3, 4, 5, 7, 10, 23) | **alle frei**, nur auf die Stiftleisten geführt; GPIO7 ist Strapping-Pin (nur beim Reset relevant). An diesen Stiften darf nichts angeschlossen sein. |
| Zephyr | Das im esp-sdr-zephyr-Manifest festgelegte Zephyr enthält `esp32c5_devkitc`; das Waveshare-Board ist dazu pinkompatibel. Bisher getestet ist esp-sdr-zephyr nur auf dem C5-Zero (4 MB Flash, ohne PSRAM) → eigene Board-Datei bzw. Overlay mit 32 MB Flash und PSRAM. Mit PSRAM ist zusätzlich der lückenlose DAC-Stream (`CONFIG_ESP_SDR_TX`) möglich. |

**Neuer Messpunkt (zu R6/T6):** Die acht Pads schalten mit bis zu 40 MHz (PARLIO-Takt). **2320 = 58 × 40 MHz und
5760 = 144 × 40 MHz**, außerdem 5760 = 120 × 48 MHz (Quarz). Spurs deshalb mit Ring **an und aus** vergleichen und
die Stiftleisten ohne Kabel lassen.

## 4b. Festlegungen nach den Phase-0-Messungen (22.11.2026, DO6SJR)

**FT8/FT4 auf 13 cm und 6 cm gilt als experimentell.** In der Oberfläche werden die Bandeinträge 13 cm und 6 cm für
FT8/FT4 sichtbar als „experimentell“ gekennzeichnet (Bandtabelle: Feld `experimentell = true`, Hinweis in der Kopfleiste
und vor dem ersten Senden). Gründe aus den Messungen: starke thermische Drift des ESP32-C5 (beim Senden −4,4 ppm in 2 min,
je Aussendung bis −1,1 kHz bei 2,4 GHz), FT8-Dekodierung vorerst nur mit Driftnachführung und nicht in jedem Slot,
Nebenaussendungen (DAC-Repliken −17…−25 dBc) noch ohne Filter.

**Zwei HackRF One vorsehen.** Die Geräteschicht muss mehrere HackRF gleichzeitig ansprechen können (Auswahl über die
Seriennummer, z. B. `hackrf:serial=…`), mit festen Rollen je Gerät:

| Rolle | Gerät | Aufgabe |
|---|---|---|
| Sender | HackRF #1 | FT8/FT4 auf 13/6 cm (später mit PA und Filter), Testgenerator |
| Empfänger | HackRF #2 | durchgehender Empfang 13/6 cm, Wasserfall; Mithören der eigenen Aussendung (Frequenz-/Spektrumkontrolle) |
| Empfänger, experimentell | ESP32-C5 | günstiger Empfänger mit Driftnachführung; Senden nur für Versuche (Taktproblem, siehe `taktoptionen.md`) |

Folgen für die Architektur: (1) Halbduplex-Annahmen nicht fest einbauen – mit getrenntem Sender und Empfänger ist
Vollduplex möglich (eigene Aussendung im Wasserfall). (2) Die Gerätekonfiguration speichert Rollen und Seriennummern.
(3) Der Sender-HackRF läuft als durchgehender Stream (keine `hackrf_transfer`-Starts je Slot), damit die Aussendung
zeitgenau beginnt. (4) Kalibrierwerte (ppm) je HackRF getrennt; LTE-Kalibrierung für beide.

**ESP32-C5 – Sendebereich ab 2300 MHz:** Patch `firmware/esp32c5/patches/0001-c5-sendebereich-ab-2300-mhz.patch`
(senkt `tx_range()` in `lib/esp_sdr/src/esp_sdr_paced.c` von 2400 auf 2300 MHz). Gemessen: Senden auf 2320,095 MHz
funktioniert (siehe Messprotokoll).

## 5. Offene Fragen

**Entschieden am 22.11.2026 (DO6SJR):** Frage 4 – GPL-3.0-or-later: ja. Frage 5 – I/Q mit NCO auf dem Chip als
Hauptweg am C5: ja. Frage 6 – natives PySide6-Fenster: ja. Frage 8 – Messungen per Skript durch Claude, auch Senden,
nur über Kabel und Dämpfung, jede Aussendung vorher angekündigt: ja. Boarddetails (Frage 1) folgen; Fragen 2, 3, 7 und 9 sind noch offen.

**Entschieden am 22.11.2026 (Frage 2):** Der **ESP32-S3 entfällt** als Geräteklasse. Das verfügbare Board hat keinen
U.FL-Anschluss (Kabelaufbau nicht möglich), und die Messungen am C5 zeigen, dass der S3 das Taktproblem beim Senden
nicht lösen würde. Referenz für 13 cm ist damit allein der HackRF.

1. **C5-Board:** Welches Board genau (Waveshare C5-Zero, XIAO ESP32-C5, DevKitC-1 …), mit u.FL/SMA? Quarz 40 oder 48 MHz, PSRAM?
   Gibt es ein zweites Board, damit der C5 im 2g4-Monitor mit der ESPARGOS-Firmware bleibt? (Zephyr-Firmware gilt als „tainted“.)
2. **ESP32-S3:** Ist ein S3-Board mit zwei USB-Anschlüssen vorhanden?
3. **Messmittel:** Hat der HackRF eine externe 10-MHz-Referenz/TCXO? Welche Dämpfungsglieder (Werte, bis 6 GHz, Belastbarkeit),
   Kabel, Filter für 13/6 cm, ein Leistungsmesser? Für Oberwellen bei 6 cm reicht der HackRF nicht.
4. **Lizenz:** GPL-3.0-or-later für das ganze Projekt einverstanden (wegen FTx-Decoder/libftx)?
5. **TX-Weg am C5:** I/Q mit NCO auf dem Chip als Hauptweg statt Polarmodulation (siehe Abschnitt 4)?
6. **Oberfläche:** natives PySide6-Fenster wie SatSDR (Vorschlag) statt Browser-UI wie FTx-Decoder/2g4-Monitor?
7. **Minimal-FTx:** Ist die Sicherung vom 05.10.2026 der aktuelle Stand, oder gibt es auf dem Pi eine neuere Fassung?
8. **Messungen durch mich:** Darf ich in Phase 0 HackRF und C5 per Skript selbst ansteuern, auch senden, ausschließlich über
   Kabel und Dämpfung? Jede Sendung würde ich vorher mit Frequenz, Pegel und Dauer ankündigen.
9. **Frequenzstabilität:** Kommt ein Hardware-Umbau infrage (externer 48-MHz-TCXO am C5), falls die Drift auf 6 cm für FT8 zu groß ist?
