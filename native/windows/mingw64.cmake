# CMake-Toolchain: Windows x86_64 mit MinGW-w64 querübersetzen (macOS: brew install mingw-w64; Linux: Paket
# mingw-w64 bzw. gcc-mingw-w64 und gfortran-mingw-w64). Benutzt von native/bauen_windows.sh.
set(CMAKE_SYSTEM_NAME Windows)
set(CMAKE_SYSTEM_PROCESSOR x86_64)
set(TRIPEL x86_64-w64-mingw32)
set(CMAKE_C_COMPILER ${TRIPEL}-gcc)
set(CMAKE_CXX_COMPILER ${TRIPEL}-g++)
set(CMAKE_Fortran_COMPILER ${TRIPEL}-gfortran)
set(CMAKE_RC_COMPILER ${TRIPEL}-windres)
# Bibliotheken und Kopfdateien nur im Zielsystem-Präfix (FFTW für Windows) suchen, Programme auf dem Bauhost
set(CMAKE_FIND_ROOT_PATH ${HAMTOOLBOX_WIN_PREFIX})
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
