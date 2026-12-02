// Entry point of one hack's game executable. Everything here describes the locally recompiled game; all runtime
// code lives in the hackrecomp core library. Built on the player's machine from their own ROM, never distributed.
#include "hackrecomp/game.h"
#include "recomp_overlays.inl"   // N64Recomp: section_table, num_sections, overlay_sections_by_index
#include "rom_identity.h"        // generated at build time from the ROM the code was recompiled from

extern "C" void recomp_entrypoint(uint8_t *rdram, recomp_context *ctx);
gpr get_entrypoint_address();
RspExitReason aspMain(uint8_t *rdram, uint32_t ucode_addr);

int main(int argc, char **argv) {
    HackrecompGame game{};
    game.abi = HACKRECOMP_GAME_ABI;
    game.name = HACKRECOMP_GAME_NAME;
    game.save_id = HACKRECOMP_GAME_ID;
    game.save_format = HACKRECOMP_SAVE_FORMAT;
    game.rom_xxh3 = HACKRECOMP_ROM_XXH3;
    game.rom_internal_name = HACKRECOMP_ROM_INTERNAL_NAME;
    game.entrypoint_address = get_entrypoint_address();
    game.entrypoint = recomp_entrypoint;
    game.sections = section_table;
    game.num_sections = num_sections;
    game.overlay_sections_by_index = overlay_sections_by_index;
    game.num_overlay_sections = sizeof(overlay_sections_by_index) / sizeof(overlay_sections_by_index[0]);
    game.audio_ucode = aspMain;
    return hackrecomp_run(argc, argv, &game);
}
