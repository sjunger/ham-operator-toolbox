"""Bit-Konventionen von LoRa, die die Quellen nicht eindeutig festlegen – an einem echten Signal zu prüfen.

Jede Konstante nennt ihre Grundlage. „belegt“ = aus Quelle oder Beispiel nachgerechnet,
„Annahme“ = plausibel, aber erst mit einem Mitschnitt eines handelsüblichen Chips bestätigt.
Quellenkürzel wie in docs/reference/lora_notizen.md.
"""

from __future__ import annotations

# Weißungs-LFSR [S24] Gl. (10): P(x) = 1 + x³ + x⁴ + x⁵ + x⁷ (belegt);
# Startwert und Ausgabe als ganzer Registerinhalt je Byte: Annahme
WHITENING_TAPS = (7, 5, 4, 3)  # Bits, deren XOR das nachgeschobene Bit ergibt
WHITENING_SEED = 0xFF

# Verschachtelung [R18] Bild 2 (belegt am Zahlenbeispiel SF 7/CR 4):
# Codewort i, Bit j (Bit 0 = LSB) steckt in Chipwert j, Bit (i − j) mod SF'
# Reihenfolge der Codewörter im Block: oberstes zuerst – Annahme

# Gray [R18] Gl. (2) (belegt): Empfänger Chipwert = Gray(Symbol), Sender Symbol = Gray⁻¹(Chipwert)
# Reduzierte Rate [S24] (belegt): Chipwert mit SF−2 Bit, Symbol = 4 · Gray⁻¹(Chipwert) – Reihenfolge
# von Gray und ×4: Annahme

# Sync-Wort → zwei Symbole: je Nibble × 8 (z. B. 0x12 → 8, 16; 0x34 → 24, 32) – Annahme;
# der Empfänger akzeptiert jedes Sync-Wort und meldet es nur
SYNC_NIBBLE_FACTOR = 8

# LDRO (Nutzlast mit reduzierter Rate): Semtech-Regel Symboldauer > 16 ms – Annahme
LDRO_SYMBOL_S = 0.016

# Kopf: 12 Bit = Länge (Hi-, Lo-Nibble), CR (3 Bit), CRC-Bit; Prüfsumme 5 Bit [S24]/[R18] (belegt);
# Bitreihenfolge innerhalb der Nibbles (MSB zuerst) für die Prüfsummenmatrix: Annahme
HEADER_BITS_MSB_FIRST = True

# Nutzlast-Bytes → Nibbles: unteres Nibble zuerst – Annahme
PAYLOAD_LOW_NIBBLE_FIRST = True
# Nutzlast-CRC als 2 Byte: niederwertiges Byte zuerst – Annahme
CRC_LOW_BYTE_FIRST = True
