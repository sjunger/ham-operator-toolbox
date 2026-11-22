// Audio einlesen und schreiben (Port von ftx/audio.py).
//
// Der Dekoder rechnet intern immer bei 12 kHz. Alles, was hereinkommt,
// wird hierher umgesetzt: Mehrkanaliges wird gemischt, Ganzzahlformate
// normiert, abweichende Abtastraten polyphas resampelt.

#pragma once

#include <string>
#include <vector>

namespace ftx::audio {

struct WavData {
    std::vector<double> samples;  //!< Mono, -1..1
    int sample_rate = 0;
};

//! Liest eine WAV-Datei (PCM 8/16/24/32 Bit, Float 32 Bit); wirft
//! std::runtime_error bei unlesbaren Dateien.
WavData read_wav(const std::string& path);

//! Schreibt 16-Bit-Mono. Übersteuerung wird begrenzt, nicht umgebrochen.
void write_wav(const std::string& path, const std::vector<double>& samples, int sample_rate);

//! Polyphasige Ratenumsetzung wie scipy.signal.resample_poly
//! (Kaiser-Fenster, beta = 5).
std::vector<double> resample_poly(const std::vector<double>& x, int up, int down);

//! Setzt auf 12 kHz um; bei passender Rate ein reiner Durchreicher.
std::vector<double> to_base_rate(const std::vector<double>& samples, int sample_rate);

//! Datei einlesen und direkt auf 12 kHz bringen.
std::vector<double> load(const std::string& path);

}  // namespace ftx::audio
