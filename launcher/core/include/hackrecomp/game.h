// The interface between the hackrecomp core library and one hack's game executable.
//
// The core (libhackrecomp_core) holds everything generic: N64ModernRuntime, RT64, SDL, our runtime functions and the
// launcher logic. It is the only binary that is ever distributed, and contains no game or hack code.
//
// The game executable is built on the player's machine from their own ROM: the N64Recomp / RSPRecomp output plus a
// small main() that describes the game with a HackrecompGame and calls hackrecomp_run(). It is never distributed.
#pragma once
#include <cstddef>
#include <cstdint>

#include "recomp.h"
#include "librecomp/sections.h"
#include "librecomp/rsp.hpp"

// Raised whenever HackrecompGame or the runtime functions generated code calls change incompatibly. The core refuses
// game executables built against another version.
#define HACKRECOMP_GAME_ABI 1

#if defined(_WIN32)
#  if defined(HACKRECOMP_CORE_BUILD)
#    define HACKRECOMP_CORE_API __declspec(dllexport)
#  else
#    define HACKRECOMP_CORE_API __declspec(dllimport)
#  endif
#else
#  define HACKRECOMP_CORE_API __attribute__((visibility("default")))
#endif

struct HackrecompGame {
    uint32_t abi;                      // HACKRECOMP_GAME_ABI

    const char *name;                  // display name (window title, messages)
    const char *save_id;               // the package's save_id: data folder, the same in every release
    uint32_t save_format;              // the package's save_format

    uint64_t rom_xxh3;                 // identity of the ROM the code was recompiled from; only it is accepted
    const char *rom_internal_name;

    gpr entrypoint_address;
    recomp_func_t *entrypoint;
    SectionTableEntry *sections;       // N64Recomp's recomp_overlays.inl
    size_t num_sections;
    int *overlay_sections_by_index;
    size_t num_overlay_sections;
    RspUcodeFunc *audio_ucode;         // RSPRecomp output for the audio microcode
};

// Runs the game until the player quits. Does not return normally: on quit the process exits.
extern "C" HACKRECOMP_CORE_API int hackrecomp_run(int argc, char **argv, const HackrecompGame *game);
