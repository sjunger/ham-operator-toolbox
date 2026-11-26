# M17: Referenzbibliothek libm17 (M17 Project, GPL-2.0-or-later, unverändert in libm17/) als gemeinsame Bibliothek.
cmake_minimum_required(VERSION 3.16)
project(hamtoolbox_m17 C)
set(CMAKE_C_STANDARD 11)
file(GLOB QUELLEN libm17/m17.c libm17/decode/*.c libm17/encode/*.c libm17/math/*.c libm17/payload/*.c libm17/phy/*.c)
add_library(m17c SHARED ${QUELLEN})
target_include_directories(m17c PRIVATE libm17)
target_compile_options(m17c PRIVATE -O2)
target_link_libraries(m17c m)
