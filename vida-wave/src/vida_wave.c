/*
 * VIDA-Wave v1.0.0 — Freestanding Kernel-Safe C11 Core Implementation
 *
 * Implements:
 *   - Context & DMA circular buffer lifecycle
 *   - Module 1: Multichannel pairwise integer lifting & limit-cycle-free Q15 LPC
 *   - Module 2: UB-free 32/64-bit ZigZag & portable clz64 adaptive Rice codec
 *   - Module 3: Collapse-free 2-adic Klimov-Shamir + F32 synthesizer & TPDF dither
 *   - Module 4: Post-entropy bijection F_{2c+1,c} (k=16 & k=32), carry-free
 *               8-lane GPR/SWAR batch engine, and Double Inline BIST
 *   - Unified 80-word self-describing frame codec (int32_t & int16_t)
 *
 * Kernel-Safe Guarantees:
 *   - Strictly freestanding C11 headers (<stdint.h>, <stddef.h>, <stdbool.h>, <limits.h>)
 *   - Zero libc calls, zero dynamic allocation, zero FPU/SIMD/x87 instructions
 *   - Strictly 0 undefined symbols (nm -u == 0) — zero cross-TU references to AVX2
 *   - Static stack <= 512 bytes on every function (-fstack-usage -Wstack-usage=512)
 *   - Zero Undefined Behavior under -fsanitize=undefined,address
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <limits.h>
#include "vida_wave.h"

/* =========================================================================
 * Internal Constants & Authoritative Q15 Predictor Table
 * ========================================================================= */

#define VIDA_SEED_MASK_MAGIC 0x6A09E667BB67AE85ULL
#define VIDA_KS_CONST        0x9E3779B97F4A7C15ULL /* C mod 8 == 5 -> exact 2^64 single cycle */

/* Branchless UB-free magnitude limits for LPC accumulators:
 * max sum(|c_k|) = 491,520 < 2^19, so |h_k| <= 2^43 guarantees |acc| < 2^62 < INT64_MAX/2. */
#define VIDA_LPC_X_LIM       (1ULL << 43u)
#define VIDA_LPC_RES_LIM     (1ULL << 47u)

static const int32_t k_vida_lpc_coefs[8][4] = {
    {      0,       0,      0,      0 }, /* P0_ZERO   */
    {  32768,       0,      0,      0 }, /* P1_DIFF1  */
    {  65536,  -32768,      0,      0 }, /* P2_DIFF2  */
    { 131072, -196608, 131072, -32768 }, /* P3_DIFF4  */
    {  31744,       0,      0,      0 }, /* P4_LEAKY1 */
    {  16384,    8192,   4096,   2048 }, /* P5_L1_AR4 */
    {  61727,  -29573,      0,      0 }, /* P6_RES95  */
    {  64845,  -32637,      0,      0 }  /* P7_RES998 */
};

static const uint8_t k_vida_lpc_orders[8] = {
    0u, 1u, 2u, 4u, 1u, 4u, 2u, 2u
};

/* =========================================================================
 * Internal Helpers (Validation, BIST Report, Bit Manipulation)
 * ========================================================================= */

static bool vida_valid_bps(uint8_t bps) {
    return (bps == 16u || bps == 24u || bps == 32u);
}

static bool vida_valid_flags(uint32_t flags) {
    if ((flags & ~VIDA_FLAG_ALL_MASK) != 0u) {
        return false;
    }
    if ((flags & (VIDA_FLAG_BYPASS_BIJ | VIDA_FLAG_PRE_RICE_BIJ)) ==
        (VIDA_FLAG_BYPASS_BIJ | VIDA_FLAG_PRE_RICE_BIJ)) {
        return false;
    }
    return true;
}

static bool vida_sample_bounds(uint8_t bps,
                               int64_t *min_s,
                               int64_t *max_s,
                               int64_t *min_side,
                               int64_t *max_side) {
    if (bps == 16u) {
        *min_s    = -32768LL;
        *max_s    =  32767LL;
        *min_side = -65535LL;
        *max_side =  65535LL;
        return true;
    }
    if (bps == 24u) {
        *min_s    = -8388608LL;
        *max_s    =  8388607LL;
        *min_side = -16777215LL;
        *max_side =  16777215LL;
        return true;
    }
    if (bps == 32u) {
        *min_s    = -2147483648LL;
        *max_s    =  2147483647LL;
        *min_side = -4294967295LL;
        *max_side =  4294967295LL;
        return true;
    }
    return false;
}

static void vida_rice_params(uint8_t bps,
                             uint32_t *k_bits,
                             uint8_t *k_max,
                             uint32_t *esc_bits) {
    if (bps == 16u) {
        *k_bits   = 5u;
        *k_max    = 24u;
        *esc_bits = 32u;
    } else if (bps == 24u) {
        *k_bits   = 5u;
        *k_max    = 31u;
        *esc_bits = 32u;
    } else {
        *k_bits   = 6u;
        *k_max    = 62u;
        *esc_bits = 64u;
    }
}

static uint8_t vida_ctz16(uint16_t mask) {
    if (mask == 0u) {
        return (uint8_t)VIDA_BIST_NONE_U8;
    }
    uint8_t bit = 0u;
    while ((((uint32_t)mask >> bit) & 1u) == 0u) {
        ++bit;
    }
    return bit;
}

static void vida_bist_report_init(vida_wave_bist_report_t *rep, uint8_t ok_val) {
    rep->alu_syndrome    = 0u;
    rep->dma_canary_mask = 0u;
    rep->fault_bit_mask  = 0u;
    rep->fault_lane      = (uint8_t)VIDA_BIST_NONE_U8;
    rep->fault_bit       = (uint8_t)VIDA_BIST_NONE_U8;
    rep->fault_kind      = (uint8_t)VIDA_BIST_FAULT_NONE;
    rep->ok              = ok_val;
}

static void vida_bist_sync(struct vida_wave_ctx *ctx,
                           vida_wave_bist_report_t *bist_out,
                           const vida_wave_bist_report_t *rep) {
    if (ctx != NULL) {
        ctx->last_bist.alu_syndrome    = rep->alu_syndrome;
        ctx->last_bist.dma_canary_mask = rep->dma_canary_mask;
        ctx->last_bist.fault_bit_mask  = rep->fault_bit_mask;
        ctx->last_bist.fault_lane      = rep->fault_lane;
        ctx->last_bist.fault_bit       = rep->fault_bit;
        ctx->last_bist.fault_kind      = rep->fault_kind;
        ctx->last_bist.ok              = rep->ok;
    }
    if (bist_out != NULL) {
        bist_out->alu_syndrome    = rep->alu_syndrome;
        bist_out->dma_canary_mask = rep->dma_canary_mask;
        bist_out->fault_bit_mask  = rep->fault_bit_mask;
        bist_out->fault_lane      = rep->fault_lane;
        bist_out->fault_bit       = rep->fault_bit;
        bist_out->fault_kind      = rep->fault_kind;
        bist_out->ok              = rep->ok;
    }
}

static inline uint32_t vida_rotl32(uint32_t v, uint32_t r) {
    return (v << r) | (v >> (32u - r));
}

static uint16_t vida_meta_digest(const uint16_t hdr[15]) {
    uint16_t acc = 0xA55Au;
    for (uint32_t i = 0u; i < 15u; ++i) {
        acc = vida_f16_fwd((uint16_t)(acc ^ hdr[i]),
                           (uint16_t)(VIDA_WAVE_BASE_C + i));
    }
    return acc;
}

/* =========================================================================
 * 1. Context & DMA Circular Buffer Lifecycle
 * ========================================================================= */

vida_wave_err_t vida_wave_init(struct vida_wave_ctx *ctx,
                               uint8_t channels,
                               uint8_t bits_per_sample,
                               uint32_t flags,
                               uint64_t dither_seed) {
    if (ctx == NULL ||
        channels < 1u || channels > VIDA_WAVE_MAX_CHANNELS ||
        !vida_valid_bps(bits_per_sample) ||
        !vida_valid_flags(flags)) {
        return VIDA_ERR_INVAL;
    }

    vida_memzero(ctx, sizeof(*ctx));

    ctx->frame_id        = 0u;
    ctx->flags           = flags;
    ctx->channels        = channels;
    ctx->bits_per_sample = bits_per_sample;
    ctx->predictor_mode  = (uint8_t)VIDA_PRED_AUTO;
    ctx->dither_bits     = 0u;

    vida_dither_init(&ctx->dither, dither_seed);
    vida_bist_report_init(&ctx->last_bist, 1u);

    uint64_t enc = dither_seed ^ VIDA_SEED_MASK_MAGIC;
    ctx->canary_seed[0] = (uint16_t)(enc & 0xFFFFu);
    ctx->canary_seed[1] = (uint16_t)((enc >> 16u) & 0xFFFFu);
    ctx->canary_seed[2] = (uint16_t)((enc >> 32u) & 0xFFFFu);
    ctx->canary_seed[3] = (uint16_t)((enc >> 48u) & 0xFFFFu);

    for (uint32_t l = 4u; l < VIDA_WAVE_CANARY_LANES; ++l) {
        uint64_t z = dither_seed + ((uint64_t)l + 1ULL) * VIDA_KS_CONST;
        z = (z ^ (z >> 30u)) * 0xBF58476D1CE4E5B9ULL;
        z = (z ^ (z >> 27u)) * 0x94D049BB133111EBULL;
        z = z ^ (z >> 31u);
        ctx->canary_seed[l] = (uint16_t)(z & 0xFFFFu);
    }

    return VIDA_OK;
}

vida_wave_err_t vida_wave_reset(struct vida_wave_ctx *ctx) {
    if (ctx == NULL ||
        ctx->channels < 1u || ctx->channels > VIDA_WAVE_MAX_CHANNELS ||
        !vida_valid_bps(ctx->bits_per_sample) ||
        !vida_valid_flags(ctx->flags)) {
        return VIDA_ERR_INVAL;
    }

    ctx->frame_id       = 0u;
    ctx->dma_ring.head  = 0u;
    ctx->dma_ring.tail  = 0u;
    ctx->dma_ring.count = 0u;

    vida_memzero(ctx->work_ch, sizeof(ctx->work_ch));
    vida_memzero(ctx->work_res, sizeof(ctx->work_res));
    vida_memzero(ctx->work_zz, sizeof(ctx->work_zz));
    vida_memzero(ctx->lpc_hist, sizeof(ctx->lpc_hist));

    vida_bist_report_init(&ctx->last_bist, 1u);

    uint64_t enc = (uint64_t)ctx->canary_seed[0] |
                   ((uint64_t)ctx->canary_seed[1] << 16u) |
                   ((uint64_t)ctx->canary_seed[2] << 32u) |
                   ((uint64_t)ctx->canary_seed[3] << 48u);
    uint64_t recovered_seed = enc ^ VIDA_SEED_MASK_MAGIC;
    vida_dither_init(&ctx->dither, recovered_seed);

    return VIDA_OK;
}

vida_wave_err_t vida_wave_dma_bind(struct vida_wave_ctx *ctx,
                                   uint16_t *ring_buf,
                                   size_t capacity_words) {
    if (ctx == NULL || ring_buf == NULL || capacity_words == 0u ||
        capacity_words > (SIZE_MAX >> 1u)) {
        return VIDA_ERR_INVAL;
    }

    ctx->dma_ring.words    = ring_buf;
    ctx->dma_ring.capacity = capacity_words;
    ctx->dma_ring.head     = 0u;
    ctx->dma_ring.tail     = 0u;
    ctx->dma_ring.count    = 0u;
    return VIDA_OK;
}

static bool vida_dma_ring_valid(const vida_wave_dma_ring_t *r) {
    if (r->words == NULL || r->capacity == 0u || r->capacity > (SIZE_MAX >> 1u)) {
        return false;
    }
    if (r->count > r->capacity || r->head >= r->capacity || r->tail >= r->capacity) {
        return false;
    }
    return true;
}

vida_wave_err_t vida_wave_dma_write(struct vida_wave_ctx *ctx,
                                    const uint16_t *src,
                                    size_t words) {
    if (ctx == NULL || !vida_dma_ring_valid(&ctx->dma_ring)) {
        return VIDA_ERR_INVAL;
    }
    if (words == 0u) {
        return VIDA_OK;
    }
    if (src == NULL) {
        return VIDA_ERR_INVAL;
    }

    vida_wave_dma_ring_t *r = &ctx->dma_ring;
    if (words > (r->capacity - r->count)) {
        return VIDA_ERR_NOSPC;
    }

    size_t tail_space = r->capacity - r->head;
    size_t first      = (words < tail_space) ? words : tail_space;
    size_t second     = words - first;

    vida_memcpy(&r->words[r->head], src, first * sizeof(uint16_t));
    if (second > 0u) {
        vida_memcpy(&r->words[0], &src[first], second * sizeof(uint16_t));
        r->head = second;
    } else {
        size_t next_head = r->head + first;
        r->head = (next_head == r->capacity) ? 0u : next_head;
    }
    r->count += words;
    return VIDA_OK;
}

