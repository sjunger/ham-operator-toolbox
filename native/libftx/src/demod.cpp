// Demodulation (Port von ftx/demod.py).

#include "ftx/demod.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <numeric>
#include <stdexcept>

#include "numeric.h"

namespace ftx::demod {

namespace {

// EPS kommt auf jeden Ton: im Nenner der Sync-Bewertung also n_tones*EPS.
// Ein völlig stilles Symbol (digitale Nullen, aufgefüllter Slotrest)
// bewertet sich damit wie Rauschen, -ln(n_tones), statt mit 0 = perfektem
// Sync. Sonst hält der Decoder Stille für Costas-Blöcke, und OSD erfindet
// mit den ausgelöschten Bits Meldungen.
constexpr double EPS = 1e-12;

//! Eine FFT-Instanz je Länge und Faden; die Pläne sind teuer anzulegen.
const num::ComplexFft& complex_fft(size_t n) {
    thread_local std::map<size_t, num::ComplexFft> cache;
    auto it = cache.find(n);
    if (it == cache.end()) it = cache.emplace(n, num::ComplexFft(n)).first;
    return it->second;
}

//! Mischschwingung exp(-2 pi i f k / rate) für ein Symbol -- wie numpy:
//! Imaginärteil ((-2 pi f) k) / rate.
void mixer(double freq_hz, int block, int sample_rate, std::vector<cplx>& out) {
    out.resize(block);
    const double w = -2.0 * M_PI * freq_hz;
    for (int k = 0; k < block; ++k) {
        const double ph = (w * k) / sample_rate;
        out[k] = cplx(std::cos(ph), std::sin(ph));
    }
}

//! Sample an Index idx, außerhalb des Felds null.
inline double sample_at(const std::vector<double>& s, long idx) {
    return (idx >= 0 && idx < static_cast<long>(s.size())) ? s[idx] : 0.0;
}

//! Tonamplituden eines Symbols: mischen, FFT, die ersten n_tones Bins.
void symbol_fft(const std::vector<double>& samples, long base, int block, const std::vector<cplx>& mix,
                int n_tones, std::vector<cplx>& work, cplx* out) {
    work.resize(block);
    for (int k = 0; k < block; ++k) {
        const double x = sample_at(samples, base + k);
        // numpy: float * complex -> Multiplikation mit (x + 0i)
        work[k] = cplx(x * mix[k].real() - 0.0 * mix[k].imag(), x * mix[k].imag() + 0.0 * mix[k].real());
    }
    complex_fft(block).forward(work.data());
    for (int t = 0; t < n_tones; ++t) out[t] = work[t];
}

//! Sync-Güte für mehrere Zeit/Frequenz-Paare (Port von _score_grid).
std::vector<double> score_grid(const std::vector<double>& samples, const Mode& mode,
                               const std::vector<double>& starts, const std::vector<double>& freqs,
                               int sample_rate, const std::vector<std::pair<int, int>>& sync) {
    const int block = mode.block_size(sample_rate);
    const int nt = mode.n_tones;
    const size_t n_sym = sync.size();
    std::vector<double> scores(starts.size());
    std::vector<cplx> mix, work, amps(nt);
    std::vector<double> diff(n_sym);
    double last_freq = std::nan("");
    for (size_t c = 0; c < starts.size(); ++c) {
        if (!(freqs[c] == last_freq)) {
            mixer(freqs[c], block, sample_rate, mix);
            last_freq = freqs[c];
        }
        const long base0 = static_cast<long>(std::nearbyint(starts[c]));
        for (size_t s = 0; s < n_sym; ++s) {
            const auto [sym, tone] = sync[s];
            symbol_fft(samples, base0 + static_cast<long>(sym) * block, block, mix, nt, work, amps.data());
            double power[8] = {};
            for (int t = 0; t < nt; ++t) power[t] = amps[t].real() * amps[t].real() + amps[t].imag() * amps[t].imag();
            const double hit = std::log(power[tone] + EPS);
            const double total = std::log(num::pairwise_sum(power, nt) + nt * EPS);
            diff[s] = hit - total;
        }
        scores[c] = num::pairwise_sum(diff.data(), static_cast<std::ptrdiff_t>(n_sym)) / static_cast<double>(n_sym);
    }
    return scores;
}

//! np.linspace(a, b, 9)
std::vector<double> linspace9(double a, double b) {
    std::vector<double> out(9);
    const double step = (b - a) / 8.0;
    for (int i = 0; i < 9; ++i) out[i] = a + i * step;
    out[8] = b;
    return out;
}

double median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    const size_t n = v.size();
    const size_t mid = n / 2;
    std::nth_element(v.begin(), v.begin() + mid, v.end());
    const double hi = v[mid];
    if (n % 2) return hi;
    const double lo = *std::max_element(v.begin(), v.begin() + mid);
    // numpy: mean der beiden mittleren Werte
    return (lo + hi) / 2.0;
}

}  // namespace

