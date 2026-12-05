# JTTY aus WSJT-X 3.2.0-rc1 (Fortran, GPL-3.0) als gemeinsame Bibliothek für HAM Operator Toolbox.
cmake_minimum_required(VERSION 3.18)
project(hamtoolbox_jtty LANGUAGES Fortran C)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
option(HAMTOOLBOX_OPENMP "Fortran-Teile mit OpenMP (MinGW von Homebrew hat kein libgomp)" ON)
if(HAMTOOLBOX_OPENMP)
  set(OMP -fopenmp)
else()
  set(OMP "")
endif()
find_library(FFTW3F fftw3f HINTS /opt/homebrew/lib /usr/local/lib REQUIRED)
find_library(FFTW3F_THREADS fftw3f_threads HINTS /opt/homebrew/lib /usr/local/lib)
find_path(FFTW3_INC fftw3.f03 HINTS /opt/homebrew/include /usr/local/include)

set(W wsjtx)
set(QUELLEN
  ${W}/crc.f90 ${W}/fftw3mod.f90 ${W}/packjt77_schema.f90 ${W}/packjt77_grammar.f90 ${W}/packjt77.f90
  ${W}/jtty_source_codec.f90 ${W}/jtty_mod.f90 ${W}/jtty_tbcc_code_profile.f90 ${W}/jtty_tbcc_list_decoder.f90
  ${W}/tbcc.f90 ${W}/jtty_tbcc_decoder.f90 ${W}/jtty_payload_correlators.f90 ${W}/jtty_fec_mod.f90
  ${W}/jttycom.f90 ${W}/jtty_mdecode.f90
  ${W}/chkcall.f90 ${W}/four2a.f90 ${W}/smo121.f90 ${W}/twkfreq.f90
  ${W}/jtty_decode.f90 ${W}/rjtty_sub.f90 ${W}/jtty_peakup.f90 ${W}/jtty_block_pow.f90 ${W}/ana64a.f90
  ${W}/genjtty.f90 ${W}/gen_jttywave.f90 ${W}/gen_syncwave.f90 ${W}/subtract_jtty.f90
  ${W}/db.f90 ${W}/gfsk_pulse.f90
  hamtoolbox_jtty.f90)
add_library(jttyc SHARED ${QUELLEN})
target_include_directories(jttyc PRIVATE ${W} ${FFTW3_INC})
target_compile_options(jttyc PRIVATE -O2 -fno-second-underscore -ffree-line-length-none ${OMP})
target_link_options(jttyc PRIVATE ${OMP})
target_link_libraries(jttyc PRIVATE ${FFTW3F} $<$<BOOL:${FFTW3F_THREADS}>:${FFTW3F_THREADS}>)
