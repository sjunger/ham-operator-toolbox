// C-Schnittstelle von HAM Operator Toolbox zu JS8.cpp (JS8Call): Töne erzeugen und einen Empfangsabschnitt dekodieren.
// Die Decoder-Klassen aus JS8.cpp liegen in einem anonymen Namensraum; deshalb wird der (um den Qt-Worker
// gekürzte) Quelltext hier eingebunden.
#include <new>
#include "JS8_kern.cpp"

#include <cstdio>
#include <cstring>
#include <exception>

struct dec_data dec_data;
struct specData specData;
std::mutex      fftw_mutex;

namespace
{
    std::mutex decode_mutex;

    template <typename Mode>
    DecodeMode<Mode> & decoder()
    {
        // FFT-Pläne nur einmal anlegen. Absichtlich ohne Destruktor: der liefe beim Prozessende
        // (fftwf_destroy_plan), während Python-Daemon-Fäden anderer Decoder noch FFTW benutzen können – der
        // FFTW-Planer ist nicht fadensicher (Linux: Speicherzugriffsfehler beim Beenden). Der Speicher ist statisch
        // und damit wie bei einer statischen Variablen mit Nullen vorbelegt; JS8.cpp verlässt sich darauf.
        alignas(DecodeMode<Mode>) static unsigned char speicher[sizeof(DecodeMode<Mode>)];
        static DecodeMode<Mode> & d = *new (speicher) DecodeMode<Mode>;
        return d;
    }
}

extern "C"
{
    // Rahmen (12 Zeichen des JS8-Alphabets, Rahmentyp 0–7) → 79 Töne 0–7. costas: 0 = ORIGINAL (Normal),
    // 1 = MODIFIED (Fast, Turbo, Slow). Rückgabe 0 bei Erfolg, -1 bei ungültigem Zeichen.
    int js8c_encode(int type, int costas, const char * message, int * tones)
    {
        try
        {
            JS8::encode(type, JS8::Costas::array(costas ? JS8::Costas::Type::MODIFIED : JS8::Costas::Type::ORIGINAL),
                        message, tones);
            return 0;
        }
        catch (...)
        {
            return -1;
        }
    }

    // Dekodiert n Abtastwerte (12 kHz, int16) eines Submodus (0 = A Normal, 1 = B Fast, 2 = C Turbo,
    // 3 = E Slow). Ergebnis zeilenweise: snr \t dt \t freq \t typ \t güte \t rahmen. Rückgabe: Anzahl der
    // Dekodierungen, -1 bei Fehler (Text in out).
    int js8c_decode(int submode, const std::int16_t * samples, int n, int nfa, int nfb, int nfqso,
                    char * out, int outlen)
    {
        std::lock_guard<std::mutex> lock(decode_mutex);
        if (outlen > 0) out[0] = 0;
        int written = 0;
        try
        {
            n = std::max(0, std::min(n, JS8_RX_SAMPLE_SIZE));
            std::memset(dec_data.d2, 0, sizeof dec_data.d2);
            std::memcpy(dec_data.d2, samples, sizeof(std::int16_t) * n);
            auto & p = dec_data.params;
            p.nutc = 0; p.nfqso = nfqso; p.newdat = true; p.nfa = nfa; p.nfb = nfb; p.syncStats = false;
            p.kin = n;
            std::size_t count = 0;
            auto melde = [&](JS8::Event::Variant const & ev)
            {
                if (auto d = std::get_if<JS8::Event::Decoded>(&ev))
                {
                    int r = std::snprintf(out + written, outlen - written, "%d\t%.3f\t%.2f\t%d\t%.3f\t%s\n",
                                          d->snr, d->xdt, d->frequency, d->type, d->quality, d->data.c_str());
                    if (r > 0 && written + r < outlen) written += r;
                }
            };
            switch (submode)
            {
                case 0: count = decoder<ModeA>()(dec_data, 0, std::min(n, ModeA::NMAX), melde); break;
                case 1: count = decoder<ModeB>()(dec_data, 0, std::min(n, ModeB::NMAX), melde); break;
                case 2: count = decoder<ModeC>()(dec_data, 0, std::min(n, ModeC::NMAX), melde); break;
                case 3: count = decoder<ModeE>()(dec_data, 0, std::min(n, ModeE::NMAX), melde); break;
                default: std::snprintf(out, outlen, "unbekannter Submodus %d", submode); return -1;
            }
            return static_cast<int>(count);
        }
        catch (std::exception const & e)
        {
            std::snprintf(out, outlen, "%s", e.what());
            return -1;
        }
    }
}
