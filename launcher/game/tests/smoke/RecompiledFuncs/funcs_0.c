#include "funcs.h"

RECOMP_FUNC void recomp_entrypoint(uint8_t* rdram, recomp_context* ctx) {
    ctx->r29 = S32(0x80200000);
    smoke_main(rdram, ctx);
}

RECOMP_FUNC void smoke_main(uint8_t* rdram, recomp_context* ctx) {
    /* runtime functions the core provides */
    ctx->r4 = S32(0x80100000); ctx->r5 = S32(0x80100100); ctx->r6 = 1;
    osCreateMesgQueue_recomp(rdram, ctx);
    ctx->r4 = S32(0x80100200); ctx->r5 = 0; ctx->r6 = 0x40;
    memset_recomp(rdram, ctx);
    osMapTLB_recomp(rdram, ctx);
    sprintf_recomp(rdram, ctx);
    yield_self_1ms(rdram);
    /* guest memory through the TLB table (KUSEG address) and KSEG0 */
    MEM_W(0, S32(0x04000000)) = MEM_W(0, S32(0x80100000));
    /* function lookup */
    LOOKUP_FUNC(0x80000400)(rdram, ctx);
}
