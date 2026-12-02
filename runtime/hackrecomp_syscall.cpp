// MIPS `syscall` in recompiled code. HackerSM64 only uses it in __n64Assert(file, line, message), which stores its
// arguments and traps into the crash screen; the arguments are still in a0-a2. Show them and stop the game.
#include "hackrecomp_recomp.h"
#include "ultramodern/error_handling.hpp"
#include <cstdio>
#include <cstdlib>
#include <string>

static std::string guest_string(uint8_t *rdram, gpr addr) {
    std::string s;
    if ((uint32_t)addr < 0x80000000u || (uint32_t)addr >= 0x80800000u) return "?";   // only plain RDRAM
    for (uint32_t i = 0; i < 512; i++) {
        char c = (char)MEM_BU(i, addr);
        if (!c) break;
        s += c;
    }
    return s;
}

extern "C" void recomp_syscall_handler(uint8_t *rdram, recomp_context *ctx, int32_t instruction_vram) {
    char msg[1400];
    snprintf(msg, sizeof msg, "The game stopped on an assertion (syscall at 0x%08X):\n\n%s\n\n%s:%u",
             (uint32_t)instruction_vram, guest_string(rdram, ctx->r6).c_str(),
             guest_string(rdram, ctx->r4).c_str(), (uint32_t)ctx->r5);
    ultramodern::error_handling::message_box(msg);
    std::exit(EXIT_FAILURE);
}
