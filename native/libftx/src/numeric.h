// Interne Rechenhilfen: FFT (pocketfft) und Summation wie in numpy.
//
// numpy summiert entlang einer zusammenhängenden Achse *paarweise* (acht
// Teilsummen, ab 128 Werten rekursiv halbiert). Wer dieselben Mittelwerte
// und Streuungen wie die Python-Referenz haben will, muss genauso addieren.

#pragma once

#include <cmath>
#include <complex>
#include <cstddef>
#include <vector>

#include "pocketfft_hdronly.h"

namespace ftx::num {

using cplx = std::complex<double>;

//! numpy pairwise_sum (umath/loops_utils.h), Schrittweite stride.
inline double pairwise_sum(const double* a, std::ptrdiff_t n, std::ptrdiff_t stride = 1) {
    if (n < 8) {
        double res = 0.0;
        for (std::ptrdiff_t i = 0; i < n; ++i) res += a[i * stride];
        return res;
    }
    if (n <= 128) {
        double r[8];
        for (int j = 0; j < 8; ++j) r[j] = a[j * stride];
        std::ptrdiff_t i;
        for (i = 8; i < n - (n % 8); i += 8) {
            for (int j = 0; j < 8; ++j) r[j] += a[(i + j) * stride];
        }
        double res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        for (; i < n; ++i) res += a[i * stride];
        return res;
    }
    std::ptrdiff_t n2 = n / 2;
    n2 -= n2 % 8;
    return pairwise_sum(a, n2, stride) + pairwise_sum(a + n2 * stride, n - n2, stride);
}

inline double mean(const std::vector<double>& v) {
    return pairwise_sum(v.data(), static_cast<std::ptrdiff_t>(v.size())) / static_cast<double>(v.size());
}

//! np.var (ddof = 0).
inline double var(const std::vector<double>& v) {
    const double m = mean(v);
    std::vector<double> sq(v.size());
    for (size_t i = 0; i < v.size(); ++i) {
        const double d = v[i] - m;
        sq[i] = d * d;
    }
    return pairwise_sum(sq.data(), static_cast<std::ptrdiff_t>(sq.size())) / static_cast<double>(v.size());
}

//! Python round() für Gleitkommazahlen auf ganze Zahlen: gerade bei Gleichstand.
inline double round_half_even(double x) { return std::nearbyint(x); }

//! Python round(x, ndigits): auf den exakten Binärwert dezimal gerundet.
double round_digits(double x, int ndigits);

//! Komplexe FFT fester Länge; der Plan wird einmal erstellt und wiederverwendet.
class ComplexFft {
public:
    explicit ComplexFft(size_t n) : n_(n), plan_(n) {}
    size_t size() const { return n_; }
    //! Vorwärtstransformation an Ort und Stelle (wie np.fft.fft).
    void forward(cplx* data) const {
        plan_.exec(reinterpret_cast<pocketfft::detail::cmplx<double>*>(data), 1.0, true);
    }
    //! Rücktransformation, nicht normiert (wie n * np.fft.ifft).
    void backward(cplx* data) const {
        plan_.exec(reinterpret_cast<pocketfft::detail::cmplx<double>*>(data), 1.0, false);
    }

private:
    size_t n_;
    pocketfft::detail::pocketfft_c<double> plan_;
};

//! Reelle FFT fester Länge (wie np.fft.rfft mit n = size).
class RealFft {
public:
    explicit RealFft(size_t n) : n_(n), plan_(n), buf_(n) {}
    size_t size() const { return n_; }
    //! in: n Werte (werden überschrieben); out: n/2+1 komplexe Werte.
    void forward(double* in, cplx* out) const;

private:
    size_t n_;
    pocketfft::detail::pocketfft_r<double> plan_;
    mutable std::vector<double> buf_;
};

}  // namespace ftx::num
