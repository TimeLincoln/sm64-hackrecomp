/* osMapTLB / osUnmapTLB for HackerSM64's segment mapping, as a software page table (see hackrecomp_recomp.h). */
#include "hackrecomp_recomp.h"
#include <stdio.h>

/* An offset past the runtime's 512 MB of RDRAM but inside its 4 GB reservation, which is left inaccessible. */
#define UNMAPPED 0xF0000000u
#define MAX_ENTRIES 256          /* N64 has 32 TLB entries; HackerSM64 indexes them with a running counter */

uint32_t hackrecomp_tlb[HACKRECOMP_TLB_PAGES];
static struct { uint32_t vaddr, size; int used; } entries[MAX_ENTRIES];
static int initialized;

static void init(void) {
    for (uint32_t i = 0; i < HACKRECOMP_TLB_PAGES; i++) hackrecomp_tlb[i] = UNMAPPED;
    initialized = 1;
}

static void set_pages(uint32_t vaddr, uint32_t size, uint32_t paddr, int map) {
    for (uint32_t off = 0; off < size; off += 1u << HACKRECOMP_TLB_PAGE_SHIFT) {
        uint32_t v = vaddr + off;
        if (v >= 0x80000000u) return;                          /* KSEG addresses are never translated */
        hackrecomp_tlb[v >> HACKRECOMP_TLB_PAGE_SHIFT] = map ? (paddr & 0x1FFFFFFFu) + off : UNMAPPED;
    }
}

static void unmap_entry(int index) {
    if (!entries[index].used) return;
    set_pages(entries[index].vaddr, 2 * entries[index].size, 0, 0);
    entries[index].used = 0;
}

/* void osMapTLB(s32 index, OSPageMask pm, void *vaddr, u32 evenpaddr, u32 oddpaddr, s32 asid)
   One entry maps a pair of pages: vaddr -> evenpaddr, vaddr + size -> oddpaddr; a paddr of -1 leaves it unmapped. */
void osMapTLB_recomp(uint8_t *rdram, recomp_context *ctx) {
    if (!initialized) init();
    int index = (int)(int32_t)ctx->r4;
    uint32_t pm = (uint32_t)ctx->r5, vaddr = (uint32_t)ctx->r6, even = (uint32_t)ctx->r7;
    uint32_t odd = (uint32_t)MEM_W(0x10, ctx->r29);                 /* 5th argument, on the stack */
    uint32_t size = (pm + 0x2000) >> 1;                             /* OS_PM_4K = 0 -> 4 KB, OS_PM_16K -> 16 KB, ... */
    if (index < 0 || index >= MAX_ENTRIES) { fprintf(stderr, "osMapTLB: index %d out of range\n", index); return; }
    unmap_entry(index);
    vaddr &= ~(2 * size - 1);
    if (even != 0xFFFFFFFFu) set_pages(vaddr, size, even, 1);
    if (odd != 0xFFFFFFFFu) set_pages(vaddr + size, size, odd, 1);
    entries[index].vaddr = vaddr; entries[index].size = size; entries[index].used = 1;
}

/* void osUnmapTLB(s32 index) */
void osUnmapTLB_recomp(uint8_t *rdram, recomp_context *ctx) {
    (void)rdram;
    if (!initialized) init();
    int index = (int)(int32_t)ctx->r4;
    if (index >= 0 && index < MAX_ENTRIES) unmap_entry(index);
}

/* void osUnmapTLBAll(void) */
void osUnmapTLBAll_recomp(uint8_t *rdram, recomp_context *ctx) {
    (void)rdram; (void)ctx;
    if (!initialized) init();
    for (int i = 0; i < MAX_ENTRIES; i++) unmap_entry(i);
}
