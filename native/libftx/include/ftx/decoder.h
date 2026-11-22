// Der eigentliche Dekoder: von Audio zu einer Liste von Nachrichten
// (Port von ftx/decoder.py).
//
// Ablauf je Sendeslot: Wasserfall, Kandidaten, Feinabgleich, Demodulation,
// LDPC (BP), bei Bedarf OSD und Vorwissen. Übrig bleibt, was eine gültige
// CRC hat. Gefundene Signale werden herausgerechnet und der Rest erneut
// durchsucht.
//
// Dies ist die öffentliche Schnittstelle, die die App verwendet.

#pragma once

#include <memory>
#include <string>
#include <vector>

#include "ftx/apriori.h"
#include "ftx/message.h"
#include "ftx/protocol.h"

namespace ftx {

//! Eine erfolgreich dekodierte Nachricht.
struct Decoded {
    std::string text;
    //! Geschätzter Störabstand in dB (auf 2500 Hz bezogen), ganzzahlig gerundet.
    int snr_db = 0;
    //! Zeitversatz des Signalbeginns gegenüber dem Slotanfang, in Sekunden.
    double dt = 0;
    //! Frequenz des untersten Tons in Hz.
    double freq_hz = 0;
    std::string mode;
    //! Nachrichtentyp, etwa "Standard" oder "Freitext".
    std::string kind;
    //! Zahl der Bits, die die Fehlerkorrektur umdrehen musste.
    int corrected = 0;
    //! "BP", "OSD" oder "AP" (mit Vorwissen).
    std::string method = "BP";
    //! Güte der Costas-Synchronisation.
    double sync = 0;
    //! Rufzeichen der sendenden Station, sofern genannt.
    std::string sender;
    //! gerufenes Rufzeichen oder Token wie "CQ".
    std::string call_to;
    //! Locator des Absenders, sofern übertragen.
    std::string grid;

    //! Eine Zeile im Stil von WSJT-X: " -12  0.3 1234 ~  CQ DL2ABC JO62".
    std::string format() const;
};

//! Stellschrauben eines Dekodierlaufs; die Voreinstellungen entsprechen
//! dem Python-Original.
struct DecodeOptions {
    double min_freq = 200.0;
    double max_freq = 4000.0;
    int max_candidates = 200;
    int refine_passes = 2;
    int max_iters = 30;
    int osd_depth = 3;             //!< -1 schaltet OSD ab
    double osd_margin = 0.60;      //!< OSD_SYNC_MARGIN
    double osd_distance = 0.065;   //!< OSD_MAX_DISTANCE
    int ap_max_corrected = 46;     //!< AP_MAX_CORRECTED
    int osd_max_corrected = 174;   //!< OSD_MAX_CORRECTED (abgeschaltet)
    int subtract_passes = 3;
    //! Zeitbudget in Sekunden (0 = keins). Ein weiterer Subtraktionsdurchgang
    //! beginnt nur, wenn er -- geschätzt an der Suchzeit des vorigen -- noch
    //! innerhalb des Budgets fertig wird. Der erste Durchgang läuft immer.
    //! Für den Betrieb: das Ergebnis muss vor der nächsten Aussendung da sein.
    double time_budget = 0.0;
    std::string my_call;           //!< leer = unbekannt
    std::string dx_call;           //!< leer = unbekannt
    bool use_apriori = true;
    int max_heard = apriori::MAX_HEARD;
    double near_window_hz = apriori::NEAR_WINDOW_HZ;
    int max_near = apriori::MAX_NEAR;
    //! Rechenfäden für die Kandidaten; das Ergebnis hängt nicht davon ab.
    int threads = 1;
    //! true: Tonamplituden exakt wie das Python-Original (je Symbol eine FFT
    //! über die volle Symbollänge) -- nur für den Abgleich, etwa 50-mal
    //! langsamer. false: schmalbandiges Basisband wie bei WSJT-X.
    bool exact = false;
};

//! Dekodiert einen Sendeslot (Mono, sample_rate, normalerweise 12 kHz).
//! hashes kann über mehrere Slots hinweg wiederverwendet werden.
std::vector<Decoded> decode_samples(const std::vector<double>& samples, const Mode& mode,
                                    CallsignHashes& hashes, const DecodeOptions& options = {},
                                    int sample_rate = BASE_RATE);

//! Bequemer Rahmen für den fortlaufenden Betrieb: hält die Rufzeichen-
//! Streuwerte und die Frequenzkarte über die Slots hinweg.
class Decoder {
public:
    std::vector<Decoded> decode(const std::vector<double>& samples12k, const Mode& mode,
                                const DecodeOptions& options);
    CallsignHashes& hashes() { return hashes_; }

private:
    CallsignHashes hashes_;
};

}  // namespace ftx