vida_wave_err_t vida_wave_dma_read(struct vida_wave_ctx *ctx,
                                   uint16_t *dst,
                                   size_t words) {
    if (ctx == NULL || !vida_dma_ring_valid(&ctx->dma_ring)) {
        return VIDA_ERR_INVAL;
    }
    if (words == 0u) {
        return VIDA_OK;
    }
    if (dst == NULL) {
        return VIDA_ERR_INVAL;
    }

    vida_wave_dma_ring_t *r = &ctx->dma_ring;
    if (words > r->count) {
        return VIDA_ERR_NOSPC;
    }

    size_t tail_avail = r->capacity - r->tail;
    size_t first      = (words < tail_avail) ? words : tail_avail;
    size_t second     = words - first;

    vida_memcpy(dst, &r->words[r->tail], first * sizeof(uint16_t));
    if (second > 0u) {
        vida_memcpy(&dst[first], &r->words[0], second * sizeof(uint16_t));
        r->tail = second;
    } else {
        size_t next_tail = r->tail + first;
        r->tail = (next_tail == r->capacity) ? 0u : next_tail;
    }
    r->count -= words;
    return VIDA_OK;
}

/* =========================================================================
 * 2. Module 1 — Multichannel Reversible Lifting & Limit-Cycle-Free Q15 LPC
 * ========================================================================= */

vida_wave_err_t vida_lifting_fwd_i32(const int32_t *interleaved_in,
                                     int64_t *planar_out,
                                     uint8_t channels,
                                     size_t frames,
                                     uint8_t bits_per_sample) {
    int64_t min_s = 0LL, max_s = 0LL, min_side = 0LL, max_side = 0LL;

    if (channels < 1u || channels > VIDA_WAVE_MAX_CHANNELS ||
        !vida_sample_bounds(bits_per_sample, &min_s, &max_s, &min_side, &max_side) ||
        interleaved_in == NULL || planar_out == NULL) {
        return VIDA_ERR_INVAL;
    }
    if (frames == 0u) {
        return VIDA_OK;
    }
    if (frames > (SIZE_MAX >> 4u)) {
        return VIDA_ERR_INVAL;
    }

    size_t ch_stride = (size_t)channels;

    /* Atomic input range pre-pass for 16-bit and 24-bit depths */
    if (bits_per_sample != 32u) {
        size_t total = frames * ch_stride;
        for (size_t i = 0u; i < total; ++i) {
            int64_t v = (int64_t)interleaved_in[i];
            if (v < min_s || v > max_s) {
                return VIDA_ERR_INVAL;
            }
        }
    }

    uint8_t pairs = (uint8_t)(channels >> 1u);
    for (uint8_t p = 0u; p < pairs; ++p) {
        size_t   c0_idx   = (size_t)p * 2u;
        size_t   c1_idx   = c0_idx + 1u;
        int64_t *out_mid  = planar_out + c0_idx * frames;
        int64_t *out_side = planar_out + c1_idx * frames;

        for (size_t t = 0u; t < frames; ++t) {
            int64_t c0   = (int64_t)interleaved_in[t * ch_stride + c0_idx];
            int64_t c1   = (int64_t)interleaved_in[t * ch_stride + c1_idx];
            int64_t side = c0 - c1;
            int64_t mid  = c1 + (side >> 1);
            out_mid[t]   = mid;
            out_side[t]  = side;
        }
    }

    if ((channels & 1u) != 0u) {
        size_t   last_ch  = (size_t)(channels - 1u);
        int64_t *out_last = planar_out + last_ch * frames;
        for (size_t t = 0u; t < frames; ++t) {
            out_last[t] = (int64_t)interleaved_in[t * ch_stride + last_ch];
        }
    }

    return VIDA_OK;
}

vida_wave_err_t vida_lifting_inv_i32(const int64_t *planar_in,
                                     int32_t *interleaved_out,
                                     uint8_t channels,
                                     size_t frames,
                                     uint8_t bits_per_sample) {
    int64_t min_s = 0LL, max_s = 0LL, min_side = 0LL, max_side = 0LL;

    if (channels < 1u || channels > VIDA_WAVE_MAX_CHANNELS ||
        !vida_sample_bounds(bits_per_sample, &min_s, &max_s, &min_side, &max_side) ||
        planar_in == NULL || interleaved_out == NULL) {
        return VIDA_ERR_INVAL;
    }
    if (frames == 0u) {
        return VIDA_OK;
    }
    if (frames > (SIZE_MAX >> 4u)) {
        return VIDA_ERR_INVAL;
    }

    size_t  ch_stride = (size_t)channels;
    uint8_t pairs     = (uint8_t)(channels >> 1u);

    /* Atomic pre-narrowing validation pass (prevents int64_t overflow UB & partial writes) */
    for (uint8_t p = 0u; p < pairs; ++p) {
        size_t         c0_idx  = (size_t)p * 2u;
        size_t         c1_idx  = c0_idx + 1u;
        const int64_t *in_mid  = planar_in + c0_idx * frames;
        const int64_t *in_side = planar_in + c1_idx * frames;

        for (size_t t = 0u; t < frames; ++t) {
            int64_t mid  = in_mid[t];
            int64_t side = in_side[t];
            if (mid < min_s || mid > max_s || side < min_side || side > max_side) {
                return VIDA_ERR_INVAL;
            }
            int64_t c1 = mid - (side >> 1);
            int64_t c0 = c1 + side;
            if (c0 < min_s || c0 > max_s || c1 < min_s || c1 > max_s) {
                return VIDA_ERR_INVAL;
            }
        }
    }

    if ((channels & 1u) != 0u) {
        size_t         last_ch = (size_t)(channels - 1u);
        const int64_t *in_last = planar_in + last_ch * frames;
        for (size_t t = 0u; t < frames; ++t) {
            int64_t v = in_last[t];
            if (v < min_s || v > max_s) {
                return VIDA_ERR_INVAL;
            }
        }
    }

    /* Verified write pass */
    for (uint8_t p = 0u; p < pairs; ++p) {
        size_t         c0_idx  = (size_t)p * 2u;
        size_t         c1_idx  = c0_idx + 1u;
        const int64_t *in_mid  = planar_in + c0_idx * frames;
        const int64_t *in_side = planar_in + c1_idx * frames;

        for (size_t t = 0u; t < frames; ++t) {
            int64_t mid  = in_mid[t];
            int64_t side = in_side[t];
            int64_t c1   = mid - (side >> 1);
            int64_t c0   = c1 + side;
            interleaved_out[t * ch_stride + c0_idx] = (int32_t)c0;
            interleaved_out[t * ch_stride + c1_idx] = (int32_t)c1;
        }
    }

    if ((channels & 1u) != 0u) {
        size_t         last_ch = (size_t)(channels - 1u);
        const int64_t *in_last = planar_in + last_ch * frames;
        for (size_t t = 0u; t < frames; ++t) {
            interleaved_out[t * ch_stride + last_ch] = (int32_t)in_last[t];
        }
    }

    return VIDA_OK;
}

int64_t vida_q15_trunc_zero(int64_t acc) {
    /* Exact magnitude truncation toward zero across ALL int64_t [INT64_MIN, INT64_MAX]:
     * equivalent to C11 (acc / 32768LL) and Lean 4 (Int.tdiv acc 32768). */
    int64_t bias = (int64_t)((0ULL - ((uint64_t)acc >> 63u)) & 32767ULL);
    return (acc + bias) >> 15;
}

void vida_lpc_get_preset(uint8_t preset_id, int32_t coef_q15[4], uint8_t *order_out) {
    uint8_t idx = (preset_id <= 7u) ? preset_id : 0u;
    if (coef_q15 != NULL) {
        coef_q15[0] = k_vida_lpc_coefs[idx][0];
        coef_q15[1] = k_vida_lpc_coefs[idx][1];
        coef_q15[2] = k_vida_lpc_coefs[idx][2];
        coef_q15[3] = k_vida_lpc_coefs[idx][3];
    }
    if (order_out != NULL) {
        *order_out = k_vida_lpc_orders[idx];
    }
}

static bool vida_lpc_hist_valid(const int64_t hist[4]) {
    if (hist == NULL) {
        return true;
    }
    for (uint32_t k = 0u; k < VIDA_WAVE_MAX_LPC_ORDER; ++k) {
        if (((uint64_t)hist[k] + VIDA_LPC_X_LIM) > (2ULL * VIDA_LPC_X_LIM)) {
            return false;
        }
    }
    return true;
}

vida_wave_err_t vida_lpc_encode_channel(const int64_t *in,
                                        int64_t *res_out,
                                        size_t n,
                                        uint8_t preset_id,
                                        int64_t hist[4]) {
    if (preset_id > 7u) {
        return VIDA_ERR_INVAL;
    }
    if (n == 0u) {
        return VIDA_OK;
    }
    if (in == NULL || res_out == NULL || !vida_lpc_hist_valid(hist)) {
        return VIDA_ERR_INVAL;
    }

    int64_t c0 = (int64_t)k_vida_lpc_coefs[preset_id][0];
    int64_t c1 = (int64_t)k_vida_lpc_coefs[preset_id][1];
    int64_t c2 = (int64_t)k_vida_lpc_coefs[preset_id][2];
    int64_t c3 = (int64_t)k_vida_lpc_coefs[preset_id][3];

    int64_t h0 = (hist != NULL) ? hist[0] : 0LL;
    int64_t h1 = (hist != NULL) ? hist[1] : 0LL;
    int64_t h2 = (hist != NULL) ? hist[2] : 0LL;
    int64_t h3 = (hist != NULL) ? hist[3] : 0LL;

    uint64_t oor = 0ULL;
    for (size_t i = 0u; i < n; ++i) {
        int64_t  x      = in[i];
        uint64_t x_bad  = (uint64_t)(((uint64_t)x + VIDA_LPC_X_LIM) > (2ULL * VIDA_LPC_X_LIM));
        int64_t  x_safe = (x_bad != 0ULL) ? 0LL : x;
        int64_t  acc    = c0 * h0 + c1 * h1 + c2 * h2 + c3 * h3;
        int64_t  pred   = vida_q15_trunc_zero(acc);
        res_out[i]      = x_safe - pred;
        oor            |= x_bad;
        h3 = h2;
        h2 = h1;
        h1 = h0;
        h0 = x_safe;
    }

    if (oor != 0ULL) {
        return VIDA_ERR_INVAL;
    }

    if (hist != NULL) {
        hist[0] = h0;
        hist[1] = h1;
        hist[2] = h2;
        hist[3] = h3;
    }
    return VIDA_OK;
}

vida_wave_err_t vida_lpc_decode_channel(const int64_t *res_in,
                                        int64_t *out,
                                        size_t n,
                                        uint8_t preset_id,
                                        int64_t hist[4]) {
    if (preset_id > 7u) {
        return VIDA_ERR_INVAL;
    }
    if (n == 0u) {
        return VIDA_OK;
    }
    if (res_in == NULL || out == NULL || !vida_lpc_hist_valid(hist)) {
        return VIDA_ERR_INVAL;
    }

    int64_t c0 = (int64_t)k_vida_lpc_coefs[preset_id][0];
    int64_t c1 = (int64_t)k_vida_lpc_coefs[preset_id][1];
    int64_t c2 = (int64_t)k_vida_lpc_coefs[preset_id][2];
    int64_t c3 = (int64_t)k_vida_lpc_coefs[preset_id][3];

    int64_t h0 = (hist != NULL) ? hist[0] : 0LL;
    int64_t h1 = (hist != NULL) ? hist[1] : 0LL;
    int64_t h2 = (hist != NULL) ? hist[2] : 0LL;
    int64_t h3 = (hist != NULL) ? hist[3] : 0LL;

    uint64_t oor = 0ULL;
    for (size_t i = 0u; i < n; ++i) {
        int64_t  acc    = c0 * h0 + c1 * h1 + c2 * h2 + c3 * h3;
        int64_t  pred   = vida_q15_trunc_zero(acc);
        int64_t  r      = res_in[i];
        uint64_t r_bad  = (uint64_t)(((uint64_t)r + VIDA_LPC_RES_LIM) > (2ULL * VIDA_LPC_RES_LIM));
        int64_t  r_safe = (r_bad != 0ULL) ? 0LL : r;
        int64_t  x      = r_safe + pred;
        uint64_t x_bad  = (uint64_t)(((uint64_t)x + VIDA_LPC_X_LIM) > (2ULL * VIDA_LPC_X_LIM));
        int64_t  x_safe = (x_bad != 0ULL) ? 0LL : x;
        oor            |= r_bad | x_bad;
        out[i]          = x_safe;
        h3 = h2;
        h2 = h1;
        h1 = h0;
        h0 = x_safe;
    }

    if (oor != 0ULL) {
        return VIDA_ERR_CORRUPT;
    }

    if (hist != NULL) {
        hist[0] = h0;
        hist[1] = h1;
        hist[2] = h2;
        hist[3] = h3;
    }
    return VIDA_OK;
}

