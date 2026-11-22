// Modusparameter von FT8, FT4 und FT2 (Port von ftx/protocol.py).
//
// Alle drei teilen sich denselben LDPC(174,91)-Code und dieselbe 77-Bit-
// Nutzlast; sie unterscheiden sich in Symboldauer, Tonzahl, Sync-Muster und
// darin, dass FT4 und FT2 die Nutzlast vor der CRC-Bildung verwürfeln.

#pragma once

#include <string>
#include <utility>
#include <vector>

namespace ftx {

//! Abtastrate, auf der intern gearbeitet wird. Beide Modi haben bei 12 kHz
//! eine ganzzahlige Symbollänge (1920 bzw. 576 Samples).
constexpr int BASE_RATE = 12000;
//! Bits der Nutzlast (ohne CRC).
constexpr int PAYLOAD_BITS = 77;
//! Nutzlast + CRC-14, die Eingangsbreite des LDPC-Encoders.
constexpr int K_BITS = 91;
//! Länge des LDPC-Codeworts.
constexpr int N_BITS = 174;
//! Anzahl der Prüfgleichungen (N - K).
constexpr int M_CHECKS = 83;

//! Alles, was Demodulator und Encoder über einen Modus wissen müssen.
struct Mode {
    std::string name;
    int n_tones = 0;           //!< Zahl der FSK-Töne (8 bei FT8, 4 bei FT4)
    double symbol_period = 0;  //!< Symboldauer in Sekunden
    double slot_time = 0;      //!< Länge des Sendeslots in Sekunden
    int n_symbols = 0;         //!< Kanalsymbole je Frame
    std::vector<int> sync_starts;
    std::vector<std::vector<int>> sync_patterns;
    std::vector<int> gray_map;
    //! Symbolindizes, die weder Sync noch Rampe sind, in Sendereihenfolge.
    std::vector<int> data_symbols;
    //! 77-Bit-Maske, die vor der CRC auf die Nutzlast ge-XOR-t wird (FT4/FT2).
    std::vector<int> payload_xor;

    int bits_per_symbol() const;
    //! Tonabstand in Hz -- der Kehrwert der Symboldauer.
    double tone_spacing() const { return 1.0 / symbol_period; }
    //! Belegte Bandbreite eines Signals in Hz.
    double bandwidth() const { return n_tones * tone_spacing(); }
    //! Dauer eines vollständigen Frames in Sekunden.
    double duration() const { return n_symbols * symbol_period; }
    //! Samples je Symbol; wirft, wenn die Rate keine ganze Zahl ergibt.
    int block_size(int sample_rate = BASE_RATE) const;
    //! Sync-Positionen als flache Liste von (Symbolindex, erwarteter Ton).
    std::vector<std::pair<int, int>> sync_tones() const;
};

extern const Mode FT8;
extern const Mode FT4;
extern const Mode FT2;

//! Modus nach Name ("FT8", "FT4", "FT2"); wirft std::invalid_argument.
const Mode& get_mode(const std::string& name);

}  // namespace ftx