Waterfall waterfall(const std::vector<double>& samples, const Mode& mode, int sample_rate, int time_osr,
                    int freq_osr) {
    const int block = mode.block_size(sample_rate);
    const int step = block / time_osr;
    const int nfft = block * freq_osr;
    const long n_steps = (static_cast<long>(samples.size()) - block) / step + 1;
    if (n_steps < static_cast<long>(mode.n_symbols) * time_osr) {
        throw std::invalid_argument("Signal ist zu kurz für " + mode.name);
    }
    // np.hanning(block + 1)[:block], genau wie numpy gerechnet:
    // n = arange(1-M, M, 2); 0.5 + 0.5*cos(pi*n/(M-1))
    std::vector<double> window(block);
    const double m = block + 1.0;
    for (int i = 0; i < block; ++i) {
        const double n = (1.0 - m) + 2.0 * i;
        window[i] = 0.5 + 0.5 * std::cos(M_PI * n / (m - 1.0));
    }

    Waterfall wf;
    wf.n_steps = static_cast<int>(n_steps);
    wf.n_bins = nfft / 2 + 1;
    wf.time_osr = time_osr;
    wf.freq_osr = freq_osr;
    wf.bin_hz = static_cast<double>(sample_rate) / nfft;
    wf.step_sec = static_cast<double>(step) / sample_rate;
    wf.power.resize(static_cast<size_t>(wf.n_steps) * wf.n_bins);

    num::RealFft fft(nfft);
    std::vector<double> frame(nfft);
    std::vector<cplx> spec(wf.n_bins);
    for (int t = 0; t < wf.n_steps; ++t) {
        std::fill(frame.begin(), frame.end(), 0.0);
        const size_t off = static_cast<size_t>(t) * step;
        for (int k = 0; k < block; ++k) frame[k] = samples[off + k] * window[k];
        fft.forward(frame.data(), spec.data());
        double* row = &wf.power[static_cast<size_t>(t) * wf.n_bins];
        for (int f = 0; f < wf.n_bins; ++f) row[f] = spec[f].real() * spec[f].real() + spec[f].imag() * spec[f].imag();
    }
    return wf;
}

