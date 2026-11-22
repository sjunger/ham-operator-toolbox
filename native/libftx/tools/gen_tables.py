#!/usr/bin/env python3
"""Erzeugt libftx/src/tables.cpp aus den Tabellen der Python-Referenz.

Die Protokolltabellen werden nicht abgetippt, sondern aus ``ftx/tables.py``
des bestehenden Decoders übernommen. So ist sichergestellt, dass beide
Umsetzungen mit Bit für Bit denselben Tabellen arbeiten.

Aufruf::

    python3 libftx/tools/gen_tables.py /pfad/zu/temp_FTx-Decoder
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "src" / "tables.cpp"


def c_list(values, per_line=16, indent="    "):
    values = list(values)
    lines = []
    for i in range(0, len(values), per_line):
        lines.append(indent + ", ".join(str(v) for v in values[i:i + per_line]) + ",")
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    sys.path.insert(0, sys.argv[1])
    from ftx import tables as t  # noqa: E402

    nm = [list(row) + [0] * (7 - len(row)) for row in t.LDPC_NM]
    out = []
    out.append("// AUTOMATISCH GENERIERT von libftx/tools/gen_tables.py -- nicht von Hand bearbeiten.")
    out.append("// Quelle: ftx/tables.py des Python-Decoders (FT8/FT4-Protokollkonstanten,")
    out.append("// WSJT-X K1JT et al.; Referenzausprägung kgoba/ft8_lib).")
    out.append("")
    out.append('#include "ftx/tables.h"')
    out.append("")
    out.append("namespace ftx::tables {")
    out.append("")
    out.append("const std::array<int, 7> COSTAS_FT8 = {%s};" % ", ".join(map(str, t.COSTAS_FT8)))
    out.append("const std::array<std::array<int, 4>, 4> COSTAS_FT4 = {{")
    for row in t.COSTAS_FT4:
        out.append("    {%s}," % ", ".join(map(str, row)))
    out.append("}};")
    out.append("const std::array<int, 8> GRAY_FT8 = {%s};" % ", ".join(map(str, t.GRAY_FT8)))
    out.append("const std::array<int, 4> GRAY_FT4 = {%s};" % ", ".join(map(str, t.GRAY_FT4)))
    out.append("const std::array<uint8_t, 10> FT4_XOR_BYTES = {%s};"
               % ", ".join(map(str, t.FT4_XOR_BYTES)))
    out.append("")
    out.append("const std::array<const char*, 83> LDPC_GENERATOR_HEX = {")
    for row in t.LDPC_GENERATOR_HEX:
        out.append('    "%s",' % row)
    out.append("};")
    out.append("")
    out.append("// 1-basiert wie in WSJT-X; bei sechs Einträgen mit 0 aufgefüllt.")
    out.append("const std::array<std::array<int, 7>, 83> LDPC_NM = {{")
    for row in nm:
        out.append("    {%s}," % ", ".join(map(str, row)))
    out.append("}};")
    out.append("")
    out.append("const std::array<std::array<int, 3>, 174> LDPC_MN = {{")
    for row in t.LDPC_MN:
        out.append("    {%s}," % ", ".join(map(str, row)))
    out.append("}};")
    out.append("")
    out.append("const std::array<int, 83> LDPC_NUM_ROWS = {")
    out.append(c_list(t.LDPC_NUM_ROWS, 20))
    out.append("};")
    out.append("")
    out.append("}  // namespace ftx::tables")
    out.append("")
    OUT.write_text("\n".join(out), encoding="utf-8")
    print("geschrieben:", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
