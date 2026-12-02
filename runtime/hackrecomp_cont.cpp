// HackerSM64's GameCube-capable controller reads (osContStartReadDataEx / osContGetReadDataEx, v2.1.0+) talk to
// the serial bus directly. Here they forward to the runtime's standard controller path (SDL-backed get_input),
// filling HackerSM64's OSContPadEx the way its own code does for an N64 controller. No added latency: the runtime
// polls input in osContStartReadData and signals completion immediately.
#include "ultramodern/ultra64.h"
#include "ultramodern/ultramodern.hpp"
#include "librecomp/helpers.hpp"

namespace {
constexpr int MAXCONTROLLERS = 4;                 // libultra limit (the runtime defines it privately)
// OSContPadEx (include/n64/PR/os_cont.h, identical in v2.1.0 - v2.4.0)
constexpr int PADEX_SIZE = 10;
constexpr int PADEX_BUTTON = 0, PADEX_STICK_X = 2, PADEX_STICK_Y = 3, PADEX_C_STICK_X = 4, PADEX_C_STICK_Y = 5,
              PADEX_L_TRIG = 6, PADEX_R_TRIG = 7, PADEX_ERRNO = 8;
constexpr u8 NOT_POLLED = 0xFF;
}

extern "C" void osContStartReadDataEx(uint8_t* rdram, recomp_context* ctx) {
    PTR(OSMesgQueue) mq = _arg<0, PTR(OSMesgQueue)>(rdram, ctx);
    _return<s32>(ctx, osContStartReadData(PASS_RDRAM mq));
}

extern "C" void osContGetReadDataEx(uint8_t* rdram, recomp_context* ctx) {
    gpr data = ctx->r4;
    OSContPad pads[MAXCONTROLLERS] = {};
    for (auto& p : pads) p.err_no = NOT_POLLED;     // the runtime only fills the controllers the game enabled
    osContGetReadData(pads);

    for (int c = 0; c < MAXCONTROLLERS; c++) {
        if (pads[c].err_no == NOT_POLLED) continue;
        int base = c * PADEX_SIZE;
        MEM_B(base + PADEX_ERRNO, data) = pads[c].err_no;
        if (pads[c].err_no != 0) continue;         // like HackerSM64: other fields untouched on error
        MEM_H(base + PADEX_BUTTON, data) = pads[c].button;
        MEM_B(base + PADEX_STICK_X, data) = pads[c].stick_x;
        MEM_B(base + PADEX_STICK_Y, data) = pads[c].stick_y;
        MEM_B(base + PADEX_C_STICK_X, data) = 0;   // N64 pad: C buttons are in `button`
        MEM_B(base + PADEX_C_STICK_Y, data) = 0;
        MEM_B(base + PADEX_L_TRIG, data) = 0;
        MEM_B(base + PADEX_R_TRIG, data) = 0;
    }
}
