# One hack's game executable: the code recompiled from the player's own ROM, linked against the hackrecomp core.
#
# Built on the player's machine and never distributed. It contains only generated code and game_main.cpp; all
# runtime code (N64ModernRuntime, RT64, SDL, our runtime) comes from the separately built core library.
#
#   cmake -S launcher/game -B <build> -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
#         -DCMAKE_PREFIX_PATH=<core dir> -DHACKRECOMP_GAME_DIR=<recompiled output> -DHACKRECOMP_ROM=<hack.z64> \
#         -DHACKRECOMP_GAME_ID=<save_id> -DHACKRECOMP_SAVE_FORMAT=<save_format> -DHACKRECOMP_GAME_NAME=<name>
#
# HACKRECOMP_GAME_DIR holds RecompiledFuncs/ (N64Recomp output) and rsp/aspMain.cpp (RSPRecomp output).
cmake_minimum_required(VERSION 3.20)
project(hackrecomp_game LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_C_STANDARD 17)

find_package(hackrecomp_core 0.1 REQUIRED CONFIG)

set(HACKRECOMP_GAME_DIR "" CACHE PATH "Recompiled game output (RecompiledFuncs/, rsp/)")
set(HACKRECOMP_GAME_ID "hack" CACHE STRING "The package's save_id: the folder players' saves and settings live in, the same for every release of the hack")
set(HACKRECOMP_GAME_NAME "HackRecomp" CACHE STRING "Window title")
set(HACKRECOMP_SAVE_FORMAT "1" CACHE STRING "The package's save_format: when it differs from the last run's, old saves are moved aside")
set(HACKRECOMP_ROM "" CACHE FILEPATH "The hack ROM the game code was recompiled from (.z64); the game accepts only this ROM")
if(NOT IS_DIRECTORY "${HACKRECOMP_GAME_DIR}")
    message(FATAL_ERROR "HACKRECOMP_GAME_DIR must point to a directory")
endif()
if(NOT HACKRECOMP_GAME_ID MATCHES "^[a-z0-9][a-z0-9-]*$")
    message(FATAL_ERROR "HACKRECOMP_GAME_ID must be a save ID: lowercase letters, digits and dashes")
endif()
if(NOT HACKRECOMP_SAVE_FORMAT MATCHES "^[1-9][0-9]*$")
    message(FATAL_ERROR "HACKRECOMP_SAVE_FORMAT must be a whole number, 1 or more")
endif()
if(NOT EXISTS "${HACKRECOMP_ROM}")
    message(FATAL_ERROR "HACKRECOMP_ROM must point to the hack ROM the game code was recompiled from")
endif()

# Identity of the ROM the code was recompiled from, computed at build time with the core's tool. The core refuses
# any other ROM: recompiled code run against a different ROM would crash.
set(ROM_IDENTITY_H "${CMAKE_CURRENT_BINARY_DIR}/generated/rom_identity.h")
add_custom_command(OUTPUT "${ROM_IDENTITY_H}"
    COMMAND ${CMAKE_COMMAND} -E make_directory "${CMAKE_CURRENT_BINARY_DIR}/generated"
    COMMAND hackrecomp::hackrecomp_rom_identity "${HACKRECOMP_ROM}" "${ROM_IDENTITY_H}"
    DEPENDS "${HACKRECOMP_ROM}"
    COMMENT "Computing the identity of ${HACKRECOMP_ROM}")

file(GLOB GAME_C "${HACKRECOMP_GAME_DIR}/RecompiledFuncs/funcs_*.c")
set(ASPMAIN "${HACKRECOMP_GAME_DIR}/rsp/aspMain.cpp")
add_executable(hackrecomp
    game_main.cpp
    ${GAME_C}
    "${HACKRECOMP_GAME_DIR}/RecompiledFuncs/lookup.cpp"
    "${ASPMAIN}"
    "${ROM_IDENTITY_H}")
target_include_directories(hackrecomp PRIVATE
    "${CMAKE_CURRENT_BINARY_DIR}/generated"
    "${HACKRECOMP_GAME_DIR}/RecompiledFuncs")
target_compile_definitions(hackrecomp PRIVATE
    HACKRECOMP_GAME_ID="${HACKRECOMP_GAME_ID}"
    HACKRECOMP_GAME_NAME="${HACKRECOMP_GAME_NAME}"
    HACKRECOMP_SAVE_FORMAT=${HACKRECOMP_SAVE_FORMAT})
target_link_libraries(hackrecomp PRIVATE hackrecomp::hackrecomp_core)
# generated code: no warnings, and strict aliasing off as in the other N64Recomp projects (clang-cl, on Windows,
# never assumes strict aliasing)
if(CMAKE_C_COMPILER_FRONTEND_VARIANT STREQUAL "MSVC")
    set_source_files_properties(${GAME_C} PROPERTIES COMPILE_OPTIONS "/w")
else()
    set_source_files_properties(${GAME_C} PROPERTIES COMPILE_OPTIONS "-w;-fno-strict-aliasing")
endif()
# the recompiled RSP vector code uses SSE4.1 on x86-64 (ARM goes through sse2neon)
if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64|amd64")
    set_source_files_properties("${ASPMAIN}" PROPERTIES COMPILE_OPTIONS "-msse4.1")
endif()
# The executable is named after the save ID. Installed, the game is one folder: the executable with the core's
# runtime libraries beside it (found there through $ORIGIN on Linux, and by Windows' DLL search).
set_target_properties(hackrecomp PROPERTIES OUTPUT_NAME "${HACKRECOMP_GAME_ID}" INSTALL_RPATH "$ORIGIN")
install(TARGETS hackrecomp RUNTIME DESTINATION .)
if(WIN32)
    install(FILES ${HACKRECOMP_CORE_RUNTIME_FILES} DESTINATION .)
    # also next to the executable in the build tree, so it runs from there
    add_custom_command(TARGET hackrecomp POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different ${HACKRECOMP_CORE_RUNTIME_FILES} "$<TARGET_FILE_DIR:hackrecomp>")
else()
    install(IMPORTED_RUNTIME_ARTIFACTS hackrecomp::hackrecomp_core LIBRARY DESTINATION .)
endif()
