/* libultra's C library functions, which N64Recomp leaves to the runtime (`*_recomp`). Guest memory goes through the
 * same translated access as the game (hackrecomp_recomp.h), so strings in TLB-mapped segments work.
 * Calling convention (o32): integer args a0-a3 then the stack at sp+0x10; float args in f12; results in v0 / f0;
 * structs are returned through a hidden pointer in a0.
 *
 * These live in the core library and are fallbacks: when a hack ships its own copy of one of these routines,
 * N64Recomp recompiles it into the game executable, and that copy (the hack's own code) is the one used. */
#include "hackrecomp_recomp.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

static uint8_t rd8(uint8_t *rdram, gpr a) { return MEM_BU(0, a); }
static void wr8(uint8_t *rdram, gpr a, uint8_t v) { MEM_B(0, a) = (int8_t)v; }
static gpr addr(gpr a) { return (gpr)(int32_t)(uint32_t)a; }   /* pointers are sign-extended 32-bit */

/* ---- memory and strings ---- */

void memcpy_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr dst = addr(ctx->r4), src = addr(ctx->r5); uint32_t n = (uint32_t)ctx->r6;
    for (uint32_t i = 0; i < n; i++) wr8(rdram, dst + i, rd8(rdram, src + i));
    ctx->r2 = dst;
}

void memset_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr dst = addr(ctx->r4); uint8_t c = (uint8_t)ctx->r5; uint32_t n = (uint32_t)ctx->r6;
    for (uint32_t i = 0; i < n; i++) wr8(rdram, dst + i, c);
    ctx->r2 = dst;
}

void strlen_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr s = addr(ctx->r4); uint32_t n = 0;
    while (rd8(rdram, s + n)) n++;
    ctx->r2 = n;
}

void strchr_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr s = addr(ctx->r4); uint8_t c = (uint8_t)ctx->r5;
    for (;; s++) {
        uint8_t b = rd8(rdram, s);
        if (b == c) { ctx->r2 = s; return; }
        if (!b) { ctx->r2 = 0; return; }
    }
}

void strcat_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr dst = addr(ctx->r4), src = addr(ctx->r5), d = dst;
    while (rd8(rdram, d)) d++;
    uint8_t b;
    do { b = rd8(rdram, src++); wr8(rdram, d++, b); } while (b);
    ctx->r2 = dst;
}

/* ---- math ---- */

void __sinf_recomp(uint8_t *rdram, recomp_context *ctx) { (void)rdram; ctx->f0.fl = sinf(ctx->f12.fl); }
void __cosf_recomp(uint8_t *rdram, recomp_context *ctx) { (void)rdram; ctx->f0.fl = cosf(ctx->f12.fl); }
void sqrtf_recomp(uint8_t *rdram, recomp_context *ctx)  { (void)rdram; ctx->f0.fl = sqrtf(ctx->f12.fl); }

/* ldiv_t ldiv(long num, long denom): hidden result pointer in a0, num a1, denom a2 */
void ldiv_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr out = addr(ctx->r4); int32_t num = (int32_t)ctx->r5, den = (int32_t)ctx->r6;
    MEM_W(0, out) = den ? num / den : 0;
    MEM_W(4, out) = den ? num % den : num;
    ctx->r2 = out;
}

/* lldiv_t lldiv(long long num, long long denom): hidden pointer a0; num in a2:a3 (8-aligned slots, high word
   first); denom in the stack slots at sp+0x10 */
void lldiv_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr out = addr(ctx->r4);
    int64_t num = (int64_t)((uint64_t)(uint32_t)ctx->r6 << 32 | (uint32_t)ctx->r7);
    int64_t den = (int64_t)((uint64_t)(uint32_t)MEM_W(0x10, ctx->r29) << 32 | (uint32_t)MEM_W(0x14, ctx->r29));
    int64_t q = den ? num / den : 0, r = den ? num % den : num;
    SD(q, 0, out);
    SD(r, 8, out);
    ctx->r2 = out;
}

/* ---- sprintf ---- */

/* o32 variadic argument slots: 0-3 are a0-a3, slot k >= 4 is at sp + 4k. 64-bit values take an aligned pair. */
typedef struct { uint8_t *rdram; recomp_context *ctx; int slot; } va_t;

