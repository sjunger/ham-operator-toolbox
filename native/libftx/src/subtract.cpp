// Signalsubtraktion (Port von ftx/subtract.py).

#include "ftx/subtract.h"

#include <algorithm>
#include <cmath>
#include <complex>

#include "ftx/encoder.h"

namespace ftx::subtract {

namespace {

using cplx = std::complex<double>;

//! Gleitender Mittelwert über width Samples, über die Summenfolge. An den
//! Rändern wird über die tatsächlich vorhandenen Werte gemittelt.
std::vector<cplx> boxcar(const std::vector<cplx>& values, int width) {
    width = std::max(1, width);
    const long n = static_cast<long>(values.size());
    std::vector<cplx> cumulative(n + 1);
    cumulative[0] = cplx(0.0, 0.0);
    for (long i = 0; i < n; ++i) {
        cumulative[i + 1] = cplx(cumulative[i].real() + values[i].real(), cumulative[i].imag() + values[i].imag());
    }
    const long half = width / 2;
    std::vector<cplx> out(n);
    for (long i = 0; i < n; ++i) {
        const long lo = std::clamp(i - half, 0L, n);
        const long hi = std::clamp(i - half + width, 0L, n);
        const cplx d(cumulative[hi].real() - cumulative[lo].real(), cumulative[hi].imag() - cumulative[lo].imag());
        // numpy teilt komplex durch (m + 0i) über den Kehrwert: x * (1/m)
        const double scl = 1.0 / static_cast<double>(std::max(hi - lo, 1L));
        out[i] = cplx(d.real() * scl, d.imag() * scl);
    }
    return out;
}

}  // namespace

void subtract(std::vector<double>& samples, const Mode& mode, double start_sample, double freq_hz,
              const std::vector<int>& tones, int sample_rate, double smooth_symbols) {
    subtract_reference(samples, mode, start_sample, encoder::analytic_reference(tones, mode, freq_hz, sample_rate),
                       sample_rate, smooth_symbols);
}

void subtract_reference(std::vector<double>& samples, const Mode& mode, double start_sample,
                        const std::vector<cplx>& reference, int sample_rate, double smooth_symbols) {
    const int block = mode.block_size(sample_rate);
    const long start = static_cast<long>(std::nearbyint(start_sample));
    const long length = static_cast<long>(mode.n_symbols) * block;
    const long lo = std::max(0L, start);
    const long hi = std::min(static_cast<long>(samples.size()), start + length);
    if (hi - lo < block) return;

    std::vector<cplx> mixed(hi - lo);
    for (long i = lo; i < hi; ++i) {
        const cplx r = reference[i - start];
        // x * conj(r), x als (x + 0i)
        const double x = samples[i];
        const double cr = r.real(), ci = -r.imag();
        mixed[i - lo] = cplx(x * cr - 0.0 * ci, x * ci + 0.0 * cr);
    }
    const auto smooth = boxcar(mixed, static_cast<int>(std::nearbyint(smooth_symbols * block)));
    for (long i = lo; i < hi; ++i) {
        const cplx g(2.0 * smooth[i - lo].real() - 0.0 * smooth[i - lo].imag(),
                     2.0 * smooth[i - lo].imag() + 0.0 * smooth[i - lo].real());
        const cplx r = reference[i - start];
        const double est = g.real() * r.real() - g.imag() * r.imag();
        samples[i] -= est;
    }
}

double align_start(const std::vector<double>& samples, const Mode& mode, double start_sample,
                   const std::vector<cplx>& reference, int span, int sample_rate) {
    const int block = mode.block_size(sample_rate);
    const long n = static_cast<long>(samples.size());
    const long length = static_cast<long>(reference.size());
    const long s0 = static_cast<long>(std::nearbyint(start_sample));

    // Ausschnitt und Referenz in einfacher Genauigkeit, Real- und Imaginärteil
    // getrennt; außerhalb des Signals Nullen. So kommt die innere Schleife
    // ohne Bereichsprüfung aus und lässt sich vektorisieren.
    const long base = s0 - span;
    std::vector<float> x(static_cast<size_t>(length + 2 * span), 0.0f);
    for (long i = 0; i < static_cast<long>(x.size()); ++i) {
        const long j = base + i;
        if (j >= 0 && j < n) x[i] = static_cast<float>(samples[j]);
    }
    std::vector<float> rr(length), ri(length);
    for (long i = 0; i < length; ++i) {
        rr[i] = static_cast<float>(reference[i].real());
        ri[i] = static_cast<float>(reference[i].imag());
    }

    // Summe über die Symbole von |sum x * conj(r)|^2: je Symbol kohärent,
    // damit langsame Phasen- und Amplitudenänderungen nicht stören
    constexpr int LANES = 8;
    auto metric = [&](long s) {
        const float* xs = x.data() + (s - base);
        double total = 0.0;
        for (long k = 0; k < length; k += block) {
            const long end = std::min(k + block, length);
            float ar[LANES] = {}, ai[LANES] = {};
            long i = k;
            for (; i + LANES <= end; i += LANES) {
                for (int l = 0; l < LANES; ++l) {
                    ar[l] += xs[i + l] * rr[i + l];
                    ai[l] += xs[i + l] * ri[i + l];
                }
            }
            double re = 0.0, im = 0.0;
            for (int l = 0; l < LANES; ++l) {
                re += ar[l];
                im += ai[l];
            }
            for (; i < end; ++i) {
                re += xs[i] * rr[i];
                im += xs[i] * ri[i];
            }
            total += re * re + im * im;
        }
        return total;
    };

    // In drei Stufen enger werdend um das bisher beste Ergebnis
    long best = s0;
    double best_v = metric(s0);
    long half = span;
    for (const long step : {std::max(1L, static_cast<long>(span) / 4), 4L, 1L}) {
        const long center = best;
        for (long d = -half; d <= half; d += step) {
            const long s = center + d;
            if (d == 0 || s < s0 - span || s > s0 + span) continue;
            const double v = metric(s);
            if (v > best_v) {
                best_v = v;
                best = s;
            }
        }
        half = step;
    }
    return static_cast<double>(best);
}

}  // namespace ftx::subtract
