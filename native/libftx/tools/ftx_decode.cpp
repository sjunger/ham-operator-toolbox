// ftx-decode: WAV-Dateien dekodieren, Ausgabe wie `ftx decode` der
// Python-Referenz. Dient dem Abgleich und dem Test ohne Transceiver.
//
//   ftx-decode aufnahme.wav [--mode FT8|FT4|FT2|auto] [--threads N]
//              [--my-call RUF] [--dx-call RUF] [--no-apriori] [--osd N]
//              [--min-freq HZ] [--max-freq HZ] [--candidates N] [--time]
//              [--verbose]

#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "ftx/audio.h"
#include "ftx/decoder.h"

namespace {

void usage() {
    std::fprintf(stderr,
                 "Aufruf: ftx-decode DATEI.wav [--mode FT8|FT4|FT2|auto] [--threads N]\n"
                 "        [--my-call RUF] [--dx-call RUF] [--no-apriori] [--osd N]\n"
                 "        [--min-freq HZ] [--max-freq HZ] [--candidates N] [--time] [--verbose] [--exact]\n"
                 "        [--budget SEKUNDEN]\n");
}

}  // namespace

int main(int argc, char** argv) {
    std::string path, mode_name = "FT8";
    ftx::DecodeOptions opt;
    bool timing = false, verbose = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) {
                usage();
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--mode") mode_name = next();
        else if (a == "--threads") opt.threads = std::stoi(next());
        else if (a == "--my-call") opt.my_call = next();
        else if (a == "--dx-call") opt.dx_call = next();
        else if (a == "--no-apriori") opt.use_apriori = false;
        else if (a == "--osd") opt.osd_depth = std::stoi(next());
        else if (a == "--min-freq") opt.min_freq = std::stod(next());
        else if (a == "--max-freq") opt.max_freq = std::stod(next());
        else if (a == "--candidates") opt.max_candidates = std::stoi(next());
        else if (a == "--time") timing = true;
        else if (a == "--exact") opt.exact = true;
        else if (a == "--budget") opt.time_budget = std::stod(next());
        else if (a == "--verbose") verbose = true;
        else if (a == "-h" || a == "--help") {
            usage();
            return 0;
        } else if (path.empty()) path = a;
        else {
            usage();
            return 2;
        }
    }
    if (path.empty()) {
        usage();
        return 2;
    }

    std::vector<double> samples;
    try {
        samples = ftx::audio::load(path);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s\n", e.what());
        return 1;
    }

    std::vector<const ftx::Mode*> modes;
    if (mode_name == "auto") modes = {&ftx::FT8, &ftx::FT4, &ftx::FT2};
    else modes = {&ftx::get_mode(mode_name)};

    ftx::CallsignHashes hashes;
    size_t total = 0;
    double seconds = 0.0;
    for (const ftx::Mode* mode : modes) {
        const double span = static_cast<double>(samples.size()) / ftx::BASE_RATE;
        // Lange Aufnahmen in Slots zerlegen, kurze am Stück verarbeiten.
        std::vector<size_t> starts = {0};
        if (span > mode->slot_time * 1.5) {
            starts.clear();
            const size_t step = static_cast<size_t>(mode->slot_time * ftx::BASE_RATE);
            const long end = static_cast<long>(samples.size()) - static_cast<long>(mode->duration() * ftx::BASE_RATE);
            for (long s = 0; s < end; s += static_cast<long>(step)) starts.push_back(static_cast<size_t>(s));
        }
        for (size_t offset : starts) {
            const size_t len = static_cast<size_t>(mode->slot_time * ftx::BASE_RATE);
            const size_t stop = std::min(samples.size(), offset + len);
            std::vector<double> chunk(samples.begin() + offset, samples.begin() + stop);
            const auto t0 = std::chrono::steady_clock::now();
            const auto results = ftx::decode_samples(chunk, *mode, hashes, opt);
            seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            for (const auto& d : results) {
                std::string prefix;
                if (starts.size() > 1) {
                    char buf[32];
                    std::snprintf(buf, sizeof buf, "%6.1f s  ", static_cast<double>(offset) / ftx::BASE_RATE);
                    prefix = buf;
                }
                const std::string mark = modes.size() > 1 ? d.mode + " " : "";
                std::printf("%s%s%s", prefix.c_str(), mark.c_str(), d.format().c_str());
                if (verbose) std::printf("   [%s %d sync=%.3f]", d.method.c_str(), d.corrected, d.sync);
                std::printf("\n");
            }
            total += results.size();
        }
    }
    if (!total) std::fprintf(stderr, "(keine Nachricht dekodiert)\n");
    if (timing) std::fprintf(stderr, "Dekodierzeit: %.2f s\n", seconds);
    return 0;
}
