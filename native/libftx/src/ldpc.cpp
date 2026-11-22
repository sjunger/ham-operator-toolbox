// LDPC(174,91)-Codec und CRC-14 (Port von ftx/ldpc.py).
//
// Die Rechenreihenfolge folgt dem numpy-Original: Summen über die drei
// eingehenden Kanten der Reihe nach, das ausgelassene Produkt über
// Vorwärts- und Rückwärts-Kumulativprodukte. So bleiben die Ergebnisse
// numerisch vergleichbar.

#include "ftx/ldpc.h"

#include <algorithm>
#include <cmath>
#include <stdexcept>

#include "ftx/tables.h"

namespace ftx::ldpc {

namespace {

constexpr int MAX_ROW = 7;
constexpr int CRC_INPUT_BITS = PAYLOAD_BITS + 5;

struct Graph {
    int chk_var[M_CHECKS][MAX_ROW];   // Bit der j-ten Stelle von Gleichung m
    bool chk_mask[M_CHECKS][MAX_ROW];
    int var_edge[N_BITS][3];          // flache Position m*7+j der k-ten Gleichung von Bit n
};

Graph build_graph() {
    Graph g{};
    for (int m = 0; m < M_CHECKS; ++m) {
        for (int j = 0; j < tables::LDPC_NUM_ROWS[m]; ++j) {
            g.chk_var[m][j] = tables::LDPC_NM[m][j] - 1;  // Tabelle ist 1-basiert
            g.chk_mask[m][j] = true;
        }
    }
    bool used[M_CHECKS][MAX_ROW] = {};
    int count = 0;
    for (int n = 0; n < N_BITS; ++n) {
        for (int k = 0; k < 3; ++k) {
            const int m = tables::LDPC_MN[n][k] - 1;
            bool found = false;
            for (int j = 0; j < MAX_ROW; ++j) {
                if (g.chk_mask[m][j] && g.chk_var[m][j] == n && !used[m][j]) {
                    used[m][j] = true;
                    g.var_edge[n][k] = m * MAX_ROW + j;
                    found = true;
                    ++count;
                    break;
                }
            }
            if (!found) throw std::logic_error("LDPC-Tabellen inkonsistent");
        }
    }
    if (count != 522) throw std::logic_error("LDPC-Kantentabellen inkonsistent");
    return g;
}

const Graph& graph() {
    static const Graph g = build_graph();
    return g;
}

std::array<std::array<uint8_t, K_BITS>, M_CHECKS> build_generator() {
    std::array<std::array<uint8_t, K_BITS>, M_CHECKS> g{};
    for (int i = 0; i < M_CHECKS; ++i) {
        const char* hex = tables::LDPC_GENERATOR_HEX[i];
        // 96 Bit, MSB zuerst: Hexziffer für Hexziffer.
        for (int j = 0; j < K_BITS; ++j) {
            const char c = hex[j / 4];
            const int v = (c >= '0' && c <= '9') ? c - '0' : (std::tolower(c) - 'a' + 10);
            g[i][j] = static_cast<uint8_t>((v >> (3 - j % 4)) & 1);
        }
    }
    return g;
}

int crc14(const uint8_t* bits, int n) {
    int rem = 0;
    for (int i = 0; i < n; ++i) {
        const int top = ((rem >> (CRC_BITS - 1)) & 1) ^ bits[i];
        rem = (rem << 1) & 0x3FFF;
        if (top) rem ^= CRC_POLY;
    }
    return rem;
}

}  // namespace

const std::array<std::array<uint8_t, K_BITS>, M_CHECKS>& generator() {
    static const auto g = build_generator();
    return g;
}

int payload_crc(const uint8_t* payload) {
    uint8_t padded[CRC_INPUT_BITS] = {};
    std::copy(payload, payload + PAYLOAD_BITS, padded);
    return crc14(padded, CRC_INPUT_BITS);
}

bool check_crc(const uint8_t* a91) {
    int got = 0;
    for (int i = PAYLOAD_BITS; i < K_BITS; ++i) got = (got << 1) | a91[i];
    return got == payload_crc(a91);
}

Bits91 add_crc(const Bits77& payload) {
    Bits91 a91{};
    std::copy(payload.begin(), payload.end(), a91.begin());
    const int crc = payload_crc(payload.data());
    for (int i = 0; i < CRC_BITS; ++i) a91[PAYLOAD_BITS + i] = static_cast<uint8_t>((crc >> (CRC_BITS - 1 - i)) & 1);
    return a91;
}

Bits174 encode(const Bits91& a91) {
    Bits174 cw{};
    std::copy(a91.begin(), a91.end(), cw.begin());
    const auto& g = generator();
    for (int i = 0; i < M_CHECKS; ++i) {
        int sum = 0;
        for (int j = 0; j < K_BITS; ++j) sum += g[i][j] & a91[j];
        cw[K_BITS + i] = static_cast<uint8_t>(sum & 1);
    }
    return cw;
}

int parity_errors(const Bits174& bits) {
    const Graph& g = graph();
    int errors = 0;
    for (int m = 0; m < M_CHECKS; ++m) {
        int s = 0;
        for (int j = 0; j < MAX_ROW; ++j) {
            if (g.chk_mask[m][j]) s += bits[g.chk_var[m][j]];
        }
        errors += s & 1;
    }
    return errors;
}

Bits174 decode(const Llr174& llr, int max_iters, int& errors) {
    const Graph& g = graph();
    constexpr int FLAT = M_CHECKS * MAX_ROW;
    double c2v[FLAT] = {};

    Bits174 best_bits;
    for (int n = 0; n < N_BITS; ++n) best_bits[n] = llr[n] < 0 ? 1 : 0;
    int best_errors = parity_errors(best_bits);
    if (best_errors == 0) {
        errors = 0;
        return best_bits;
    }

    double v2c[N_BITS][3];
    double t[M_CHECKS][MAX_ROW];
    Bits174 bits;
    for (int iter = 0; iter < max_iters; ++iter) {
        // Bitknoten: Summe aller eingehenden Nachrichten, ohne die eigene.
        for (int n = 0; n < N_BITS; ++n) {
            const double a = c2v[g.var_edge[n][0]], b = c2v[g.var_edge[n][1]], c = c2v[g.var_edge[n][2]];
            const double total = llr[n] + ((a + b) + c);
            v2c[n][0] = total - a;
            v2c[n][1] = total - b;
            v2c[n][2] = total - c;
            bits[n] = total < 0 ? 1 : 0;
        }
        const int e = parity_errors(bits);
        if (e < best_errors) {
            best_errors = e;
            best_bits = bits;
        }
        if (e == 0) {
            errors = 0;
            return bits;
        }

        // Prüfknoten: Sum-Product-Regel, ausgelassenes Produkt über tanh.
        // Ungenutzte Plätze bleiben bei tanh = 1 und damit neutral.
        for (int m = 0; m < M_CHECKS; ++m) {
            for (int j = 0; j < MAX_ROW; ++j) t[m][j] = 1.0;
        }
        for (int n = 0; n < N_BITS; ++n) {
            for (int k = 0; k < 3; ++k) {
                const int flat = g.var_edge[n][k];
                t[flat / MAX_ROW][flat % MAX_ROW] = std::tanh(std::clamp(v2c[n][k], -20.0, 20.0) / 2.0);
            }
        }
        for (int m = 0; m < M_CHECKS; ++m) {
            double fwd[MAX_ROW], bwd[MAX_ROW];
            fwd[0] = 1.0;
            for (int j = 1; j < MAX_ROW; ++j) fwd[j] = (j == 1) ? t[m][0] : fwd[j - 1] * t[m][j - 1];
            bwd[MAX_ROW - 1] = 1.0;
            for (int j = MAX_ROW - 2; j >= 0; --j) {
                bwd[j] = (j == MAX_ROW - 2) ? t[m][MAX_ROW - 1] : bwd[j + 1] * t[m][j + 1];
            }
            for (int j = 0; j < MAX_ROW; ++j) {
                const double prod = std::clamp(fwd[j] * bwd[j], -0.999999999999, 0.999999999999);
                c2v[m * MAX_ROW + j] = g.chk_mask[m][j] ? 2.0 * std::atanh(prod) : 0.0;
            }
        }
    }
    errors = best_errors;
    return best_bits;
}

}  // namespace ftx::ldpc
