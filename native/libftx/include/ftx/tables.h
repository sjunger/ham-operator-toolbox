// Protokolltabellen für FT8/FT4: LDPC(174,91), Costas-Muster, Gray-Code.
//
// Die Werte stehen in src/tables.cpp und werden von tools/gen_tables.py aus
// der Python-Referenz erzeugt -- nicht von Hand bearbeiten.

#pragma once

#include <array>
#include <cstdint>

namespace ftx::tables {

extern const std::array<int, 7> COSTAS_FT8;
extern const std::array<std::array<int, 4>, 4> COSTAS_FT4;
extern const std::array<int, 8> GRAY_FT8;
extern const std::array<int, 4> GRAY_FT4;
extern const std::array<uint8_t, 10> FT4_XOR_BYTES;

//! Generatormatrix: 83 Paritätszeilen à 91 Bit, als Hex (96 Bit, MSB zuerst).
extern const std::array<const char*, 83> LDPC_GENERATOR_HEX;
//! Bits je Prüfgleichung, 1-basiert, mit 0 aufgefüllt.
extern const std::array<std::array<int, 7>, 83> LDPC_NM;
//! Prüfgleichungen je Bit, 1-basiert.
extern const std::array<std::array<int, 3>, 174> LDPC_MN;
//! Zahl der Bits je Prüfgleichung (6 oder 7).
extern const std::array<int, 83> LDPC_NUM_ROWS;

}  // namespace ftx::tables