std::vector<Candidate> find_candidates(const Waterfall& wf, const Mode& mode, int max_candidates,
                                       double min_freq, double max_freq, double min_score, double min_level) {
    const int fo = wf.freq_osr, to = wf.time_osr;
    const int span = (mode.n_tones - 1) * fo;
    const int n_freq = wf.n_bins - span;
    const int n_time = wf.n_steps - (mode.n_symbols - 1) * to;
    if (n_freq <= 0 || n_time <= 0) return {};

    // log_p, total (Summe über den Tonfächer, beginnend bei 0 wie sum()).
    const int nb = wf.n_bins;
    std::vector<double> log_p(wf.power.size());
    for (size_t i = 0; i < wf.power.size(); ++i) log_p[i] = std::log(wf.power[i] + EPS);
    std::vector<double> total(static_cast<size_t>(wf.n_steps) * n_freq, 0.0);
    for (int t = 0; t < wf.n_steps; ++t) {
        for (int f = 0; f < n_freq; ++f) {
            double s = 0.0;
            for (int tone = 0; tone < mode.n_tones; ++tone) s += wf.power[static_cast<size_t>(t) * nb + tone * fo + f];
            total[static_cast<size_t>(t) * n_freq + f] = s;
        }
    }
    std::vector<double> log_total(total.size());
    for (size_t i = 0; i < total.size(); ++i) log_total[i] = std::log(total[i] + mode.n_tones * EPS);

    std::vector<double> score(static_cast<size_t>(n_time) * n_freq, 0.0);
    std::vector<double> level(score.size(), 0.0);
    const auto entries = mode.sync_tones();
    for (const auto& [sym, tone] : entries) {
        const int k = sym * to;
        for (int t = 0; t < n_time; ++t) {
            const double* lp = &log_p[static_cast<size_t>(k + t) * nb + tone * fo];
            const double* lt = &log_total[static_cast<size_t>(k + t) * n_freq];
            const double* tt = &total[static_cast<size_t>(k + t) * n_freq];
            double* sc = &score[static_cast<size_t>(t) * n_freq];
            double* lv = &level[static_cast<size_t>(t) * n_freq];
            for (int f = 0; f < n_freq; ++f) {
                sc[f] += lp[f];
                sc[f] -= lt[f];
                lv[f] += tt[f];
            }
        }
    }
    const double ne = static_cast<double>(entries.size());
    for (size_t i = 0; i < score.size(); ++i) {
        score[i] /= ne;
        level[i] /= ne;
    }

    const int lo = std::max(0, static_cast<int>(std::ceil(min_freq / wf.bin_hz)));
    const int hi = std::min(n_freq, static_cast<int>(std::floor((max_freq - mode.bandwidth()) / wf.bin_hz)) + 1);
    if (hi <= lo) return {};
    const int w = hi - lo;

    const double reference = total.empty() ? 0.0 : median(total);
    auto view = [&](int t, int f) { return score[static_cast<size_t>(t) * n_freq + lo + f]; };

    struct Peak {
        int t, f;
        double v;
    };
    std::vector<Peak> peaks;
    for (int t = 0; t < n_time; ++t) {
        for (int f = 0; f < w; ++f) {
            const double v = view(t, f);
            // Lokales Maximum im 3x3-Fenster, Ränder wiederholt (mode="nearest").
            double mx = v;
            for (int dt = -1; dt <= 1; ++dt) {
                const int tt = std::clamp(t + dt, 0, n_time - 1);
                for (int df = -1; df <= 1; ++df) {
                    const int ff = std::clamp(f + df, 0, w - 1);
                    mx = std::max(mx, view(tt, ff));
                }
            }
            if (v != mx || !(v > min_score)) continue;
            if (reference > 0.0 && !(level[static_cast<size_t>(t) * n_freq + lo + f] > min_level * reference)) continue;
            peaks.push_back({t, f, v});
        }
    }
    // np.argsort(values)[::-1]: absteigend.
    std::vector<size_t> order(peaks.size());
    std::iota(order.begin(), order.end(), 0);
    std::stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) { return peaks[a].v < peaks[b].v; });
    std::reverse(order.begin(), order.end());
    if (static_cast<int>(order.size()) > max_candidates) order.resize(max_candidates);

    std::vector<Candidate> out;
    out.reserve(order.size());
    for (size_t i : order) {
        out.push_back({peaks[i].t * wf.step_sec, (peaks[i].f + lo) * wf.bin_hz, peaks[i].v});
    }
    return out;
}

std::vector<cplx> symbol_amplitudes(const std::vector<double>& samples, const Mode& mode, double start_sample,
                                    double freq_hz, int sample_rate, const std::vector<int>& symbols) {
    const int block = mode.block_size(sample_rate);
    std::vector<int> syms = symbols;
    if (syms.empty()) {
        syms.resize(mode.n_symbols);
        std::iota(syms.begin(), syms.end(), 0);
    }
    std::vector<cplx> mix, work;
    mixer(freq_hz, block, sample_rate, mix);
    const long start = static_cast<long>(std::nearbyint(start_sample));
    std::vector<cplx> out(syms.size() * mode.n_tones);
    for (size_t i = 0; i < syms.size(); ++i) {
        symbol_fft(samples, start + static_cast<long>(syms[i]) * block, block, mix, mode.n_tones, work,
                   &out[i * mode.n_tones]);
    }
    return out;
}

Refined refine(const std::vector<double>& samples, const Mode& mode, const Candidate& cand, int sample_rate,
               int passes) {
    const int block = mode.block_size(sample_rate);
    const auto sync = mode.sync_tones();

    double start = cand.time_sec * sample_rate;
    double freq = cand.freq_hz;
    double best = score_grid(samples, mode, {start}, {freq}, sample_rate, sync)[0];

    double df = mode.tone_spacing() / 2.0;
    double dt = block / 2.0;
    for (int p = 0; p < passes; ++p) {
        auto trial = linspace9(freq - df, freq + df);
        auto values = score_grid(samples, mode, std::vector<double>(9, start), trial, sample_rate, sync);
        int k = static_cast<int>(std::max_element(values.begin(), values.end()) - values.begin());
        if (values[k] > best) {
            best = values[k];
            freq = trial[k];
        }
        trial = linspace9(start - dt, start + dt);
        values = score_grid(samples, mode, trial, std::vector<double>(9, freq), sample_rate, sync);
        k = static_cast<int>(std::max_element(values.begin(), values.end()) - values.begin());
        if (values[k] > best) {
            best = values[k];
            start = trial[k];
        }
        df /= 3.0;
        dt /= 3.0;
    }
    return {start, freq, best};
}

// --- Schneller Weg -------------------------------------------------------------

