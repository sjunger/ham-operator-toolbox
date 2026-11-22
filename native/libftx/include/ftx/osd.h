// Ordered Statistics Decoding -- der Nachbrenner für schwache Signale
// (Port von ftx/osd.py).
//
// OSD nimmt die 91 zuverlässigsten, linear unabhängigen Bitpositionen,
// glaubt deren harten Entscheidungen und rechnet die übrigen 83 Bits neu
// aus. Zusätzlich werden Varianten mit ein, zwei oder drei gekippten Bits
// geprüft. Angenommen wird nur, was die CRC erfüllt *und* einen kleinen
// weichen Abstand zur harten Entscheidung hat.

#pragma once

#include <optional>

#include "ftx/ldpc.h"

namespace ftx::osd {

//! Höchste umgesetzte Ordnung.
constexpr int MAX_DEPTH = 3;
//! Fenster für die Dreierkombinationen (gemessen: bis 22 kein Fehlalarm).
constexpr int TRIPLE_WINDOW = 22;

//! Versucht llr mit OSD zu dekodieren. distance_weights (optional) sind die
//! ursprünglichen Zuverlässigkeiten für den Abstand, wenn llr durch
//! Vorwissen verändert wurde. Liefert das Codewort oder nichts.
std::optional<ldpc::Bits174> decode(const ldpc::Llr174& llr, int depth = 3, int pair_window = 91,
                                    double max_distance = 0.065,
                                    const ldpc::Llr174* distance_weights = nullptr,
                                    int triple_window = TRIPLE_WINDOW,
                                    double* distance_out = nullptr);

}  // namespace ftx::osd
