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
if(WIN32)
    # RT64 builds against the SDL2 it bundles for Windows (x64); the core uses the same one and ships its DLL.
    set(SDL2_DIR_WIN "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/mupen64plus-win32-deps/SDL2-2.26.3")
    set(SDL2_INCLUDE_DIRS "${SDL2_DIR_WIN}/include")
    set(SDL2_LIBRARIES "${SDL2_DIR_WIN}/lib/x64/SDL2.lib")
    set(SDL2_RUNTIME "${SDL2_DIR_WIN}/lib/x64/SDL2.dll")
    # RT64 compiles shaders at runtime with DXC on Windows; its DLLs go beside the game
    set(DXC_RUNTIME "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/dxc/bin/x64/dxcompiler.dll"
                    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/dxc/bin/x64/dxil.dll")
    # dmem is read by each game's recompiled audio microcode: exported from the DLL (patches/N64ModernRuntime/0003)
    target_compile_definitions(librecomp PRIVATE "RECOMP_RSP_DATA_API=__declspec(dllexport)")
else()
    find_package(SDL2 REQUIRED)
endif()

# Headers shared with the game executable: the interface, our runtime headers (inlined into generated code), and
# the N64Recomp / librecomp / ultramodern headers the generated code includes.
set(PUBLIC_INCLUDE_DIRS
    "${CMAKE_CURRENT_SOURCE_DIR}/include"
    "${HACKRECOMP_ROOT}/runtime"
    "${N64MR}/N64Recomp/include"
    "${N64MR}/librecomp/include"
    "${N64MR}/ultramodern/include"
    "${N64MR}/thirdparty/sse2neon")

# ---- our runtime (libultra functions, TLB, memory, controller glue) ----
file(GLOB RUNTIME_SRC "${HACKRECOMP_ROOT}/runtime/*.c" "${HACKRECOMP_ROOT}/runtime/*.cpp")
add_library(hackrecomp_runtime STATIC ${RUNTIME_SRC})
target_compile_definitions(hackrecomp_runtime PRIVATE HACKRECOMP_CORE_BUILD)
target_include_directories(hackrecomp_runtime PRIVATE ${PUBLIC_INCLUDE_DIRS})
target_link_libraries(hackrecomp_runtime PRIVATE librecomp ultramodern)

# ---- the core library ----
add_library(hackrecomp_core SHARED
    src/core.cpp
    src/sections.cpp
    src/rt64_context.cpp)
target_compile_definitions(hackrecomp_core PRIVATE
    HACKRECOMP_CORE_BUILD
    HLSL_CPU)   # RT64's headers share types with its shaders; on the CPU side they need this, as in RT64's own build
if(CMAKE_SYSTEM_NAME MATCHES "Linux")
    target_compile_definitions(hackrecomp_core PRIVATE RT64_SDL_WINDOW_VULKAN PLUME_SDL_VULKAN_ENABLED)
endif()
if(WIN32)
    # as in RT64's own build: no min/max macros from windows.h (RT64's headers use std::min/max), and no
    # prfchwintrin.h, which clashes with RT64's intrinsics headers
    target_compile_definitions(hackrecomp_core PRIVATE NOMINMAX __PRFCHWINTRIN_H)
    target_compile_definitions(hackrecomp_runtime PRIVATE NOMINMAX)
endif()
target_include_directories(hackrecomp_core PRIVATE
    ${SDL2_INCLUDE_DIRS}
    "${HACKRECOMP_THIRD_PARTY}/rt64/src"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/hlslpp/include"
    "${HACKRECOMP_THIRD_PARTY}/rt64/src/contrib/plume")

foreach(d ${PUBLIC_INCLUDE_DIRS})
    target_include_directories(hackrecomp_core PUBLIC "$<BUILD_INTERFACE:${d}>")
endforeach()
target_include_directories(hackrecomp_core INTERFACE "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}/hackrecomp_core>")
if(WIN32)
    target_compile_definitions(hackrecomp_core INTERFACE "RECOMP_RSP_DATA_API=__declspec(dllimport)")
endif()

# Generated game code calls into librecomp, ultramodern and our runtime (the libultra replacements, function lookup,
# threads), usually through functions the core itself never calls, so all three are included whole and exported:
# on Windows through a generated export list (cmake/make_def.cmake), elsewhere by linking them whole.
set(GAME_FACING_LIBS librecomp ultramodern hackrecomp_runtime)
if(WIN32)
    get_filename_component(LLVM_BIN "${CMAKE_CXX_COMPILER}" DIRECTORY)
    find_program(LLVM_NM llvm-nm HINTS "${LLVM_BIN}" REQUIRED)
    set(CORE_DEF "${CMAKE_CURRENT_BINARY_DIR}/hackrecomp_core.def")
    add_custom_command(OUTPUT "${CORE_DEF}"
        COMMAND ${CMAKE_COMMAND} -DNM=${LLVM_NM} -DOUT=${CORE_DEF}
                "-DLIBS=$<TARGET_FILE:librecomp>;$<TARGET_FILE:ultramodern>;$<TARGET_FILE:hackrecomp_runtime>"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/cmake/make_def.cmake"
        DEPENDS ${GAME_FACING_LIBS} cmake/make_def.cmake
        COMMENT "Listing the core's exports")
    target_sources(hackrecomp_core PRIVATE "${CORE_DEF}")
    target_link_libraries(hackrecomp_core PRIVATE ${GAME_FACING_LIBS} rt64 ${SDL2_LIBRARIES})
    # third-party targets link SDL2 / SDL2main by bare name
    target_link_directories(hackrecomp_core PRIVATE "${SDL2_DIR_WIN}/lib/x64")
else()
    target_link_libraries(hackrecomp_core PRIVATE "$<LINK_LIBRARY:WHOLE_ARCHIVE,${GAME_FACING_LIBS}>"
                                                  rt64 ${SDL2_LIBRARIES})
endif()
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
if(WIN32)
    install(FILES ${SDL2_RUNTIME} ${DXC_RUNTIME} DESTINATION ${CMAKE_INSTALL_BINDIR})
endif()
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
