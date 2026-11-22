// Demodulation: vom Audiosignal zu weichen Bitentscheidungen
// (Port von ftx/demod.py).
//
// 1. Wasserfall: symbolweise FFT mit doppelter Auflösung in Zeit und Frequenz.
// 2. Kandidatensuche: Güte der Costas-Synchronisation für jede
//    Zeit/Frequenz-Kombination, die besten lokalen Maxima.
// 3. Feinabgleich und Demodulation: Mischung auf Ton 0, eine FFT je Symbol,
//    die Töne liegen dann auf den ersten n_tones Bins.

#pragma once

#include <complex>
#include <vector>

#include "ftx/ldpc.h"
#include "ftx/protocol.h"

namespace ftx::demod {

using cplx = std::complex<double>;

//! Ein Signalverdacht: Startzeit, Startfrequenz und Güte der Sync.
struct Candidate {
    double time_sec = 0;
    double freq_hz = 0;
    double score = 0;
};

struct Waterfall {
    std::vector<double> power;  //!< Zeitschritte x Frequenzbins, zeilenweise
    int n_steps = 0;
    int n_bins = 0;
    int time_osr = 2;
    int freq_osr = 2;
    double bin_hz = 0;
    double step_sec = 0;
    double at(int t, int f) const { return power[static_cast<size_t>(t) * n_bins + f]; }
};

//! Wirft std::invalid_argument, wenn das Signal zu kurz ist.
Waterfall waterfall(const std::vector<double>& samples, const Mode& mode, int sample_rate = BASE_RATE,
                    int time_osr = 2, int freq_osr = 2);

std::vector<Candidate> find_candidates(const Waterfall& wf, const Mode& mode, int max_candidates = 200,
                                       double min_freq = 200.0, double max_freq = 4000.0,
                                       double min_score = -3.0, double min_level = 0.02);

//! Komplexe Amplitude jedes Tons in jedem Symbol (n_symbols x n_tones,
//! zeilenweise). symbols leer = alle Symbole.
std::vector<cplx> symbol_amplitudes(const std::vector<double>& samples, const Mode& mode,
                                    double start_sample, double freq_hz, int sample_rate = BASE_RATE,
                                    const std::vector<int>& symbols = {});

struct Refined {
    double start = 0;  //!< Startposition in Samples
    double freq = 0;   //!< Frequenz von Ton 0 in Hz
    double sync = 0;   //!< erreichte Sync-Güte
};

//! Führt Zeit und Frequenz eines Kandidaten nach (abwechselnd, mit je
//! Durchgang gedrittelter Schrittweite).
Refined refine(const std::vector<double>& samples, const Mode& mode, const Candidate& cand,
               int sample_rate = BASE_RATE, int passes = 3);

// --- Schneller Weg: schmalbandiges Basisband je Kandidat ----------------------
//
// Der exakte Weg rechnet je Symbol eine FFT über 1920 Samples, braucht davon
// aber nur acht Bins -- rund 800 solcher FFTs je Kandidat. Der schnelle Weg
// macht es wie WSJT-X: der ganze Durchgang wird einmal transformiert, je
// Kandidat wird nur das Band um das Signal (1,5 Töne darunter bis 1,5 Töne
// über dem obersten) herausgeschnitten und zurücktransformiert. Übrig
// bleiben 32 Samples je Symbol statt 1920. Suchraster, Bewertung und alle
// Schwellen bleiben unverändert; die Amplituden sind so skaliert, dass sie
// denen des exakten Wegs entsprechen.

//! Spektrum eines ganzen Durchgangs; einmal je Durchgang erzeugt, danach
//! nur gelesen (threadsicher).
class BasebandSource {
public:
    BasebandSource(const std::vector<double>& samples, const Mode& mode, int sample_rate = BASE_RATE);
    //! Komplexes Basisband um f0, Rate sample_rate / decim. Die genaue
    //! Mittenfrequenz (auf das FFT-Raster gerundet) steht danach in center.
    std::vector<cplx> extract(double f0, double& center) const;
    int decim() const { return decim_; }
    int valid() const { return n_valid_; }
    double rate() const { return rate2_; }

private:
    const Mode& mode_;
    int sample_rate_;
    int decim_ = 1;      // Dezimationsfaktor (block / 32)
    int n1_ = 0;         // FFT-Länge des Durchgangs
    int n2_ = 0;         // FFT-Länge des Basisbands
    int n_valid_ = 0;    // Basisbandsamples, die im Signal liegen
    double rate2_ = 0;   // Rate des Basisbands
    std::vector<cplx> spectrum_;
};

//! Feinabgleich auf dem Basisband eines Kandidaten (z = extract(..., center)).
Refined refine_fast(const BasebandSource& src, const std::vector<cplx>& z, double center, const Mode& mode,
                    const Candidate& cand, int sample_rate = BASE_RATE, int passes = 3);

//! Tonamplituden auf dem Basisband (wie symbol_amplitudes).
std::vector<cplx> symbol_amplitudes_fast(const BasebandSource& src, const std::vector<cplx>& z, double center,
                                         const Mode& mode, double start_sample, double freq_hz);

//! Log-Likelihood-Werte der 174 Codebits, Konvention *positiv = 0*.
ldpc::Llr174 soft_bits(const std::vector<cplx>& amps, const Mode& mode);

//! Skaliert auf eine feste Streuung (WSJT-X: Varianz 24).
ldpc::Llr174 normalize_llr(const ldpc::Llr174& llr, double target_var = 24.0);

}  // namespace ftx::demod