static uint8_t vida_lpc_select_preset(const int64_t *in, size_t n, const int64_t hist[4]) {
    if (in == NULL || n == 0u || !vida_lpc_hist_valid(hist)) {
        return 0u;
    }

    uint8_t  best_p    = 0u;
    uint64_t best_cost = UINT64_MAX;

    for (uint8_t p = 0u; p < 8u; ++p) {
        int64_t  c0   = (int64_t)k_vida_lpc_coefs[p][0];
        int64_t  c1   = (int64_t)k_vida_lpc_coefs[p][1];
        int64_t  c2   = (int64_t)k_vida_lpc_coefs[p][2];
        int64_t  c3   = (int64_t)k_vida_lpc_coefs[p][3];
        int64_t  h0   = (hist != NULL) ? hist[0] : 0LL;
        int64_t  h1   = (hist != NULL) ? hist[1] : 0LL;
        int64_t  h2   = (hist != NULL) ? hist[2] : 0LL;
        int64_t  h3   = (hist != NULL) ? hist[3] : 0LL;
        uint64_t cost = 0ULL;

        for (size_t i = 0u; i < n; ++i) {
            int64_t  x      = in[i];
            uint64_t x_bad  = (uint64_t)(((uint64_t)x + VIDA_LPC_X_LIM) > (2ULL * VIDA_LPC_X_LIM));
            int64_t  x_safe = (x_bad != 0ULL) ? 0LL : x;
            int64_t  acc    = c0 * h0 + c1 * h1 + c2 * h2 + c3 * h3;
            int64_t  pred   = vida_q15_trunc_zero(acc);
            uint64_t zz     = vida_zigzag64_enc(x_safe - pred);
            cost           += (uint64_t)(64u - vida_clz64(zz));
            h3 = h2;
            h2 = h1;
            h1 = h0;
            h0 = x_safe;
        }

        if (cost < best_cost) {
            best_cost = cost;
            best_p    = p;
        }
    }

    return best_p;
}

/* =========================================================================
 * 3. Module 2 — UB-Free ZigZag & Portable clz64 Adaptive Rice
 * ========================================================================= */

uint32_t vida_zigzag32_enc(int32_t e) {
    uint32_t ue = (uint32_t)e;
    return (ue << 1u) ^ (0u - (ue >> 31u));
}

int32_t vida_zigzag32_dec(uint32_t u) {
    return (int32_t)((u >> 1u) ^ (0u - (u & 1u)));
}

uint64_t vida_zigzag64_enc(int64_t e) {
    uint64_t ue = (uint64_t)e;
    return (ue << 1u) ^ (0ULL - (ue >> 63u));
}

int64_t vida_zigzag64_dec(uint64_t u) {
    return (int64_t)((u >> 1u) ^ (0ULL - (u & 1ULL)));
}

uint32_t vida_clz64(uint64_t x) {
    uint32_t is_zero = (uint32_t)(x == 0ULL);
    uint32_t n       = 0u;
    uint32_t s;

    s = (uint32_t)((x & 0xFFFFFFFF00000000ULL) == 0ULL) << 5u; n += s; x <<= s;
    s = (uint32_t)((x & 0xFFFF000000000000ULL) == 0ULL) << 4u; n += s; x <<= s;
    s = (uint32_t)((x & 0xFF00000000000000ULL) == 0ULL) << 3u; n += s; x <<= s;
    s = (uint32_t)((x & 0xF000000000000000ULL) == 0ULL) << 2u; n += s; x <<= s;
    s = (uint32_t)((x & 0xC000000000000000ULL) == 0ULL) << 1u; n += s; x <<= s;
    s = (uint32_t)((x & 0x8000000000000000ULL) == 0ULL);       n += s;
    return n + is_zero;
}

static uint8_t vida_rice_k0_from_sum(uint64_t sum_hi,
                                     size_t n,
                                     uint32_t s,
                                     bool is_pow2,
                                     uint8_t k_max) {
    uint64_t scaled;
    if (is_pow2) {
        scaled = (sum_hi >> 4u) * 11ULL + (((sum_hi & 15ULL) * 11ULL) >> 4u);
    } else if (s >= 2u &&
               (uint64_t)n < ((1ULL << (s - 1u)) + (1ULL << (s - 2u)))) {
        scaled = sum_hi + (sum_hi >> 4u);
    } else {
        scaled = (sum_hi >> 4u) * 13ULL + (((sum_hi & 15ULL) * 13ULL) >> 4u);
    }

    if (scaled == 0ULL) {
        return 0u;
    }
    uint32_t raw_k = 63u - vida_clz64(scaled);
    return (raw_k > (uint32_t)k_max) ? k_max : (uint8_t)raw_k;
}

static uint32_t vida_rice_build_candidates(uint8_t k0, uint8_t k_max, uint8_t cands[5]) {
    uint32_t nc   = 0u;
    cands[nc++]   = 0u;
    uint8_t  lo_k = (k0 >= 2u) ? (uint8_t)(k0 - 2u) : 0u;
    uint8_t  hi_k = (k0 < k_max) ? (uint8_t)(k0 + 1u) : k_max;
    for (uint8_t ck = lo_k; ck <= hi_k; ++ck) {
        if (ck > cands[nc - 1u]) {
            cands[nc++] = ck;
        }
    }
    return nc;
}

uint8_t vida_rice_estimate_k(const uint64_t *u, size_t n, uint8_t bits_per_sample) {
    if (u == NULL || n == 0u) {
        return 0u;
    }

    uint32_t k_bits = 0u, esc_bits = 0u;
    uint8_t  k_max  = 0u;
    vida_rice_params(bits_per_sample, &k_bits, &k_max, &esc_bits);
    (void)k_bits;

    uint32_t p       = 63u - vida_clz64((uint64_t)n);
    bool     is_pow2 = ((uint64_t)n == (1ULL << p));
    uint32_t s       = is_pow2 ? p : (p + 1u);
    uint64_t mask    = (1ULL << s) - 1ULL;

    uint64_t sum_hi = 0ULL;
    uint64_t sum_lo = 0ULL;
    for (size_t i = 0u; i < n; ++i) {
        sum_hi += (u[i] >> s);
        sum_lo += (u[i] & mask);
        sum_hi += (sum_lo >> s);
        sum_lo &= mask;
    }

    uint8_t  k0 = vida_rice_k0_from_sum(sum_hi, n, s, is_pow2, k_max);
    uint8_t  cands[5];
    uint32_t nc = vida_rice_build_candidates(k0, k_max, cands);

    uint8_t  best_k    = 0u;
    uint64_t best_cost = UINT64_MAX;
    for (uint32_t ci = 0u; ci < nc; ++ci) {
        uint8_t  ck   = cands[ci];
        uint64_t cost = 0ULL;
        for (size_t i = 0u; i < n; ++i) {
            uint64_t q = u[i] >> ck;
            cost += (q < 16ULL) ? (q + 1ULL + (uint64_t)ck) : (16ULL + (uint64_t)esc_bits);
        }
        if (cost < best_cost) {
            best_cost = cost;
            best_k    = ck;
        }
    }
    return best_k;
}

/* Zero-stack-array twin for vida_rice_encode_block (keeps .su <= 184 B static) */
static uint8_t vida_rice_estimate_k_i64(const int64_t *res, size_t n, uint8_t bits_per_sample) {
    if (res == NULL || n == 0u) {
        return 0u;
    }

    uint32_t k_bits = 0u, esc_bits = 0u;
    uint8_t  k_max  = 0u;
    vida_rice_params(bits_per_sample, &k_bits, &k_max, &esc_bits);
    (void)k_bits;

    uint32_t p       = 63u - vida_clz64((uint64_t)n);
    bool     is_pow2 = ((uint64_t)n == (1ULL << p));
    uint32_t s       = is_pow2 ? p : (p + 1u);
    uint64_t mask    = (1ULL << s) - 1ULL;

    uint64_t sum_hi = 0ULL;
    uint64_t sum_lo = 0ULL;
    for (size_t i = 0u; i < n; ++i) {
        uint64_t ui = vida_zigzag64_enc(res[i]);
        sum_hi += (ui >> s);
        sum_lo += (ui & mask);
        sum_hi += (sum_lo >> s);
        sum_lo &= mask;
    }

    uint8_t  k0 = vida_rice_k0_from_sum(sum_hi, n, s, is_pow2, k_max);
    uint8_t  cands[5];
    uint32_t nc = vida_rice_build_candidates(k0, k_max, cands);

    uint8_t  best_k    = 0u;
    uint64_t best_cost = UINT64_MAX;
    for (uint32_t ci = 0u; ci < nc; ++ci) {
        uint8_t  ck   = cands[ci];
        uint64_t cost = 0ULL;
        for (size_t i = 0u; i < n; ++i) {
            uint64_t ui = vida_zigzag64_enc(res[i]);
            uint64_t q  = ui >> ck;
            cost += (q < 16ULL) ? (q + 1ULL + (uint64_t)ck) : (16ULL + (uint64_t)esc_bits);
        }
        if (cost < best_cost) {
            best_cost = cost;
            best_k    = ck;
        }
    }
    return best_k;
}

typedef struct vida_bw {
    uint16_t *out;
    size_t    cap;
    size_t    pos;
    uint64_t  bitbuf;
    uint32_t  bitcnt;
} vida_bw_t;

static vida_wave_err_t vida_bw_put(vida_bw_t *bw, uint32_t val, uint32_t nbits) {
    if (nbits == 0u) {
        return VIDA_OK;
    }
    uint64_t v = (nbits == 32u) ? (uint64_t)val : ((uint64_t)val & ((1ULL << nbits) - 1ULL));
    bw->bitbuf = (bw->bitbuf << nbits) | v;
    bw->bitcnt += nbits;

    while (bw->bitcnt >= 16u) {
        if (bw->pos >= bw->cap) {
            return VIDA_ERR_NOSPC;
        }
        bw->bitcnt -= 16u;
        bw->out[bw->pos++] = (uint16_t)((bw->bitbuf >> bw->bitcnt) & 0xFFFFULL);
    }
    bw->bitbuf &= ((1ULL << bw->bitcnt) - 1ULL);
    return VIDA_OK;
}

static vida_wave_err_t vida_bw_flush(vida_bw_t *bw) {
    if (bw->bitcnt > 0u) {
        if (bw->pos >= bw->cap) {
            return VIDA_ERR_NOSPC;
        }
        bw->out[bw->pos++] = (uint16_t)((bw->bitbuf << (16u - bw->bitcnt)) & 0xFFFFULL);
        bw->bitbuf = 0ULL;
        bw->bitcnt = 0u;
    }
    return VIDA_OK;
}

/* Unified Lazy Streaming Bitreader:
 *   - chunk == NULL, use_f16 == false: direct zero-copy reads (vida_rice_decode_block)
 *   - chunk != NULL, use_f16 == true:  64-word streaming F_{2c+1,c}^{-1} window (decode_frame)
 *   - Guarantees 0 <= bitcnt <= 15 at call boundaries, peak <= 47 < 64, 0 over-read. */
typedef struct vida_br {
    const uint16_t *src;
    size_t          src_len;
    size_t          src_pos;
    size_t          words_read;
    uint16_t       *chunk;
    size_t          chunk_pos;
    size_t          chunk_len;
    uint64_t        bitbuf;
    uint32_t        bitcnt;
    uint32_t        alu_syndrome;
    uint16_t        bij_c;
    bool            use_f16;
} vida_br_t;

static void vida_br_init(vida_br_t *br,
                         const uint16_t *src,
                         size_t src_len,
                         uint16_t *chunk,
                         uint16_t bij_c,
                         bool use_f16) {
    br->src          = src;
    br->src_len      = src_len;
    br->src_pos      = 0u;
    br->words_read   = 0u;
    br->chunk        = chunk;
    br->chunk_pos    = 0u;
    br->chunk_len    = 0u;
    br->bitbuf       = 0ULL;
    br->bitcnt       = 0u;
    br->alu_syndrome = 0u;
    br->bij_c        = bij_c;
    br->use_f16      = use_f16;
}

static vida_wave_err_t vida_br_next_word(vida_br_t *br, uint16_t *w_out) {
    if (!br->use_f16 || br->chunk == NULL) {
        if (br->src_pos >= br->src_len) {
            return VIDA_ERR_CORRUPT;
        }
        *w_out = br->src[br->src_pos++];
        br->words_read++;
        return VIDA_OK;
    }

    if (br->chunk_pos >= br->chunk_len) {
        if (br->src_pos >= br->src_len) {
            return VIDA_ERR_CORRUPT;
        }
        size_t rem   = br->src_len - br->src_pos;
        size_t batch = (rem > 64u) ? 64u : rem;
        vida_f16_inv_batch_swar(&br->src[br->src_pos], br->chunk, batch,
                                br->bij_c, &br->alu_syndrome);
        br->src_pos   += batch;
        br->chunk_pos  = 0u;
        br->chunk_len  = batch;
    }

    *w_out = br->chunk[br->chunk_pos++];
    br->words_read++;
    return VIDA_OK;
}

static vida_wave_err_t vida_br_get(vida_br_t *br, uint32_t nbits, uint32_t *out_val) {
    if (nbits == 0u) {
        *out_val = 0u;
        return VIDA_OK;
    }
    while (br->bitcnt < nbits) {
        uint16_t w = 0u;
        vida_wave_err_t rc = vida_br_next_word(br, &w);
        if (rc != VIDA_OK) {
            return rc;
        }
        br->bitbuf = (br->bitbuf << 16u) | (uint64_t)w;
        br->bitcnt += 16u;
    }
    br->bitcnt -= nbits;
    uint64_t mask = (nbits == 32u) ? 0xFFFFFFFFULL : ((1ULL << nbits) - 1ULL);
    *out_val = (uint32_t)((br->bitbuf >> br->bitcnt) & mask);
    br->bitbuf &= ((1ULL << br->bitcnt) - 1ULL);
    return VIDA_OK;
}

