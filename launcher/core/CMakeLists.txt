# hackrecomp core: N64ModernRuntime + RT64 + SDL2 + our runtime, as one shared library (libhackrecomp_core).
#
# This is the only part of a game that is ever distributed. It contains no game or hack code: each hack's game
# executable (launcher/game) is built on the player's machine from their own ROM and links against this library.
#
#   cmake -S launcher/core -B <build> -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
#         -DHACKRECOMP_THIRD_PARTY=<dir with N64ModernRuntime and rt64> -DCMAKE_INSTALL_PREFIX=<core dir>
#   cmake --build <build> && cmake --install <build> --component hackrecomp_core
#
# (--component keeps out the install files of bundled third-party projects, such as RT64's copy of zstd.)
#
# The install holds lib/ (the library), include/ (headers the generated code and game main need), bin/ (the ROM
# identity tool) and lib/cmake/hackrecomp_core (the CMake package launcher/game finds).
cmake_minimum_required(VERSION 3.24)
project(hackrecomp_core VERSION 0.1.0 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_C_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)   # the static runtime libraries go into a shared library
include(GNUInstallDirs)

set(HACKRECOMP_THIRD_PARTY "" CACHE PATH "Directory containing N64ModernRuntime and rt64")
if(NOT IS_DIRECTORY "${HACKRECOMP_THIRD_PARTY}")
    message(FATAL_ERROR "HACKRECOMP_THIRD_PARTY must point to a directory")
endif()
get_filename_component(HACKRECOMP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)
set(N64MR "${HACKRECOMP_THIRD_PARTY}/N64ModernRuntime")

# ---- third-party: the runtime and the renderer ----
add_subdirectory("${N64MR}" N64ModernRuntime)
set(RT64_STATIC ON CACHE BOOL "" FORCE)
if(CMAKE_SYSTEM_NAME MATCHES "Linux")
    set(RT64_SDL_WINDOW_VULKAN ON CACHE BOOL "" FORCE)   # RT64 takes an SDL_Window, as ultramodern does on Linux
endif()
add_subdirectory("${HACKRECOMP_THIRD_PARTY}/rt64" rt64)
find_package(SDL2 REQUIRED)

# ---- the core library ----
file(GLOB RUNTIME_SRC "${HACKRECOMP_ROOT}/runtime/*.c" "${HACKRECOMP_ROOT}/runtime/*.cpp")
add_library(hackrecomp_core SHARED
    src/core.cpp
    src/sections.cpp
    src/rt64_context.cpp
    ${RUNTIME_SRC})
target_compile_definitions(hackrecomp_core PRIVATE
    HACKRECOMP_CORE_BUILD
    HLSL_CPU)   # RT64's headers share types with its shaders; on the CPU side they need this, as in RT64's own build
if(CMAKE_SYSTEM_NAME MATCHES "Linux")
    target_compile_definitions(hackrecomp_core PRIVATE RT64_SDL_WINDOW_VULKAN PLUME_SDL_VULKAN_ENABLED)
endif()
target_include_directories(hackrecomp_core PRIVATE
    ${SDL2_INCLUDE_DIRS}
    "${HACKRECOMP_THIRD_PARTY}/rt64/src"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/hlslpp/include"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/plume")

# Headers shared with the game executable: the interface, our runtime headers (inlined into generated code), and
# the N64Recomp / librecomp / ultramodern headers the generated code includes.
set(PUBLIC_INCLUDE_DIRS
    "${CMAKE_CURRENT_SOURCE_DIR}/include"
    "${HACKRECOMP_ROOT}/runtime"
    "${N64MR}/N64Recomp/include"
    "${N64MR}/librecomp/include"
    "${N64MR}/ultramodern/include"
    "${N64MR}/thirdparty/sse2neon")
foreach(d ${PUBLIC_INCLUDE_DIRS})
    target_include_directories(hackrecomp_core PUBLIC "$<BUILD_INTERFACE:${d}>")
endforeach()
target_include_directories(hackrecomp_core INTERFACE "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}/hackrecomp_core>")

# Generated game code calls into librecomp and ultramodern (the libultra replacements, function lookup, threads),
# usually through functions the core itself never calls, so both are linked whole and their symbols exported.
target_link_libraries(hackrecomp_core PRIVATE
    "$<LINK_LIBRARY:WHOLE_ARCHIVE,librecomp,ultramodern>"
    rt64 ${SDL2_LIBRARIES})
if(CMAKE_SYSTEM_NAME MATCHES "Linux")
    target_link_options(hackrecomp_core PRIVATE -Wl,--no-undefined)   # the core must not depend on any game
endif()
set_target_properties(hackrecomp_core PROPERTIES
    VERSION ${PROJECT_VERSION} SOVERSION ${PROJECT_VERSION_MAJOR}
    INSTALL_RPATH "$ORIGIN")

# Identity of a ROM (hash, size, internal name), used by game builds to bake in which ROM their code came from.
# (When cross-compiling, this tool must come from a core built for the host.)
add_executable(hackrecomp_rom_identity tools/rom_identity.cpp)
target_include_directories(hackrecomp_rom_identity PRIVATE "${N64MR}/thirdparty/xxHash")

# ---- install: the library, headers and the package launcher/game uses ----
set(CMAKE_INSTALL_DEFAULT_COMPONENT_NAME hackrecomp_core)
install(TARGETS hackrecomp_core hackrecomp_rom_identity EXPORT hackrecomp_core_targets
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
set(INC "${CMAKE_INSTALL_INCLUDEDIR}/hackrecomp_core")
install(DIRECTORY include/ DESTINATION ${INC})
install(FILES "${HACKRECOMP_ROOT}/runtime/hackrecomp_recomp.h" "${HACKRECOMP_ROOT}/runtime/hackrecomp_glue.h"
              "${HACKRECOMP_ROOT}/runtime/hackrecomp_abicheck.h" "${N64MR}/N64Recomp/include/recomp.h"
              "${N64MR}/thirdparty/sse2neon/sse2neon.h"
        DESTINATION ${INC})
install(DIRECTORY "${N64MR}/librecomp/include/" "${N64MR}/ultramodern/include/" DESTINATION ${INC})
install(FILES "${HACKRECOMP_ROOT}/LICENSE" "${HACKRECOMP_ROOT}/THIRD_PARTY_NOTICES.md"
        DESTINATION ${CMAKE_INSTALL_DATADIR}/doc/hackrecomp_core)
install(EXPORT hackrecomp_core_targets NAMESPACE hackrecomp:: DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/hackrecomp_core)
include(CMakePackageConfigHelpers)
configure_package_config_file(cmake/hackrecomp_coreConfig.cmake.in
    "${CMAKE_CURRENT_BINARY_DIR}/hackrecomp_coreConfig.cmake"
    INSTALL_DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/hackrecomp_core)
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/hackrecomp_coreConfigVersion.cmake"
    COMPATIBILITY SameMinorVersion)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/hackrecomp_coreConfig.cmake"
              "${CMAKE_CURRENT_BINARY_DIR}/hackrecomp_coreConfigVersion.cmake"
        DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/hackrecomp_core)
