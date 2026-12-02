/* TLB translation through the patched recomp.h macros: map like HackerSM64's mapTLBPages, access both ways. */
#include "../hackrecomp_recomp.h"
#include <stdio.h>
#include <stdlib.h>

void do_break(uint32_t vram) { (void)vram; abort(); }   /* referenced by recomp.h; unused here */

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

int main(void) {
    uint8_t *rdram = calloc(1, 8 << 20);
    recomp_context ctx = {0};
    gpr phys_k0 = (gpr)(int32_t)0x80200000, virt = 0x13000000;   /* segment 0x13 mapped onto phys 0x200000 */
    gpr sp = (gpr)(int32_t)0x80100000;

    for (int i = 0; i < 0x2000; i += 4) MEM_W(i, phys_k0) = 0x11000000 + i;   /* fill two pages via KSEG0 */

    /* osMapTLB(0, OS_PM_4K, 0x13000000, 0x200000, 0x201000, -1) */
    ctx.r4 = 0; ctx.r5 = 0; ctx.r6 = virt; ctx.r7 = 0x200000; ctx.r29 = sp;
    MEM_W(0x10, sp) = 0x201000; MEM_W(0x14, sp) = -1;
    osMapTLB_recomp(rdram, &ctx);

    CHECK(MEM_W(0x0, virt) == 0x11000000);
    CHECK(MEM_W(0xFFC, virt) == 0x11000FFC);
    CHECK(MEM_W(0x1004, virt) == 0x11001004);                       /* odd page */
    CHECK(MEM_BU(0, virt) == 0x11 && MEM_BU(3, virt) == 0x00);      /* big-endian byte order preserved */
    CHECK(MEM_HU(0, virt) == 0x1100);
    MEM_B(0x101, virt) = 0x5A;                                       /* write through the TLB ... */
    CHECK(MEM_BU(0x101, phys_k0) == 0x5A);                           /* ... visible at the physical address */
    SD(0x0123456789ABCDEFull, 0x800, virt);
    CHECK(LD(0x800, phys_k0) == 0x0123456789ABCDEFull);
    CHECK(do_lwl(rdram, 0, 0x101, virt) == (gpr)(int32_t)0x5A010000);  // word 0x115A0100, shifted by 1 byte  /* unaligned helpers translate too */

    /* osUnmapTLB(0) */
    ctx.r4 = 0; osUnmapTLB_recomp(rdram, &ctx);
    CHECK(hackrecomp_tlb[virt >> 12] == 0xF0000000u && hackrecomp_tlb[(virt >> 12) + 1] == 0xF0000000u);
    CHECK(MEM_W(0, phys_k0) == 0x11000000);                          /* KSEG0 untouched */

    /* a single page (odd = -1), as mapTLBPages does for the tail */
    ctx.r4 = 1; ctx.r6 = 0x0E000000; ctx.r7 = 0x201000; MEM_W(0x10, sp) = -1;
    osMapTLB_recomp(rdram, &ctx);
    CHECK(MEM_W(0x4, 0x0E000000) == 0x11001004);
    CHECK(hackrecomp_tlb[(0x0E000000 >> 12) + 1] == 0xF0000000u);

    /* KSEG1 is an uncached view of the same RDRAM */
    MEM_W(0, (gpr)(int32_t)0x80001230u) = 0x13572468;
    CHECK(MEM_W(0, (gpr)(int32_t)0xA0001230u) == 0x13572468);
    MEM_B(3, (gpr)(int32_t)0xA0001230u) = 0x7F;
    CHECK(MEM_BU(3, (gpr)(int32_t)0x80001230u) == 0x7F);
    /* hardware registers go to the I/O region, not into RDRAM */
    CHECK(hackrecomp_rdram_offset((uint64_t)(int64_t)(int32_t)0xA410000Cu) == 0xC410000Cull);
    CHECK(hackrecomp_rdram_offset((uint64_t)(int64_t)(int32_t)0xB0000000u) == 0xD0000000ull);
    printf(fails ? "%d failures\n" : "all TLB checks passed\n", fails);
    return fails != 0;
}