static vida_wave_err_t vida_br_unary16(vida_br_t *br, uint32_t *q_out) {
    uint32_t q = 0u;
    while (q < 16u) {
        if (br->bitcnt == 0u) {
            uint16_t w = 0u;
            vida_wave_err_t rc = vida_br_next_word(br, &w);
            if (rc != VIDA_OK) {
                return rc;
            }
            br->bitbuf = (uint64_t)w;
            br->bitcnt = 16u;
        }
        if (br->bitbuf == 0ULL) {
            uint32_t need = 16u - q;
            uint32_t take = (br->bitcnt < need) ? br->bitcnt : need;
            q += take;
            br->bitcnt -= take;
        } else {
            uint32_t lz = vida_clz64(br->bitbuf) - (64u - br->bitcnt);
            if (q + lz >= 16u) {
                uint32_t take = 16u - q;
                br->bitcnt -= take;
                br->bitbuf &= ((1ULL << br->bitcnt) - 1ULL);
                q = 16u;
            } else {
                q += lz;
                br->bitcnt -= (lz + 1u);
                br->bitbuf &= ((1ULL << br->bitcnt) - 1ULL);
                *q_out = q;
                return VIDA_OK;
            }
        }
    }
    *q_out = 16u;
    return VIDA_OK;
}

static vida_wave_err_t vida_br_align_u16(vida_br_t *br) {
    if (br->bitbuf != 0ULL) {
        return VIDA_ERR_CORRUPT;
    }
    br->bitbuf = 0ULL;
    br->bitcnt = 0u;
    return VIDA_OK;
}

vida_wave_err_t vida_rice_encode_block(const int64_t *res,
                                       size_t n,
                                       uint8_t bits_per_sample,
                                       uint16_t *out_words,
                                       size_t cap_words,
                                       size_t *written_words) {
    if (written_words == NULL || !vida_valid_bps(bits_per_sample)) {
        return VIDA_ERR_INVAL;
    }
    if (n == 0u) {
        *written_words = 0u;
        return VIDA_OK;
    }
    if (res == NULL || out_words == NULL) {
        return VIDA_ERR_INVAL;
    }

    if (bits_per_sample <= 24u) {
        for (size_t i = 0u; i < n; ++i) {
            if (vida_zigzag64_enc(res[i]) > 0xFFFFFFFFULL) {
                return VIDA_ERR_INVAL;
            }
        }
    }

    uint32_t k_bits = 0u, esc_bits = 0u;
    uint8_t  k_max  = 0u;
    vida_rice_params(bits_per_sample, &k_bits, &k_max, &esc_bits);
    (void)k_max;
    (void)esc_bits;

    vida_bw_t bw;
    bw.out    = out_words;
    bw.cap    = cap_words;
    bw.pos    = 0u;
    bw.bitbuf = 0ULL;
    bw.bitcnt = 0u;

    size_t offset = 0u;
    while (offset < n) {
        size_t rem_n = n - offset;
        size_t sb_n  = (rem_n > VIDA_WAVE_SUBBLOCK_SIZE) ? VIDA_WAVE_SUBBLOCK_SIZE : rem_n;

        uint8_t k = vida_rice_estimate_k_i64(&res[offset], sb_n, bits_per_sample);
        vida_wave_err_t rc = vida_bw_put(&bw, (uint32_t)k, k_bits);
        if (rc != VIDA_OK) {
            return rc;
        }

        for (size_t i = 0u; i < sb_n; ++i) {
            uint64_t u = vida_zigzag64_enc(res[offset + i]);
            uint64_t q = u >> k;
            if (q < 16ULL) {
                rc = vida_bw_put(&bw, 1u, (uint32_t)q + 1u);
                if (rc != VIDA_OK) {
                    return rc;
                }
                if (k > 32u) {
                    uint32_t hi_bits = (uint32_t)k - 32u;
                    rc = vida_bw_put(&bw, (uint32_t)(u >> 32u), hi_bits);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    rc = vida_bw_put(&bw, (uint32_t)(u & 0xFFFFFFFFULL), 32u);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                } else if (k > 0u) {
                    rc = vida_bw_put(&bw, (uint32_t)(u & 0xFFFFFFFFULL), (uint32_t)k);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                }
            } else {
                rc = vida_bw_put(&bw, 0u, 16u);
                if (rc != VIDA_OK) {
                    return rc;
                }
                if (bits_per_sample == 32u) {
                    rc = vida_bw_put(&bw, (uint32_t)(u >> 32u), 32u);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    rc = vida_bw_put(&bw, (uint32_t)(u & 0xFFFFFFFFULL), 32u);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                } else {
                    rc = vida_bw_put(&bw, (uint32_t)(u & 0xFFFFFFFFULL), 32u);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                }
            }
        }

        offset += sb_n;
    }

    vida_wave_err_t rc = vida_bw_flush(&bw);
    if (rc != VIDA_OK) {
        return rc;
    }

    *written_words = bw.pos;
    return VIDA_OK;
}

static vida_wave_err_t vida_rice_decode_stream(vida_br_t *br,
                                               size_t n,
                                               uint8_t bits_per_sample,
                                               int64_t *res_out) {
    uint32_t k_bits = 0u, esc_bits = 0u;
    uint8_t  k_max  = 0u;
    vida_rice_params(bits_per_sample, &k_bits, &k_max, &esc_bits);
    (void)esc_bits;

    size_t offset = 0u;
    while (offset < n) {
        size_t rem_n = n - offset;
        size_t sb_n  = (rem_n > VIDA_WAVE_SUBBLOCK_SIZE) ? VIDA_WAVE_SUBBLOCK_SIZE : rem_n;

        uint32_t k_val = 0u;
        vida_wave_err_t rc = vida_br_get(br, k_bits, &k_val);
        if (rc != VIDA_OK) {
            return rc;
        }
        if (k_val > (uint32_t)k_max) {
            return VIDA_ERR_CORRUPT;
        }
        uint8_t k = (uint8_t)k_val;

        for (size_t i = 0u; i < sb_n; ++i) {
            uint32_t q = 0u;
            rc = vida_br_unary16(br, &q);
            if (rc != VIDA_OK) {
                return rc;
            }

            uint64_t u = 0ULL;
            if (q < 16u) {
                uint64_t rem = 0ULL;
                if (k > 32u) {
                    uint32_t hi_bits = (uint32_t)k - 32u;
                    uint32_t hi = 0u, lo = 0u;
                    rc = vida_br_get(br, hi_bits, &hi);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    rc = vida_br_get(br, 32u, &lo);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    rem = ((uint64_t)hi << 32u) | (uint64_t)lo;
                } else if (k > 0u) {
                    uint32_t lo = 0u;
                    rc = vida_br_get(br, (uint32_t)k, &lo);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    rem = (uint64_t)lo;
                }

                if (k > 0u && (((uint64_t)q) >> (64u - (uint32_t)k)) != 0ULL) {
                    return VIDA_ERR_CORRUPT;
                }
                u = (((uint64_t)q) << (uint32_t)k) | rem;
                if (bits_per_sample <= 24u && u > 0xFFFFFFFFULL) {
                    return VIDA_ERR_CORRUPT;
                }
            } else {
                if (bits_per_sample == 32u) {
                    uint32_t hi = 0u, lo = 0u;
                    rc = vida_br_get(br, 32u, &hi);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    rc = vida_br_get(br, 32u, &lo);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    u = ((uint64_t)hi << 32u) | (uint64_t)lo;
                } else {
                    uint32_t lo = 0u;
                    rc = vida_br_get(br, 32u, &lo);
                    if (rc != VIDA_OK) {
                        return rc;
                    }
                    u = (uint64_t)lo;
                }
            }

            res_out[offset + i] = vida_zigzag64_dec(u);
        }

        offset += sb_n;
    }

    return vida_br_align_u16(br);
}

vida_wave_err_t vida_rice_decode_block(const uint16_t *in_words,
                                       size_t in_word_count,
                                       size_t n,
                                       uint8_t bits_per_sample,
                                       int64_t *res_out,
                                       size_t *consumed_words) {
    if (!vida_valid_bps(bits_per_sample)) {
        return VIDA_ERR_INVAL;
    }
    if (n == 0u) {
        if (consumed_words != NULL) {
            *consumed_words = 0u;
        }
        return VIDA_OK;
    }
    if (in_words == NULL || res_out == NULL) {
        return VIDA_ERR_INVAL;
    }
    if (in_word_count == 0u) {
        return VIDA_ERR_CORRUPT;
    }

    vida_br_t br;
    vida_br_init(&br, in_words, in_word_count, NULL, 0u, false);

    vida_wave_err_t rc = vida_rice_decode_stream(&br, n, bits_per_sample, res_out);
    if (rc != VIDA_OK) {
        return rc;
    }

    if (consumed_words != NULL) {
        *consumed_words = br.words_read;
    }
    return VIDA_OK;
}

/* =========================================================================
 * 4. Module 3 — Collapse-Free 2-Adic Synthesizer & TPDF Dither
 * ========================================================================= */

void vida_dither_init(vida_wave_dither_state_t *st, uint64_t seed) {
    if (st == NULL) {
        return;
    }
    st->ks_state = seed;
    st->whiten_c = VIDA_WAVE_BASE_C;
}

uint32_t vida_dither_next_u32(vida_wave_dither_state_t *st) {
    if (st == NULL) {
        return 0u;
    }
    uint64_t s = st->ks_state;
    s = s + ((s * s) | VIDA_KS_CONST);
    st->ks_state = s;

    uint32_t v = (uint32_t)(s >> 32u);
    v = vida_rotl32(vida_f32_fwd(v, st->whiten_c), 13u);
    v = vida_rotl32(vida_f32_fwd(v, st->whiten_c + 1u), 17u);
    return v;
}

int32_t vida_dither_tpdf(vida_wave_dither_state_t *st, uint8_t amplitude_bits) {
    if (st == NULL || amplitude_bits == 0u) {
        return 0;
    }
    uint8_t  b    = (amplitude_bits > VIDA_WAVE_MAX_DITHER_BITS)
                    ? (uint8_t)VIDA_WAVE_MAX_DITHER_BITS
                    : amplitude_bits;
    uint32_t r    = vida_dither_next_u32(st);
    uint32_t mask = (1u << b) - 1u;
    uint32_t u1   = (r >> (32u - b)) & mask;
    uint32_t u2   = (r >> (16u - b)) & mask;
    return (int32_t)u1 - (int32_t)u2;
}

/* =========================================================================
 * 5. Module 4 — Post-Entropy Bijection F_{2c+1,c}, GPR/SWAR & Double BIST
 * ========================================================================= */

uint16_t vida_f16_fwd(uint16_t h, uint16_t c) {
    uint32_t a   = ((((uint32_t)c) << 1u) | 1u) & 0xFFFFu;
    uint32_t hu  = (uint32_t)h;
    uint32_t cu  = (uint32_t)c;
    uint32_t aff = (a * hu + cu) & 0xFFFFu;
    return (uint16_t)(aff ^ (hu >> 1u));
}

uint16_t vida_f16_inv(uint16_t y, uint16_t c, uint16_t *alu_syndrome_acc) {
    uint32_t a  = ((((uint32_t)c) << 1u) | 1u) & 0xFFFFu;
    uint32_t cu = (uint32_t)c;
    uint32_t yu = (uint32_t)y;
    uint32_t x  = 0u;

    for (uint32_t m = 2u; m != 0x10000u; m <<= 1u) {
        uint32_t t = (a * x + cu) ^ yu;
        x |= (t << 1u) & m;
    }

    uint32_t fx   = ((a * x + cu) & 0xFFFFu) ^ (x >> 1u);
    uint32_t diff = fx ^ yu;
    if (alu_syndrome_acc != NULL) {
        *alu_syndrome_acc = (uint16_t)((uint32_t)(*alu_syndrome_acc) | (diff & 0x7FFFu));
    }
    uint32_t mask = (0u - ((diff >> 15u) & 1u)) & 0xFFFFu;
    return (uint16_t)(x ^ mask);
}

uint32_t vida_f32_fwd(uint32_t h, uint32_t c) {
    uint32_t a = (c << 1u) | 1u;
    return (a * h + c) ^ (h >> 1u);
}

uint32_t vida_f32_inv(uint32_t y, uint32_t c, uint32_t *alu_syndrome_acc) {
    uint32_t a = (c << 1u) | 1u;
    uint32_t x = 0u;
    uint32_t m = 2u;

    for (uint32_t j = 0u; j < 31u; ++j) {
        uint32_t t = (a * x + c) ^ y;
        x |= (t << 1u) & m;
        m <<= 1u;
    }

    uint32_t fx   = (a * x + c) ^ (x >> 1u);
    uint32_t diff = fx ^ y;
    if (alu_syndrome_acc != NULL) {
        *alu_syndrome_acc |= (diff & 0x7FFFFFFFu);
    }
    uint32_t mask = 0u - (diff >> 31u);
    return x ^ mask;
}

void vida_f16_fwd_batch_scalar(const uint16_t *in, uint16_t *out, size_t n, uint16_t c) {
    if (in == NULL || out == NULL || n == 0u) {
        return;
    }
    uint32_t a  = ((((uint32_t)c) << 1u) | 1u) & 0xFFFFu;
    uint32_t cu = (uint32_t)c;
    for (size_t i = 0u; i < n; ++i) {
        uint32_t hu = (uint32_t)in[i];
        out[i] = (uint16_t)(((a * hu + cu) & 0xFFFFu) ^ (hu >> 1u));
    }
}

