/* rnc_test <packed> <expected>: decode and compare */
#include "../rnc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint8_t *slurp(const char *p, size_t *n) {
    FILE *f = fopen(p, "rb"); if (!f) return NULL;
    fseek(f, 0, SEEK_END); *n = ftell(f); rewind(f);
    uint8_t *b = malloc(*n + 1); if (fread(b, 1, *n, f) != *n) { fclose(f); return NULL; } fclose(f); return b;
}
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    size_t pn, en; uint8_t *p = slurp(argv[1], &pn), *e = slurp(argv[2], &en);
    if (!p || !e) { puts("read error"); return 2; }
    uint8_t *o = malloc(en + 64);
    long r = rnc_unpack(p, pn, o, en + 64);
    if (r != (long)en || memcmp(o, e, en)) { printf("MISMATCH %s (got %ld, want %zu)\n", argv[1], r, en); return 1; }
    return 0;
}
