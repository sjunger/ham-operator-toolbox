// C-Schnittstelle der HAM Operator Toolbox zu lq_lib (MIT, Luis Quesada HB9IPH).
//
// lq::audio_to_messages liefert nur die Nachrichten. Die App braucht dazu Frequenz, Zeitlage und S/N und einen
// eigenen Suchbereich; lq_dekodiere ist deshalb audio_to_messages nachgebildet und nutzt dieselben Bausteine.
// Sie liegen in transport.cpp in einem anonymen Namensraum, daher wird die Datei hier eingebunden.
#include "transport.cpp"

#include <cstdio>
#include <sstream>

#include "lq/hash.h"

#if defined(_WIN32)
#define LQ_EXPORT extern "C" __declspec(dllexport)
#else
#define LQ_EXPORT extern "C" __attribute__((visibility("default")))
#endif

namespace {

// S/N in 2500 Hz: Leistung auf den gesendeten Tönen gegen die Umgebung (je vier Tonbreiten neben dem Signal).
// Je Nachbarfrequenz wird über alle Symbole gemittelt und dann der Median genommen (Nachbarsignale stören kaum).
int schaetze_snr(const std::vector<float>& x, double rate, const lq::Message& m, double f0, double start) {
    lq::ToneSequence seq;
    if (!lq::encode_tones(m, lq::Protocol::LQ8, seq)) return -30;
    const auto p = lq::get_protocol_params(lq::Protocol::LQ8);
    const int n = static_cast<int>(std::lround(p.symbol_period * rate));
    const int bins = p.num_tones + 12;                       // Ton −6 … num_tones + 5
    std::vector<double> summe(static_cast<size_t>(bins), 0.0);
    double signal = 0.0;
    int anzahl = 0;
    for (size_t s = 0; s < seq.tones.size(); ++s) {
        const long a = std::lround(start) + static_cast<long>(s) * n;
        if (a < 0 || a + n > static_cast<long>(x.size())) continue;
        ++anzahl;
        for (int b = 0; b < bins; ++b) {
            const double w = 2.0 * 3.14159265358979323846 * (f0 + (b - 6) * p.tone_spacing) / rate;
            const double cw = std::cos(w), sw = std::sin(w);
            double c = 1.0, d = 0.0, re = 0.0, im = 0.0;
            for (int i = 0; i < n; ++i) {
                re += x[static_cast<size_t>(a + i)] * c;
                im -= x[static_cast<size_t>(a + i)] * d;
                const double c2 = c * cw - d * sw;
                d = c * sw + d * cw;
                c = c2;
            }
            const double e = re * re + im * im;
            summe[static_cast<size_t>(b)] += e;
            if (b - 6 == seq.tones[s]) signal += e;
        }
    }
    if (!anzahl) return -30;
    std::vector<double> rand;
    for (int b = 0; b < bins; ++b)
        if (b < 4 || b >= bins - 4) rand.push_back(summe[static_cast<size_t>(b)]);
    std::sort(rand.begin(), rand.end());
    const double rauschen = std::max(0.5 * (rand[3] + rand[4]), 1e-30);
    const double v = std::max((signal - rauschen) / rauschen, 1e-3) * p.tone_spacing / 2500.0;
    return static_cast<int>(std::lround(std::clamp(10.0 * std::log10(v), -30.0, 40.0)));
}

std::string ohne_klammern(std::string s) {
    s.erase(std::remove_if(s.begin(), s.end(), [](char c) { return c == '<' || c == '>'; }), s.end());
    return s;
}

const char* art(lq::MessageType t) {
    using T = lq::MessageType;
    switch (t) {
        case T::CQ_STD: case T::CQ_NONSTD_1: case T::CQ_NONSTD_2: case T::CQ_NONSTD_3: return "cq";
        case T::CALL_STD_NOSUF: case T::CALL_STD_SUF: case T::CALL_NONSTD: return "call";
        case T::REPORT73_STD: case T::MULTI_REPORT73: return "report73";
        case T::M73_STD: case T::M73_NONSTD: case T::MULTI_73: return "73";
        default: return "text";
    }
}

struct Treffer { lq::Message msg; double freq, start; };

}  // namespace

// Nachricht → 79 Töne; `gelesen` bekommt die Nachricht so, wie die Gegenstelle sie liest. 0 = nicht kodierbar.
LQ_EXPORT int lq_kodiere(const char* text, int* toene, int maximal, char* gelesen, int gelesen_max) {
    try {
        lq::Message m;
        lq::ToneSequence seq;
        if (!lq::parse_message(text, m) || !lq::encode_tones(m, lq::Protocol::LQ8, seq)) return 0;
        lq::Message zurueck;
        if (!lq::decode_tones(seq, zurueck)) return 0;
        const std::string s = lq::format_message(zurueck);
        if (static_cast<int>(seq.tones.size()) > maximal || static_cast<int>(s.size()) >= gelesen_max) return 0;
        for (size_t i = 0; i < seq.tones.size(); ++i) toene[i] = seq.tones[i];
        std::snprintf(gelesen, static_cast<size_t>(gelesen_max), "%s", s.c_str());
        return static_cast<int>(seq.tones.size());
    } catch (...) { return 0; }
}

