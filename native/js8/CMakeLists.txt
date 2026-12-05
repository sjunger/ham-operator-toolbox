# JS8 (JS8Call, GPL-3.0): Decoder und Encoder aus JS8.cpp als gemeinsame Bibliothek libjs8c für HAM Operator Toolbox.
# JS8.cpp bleibt unverändert; der Qt-Worker (Abschnitt „Worker“ bis „Public Interface - Encoding“) wird beim
# Bauen herausgeschnitten, die übrigen Qt-Kopfdateien ersetzt qtstub/. Eigen kommt aus vendor/Eigen
# (tools/js8_quellen.sh), FFTW und Boost aus Homebrew bzw. dem System.
cmake_minimum_required(VERSION 3.18)
project(hamtoolbox_js8 LANGUAGES CXX)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_library(FFTW3F fftw3f HINTS /opt/homebrew/lib /usr/local/lib REQUIRED)
find_path(FFTW3_INC fftw3.h HINTS /opt/homebrew/include /usr/local/include REQUIRED)
find_path(BOOST_INC boost/crc.hpp HINTS /opt/homebrew/include /usr/local/include REQUIRED)
get_filename_component(PROJEKT "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)
if(NOT EXISTS "${PROJEKT}/vendor/Eigen/Dense")
  message(FATAL_ERROR "vendor/Eigen fehlt – erst tools/js8_quellen.sh ausführen")
endif()
file(READ js8call/JS8.cpp QUELLE)
string(FIND "${QUELLE}" "// Worker\n" ANFANG)
string(FIND "${QUELLE}" "// Public Interface - Encoding" ENDE)
if(ANFANG LESS 0 OR ENDE LESS ANFANG)
  message(FATAL_ERROR "JS8.cpp: Abschnitt Worker nicht gefunden – Quelle geändert?")
endif()
string(SUBSTRING "${QUELLE}" 0 ${ANFANG} TEIL1)
string(SUBSTRING "${QUELLE}" ${ENDE} -1 TEIL2)
# JS8.cpp bindet <optional> nicht selbst ein; libc++ (macOS) liefert es über andere Kopfdateien mit, libstdc++ (GCC
# unter Linux und MinGW) nicht.
file(WRITE ${CMAKE_BINARY_DIR}/JS8_kern.cpp "#include <optional>\n${TEIL1}${TEIL2}")
add_library(js8c SHARED hamtoolbox_js8.cpp)
target_include_directories(js8c PRIVATE ${CMAKE_BINARY_DIR} js8call qtstub ${PROJEKT} ${FFTW3_INC} ${BOOST_INC})
target_compile_options(js8c PRIVATE -O2 -Wno-deprecated-declarations)
target_link_libraries(js8c PRIVATE ${FFTW3F})
if(WIN32)
  target_compile_definitions(js8c PRIVATE _USE_MATH_DEFINES)   # M_PI in MinGW
endif()
