# HackRecomp launcher: N64ModernRuntime + RT64 + SDL2, linked with one hack's recompiled code.
#
#   cmake -S launcher -B <build> -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
#         -DHACKRECOMP_THIRD_PARTY=<dir with N64ModernRuntime and rt64> -DHACKRECOMP_GAME_DIR=<recompiled output> \
#         -DHACKRECOMP_GAME_ID=<id> -DHACKRECOMP_GAME_NAME=<display name> -DHACKRECOMP_ROM=<hack.z64>
#
# HACKRECOMP_GAME_DIR holds RecompiledFuncs/ (N64Recomp output) and rsp/aspMain.cpp (RSPRecomp output). That code
# is generated on the player's machine from their own ROM and is never distributed.
cmake_minimum_required(VERSION 3.20)
project(hackrecomp_launcher LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_C_STANDARD 17)

set(HACKRECOMP_THIRD_PARTY "" CACHE PATH "Directory containing N64ModernRuntime and rt64")
set(HACKRECOMP_GAME_DIR "" CACHE PATH "Recompiled game output (RecompiledFuncs/, rsp/)")
set(HACKRECOMP_GAME_ID "hack" CACHE STRING "The package's save_id: the folder players' saves and settings live in, the same for every release of the hack")
set(HACKRECOMP_GAME_NAME "HackRecomp" CACHE STRING "Window title")
set(HACKRECOMP_SAVE_FORMAT "1" CACHE STRING "The package's save_format: when it differs from the last run's, old saves are moved aside")
set(HACKRECOMP_ROM "" CACHE FILEPATH "The hack ROM the game code was recompiled from (.z64); the launcher accepts only this ROM")
foreach(v HACKRECOMP_THIRD_PARTY HACKRECOMP_GAME_DIR)
    if(NOT IS_DIRECTORY "${${v}}")
        message(FATAL_ERROR "${v} must point to a directory")
    endif()
endforeach()
if(NOT HACKRECOMP_GAME_ID MATCHES "^[a-z0-9][a-z0-9-]*$")
    message(FATAL_ERROR "HACKRECOMP_GAME_ID must be a save ID: lowercase letters, digits and dashes")
endif()
if(NOT HACKRECOMP_SAVE_FORMAT MATCHES "^[1-9][0-9]*$")
    message(FATAL_ERROR "HACKRECOMP_SAVE_FORMAT must be a whole number, 1 or more")
endif()
if(NOT EXISTS "${HACKRECOMP_ROM}")
    message(FATAL_ERROR "HACKRECOMP_ROM must point to the hack ROM the game code was recompiled from")
endif()
get_filename_component(HACKRECOMP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/.." ABSOLUTE)

# ---- third-party: the runtime and the renderer ----
add_subdirectory("${HACKRECOMP_THIRD_PARTY}/N64ModernRuntime" N64ModernRuntime)
set(RT64_STATIC ON CACHE BOOL "" FORCE)
if(CMAKE_SYSTEM_NAME MATCHES "Linux")
    set(RT64_SDL_WINDOW_VULKAN ON CACHE BOOL "" FORCE)   # RT64 takes an SDL_Window, as ultramodern does on Linux
endif()
add_subdirectory("${HACKRECOMP_THIRD_PARTY}/rt64" rt64)

find_package(SDL2 REQUIRED)

# ---- the recompiled game (generated locally) and our runtime glue ----
file(GLOB GAME_C "${HACKRECOMP_GAME_DIR}/RecompiledFuncs/funcs_*.c")
file(GLOB RUNTIME_SRC "${HACKRECOMP_ROOT}/runtime/*.c" "${HACKRECOMP_ROOT}/runtime/*.cpp")
add_library(hackrecomp_game STATIC
    ${GAME_C}
    "${HACKRECOMP_GAME_DIR}/RecompiledFuncs/lookup.cpp"
    "${HACKRECOMP_GAME_DIR}/rsp/aspMain.cpp"
    src/game_sections.cpp
    ${RUNTIME_SRC})
target_include_directories(hackrecomp_game PUBLIC
    "${HACKRECOMP_ROOT}/runtime"
    "${HACKRECOMP_GAME_DIR}/RecompiledFuncs"
    "${HACKRECOMP_THIRD_PARTY}/N64ModernRuntime/N64Recomp/include")
target_link_libraries(hackrecomp_game PUBLIC librecomp ultramodern)
# generated code: no warnings, and strict aliasing off as in the other N64Recomp projects
set_source_files_properties(${GAME_C} PROPERTIES COMPILE_OPTIONS "-w;-fno-strict-aliasing")
# the recompiled RSP vector code uses SSE4.1 on x86-64 (ARM goes through sse2neon)
if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64|amd64")
    target_compile_options(hackrecomp_game PRIVATE -msse4.1)
endif()

# Identity of the ROM the code was recompiled from (hash, size, internal name), computed at build time by a
# host-side helper. The launcher refuses any other ROM: recompiled code run against a different ROM would crash.
# (When cross-compiling, this helper must be built for the host instead.)
add_executable(rom_identity tools/rom_identity.cpp)
target_include_directories(rom_identity PRIVATE "${HACKRECOMP_THIRD_PARTY}/N64ModernRuntime/thirdparty/xxHash")
set(ROM_IDENTITY_H "${CMAKE_CURRENT_BINARY_DIR}/generated/rom_identity.h")
add_custom_command(OUTPUT "${ROM_IDENTITY_H}"
    COMMAND ${CMAKE_COMMAND} -E make_directory "${CMAKE_CURRENT_BINARY_DIR}/generated"
    COMMAND rom_identity "${HACKRECOMP_ROM}" "${ROM_IDENTITY_H}"
    DEPENDS rom_identity "${HACKRECOMP_ROM}"
    COMMENT "Computing the identity of ${HACKRECOMP_ROM}")

add_executable(hackrecomp
    src/main.cpp
    src/rt64_context.cpp
    "${ROM_IDENTITY_H}")
target_compile_definitions(hackrecomp PRIVATE
    HLSL_CPU   # RT64's headers share types with its shaders; on the CPU side they need this, as in RT64's own build
    HACKRECOMP_GAME_ID="${HACKRECOMP_GAME_ID}"
    HACKRECOMP_GAME_NAME="${HACKRECOMP_GAME_NAME}"
    HACKRECOMP_SAVE_FORMAT=${HACKRECOMP_SAVE_FORMAT})
target_include_directories(hackrecomp PRIVATE
    "${CMAKE_CURRENT_BINARY_DIR}/generated"
    ${SDL2_INCLUDE_DIRS}
    "${HACKRECOMP_THIRD_PARTY}/rt64/src"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/hlslpp/include"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/plume"
    "${HACKRECOMP_THIRD_PARTY}/N64ModernRuntime/thirdparty/xxHash")
target_link_libraries(hackrecomp PRIVATE hackrecomp_game rt64 ${SDL2_LIBRARIES})
if(CMAKE_SYSTEM_NAME MATCHES "Linux")
    target_compile_definitions(hackrecomp PRIVATE RT64_SDL_WINDOW_VULKAN PLUME_SDL_VULKAN_ENABLED)
endif()
