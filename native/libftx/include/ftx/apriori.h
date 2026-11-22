// Dekodieren mit Vorwissen (Port von ftx/apriori.py).
//
// Nicht jede Nachricht ist gleich wahrscheinlich. Wer weiß, dass gerade
// jemand CQ ruft, kennt bereits 32 der 77 Nutzbits; im laufenden QSO mit
// beiden Rufzeichen sogar 61. Solche Vermutungen werden als sehr sichere
// Bitvorgaben eingebracht. Gegen erfundene Nachrichten sichert die CRC, die
// über die gesamte Nutzlast läuft.

#pragma once

#include <string>
#include <vector>

#include "ftx/ldpc.h"
#include "ftx/message.h"

namespace ftx::apriori {

//! Betrag, mit dem vorgegebene Bits in die weichen Entscheidungen eingehen.
constexpr double STRENGTH = 20.0;
//! Wie viele der zuletzt gehörten Rufzeichen als Vermutung dienen.
constexpr int MAX_HEARD = 12;
//! Wie weit eine Station zwischen zwei Durchgängen wandern darf.
constexpr double NEAR_WINDOW_HZ = 8.0;
//! Wie viele Stationen aus dem Frequenzfenster geraten werden.
constexpr int MAX_NEAR = 2;

//! Eine Vermutung über den Inhalt einer Nachricht.
struct Hypothesis {
    std::string name;
    std::array<bool, PAYLOAD_BITS> mask{};
    Bits77 bits{};
    int known() const;
    //! Prägt die Vermutung den weichen Bitentscheidungen auf.
    ldpc::Llr174 apply(const ldpc::Llr174& llr, double strength = STRENGTH) const;
    bool operator==(const Hypothesis& o) const { return name == o.name && mask == o.mask && bits == o.bits; }
};

//! Vermutung über eine Standardnachricht (Typ 1). Leere Rufzeichen bleiben
//! offen. Wirft PackError, wenn ein Rufzeichen nicht darstellbar ist.
Hypothesis standard(const std::string& call_to, const std::string& call_de, const std::string& name);

//! Die Vermutungen, die sich aus dem Bekannten ergeben (leer = unbekannt).
std::vector<Hypothesis> hypotheses(const std::string& my_call, const std::string& dx_call,
                                   const std::vector<std::string>& heard, int max_heard = MAX_HEARD);

//! Stellt zu jeder Frequenz die passenden Vermutungen zusammen: vorn die
//! schärfsten, dann "hier sendet die Station, die hier zuletzt zu hören war".
class Guesser {
public:
    Guesser(const std::string& my_call, const std::string& dx_call, const CallsignHashes* hashes,
            const std::vector<std::string>& heard, int max_heard = MAX_HEARD,
            double window_hz = NEAR_WINDOW_HZ, int max_near = MAX_NEAR);
    std::vector<Hypothesis> for_frequency(double freq_hz) const;

private:
    std::vector<Hypothesis> base_;
    std::string my_call_, dx_call_;
    const CallsignHashes* hashes_;
    double window_;
    int max_near_;
};

}  // namespace ftx::apriori
