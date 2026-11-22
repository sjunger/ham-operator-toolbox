// Schnelle Selbstprüfung von libftx (läuft mit `ctest`).
//
// Die eigentliche Absicherung ist der Abgleich mit der Python-Referenz
// (tests/compare_reference.py); hier stehen nur Prüfungen, die ohne Python
// auskommen: Codec-Rundlauf, Nachrichtenformen und die beiden echten
// 15m-Aufnahmen aus dem Referenzprojekt.

#include <cstdio>
#include <random>
#include <string>
#include <vector>

#include "ftx/audio.h"
#include "ftx/decoder.h"
#include "ftx/encoder.h"
#include "ftx/ldpc.h"
#include "ftx/message.h"

namespace {

int failures = 0;

void check(bool ok, const std::string& what) {
    std::printf("%s  %s\n", ok ? "ok  " : "FEHL", what.c_str());
    if (!ok) ++failures;
}

void roundtrip(const std::string& text) {
    ftx::CallsignHashes hashes;
    // Streuwert-Rufzeichen lassen sich nur auflösen, wenn sie vorher einmal
    // im Klartext gehört wurden -- das wird hier vorweggenommen.
    for (size_t a = text.find('<'); a != std::string::npos; a = text.find('<', a + 1)) {
        hashes.add(text.substr(a + 1, text.find('>', a) - a - 1));
    }
    try {
        const auto bits = ftx::pack(text, &hashes);
        const auto msg = ftx::unpack(bits, hashes);
        check(msg.text == text, "Rundlauf '" + text + "' -> '" + msg.text + "'");
    } catch (const std::exception& e) {
        check(false, "Rundlauf '" + text + "': " + e.what());
    }
}

bool contains(const std::vector<ftx::Decoded>& r, const std::string& text) {
    for (const auto& d : r) {
        if (d.text == text) return true;
    }
    return false;
}

}  // namespace

int main() {
    // CRC und LDPC: kodieren, fehlerfrei zurück.
    const auto payload = ftx::pack("CQ DO6SJR JO31");
    const auto cw = ftx::ldpc::encode(ftx::ldpc::add_crc(payload));
    check(ftx::ldpc::parity_errors(cw) == 0, "Codewort erfüllt alle Prüfgleichungen");
    check(ftx::ldpc::check_crc(cw.data()), "CRC-14 des Codeworts stimmt");
    ftx::ldpc::Llr174 llr;
    for (int i = 0; i < ftx::N_BITS; ++i) llr[i] = cw[i] ? -4.0 : 4.0;
    llr[5] = -llr[5];  // ein Bitfehler
    llr[100] = -llr[100];
    int errors = -1;
    const auto dec = ftx::ldpc::decode(llr, 30, errors);
    check(errors == 0 && dec == cw, "BP korrigiert zwei Bitfehler");

    for (const char* t : {"CQ DO6SJR JO31", "DL2ABC DO6SJR -12", "DO6SJR DL2ABC R-09", "DL2ABC DO6SJR RR73",
                          "DL2ABC DO6SJR 73", "CQ DX K1ABC FN42", "TNX BOB 73 GL", "<PJ4/K1ABC> W9XYZ RR73",
                          "K1ABC RR73; W9XYZ <KH1/KH7Z> -12", "WA9XYZ KA1ABC R 16A EMA"}) {
        roundtrip(t);
    }

    // Selbst erzeugte Signale mit Rauschen dekodieren.
    std::mt19937 rng(42);
    std::normal_distribution<double> noise(0.0, 0.05);
    std::vector<double> slot(static_cast<size_t>(15.0 * ftx::BASE_RATE), 0.0);
    for (double& s : slot) s = noise(rng);
    const auto sig = ftx::encoder::encode_message("CQ DO6SJR JO31", ftx::FT8, 1500.0);
    for (size_t i = 0; i < sig.size(); ++i) slot[6000 + i] += 0.3 * sig[i];
    ftx::CallsignHashes hashes;
    auto r = ftx::decode_samples(slot, ftx::FT8, hashes);
    check(contains(r, "CQ DO6SJR JO31"), "eigenes FT8-Signal dekodiert");

    std::vector<double> slot4(static_cast<size_t>(7.5 * ftx::BASE_RATE), 0.0);
    for (double& s : slot4) s = noise(rng);
    const auto sig4 = ftx::encoder::encode_message("DL2ABC DO6SJR -05", ftx::FT4, 900.0);
    for (size_t i = 0; i < sig4.size(); ++i) slot4[3000 + i] += 0.3 * sig4[i];
    r = ftx::decode_samples(slot4, ftx::FT4, hashes);
    check(contains(r, "DL2ABC DO6SJR -05"), "eigenes FT4-Signal dekodiert");

    // Sauberes Signal in digitaler Stille (so schreibt der WAV-Sink): genau
    // eine Meldung. Stille Symbole dürfen nicht als Sync zählen, sonst
    // erfindet OSD Dutzende Meldungen.
    for (const bool exact : {false, true}) {
        std::vector<double> quiet(static_cast<size_t>(15.0 * ftx::BASE_RATE), 0.0);
        for (size_t i = 0; i < sig.size(); ++i) quiet[6000 + i] = 0.3 * sig[i];
        ftx::CallsignHashes h;
        ftx::DecodeOptions o;
        o.exact = exact;
        r = ftx::decode_samples(quiet, ftx::FT8, h, o);
        check(r.size() == 1 && contains(r, "CQ DO6SJR JO31"),
              exact ? "Signal in Stille: keine Falschdekodierung (exakt)" : "Signal in Stille: keine Falschdekodierung");
    }

    // Echte Aufnahmen vom 15m-Band.
    const std::string data = FTX_TEST_DATA;
    r = ftx::decode_samples(ftx::audio::load(data + "/15m_092800.wav"), ftx::FT8, hashes, {});
    check(contains(r, "CS8ABF EA4D IN80"), "15m_092800.wav: CS8ABF EA4D IN80");
    r = ftx::decode_samples(ftx::audio::load(data + "/15m_092945.wav"), ftx::FT8, hashes, {});
    check(contains(r, "ON5RT R3HS 73"), "15m_092945.wav: ON5RT R3HS 73");

    std::printf("\n%s (%d Fehler)\n", failures ? "FEHLGESCHLAGEN" : "alles in Ordnung", failures);
    return failures ? 1 : 0;
}