void vida_f16_inv_batch_scalar(const uint16_t *in,
                               uint16_t *out,
                               size_t n,
                               uint16_t c,
                               uint32_t *alu_syndrome_acc) {
    if (in == NULL || out == NULL || n == 0u) {
        return;
    }
    uint32_t a   = ((((uint32_t)c) << 1u) | 1u) & 0xFFFFu;
    uint32_t cu  = (uint32_t)c;
    uint32_t syn = 0u;

    for (size_t i = 0u; i < n; ++i) {
        uint32_t yu = (uint32_t)in[i];
        uint32_t x  = 0u;
        for (uint32_t m = 2u; m != 0x10000u; m <<= 1u) {
            uint32_t t = (a * x + cu) ^ yu;
            x |= (t << 1u) & m;
        }
        uint32_t fx   = ((a * x + cu) & 0xFFFFu) ^ (x >> 1u);
        uint32_t diff = fx ^ yu;
        syn |= diff;
        uint32_t mask = (0u - ((diff >> 15u) & 1u)) & 0xFFFFu;
        out[i] = (uint16_t)(x ^ mask);
    }

    if (alu_syndrome_acc != NULL) {
        *alu_syndrome_acc |= (syn & 0x7FFFu);
    }
}

void vida_f16_fwd_batch_swar(const uint16_t *in, uint16_t *out, size_t n, uint16_t c) {
    if (in == NULL || out == NULL || n == 0u) {
        return;
    }
    uint64_t a  = (uint64_t)(((((uint32_t)c) << 1u) | 1u) & 0xFFFFu);
    uint64_t c2 = (uint64_t)c | ((uint64_t)c << 32u);
    size_t   i  = 0u;

    for (; i + 8u <= n; i += 8u) {
        uint64_t h0 = (uint64_t)in[i]      | ((uint64_t)in[i + 2u] << 32u);
        uint64_t h1 = (uint64_t)in[i + 1u] | ((uint64_t)in[i + 3u] << 32u);
        uint64_t h2 = (uint64_t)in[i + 4u] | ((uint64_t)in[i + 6u] << 32u);
        uint64_t h3 = (uint64_t)in[i + 5u] | ((uint64_t)in[i + 7u] << 32u);

        uint64_t r0 = ((a * h0 + c2) ^ (h0 >> 1u)) & 0x0000FFFF0000FFFFULL;
        uint64_t r1 = ((a * h1 + c2) ^ (h1 >> 1u)) & 0x0000FFFF0000FFFFULL;
        uint64_t r2 = ((a * h2 + c2) ^ (h2 >> 1u)) & 0x0000FFFF0000FFFFULL;
        uint64_t r3 = ((a * h3 + c2) ^ (h3 >> 1u)) & 0x0000FFFF0000FFFFULL;

        out[i]      = (uint16_t)(r0 & 0xFFFFu);
        out[i + 1u] = (uint16_t)(r1 & 0xFFFFu);
        out[i + 2u] = (uint16_t)(r0 >> 32u);
        out[i + 3u] = (uint16_t)(r1 >> 32u);
        out[i + 4u] = (uint16_t)(r2 & 0xFFFFu);
        out[i + 5u] = (uint16_t)(r3 & 0xFFFFu);
        out[i + 6u] = (uint16_t)(r2 >> 32u);
        out[i + 7u] = (uint16_t)(r3 >> 32u);
    }

    uint32_t a32 = (uint32_t)a;
    uint32_t c32 = (uint32_t)c;
    for (; i < n; ++i) {
        uint32_t hu = (uint32_t)in[i];
        out[i] = (uint16_t)(((a32 * hu + c32) & 0xFFFFu) ^ (hu >> 1u));
    }
}

void vida_f16_inv_batch_swar(const uint16_t *in,
                             uint16_t *out,
                             size_t n,
                             uint16_t c,
                             uint32_t *alu_syndrome_acc) {
    if (in == NULL || out == NULL || n == 0u) {
        return;
    }
    uint64_t a     = (uint64_t)(((((uint32_t)c) << 1u) | 1u) & 0xFFFFu);
    uint64_t c2    = (uint64_t)c | ((uint64_t)c << 32u);
    uint64_t syn64 = 0ULL;
    size_t   i     = 0u;

    /* 4 x uint64_t = 8 carry-free 16-bit lanes in flight (0 inner-loop spills) */
    for (; i + 8u <= n; i += 8u) {
        uint64_t y0 = (uint64_t)in[i]      | ((uint64_t)in[i + 2u] << 32u);
        uint64_t y1 = (uint64_t)in[i + 1u] | ((uint64_t)in[i + 3u] << 32u);
        uint64_t y2 = (uint64_t)in[i + 4u] | ((uint64_t)in[i + 6u] << 32u);
        uint64_t y3 = (uint64_t)in[i + 5u] | ((uint64_t)in[i + 7u] << 32u);

        uint64_t x0 = 0ULL, x1 = 0ULL, x2 = 0ULL, x3 = 0ULL;
        for (uint64_t m = 0x0000000200000002ULL; m != 0x0001000000010000ULL; m <<= 1u) {
            x0 |= (((a * x0 + c2) ^ y0) << 1u) & m;
            x1 |= (((a * x1 + c2) ^ y1) << 1u) & m;
            x2 |= (((a * x2 + c2) ^ y2) << 1u) & m;
            x3 |= (((a * x3 + c2) ^ y3) << 1u) & m;
        }

        uint64_t d0 = (((a * x0 + c2) ^ (x0 >> 1u)) & 0x0000FFFF0000FFFFULL) ^ y0;
        uint64_t d1 = (((a * x1 + c2) ^ (x1 >> 1u)) & 0x0000FFFF0000FFFFULL) ^ y1;
        uint64_t d2 = (((a * x2 + c2) ^ (x2 >> 1u)) & 0x0000FFFF0000FFFFULL) ^ y2;
        uint64_t d3 = (((a * x3 + c2) ^ (x3 >> 1u)) & 0x0000FFFF0000FFFFULL) ^ y3;

        syn64 |= (d0 | d1) | (d2 | d3);

        /* Zero-borrow per-slot mirror mask: {0,1} -> {0x0000, 0xFFFF} */
        uint64_t b0 = (d0 >> 15u) & 0x0000000100000001ULL;
        uint64_t b1 = (d1 >> 15u) & 0x0000000100000001ULL;
        uint64_t b2 = (d2 >> 15u) & 0x0000000100000001ULL;
        uint64_t b3 = (d3 >> 15u) & 0x0000000100000001ULL;

        x0 ^= (b0 << 16u) - b0;
        x1 ^= (b1 << 16u) - b1;
        x2 ^= (b2 << 16u) - b2;
        x3 ^= (b3 << 16u) - b3;

        out[i]      = (uint16_t)(x0 & 0xFFFFu);
        out[i + 1u] = (uint16_t)(x1 & 0xFFFFu);
        out[i + 2u] = (uint16_t)(x0 >> 32u);
        out[i + 3u] = (uint16_t)(x1 >> 32u);
        out[i + 4u] = (uint16_t)(x2 & 0xFFFFu);
        out[i + 5u] = (uint16_t)(x3 & 0xFFFFu);
        out[i + 6u] = (uint16_t)(x2 >> 32u);
        out[i + 7u] = (uint16_t)(x3 >> 32u);
    }

    uint32_t syn = (uint32_t)((syn64 | (syn64 >> 32u)) & 0x7FFFu);
    uint32_t a32 = (uint32_t)a;
    uint32_t c32 = (uint32_t)c;
    for (; i < n; ++i) {
        uint32_t yu = (uint32_t)in[i];
        uint32_t x  = 0u;
        for (uint32_t m = 2u; m != 0x10000u; m <<= 1u) {
            x |= (((a32 * x + c32) ^ yu) << 1u) & m;
        }
        uint32_t diff = (((a32 * x + c32) & 0xFFFFu) ^ (x >> 1u)) ^ yu;
        syn |= diff;
        uint32_t mask = (0u - ((diff >> 15u) & 1u)) & 0xFFFFu;
        out[i] = (uint16_t)(x ^ mask);
    }

    if (alu_syndrome_acc != NULL) {
        *alu_syndrome_acc |= (syn & 0x7FFFu);
    }
}

void vida_bist_canary_emit(const uint16_t seeds[16], uint16_t c, uint16_t out_canary[64]) {
    if (seeds == NULL || out_canary == NULL) {
        return;
    }
    for (uint32_t l = 0u; l < VIDA_WAVE_CANARY_LANES; ++l) {
        uint16_t hA  = seeds[l];
        uint16_t yA0 = vida_f16_fwd(hA, c);
        uint16_t yA1 = vida_f16_fwd((uint16_t)(~hA), c);
        uint16_t hB  = vida_f16_inv((uint16_t)(~yA0), c, NULL);
        uint16_t yB0 = vida_f16_fwd(hB, c);
        uint16_t yB1 = vida_f16_fwd((uint16_t)(~hB), c);

        out_canary[4u * l + 0u] = yA0;
        out_canary[4u * l + 1u] = yA1;
        out_canary[4u * l + 2u] = yB0;
        out_canary[4u * l + 3u] = yB1;
    }
}

vida_wave_err_t vida_bist_canary_verify_blind(const uint16_t canary[64],
                                              uint16_t c,
                                              vida_wave_bist_report_t *report) {
    if (canary == NULL || report == NULL) {
        return VIDA_ERR_INVAL;
    }

    vida_bist_report_init(report, 1u);

    for (uint32_t l = 0u; l < VIDA_WAVE_CANARY_LANES; ++l) {
        uint16_t yA0 = canary[4u * l + 0u];
        uint16_t yA1 = canary[4u * l + 1u];
        uint16_t yB0 = canary[4u * l + 2u];
        uint16_t yB1 = canary[4u * l + 3u];

        uint16_t e_mA    = (uint16_t)(((uint32_t)(yA0 ^ yA1)) ^ 0x8000u);
        uint16_t e_mB    = (uint16_t)(((uint32_t)(yB0 ^ yB1)) ^ 0x8000u);
        uint16_t e_c0    = (uint16_t)(((uint32_t)(yA0 ^ yB0)) ^ 0xFFFFu);
        uint16_t e_c1    = (uint16_t)(((uint32_t)(yA1 ^ yB1)) ^ 0xFFFFu);
        uint16_t dma_syn = (uint16_t)((uint32_t)e_mA | (uint32_t)e_mB |
                                      (uint32_t)e_c0 | (uint32_t)e_c1);

        if (dma_syn != 0u) {
            report->dma_canary_mask = (uint16_t)((uint32_t)report->dma_canary_mask | (1u << l));
            report->fault_kind = (uint8_t)(report->fault_kind | (uint8_t)VIDA_BIST_FAULT_DMA);
            report->ok = 0u;
            if (report->fault_lane == (uint8_t)VIDA_BIST_NONE_U8) {
                report->fault_lane     = (uint8_t)l;
                report->fault_bit_mask = dma_syn;
                report->fault_bit      = vida_ctz16(dma_syn);
            }
        }

        uint16_t lane_alu_syn = 0u;
        uint16_t hA0 = vida_f16_inv(yA0, c, &lane_alu_syn);
        uint16_t hA1 = vida_f16_inv(yA1, c, &lane_alu_syn);
        uint16_t hB0 = vida_f16_inv(yB0, c, &lane_alu_syn);
        uint16_t hB1 = vida_f16_inv(yB1, c, &lane_alu_syn);

        /* M1 Guardrail #2: verify forward roundtrip F(inv(y)) == y blindly
         * so even persistent bit-15 fx flips (which preserve hA0^hA1 == 0xFFFF) are caught. */
        uint16_t rt_err = (uint16_t)(
            (uint32_t)(vida_f16_fwd(hA0, c) ^ yA0) |
            (uint32_t)(vida_f16_fwd(hA1, c) ^ yA1) |
            (uint32_t)(vida_f16_fwd(hB0, c) ^ yB0) |
            (uint32_t)(vida_f16_fwd(hB1, c) ^ yB1)
        );

        /* Gate pre_mirror_fail on (dma_syn == 0u) to prevent pure DMA faults
         * from spuriously contaminating fault_kind with ALU_SYNDROME. */
        bool pre_mirror_fail = (dma_syn == 0u) &&
            (((uint16_t)(hA0 ^ hA1) != 0xFFFFu) || ((uint16_t)(hB0 ^ hB1) != 0xFFFFu));

        report->alu_syndrome |= (uint32_t)(lane_alu_syn & 0x7FFFu);

        if (lane_alu_syn != 0u || rt_err != 0u || pre_mirror_fail) {
            report->fault_kind = (uint8_t)(report->fault_kind | (uint8_t)VIDA_BIST_FAULT_ALU);
            report->ok = 0u;
            if (report->fault_lane == (uint8_t)VIDA_BIST_NONE_U8) {
                uint16_t amask;
                if (lane_alu_syn != 0u) {
                    amask = (uint16_t)(lane_alu_syn & 0x7FFFu);
                } else if (rt_err != 0u) {
                    amask = rt_err;
                } else {
                    amask = (uint16_t)(((uint32_t)(hA0 ^ hA1) ^ 0xFFFFu) |
                                       ((uint32_t)(hB0 ^ hB1) ^ 0xFFFFu));
                }
                report->fault_lane     = (uint8_t)l;
                report->fault_bit_mask = amask;
                report->fault_bit      = vida_ctz16(amask);
            }
        }
    }

    if ((report->fault_kind & (uint8_t)VIDA_BIST_FAULT_ALU) != 0u) {
        return VIDA_ERR_BIST_ALU;
    }
    if ((report->fault_kind & (uint8_t)VIDA_BIST_FAULT_DMA) != 0u) {
        return VIDA_ERR_BIST_DMA;
    }
    return VIDA_OK;
}

