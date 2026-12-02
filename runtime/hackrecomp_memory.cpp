// Makes the KSEG1 I/O region (see HACKRECOMP_IO_OFFSET) readable and writable. librecomp reserves 4 GB for guest
// memory but only opens the first 512 MB; the rest stays inaccessible so stray accesses fault. Pages are committed
// lazily by the OS, so opening 512 MB here costs nothing until touched.
#include "hackrecomp_recomp.h"
#include <cstdio>
#include <cstdlib>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <sys/mman.h>
#endif

static constexpr size_t io_size = 0x20000000;

extern "C" void hackrecomp_memory_init(uint8_t *rdram) {
    uint8_t *io = rdram + HACKRECOMP_IO_OFFSET;
#ifdef _WIN32
    DWORD old;
    bool ok = VirtualProtect(io, io_size, PAGE_READWRITE, &old) != 0;
#else
    bool ok = mprotect(io, io_size, PROT_READ | PROT_WRITE) == 0;
#endif
    if (!ok) {
        fprintf(stderr, "hackrecomp: cannot open the I/O region of guest memory\n");
        std::abort();
    }
}
