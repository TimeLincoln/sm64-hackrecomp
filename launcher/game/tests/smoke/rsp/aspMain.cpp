#include "librecomp/rsp.hpp"
#include "librecomp/rsp_vu_impl.hpp"
RspExitReason aspMain(uint8_t* rdram, [[maybe_unused]] uint32_t ucode_addr) {
    uint32_t r1 = 0xFC0, r2 = 0;
    RSP rsp{};
    /* dmem, imported from the core */
    r2 = RSP_MEM_W_LOAD(0x30, r1);
    RSP_MEM_W_STORE(0x34, r1, r2);
    return RspExitReason::Broke;
}
