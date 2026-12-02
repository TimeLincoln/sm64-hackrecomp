#include "hackrecomp_recomp.h"

#ifdef __cplusplus
extern "C" {
#endif

void recomp_entrypoint(uint8_t* rdram, recomp_context* ctx);
void smoke_main(uint8_t* rdram, recomp_context* ctx);
void osCreateMesgQueue_recomp(uint8_t* rdram, recomp_context* ctx);
void osMapTLB_recomp(uint8_t* rdram, recomp_context* ctx);
void memset_recomp(uint8_t* rdram, recomp_context* ctx);
void sprintf_recomp(uint8_t* rdram, recomp_context* ctx);

#ifdef __cplusplus
}
#endif
