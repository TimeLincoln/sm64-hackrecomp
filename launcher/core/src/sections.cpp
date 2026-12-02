// Registers the game's recompiled code sections with librecomp.
//
// librecomp assumes boot code is copied contiguously from ROM 0x1000 to the entry point (IPL3's 1 MB copy) and
// registers sections inside that range at entry + (rom - 0x1000). HackerSM64 instead loads segments such as
// `engine` and `goddard` itself, at fixed linked addresses. Those sections are kept away from librecomp's loader
// and their functions are registered at their linked addresses once the runtime has initialised.
#include "hackrecomp/game.h"
#include "hackrecomp_glue.h"
#include "librecomp/overlays.hpp"
#include "sections.hpp"
#include <vector>

namespace {
std::vector<SectionTableEntry> boot_sections;
std::vector<const SectionTableEntry *> fixed_sections;
}

void hackrecomp_register_sections(const HackrecompGame &game) {
    const int64_t entry = (int32_t)game.entrypoint_address;
    for (size_t i = 0; i < game.num_sections; i++) {
        const SectionTableEntry &s = game.sections[i];
        if ((int64_t)(int32_t)s.ram_addr - entry == (int64_t)s.rom_addr - 0x1000) boot_sections.push_back(s);
        else fixed_sections.push_back(&s);
    }
    recomp::overlays::register_overlays(
        { boot_sections.data(), boot_sections.size(), game.num_sections },
        { game.overlay_sections_by_index, game.num_overlay_sections });
}

// GameEntry::on_init_callback: runs after librecomp's init, before the entry point. Also opens the I/O region.
void hackrecomp_register_fixed_sections(uint8_t *rdram, recomp_context *) {
    hackrecomp_memory_init(rdram);
    for (const SectionTableEntry *s : fixed_sections)
        for (size_t f = 0; f < s->num_funcs; f++)
            recomp::overlays::add_loaded_function((int32_t)s->ram_addr + (int32_t)s->funcs[f].offset, s->funcs[f].func);
}
