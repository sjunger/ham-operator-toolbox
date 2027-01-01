# LQ8: lq_lib (Luis Quesada HB9IPH, MIT, unverändert in lq_lib/, Stand 1d5c37c vom 31.12.2026) als gemeinsame Bibliothek.
# transport.cpp wird in hamtoolbox_lq.cpp eingebunden (Zugriff auf Frequenz, Zeitlage und Signalstärke je Dekodierung).
cmake_minimum_required(VERSION 3.16)
project(hamtoolbox_lq CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
file(GLOB QUELLEN lq_lib/src/*.cpp)
list(FILTER QUELLEN EXCLUDE REGEX "transport\\.cpp$")
add_library(lqc SHARED hamtoolbox_lq.cpp ${QUELLEN})
target_include_directories(lqc PRIVATE lq_lib/include lq_lib/src)
target_compile_options(lqc PRIVATE -O3)
find_package(Threads REQUIRED)
target_link_libraries(lqc Threads::Threads)
