/* Rob Northen Compression (RNC "ProPack") method 1 and 2 decoder, written for HackRecomp.
   Replaces HackerSM64's hand-written MIPS unpackers (Propack_UnpackM1/M2), which N64Recomp can't translate. */
#include "rnc.h"
#include <string.h>

static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

uint32_t rnc_unpacked_size(const uint8_t *h) { return (h[0] == 'R' && h[1] == 'N' && h[2] == 'C') ? be32(h + 4) : 0; }
uint32_t rnc_packed_size(const uint8_t *h)   { return (h[0] == 'R' && h[1] == 'N' && h[2] == 'C') ? be32(h + 8) : 0; }

typedef struct {
    const uint8_t *in; size_t pos, len;     /* packed stream (after the header) */
    uint8_t *out; size_t opos, ocap;
    uint32_t bits; int nbits;               /* bit reservoir */
    int bad;
} rnc_t;

typedef struct { uint8_t depth; uint32_t code; } leaf_t;

/* the method-1 reservoir reads a word ahead, so up to 4 bytes past the packed data are read as 0 */
static uint8_t byte_in(rnc_t *s) {
    if (s->pos >= s->len) { if (++s->pos > s->len + 4) s->bad = 1; return 0; }
    return s->in[s->pos++];
}
static uint8_t peek_in(rnc_t *s, size_t k) { return s->pos + k < s->len ? s->in[s->pos + k] : 0; }

static void put(rnc_t *s, uint8_t b) {
    if (s->opos >= s->ocap) { s->bad = 1; return; }
    s->out[s->opos++] = b;
}
static void copy_back(rnc_t *s, uint32_t dist, uint32_t n) {
    if (dist > s->opos) { s->bad = 1; return; }
    while (n-- && !s->bad) put(s, s->out[s->opos - dist]);
}

/* ---- method 1: LSB-first bits from little-endian 16-bit words, Huffman-coded lengths ---- */

static uint32_t bits_m1(rnc_t *s, int n) {
    uint32_t v = 0, bit = 1;
    while (n--) {
        if (!s->nbits) {
            uint8_t b1 = byte_in(s), b2 = byte_in(s);
            /* the reservoir also holds the next word, unconsumed, above these 16 bits */
            s->bits = (uint32_t)peek_in(s, 1) << 24 | (uint32_t)peek_in(s, 0) << 16 | b2 << 8 | b1;
            s->nbits = 16;
        }
        if (s->bits & 1) v |= bit;
        s->bits >>= 1; bit <<= 1; s->nbits--;
    }
    return v;
}

static uint32_t reverse_bits(uint32_t v, int n) {
    uint32_t r = 0;
    while (n--) { r = r << 1 | (v & 1); v >>= 1; }
    return r;
}

static void read_table(rnc_t *s, leaf_t t[16]) {
    memset(t, 0, sizeof(leaf_t) * 16);
    int n = bits_m1(s, 5);
    if (!n) return;
    if (n > 16) n = 16;
    for (int i = 0; i < n; i++) t[i].depth = bits_m1(s, 4);
    /* canonical codes, assigned shortest-first in symbol order; stored bit-reversed (stream is LSB-first) */
    uint32_t code = 0, step = 0x80000000u;
    for (int d = 1; d <= 16; d++, step >>= 1)
        for (int i = 0; i < n; i++)
            if (t[i].depth == d) { t[i].code = reverse_bits(code / step, d); code += step; }
}

static uint32_t read_value(rnc_t *s, const leaf_t t[16]) {
    for (int i = 0; i < 16; i++) {
        if (!t[i].depth || t[i].code != (s->bits & ((1u << t[i].depth) - 1))) continue;
        bits_m1(s, t[i].depth);
        if (i < 2) return i;
        return bits_m1(s, i - 1) | 1u << (i - 1);
    }
    s->bad = 1;
    return 0;
}

