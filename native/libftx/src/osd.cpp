// Ordered Statistics Decoding (Port von ftx/osd.py).
//
// Gerechnet wird mit Bitvektoren (3 x 64 Bit je Codewort). Die CRC ist über
// GF(2) linear: das CRC-Syndrom eines Kandidaten ist die XOR-Summe der
// Syndrome seiner Basiszeilen. Damit lässt sich jeder der rund 5700
// Kandidaten mit wenigen XOR prüfen; aufgebaut wird ein Codewort nur, wenn
// es die CRC erfüllt. Kandidatenreihenfolge und Auswahl entsprechen dem
// Original (Grundwort, Einzel-, Zweier-, Dreierkippungen).

#include "ftx/osd.h"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace ftx::osd {

namespace {

struct Word {
    uint64_t w[3] = {0, 0, 0};
    void set(int i) { w[i >> 6] |= (1ULL << (i & 63)); }
    bool get(int i) const { return (w[i >> 6] >> (i & 63)) & 1ULL; }
    void flip_with(const Word& o) {
        w[0] ^= o.w[0];
        w[1] ^= o.w[1];
        w[2] ^= o.w[2];
    }
};

//! Systematische Generatormatrix des Gesamtcodes (91 x 174), zeilenweise.
const std::array<Word, K_BITS>& g_full() {
    static const std::array<Word, K_BITS> rows = [] {
        std::array<Word, K_BITS> r{};
        const auto& gen = ldpc::generator();
        for (int i = 0; i < K_BITS; ++i) {
            r[i].set(i);
            for (int j = 0; j < M_CHECKS; ++j) {
                if (gen[j][i]) r[i].set(K_BITS + j);
            }
        }
        return r;
    }();
    return rows;
}

//! CRC-Syndrom (14 Bit) jeder der 91 ersten Codewortpositionen:
//! C @ a91 == 0 genau für gültige CRC.
const std::array<int, K_BITS>& crc_columns() {
    static const std::array<int, K_BITS> cols = [] {
        std::array<int, K_BITS> c{};
        for (int j = 0; j < PAYLOAD_BITS; ++j) {
            Bits77 unit{};
            unit[j] = 1;
            c[j] = ldpc::payload_crc(unit.data());
        }
        for (int i = 0; i < ldpc::CRC_BITS; ++i) c[PAYLOAD_BITS + i] = 1 << (ldpc::CRC_BITS - 1 - i);
        return c;
    }();
    return cols;
}

}  // namespace

