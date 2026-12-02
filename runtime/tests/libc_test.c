/* libc replacements against the o32 convention, using guest memory like the recompiled code does. */
#include "../hackrecomp_recomp.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
void do_break(uint32_t vram) { (void)vram; abort(); }
void sprintf_recomp(uint8_t *, recomp_context *); void memcpy_recomp(uint8_t *, recomp_context *);
void lldiv_recomp(uint8_t *, recomp_context *); void strlen_recomp(uint8_t *, recomp_context *);
void strchr_recomp(uint8_t *, recomp_context *); void strcat_recomp(uint8_t *, recomp_context *);

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static uint8_t *rdram;
static void put_str(gpr a, const char *s) { do MEM_B(0, a++) = *s; while (*s++); }
static void get_str(gpr a, char *s) { do *s = MEM_B(0, a++); while (*s++); }
#define K0(x) ((gpr)(int32_t)(0x80000000u + (x)))

int main(void) {
    rdram = calloc(1, 8 << 20);
    recomp_context ctx = {0}; char buf[256];
    gpr sp = K0(0x100000), dst = K0(0x200000), fmt = K0(0x201000), name = K0(0x202000);
    ctx.r29 = sp;

    /* sprintf(dst, "%s has %d stars, %5.2f%%, %llx", "Mario", 120, 99.5, 0x123456789ABCDEFll)
       slots: a0 dst, a1 fmt, a2 "Mario", a3 120, then double at 8-aligned slot 4-5, long long at slot 6-7 */
    put_str(fmt, "%s has %d stars, %5.2f%%, %llx|%-4c|%03X"); put_str(name, "Mario");
    union { double d; uint64_t u; } dv = { 99.5 };
    ctx.r4 = dst; ctx.r5 = fmt; ctx.r6 = name; ctx.r7 = 120;
    MEM_W(0x10, sp) = (int32_t)(dv.u >> 32); MEM_W(0x14, sp) = (int32_t)dv.u;
    MEM_W(0x18, sp) = 0x01234567; MEM_W(0x1C, sp) = (int32_t)0x89ABCDEF;
    MEM_W(0x20, sp) = 'Z'; MEM_W(0x24, sp) = 0xAB;
    sprintf_recomp(rdram, &ctx); get_str(dst, buf);
    CHECK(strcmp(buf, "Mario has 120 stars, 99.50%, 123456789abcdef|Z   |0AB") == 0);
    CHECK(ctx.r2 == strlen("Mario has 120 stars, 99.50%, 123456789abcdef|Z   |0AB"));
    if (strcmp(buf, "Mario has 120 stars, 99.50%, 123456789abcdef|Z   |0AB")) printf("  got: %s\n", buf);

    /* a double right after a single int arg: "%d %f" -> int in a2, double aligned to a... slot 4 (skips a3) */
    put_str(fmt, "%d %.1f"); ctx.r6 = 7; ctx.r7 = 0xDEAD;
    dv.d = -2.25; MEM_W(0x10, sp) = (int32_t)(dv.u >> 32); MEM_W(0x14, sp) = (int32_t)dv.u;
    sprintf_recomp(rdram, &ctx); get_str(dst, buf);
    CHECK(strcmp(buf, "7 -2.2") == 0 || strcmp(buf, "7 -2.3") == 0);

    /* strings: strlen / strchr / strcat */
    put_str(dst, "Bob-omb"); ctx.r4 = dst; strlen_recomp(rdram, &ctx); CHECK(ctx.r2 == 7);
    ctx.r4 = dst; ctx.r5 = '-'; strchr_recomp(rdram, &ctx); CHECK(ctx.r2 == dst + 3);
    ctx.r4 = dst; ctx.r5 = 'z'; strchr_recomp(rdram, &ctx); CHECK(ctx.r2 == 0);
    put_str(name, " Battlefield"); ctx.r4 = dst; ctx.r5 = name; strcat_recomp(rdram, &ctx);
    get_str(dst, buf); CHECK(strcmp(buf, "Bob-omb Battlefield") == 0);

    /* memcpy from a TLB-mapped segment (0x13000000 -> phys 0x300000) */
    put_str(K0(0x300010), "behavior data");
    ctx.r4 = 0; ctx.r5 = 0; ctx.r6 = 0x13000000; ctx.r7 = 0x300000; MEM_W(0x10, sp) = -1;
    osMapTLB_recomp(rdram, &ctx);
    ctx.r4 = dst; ctx.r5 = 0x13000010; ctx.r6 = 14; memcpy_recomp(rdram, &ctx);
    get_str(dst, buf); CHECK(strcmp(buf, "behavior data") == 0);

    /* lldiv(-1000000000007, 1000): hidden ptr a0, num a2:a3, denom at sp+0x10 */
    int64_t num = -1000000000007ll, den = 1000;
    ctx.r4 = dst; ctx.r6 = (uint32_t)((uint64_t)num >> 32); ctx.r7 = (uint32_t)num;
    MEM_W(0x10, sp) = (int32_t)((uint64_t)den >> 32); MEM_W(0x14, sp) = (int32_t)den;
    lldiv_recomp(rdram, &ctx);
    CHECK((int64_t)LD(0, dst) == num / den && (int64_t)LD(8, dst) == num % den);

    printf(fails ? "%d failures\n" : "all libc checks passed\n", fails);
    return fails != 0;
}
