#include "hackrecomp_recomp.h"
#include "funcs.h"
#include "librecomp/sections.h"

static FuncEntry section_0_main_funcs[] = {
    { .func = recomp_entrypoint, .offset = 0x00000000, .rom_size = 0x00000010 },
    { .func = smoke_main, .offset = 0x00000010, .rom_size = 0x00000010 },
};
static SectionTableEntry section_table[] = {
    { .rom_addr = 0x00001000, .ram_addr = 0x80000400, .size = 0x00000020, .funcs = section_0_main_funcs, .num_funcs = ARRLEN(section_0_main_funcs), .relocs = nullptr, .num_relocs = 0, .index = 0, .got_ram_addr = std::nullopt },
};
const size_t num_sections = 1;
static int overlay_sections_by_index[] = {
    -1,
};
