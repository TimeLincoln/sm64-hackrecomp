/* Native replacements for HackerSM64 routines N64Recomp can't translate (see hackpack/recomp.py). */
#pragma once
#include "recomp.h"

#ifdef __cplusplus
extern "C" {
#endif
void Propack_UnpackM1(uint8_t *rdram, recomp_context *ctx);   /* (void *packed, void *dest) */
void Propack_UnpackM2(uint8_t *rdram, recomp_context *ctx);
void osContStartReadDataEx(uint8_t *rdram, recomp_context *ctx); /* hackrecomp_cont.cpp */
void osContGetReadDataEx(uint8_t *rdram, recomp_context *ctx);
void osMapTLB_recomp(uint8_t *rdram, recomp_context *ctx);      /* hackrecomp_tlb.c */
void osUnmapTLB_recomp(uint8_t *rdram, recomp_context *ctx);
void osUnmapTLBAll_recomp(uint8_t *rdram, recomp_context *ctx);
void osEepromReadVC(uint8_t *rdram, recomp_context *ctx);     /* Wii VC-only binary stubs */
void osEepromWriteVC(uint8_t *rdram, recomp_context *ctx);
void __osEepStatusVC(uint8_t *rdram, recomp_context *ctx);
void hackrecomp_memory_init(uint8_t *rdram);                  /* hackrecomp_memory.cpp: call once before the game runs */
void yield_self_1ms(uint8_t *rdram);                          /* ultramodern: spin-loop hooks (recomp.spin_hooks) */
#ifdef __cplusplus
}
#endif