vida_wave_err_t vida_bist_canary_verify(const uint16_t canary[64],
                                        const uint16_t expected_seeds[16],
                                        uint16_t c,
                                        vida_wave_bist_report_t *report) {
    if (canary == NULL || expected_seeds == NULL || report == NULL) {
        return VIDA_ERR_INVAL;
    }

    vida_wave_err_t rc = vida_bist_canary_verify_blind(canary, c, report);
    if ((report->fault_kind & (uint8_t)VIDA_BIST_FAULT_ALU) != 0u) {
        return rc;
    }

    for (uint32_t l = 0u; l < VIDA_WAVE_CANARY_LANES; ++l) {
        uint16_t hA0 = vida_f16_inv(canary[4u * l + 0u], c, NULL);
        if (hA0 != expected_seeds[l]) {
            report->dma_canary_mask = (uint16_t)((uint32_t)report->dma_canary_mask | (1u << l));
            report->fault_kind = (uint8_t)(report->fault_kind | (uint8_t)VIDA_BIST_FAULT_DMA);
            report->ok = 0u;
            if (report->fault_lane == (uint8_t)VIDA_BIST_NONE_U8 ||
                l < (uint32_t)report->fault_lane) {
                uint16_t sdiff         = (uint16_t)(hA0 ^ expected_seeds[l]);
                report->fault_lane     = (uint8_t)l;
                report->fault_bit_mask = sdiff;
                report->fault_bit      = vida_ctz16(sdiff);
            }
            if (rc == VIDA_OK) {
                rc = VIDA_ERR_BIST_DMA;
            }
        }
    }

    return rc;
}

/* =========================================================================
 * 6. Unified End-to-End Frame Codec Helpers & Public API (i32 & i16)
 * ========================================================================= */

static void vida_lifting_fwd_i16_planar(const int16_t *interleaved_in,
                                        int64_t *planar_out,
                                        uint8_t channels,
                                        size_t frames) {
    size_t  ch_stride = (size_t)channels;
    uint8_t pairs     = (uint8_t)(channels >> 1u);

    for (uint8_t p = 0u; p < pairs; ++p) {
        size_t   c0_idx   = (size_t)p * 2u;
        size_t   c1_idx   = c0_idx + 1u;
        int64_t *out_mid  = planar_out + c0_idx * frames;
        int64_t *out_side = planar_out + c1_idx * frames;

        for (size_t t = 0u; t < frames; ++t) {
            int64_t c0   = (int64_t)interleaved_in[t * ch_stride + c0_idx];
            int64_t c1   = (int64_t)interleaved_in[t * ch_stride + c1_idx];
            int64_t side = c0 - c1;
            int64_t mid  = c1 + (side >> 1);
            out_mid[t]   = mid;
            out_side[t]  = side;
        }
    }

    if ((channels & 1u) != 0u) {
        size_t   last_ch  = (size_t)(channels - 1u);
        int64_t *out_last = planar_out + last_ch * frames;
        for (size_t t = 0u; t < frames; ++t) {
            out_last[t] = (int64_t)interleaved_in[t * ch_stride + last_ch];
        }
    }
}

static vida_wave_err_t vida_lifting_inv_i16_planar(const int64_t *planar_in,
                                                   int16_t *interleaved_out,
                                                   uint8_t channels,
                                                   size_t frames) {
    size_t  ch_stride = (size_t)channels;
    uint8_t pairs     = (uint8_t)(channels >> 1u);

    for (uint8_t p = 0u; p < pairs; ++p) {
        size_t         c0_idx  = (size_t)p * 2u;
        size_t         c1_idx  = c0_idx + 1u;
        const int64_t *in_mid  = planar_in + c0_idx * frames;
        const int64_t *in_side = planar_in + c1_idx * frames;

        for (size_t t = 0u; t < frames; ++t) {
            int64_t mid  = in_mid[t];
            int64_t side = in_side[t];
            if (mid < -32768LL || mid > 32767LL || side < -65535LL || side > 65535LL) {
                return VIDA_ERR_CORRUPT;
            }
            int64_t c1 = mid - (side >> 1);
            int64_t c0 = c1 + side;
            if (c0 < -32768LL || c0 > 32767LL || c1 < -32768LL || c1 > 32767LL) {
                return VIDA_ERR_CORRUPT;
            }
        }
    }

    if ((channels & 1u) != 0u) {
        size_t         last_ch = (size_t)(channels - 1u);
        const int64_t *in_last = planar_in + last_ch * frames;
        for (size_t t = 0u; t < frames; ++t) {
            if (in_last[t] < -32768LL || in_last[t] > 32767LL) {
                return VIDA_ERR_CORRUPT;
            }
        }
    }

    for (uint8_t p = 0u; p < pairs; ++p) {
        size_t         c0_idx  = (size_t)p * 2u;
        size_t         c1_idx  = c0_idx + 1u;
        const int64_t *in_mid  = planar_in + c0_idx * frames;
        const int64_t *in_side = planar_in + c1_idx * frames;

        for (size_t t = 0u; t < frames; ++t) {
            int64_t mid  = in_mid[t];
            int64_t side = in_side[t];
            int64_t c1   = mid - (side >> 1);
            int64_t c0   = c1 + side;
            interleaved_out[t * ch_stride + c0_idx] = (int16_t)c0;
            interleaved_out[t * ch_stride + c1_idx] = (int16_t)c1;
        }
    }

    if ((channels & 1u) != 0u) {
        size_t         last_ch = (size_t)(channels - 1u);
        const int64_t *in_last = planar_in + last_ch * frames;
        for (size_t t = 0u; t < frames; ++t) {
            interleaved_out[t * ch_stride + last_ch] = (int16_t)in_last[t];
        }
    }

    return VIDA_OK;
}

static void vida_lifting_fwd_planar_inplace(int64_t *planar, uint8_t channels, size_t frames) {
    uint8_t pairs = (uint8_t)(channels >> 1u);
    for (uint8_t p = 0u; p < pairs; ++p) {
        int64_t *ch0 = planar + ((size_t)p * 2u) * frames;
        int64_t *ch1 = planar + ((size_t)p * 2u + 1u) * frames;
        for (size_t t = 0u; t < frames; ++t) {
            int64_t c0   = ch0[t];
            int64_t c1   = ch1[t];
            int64_t side = c0 - c1;
            int64_t mid  = c1 + (side >> 1);
            ch0[t] = mid;
            ch1[t] = side;
        }
    }
}

static vida_wave_err_t vida_lifting_inv_planar_inplace(int64_t *planar,
                                                       uint8_t channels,
                                                       size_t frames,
                                                       int64_t min_v,
                                                       int64_t max_v) {
    int64_t min_side = min_v - max_v;
    int64_t max_side = max_v - min_v;
    uint8_t pairs    = (uint8_t)(channels >> 1u);

    for (uint8_t p = 0u; p < pairs; ++p) {
        const int64_t *in_mid  = planar + ((size_t)p * 2u) * frames;
        const int64_t *in_side = planar + ((size_t)p * 2u + 1u) * frames;
        for (size_t t = 0u; t < frames; ++t) {
            int64_t mid  = in_mid[t];
            int64_t side = in_side[t];
            if (mid < min_v || mid > max_v || side < min_side || side > max_side) {
                return VIDA_ERR_CORRUPT;
            }
            int64_t c1 = mid - (side >> 1);
            int64_t c0 = c1 + side;
            if (c0 < min_v || c0 > max_v || c1 < min_v || c1 > max_v) {
                return VIDA_ERR_CORRUPT;
            }
        }
    }

    if ((channels & 1u) != 0u) {
        const int64_t *in_last = planar + (size_t)(channels - 1u) * frames;
        for (size_t t = 0u; t < frames; ++t) {
            if (in_last[t] < min_v || in_last[t] > max_v) {
                return VIDA_ERR_CORRUPT;
            }
        }
    }

    for (uint8_t p = 0u; p < pairs; ++p) {
        int64_t *ch0 = planar + ((size_t)p * 2u) * frames;
        int64_t *ch1 = planar + ((size_t)p * 2u + 1u) * frames;
        for (size_t t = 0u; t < frames; ++t) {
            int64_t mid  = ch0[t];
            int64_t side = ch1[t];
            int64_t c1   = mid - (side >> 1);
            int64_t c0   = c1 + side;
            ch0[t] = c0;
            ch1[t] = c1;
        }
    }

    return VIDA_OK;
}

typedef struct vida_dec_meta {
    size_t                  frames;
    vida_wave_bist_report_t rep;
    uint8_t                 already_unpacked;
} vida_dec_meta_t;

/* 5 register arguments (<= 6): finishes Stages 2-4 + 80-word header/canary from planar */
static vida_wave_err_t vida_wave_encode_planar(struct vida_wave_ctx *ctx,
                                               size_t frames,
                                               uint16_t *out_words,
                                               size_t out_cap_words,
                                               size_t *out_len_words) {
    uint32_t wire_flags  = ctx->flags & VIDA_FLAG_WIRE_MASK;
    bool     is_pre_rice = ((wire_flags & VIDA_FLAG_PRE_RICE_BIJ) != 0u);
    uint8_t  q           = ((wire_flags & VIDA_FLAG_HYBRID_DITHER) != 0u) ? ctx->dither_bits : 0u;
    uint16_t bij_c       = (uint16_t)((uint32_t)VIDA_WAVE_BASE_C + ctx->frame_id);
    int64_t *planar      = &ctx->work_ch[0][0];

    uint8_t chosen_pred[VIDA_WAVE_MAX_CHANNELS];
    for (uint32_t c = 0u; c < VIDA_WAVE_MAX_CHANNELS; ++c) {
        chosen_pred[c] = 0u;
    }

    size_t payload_pos = 0u;

    if (is_pre_rice) {
        /* Mode B — Negative Control B: F_{2c+1,c} BEFORE Rice, bypassing lifting/LPC */
        uint8_t rice_bps = (ctx->bits_per_sample == 16u) ? 16u : 32u;
        for (uint8_t ch = 0u; ch < ctx->channels; ++ch) {
            chosen_pred[ch] = (uint8_t)VIDA_PRED_P0_ZERO;
            const int64_t *ch_in = planar + (size_t)ch * frames;
            for (size_t t = 0u; t < frames; ++t) {
                int64_t s = ch_in[t];
                if (ctx->bits_per_sample == 16u) {
                    uint16_t h16 = (uint16_t)((uint32_t)s & 0xFFFFu);
                    uint16_t y16 = vida_f16_fwd(h16, bij_c);
                    ctx->work_res[t] = (y16 >= 0x8000u)
                                       ? ((int64_t)y16 - 65536LL)
                                       : (int64_t)y16;
                } else {
                    uint32_t h32 = (uint32_t)((uint64_t)s & 0xFFFFFFFFULL);
                    uint32_t y32 = vida_f32_fwd(h32, (uint32_t)bij_c);
                    ctx->work_res[t] = (y32 >= 0x80000000u)
                                       ? ((int64_t)y32 - 4294967296LL)
                                       : (int64_t)y32;
                }
            }

            size_t rem_cap  = out_cap_words - VIDA_WAVE_FRAME_HEADER_WORDS - payload_pos;
            size_t ch_words = 0u;
            vida_wave_err_t rc = vida_rice_encode_block(
                ctx->work_res, frames, rice_bps,
                &out_words[VIDA_WAVE_FRAME_HEADER_WORDS + payload_pos],
                rem_cap, &ch_words);
            if (rc != VIDA_OK) {
                return rc;
            }
            payload_pos += ch_words;
        }
    } else {
        /* Mode A — Default Post-Entropy Path (and BYPASS_BIJ diagnostic) */
        for (uint8_t ch = 0u; ch < ctx->channels; ++ch) {
            const int64_t *ch_in = planar + (size_t)ch * frames;
            uint8_t pred_id = (ctx->predictor_mode <= 7u)
                              ? ctx->predictor_mode
                              : vida_lpc_select_preset(ch_in, frames, NULL);
            chosen_pred[ch] = pred_id;

            ctx->lpc_hist[ch][0] = 0LL;
            ctx->lpc_hist[ch][1] = 0LL;
            ctx->lpc_hist[ch][2] = 0LL;
            ctx->lpc_hist[ch][3] = 0LL;

            vida_wave_err_t rc = vida_lpc_encode_channel(
                ch_in, ctx->work_res, frames, pred_id, ctx->lpc_hist[ch]);
            if (rc != VIDA_OK) {
                return rc;
            }

            size_t rem_cap  = out_cap_words - VIDA_WAVE_FRAME_HEADER_WORDS - payload_pos;
            size_t ch_words = 0u;
            rc = vida_rice_encode_block(
                ctx->work_res, frames, ctx->bits_per_sample,
                &out_words[VIDA_WAVE_FRAME_HEADER_WORDS + payload_pos],
                rem_cap, &ch_words);
            if (rc != VIDA_OK) {
                return rc;
            }
            payload_pos += ch_words;
        }

        /* Stage 4 — Post-Entropy Bijection F_{2c+1,c} on payload words ONLY (0 ancillas) */
        if ((wire_flags & VIDA_FLAG_BYPASS_BIJ) == 0u) {
            vida_f16_fwd_batch_swar(&out_words[VIDA_WAVE_FRAME_HEADER_WORDS],
                                    &out_words[VIDA_WAVE_FRAME_HEADER_WORDS],
                                    payload_pos, bij_c);
        }
    }

    /* Emit 16-word fixed metadata header (words 0..14 + digest at word 15) */
    out_words[0] = (uint16_t)VIDA_WAVE_FRAME_MAGIC;
    out_words[1] = (uint16_t)(((uint32_t)VIDA_WAVE_VERSION_MAJOR << 12u) |
                              ((uint32_t)VIDA_WAVE_VERSION_MINOR << 8u) |
                              (wire_flags & 0xFFu));
    out_words[2] = (uint16_t)(ctx->frame_id & 0xFFFFu);
    out_words[3] = (uint16_t)((ctx->frame_id >> 16u) & 0xFFFFu);
    out_words[4] = bij_c;
    out_words[5] = (uint16_t)(((uint32_t)ctx->channels << 8u) | (uint32_t)ctx->bits_per_sample);
    out_words[6] = (uint16_t)frames;
    out_words[7] = (uint16_t)q;
    out_words[8] = (uint16_t)(payload_pos & 0xFFFFu);
    out_words[9] = (uint16_t)((payload_pos >> 16u) & 0xFFFFu);

    for (uint32_t w = 0u; w < 4u; ++w) {
        uint16_t packed = (uint16_t)(
            ((uint32_t)(chosen_pred[4u * w + 0u] & 0xFu)) |
            ((uint32_t)(chosen_pred[4u * w + 1u] & 0xFu) << 4u) |
            ((uint32_t)(chosen_pred[4u * w + 2u] & 0xFu) << 8u) |
            ((uint32_t)(chosen_pred[4u * w + 3u] & 0xFu) << 12u)
        );
        out_words[10u + w] = packed;
    }
    out_words[14] = 0x0000u;
    out_words[15] = vida_meta_digest(out_words);

    /* Emit 64-word Dual-Complementary DMA Mirror Canary (words 16..79) */
    uint16_t frame_seeds[VIDA_WAVE_CANARY_LANES];
    for (uint32_t l = 0u; l < VIDA_WAVE_CANARY_LANES; ++l) {
        uint16_t mix = (uint16_t)(((uint32_t)ctx->canary_seed[l] ^
                       ((ctx->frame_id * 0x9E37u) + (l * 0x517Du))) & 0xFFFFu);
        frame_seeds[l] = vida_f16_fwd(mix, bij_c);
    }
    vida_bist_canary_emit(frame_seeds, bij_c, &out_words[VIDA_WAVE_CANARY_OFFSET]);

    *out_len_words = VIDA_WAVE_FRAME_HEADER_WORDS + payload_pos;
    ctx->frame_id += 1u;
    return VIDA_OK;
}

