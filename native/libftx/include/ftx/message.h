// Die 77-Bit-Nutzlast von FT8/FT4: auspacken und packen
// (Port von ftx/message.py).
//
// Die 77 Bit tragen ganz oben einen 3-Bit-Typ i3 (Bits 74..76). Typ 0 nutzt
// nur 71 Informationsbits, die drei übrigen (Bits 71..73) sind ein Untertyp
// n3. Rufzeichen, die nicht in 28 Bit passen, werden als 10-, 12- oder
// 22-Bit-Streuwert übertragen; auflösen lassen sie sich erst, wenn dasselbe
// Rufzeichen vorher einmal im Klartext durchkam (CallsignHashes).

#pragma once

#include <array>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "ftx/protocol.h"

namespace ftx {

using Bits77 = std::array<uint8_t, PAYLOAD_BITS>;

//! Die Bits ergeben keine gültige Nachricht.
class UnpackError : public std::invalid_argument {
public:
    using std::invalid_argument::invalid_argument;
};

//! Der Text lässt sich nicht in 77 Bit abbilden.
class PackError : public std::invalid_argument {
public:
    using std::invalid_argument::invalid_argument;
};

//! Der 10-, 12- oder 22-Bit-Streuwert eines Rufzeichens (WSJT-X ihashcall).
uint32_t callsign_hash(const std::string& callsign, int width);

//! Merkt sich gehörte Rufzeichen, um später Streuwerte aufzulösen, und wo
//! eine Station zuletzt gesendet hat (für das frequenzgebundene Vorwissen).
class CallsignHashes {
public:
    void add(const std::string& callsign);
    //! Nur der *Absender* gehört hierher, nicht die angesprochene Station.
    void note_frequency(const std::string& callsign, double freq_hz);
    //! Rufzeichen, die zuletzt nahe dieser Frequenz gesendet haben.
    std::vector<std::string> near(double freq_hz, double window_hz, int limit = 4) const;
    //! Die zuletzt gehörten Rufzeichen, das jüngste zuerst.
    std::vector<std::string> recent(int limit = 20) const;
    //! "<RUFZEICHEN>" oder "<...>", wenn unbekannt.
    std::string lookup(uint32_t value, int width) const;
    size_t size() const { return tables_[2].size(); }

private:
    std::unordered_map<uint32_t, std::string> tables_[3];  // 10, 12, 22 Bit
    // Einfügereihenfolge wie bei einem Python-dict: ein erneuter Eintrag
    // ändert den Wert, nicht die Position.
    std::vector<std::pair<std::string, long>> heard_;
    std::unordered_map<std::string, size_t> heard_index_;
    std::vector<std::pair<std::string, double>> where_;
    std::unordered_map<std::string, size_t> where_index_;
    long tick_ = 0;

    long heard_tick(const std::string& call) const;
};

//! Eine dekodierte Nachricht.
struct Message {
    std::string text;
    int i3 = 0;
    int n3 = 0;
    std::string kind;                    //!< Klartextname des Nachrichtentyps
    std::vector<std::string> callsigns;  //!< in die Hashtabelle übernommene Rufzeichen
    std::string call_to;                 //!< gerufenes Rufzeichen oder Token wie "CQ"
    std::string call_de;                 //!< Absender der Aussendung
    std::string grid;                    //!< vierstelliger Locator, sofern vorhanden
};

//! Wandelt 77 Nutzbits in eine Nachricht; wirft UnpackError.
Message unpack(const Bits77& bits, CallsignHashes& hashes);
//! Wandelt einen Text in 77 Nutzbits; wirft PackError.
Bits77 pack(const std::string& text, CallsignHashes* hashes = nullptr);
//! Ein 28-Bit-Rufzeichenfeld; wirft PackError.
int64_t pack28(const std::string& text, CallsignHashes* hashes = nullptr);

//! Plausibilitätsprüfung für ein Standardrufzeichen (WSJT-X callok).
bool callsign_is_valid(const std::string& call);
//! Sieht diese Zeichenfolge überhaupt wie ein (Sonder-)Rufzeichen aus?
bool nonstandard_call_is_plausible(const std::string& call);

//! Mittelpunkt eines Maidenhead-Locators (4 oder 6 Stellen) als
//! (Breite, Länge); wirft std::invalid_argument.
std::pair<double, double> locator_to_latlon(const std::string& locator);

//! Bit-Hilfen, MSB zuerst (auch für das Vorwissen gebraucht).
unsigned __int128 get_bits(const Bits77& bits, int start, int n);
void put_bits(Bits77& bits, int start, int n, unsigned __int128 value);

}  // namespace ftx
