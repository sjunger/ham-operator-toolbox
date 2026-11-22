// Audio einlesen und schreiben (Port von ftx/audio.py).

#include "ftx/audio.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <numeric>
#include <stdexcept>

#include "ftx/protocol.h"
#include "numeric.h"

namespace ftx::audio {

namespace {

uint32_t le32(const unsigned char* p) { return p[0] | (p[1] << 8) | (p[2] << 16) | (static_cast<uint32_t>(p[3]) << 24); }
uint16_t le16(const unsigned char* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }

//! np.sinc: sin(pi x) / (pi x), mit x = 0 durch 1e-20 ersetzt.
double np_sinc(double x) {
    const double y = M_PI * (x == 0.0 ? 1.0e-20 : x);
    return std::sin(y) / y;
}

//! Modifizierte Bessel-Funktion I0 als Reihe (libc++ von Apple kennt std::cyl_bessel_i nicht).
double bessel_i0(double x) {
    double summe = 1.0, glied = 1.0;
    const double q = x * x / 4.0;
    for (int k = 1; k < 200; ++k) {
        glied *= q / (static_cast<double>(k) * k);
        summe += glied;
        if (glied < summe * 1e-17) break;
    }
    return summe;
}

//! scipy.signal.firwin(numtaps, cutoff, window=("kaiser", beta)), Tiefpass.
std::vector<double> firwin_kaiser(int numtaps, double cutoff, double beta) {
    const double alpha = 0.5 * (numtaps - 1);
    std::vector<double> h(numtaps);
    const double i0beta = bessel_i0(beta);
    for (int n = 0; n < numtaps; ++n) {
        const double m = n - alpha;
        h[n] = cutoff * np_sinc(cutoff * m);
        // scipy.signal.windows.kaiser, symmetrisch
        const double r = (n - alpha) / alpha;
        h[n] *= bessel_i0(beta * std::sqrt(1.0 - r * r)) / i0beta;
    }
    const double s = num::pairwise_sum(h.data(), numtaps);
    for (double& v : h) v /= s;
    return h;
}

long output_len(long len_h, long in_len, long up, long down) {
    const long in_len_copy = in_len + (len_h + ((-len_h % up) + up) % up) / up - 1;
    const long nt = in_len_copy * up;
    long need = nt / down;
    if (nt % down > 0) ++need;
    return need;
}

}  // namespace

WavData read_wav(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("Datei nicht lesbar: " + path);
    std::vector<unsigned char> buf((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (buf.size() < 12 || std::memcmp(buf.data(), "RIFF", 4) || std::memcmp(buf.data() + 8, "WAVE", 4)) {
        throw std::runtime_error("keine WAV-Datei: " + path);
    }
    int format = 0, channels = 0, rate = 0, bits = 0;
    const unsigned char* data = nullptr;
    size_t data_len = 0;
    size_t pos = 12;
    while (pos + 8 <= buf.size()) {
        const uint32_t len = le32(&buf[pos + 4]);
        const unsigned char* body = &buf[pos + 8];
        const size_t avail = std::min<size_t>(len, buf.size() - pos - 8);
        if (!std::memcmp(&buf[pos], "fmt ", 4) && avail >= 16) {
            format = le16(body);
            channels = le16(body + 2);
            rate = static_cast<int>(le32(body + 4));
            bits = le16(body + 14);
            if (format == 0xFFFE && avail >= 26) format = le16(body + 24);  // WAVE_FORMAT_EXTENSIBLE
        } else if (!std::memcmp(&buf[pos], "data", 4)) {
            data = body;
            data_len = avail;
        }
        pos += 8 + len + (len & 1);
    }
    if (!data || channels <= 0 || rate <= 0) throw std::runtime_error("WAV-Datei unvollständig: " + path);

    const int width = bits / 8;
    const size_t frames = data_len / (static_cast<size_t>(width) * channels);
    WavData out;
    out.sample_rate = rate;
    out.samples.assign(frames, 0.0);
    for (size_t f = 0; f < frames; ++f) {
        double sum = 0.0;
        for (int c = 0; c < channels; ++c) {
            const unsigned char* p = data + (f * channels + c) * width;
            double v;
            if (format == 3 && width == 4) {
                float fv;
                std::memcpy(&fv, p, 4);
                v = fv;
            } else if (format == 1 && width == 1) {
                v = (p[0] - 128.0) / 128.0;
            } else if (format == 1 && width == 2) {
                v = static_cast<int16_t>(le16(p)) / 32768.0;
            } else if (format == 1 && width == 3) {
                int32_t x = p[0] | (p[1] << 8) | (p[2] << 16);
                if (x & 0x800000) x -= 0x1000000;
                v = x / 8388608.0;
            } else if (format == 1 && width == 4) {
                v = static_cast<int32_t>(le32(p)) / 2147483648.0;
            } else {
                throw std::runtime_error("WAV-Format wird nicht unterstützt: " + path);
            }
            sum += v;
        }
        out.samples[f] = channels > 1 ? sum / channels : sum;
    }
    return out;
}

void write_wav(const std::string& path, const std::vector<double>& samples, int sample_rate) {
    std::ofstream out(path, std::ios::binary);
    if (!out) throw std::runtime_error("Datei nicht schreibbar: " + path);
    auto w32 = [&](uint32_t v) { out.put(v & 255).put((v >> 8) & 255).put((v >> 16) & 255).put((v >> 24) & 255); };
    auto w16 = [&](uint16_t v) { out.put(v & 255).put((v >> 8) & 255); };
    const uint32_t data_len = static_cast<uint32_t>(samples.size() * 2);
    out.write("RIFF", 4);
    w32(36 + data_len);
    out.write("WAVEfmt ", 8);
    w32(16);
    w16(1);
    w16(1);
    w32(static_cast<uint32_t>(sample_rate));
    w32(static_cast<uint32_t>(sample_rate * 2));
    w16(2);
    w16(16);
    out.write("data", 4);
    w32(data_len);
    for (double s : samples) {
        const double c = std::clamp(s, -1.0, 1.0);
        w16(static_cast<uint16_t>(static_cast<int16_t>(std::nearbyint(c * 32767.0))));
    }
}

std::vector<double> resample_poly(const std::vector<double>& x, int up, int down) {
    const int g = std::gcd(up, down);
    up /= g;
    down /= g;
    if (up == 1 && down == 1) return x;
    const long n_in = static_cast<long>(x.size());
    long n_out = n_in * up;
    n_out = n_out / down + (n_out % down ? 1 : 0);

    const int max_rate = std::max(up, down);
    const int half_len = 10 * max_rate;
    std::vector<double> h = firwin_kaiser(2 * half_len + 1, 1.0 / max_rate, 5.0);
    for (double& v : h) v *= up;

    const long n_pre_pad = down - half_len % down;
    long n_post_pad = 0;
    const long n_pre_remove = (half_len + n_pre_pad) / down;
    while (output_len(static_cast<long>(h.size()) + n_pre_pad + n_post_pad, n_in, up, down) < n_out + n_pre_remove) {
        ++n_post_pad;
    }
    std::vector<double> hp(n_pre_pad, 0.0);
    hp.insert(hp.end(), h.begin(), h.end());
    hp.insert(hp.end(), n_post_pad, 0.0);

    // upfirdn: y[k] = sum_j hp[j] * xup[k*down - j], xup = x mit up-1 Nullen dazwischen.
    std::vector<double> y(n_out);
    const long lh = static_cast<long>(hp.size());
    for (long k = 0; k < n_out; ++k) {
        const long t = (k + n_pre_remove) * down;
        double acc = 0.0;
        // j so, dass (t - j) durch up teilbar ist
        for (long j = t % up; j < lh; j += up) {
            const long xi = (t - j) / up;
            if (xi < 0) break;
            if (xi < n_in) acc += hp[j] * x[xi];
        }
        y[k] = acc;
    }
    return y;
}

std::vector<double> to_base_rate(const std::vector<double>& samples, int sample_rate) {
    if (sample_rate == BASE_RATE) return samples;
    const int g = std::gcd(sample_rate, BASE_RATE);
    return resample_poly(samples, BASE_RATE / g, sample_rate / g);
}

std::vector<double> load(const std::string& path) {
    WavData w = read_wav(path);
    return to_base_rate(w.samples, w.sample_rate);
}

}  // namespace ftx::audio
