// C-Schnittstelle von libftx für HAM Operator Toolbox (Anbindung aus Python über ctypes).
//
// Ein Decoder-Objekt hält die Rufzeichen-Streuwerte über die Slots hinweg. ftx_decode() schreibt
// die Ergebnisse zeilenweise, Felder durch Tabulator getrennt:
//   snr  dt  freq_hz  methode  korrigiert  sync  sender  gerufen  locator  art  text
// Rückgabe: Zahl der Dekodierungen, -1 bei zu kleinem Puffer, -2 bei unbekanntem Modus.

#include <cstring>
#include <exception>
#include <sstream>
#include <string>
#include <vector>

#include "ftx/decoder.h"
#include "ftx/encoder.h"
#include "ftx/message.h"
#include "ftx/protocol.h"

extern "C" {

void* ftx_decoder_new() { return new ftx::Decoder(); }

void ftx_decoder_free(void* d) { delete static_cast<ftx::Decoder*>(d); }

void ftx_decoder_add_call(void* d, const char* call) {
    if (d && call && *call) static_cast<ftx::Decoder*>(d)->hashes().add(call);
}

int ftx_decode(void* d, const double* samples, int n, int sample_rate, const char* mode, const char* my_call,
               const char* dx_call, int threads, double time_budget, double min_freq, double max_freq,
               char* out, int out_len) {
    if (!d || !samples || n <= 0 || !out || out_len <= 0) return -3;
    try {
        const ftx::Mode& m = ftx::get_mode(mode ? mode : "FT8");
        ftx::DecodeOptions opt;
        opt.my_call = my_call ? my_call : "";
        opt.dx_call = dx_call ? dx_call : "";
        opt.threads = threads > 0 ? threads : 1;
        opt.time_budget = time_budget;
        opt.min_freq = min_freq;
        opt.max_freq = max_freq;
        std::vector<double> x(samples, samples + n);
        auto* dec = static_cast<ftx::Decoder*>(d);
        if (!opt.my_call.empty()) dec->hashes().add(opt.my_call);
        if (!opt.dx_call.empty()) dec->hashes().add(opt.dx_call);
        std::vector<ftx::Decoded> res;
        if (sample_rate == ftx::BASE_RATE) {
            res = dec->decode(x, m, opt);
        } else {
            res = ftx::decode_samples(x, m, dec->hashes(), opt, sample_rate);
        }
        std::ostringstream s;
        for (const auto& r : res) {
            s << r.snr_db << '\t' << r.dt << '\t' << r.freq_hz << '\t' << r.method << '\t' << r.corrected << '\t'
              << r.sync << '\t' << r.sender << '\t' << r.call_to << '\t' << r.grid << '\t' << r.kind << '\t'
              << r.text << '\n';
        }
        const std::string t = s.str();
        if (static_cast<int>(t.size()) + 1 > out_len) return -1;
        std::memcpy(out, t.c_str(), t.size() + 1);
        return static_cast<int>(res.size());
    } catch (const std::exception&) {
        return -2;
    }
}

//! Nachricht → Tonfolge (Kanalsymbole). Rückgabe: Zahl der Symbole, -1 Puffer zu klein, -2 Fehler
//! (z. B. Nachricht nicht kodierbar).
int ftx_encode_tones(const char* mode, const char* text, int* tones, int max_tones) {
    try {
        const ftx::Mode& m = ftx::get_mode(mode ? mode : "FT8");
        std::vector<int> t = ftx::encoder::message_to_tones(text ? text : "", m);
        if (static_cast<int>(t.size()) > max_tones) return -1;
        for (size_t i = 0; i < t.size(); ++i) tones[i] = t[i];
        return static_cast<int>(t.size());
    } catch (const std::exception&) {
        return -2;
    }
}

//! Kanalsymbole → Phasenverlauf (GFSK) bei sample_rate, Ton 0 bei base_freq Hz.
//! Rückgabe: Zahl der Samples, -1 Puffer zu klein, -2 Fehler.
int ftx_gfsk_phase(const char* mode, const int* tones, int n_tones, double base_freq, int sample_rate,
                   double* phase, int max_samples) {
    try {
        const ftx::Mode& m = ftx::get_mode(mode ? mode : "FT8");
        std::vector<int> t(tones, tones + n_tones);
        std::vector<double> p = ftx::encoder::gfsk_phase(t, m, base_freq, sample_rate);
        if (static_cast<int>(p.size()) > max_samples) return -1;
        std::memcpy(phase, p.data(), p.size() * sizeof(double));
        return static_cast<int>(p.size());
    } catch (const std::exception&) {
        return -2;
    }
}

//! Nachricht → 77 Bits (je Byte 0/1). Rückgabe 0 oder -2 (nicht packbar).
int ftx_pack77(const char* text, unsigned char* bits77) {
    try {
        ftx::Bits77 b = ftx::pack(text ? text : "");
        for (int i = 0; i < 77; ++i) bits77[i] = b[i];
        return 0;
    } catch (const std::exception&) {
        return -2;
    }
}

//! 77 Bits → Nachricht (Text in out). Rückgabe 0, -1 Puffer zu klein, -2 nicht entpackbar.
int ftx_unpack77(void* d, const unsigned char* bits77, char* out, int out_len) {
    try {
        ftx::Bits77 b{};
        for (int i = 0; i < 77; ++i) b[i] = bits77[i] ? 1 : 0;
        static ftx::CallsignHashes leer;
        ftx::CallsignHashes& h = d ? static_cast<ftx::Decoder*>(d)->hashes() : leer;
        const std::string t = ftx::unpack(b, h).text;
        if (static_cast<int>(t.size()) + 1 > out_len) return -1;
        std::memcpy(out, t.c_str(), t.size() + 1);
        return 0;
    } catch (const std::exception&) {
        return -2;
    }
}

}  // extern "C"