/* 6 register arguments (<= 6): validates header, runs blind BIST, decodes into planar */
static vida_wave_err_t vida_wave_decode_planar(struct vida_wave_ctx *ctx,
                                               const uint16_t *in_words,
                                               size_t in_len_words,
                                               size_t max_frames,
                                               vida_dec_meta_t *meta,
                                               vida_wave_bist_report_t *bist_out) {
    vida_bist_report_init(&meta->rep, 0u);
    meta->frames           = 0u;
    meta->already_unpacked = 0u;

    /* Priority 2: Header Framing, Checksum & Metadata Validation */
    if (in_len_words < VIDA_WAVE_FRAME_HEADER_WORDS ||
        in_words[0] != (uint16_t)VIDA_WAVE_FRAME_MAGIC ||
        in_words[15] != vida_meta_digest(in_words)) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return VIDA_ERR_CORRUPT;
    }

    uint32_t ver_major  = ((uint32_t)in_words[1] >> 12u) & 0xFu;
    uint32_t ver_minor  = ((uint32_t)in_words[1] >> 8u) & 0xFu;
    uint32_t wire_flags = (uint32_t)in_words[1] & 0xFFu;
    if (ver_major != VIDA_WAVE_VERSION_MAJOR ||
        ver_minor != VIDA_WAVE_VERSION_MINOR ||
        (wire_flags & ~VIDA_FLAG_WIRE_MASK) != 0u ||
        (wire_flags & (VIDA_FLAG_BYPASS_BIJ | VIDA_FLAG_PRE_RICE_BIJ)) ==
            (VIDA_FLAG_BYPASS_BIJ | VIDA_FLAG_PRE_RICE_BIJ)) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return VIDA_ERR_CORRUPT;
    }

    uint32_t hdr_frame_id = (uint32_t)in_words[2] | ((uint32_t)in_words[3] << 16u);
    uint16_t hdr_c        = in_words[4];
    uint16_t expected_c   = (uint16_t)((uint32_t)VIDA_WAVE_BASE_C + hdr_frame_id);
    if (hdr_c != expected_c) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return VIDA_ERR_CORRUPT;
    }

    uint8_t  hdr_ch     = (uint8_t)((uint32_t)in_words[5] >> 8u);
    uint8_t  hdr_bps    = (uint8_t)((uint32_t)in_words[5] & 0xFFu);
    uint16_t hdr_frames = in_words[6];
    uint16_t hdr_dither = in_words[7];
    uint32_t hdr_pw     = (uint32_t)in_words[8] | ((uint32_t)in_words[9] << 16u);

    if (hdr_ch != ctx->channels || hdr_bps != ctx->bits_per_sample ||
        hdr_frames == 0u || hdr_frames > VIDA_WAVE_FRAME_SAMPLES ||
        in_words[14] != 0x0000u) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return VIDA_ERR_CORRUPT;
    }

    bool hdr_hybrid = ((wire_flags & VIDA_FLAG_HYBRID_DITHER) != 0u);
    if ((!hdr_hybrid && hdr_dither != 0u) ||
        (hdr_hybrid && (hdr_dither > VIDA_WAVE_MAX_DITHER_BITS || hdr_dither >= (uint16_t)hdr_bps))) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return VIDA_ERR_CORRUPT;
    }

    if (hdr_pw < (uint32_t)hdr_ch ||
        (size_t)hdr_pw > (in_len_words - VIDA_WAVE_FRAME_HEADER_WORDS)) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return VIDA_ERR_CORRUPT;
    }

    bool    is_pre_rice = ((wire_flags & VIDA_FLAG_PRE_RICE_BIJ) != 0u);
    uint8_t chosen_pred[VIDA_WAVE_MAX_CHANNELS];
    for (uint32_t ch = 0u; ch < VIDA_WAVE_MAX_CHANNELS; ++ch) {
        uint8_t pid = (uint8_t)(((uint32_t)in_words[10u + (ch >> 2u)] >> ((ch & 3u) * 4u)) & 0xFu);
        if (ch < (uint32_t)hdr_ch) {
            if (pid > 7u || (is_pre_rice && pid != (uint8_t)VIDA_PRED_P0_ZERO)) {
                vida_bist_sync(ctx, bist_out, &meta->rep);
                return VIDA_ERR_CORRUPT;
            }
            chosen_pred[ch] = pid;
        } else {
            if (pid != 0u) {
                vida_bist_sync(ctx, bist_out, &meta->rep);
                return VIDA_ERR_CORRUPT;
            }
            chosen_pred[ch] = 0u;
        }
    }

    /* Priority 3: Output Buffer Capacity Check */
    if ((size_t)hdr_frames > max_frames) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return VIDA_ERR_NOSPC;
    }

    /* Priority 4: Blind Dual-Complementary DMA Mirror Canary BIST */
    vida_wave_err_t bist_rc = vida_bist_canary_verify_blind(
        &in_words[VIDA_WAVE_CANARY_OFFSET], hdr_c, &meta->rep);
    if (bist_rc != VIDA_OK) {
        vida_bist_sync(ctx, bist_out, &meta->rep);
        return bist_rc;
    }
    meta->rep.ok = 0u; /* stays 0 until payload decode & lifting finish cleanly */

    /* Priority 5 & 6: Streaming F^{-1} + Rice + LPC Reconstruction */
    uint16_t  dec_chunk[64];
    vida_br_t br;
    bool      use_post_f16 = ((wire_flags & (VIDA_FLAG_BYPASS_BIJ | VIDA_FLAG_PRE_RICE_BIJ)) == 0u);
    vida_br_init(&br, &in_words[VIDA_WAVE_FRAME_HEADER_WORDS], (size_t)hdr_pw,
                 dec_chunk, hdr_c, use_post_f16);

    int64_t *planar = &ctx->work_ch[0][0];
    size_t   frames = (size_t)hdr_frames;
    uint8_t  q      = (uint8_t)hdr_dither;

    int64_t min_s = 0LL, max_s = 0LL, min_side = 0LL, max_side = 0LL;
    vida_sample_bounds(hdr_bps, &min_s, &max_s, &min_side, &max_side);

    int64_t min_q = min_s;
    int64_t max_q = max_s;
    if (q > 0u) {
        uint32_t shift = (uint32_t)hdr_bps - 1u - (uint32_t)q;
        min_q = -((int64_t)1 << shift);
        max_q = ((int64_t)1 << shift) - 1LL;
    }

    if (is_pre_rice) {
        uint8_t  rice_bps    = (hdr_bps == 16u) ? 16u : 32u;
        uint32_t pre_alu_syn = 0u;

        for (uint8_t ch = 0u; ch < hdr_ch; ++ch) {
            vida_wave_err_t rc = vida_rice_decode_stream(&br, frames, rice_bps, ctx->work_res);
            if (rc != VIDA_OK) {
                vida_bist_sync(ctx, bist_out, &meta->rep);
                return VIDA_ERR_CORRUPT;
            }

            int64_t *ch_out = planar + (size_t)ch * frames;
            for (size_t t = 0u; t < frames; ++t) {
                int64_t r = ctx->work_res[t];
                int64_t h_signed;
                if (hdr_bps == 16u) {
                    if (r < -32768LL || r > 32767LL) {
                        vida_bist_sync(ctx, bist_out, &meta->rep);
                        return VIDA_ERR_CORRUPT;
                    }
                    uint16_t syn16 = 0u;
                    uint16_t y16   = (uint16_t)((uint32_t)r & 0xFFFFu);
                    uint16_t h16   = vida_f16_inv(y16, hdr_c, &syn16);
                    pre_alu_syn   |= (uint32_t)(syn16 & 0x7FFFu);
                    h_signed       = (h16 >= 0x8000u) ? ((int64_t)h16 - 65536LL) : (int64_t)h16;
                } else {
                    if (r < -2147483648LL || r > 2147483647LL) {
                        vida_bist_sync(ctx, bist_out, &meta->rep);
                        return VIDA_ERR_CORRUPT;
                    }
                    uint32_t syn32 = 0u;
                    uint32_t y32   = (uint32_t)((uint64_t)r & 0xFFFFFFFFULL);
                    uint32_t h32   = vida_f32_inv(y32, (uint32_t)hdr_c, &syn32);
                    pre_alu_syn   |= syn32;
                    h_signed       = (h32 >= 0x80000000u)
                                     ? ((int64_t)h32 - 4294967296LL)
                                     : (int64_t)h32;
                }
                if (pre_alu_syn != 0u) {
                    meta->rep.alu_syndrome |= pre_alu_syn;
                    meta->rep.fault_kind = (uint8_t)(meta->rep.fault_kind |
                                                     (uint8_t)VIDA_BIST_FAULT_ALU);
                    meta->rep.ok = 0u;
                    vida_bist_sync(ctx, bist_out, &meta->rep);
                    return VIDA_ERR_BIST_ALU;
                }
                if (h_signed < min_q || h_signed > max_q) {
                    vida_bist_sync(ctx, bist_out, &meta->rep);
                    return VIDA_ERR_CORRUPT;
                }
                ch_out[t] = (q > 0u) ? (h_signed * ((int64_t)1 << q)) : h_signed;
            }
        }

        if (br.words_read != (size_t)hdr_pw) {
            vida_bist_sync(ctx, bist_out, &meta->rep);
            return VIDA_ERR_CORRUPT;
        }
        meta->already_unpacked = 1u;
    } else {
        for (uint8_t ch = 0u; ch < hdr_ch; ++ch) {
            vida_wave_err_t rc = vida_rice_decode_stream(&br, frames, hdr_bps, ctx->work_res);

            /* Priority 5: ALU syndrome MUST take precedence over Rice/length errors */
            if (br.alu_syndrome != 0u) {
                meta->rep.alu_syndrome  |= (br.alu_syndrome & 0x7FFFu);
                meta->rep.fault_kind     = (uint8_t)(meta->rep.fault_kind |
                                                     (uint8_t)VIDA_BIST_FAULT_ALU);
                meta->rep.fault_bit_mask = (uint16_t)(meta->rep.alu_syndrome & 0x7FFFu);
                meta->rep.fault_bit      = vida_ctz16(meta->rep.fault_bit_mask);
                meta->rep.ok             = 0u;
                vida_bist_sync(ctx, bist_out, &meta->rep);
                return VIDA_ERR_BIST_ALU;
            }
            if (rc != VIDA_OK) {
                vida_bist_sync(ctx, bist_out, &meta->rep);
                return VIDA_ERR_CORRUPT;
            }

            ctx->lpc_hist[ch][0] = 0LL;
            ctx->lpc_hist[ch][1] = 0LL;
            ctx->lpc_hist[ch][2] = 0LL;
            ctx->lpc_hist[ch][3] = 0LL;

            rc = vida_lpc_decode_channel(ctx->work_res, planar + (size_t)ch * frames,
                                         frames, chosen_pred[ch], ctx->lpc_hist[ch]);
            if (rc != VIDA_OK) {
                vida_bist_sync(ctx, bist_out, &meta->rep);
                return VIDA_ERR_CORRUPT;
            }
        }

        if (br.alu_syndrome != 0u) {
            meta->rep.alu_syndrome  |= (br.alu_syndrome & 0x7FFFu);
            meta->rep.fault_kind     = (uint8_t)(meta->rep.fault_kind |
                                                 (uint8_t)VIDA_BIST_FAULT_ALU);
            meta->rep.fault_bit_mask = (uint16_t)(meta->rep.alu_syndrome & 0x7FFFu);
            meta->rep.fault_bit      = vida_ctz16(meta->rep.fault_bit_mask);
            meta->rep.ok             = 0u;
            vida_bist_sync(ctx, bist_out, &meta->rep);
            return VIDA_ERR_BIST_ALU;
        }
        if (br.words_read != (size_t)hdr_pw) {
            vida_bist_sync(ctx, bist_out, &meta->rep);
            return VIDA_ERR_CORRUPT;
        }

        if (q > 0u) {
            vida_wave_err_t rc = vida_lifting_inv_planar_inplace(
                planar, hdr_ch, frames, min_q, max_q);
            if (rc != VIDA_OK) {
                vida_bist_sync(ctx, bist_out, &meta->rep);
                return VIDA_ERR_CORRUPT;
            }
            int64_t scale = (int64_t)1 << q;
            for (size_t t = 0u; t < frames; ++t) {
                for (uint8_t ch = 0u; ch < hdr_ch; ++ch) {
                    planar[(size_t)ch * frames + t] *= scale;
                }
            }
            meta->already_unpacked = 1u;
        }
    }

    meta->frames = frames;
    return VIDA_OK;
}

