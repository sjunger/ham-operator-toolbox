// Erzeugen von FT8/FT4-Signalen (Port von ftx/encoder.py).
//
// Die Tonfolge wird wie bei WSJT-X mit GFSK geformt: der Frequenzverlauf
// wird mit einem gaußgefilterten Rechteckimpuls über drei Symbole gefaltet,
// sodass die Phase stetig bleibt und das Spektrum schmal.

#pragma once

#include <complex>
#include <string>
#include <vector>

#include "ftx/message.h"
#include "ftx/protocol.h"

namespace ftx::encoder {

//! 77 Nutzbits -> vollständige Tonfolge inklusive Synchronisation.
std::vector<int> payload_to_tones(const Bits77& payload, const Mode& mode);
//! Text -> Tonfolge; wirft PackError.
std::vector<int> message_to_tones(const std::string& text, const Mode& mode, CallsignHashes* hashes = nullptr);

//! Phasenverlauf eines GFSK-Signals, Sample für Sample. bt <= 0: Modusvorgabe.
std::vector<double> gfsk_phase(const std::vector<int>& tones, const Mode& mode, double base_freq = 1000.0,
                               int sample_rate = BASE_RATE, double bt = 0.0);
//! Dasselbe Signal als komplexer Zeiger mit Betrag eins (für die Subtraktion).
std::vector<std::complex<double>> analytic_reference(const std::vector<int>& tones, const Mode& mode,
                                                     double base_freq = 1000.0, int sample_rate = BASE_RATE);
//! Formt eine Tonfolge zu einem sendefertigen GFSK-Signal mit weicher
//! Ein- und Ausblendung.
std::vector<double> tones_to_audio(const std::vector<int>& tones, const Mode& mode, double base_freq = 1000.0,
                                   int sample_rate = BASE_RATE, double amplitude = 0.5);
//! Kurzweg von Text zu Audiosignal.
std::vector<double> encode_message(const std::string& text, const Mode& mode, double base_freq = 1000.0,
                                   int sample_rate = BASE_RATE, double amplitude = 0.5,
                                   CallsignHashes* hashes = nullptr);

}  // namespace ftx::encoder
