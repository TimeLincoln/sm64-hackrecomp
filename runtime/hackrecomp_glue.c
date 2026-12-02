#include "hackrecomp_glue.h"
#include "rnc.h"
#include <stdio.h>
#include <stdlib.h>

/* Recompiled code keeps RDRAM in host order per 32-bit word: byte address a lives at rdram[(a ^ 3) - KSEG0]. */
#define KSEG0 0x80000000u
static uint8_t rd8(const uint8_t *rdram, uint32_t a) { return rdram[(a ^ 3) - KSEG0]; }
static void wr8(uint8_t *rdram, uint32_t a, uint8_t v) { rdram[(a ^ 3) - KSEG0] = v; }

static void rnc_unpack_rdram(uint8_t *rdram, recomp_context *ctx, const char *who) {
    uint32_t src = (uint32_t)ctx->r4, dst = (uint32_t)ctx->r5;
    uint8_t hdr[RNC_HEADER_SIZE];
    for (int i = 0; i < RNC_HEADER_SIZE; i++) hdr[i] = rd8(rdram, src + i);
    uint32_t packed = rnc_packed_size(hdr), total = rnc_unpacked_size(hdr);
    if (!total) { fprintf(stderr, "%s: no RNC header at %08X\n", who, src); abort(); }
    size_t in_len = RNC_HEADER_SIZE + packed;
    uint8_t *in = malloc(in_len), *out = malloc(total);
    for (size_t i = 0; i < in_len; i++) in[i] = rd8(rdram, src + (uint32_t)i);
    if (rnc_unpack(in, in_len, out, total) != (long)total) {
        fprintf(stderr, "%s: corrupt RNC block at %08X\n", who, src); abort();
    }
    for (uint32_t i = 0; i < total; i++) wr8(rdram, dst + i, out[i]);
    free(in); free(out);
}

void Propack_UnpackM1(uint8_t *rdram, recomp_context *ctx) { rnc_unpack_rdram(rdram, ctx, "Propack_UnpackM1"); }
void Propack_UnpackM2(uint8_t *rdram, recomp_context *ctx) { rnc_unpack_rdram(rdram, ctx, "Propack_UnpackM2"); }

/* Only called when HackerSM64 has detected Wii VC, which never happens in the PC port; fail like a missing EEPROM. */
void osEepromReadVC(uint8_t *rdram, recomp_context *ctx)  { (void)rdram; ctx->r2 = -1; }
void osEepromWriteVC(uint8_t *rdram, recomp_context *ctx) { (void)rdram; ctx->r2 = -1; }
void __osEepStatusVC(uint8_t *rdram, recomp_context *ctx) { (void)rdram; ctx->r2 = -1; }