std::optional<ldpc::Bits174> decode(const ldpc::Llr174& llr, int depth, int pair_window,
                                    double max_distance, const ldpc::Llr174* distance_weights,
                                    int triple_window, double* distance_out) {
    depth = std::min(depth, MAX_DEPTH);

    std::array<uint8_t, N_BITS> hard{};
    std::array<double, N_BITS> reliability{}, weights{};
    for (int n = 0; n < N_BITS; ++n) {
        hard[n] = llr[n] < 0 ? 1 : 0;
        reliability[n] = std::fabs(llr[n]);
        weights[n] = distance_weights ? std::fabs((*distance_weights)[n]) : reliability[n];
    }
    double total_weight = 0.0;
    for (double w : weights) total_weight += w;
    if (total_weight <= 0.0) return std::nullopt;

    // Spalten nach Zuverlässigkeit sortieren (absteigend).
    std::array<int, N_BITS> order{};
    std::iota(order.begin(), order.end(), 0);
    std::stable_sort(order.begin(), order.end(),
                     [&](int a, int b) { return reliability[a] < reliability[b]; });
    std::reverse(order.begin(), order.end());

    // Generatormatrix mit umsortierten Spalten.
    const auto& g = g_full();
    std::array<Word, K_BITS> a{};
    for (int i = 0; i < K_BITS; ++i) {
        for (int p = 0; p < N_BITS; ++p) {
            if (g[i].get(order[p])) a[i].set(p);
        }
    }

    // Zeilenstufenform über GF(2), Pivotspalten merken.
    std::array<int, K_BITS> pivots{};
    int row = 0;
    for (int col = 0; col < N_BITS && row < K_BITS; ++col) {
        int src = -1;
        for (int r = row; r < K_BITS; ++r) {
            if (a[r].get(col)) {
                src = r;
                break;
            }
        }
        if (src < 0) continue;
        if (src != row) std::swap(a[row], a[src]);
        for (int r = 0; r < K_BITS; ++r) {
            if (r != row && a[r].get(col)) a[r].flip_with(a[row]);
        }
        pivots[row] = col;
        ++row;
    }
    if (row != K_BITS) return std::nullopt;

    // CRC-Syndrom je Basiszeile (in ursprünglicher Bitreihenfolge gemessen).
    const auto& crc_col = crc_columns();
    std::array<int, N_BITS> pos_syn{};  // Syndrombeitrag der umsortierten Position p
    for (int p = 0; p < N_BITS; ++p) pos_syn[p] = order[p] < K_BITS ? crc_col[order[p]] : 0;
    std::array<int, K_BITS> row_syn{};
    for (int i = 0; i < K_BITS; ++i) {
        int s = 0;
        for (int p = 0; p < N_BITS; ++p) {
            if (a[i].get(p)) s ^= pos_syn[p];
        }
        row_syn[i] = s;
    }

    // Grundwort: XOR der Basiszeilen, deren Informationsbit gesetzt ist.
    Word base;
    int base_syn = 0;
    for (int i = 0; i < K_BITS; ++i) {
        if (hard[order[pivots[i]]]) {
            base.flip_with(a[i]);
            base_syn ^= row_syn[i];
        }
    }

    Word hard_ordered;
    for (int p = 0; p < N_BITS; ++p) {
        if (hard[order[p]]) hard_ordered.set(p);
    }

    bool found = false;
    double best_distance = 0.0;
    Word best_word;
    // Nur für Kandidaten mit gültiger CRC: Abstand bestimmen, den kleinsten merken.
    auto consider = [&](const Word& word) {
        std::array<double, N_BITS> disagree{};
        for (int p = 0; p < N_BITS; ++p) {
            if (word.get(p) != hard_ordered.get(p)) disagree[order[p]] = 1.0;
        }
        double d = 0.0;
        for (int n = 0; n < N_BITS; ++n) d += disagree[n] * weights[n];
        d /= total_weight;
        if (!found || d < best_distance) {
            found = true;
            best_distance = d;
            best_word = word;
        }
    };

    if (base_syn == 0) consider(base);
    if (depth >= 1) {
        for (int i = 0; i < K_BITS; ++i) {
            if ((base_syn ^ row_syn[i]) == 0) {
                Word w = base;
                w.flip_with(a[i]);
                consider(w);
            }
        }
    }
    if (depth >= 2) {
        const int lo = std::max(0, K_BITS - pair_window);
        for (int i = lo; i < K_BITS; ++i) {
            const int si = base_syn ^ row_syn[i];
            for (int j = i + 1; j < K_BITS; ++j) {
                if ((si ^ row_syn[j]) == 0) {
                    Word w = base;
                    w.flip_with(a[i]);
                    w.flip_with(a[j]);
                    consider(w);
                }
            }
        }
    }
    if (depth >= 3 && triple_window >= 3) {
        const int lo = std::max(0, K_BITS - triple_window);
        for (int i = lo; i < K_BITS; ++i) {
            for (int j = i + 1; j < K_BITS; ++j) {
                const int sij = base_syn ^ row_syn[i] ^ row_syn[j];
                for (int k = j + 1; k < K_BITS; ++k) {
                    if ((sij ^ row_syn[k]) == 0) {
                        Word w = base;
                        w.flip_with(a[i]);
                        w.flip_with(a[j]);
                        w.flip_with(a[k]);
                        consider(w);
                    }
                }
            }
        }
    }
    if (!found || best_distance > max_distance) return std::nullopt;

    ldpc::Bits174 out{};
    for (int p = 0; p < N_BITS; ++p) out[order[p]] = best_word.get(p) ? 1 : 0;
    if (distance_out) *distance_out = best_distance;
    return out;
}

}  // namespace ftx::osd