static bool vida_encode_ctx_valid(const struct vida_wave_ctx *ctx, bool require_i16) {
    if (ctx->channels < 1u || ctx->channels > VIDA_WAVE_MAX_CHANNELS ||
        !vida_valid_bps(ctx->bits_per_sample) ||
        !vida_valid_flags(ctx->flags)) {
        return false;
    }
    if (require_i16 && ctx->bits_per_sample != 16u) {
        return false;
    }
    if (ctx->predictor_mode != (uint8_t)VIDA_PRED_AUTO && ctx->predictor_mode > 7u) {
        return false;
    }
    if ((ctx->flags & VIDA_FLAG_HYBRID_DITHER) != 0u) {
        if (ctx->dither_bits > VIDA_WAVE_MAX_DITHER_BITS ||
            ctx->dither_bits >= ctx->bits_per_sample) {
            return false;
        }
    }
    return true;
}

vida_wave_err_t vida_wave_encode_frame_i32(struct vida_wave_ctx *ctx,
                                           const int32_t *pcm_interleaved,
                                           size_t frames,
                                           uint16_t *out_words,
                                           size_t out_cap_words,
                                           size_t *out_len_words) {
    if (out_len_words != NULL) {
        *out_len_words = 0u;
    }
    if (ctx == NULL || pcm_interleaved == NULL || out_words == NULL ||
        out_len_words == NULL || frames == 0u || frames > VIDA_WAVE_FRAME_SAMPLES ||
        !vida_encode_ctx_valid(ctx, false)) {
        return VIDA_ERR_INVAL;
    }
    if (out_cap_words < VIDA_WAVE_FRAME_HEADER_WORDS) {
        return VIDA_ERR_NOSPC;
    }

    int64_t min_s = 0LL, max_s = 0LL, min_side = 0LL, max_side = 0LL;
    vida_sample_bounds(ctx->bits_per_sample, &min_s, &max_s, &min_side, &max_side);

    uint8_t  q           = ((ctx->flags & VIDA_FLAG_HYBRID_DITHER) != 0u) ? ctx->dither_bits : 0u;
    bool     is_pre_rice = ((ctx->flags & VIDA_FLAG_PRE_RICE_BIJ) != 0u);
    int64_t *planar      = &ctx->work_ch[0][0];
    size_t   ch_stride   = (size_t)ctx->channels;

    vida_wave_dither_state_t saved_dither = ctx->dither;

    if (!is_pre_rice && q == 0u) {
        vida_wave_err_t rc = vida_lifting_fwd_i32(
            pcm_interleaved, planar, ctx->channels, frames, ctx->bits_per_sample);
        if (rc != VIDA_OK) {
            return rc;
        }
    } else {
        if (ctx->bits_per_sample != 32u) {
            size_t total = frames * ch_stride;
            for (size_t i = 0u; i < total; ++i) {
                int64_t v = (int64_t)pcm_interleaved[i];
                if (v < min_s || v > max_s) {
                    return VIDA_ERR_INVAL;
                }
            }
        }
        int64_t min_q = min_s;
        int64_t max_q = max_s;
        int64_t half  = 0LL;
        if (q > 0u) {
            uint32_t shift = (uint32_t)ctx->bits_per_sample - 1u - (uint32_t)q;
            min_q = -((int64_t)1 << shift);
            max_q = ((int64_t)1 << shift) - 1LL;
            half  = (int64_t)1 << ((uint32_t)q - 1u);
        }
        for (size_t t = 0u; t < frames; ++t) {
            for (uint8_t ch = 0u; ch < ctx->channels; ++ch) {
                int64_t s = (int64_t)pcm_interleaved[t * ch_stride + (size_t)ch];
                if (q > 0u) {
                    int32_t d  = vida_dither_tpdf(&ctx->dither, q);
                    int64_t qv = (s + (int64_t)d + half) >> q;
                    if (qv < min_q) {
                        qv = min_q;
                    } else if (qv > max_q) {
                        qv = max_q;
                    }
                    s = qv;
                }
                planar[(size_t)ch * frames + t] = s;
            }
        }
        if (!is_pre_rice) {
            vida_lifting_fwd_planar_inplace(planar, ctx->channels, frames);
        }
    }

    vida_wave_err_t rc = vida_wave_encode_planar(ctx, frames, out_words, out_cap_words,
                                                 out_len_words);
    if (rc != VIDA_OK) {
        ctx->dither = saved_dither;
    }
    return rc;
}

vida_wave_err_t vida_wave_decode_frame_i32(struct vida_wave_ctx *ctx,
                                           const uint16_t *in_words,
                                           size_t in_len_words,
                                           int32_t *pcm_interleaved,
                                           size_t max_frames,
                                           size_t *out_frames,
                                           vida_wave_bist_report_t *bist_out) {
    vida_dec_meta_t meta;
    vida_bist_report_init(&meta.rep, 0u);
    meta.frames           = 0u;
    meta.already_unpacked = 0u;

    if (out_frames != NULL) {
        *out_frames = 0u;
    }
    if (ctx == NULL || in_words == NULL || pcm_interleaved == NULL || out_frames == NULL ||
        ctx->channels < 1u || ctx->channels > VIDA_WAVE_MAX_CHANNELS ||
        !vida_valid_bps(ctx->bits_per_sample) || !vida_valid_flags(ctx->flags)) {
        vida_bist_sync(ctx, bist_out, &meta.rep);
        return VIDA_ERR_INVAL;
    }

    vida_wave_err_t rc = vida_wave_decode_planar(ctx, in_words, in_len_words,
                                                 max_frames, &meta, bist_out);
    if (rc != VIDA_OK) {
        return rc;
    }

    const int64_t *planar    = &ctx->work_ch[0][0];
    size_t         frames    = meta.frames;
    size_t         ch_stride = (size_t)ctx->channels;

    if (meta.already_unpacked != 0u) {
        for (size_t t = 0u; t < frames; ++t) {
            for (uint8_t ch = 0u; ch < ctx->channels; ++ch) {
                pcm_interleaved[t * ch_stride + (size_t)ch] =
                    (int32_t)planar[(size_t)ch * frames + t];
            }
        }
    } else {
        rc = vida_lifting_inv_i32(planar, pcm_interleaved, ctx->channels,
                                  frames, ctx->bits_per_sample);
        if (rc != VIDA_OK) {
            meta.rep.ok = 0u;
            vida_bist_sync(ctx, bist_out, &meta.rep);
            return VIDA_ERR_CORRUPT;
        }
    }

    meta.rep.ok = 1u;
    vida_bist_sync(ctx, bist_out, &meta.rep);
    *out_frames = frames;
    return VIDA_OK;
}

vida_wave_err_t vida_wave_encode_frame_i16(struct vida_wave_ctx *ctx,
                                           const int16_t *pcm_interleaved,
                                           size_t frames,
                                           uint16_t *out_words,
                                           size_t out_cap_words,
                                           size_t *out_len_words) {
    if (out_len_words != NULL) {
        *out_len_words = 0u;
    }
    if (ctx == NULL || pcm_interleaved == NULL || out_words == NULL ||
        out_len_words == NULL || frames == 0u || frames > VIDA_WAVE_FRAME_SAMPLES ||
        !vida_encode_ctx_valid(ctx, true)) {
        return VIDA_ERR_INVAL;
    }
    if (out_cap_words < VIDA_WAVE_FRAME_HEADER_WORDS) {
        return VIDA_ERR_NOSPC;
    }

    uint8_t  q           = ((ctx->flags & VIDA_FLAG_HYBRID_DITHER) != 0u) ? ctx->dither_bits : 0u;
    bool     is_pre_rice = ((ctx->flags & VIDA_FLAG_PRE_RICE_BIJ) != 0u);
    int64_t *planar      = &ctx->work_ch[0][0];
    size_t   ch_stride   = (size_t)ctx->channels;

    vida_wave_dither_state_t saved_dither = ctx->dither;

    if (!is_pre_rice && q == 0u) {
        vida_lifting_fwd_i16_planar(pcm_interleaved, planar, ctx->channels, frames);
    } else {
        int64_t min_q = -32768LL;
        int64_t max_q =  32767LL;
        int64_t half  = 0LL;
        if (q > 0u) {
            uint32_t shift = 15u - (uint32_t)q;
            min_q = -((int64_t)1 << shift);
            max_q = ((int64_t)1 << shift) - 1LL;
            half  = (int64_t)1 << ((uint32_t)q - 1u);
        }
        for (size_t t = 0u; t < frames; ++t) {
            for (uint8_t ch = 0u; ch < ctx->channels; ++ch) {
                int64_t s = (int64_t)pcm_interleaved[t * ch_stride + (size_t)ch];
                if (q > 0u) {
                    int32_t d  = vida_dither_tpdf(&ctx->dither, q);
                    int64_t qv = (s + (int64_t)d + half) >> q;
                    if (qv < min_q) {
                        qv = min_q;
                    } else if (qv > max_q) {
                        qv = max_q;
                    }
                    s = qv;
                }
                planar[(size_t)ch * frames + t] = s;
            }
        }
        if (!is_pre_rice) {
            vida_lifting_fwd_planar_inplace(planar, ctx->channels, frames);
        }
    }

    vida_wave_err_t rc = vida_wave_encode_planar(ctx, frames, out_words, out_cap_words,
                                                 out_len_words);
    if (rc != VIDA_OK) {
        ctx->dither = saved_dither;
    }
    return rc;
}

vida_wave_err_t vida_wave_decode_frame_i16(struct vida_wave_ctx *ctx,
                                           const uint16_t *in_words,
                                           size_t in_len_words,
                                           int16_t *pcm_interleaved,
                                           size_t max_frames,
                                           size_t *out_frames,
                                           vida_wave_bist_report_t *bist_out) {
    vida_dec_meta_t meta;
    vida_bist_report_init(&meta.rep, 0u);
    meta.frames           = 0u;
    meta.already_unpacked = 0u;

    if (out_frames != NULL) {
        *out_frames = 0u;
    }
    if (ctx == NULL || in_words == NULL || pcm_interleaved == NULL || out_frames == NULL ||
        ctx->channels < 1u || ctx->channels > VIDA_WAVE_MAX_CHANNELS ||
        ctx->bits_per_sample != 16u || !vida_valid_flags(ctx->flags)) {
        vida_bist_sync(ctx, bist_out, &meta.rep);
        return VIDA_ERR_INVAL;
    }

    vida_wave_err_t rc = vida_wave_decode_planar(ctx, in_words, in_len_words,
                                                 max_frames, &meta, bist_out);
    if (rc != VIDA_OK) {
        return rc;
    }

    const int64_t *planar    = &ctx->work_ch[0][0];
    size_t         frames    = meta.frames;
    size_t         ch_stride = (size_t)ctx->channels;

    if (meta.already_unpacked != 0u) {
        for (size_t t = 0u; t < frames; ++t) {
            for (uint8_t ch = 0u; ch < ctx->channels; ++ch) {
                pcm_interleaved[t * ch_stride + (size_t)ch] =
                    (int16_t)planar[(size_t)ch * frames + t];
            }
        }
    } else {
        rc = vida_lifting_inv_i16_planar(planar, pcm_interleaved, ctx->channels, frames);
        if (rc != VIDA_OK) {
            meta.rep.ok = 0u;
            vida_bist_sync(ctx, bist_out, &meta.rep);
            return VIDA_ERR_CORRUPT;
        }
    }

    meta.rep.ok = 1u;
    vida_bist_sync(ctx, bist_out, &meta.rep);
    *out_frames = frames;
    return VIDA_OK;
}