static void unpack_m1(rnc_t *s, size_t total) {
    leaf_t raw[16], dist[16], len[16];
    while (s->opos < total && !s->bad) {
        read_table(s, raw); read_table(s, dist); read_table(s, len);
        uint32_t chunks = bits_m1(s, 16);
        while (chunks-- && !s->bad) {
            uint32_t n = read_value(s, raw);
            if (n) {
                while (n-- && !s->bad) put(s, byte_in(s));
                /* literals are byte-aligned: refill the reservoir above the bits still pending */
                uint32_t keep = s->bits & ((1u << s->nbits) - 1);
                s->bits = ((uint32_t)peek_in(s, 2) << 16 | (uint32_t)peek_in(s, 1) << 8 | peek_in(s, 0)) << s->nbits | keep;
            }
            if (chunks) {
                uint32_t d = read_value(s, dist) + 1;
                uint32_t c = read_value(s, len) + 2;
                copy_back(s, d, c);
            }
        }
    }
}

/* ---- method 2: MSB-first bits from bytes, interleaved with literal/offset bytes ---- */

static uint32_t bits_m2(rnc_t *s, int n) {
    uint32_t v = 0;
    while (n--) {
        if (!s->nbits) { s->bits = byte_in(s); s->nbits = 8; }
        v = v << 1 | ((s->bits >> 7) & 1);
        s->bits = (s->bits << 1) & 0xFF; s->nbits--;
    }
    return v;
}

static uint32_t offset_m2(rnc_t *s) {
    uint32_t o = 0;
    if (bits_m2(s, 1)) {
        o = bits_m2(s, 1);
        if (bits_m2(s, 1)) {
            o = ((o << 1) | bits_m2(s, 1)) | 4;
            if (!bits_m2(s, 1)) o = (o << 1) | bits_m2(s, 1);
        } else if (!o) {
            o = bits_m2(s, 1) + 2;
        }
    }
    return ((o << 8) | byte_in(s)) + 1;
}

static void unpack_m2(rnc_t *s, size_t total) {
    while (s->opos < total && !s->bad) {
        if (!bits_m2(s, 1)) { put(s, byte_in(s)); continue; }               /* literal */
        if (bits_m2(s, 1)) {
            uint32_t count, dist;
            if (bits_m2(s, 1)) {
                if (bits_m2(s, 1)) {
                    count = byte_in(s) + 8;
                    if (count == 8) { bits_m2(s, 1); continue; }               /* end of a pack chunk */
                } else count = 3;
                dist = offset_m2(s);
            } else { count = 2; dist = byte_in(s) + 1; }
            copy_back(s, dist, count);
        } else {
            uint32_t count = bits_m2(s, 1) + 4;
            if (bits_m2(s, 1)) count = ((count - 1) << 1) + bits_m2(s, 1);
            if (count != 9) { copy_back(s, offset_m2(s), count); continue; }
            uint32_t n = (bits_m2(s, 4) << 2) + 12;                             /* literal run */
            while (n-- && !s->bad) put(s, byte_in(s));
        }
    }
}

long rnc_unpack(const uint8_t *in, size_t in_len, uint8_t *out, size_t out_cap) {
    if (in_len < RNC_HEADER_SIZE || !rnc_unpacked_size(in)) return -1;
    uint32_t total = be32(in + 4), packed = be32(in + 8);
    int method = in[3];
    if (total > out_cap || packed > in_len - RNC_HEADER_SIZE || (method != 1 && method != 2)) return -1;
    rnc_t s = { in + RNC_HEADER_SIZE, 0, packed, out, 0, out_cap, 0, 0, 0 };
    uint32_t (*bits)(rnc_t *, int) = method == 1 ? bits_m1 : bits_m2;
    bits(&s, 1);                 /* "locked" flag */
    if (bits(&s, 1)) return -1;  /* encrypted with a key: never produced by HackerSM64 */
    if (method == 1) unpack_m1(&s, total); else unpack_m2(&s, total);
    return (s.bad || s.opos != total) ? -1 : (long)total;
}
