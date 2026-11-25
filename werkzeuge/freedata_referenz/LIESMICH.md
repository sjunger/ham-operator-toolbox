# Referenzrahmen aus dem Original-FreeDATA

`tests/daten/freedata_referenz.json` wurde mit dem Python-Code von FreeDATA 0.18.2 erzeugt
(github.com/DJ2LS/FreeDATA, `freedata_server/helpers.py`, `data_frame_factory.py`, `modem_frametypes.py`,
`maidenhead.py`). Wiederholen (z. B. für eine neue FreeDATA-Version):

1. Die vier Dateien nach `freedata_server/` in einen leeren Ordner laden, `__init__.py` anlegen.
2. `codec2_platzhalter.py` als `freedata_server/codec2.py` daneben legen (Rahmenlängen aus HAM Operator Toolbox,
   damit das Original nicht seine eigene Bibliothek laden muss), `stubs/` mitnehmen.
3. `PYTHONPATH=<HAM Operator Toolbox>/src python -I ref.py` – die JSON-Ausgabe (ab der ersten Zeile `{`) ist die Referenz.
