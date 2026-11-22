# Taktoptionen für FT8-Senden (Stand 22.11.2026)

Anlass: Messung T8 (`messprotokoll-phase0.md`) – der ESP32-C5 wandert beim Senden im FT8-Takt um −4,4 ppm in 2 min
und je Aussendung noch um ≈ −1,1 kHz bei 2420 MHz. Für FT8 sind wenige Hz je Aussendung zulässig.

## Was der Hersteller zum Takt sagt

Espressif, ESP32-C5 Schematic Checklist
([Quelle](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c5/schematic-checklist.html)):
- Der Hauptquarz ist **Pflicht**, die Firmware unterstützt **nur 48 MHz**, Genauigkeit ±10 ppm, 24-nH-Serieninduktivität
  an XTAL_P, Schwingamplitude > 500 mV.
- **Eine externe Takteinspeisung (TCXO, Oszillator) ist nicht beschrieben.**

Erfahrungen Dritter ([DigiKey-Forum](https://forum.digikey.com/t/esp32-c5-boot-failure-with-shared-external-clock/69516)):
ein gemeinsamer externer Takt für mehrere C5 ließ die Chips nicht starten; ein funktionierender Aufbau ist nicht
berichtet. Vorschläge dort (TCXO → Puffer → ~100 pF → XTAL_P, 24 nH behalten, Takt vor CHIP_PU) sind ungetestet.

Beim Waveshare-Board sitzt der 48-MHz-Quarz **im WROOM-1U-Modul unter dem Schirmblech**.

## Optionen

| | Option | Aufwand | Erwartung | Risiko |
|---|---|---|---|---|
| A | **C5 empfängt, HackRF sendet FT8** | keiner, Software | HackRF in Messung B auf ±15 Hz über 6 min stabil (TCXO) | gering; HackRF auf 6 cm nur wenige dBm → PA nötig |
| B | **C5 im Dauerbetrieb (Sendezweig bleibt an)**, getastet wird ein externer PA; Empfang über zweiten C5 oder HackRF | gering (zweites Board ~15 €), Firmware | thermisches Gleichgewicht statt Sprüngen beim Ein-/Ausschalten – **erst messen** | unbekannt, Leerlauf-Durchgriff −47 dBc muss vom PA/Relais gesperrt werden |
| C | Vorkorrektur nach Modell (Zeit, Temperatur 1 °C) | Firmware + Messreihen je Board | beim S3 Faktor 5–10 → hier weiter 100–200 Hz je Aussendung | für FT8 zu ungenau |
| D | Temperaturregelung des Moduls (Heizung/Lüfter + Regler) | Bastelarbeit | verringert, beseitigt nicht | mittel |
| E | Externer 48-MHz-TCXO (z. B. MEMS-TCXO ±0,1 ppm) | Modul öffnen, Quarz ersetzen, oder eigenes Board mit C5-Chip | Ursache behoben, Restdrift ≪ 1 Hz/s | hoch: vom Hersteller nicht beschrieben, Startprobleme berichtet |
| F | Q65 statt FT8 | Software | verträgt mehr, aber 1 kHz je Aussendung auch nicht | ändert allein nichts |

## Ergebnis Option B (gemessen 22.11.2026)

10 min Dauersenden: −6,2 ppm insgesamt, nach 10 min noch −4 Hz/s (−42 Hz je FT8-Aussendung bei 2420 MHz).
Option B allein ist damit **nicht ausreichend**. Nur zusammen mit einer geschlossenen Regelschleife (zweiter Empfänger hört
die Aussendung mit und regelt nach) wäre sie denkbar.

## Empfehlung

1. **Sofort machbar: Option A** – FT8 über den HackRF senden, C5 als Empfänger mit Driftnachführung. Damit ist
   Phase 2/3 nicht blockiert.
2. ~~Option B messen~~ – gemessen, reicht allein nicht (siehe oben).
3. **Option E (TCXO) als Versuch an einem zweiten, dafür geopferten Board** – einziger Weg, der FT8-Senden mit dem C5
   selbst möglich machen kann.