namespace {

//! Kleinste Zahl >= n der Form 2^a 3^b 5^c (günstig für die FFT).
int next_smooth(int n) {
    for (int m = std::max(n, 1);; ++m) {
        int r = m;
        for (int p : {2, 3, 5}) {
            while (r % p == 0) r /= p;
        }
        if (r == 1) return m;
    }
}

//! Samples je Symbol im Basisband.
constexpr int SUB = 32;

//! Tonamplituden auf dem Basisband für eine Frequenz relativ zur Mitte.
class ToneBank {
public:
    ToneBank(const Mode& mode, double rate2) : nt_(mode.n_tones), rate2_(rate2), tw_(nt_ * SUB) {}

    void tune(double rel_hz) {
        if (rel_hz == rel_) return;
        rel_ = rel_hz;
        for (int t = 0; t < nt_; ++t) {
            for (int j = 0; j < SUB; ++j) {
                // exp(-2 pi i (rel + t*spacing) j / rate2), spacing = rate2 / SUB
                const double ph = -2.0 * M_PI * (rel_hz * j / rate2_ + static_cast<double>(t * j) / SUB);
                tw_[t * SUB + j] = cplx(std::cos(ph), std::sin(ph));
            }
        }
    }

    void amplitudes(const std::vector<cplx>& z, int n_valid, long base, cplx* out) const {
        cplx seg[SUB];
        for (int j = 0; j < SUB; ++j) {
            const long i = base + j;
            seg[j] = (i >= 0 && i < n_valid) ? z[i] : cplx(0.0, 0.0);
        }
        for (int t = 0; t < nt_; ++t) {
            double re = 0.0, im = 0.0;
            const cplx* w = &tw_[t * SUB];
            for (int j = 0; j < SUB; ++j) {
                re += seg[j].real() * w[j].real() - seg[j].imag() * w[j].imag();
                im += seg[j].real() * w[j].imag() + seg[j].imag() * w[j].real();
            }
            out[t] = cplx(re, im);
        }
    }

private:
    int nt_;
    double rate2_;
    double rel_ = std::nan("");
    std::vector<cplx> tw_;
};

double score_fast(const std::vector<cplx>& z, int n_valid, int decim, ToneBank& bank, double center,
                  const Mode& mode, double start, double freq, const std::vector<std::pair<int, int>>& sync) {
    bank.tune(freq - center);
    const long s0 = static_cast<long>(std::nearbyint(start / decim));
    const int nt = mode.n_tones;
    double diff[32];
    cplx amps[8];
    for (size_t s = 0; s < sync.size(); ++s) {
        const auto [sym, tone] = sync[s];
        bank.amplitudes(z, n_valid, s0 + static_cast<long>(sym) * SUB, amps);
        double power[8] = {};
        for (int t = 0; t < nt; ++t) power[t] = amps[t].real() * amps[t].real() + amps[t].imag() * amps[t].imag();
        diff[s] = std::log(power[tone] + EPS) - std::log(num::pairwise_sum(power, nt) + nt * EPS);
    }
    const auto n = static_cast<std::ptrdiff_t>(sync.size());
    return num::pairwise_sum(diff, n) / static_cast<double>(n);
}

}  // namespace

BasebandSource::BasebandSource(const std::vector<double>& samples, const Mode& mode, int sample_rate)
    : mode_(mode), sample_rate_(sample_rate) {
    const int block = mode.block_size(sample_rate);
    if (block % SUB) throw std::invalid_argument("Symbollänge ist kein Vielfaches von 32");
    decim_ = block / SUB;
    const int len = static_cast<int>(samples.size());
    n_valid_ = (len + decim_ - 1) / decim_;
    // Reserve hinter dem Signal, damit das zyklische Basisband nicht umläuft.
    n2_ = next_smooth(n_valid_ + 4 * SUB);
    n1_ = n2_ * decim_;
    rate2_ = static_cast<double>(sample_rate) / decim_;

    std::vector<double> padded(n1_, 0.0);
    std::copy(samples.begin(), samples.end(), padded.begin());
    spectrum_.resize(n1_ / 2 + 1);
    num::RealFft fft(n1_);
    fft.forward(padded.data(), spectrum_.data());
}

