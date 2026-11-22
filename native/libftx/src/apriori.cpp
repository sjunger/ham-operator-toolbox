// Dekodieren mit Vorwissen (Port von ftx/apriori.py).

#include "ftx/apriori.h"

#include <algorithm>
#include <set>

namespace ftx::apriori {

int Hypothesis::known() const { return static_cast<int>(std::count(mask.begin(), mask.end(), true)); }

ldpc::Llr174 Hypothesis::apply(const ldpc::Llr174& llr, double strength) const {
    ldpc::Llr174 out = llr;
    for (int i = 0; i < PAYLOAD_BITS; ++i) {
        if (mask[i]) out[i] = bits[i] == 0 ? strength : -strength;
    }
    return out;
}

Hypothesis standard(const std::string& call_to, const std::string& call_de, const std::string& name) {
    // Aufbau Typ 1: 28 Bit gerufen, 1 Zusatz, 28 Bit rufend, 1 Zusatz,
    // 1 Bit R, 15 Bit Locator/Rapport, 3 Bit Typ.
    Hypothesis h;
    h.name = name.empty() ? "?" : name;
    put_bits(h.bits, 74, 3, 1);  // i3 = 1
    for (int i = 74; i < 77; ++i) h.mask[i] = true;
    if (!call_to.empty()) {
        put_bits(h.bits, 0, 28, static_cast<unsigned __int128>(pack28(call_to)));
        for (int i = 0; i < 29; ++i) h.mask[i] = true;  // samt Zusatzbit, das null bleibt
    }
    if (!call_de.empty()) {
        put_bits(h.bits, 29, 28, static_cast<unsigned __int128>(pack28(call_de)));
        for (int i = 29; i < 58; ++i) h.mask[i] = true;
    }
    return h;
}

std::vector<Hypothesis> hypotheses(const std::string& my_call, const std::string& dx_call,
                                   const std::vector<std::string>& heard, int max_heard) {
    std::vector<Hypothesis> out;
    auto attempt = [&](const std::string& to, const std::string& de, const char* label) {
        try {
            out.push_back(standard(to, de, label));
        } catch (const std::logic_error&) {
        }
    };
    attempt("CQ", "", "CQ ...");
    if (!my_call.empty()) attempt(my_call, "", "<eigenes> ...");
    if (!my_call.empty() && !dx_call.empty()) attempt(my_call, dx_call, "<eigenes> <Gegenstation> ...");
    // Die schärfste Vermutung zuerst.
    std::stable_sort(out.begin(), out.end(), [](const Hypothesis& a, const Hypothesis& b) {
        return a.known() > b.known();
    });

    // Erst aussortieren, dann begrenzen.
    std::set<std::string> known = {my_call, dx_call, "CQ"};
    int added = 0;
    for (const auto& call : heard) {
        if (added >= std::max(0, max_heard)) break;
        if (call.empty() || known.count(call)) continue;
        known.insert(call);
        try {
            out.push_back(standard(call, "", "an " + call + " ..."));
        } catch (const std::logic_error&) {
            continue;
        }
        ++added;
    }
    return out;
}

Guesser::Guesser(const std::string& my_call, const std::string& dx_call, const CallsignHashes* hashes,
                 const std::vector<std::string>& heard, int max_heard, double window_hz, int max_near)
    : base_(hypotheses(my_call, dx_call, heard, max_heard)),
      my_call_(my_call),
      dx_call_(dx_call),
      hashes_(hashes),
      window_(window_hz),
      max_near_(max_near) {}

std::vector<Hypothesis> Guesser::for_frequency(double freq_hz) const {
    if (hashes_ == nullptr || max_near_ <= 0) return base_;
    std::vector<Hypothesis> near;
    for (const auto& call : hashes_->near(freq_hz, window_, max_near_)) {
        if (call == my_call_ || call == dx_call_ || call == "CQ") continue;
        try {
            near.push_back(standard("", call, "hier sendet " + call + " ..."));
        } catch (const std::logic_error&) {
            continue;
        }
    }
    if (near.empty()) return base_;
    // Die schärferen Grundvermutungen davor, dann die frequenzgebundenen.
    const int k = near[0].known();
    std::vector<Hypothesis> out;
    for (const auto& h : base_) {
        if (h.known() > k) out.push_back(h);
    }
    out.insert(out.end(), near.begin(), near.end());
    for (const auto& h : base_) {
        if (h.known() <= k) out.push_back(h);
    }
    return out;
}

}  // namespace ftx::apriori
