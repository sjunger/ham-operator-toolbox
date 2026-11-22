// LDPC(174,91)-Codec und CRC-14 für FT8/FT4 (Port von ftx/ldpc.py).
//
// Der Code ist systematisch: die ersten 91 Bit des Codeworts sind die
// Nutzlast (77 Bit Nachricht + 14 Bit CRC), die restlichen 83 Bit Parität.
// Dekodiert wird mit Belief Propagation (Sum-Product) auf dem Tanner-Graphen.

#pragma once

#include <array>
#include <cstdint>

#include "ftx/message.h"
#include "ftx/protocol.h"

namespace ftx::ldpc {

using Bits91 = std::array<uint8_t, K_BITS>;
using Bits174 = std::array<uint8_t, N_BITS>;
using Llr174 = std::array<double, N_BITS>;

constexpr int CRC_BITS = 14;
constexpr int CRC_POLY = 0x2757;

//! CRC-14 einer 77-Bit-Nutzlast (mit fünf Füllnullen dahinter).
int payload_crc(const uint8_t* payload77);
//! Prüft die im 91-Bit-Block mitgeführte CRC.
bool check_crc(const uint8_t* a91);
//! Hängt die CRC-14 an eine 77-Bit-Nutzlast an.
Bits91 add_crc(const Bits77& payload);
//! 91 Bit -> 174-Bit-Codewort.
Bits174 encode(const Bits91& a91);
//! Zahl der verletzten Prüfgleichungen.
int parity_errors(const Bits174& bits);

//! Generatormatrix (83 x 91) als Bitmatrix.
const std::array<std::array<uint8_t, K_BITS>, M_CHECKS>& generator();

//! Belief Propagation. llr: Konvention *positiv = 0*. Liefert die harten
//! Bits und schreibt die Zahl verbliebener Paritätsfehler nach errors
//! (0 = gültiges Codewort).
Bits174 decode(const Llr174& llr, int max_iters, int& errors);

}  // namespace ftx::ldpc
