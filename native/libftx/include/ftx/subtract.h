// Dekodierte Signale aus dem Empfangssignal herausrechnen
// (Port von ftx/subtract.py).
//
// Ist ein Signal dekodiert, ist alles darüber bekannt. Es wird nachgebaut
// und abgezogen; Amplitude und Phase werden dabei fortlaufend gegen eine
// Referenz vom Betrag eins gemessen und über ein Symbol geglättet.

#pragma once

#include <complex>
#include <vector>

#include "ftx/protocol.h"

namespace ftx::subtract {

//! Zieht das angegebene Signal an Ort und Stelle von samples ab.
void subtract(std::vector<double>& samples, const Mode& mode, double start_sample, double freq_hz,
              const std::vector<int>& tones, int sample_rate = BASE_RATE, double smooth_symbols = 1.0);

//! Genauer Signalbeginn für die Subtraktion (nur schneller Weg; nicht im
//! Python-Original). Der schnelle Feinabgleich kennt den Beginn nur im
//! Raster seines Basisbands (FT8: 60 Samples = 5 ms). Schon ein solcher
//! Versatz lässt von einem starken Signal so viel stehen, dass schwächere
//! dicht daneben verdeckt bleiben. Gesucht wird im Bereich +-span Samples,
//! erst grob, dann auf ein Sample genau, nach der Summe der je Symbol
//! kohärent gemessenen Leistung gegen das nachgebaute Signal.
double align_start(const std::vector<double>& samples, const Mode& mode, double start_sample,
                   const std::vector<std::complex<double>>& reference, int span, int sample_rate = BASE_RATE);

//! Wie subtract(), mit schon berechneter Referenz
//! (encoder::analytic_reference der Töne auf freq_hz) -- spart beim
//! schnellen Weg die zweite Berechnung.
void subtract_reference(std::vector<double>& samples, const Mode& mode, double start_sample,
                        const std::vector<std::complex<double>>& reference, int sample_rate = BASE_RATE,
                        double smooth_symbols = 1.0);

}  // namespace ftx::subtract