// Zeilen „S/N Zeit Frequenz Sender Gerufen Locator Art Text“ (Tabulator). `bekannt`: Rufzeichen mit Leerzeichen
// getrennt, zum Auflösen der Streuwerte. Rückgabe: Anzahl, −1 bei Fehler, −2 Puffer zu klein.
LQ_EXPORT int lq_dekodiere(const float* audio, int n, double rate, double f_min, double f_max, int faeden, int tief,
                           const char* bekannt, char* puffer, int puffer_max) {
    using namespace lq;
    try {
        if (puffer_max > 0) puffer[0] = 0;
        const Protocol proto = Protocol::LQ8;
        const auto params = get_protocol_params(proto);
        const std::vector<float> x(audio, audio + std::max(0, n));
        const size_t je_symbol = static_cast<size_t>(std::round(params.symbol_period * rate));
        if (!je_symbol || x.size() < je_symbol * params.total_symbols) return 0;
        double energie = 0.0;
        for (float s : x) energie += static_cast<double>(s) * s;
        if (!(energie > 1e-5)) return 0;

        DecodeContext ctx;
        ctx.proto = proto;
        ctx.params = params;
        ctx.layout = make_frame_layout(proto);
        ctx.sample_rate = static_cast<float>(rate);
        ctx.deep = tief != 0;
        ctx.sym_len = static_cast<int>(je_symbol);
        ctx.spec_fft = next_fast_size(ctx.sym_len * ctx.freq_osr);
        const float bin_hz = ctx.sample_rate / static_cast<float>(ctx.spec_fft);
        const float oben = std::min(static_cast<float>(f_max) + params.occupied_bw + 2.0f * params.tone_spacing,
                                    ctx.sample_rate * 0.5f);
        ctx.spec_bins = std::min(ctx.spec_fft / 2, static_cast<int>(std::ceil(oben / bin_hz)) + 1);
        ctx.bin_lo = std::max(1, static_cast<int>(std::floor(f_min / bin_hz)));
        ctx.bin_hi = std::min(static_cast<int>(std::ceil(f_max / bin_hz)),
                              ctx.spec_bins - 1 - static_cast<int>(std::ceil(tone_bin_offset(ctx, ctx.layout.num_tones - 1))));
        if (ctx.bin_hi < ctx.bin_lo) return 0;
        build_spectrogram(ctx, x);
        if (ctx.num_steps <= 0) return 0;
        build_spectrum(ctx, x);

        std::vector<Treffer> treffer;
        std::vector<Candidate> versucht;
        for (int lauf = 0; lauf < (ctx.deep ? 2 : 1); ++lauf) {
            auto kand = find_candidates(ctx, ctx.deep ? DEEP_MAX_CANDIDATES : FAST_MAX_CANDIDATES,
                                        ctx.deep ? DEEP_MIN_SCORE : FAST_MIN_SCORE, versucht);
            if (kand.empty()) break;
            auto erg = decode_candidates(ctx, kand, faeden);
            versucht.insert(versucht.end(), kand.begin(), kand.end());
            int neu = 0;
            for (const auto& r : erg) {
                if (!r.ok || std::any_of(treffer.begin(), treffer.end(), [&](const Treffer& t) { return t.msg == r.msg; }))
                    continue;
                treffer.push_back({r.msg, r.freq_hz, r.start_sample});
                mask_decoded(ctx, r.msg, r.freq_hz, r.start_sample);
                ++neu;
            }
            if (!neu) break;
        }

        // Rufzeichen zum Auflösen: die übergebenen und die in diesem Slot offen gesendeten
        std::vector<std::string> rufe;
        std::istringstream ein(bekannt ? bekannt : "");
        for (std::string s; ein >> s;) rufe.push_back(s);
        for (const auto& t : treffer)
            for (const auto& c : {t.msg.call_1, t.msg.call_2})
                if (!c.empty() && c.front() != '<') rufe.push_back(c);
        const std::vector<std::string_view> sicht(rufe.begin(), rufe.end());

        std::string aus;
        for (auto& t : treffer) {
            const int snr = schaetze_snr(x, rate, t.msg, t.freq, t.start);
            Message& m = t.msg;
            resolve_callsigns(m, sicht.data(), sicht.size());
            const std::string a = art(m.type);
            const bool mehrere = m.type == MessageType::MULTI_REPORT73 || m.type == MessageType::MULTI_73;
            const std::string sender = a == "text" ? "" : ohne_klammern(a == "cq" || mehrere ? m.call_1 : m.call_2);
            const std::string gerufen = a == "text" || a == "cq" ? "" : ohne_klammern(
                mehrere ? (m.multi_targets.empty() ? "" : m.multi_targets[0].call) : m.call_1);
            char kopf[96];
            std::snprintf(kopf, sizeof kopf, "%d\t%.3f\t%.2f\t", snr, t.start / rate, t.freq);
            aus += kopf + sender + "\t" + gerufen + "\t" + m.locator + "\t" + a + "\t" + format_message(m) + "\n";
        }
        if (static_cast<int>(aus.size()) >= puffer_max) return -2;
        std::memcpy(puffer, aus.c_str(), aus.size() + 1);
        return static_cast<int>(treffer.size());
    } catch (...) { return -1; }
}
