#include "../hackrecomp_recomp.h"
#include <stdio.h>
#include <stdlib.h>
void do_break(uint32_t v) { (void)v; abort(); }
void roundf_recomp(uint8_t *, recomp_context *);
int main(void) {
    float in[] = {0.5f, 1.5f, 2.5f, -0.5f, -1.5f, -2.5f, 2.4f, -2.6f, 1e6f + 0.5f}; int want[] = {0, 2, 2, 0, -2, -2, 2, -3, 1000000};
    int bad = 0; recomp_context ctx = {0};
    for (int i = 0; i < 9; i++) { ctx.f12.fl = in[i]; roundf_recomp(NULL, &ctx); if ((int32_t)ctx.r2 != want[i]) { printf("roundf(%g) = %d, want %d\n", in[i], (int)(int32_t)ctx.r2, want[i]); bad++; } }
    puts(bad ? "FAILED" : "roundf ties-to-even OK"); return bad;
}