static uint32_t slot_word(va_t *va, int k) {
    recomp_context *ctx = va->ctx; uint8_t *rdram = va->rdram;
    switch (k) {
        case 0: return (uint32_t)ctx->r4; case 1: return (uint32_t)ctx->r5;
        case 2: return (uint32_t)ctx->r6; case 3: return (uint32_t)ctx->r7;
        default: return (uint32_t)MEM_W(4 * k, ctx->r29);
    }
}
static uint32_t va_u32(va_t *va) { return slot_word(va, va->slot++); }
static uint64_t va_u64(va_t *va) {
    if (va->slot & 1) va->slot++;
    uint64_t hi = slot_word(va, va->slot), lo = slot_word(va, va->slot + 1);
    va->slot += 2;
    return hi << 32 | lo;
}

void sprintf_recomp(uint8_t *rdram, recomp_context *ctx) {
    gpr dst = addr(ctx->r4), fmt = addr(ctx->r5);
    va_t va = { rdram, ctx, 2 };
    char out[4096]; size_t n = 0;
    #define EMIT(...) do { int w = snprintf(out + n, sizeof out - n, __VA_ARGS__); \
                           if (w > 0) n = (n + (size_t)w < sizeof out) ? n + (size_t)w : sizeof out - 1; } while (0)
    for (gpr p = fmt;; ) {
        uint8_t c = rd8(rdram, p++);
        if (!c) break;
        if (c != '%') { if (n + 1 < sizeof out) out[n++] = (char)c; continue; }
        /* collect one conversion spec: flags, width, precision, length, conversion */
        char spec[32] = "%"; int s = 1, longness = 0;
        for (;;) {
            c = rd8(rdram, p++);
            if (c == '*') { s += snprintf(spec + s, sizeof spec - s, "%d", (int32_t)va_u32(&va)); continue; }
            if (strchr("-+ #0123456789.", c) && c) { if (s < 28) spec[s++] = (char)c; continue; }
            if (c == 'l') { longness++; continue; }
            if (c == 'h' || c == 'L' || c == 'z' || c == 't' || c == 'j') continue;
            break;
        }
        if (!c) break;
        spec[s] = 0;
        char f[40];
        switch (c) {
            case 'd': case 'i':
                snprintf(f, sizeof f, "%slld", spec);
                EMIT(f, longness >= 2 ? (long long)(int64_t)va_u64(&va) : (long long)(int32_t)va_u32(&va)); break;
            case 'u': case 'x': case 'X': case 'o':
                snprintf(f, sizeof f, "%sll%c", spec, c);
                EMIT(f, longness >= 2 ? (unsigned long long)va_u64(&va) : (unsigned long long)va_u32(&va)); break;
            case 'p':
                snprintf(f, sizeof f, "%sx", spec); EMIT(f, va_u32(&va)); break;
            case 'c':
                snprintf(f, sizeof f, "%sc", spec); EMIT(f, (int)(uint8_t)va_u32(&va)); break;
            case 'f': case 'F': case 'e': case 'E': case 'g': case 'G': {
                union { uint64_t u; double d; } v = { va_u64(&va) };   /* floats are promoted to double */
                snprintf(f, sizeof f, "%s%c", spec, c); EMIT(f, v.d); break;
            }
            case 's': {
                gpr sp = addr(va_u32(&va)); char str[1024]; size_t k = 0;
                if (sp) while (k + 1 < sizeof str) { uint8_t b = rd8(rdram, sp + k); if (!b) break; str[k++] = (char)b; }
                str[k] = 0;
                snprintf(f, sizeof f, "%ss", spec); EMIT(f, sp ? str : "(null)"); break;
            }
            case 'n': {
                gpr np = addr(va_u32(&va)); if (np) MEM_W(0, np) = (int32_t)n; break;
            }
            case '%': EMIT("%%"); break;
            default: EMIT("%%%c", c); break;
        }
    }
    #undef EMIT
    for (size_t i = 0; i < n; i++) wr8(rdram, dst + i, (uint8_t)out[i]);
    wr8(rdram, dst + n, 0);
    ctx->r2 = (gpr)n;
}

/* HackerSM64's own `s32 roundf(f32)` (asm/round.s: round.w.s $f0,$f12; mfc1 $v0,$f0), not C's float roundf:
   round to nearest, ties to even (what round.w.s always does), result in v0 and as integer bits in f0. */
void roundf_recomp(uint8_t *rdram, recomp_context *ctx) {
    (void)rdram;
    float x = ctx->f12.fl, f = floorf(x), diff = x - f;
    int32_t r = (int32_t)f;
    if (diff > 0.5f || (diff == 0.5f && (r & 1))) r++;
    ctx->r2 = (gpr)r;
    ctx->f0.u32l = (uint32_t)r;
}