std::vector<cplx> BasebandSource::extract(double f0, double& center) const {
    const double df1 = static_cast<double>(sample_rate_) / n1_;
    const double baud = mode_.tone_spacing();
    const int i0 = static_cast<int>(std::lround(f0 / df1));
    const int ib = std::max(1, static_cast<int>(std::lround((f0 - 1.5 * baud) / df1)));
    const int it = std::min(static_cast<int>(std::lround((f0 + (mode_.n_tones + 0.5) * baud) / df1)), n1_ / 2);
    const int wt = std::max(1, static_cast<int>(std::lround(baud / df1)));  // Flankenbreite: ein Ton
    center = i0 * df1;

    std::vector<cplx> z(n2_, cplx(0.0, 0.0));
    const double scale = 1.0 / n2_;  // Amplituden wie beim exakten Weg (1920er-FFT)
    for (int k = ib; k <= it; ++k) {
        double w = scale;
        if (k - ib < wt) w *= 0.5 * (1.0 - std::cos(M_PI * (k - ib) / wt));
        if (it - k < wt) w *= 0.5 * (1.0 - std::cos(M_PI * (it - k) / wt));
        const int idx = ((k - i0) % n2_ + n2_) % n2_;
        z[idx] = spectrum_[k] * w;
    }
    complex_fft(n2_).backward(z.data());
    return z;
}

Refined refine_fast(const BasebandSource& src, const std::vector<cplx>& z, double center, const Mode& mode,
                    const Candidate& cand, int sample_rate, int passes) {
    const int block = mode.block_size(sample_rate);
    const auto sync = mode.sync_tones();
    ToneBank bank(mode, src.rate());
    auto score = [&](double start, double freq) {
        return score_fast(z, src.valid(), src.decim(), bank, center, mode, start, freq, sync);
    };

    double start = cand.time_sec * sample_rate;
    double freq = cand.freq_hz;
    double best = score(start, freq);

    double df = mode.tone_spacing() / 2.0;
    double dt = block / 2.0;
    for (int p = 0; p < passes; ++p) {
        auto trial = linspace9(freq - df, freq + df);
        double vbest = -INFINITY;
        int k = 0;
        for (int i = 0; i < 9; ++i) {
            const double v = score(start, trial[i]);
            if (v > vbest) {
                vbest = v;
                k = i;
            }
        }
        if (vbest > best) {
            best = vbest;
            freq = trial[k];
        }
        trial = linspace9(start - dt, start + dt);
        vbest = -INFINITY;
        k = 0;
        for (int i = 0; i < 9; ++i) {
            const double v = score(trial[i], freq);
            if (v > vbest) {
                vbest = v;
                k = i;
            }
        }
        if (vbest > best) {
            best = vbest;
            start = trial[k];
        }
        df /= 3.0;
        dt /= 3.0;
    }
    return {start, freq, best};
}

std::vector<cplx> symbol_amplitudes_fast(const BasebandSource& src, const std::vector<cplx>& z, double center,
                                         const Mode& mode, double start_sample, double freq_hz) {
    ToneBank bank(mode, src.rate());
    bank.tune(freq_hz - center);
    const long s0 = static_cast<long>(std::nearbyint(start_sample / src.decim()));
    std::vector<cplx> out(static_cast<size_t>(mode.n_symbols) * mode.n_tones);
    for (int sym = 0; sym < mode.n_symbols; ++sym) {
        bank.amplitudes(z, src.valid(), s0 + static_cast<long>(sym) * SUB, &out[static_cast<size_t>(sym) * mode.n_tones]);
    }
    return out;
}

ldpc::Llr174 soft_bits(const std::vector<cplx>& amps, const Mode& mode) {
    const int nt = mode.n_tones;
    const int bps = mode.bits_per_symbol();
    ldpc::Llr174 llr{};
    int pos = 0;
    for (int sym : mode.data_symbols) {
        const cplx* a = &amps[static_cast<size_t>(sym) * nt];
        double metric[8];
        for (int v = 0; v < nt; ++v) {
            const cplx c = a[mode.gray_map[v]];
            metric[v] = std::sqrt(c.real() * c.real() + c.imag() * c.imag());
        }
        for (int j = 0; j < bps && pos < N_BITS; ++j) {
            double max0 = -INFINITY, max1 = -INFINITY;
            for (int v = 0; v < nt; ++v) {
                if ((v >> (bps - 1 - j)) & 1) max1 = std::max(max1, metric[v]);
                else max0 = std::max(max0, metric[v]);
            }
            llr[pos++] = max0 - max1;
        }
    }
    return llr;
}

ldpc::Llr174 normalize_llr(const ldpc::Llr174& llr, double target_var) {
    const std::vector<double> v(llr.begin(), llr.end());
    const double var = num::var(v);
    if (var <= 0.0) return llr;
    const double scale = std::sqrt(target_var / var);
    ldpc::Llr174 out;
    for (int i = 0; i < N_BITS; ++i) out[i] = llr[i] * scale;
    return out;
}

}  // namespace ftx::demod
