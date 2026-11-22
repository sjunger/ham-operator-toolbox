// Erzeugen von FT8/FT4-Signalen (Port von ftx/encoder.py).

#include "ftx/encoder.h"

#include <cmath>

#include "ftx/ldpc.h"

namespace ftx::encoder {

namespace {

//! pi * sqrt(2 / ln 2) -- Formfaktor des Gauß-Impulses.
const double GFSK_K = M_PI * std::sqrt(2.0 / std::log(2.0));

//! Bandbreite-Zeit-Produkt der GFSK-Formung je Modus.
double symbol_bt(const Mode& mode) { return mode.name == "FT8" ? 2.0 : 1.0; }

//! Gaußimpuls über drei Symbole, normiert auf Flächenanteil 1 je Symbol.
std::vector<double> gfsk_pulse(int sps, double bt) {
    std::vector<double> p(3 * sps);
    for (int i = 0; i < 3 * sps; ++i) {
        const double t = static_cast<double>(i) / sps - 1.5;
        p[i] = (std::erf(GFSK_K * bt * (t + 0.5)) - std::erf(GFSK_K * bt * (t - 0.5))) / 2.0;
    }
    return p;
}

}  // namespace

std::vector<int> payload_to_tones(const Bits77& payload_in, const Mode& mode) {
    Bits77 payload = payload_in;
    if (!mode.payload_xor.empty()) {
        for (int i = 0; i < PAYLOAD_BITS; ++i) payload[i] ^= static_cast<uint8_t>(mode.payload_xor[i]);
    }
    const auto codeword = ldpc::encode(ldpc::add_crc(payload));

    std::vector<int> tones(mode.n_symbols, 0);
    for (size_t b = 0; b < mode.sync_starts.size(); ++b) {
        for (size_t j = 0; j < mode.sync_patterns[b].size(); ++j) {
            tones[mode.sync_starts[b] + j] = mode.sync_patterns[b][j];
        }
    }
    const int bps = mode.bits_per_symbol();
    for (size_t k = 0; k < mode.data_symbols.size(); ++k) {
        int value = 0;
        for (int b = 0; b < bps; ++b) value = (value << 1) | codeword[k * bps + b];
        tones[mode.data_symbols[k]] = mode.gray_map[value];
    }
    return tones;
}

std::vector<int> message_to_tones(const std::string& text, const Mode& mode, CallsignHashes* hashes) {
    return payload_to_tones(pack(text, hashes), mode);
}

std::vector<double> gfsk_phase(const std::vector<int>& tones, const Mode& mode, double base_freq, int sample_rate,
                               double bt) {
    if (bt <= 0.0) bt = symbol_bt(mode);
    const int sps = mode.block_size(sample_rate);
    const int n_sym = static_cast<int>(tones.size());
    const auto pulse = gfsk_pulse(sps, bt);

    // Der Impuls ist drei Symbole breit; vorn und hinten je ein Symbol
    // Anlauf, das den ersten bzw. letzten Ton wiederholt.
    std::vector<double> dphi(static_cast<size_t>(n_sym + 2) * sps, 0.0);
    for (int i = 0; i < n_sym; ++i) {
        const double tone = tones[i];
        for (int k = 0; k < 3 * sps; ++k) dphi[static_cast<size_t>(i) * sps + k] += tone * pulse[k];
    }
    for (int k = 0; k < 2 * sps; ++k) dphi[k] += tones[0] * pulse[sps + k];
    for (int k = 0; k < 2 * sps; ++k) dphi[static_cast<size_t>(n_sym) * sps + k] += tones[n_sym - 1] * pulse[k];

    const double scale = 2.0 * M_PI * mode.tone_spacing() / sample_rate;
    const double carrier = 2.0 * M_PI * base_freq / sample_rate;
    std::vector<double> phase(static_cast<size_t>(n_sym) * sps);
    double acc = 0.0;
    for (size_t i = 0; i < phase.size(); ++i) {
        phase[i] = acc;  // [0] + cumsum(dphi)[:-1]
        double d = dphi[sps + i] * scale;
        d += carrier;
        acc += d;
    }
    return phase;
}

std::vector<std::complex<double>> analytic_reference(const std::vector<int>& tones, const Mode& mode,
                                                     double base_freq, int sample_rate) {
    const auto phase = gfsk_phase(tones, mode, base_freq, sample_rate);
    std::vector<std::complex<double>> out(phase.size());
    for (size_t i = 0; i < phase.size(); ++i) out[i] = {std::cos(phase[i]), std::sin(phase[i])};
    return out;
}

std::vector<double> tones_to_audio(const std::vector<int>& tones, const Mode& mode, double base_freq,
                                   int sample_rate, double amplitude) {
    const int sps = mode.block_size(sample_rate);
    const auto phase = gfsk_phase(tones, mode, base_freq, sample_rate);
    std::vector<double> signal(phase.size());
    for (size_t i = 0; i < phase.size(); ++i) signal[i] = amplitude * std::sin(phase[i]);

    // Weiche Ein-/Ausblendung über ein Achtelsymbol gegen Klickspektren.
    const int ramp_len = sps / 8;
    for (int i = 0; i < ramp_len; ++i) {
        const double r = (1.0 - std::cos(M_PI * i / ramp_len)) / 2.0;
        signal[i] *= r;
        signal[signal.size() - 1 - i] *= r;
    }
    return signal;
}

std::vector<double> encode_message(const std::string& text, const Mode& mode, double base_freq, int sample_rate,
                                   double amplitude, CallsignHashes* hashes) {
    return tones_to_audio(message_to_tones(text, mode, hashes), mode, base_freq, sample_rate, amplitude);
}

}  // namespace ftx::encoder
