/* Used only by builds made with hackpack.abicheck: verifies callees preserve s0-s7, fp and sp. */
#pragma once
#include "hackrecomp_recomp.h"
#include <stdio.h>
#include <stdlib.h>

static inline void hackrecomp_abi_fail(const recomp_context *ctx, const gpr *saved, const char *callee,
                                       const char *caller, int line) {
    static const char *names[10] = {"s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "sp", "fp"};
    const gpr now[10] = {ctx->r16, ctx->r17, ctx->r18, ctx->r19, ctx->r20, ctx->r21, ctx->r22, ctx->r23,
                         ctx->r29, ctx->r30};
    fprintf(stderr, "[abicheck] %s (called from %s, line %d) changed:", callee, caller, line);
    for (int i = 0; i < 10; i++)
        if (now[i] != saved[i]) fprintf(stderr, " %s %08X->%08X", names[i], (unsigned)saved[i], (unsigned)now[i]);
    fprintf(stderr, "\n");
    abort();
}

#define HACKRECOMP_ABI_CALL(call, name) do { \
    const gpr _abi[10] = {ctx->r16, ctx->r17, ctx->r18, ctx->r19, ctx->r20, ctx->r21, ctx->r22, ctx->r23, \
                          ctx->r29, ctx->r30}; \
    call; \
    if (ctx->r16 != _abi[0] || ctx->r17 != _abi[1] || ctx->r18 != _abi[2] || ctx->r19 != _abi[3] || \
        ctx->r20 != _abi[4] || ctx->r21 != _abi[5] || ctx->r22 != _abi[6] || ctx->r23 != _abi[7] || \
        ctx->r29 != _abi[8] || ctx->r30 != _abi[9]) \
        hackrecomp_abi_fail(ctx, _abi, name, __func__, __LINE__); \
} while (0)
