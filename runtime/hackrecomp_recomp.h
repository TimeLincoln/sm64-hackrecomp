/* Header for HackRecomp's recompiled game code (N64Recomp `recomp_include`).
 *
 * HackerSM64 maps some loaded segments with the TLB (osMapTLB at the segment's number << 24) and then follows
 * those virtual pointers directly. Every guest memory access goes through RDRAM_OFFSET (patches/N64Recomp/0001):
 * KSEG0/KSEG1 addresses (negative as sign-extended gprs) keep the direct mapping; anything below 0x80000000 is
 * looked up in a 4 KB page table filled by osMapTLB_recomp (hackrecomp_tlb.c). Unmapped pages point into the
 * runtime's inaccessible guard region, so a stray access faults like a TLB miss would. */
#pragma once
#include <stdint.h>

/* Host requirements. Guest bytes are stored with a per-word swizzle (addr ^ 3) that assumes a little-endian host,
   and the runtime reserves 4 GB of address space for guest memory (the TLB guard page lives inside it). */
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "HackRecomp needs a little-endian host"
#endif
#ifdef __cplusplus
static_assert(sizeof(void *) == 8, "HackRecomp needs a 64-bit host");
#else
_Static_assert(sizeof(void *) == 8, "HackRecomp needs a 64-bit host");
#endif

#define HACKRECOMP_TLB_PAGE_SHIFT 12
#define HACKRECOMP_TLB_PAGES      (1u << (32 - HACKRECOMP_TLB_PAGE_SHIFT))
/* The table lives in the core library. On Windows, game code must import data from a DLL explicitly (the core
   exports it through its .def file); elsewhere the dynamic linker resolves it directly. */
#if defined(_WIN32) && !defined(HACKRECOMP_CORE_BUILD)
#define HACKRECOMP_IMPORT __declspec(dllimport)
#else
#define HACKRECOMP_IMPORT
#endif
#ifdef __cplusplus
extern "C" {   /* defined in C; MSVC's ABI mangles C++ variable names, so the linkage must be explicit */
#endif
extern HACKRECOMP_IMPORT uint32_t hackrecomp_tlb[HACKRECOMP_TLB_PAGES];
#ifdef __cplusplus
}
#endif   /* virtual 4 KB page -> rdram byte offset */

/* Hardware registers and the cartridge (physical 0x04000000-0x1FFFFFFF) seen through KSEG1 land in their own
   zero-initialised region at this offset, so status polls read "idle" and stray writes hit nothing.
   hackrecomp_memory_init() makes it accessible. */
#define HACKRECOMP_IO_OFFSET 0xC0000000u

static inline uint64_t hackrecomp_rdram_offset(uint64_t addr) {
    if ((int64_t)addr < 0) {
        uint32_t a = (uint32_t)addr;
        if (a < 0xA0000000u) return a - 0x80000000u;                        /* KSEG0 */
        uint32_t phys = a & 0x1FFFFFFFu;                                    /* KSEG1: uncached alias */
        return phys < 0x04000000u ? phys : (uint64_t)HACKRECOMP_IO_OFFSET + phys;
    }
    return (uint64_t)hackrecomp_tlb[(uint32_t)addr >> HACKRECOMP_TLB_PAGE_SHIFT]
         + ((uint32_t)addr & ((1u << HACKRECOMP_TLB_PAGE_SHIFT) - 1));
}
#define RDRAM_OFFSET(addr) hackrecomp_rdram_offset((uint64_t)(addr))

#include "recomp.h"
#include "hackrecomp_glue.h"
#if __has_include("recomp_externs.h")
#include "recomp_externs.h"   /* generated next to the recompiled code: runtime functions it calls */
#endif
