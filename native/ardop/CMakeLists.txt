# ARDOP-Modem ardopcf (MIT, github.com/pflarue/ardop, Commit e27af04, unveränderte Dateien) als Hilfsprogramm
# hamtoolbox-ardop: Ton und Befehle über stdin/stdout statt Soundkarte und TCP-Ports (hamtoolbox_ardop.c).
cmake_minimum_required(VERSION 3.16)
project(hamtoolbox_ardop C)
set(A ${CMAKE_SOURCE_DIR}/ardopcf)
file(GLOB KERN ${A}/src/common/*.c)
add_executable(hamtoolbox-ardop ${CMAKE_SOURCE_DIR}/hamtoolbox_ardop.c ${KERN} ${A}/lib/rockliff/rrs.c)
target_include_directories(hamtoolbox-ardop PRIVATE ${A}/src ${A}/lib)
# alter C-Stil des Originals: Warnungen aus, implizite Deklarationen zulassen (neue Compiler brechen sonst ab)
target_compile_options(hamtoolbox-ardop PRIVATE -std=gnu11 -w -fcommon -fno-strict-aliasing -fwrapv
  -Wno-error=implicit-function-declaration -Wno-error=implicit-int -Wno-error=int-conversion
  -Wno-error=incompatible-pointer-types)
if(WIN32)
  target_link_libraries(hamtoolbox-ardop ws2_32 winmm)
else()
  target_link_libraries(hamtoolbox-ardop m)
endif()
