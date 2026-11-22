// Interne Rechenhilfen (siehe numeric.h).

#include "numeric.h"

#include <cstdio>
#include <cstdlib>

namespace ftx::num {

double round_digits(double x, int ndigits) {
    // printf rundet den exakten Binärwert korrekt (bei exaktem Gleichstand
    // zur geraden Ziffer) -- dasselbe Ergebnis wie Pythons round(x, n).
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.*f", ndigits, x);
    return std::strtod(buf, nullptr);
}

void RealFft::forward(double* in, cplx* out) const {
    std::copy(in, in + n_, buf_.begin());
    plan_.exec(buf_.data(), 1.0, true);
    // FFTPACK-Halbkomplexformat: r0, r1, i1, r2, i2, ... [, r(n/2)]
    out[0] = cplx(buf_[0], 0.0);
    size_t k = 1;
    for (; 2 * k < n_; ++k) out[k] = cplx(buf_[2 * k - 1], buf_[2 * k]);
    if (n_ % 2 == 0) out[n_ / 2] = cplx(buf_[n_ - 1], 0.0);
}

}  // namespace ftx::num
