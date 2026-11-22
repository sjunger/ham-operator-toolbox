// Modusparameter von FT8, FT4 und FT2 (Port von ftx/protocol.py).

#include "ftx/protocol.h"

#include <cmath>
#include <set>
#include <stdexcept>

#include "ftx/tables.h"

namespace ftx {

int Mode::bits_per_symbol() const {
    int bits = 0;
    for (int n = n_tones; n > 1; n >>= 1) ++bits;
    return bits;
}

int Mode::block_size(int sample_rate) const {
    const double n = sample_rate * symbol_period;
    if (std::fabs(n - std::round(n)) > 1e-9) {
        throw std::invalid_argument(
            name + " braucht eine Abtastrate mit ganzzahliger Symbollänge");
    }
    return static_cast<int>(std::lround(n));
}

std::vector<std::pair<int, int>> Mode::sync_tones() const {
    std::vector<std::pair<int, int>> out;
    for (size_t b = 0; b < sync_starts.size(); ++b) {
        for (size_t j = 0; j < sync_patterns[b].size(); ++j) {
            out.emplace_back(sync_starts[b] + static_cast<int>(j), sync_patterns[b][j]);
        }
    }
    return out;
}

namespace {

std::vector<int> ft4_data_symbols() {
    std::set<int> skip = {0, 104};  // Rampensymbole
    for (int start : {1, 34, 67, 100}) {
        for (int i = start; i < start + 4; ++i) skip.insert(i);
    }
    std::vector<int> out;
    for (int i = 0; i < 105; ++i) {
        if (!skip.count(i)) out.push_back(i);
    }
    return out;
}

std::vector<int> ft8_data_symbols() {
    std::set<int> sync;
    for (int start : {0, 36, 72}) {
        for (int i = start; i < start + 7; ++i) sync.insert(i);
    }
    std::vector<int> out;
    for (int i = 0; i < 79; ++i) {
        if (!sync.count(i)) out.push_back(i);
    }
    return out;
}

//! Die FT4-Verwürfelungsfolge als 77 einzelne Bits.
std::vector<int> xor_bits() {
    std::vector<int> bits;
    for (uint8_t byte : tables::FT4_XOR_BYTES) {
        for (int k = 7; k >= 0; --k) bits.push_back((byte >> k) & 1);
    }
    bits.resize(PAYLOAD_BITS);
    return bits;
}

std::vector<std::vector<int>> ft4_patterns() {
    std::vector<std::vector<int>> out;
    for (const auto& row : tables::COSTAS_FT4) out.emplace_back(row.begin(), row.end());
    return out;
}

Mode make_ft8() {
    Mode m;
    m.name = "FT8";
    m.n_tones = 8;
    m.symbol_period = 0.160;
    m.slot_time = 15.0;
    m.n_symbols = 79;
    m.sync_starts = {0, 36, 72};
    std::vector<int> costas(tables::COSTAS_FT8.begin(), tables::COSTAS_FT8.end());
    m.sync_patterns = {costas, costas, costas};
    m.gray_map.assign(tables::GRAY_FT8.begin(), tables::GRAY_FT8.end());
    m.data_symbols = ft8_data_symbols();
    return m;
}

Mode make_ft4(const char* name, double symbol_period, double slot_time) {
    Mode m;
    m.name = name;
    m.n_tones = 4;
    m.symbol_period = symbol_period;
    m.slot_time = slot_time;
    m.n_symbols = 105;
    m.sync_starts = {1, 34, 67, 100};
    m.sync_patterns = ft4_patterns();
    m.gray_map.assign(tables::GRAY_FT4.begin(), tables::GRAY_FT4.end());
    m.data_symbols = ft4_data_symbols();
    m.payload_xor = xor_bits();
    return m;
}

}  // namespace

const Mode FT8 = make_ft8();
const Mode FT4 = make_ft4("FT4", 0.048, 7.5);
//! FT2 ist FT4 mit halbierter Symboldauer (Variante von Decodium, IU8LMC).
const Mode FT2 = make_ft4("FT2", 0.024, 3.75);

const Mode& get_mode(const std::string& name) {
    std::string up;
    for (char c : name) up += static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    if (up == "FT8") return FT8;
    if (up == "FT4") return FT4;
    if (up == "FT2") return FT2;
    throw std::invalid_argument("Unbekannter Modus '" + name + "', erwartet FT8 oder FT4");
}

}  // namespace ftx
