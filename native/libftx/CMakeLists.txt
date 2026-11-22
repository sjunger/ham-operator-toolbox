cmake_minimum_required(VERSION 3.18)
project(libftx LANGUAGES C CXX)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

# libftx -- FT8/FT4-Decoder als eigenständige C++-Bibliothek, ohne Qt.
# Port des Python-Projekts "FTx-Decoder"; dieses dient als Referenz.

add_library(ftx STATIC
    src/tables.cpp
    src/protocol.cpp
    src/message.cpp
    src/ldpc.cpp
    src/osd.cpp
    src/numeric.cpp
    src/demod.cpp
    src/encoder.cpp
    src/subtract.cpp
    src/apriori.cpp
    src/audio.cpp
    src/decoder.cpp
)
target_include_directories(ftx
    PUBLIC include
    PRIVATE src third_party/pocketfft)
target_compile_features(ftx PUBLIC cxx_std_17)
find_package(Threads REQUIRED)
target_link_libraries(ftx PUBLIC Threads::Threads)
# pocketfft ohne eigene Fäden und ohne Plan-Cache (Pläne verwalten wir selbst)
target_compile_definitions(ftx PRIVATE POCKETFFT_NO_MULTITHREADING)
set_target_properties(ftx PROPERTIES POSITION_INDEPENDENT_CODE ON)

# HAM Operator Toolbox: C-Schnittstelle als gemeinsame Bibliothek für Python (ctypes)
# Q65-Codec aus WSJT-X (C, GPL-3.0), mit in dieselbe Bibliothek
enable_language(C)
add_library(q65 STATIC ../q65/q65.c ../q65/qra15_65_64_irr_e23.c ../q65/qracodes.c ../q65/npfwht.c
            ../q65/pdmath.c ../q65/q65_capi.c)
target_include_directories(q65 PRIVATE ../q65)
set_target_properties(q65 PROPERTIES POSITION_INDEPENDENT_CODE ON)

add_library(ftxc SHARED src/ftx_capi.cpp)
target_link_libraries(ftxc PRIVATE ftx q65)
if(APPLE)
  target_link_options(ftxc PRIVATE -Wl,-force_load,$<TARGET_FILE:q65>)
else()
  target_link_options(ftxc PRIVATE -Wl,--whole-archive $<TARGET_FILE:q65> -Wl,--no-whole-archive)
endif()

add_executable(ftx-decode tools/ftx_decode.cpp)
target_link_libraries(ftx-decode PRIVATE ftx)

add_executable(ftx-msg tools/ftx_msg.cpp)
target_link_libraries(ftx-msg PRIVATE ftx)

if(BUILD_TESTING)
    add_executable(ftx-selftest tests/selftest.cpp)
    target_link_libraries(ftx-selftest PRIVATE ftx)
    target_compile_definitions(ftx-selftest PRIVATE
        FTX_TEST_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data")
    add_test(NAME ftx-selftest COMMAND ftx-selftest)
endif()
