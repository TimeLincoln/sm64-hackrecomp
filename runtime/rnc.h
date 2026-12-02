/* Rob Northen Compression (RNC "ProPack") method 1 and 2 decoder. */
#pragma once
#include <stddef.h>
#include <stdint.h>

#define RNC_HEADER_SIZE 18

/* Decode one RNC block (header included) from `in` into `out`.
   Returns the unpacked size, or -1 on a malformed or truncated block (out is never written past out_cap). */
long rnc_unpack(const uint8_t *in, size_t in_len, uint8_t *out, size_t out_cap);
/* Sizes from an RNC header; 0 if `hdr` is not an RNC header. */
uint32_t rnc_unpacked_size(const uint8_t *hdr);
uint32_t rnc_packed_size(const uint8_t *hdr);
