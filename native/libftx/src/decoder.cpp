// Der Dekodierlauf (Port von ftx/decoder.py).
//
// Parallelisierung: Die teure Arbeit je Kandidat (Feinabgleich,
// Demodulation, BP, OSD, Vorwissen) hängt nur am Empfangssignal des
// Durchgangs und läuft deshalb auf mehreren Fäden. Das Zusammenführen
// geschieht danach streng in Kandidatenreihenfolge -- genau wie im
// Original, denn Streuwert-Tabelle, Frequenzkarte und die Liste der schon
// belegten Stellen ändern sich mit jedem Fund. Hat sich dabei die Liste der
// Vermutungen für einen Kandidaten geändert, wird dessen Vorwissen-Versuch
// wiederholt. Das Ergebnis ist damit unabhängig von der Zahl der Fäden.

#include "ftx/decoder.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <mutex>
#include <optional>
#include <thread>

#include "ftx/demod.h"
#include "ftx/encoder.h"
#include "ftx/ldpc.h"
#include "ftx/osd.h"
#include "ftx/subtract.h"
#include "numeric.h"

namespace ftx {

namespace {

using demod::cplx;

//! Sync-Bewertung, die reines Rauschen im Mittel erreicht: -ln(n_tones).
double osd_sync_floor(const Mode& mode) { return -std::log(static_cast<double>(mode.n_tones)); }

int count_corrected(const ldpc::Bits174& bits, const ldpc::Llr174& llr) {
    int n = 0;
    for (int i = 0; i < N_BITS; ++i) n += bits[i] != (llr[i] < 0 ? 1 : 0);
    return n;
}

//! Schätzt den Störabstand aus den Tonleistungen, bezogen auf 2500 Hz.
double estimate_snr(const std::vector<cplx>& amps, const std::vector<int>& tones, const Mode& mode) {
    const int nt = mode.n_tones;
    const size_t n = tones.size();
    std::vector<double> signal(n), noise(n);
    for (size_t r = 0; r < n; ++r) {
        double power[8] = {};
        for (int t = 0; t < nt; ++t) {
            const cplx a = amps[r * nt + t];
            power[t] = a.real() * a.real() + a.imag() * a.imag();
        }
        signal[r] = power[tones[r]];
        const double total = num::pairwise_sum(power, nt);
        noise[r] = (total - signal[r]) / (nt - 1);
    }
    const double noise_mean = num::mean(noise);
    if (noise_mean <= 0.0) return 99.0;
    double ratio = (num::mean(signal) - noise_mean) / noise_mean;
    ratio = std::max(ratio, 1e-3);
    const double snr = 10.0 * std::log10(ratio * mode.tone_spacing() / 2500.0);
    return std::clamp(snr, -30.0, 60.0);
}

//! Letzter Versuch: die Vermutungen der Reihe nach, die schärfste zuerst.
std::optional<ldpc::Bits174> try_apriori(const ldpc::Llr174& llr, const std::vector<apriori::Hypothesis>& guesses,
                                         const DecodeOptions& o) {
    ldpc::Llr174 weights;
    for (int i = 0; i < N_BITS; ++i) weights[i] = std::fabs(llr[i]);
    for (const auto& guess : guesses) {
        const auto biased = guess.apply(llr);
        int errors = 0;
        auto bits = ldpc::decode(biased, o.max_iters, errors);
        if (errors == 0 && ldpc::check_crc(bits.data())) return bits;
        if (o.osd_depth >= 0) {
            auto ob = osd::decode(biased, o.osd_depth, 91, o.osd_distance, &weights);
            if (ob) return ob;
        }
    }
    return std::nullopt;
}

//! Was ein Faden für einen Kandidaten herausfindet.
struct Attempt {
    bool done = false;       //!< bearbeitet (nicht vorab übersprungen)
    bool rejected = true;
    demod::Refined fit;
    std::vector<cplx> amps;
    ldpc::Llr174 llr{};
    std::optional<ldpc::Bits174> bits;
    std::string method = "BP";
    bool needs_ap = false;
    std::vector<apriori::Hypothesis> ap_guesses;  //!< Vermutungen zum Zeitpunkt der Rechnung
    std::optional<ldpc::Bits174> ap_bits;
};

void work_candidate(const std::vector<double>& working, const demod::BasebandSource* baseband, const Mode& mode,
                    const demod::Candidate& cand, int sample_rate, const DecodeOptions& o,
                    const apriori::Guesser* guesser, Attempt& a) {
    a.done = true;
    if (baseband) {
        double center = 0.0;
        const auto z = baseband->extract(cand.freq_hz, center);
        a.fit = demod::refine_fast(*baseband, z, center, mode, cand, sample_rate, o.refine_passes);
        a.amps = demod::symbol_amplitudes_fast(*baseband, z, center, mode, a.fit.start, a.fit.freq);
    } else {
        a.fit = demod::refine(working, mode, cand, sample_rate, o.refine_passes);
        a.amps = demod::symbol_amplitudes(working, mode, a.fit.start, a.fit.freq, sample_rate);
    }
    a.llr = demod::normalize_llr(demod::soft_bits(a.amps, mode));

    int errors = 0;
    auto bits = ldpc::decode(a.llr, o.max_iters, errors);
    if (errors == 0 && ldpc::check_crc(bits.data())) {
        a.bits = bits;
        a.method = "BP";
        a.rejected = false;
        return;
    }
    // BP gescheitert. OSD lohnt nur, wenn die Sync nach einem Signal aussieht.
    if (a.fit.sync < osd_sync_floor(mode) + o.osd_margin) return;
    if (o.osd_depth >= 0) {
        auto ob = osd::decode(a.llr, o.osd_depth, 91, o.osd_distance);
        a.method = "OSD";
        if (ob && count_corrected(*ob, a.llr) > o.osd_max_corrected) {
            ob.reset();
            a.method = "BP";
        }
        if (ob) {
            a.bits = ob;
            a.rejected = false;
            return;
        }
    }
    // Letzter Versuch mit Vorwissen -- erst hier steht die feinabgeglichene
    // Frequenz fest, nach der die Vermutungen ausgewählt werden.
    a.needs_ap = true;
    a.rejected = false;
    if (guesser) a.ap_guesses = guesser->for_frequency(a.fit.freq);
    a.ap_bits = try_apriori(a.llr, a.ap_guesses, o);
}

//! Führt einen Versuch zu einer Meldung zusammen (sequenziell).
std::optional<Decoded> finalize(Attempt& a, const Mode& mode, int sample_rate, const DecodeOptions& o,
                                const apriori::Guesser* guesser, CallsignHashes& hashes, std::vector<int>& tones) {
    if (!a.done || a.rejected) return std::nullopt;
    ldpc::Bits174 bits;
    std::string method = a.method;
    if (a.needs_ap) {
        std::vector<apriori::Hypothesis> now;
        if (guesser) now = guesser->for_frequency(a.fit.freq);
        if (!(now == a.ap_guesses)) a.ap_bits = try_apriori(a.llr, now, o);
        if (!a.ap_bits) return std::nullopt;
        // Zu weit vom Empfangenen entfernt heißt: erfunden, nicht gerettet.
        if (count_corrected(*a.ap_bits, a.llr) > o.ap_max_corrected) return std::nullopt;
        bits = *a.ap_bits;
        method = "AP";
    } else {
        bits = *a.bits;
    }

    Bits77 payload;
    std::copy(bits.begin(), bits.begin() + PAYLOAD_BITS, payload.begin());
    if (!mode.payload_xor.empty()) {
        for (int i = 0; i < PAYLOAD_BITS; ++i) payload[i] ^= static_cast<uint8_t>(mode.payload_xor[i]);
    }
    Message msg;
    try {
        msg = unpack(payload, hashes);
    } catch (const UnpackError&) {
        return std::nullopt;
    }
    tones = encoder::payload_to_tones(payload, mode);

    Decoded d;
    d.text = msg.text;
    d.snr_db = static_cast<int>(num::round_half_even(estimate_snr(a.amps, tones, mode)));
    d.dt = num::round_digits(a.fit.start / sample_rate, 2);
    d.freq_hz = num::round_digits(a.fit.freq, 1);
    d.mode = mode.name;
    d.kind = msg.kind;
    d.corrected = count_corrected(bits, a.llr);
    d.sync = num::round_digits(a.fit.sync, 3);
    d.method = method;
    d.sender = msg.call_de;
    d.call_to = msg.call_to;
    d.grid = msg.grid;
    return d;
}

//! Verteilt fn(i) für i in [0, n) auf die gewünschte Zahl Fäden.
template <typename Fn>
void parallel_for(size_t n, int threads, Fn fn) {
    if (threads <= 1 || n < 2) {
        for (size_t i = 0; i < n; ++i) fn(i);
        return;
    }
    std::atomic<size_t> next{0};
    std::exception_ptr error;
    std::mutex error_lock;
    auto worker = [&] {
        try {
            for (size_t i = next++; i < n; i = next++) fn(i);
        } catch (...) {
            std::lock_guard<std::mutex> g(error_lock);
            if (!error) error = std::current_exception();
        }
    };
    std::vector<std::thread> pool;
    const int count = std::min<int>(threads, static_cast<int>(n));
    for (int t = 1; t < count; ++t) pool.emplace_back(worker);
    worker();
    for (auto& th : pool) th.join();
    if (error) std::rethrow_exception(error);
}

}  // namespace

std::string Decoded::format() const {
    char buf[256];
    std::snprintf(buf, sizeof buf, "%+4.0f %4.1f %4d ~  %s", static_cast<double>(snr_db), dt,
                  static_cast<int>(num::round_half_even(freq_hz)), text.c_str());
    return buf;
}

std::vector<Decoded> decode_samples(const std::vector<double>& samples, const Mode& mode, CallsignHashes& hashes,
                                    const DecodeOptions& o, int sample_rate) {
    std::vector<double> working = samples;
    std::vector<Decoded> results;
    struct Claim {
        double start, freq;
    };
    std::vector<Claim> claimed;  // bereits dekodierte Signale
    const int block = mode.block_size(sample_rate);
    const double spacing = mode.tone_spacing();

    auto is_claimed = [&](const demod::Candidate& c) {
        const double start = c.time_sec * sample_rate;
        for (const auto& cl : claimed) {
            if (std::fabs(start - cl.start) < block && std::fabs(c.freq_hz - cl.freq) < spacing) return true;
        }
        return false;
    };

    using clock = std::chrono::steady_clock;
    const auto t_begin = clock::now();
    double next_pass = 0.0;  // geschätzte Dauer des nächsten Durchgangs
    auto elapsed = [&] { return std::chrono::duration<double>(clock::now() - t_begin).count(); };
    for (int pass = 0; pass < std::max(1, o.subtract_passes); ++pass) {
        if (pass > 0 && o.time_budget > 0.0 && elapsed() + next_pass > o.time_budget) break;
        const double pass_begin = elapsed();
        // Die Vermutungen je Durchgang neu: was der vorige entschlüsselt hat,
        // hilft den schwächeren Signalen darunter.
        std::optional<apriori::Guesser> guesser;
        if (o.use_apriori) {
            guesser.emplace(o.my_call, o.dx_call, &hashes, hashes.recent(o.max_heard + 4), o.max_heard,
                            o.near_window_hz, o.max_near);
        }
        demod::Waterfall wf;
        try {
            wf = demod::waterfall(working, mode, sample_rate);
        } catch (const std::invalid_argument&) {
            break;
        }
        const auto candidates = demod::find_candidates(wf, mode, o.max_candidates, o.min_freq, o.max_freq);

        std::optional<demod::BasebandSource> baseband;
        if (!o.exact) baseband.emplace(working, mode, sample_rate);
        const demod::BasebandSource* bb = baseband ? &*baseband : nullptr;

        std::vector<Attempt> attempts(candidates.size());
        const apriori::Guesser* g = guesser ? &*guesser : nullptr;
        parallel_for(candidates.size(), o.threads, [&](size_t i) {
            if (is_claimed(candidates[i])) return;  // aus früheren Durchgängen belegt
            work_candidate(working, bb, mode, candidates[i], sample_rate, o, g, attempts[i]);
        });

        struct Fresh {
            double start, freq;
            std::vector<int> tones;
        };
        std::vector<Fresh> fresh;
        for (size_t i = 0; i < candidates.size(); ++i) {
            if (is_claimed(candidates[i])) continue;
            std::vector<int> tones;
            auto found = finalize(attempts[i], mode, sample_rate, o, g, hashes, tones);
            if (!found) continue;
            bool dup = false;
            for (const auto& r : results) {
                if (r.text == found->text && std::fabs(r.freq_hz - found->freq_hz) < 20.0) {
                    dup = true;
                    break;
                }
            }
            if (dup) continue;
            claimed.push_back({attempts[i].fit.start, attempts[i].fit.freq});
            if (!found->sender.empty()) hashes.note_frequency(found->sender, found->freq_hz);
            results.push_back(*found);
            fresh.push_back({attempts[i].fit.start, attempts[i].fit.freq, tones});
        }
        // Die Suche kostet in jedem Durchgang etwa gleich viel; das Abziehen
        // hängt an der Zahl neuer Signale und wird später weniger. Geschätzt
        // wird der nächste Durchgang daher an der Suchzeit dieses, mit Reserve.
        next_pass = 1.1 * (elapsed() - pass_begin);
        // Nach dem letzten Durchgang wird nichts mehr gesucht: nicht abziehen
        if (fresh.empty() || pass + 1 >= std::max(1, o.subtract_passes)) break;
        // Schneller Weg: den Beginn erst auf volle Genauigkeit bringen (siehe
        // subtract::align_start), parallel für alle neuen Signale des
        // Durchgangs. Der exakte Weg rechnet wie das Original.
        if (o.exact) {
            for (const auto& f : fresh) subtract::subtract(working, mode, f.start, f.freq, f.tones, sample_rate);
        } else {
            const int span = mode.block_size(sample_rate) / 32;  // ein Basisband-Raster
            std::vector<std::vector<std::complex<double>>> refs(fresh.size());
            parallel_for(fresh.size(), o.threads, [&](size_t i) {
                refs[i] = encoder::analytic_reference(fresh[i].tones, mode, fresh[i].freq, sample_rate);
                fresh[i].start = subtract::align_start(working, mode, fresh[i].start, refs[i], span, sample_rate);
            });
            for (size_t i = 0; i < fresh.size(); ++i) {
                subtract::subtract_reference(working, mode, fresh[i].start, refs[i], sample_rate);
            }
        }
    }

    std::stable_sort(results.begin(), results.end(),
                     [](const Decoded& a, const Decoded& b) { return a.freq_hz < b.freq_hz; });
    return results;
}

std::vector<Decoded> Decoder::decode(const std::vector<double>& samples12k, const Mode& mode,
                                     const DecodeOptions& options) {
    return decode_samples(samples12k, mode, hashes_, options, BASE_RATE);
}

}  // namespace ftx
