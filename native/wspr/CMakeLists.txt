# WSPR aus WSJT-X (lib/wsprd, unverändert): Dekoder wsprd als Programm (wie WSJT-X es aufruft) und libwsprc mit der
# Kodierung (get_wspr_channel_symbols) für das Senden.
cmake_minimum_required(VERSION 3.16)
project(hamtoolbox_wspr C Fortran)
find_library(FFTW3F fftw3f PATHS /opt/homebrew/lib /usr/local/lib REQUIRED)
find_path(FFTW3_INC fftw3.h PATHS /opt/homebrew/include /usr/local/include REQUIRED)
set(CMAKE_C_FLAGS "${CMAKE_C_FLAGS} -O3 -Wno-unused-result")
set(W ${CMAKE_SOURCE_DIR}/wsjtx)
add_executable(hamtoolbox-wsprd ${W}/wsprd.c ${W}/wsprsim_utils.c ${W}/wsprd_utils.c ${W}/tab.c ${W}/fano.c
               ${W}/jelinek.c ${W}/nhash.c ${W}/indexx.f90 ${W}/osdwspr.f90)
target_include_directories(hamtoolbox-wsprd PRIVATE ${FFTW3_INC} ${W})
target_link_libraries(hamtoolbox-wsprd ${FFTW3F} m)
set_target_properties(hamtoolbox-wsprd PROPERTIES LINKER_LANGUAGE Fortran)
add_library(wsprc SHARED ${CMAKE_SOURCE_DIR}/hamtoolbox_wspr.c ${W}/wsprsim_utils.c ${W}/wsprd_utils.c ${W}/tab.c ${W}/fano.c ${W}/nhash.c)
target_include_directories(wsprc PRIVATE ${W})
