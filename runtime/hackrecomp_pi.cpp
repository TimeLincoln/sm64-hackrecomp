// Peripheral/serial-interface calls HackerSM64 makes that the runtime doesn't provide. All of them appear in
// HackerSM64's emulator detection; v2.4.0 calls the PI IO pair even on the console path (its libpl probe).
#include "ultramodern/ultra64.h"
#include "librecomp/helpers.hpp"
#include "librecomp/game.hpp"
#include "librecomp/addresses.hpp"

// osPiReadIo(u32 devAddr, u32 *data): cartridge ROM reads return ROM words; anything else reads as 0 (open bus).
// 0 matters for detection: libpl's register (0x1FFB0000) must not answer 0x00500000, so no Parallel Launcher.
extern "C" void osPiReadIo_recomp(uint8_t* rdram, recomp_context* ctx) {
    uint32_t addr = (uint32_t)ctx->r4 & 0x1FFFFFFC;
    gpr out = ctx->r5;
    uint32_t value = 0;
    auto rom = recomp::get_rom();
    if (addr >= recomp::rom_base && addr - recomp::rom_base + 4 <= rom.size()) {
        const uint8_t* p = rom.data() + (addr - recomp::rom_base);
        value = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
    }
    MEM_W(0, out) = (int32_t)value;
    _return<s32>(ctx, 0);
}

// osPiWriteIo(u32 devAddr, u32 data): nothing listens on the PI bus in the PC port.
extern "C" void osPiWriteIo_recomp(uint8_t* rdram, recomp_context* ctx) {
    (void)rdram;
    _return<s32>(ctx, 0);
}

// Raw SI access: only HackerSM64's emulator probes use these once controller reads go through the runtime.
extern "C" void __osSiGetAccess_recomp(uint8_t* rdram, recomp_context* ctx) { (void)rdram; (void)ctx; }
extern "C" void __osSiRelAccess_recomp(uint8_t* rdram, recomp_context* ctx) { (void)rdram; (void)ctx; }
extern "C" void __osSiRawStartDma_recomp(uint8_t* rdram, recomp_context* ctx) {
    (void)rdram;
    _return<s32>(ctx, 0);
}
