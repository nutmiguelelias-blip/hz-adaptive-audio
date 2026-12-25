/*
 * VIDA-Wave v1.0.0 — Comprehensive Kernel Unit Test Suite (Groups 1–8)
 *
 * User-space verification harness for Milestone M2 covering:
 *   Group 1: ABI, Struct Footprint & Static Contract
 *   Group 2: Context Lifecycle & Circular DMA Ring
 *   Group 3: Module 1 — Multichannel Lifting & Limit-Cycle-Free Q15 Predictor
 *   Group 4: Module 2 — UB-Free ZigZag & Portable clz64 Adaptive Rice
 *   Group 5: Module 3 — Collapse-Free 2-Adic Synthesizer & TPDF Dither
 *   Group 6: Module 4 — F_{2c+1,c} (k=16/32), Negative Control A, SWAR, AVX2 & Double BIST
 *   Group 7: End-to-End Unified Frame Codec (i16 & i32, All Flags & Error Precedence)
 *   Group 8: P5 Throughput Sanity Check (#ifndef VIDA_SANITIZED)
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <limits.h>
#include <stdalign.h>
#include "vida_wave.h"

static uint64_t g_checks = 0u;
static uint64_t g_fails  = 0u;

#define CHECK(cond) do { \
    g_checks++; \
    if (!(cond)) { \
        fprintf(stderr, "FAIL [%s:%d]: %s\n", __FILE__, __LINE__, #cond); \
        g_fails++; \
        return; \
    } \
} while (0)

#define CHECK_EQ_I64(a, b) do { \
    int64_t _va = (int64_t)(a); \
    int64_t _vb = (int64_t)(b); \
    g_checks++; \
    if (_va != _vb) { \
        fprintf(stderr, "FAIL [%s:%d]: %s (%lld) != %s (%lld)\n", \
                __FILE__, __LINE__, #a, (long long)_va, #b, (long long)_vb); \
        g_fails++; \
        return; \
    } \
} while (0)

#define CHECK_EQ_U64(a, b) do { \
    uint64_t _va = (uint64_t)(a); \
    uint64_t _vb = (uint64_t)(b); \
    g_checks++; \
    if (_va != _vb) { \
        fprintf(stderr, "FAIL [%s:%d]: %s (%llu) != %s (%llu)\n", \
                __FILE__, __LINE__, #a, (unsigned long long)_va, #b, (unsigned long long)_vb); \
        g_fails++; \
        return; \
    } \
} while (0)

/* Exact self-contained sine approximation (avoids -lm dependency in unit target) */
static double unit_sin(double x) {
    const double two_pi = 6.28318530717958647692;
    const double pi     = 3.14159265358979323846;
    while (x > pi) {
        x -= two_pi;
    }
    while (x < -pi) {
        x += two_pi;
    }
    double x2   = x * x;
    double term = x;
    double sum  = x;
    for (int k = 1; k <= 9; ++k) {
        term = -term * x2 / (double)((2 * k) * (2 * k + 1));
        sum += term;
    }
    return sum;
}

static uint32_t unit_xorshift32(uint32_t *st) {
    uint32_t x = *st;
    x ^= x << 13u;
    x ^= x >> 17u;
    x ^= x << 5u;
    *st = x;
    return x;
}

/* =========================================================================
 * Group 1 — ABI, Struct Footprint & Static Contract
 * ========================================================================= */

static void test_group1_abi(void) {
    CHECK_EQ_U64(VIDA_WAVE_VERSION_MAJOR, 1u);
    CHECK_EQ_U64(VIDA_WAVE_VERSION_MINOR, 0u);
    CHECK_EQ_U64(VIDA_WAVE_VERSION_PATCH, 0u);
    CHECK_EQ_U64(VIDA_WAVE_MAX_CHANNELS, 16u);
    CHECK_EQ_U64(VIDA_WAVE_MAX_LPC_ORDER, 4u);
    CHECK_EQ_U64(VIDA_WAVE_SUBBLOCK_SIZE, 64u);
    CHECK_EQ_U64(VIDA_WAVE_FRAME_SAMPLES, 256u);
    CHECK_EQ_U64(VIDA_WAVE_CANARY_LANES, 16u);
    CHECK_EQ_U64(VIDA_WAVE_BASE_C, 36u);
    CHECK_EQ_U64(VIDA_WAVE_FRAME_MAGIC, 0x5657u);
    CHECK_EQ_U64(VIDA_WAVE_FRAME_HEADER_WORDS, 80u);

    CHECK_EQ_I64(VIDA_OK, 0);
    CHECK_EQ_I64(VIDA_ERR_INVAL, -1);
    CHECK_EQ_I64(VIDA_ERR_NOSPC, -2);
    CHECK_EQ_I64(VIDA_ERR_CORRUPT, -3);
    CHECK_EQ_I64(VIDA_ERR_BIST_ALU, -4);
    CHECK_EQ_I64(VIDA_ERR_BIST_DMA, -5);
    CHECK_EQ_I64(VIDA_ERR_SIMD_UNSAFE, -6);
    CHECK_EQ_I64(VIDA_ERR_UNSUPPORTED, -7);

    CHECK_EQ_U64(alignof(struct vida_wave_ctx), 64u);
    CHECK_EQ_U64(sizeof(struct vida_wave_ctx) % 64u, 0u);
    CHECK(sizeof(struct vida_wave_ctx) <= 65536u);
    CHECK_EQ_U64(sizeof(vida_wave_bist_report_t), 12u);
    CHECK_EQ_U64(sizeof(vida_wave_dither_state_t), 16u);

    printf("  [Group 1] PASS — sizeof(struct vida_wave_ctx)=%zu B, alignof=%zu B\n",
           sizeof(struct vida_wave_ctx), alignof(struct vida_wave_ctx));
}

/* =========================================================================
 * Group 2 — Context Lifecycle & Circular DMA Ring
 * ========================================================================= */

static void test_group2_lifecycle_dma(void) {
    struct vida_wave_ctx ctx;

    /* Invalid init parameters must return VIDA_ERR_INVAL without modifying valid ctx */
    CHECK_EQ_I64(vida_wave_init(NULL, 2u, 16u, VIDA_FLAG_NONE, 1ULL), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_init(&ctx, 2u, 16u, VIDA_FLAG_NONE, 0x123456789ABCDEF0ULL), VIDA_OK);
    ctx.frame_id = 77u;

    CHECK_EQ_I64(vida_wave_init(&ctx, 0u, 16u, VIDA_FLAG_NONE, 0ULL), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_init(&ctx, 17u, 16u, VIDA_FLAG_NONE, 0ULL), VIDA_ERR_INVAL);
    const uint8_t bad_bps[] = {0u, 8u, 12u, 15u, 20u, 33u, 64u};
    for (size_t i = 0u; i < sizeof(bad_bps); ++i) {
        CHECK_EQ_I64(vida_wave_init(&ctx, 2u, bad_bps[i], VIDA_FLAG_NONE, 0ULL), VIDA_ERR_INVAL);
    }
    CHECK_EQ_I64(vida_wave_init(&ctx, 2u, 16u, 0x100u, 0ULL), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_init(&ctx, 2u, 16u, VIDA_FLAG_BYPASS_BIJ | VIDA_FLAG_PRE_RICE_BIJ, 0ULL),
                 VIDA_ERR_INVAL);
    CHECK_EQ_U64(ctx.frame_id, 77u); /* unmodified on invalid calls */

    /* Valid init sweep across all C=1..16, bps={16,24,32}, and SIMD_SAVED */
    const uint8_t good_bps[] = {16u, 24u, 32u};
    for (uint8_t ch = 1u; ch <= 16u; ++ch) {
        for (size_t bi = 0u; bi < 3u; ++bi) {
            CHECK_EQ_I64(vida_wave_init(&ctx, ch, good_bps[bi], VIDA_FLAG_SIMD_SAVED,
                                        (uint64_t)ch * 1000ULL + bi), VIDA_OK);
            CHECK_EQ_U64(ctx.channels, ch);
            CHECK_EQ_U64(ctx.bits_per_sample, good_bps[bi]);
            CHECK_EQ_U64(ctx.frame_id, 0u);
            CHECK_EQ_U64(ctx.predictor_mode, VIDA_PRED_AUTO);
            CHECK_EQ_U64(ctx.dither_bits, 0u);
            CHECK_EQ_U64(ctx.last_bist.ok, 1u);
            CHECK_EQ_U64(ctx.last_bist.fault_lane, 0xFFu);
            CHECK_EQ_U64(ctx.last_bist.fault_bit, 0xFFu);
        }
    }

    /* Reset preserves config + ring binding + deterministic dither replay */
    CHECK_EQ_I64(vida_wave_init(&ctx, 4u, 24u, VIDA_FLAG_HYBRID_DITHER, 0xCAFEBABE01234567ULL),
                 VIDA_OK);
    ctx.predictor_mode = VIDA_PRED_P6_RES95;
    ctx.dither_bits    = 2u;
    uint32_t d0 = vida_dither_next_u32(&ctx.dither);
    uint32_t d1 = vida_dither_next_u32(&ctx.dither);

    uint16_t ring[16];
    CHECK_EQ_I64(vida_wave_dma_bind(NULL, ring, 16u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_dma_bind(&ctx, NULL, 16u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_dma_bind(&ctx, ring, 0u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_dma_bind(&ctx, ring, 16u), VIDA_OK);

    ctx.frame_id       = 42u;
    ctx.lpc_hist[0][0] = 999LL;
    ctx.last_bist.ok   = 0u;
    ctx.dma_ring.head  = 5u;
    ctx.dma_ring.tail  = 2u;
    ctx.dma_ring.count = 3u;

    CHECK_EQ_I64(vida_wave_reset(NULL), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_reset(&ctx), VIDA_OK);
    CHECK_EQ_U64(ctx.frame_id, 0u);
    CHECK_EQ_I64(ctx.lpc_hist[0][0], 0LL);
    CHECK_EQ_U64(ctx.last_bist.ok, 1u);
    CHECK_EQ_U64(ctx.channels, 4u);
    CHECK_EQ_U64(ctx.bits_per_sample, 24u);
    CHECK_EQ_U64(ctx.predictor_mode, VIDA_PRED_P6_RES95);
    CHECK_EQ_U64(ctx.dither_bits, 2u);
    CHECK(ctx.dma_ring.words == ring);
    CHECK_EQ_U64(ctx.dma_ring.capacity, 16u);
    CHECK_EQ_U64(ctx.dma_ring.head, 0u);
    CHECK_EQ_U64(ctx.dma_ring.tail, 0u);
    CHECK_EQ_U64(ctx.dma_ring.count, 0u);
    CHECK_EQ_U64(vida_dither_next_u32(&ctx.dither), d0);
    CHECK_EQ_U64(vida_dither_next_u32(&ctx.dither), d1);

    /* Circular DMA ring wrap-around, overflow, underflow & zero-length no-op */
    uint16_t src1[10], src2[12], dst[16];
    for (uint16_t i = 0u; i < 10u; ++i) {
        src1[i] = (uint16_t)(0x1000u + i);
    }
    for (uint16_t i = 0u; i < 12u; ++i) {
        src2[i] = (uint16_t)(0x2000u + i);
    }
    memset(dst, 0x5A, sizeof(dst));

    CHECK_EQ_I64(vida_wave_dma_write(&ctx, NULL, 0u), VIDA_OK);
    CHECK_EQ_I64(vida_wave_dma_read(&ctx, NULL, 0u), VIDA_OK);
    CHECK_EQ_I64(vida_wave_dma_write(&ctx, NULL, 1u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_dma_read(&ctx, NULL, 1u), VIDA_ERR_INVAL);

    CHECK_EQ_I64(vida_wave_dma_write(&ctx, src1, 10u), VIDA_OK);
    CHECK_EQ_U64(ctx.dma_ring.count, 10u);
    CHECK_EQ_I64(vida_wave_dma_read(&ctx, dst, 7u), VIDA_OK);
    for (uint16_t i = 0u; i < 7u; ++i) {
        CHECK_EQ_U64(dst[i], (uint16_t)(0x1000u + i));
    }
    CHECK_EQ_U64(ctx.dma_ring.count, 3u);

    /* Write 12 words wrapping across boundary (capacity 16, head=10 -> 6 at end + 6 at start) */
    CHECK_EQ_I64(vida_wave_dma_write(&ctx, src2, 12u), VIDA_OK);
    CHECK_EQ_U64(ctx.dma_ring.count, 15u);
    CHECK_EQ_U64(ctx.dma_ring.head, 6u);

    /* Overflow by 1 word (free = 1, ask 2) -> VIDA_ERR_NOSPC, state untouched */
    CHECK_EQ_I64(vida_wave_dma_write(&ctx, src1, 2u), VIDA_ERR_NOSPC);
    CHECK_EQ_U64(ctx.dma_ring.count, 15u);
    CHECK_EQ_U64(ctx.dma_ring.head, 6u);

    /* Underflow (count = 15, ask 16) -> VIDA_ERR_NOSPC, dst & tail untouched */
    dst[0] = 0xBEEFu;
    CHECK_EQ_I64(vida_wave_dma_read(&ctx, dst, 16u), VIDA_ERR_NOSPC);
    CHECK_EQ_U64(ctx.dma_ring.count, 15u);
    CHECK_EQ_U64(ctx.dma_ring.tail, 7u);
    CHECK_EQ_U64(dst[0], 0xBEEFu);

    /* Read all 15 words across wrap boundary */
    CHECK_EQ_I64(vida_wave_dma_read(&ctx, dst, 15u), VIDA_OK);
    CHECK_EQ_U64(ctx.dma_ring.count, 0u);
    CHECK_EQ_U64(ctx.dma_ring.tail, 6u);
    for (uint16_t i = 0u; i < 3u; ++i) {
        CHECK_EQ_U64(dst[i], (uint16_t)(0x1007u + i));
    }
    for (uint16_t i = 0u; i < 12u; ++i) {
        CHECK_EQ_U64(dst[3u + i], (uint16_t)(0x2000u + i));
    }

    /* Unbound ring rejected */
    struct vida_wave_ctx ctx2;
    CHECK_EQ_I64(vida_wave_init(&ctx2, 1u, 16u, VIDA_FLAG_NONE, 0ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_dma_write(&ctx2, src1, 1u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_dma_read(&ctx2, dst, 1u), VIDA_ERR_INVAL);

    printf("  [Group 2] PASS — Context lifecycle & DMA circular ring\n");
}

/* =========================================================================
 * Group 3 — Module 1 (Multichannel Lifting & Limit-Cycle-Free Q15 LPC)
 * ========================================================================= */

static void test_group3_module1_lifting_lpc(void) {
    /* 3a: Multichannel lifting across all C=1..16 and bits={16,24,32} */
    const uint8_t depths[] = {16u, 24u, 32u};
    int32_t in_buf[16 * 32];
    int32_t out_buf[16 * 32];
    int64_t planar[16 * 32];
    uint32_t rng = 0xA1B2C3D4u;

    for (size_t di = 0u; di < 3u; ++di) {
        uint8_t bps   = depths[di];
        int32_t s_min = (bps == 16u) ? -32768 : ((bps == 24u) ? -8388608 : INT32_MIN);
        int32_t s_max = (bps == 16u) ?  32767 : ((bps == 24u) ?  8388607 : INT32_MAX);
        int64_t exp_side = (int64_t)s_max - (int64_t)s_min;

        for (uint8_t ch = 1u; ch <= 16u; ++ch) {
            size_t frames = 17u;
            for (size_t t = 0u; t < frames; ++t) {
                for (uint8_t c = 0u; c < ch; ++c) {
                    int32_t v;
                    if (t == 0u) {
                        v = ((c & 1u) == 0u) ? s_max : s_min;
                    } else if (t == 1u) {
                        v = ((c & 1u) == 0u) ? s_min : s_max;
                    } else if (t == 2u) {
                        v = 0;
                    } else {
                        uint32_t r = unit_xorshift32(&rng);
                        if (bps == 16u) {
                            v = (int32_t)(int16_t)(r & 0xFFFFu);
                        } else if (bps == 24u) {
                            int32_t x = (int32_t)(r & 0xFFFFFFu);
                            v = (x >= 0x800000) ? (x - 0x1000000) : x;
                        } else {
                            v = (int32_t)r;
                        }
                    }
                    in_buf[t * (size_t)ch + (size_t)c] = v;
                }
            }

            CHECK_EQ_I64(vida_lifting_fwd_i32(in_buf, planar, ch, frames, bps), VIDA_OK);
            if (ch >= 2u) {
                /* Extreme phase opposition check on pair 0 */
                CHECK_EQ_I64(planar[0u * frames + 0u], -1LL);
                CHECK_EQ_I64(planar[1u * frames + 0u], exp_side);
                CHECK_EQ_I64(planar[0u * frames + 1u], -1LL);
                CHECK_EQ_I64(planar[1u * frames + 1u], -exp_side);
            }
            CHECK_EQ_I64(vida_lifting_inv_i32(planar, out_buf, ch, frames, bps), VIDA_OK);
            for (size_t i = 0u; i < frames * (size_t)ch; ++i) {
                CHECK_EQ_I64(out_buf[i], in_buf[i]);
            }
        }
    }

    /* Lifting error & adversarial overflow checks */
    CHECK_EQ_I64(vida_lifting_fwd_i32(NULL, planar, 2u, 4u, 16u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_lifting_fwd_i32(in_buf, NULL, 2u, 4u, 16u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_lifting_fwd_i32(in_buf, planar, 0u, 4u, 16u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_lifting_fwd_i32(in_buf, planar, 17u, 4u, 16u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_lifting_fwd_i32(in_buf, planar, 2u, 4u, 12u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_lifting_fwd_i32(in_buf, planar, 2u, 0u, 16u), VIDA_OK);

    int32_t bad16[2] = {32768, 0};
    CHECK_EQ_I64(vida_lifting_fwd_i32(bad16, planar, 2u, 1u, 16u), VIDA_ERR_INVAL);
    int32_t bad24[2] = {0, -8388609};
    CHECK_EQ_I64(vida_lifting_fwd_i32(bad24, planar, 2u, 1u, 24u), VIDA_ERR_INVAL);

    int64_t adv_planar[2] = {INT64_MAX, INT64_MIN};
    out_buf[0] = 12345;
    CHECK_EQ_I64(vida_lifting_inv_i32(adv_planar, out_buf, 2u, 1u, 32u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(out_buf[0], 12345);
    /* Legal individual mid/side but illegal reconstructed c0=65535 at 16-bit */
    adv_planar[0] = 32767LL;
    adv_planar[1] = 65535LL;
    CHECK_EQ_I64(vida_lifting_inv_i32(adv_planar, out_buf, 2u, 1u, 16u), VIDA_ERR_INVAL);
    CHECK_EQ_I64(out_buf[0], 12345);

    /* 3b: vida_q15_trunc_zero exact match to C11 acc / 32768LL across all corners */
    const int64_t q15_cases[] = {
        0LL, 1LL, -1LL, 32767LL, -32767LL, 32768LL, -32768LL, 32769LL, -32769LL,
        65535LL, -65535LL, 65536LL, -65536LL, 1000000000LL, -1000000000LL,
        INT64_MAX, INT64_MIN, INT64_MIN + 1LL, INT64_MIN + 32767LL, INT64_MIN + 32768LL
    };
    for (size_t i = 0u; i < sizeof(q15_cases) / sizeof(q15_cases[0]); ++i) {
        CHECK_EQ_I64(vida_q15_trunc_zero(q15_cases[i]), q15_cases[i] / 32768LL);
    }

    /* 3c: vida_lpc_get_preset exact table & fallback */
    const int32_t exp_coefs[8][4] = {
        {      0,       0,      0,      0 },
        {  32768,       0,      0,      0 },
        {  65536,  -32768,      0,      0 },
        { 131072, -196608, 131072, -32768 },
        {  31744,       0,      0,      0 },
        {  16384,    8192,   4096,   2048 },
        {  61727,  -29573,      0,      0 },
        {  64845,  -32637,      0,      0 }
    };
    const uint8_t exp_orders[8] = {0u, 1u, 2u, 4u, 1u, 4u, 2u, 2u};
    for (uint8_t p = 0u; p < 8u; ++p) {
        int32_t c[4] = {-1, -1, -1, -1};
        uint8_t ord  = 99u;
        vida_lpc_get_preset(p, c, &ord);
        CHECK_EQ_U64(ord, exp_orders[p]);
        for (int k = 0; k < 4; ++k) {
            CHECK_EQ_I64(c[k], exp_coefs[p][k]);
        }
    }
    int32_t fb[4] = {9, 9, 9, 9};
    uint8_t fb_ord = 9u;
    vida_lpc_get_preset(99u, fb, &fb_ord);
    CHECK_EQ_U64(fb_ord, 0u);
    CHECK_EQ_I64(fb[0], 0);
    vida_lpc_get_preset(3u, NULL, NULL);

    /* 3d: LPC encode/decode roundtrip across P0..P7 including 33-bit extreme Side */
    int64_t sig[64], res[64], rec[64];
    for (size_t i = 0u; i < 64u; ++i) {
        sig[i] = ((i & 1u) == 0u) ? 4294967295LL : -4294967295LL;
    }
    for (uint8_t p = 0u; p < 8u; ++p) {
        int64_t h_enc[4] = {0LL, 0LL, 0LL, 0LL};
        int64_t h_dec[4] = {0LL, 0LL, 0LL, 0LL};
        CHECK_EQ_I64(vida_lpc_encode_channel(sig, res, 64u, p, h_enc), VIDA_OK);
        CHECK_EQ_I64(vida_lpc_decode_channel(res, rec, 64u, p, h_dec), VIDA_OK);
        for (size_t i = 0u; i < 64u; ++i) {
            CHECK_EQ_I64(rec[i], sig[i]);
        }
        for (int k = 0; k < 4; ++k) {
            CHECK_EQ_I64(h_enc[k], h_dec[k]);
        }
        /* In-place + NULL hist */
        memcpy(rec, sig, sizeof(sig));
        CHECK_EQ_I64(vida_lpc_encode_channel(rec, rec, 64u, p, NULL), VIDA_OK);
        CHECK_EQ_I64(vida_lpc_decode_channel(rec, rec, 64u, p, NULL), VIDA_OK);
        for (size_t i = 0u; i < 64u; ++i) {
            CHECK_EQ_I64(rec[i], sig[i]);
        }
    }

    /* Adversarial LPC overflow protection */
    int64_t bad_res[4] = {INT64_MAX, 0LL, 0LL, 0LL};
    int64_t h_guard[4] = {11LL, 22LL, 33LL, 44LL};
    CHECK_EQ_I64(vida_lpc_decode_channel(bad_res, rec, 4u, VIDA_PRED_P3_DIFF4, h_guard),
                 VIDA_ERR_CORRUPT);
    CHECK_EQ_I64(h_guard[0], 11LL);
    CHECK_EQ_I64(vida_lpc_encode_channel(sig, res, 4u, 8u, h_guard), VIDA_ERR_INVAL);

    /* 3e: P6a sanity — Zero-input convergence for P4..P7 under vida_q15_trunc_zero */
    const uint8_t stable_presets[4] = {
        VIDA_PRED_P4_LEAKY1, VIDA_PRED_P5_L1_AR4, VIDA_PRED_P6_RES95, VIDA_PRED_P7_RES998
    };
    const int64_t init_vals[4] = {32768LL, -32768LL, 100000LL, -100000LL};
    for (size_t pi = 0u; pi < 4u; ++pi) {
        int64_t h[4] = {init_vals[pi], -init_vals[pi] / 2LL, init_vals[pi] / 3LL, -17LL};
        int64_t z = 0LL, y = 0LL;
        bool converged = false;
        for (int step = 0; step < 20000; ++step) {
            CHECK_EQ_I64(vida_lpc_decode_channel(&z, &y, 1u, stable_presets[pi], h), VIDA_OK);
            if (h[0] == 0LL && h[1] == 0LL && h[2] == 0LL && h[3] == 0LL) {
                converged = true;
                break;
            }
        }
        CHECK(converged);
    }

    printf("  [Group 3] PASS — Lifting (1..16 ch, 16/24/32b), Q15 trunc_zero & LPC P0..P7\n");
}

/* =========================================================================
 * Group 4 — Module 2 (ZigZag, clz64 & Adaptive Rice)
 * ========================================================================= */

static void test_group4_module2_zigzag_rice(void) {
    /* 4a: ZigZag 32-bit & 64-bit */
    const int32_t z32_vals[] = {0, 1, -1, 2, -2, 32767, -32768, INT32_MAX, INT32_MIN};
    for (size_t i = 0u; i < sizeof(z32_vals) / sizeof(z32_vals[0]); ++i) {
        uint32_t u = vida_zigzag32_enc(z32_vals[i]);
        CHECK_EQ_I64(vida_zigzag32_dec(u), z32_vals[i]);
    }
    CHECK_EQ_U64(vida_zigzag32_enc(0), 0u);
    CHECK_EQ_U64(vida_zigzag32_enc(-1), 1u);
    CHECK_EQ_U64(vida_zigzag32_enc(1), 2u);
    CHECK_EQ_U64(vida_zigzag32_enc(INT32_MAX), 0xFFFFFFFEu);
    CHECK_EQ_U64(vida_zigzag32_enc(INT32_MIN), 0xFFFFFFFFu);

    const int64_t z64_vals[] = {
        0LL, 1LL, -1LL, 2LL, -2LL, INT32_MAX, INT32_MIN,
        (1LL << 36), -(1LL << 36), INT64_MAX, INT64_MIN
    };
    for (size_t i = 0u; i < sizeof(z64_vals) / sizeof(z64_vals[0]); ++i) {
        uint64_t u = vida_zigzag64_enc(z64_vals[i]);
        CHECK_EQ_I64(vida_zigzag64_dec(u), z64_vals[i]);
    }
    CHECK_EQ_U64(vida_zigzag64_enc(INT64_MAX), 0xFFFFFFFFFFFFFFFEULL);
    CHECK_EQ_U64(vida_zigzag64_enc(INT64_MIN), 0xFFFFFFFFFFFFFFFFULL);

    /* 4b: vida_clz64 */
    CHECK_EQ_U64(vida_clz64(0ULL), 64u);
    CHECK_EQ_U64(vida_clz64(UINT64_MAX), 0u);
    for (uint32_t b = 0u; b < 64u; ++b) {
        CHECK_EQ_U64(vida_clz64(1ULL << b), 63u - b);
    }

    /* 4c: vida_rice_estimate_k */
    uint64_t ubuf[64];
    memset(ubuf, 0, sizeof(ubuf));
    CHECK_EQ_U64(vida_rice_estimate_k(NULL, 64u, 16u), 0u);
    CHECK_EQ_U64(vida_rice_estimate_k(ubuf, 0u, 16u), 0u);
    CHECK_EQ_U64(vida_rice_estimate_k(ubuf, 64u, 16u), 0u);

    /* Sparse impulse: 63 zeros + 1 spike -> k=0 outlier guard must win */
    ubuf[31] = 65535ULL;
    CHECK_EQ_U64(vida_rice_estimate_k(ubuf, 64u, 16u), 0u);

    /* Large 64-bit values across partial & full lengths (zero sum overflow!) */
    const size_t est_lens[] = {1u, 2u, 3u, 5u, 7u, 17u, 63u, 64u};
    for (size_t li = 0u; li < sizeof(est_lens) / sizeof(est_lens[0]); ++li) {
        for (size_t i = 0u; i < est_lens[li]; ++i) {
            ubuf[i] = (i == 0u) ? UINT64_MAX : (1ULL << 60u);
        }
        uint8_t k = vida_rice_estimate_k(ubuf, est_lens[li], 32u);
        CHECK(k <= 62u);
    }

    /* 4d: Rice encode/decode roundtrip across 16/24/32-bit, extreme escapes & concatenation */
    int64_t res_in[130], res_out[130];
    uint16_t words[2048];
    const uint8_t depths[] = {16u, 24u, 32u};

    for (size_t di = 0u; di < 3u; ++di) {
        uint8_t bps = depths[di];
        for (size_t i = 0u; i < 130u; ++i) {
            if (bps == 16u) {
                res_in[i] = (i == 7u) ? 65535LL : ((i == 70u) ? -65535LL : (int64_t)((int)i - 65));
            } else if (bps == 24u) {
                res_in[i] = (i == 3u) ? 16777215LL : ((i == 68u) ? -16777215LL : (int64_t)i * 19LL);
            } else {
                if (i == 0u)      res_in[i] = INT64_MAX;
                else if (i == 1u) res_in[i] = INT64_MIN;
                else if (i == 2u) res_in[i] = (1LL << 37);
                else if (i == 3u) res_in[i] = -(1LL << 37);
                else              res_in[i] = (int64_t)i - 50LL;
            }
        }

        size_t w1 = 0u, w2 = 0u, c1 = 0u, c2 = 0u;
        CHECK_EQ_I64(vida_rice_encode_block(res_in, 65u, bps, words, 1024u, &w1), VIDA_OK);
        CHECK_EQ_I64(vida_rice_encode_block(&res_in[65], 65u, bps, &words[w1], 1024u, &w2), VIDA_OK);
        CHECK(w1 > 0u && w2 > 0u);

        /* Decode block 1 with total length w1 + w2 -> must consume EXACTLY w1 (0 over-read!) */
        CHECK_EQ_I64(vida_rice_decode_block(words, w1 + w2, 65u, bps, res_out, &c1), VIDA_OK);
        CHECK_EQ_U64(c1, w1);
        CHECK_EQ_I64(vida_rice_decode_block(&words[c1], w2, 65u, bps, &res_out[65], &c2), VIDA_OK);
        CHECK_EQ_U64(c2, w2);
        for (size_t i = 0u; i < 130u; ++i) {
            CHECK_EQ_I64(res_out[i], res_in[i]);
        }

        /* Exhaustive cap_words = 0..w1-1 -> VIDA_ERR_NOSPC (0 ASan OOB!) */
        for (size_t cap = 0u; cap < w1; ++cap) {
            uint16_t *tight = (cap > 0u) ? (uint16_t *)malloc(cap * sizeof(uint16_t)) : words;
            CHECK(tight != NULL);
            size_t wt = 999u;
            CHECK_EQ_I64(vida_rice_encode_block(res_in, 65u, bps, tight, cap, &wt), VIDA_ERR_NOSPC);
            if (cap > 0u) {
                free(tight);
            }
        }

        /* Truncated decode -> VIDA_ERR_CORRUPT */
        CHECK_EQ_I64(vida_rice_decode_block(words, w1 - 1u, 65u, bps, res_out, &c1), VIDA_ERR_CORRUPT);
    }

    /* Non-zero trailing padding bits rejected */
    int64_t one_zero[1] = {0LL};
    size_t wz = 0u, cz = 0u;
    CHECK_EQ_I64(vida_rice_encode_block(one_zero, 1u, 16u, words, 16u, &wz), VIDA_OK);
    CHECK_EQ_U64(wz, 1u);
    words[0] |= 0x0001u; /* flip last zero-pad bit */
    CHECK_EQ_I64(vida_rice_decode_block(words, 1u, 1u, 16u, res_out, &cz), VIDA_ERR_CORRUPT);

    /* Invalid k > k_max (16-bit k_max=24, put k=31 in top 5 bits) -> VIDA_ERR_CORRUPT */
    words[0] = (uint16_t)(31u << 11u);
    CHECK_EQ_I64(vida_rice_decode_block(words, 1u, 1u, 16u, res_out, &cz), VIDA_ERR_CORRUPT);

    /* Invalid API inputs & 16-bit residual out-of-32-bit-zigzag rejection */
    int64_t huge_res[1] = {1LL << 40};
    CHECK_EQ_I64(vida_rice_encode_block(huge_res, 1u, 16u, words, 16u, &wz), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_rice_encode_block(NULL, 1u, 16u, words, 16u, &wz), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_rice_encode_block(one_zero, 1u, 12u, words, 16u, &wz), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_rice_decode_block(NULL, 1u, 1u, 16u, res_out, &cz), VIDA_ERR_INVAL);

    printf("  [Group 4] PASS — ZigZag32/64, clz64 & Adaptive Rice (0 over-read, 0 OOB)\n");
}

/* =========================================================================
 * Group 5 — Module 3 (Collapse-Free 2-Adic Synthesizer & TPDF Dither)
 * ========================================================================= */

static void test_group5_module3_dither(void) {
    vida_wave_dither_state_t s1, s2;
    vida_dither_init(NULL, 0ULL);
    CHECK_EQ_U64(vida_dither_next_u32(NULL), 0u);
    CHECK_EQ_I64(vida_dither_tpdf(NULL, 1u), 0);

    vida_dither_init(&s1, 0x0123456789ABCDEFULL);
    vida_dither_init(&s2, 0x0123456789ABCDEFULL);
    for (int i = 0; i < 128; ++i) {
        CHECK_EQ_U64(vida_dither_next_u32(&s1), vida_dither_next_u32(&s2));
    }

    /* amplitude_bits == 0 returns 0 without advancing state */
    uint64_t ks_before = s1.ks_state;
    CHECK_EQ_I64(vida_dither_tpdf(&s1, 0u), 0);
    CHECK_EQ_U64(s1.ks_state, ks_before);

    /* Distinct seeds produce distinct streams:
     *   - seeds with distinct upper bits diverge immediately on step 1;
     *   - adjacent seeds (0 vs 1, 0 vs UINT64_MAX) differ immediately in ks_state
     *     and diverge in upper-32-bit output by step 2 (since C is odd, (1|C)==C). */
    vida_dither_init(&s1, 0ULL);
    vida_dither_init(&s2, 0x123456789ABCDEF0ULL);
    CHECK(vida_dither_next_u32(&s1) != vida_dither_next_u32(&s2));
    vida_dither_init(&s1, 0ULL);
    vida_dither_init(&s2, 1ULL);
    (void)vida_dither_next_u32(&s1);
    (void)vida_dither_next_u32(&s2);
    CHECK(s1.ks_state != s2.ks_state);
    CHECK(vida_dither_next_u32(&s1) != vida_dither_next_u32(&s2));
    vida_dither_init(&s1, 0ULL);
    vida_dither_init(&s2, UINT64_MAX);
    (void)vida_dither_next_u32(&s1);
    (void)vida_dither_next_u32(&s2);
    CHECK(s1.ks_state != s2.ks_state);
    CHECK(vida_dither_next_u32(&s1) != vida_dither_next_u32(&s2));

    /* P6b sanity: N=65,536 TPDF 1-LSB stats + 0 state collapses */
    vida_dither_init(&s1, 42ULL);
    const size_t N = 65536u;
    double sum = 0.0, sum2 = 0.0, sum_lag1 = 0.0;
    int32_t prev = 0;
    uint64_t init_ks = s1.ks_state;
    uint32_t collapses = 0u;
    for (size_t i = 0u; i < N; ++i) {
        uint64_t ks_prev = s1.ks_state;
        int32_t d = vida_dither_tpdf(&s1, 1u);
        CHECK(d >= -1 && d <= 1);
        if (s1.ks_state == ks_prev || s1.ks_state == init_ks) {
            collapses++;
        }
        sum += (double)d;
        sum2 += (double)d * (double)d;
        if (i > 0u) {
            sum_lag1 += (double)prev * (double)d;
        }
        prev = d;
    }
    CHECK_EQ_U64(collapses, 0u);
    double mean = sum / (double)N;
    double var  = (sum2 / (double)N) - mean * mean;
    double var_ratio = var / 0.5;
    double r1 = ((sum_lag1 / (double)(N - 1u)) - mean * mean) / var;
    CHECK(mean > -0.05 && mean < 0.05);
    CHECK(var_ratio >= 0.95 && var_ratio <= 1.05);
    CHECK(r1 > -0.02 && r1 < 0.02);

    /* amplitude_bits = 8 -> [-255, +255]; amplitude_bits = 200 -> clamped to 15-bit [-32767, +32767] */
    for (int i = 0; i < 4096; ++i) {
        int32_t d8 = vida_dither_tpdf(&s1, 8u);
        CHECK(d8 >= -255 && d8 <= 255);
        int32_t d200 = vida_dither_tpdf(&s1, 200u);
        CHECK(d200 >= -32767 && d200 <= 32767);
    }

    printf("  [Group 5] PASS — 2-adic TPDF (mean=%.5f, var_ratio=%.5f, r1=%.5f, collapses=0)\n",
           mean, var_ratio, r1);
}

/* =========================================================================
 * Group 6 — Module 4 (F16/F32, Negative Control A, SWAR, AVX2 & Double BIST)
 * ========================================================================= */

static uint32_t gen_f_ack(uint32_t h, uint32_t a, uint32_t c, uint32_t k) {
    uint32_t mask = (1u << k) - 1u;
    return ((a * h + c) & mask) ^ (h >> 1u);
}

static uint32_t gen_zipper_inv_ack(uint32_t y, uint32_t a, uint32_t c, uint32_t k) {
    uint32_t mask = (1u << k) - 1u;
    uint32_t x    = 0u;
    for (uint32_t j = 0u; j + 1u < k; ++j) {
        uint32_t t = ((a * x + c) & mask) ^ y;
        x |= ((t >> j) & 1u) << (j + 1u);
    }
    uint32_t fx   = gen_f_ack(x, a, c, k);
    uint32_t diff = fx ^ y;
    uint32_t mm   = (0u - ((diff >> (k - 1u)) & 1u)) & mask;
    return x ^ mm;
}

/* In-harness ALU fault models verifying P4 fault observability limits */
static uint16_t alu_fault_inv_x(uint16_t y, uint16_t c, uint32_t mode, uint32_t bit,
                                uint16_t *syn_acc) {
    uint32_t a  = ((((uint32_t)c) << 1u) | 1u) & 0xFFFFu;
    uint32_t cu = (uint32_t)c;
    uint32_t yu = (uint32_t)y;
    uint32_t x  = 0u;
    for (uint32_t m = 2u; m != 0x10000u; m <<= 1u) {
        x |= (((a * x + cu) ^ yu) << 1u) & m;
    }
    if (mode == 0u)      x ^= (1u << bit);           /* alu_x_bit_flip */
    else if (mode == 1u) x |= (1u << bit);           /* alu_x_stuck_at_1 */
    else if (mode == 2u) x &= ~(1u << bit);          /* alu_x_stuck_at_0 */

    uint32_t fx = ((a * x + cu) & 0xFFFFu) ^ (x >> 1u);
    if (mode == 3u)      fx ^= (1u << bit);          /* alu_fx_bit_flip */

    uint32_t diff = fx ^ yu;
    if (syn_acc != NULL) {
        *syn_acc = (uint16_t)((uint32_t)(*syn_acc) | (diff & 0x7FFFu));
    }
    uint32_t mask = (0u - ((diff >> 15u) & 1u)) & 0xFFFFu;
    return (uint16_t)(x ^ mask);
}

static void test_group6_module4_bijection_bist(void) {
    /* 6a: Exhaustive 65,536-state sweep for c in {0, 1, 36, 32768, 65535} */
    uint16_t *all_in   = (uint16_t *)malloc(65536u * sizeof(uint16_t));
    uint16_t *fwd_sc   = (uint16_t *)malloc(65536u * sizeof(uint16_t));
    uint16_t *fwd_sw   = (uint16_t *)malloc(65536u * sizeof(uint16_t));
    uint16_t *fwd_av   = (uint16_t *)malloc(65536u * sizeof(uint16_t));
    uint16_t *inv_sc   = (uint16_t *)malloc(65536u * sizeof(uint16_t));
    uint16_t *inv_sw   = (uint16_t *)malloc(65536u * sizeof(uint16_t));
    uint16_t *inv_av   = (uint16_t *)malloc(65536u * sizeof(uint16_t));
    uint8_t  *seen     = (uint8_t  *)malloc(65536u);
    CHECK(all_in && fwd_sc && fwd_sw && fwd_av && inv_sc && inv_sw && inv_av && seen);

    for (uint32_t h = 0u; h < 65536u; ++h) {
        all_in[h] = (uint16_t)h;
    }

    const uint16_t cs[] = {0u, 1u, 36u, 32768u, 65535u};
    for (size_t ci = 0u; ci < sizeof(cs) / sizeof(cs[0]); ++ci) {
        uint16_t c = cs[ci];
        memset(seen, 0, 65536u);
        uint32_t distinct = 0u;
        uint16_t syn16    = 0u;

        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint16_t y  = vida_f16_fwd((uint16_t)h, c);
            uint16_t ym = vida_f16_fwd((uint16_t)(~h), c);
            CHECK_EQ_U64((uint16_t)(y ^ ym), 0x8000u);
            if (!seen[y]) {
                seen[y] = 1u;
                distinct++;
            }
            uint16_t rec = vida_f16_inv(y, c, &syn16);
            CHECK_EQ_U64(rec, (uint16_t)h);
        }
        CHECK_EQ_U64(distinct, 65536u);
        CHECK_EQ_U64(syn16, 0u);
        CHECK_EQ_U64(vida_f16_inv(vida_f16_fwd(0x1234u, c), c, NULL), 0x1234u);

        uint32_t syn_sc = 0u, syn_sw = 0u, syn_av = 0u;
        vida_f16_fwd_batch_scalar(all_in, fwd_sc, 65536u, c);
        vida_f16_fwd_batch_swar(all_in, fwd_sw, 65536u, c);
        vida_f16_inv_batch_scalar(fwd_sc, inv_sc, 65536u, c, &syn_sc);
        vida_f16_inv_batch_swar(fwd_sw, inv_sw, 65536u, c, &syn_sw);
        CHECK_EQ_U64(syn_sc, 0u);
        CHECK_EQ_U64(syn_sw, 0u);
        CHECK(memcmp(fwd_sc, fwd_sw, 65536u * sizeof(uint16_t)) == 0);
        CHECK(memcmp(inv_sc, all_in, 65536u * sizeof(uint16_t)) == 0);
        CHECK(memcmp(inv_sw, all_in, 65536u * sizeof(uint16_t)) == 0);

        if (vida_avx2_compiled()) {
            CHECK_EQ_I64(vida_f16_fwd_batch_avx2(all_in, fwd_av, 65536u, c, VIDA_FLAG_SIMD_SAVED),
                         VIDA_OK);
            CHECK_EQ_I64(vida_f16_inv_batch_avx2(fwd_av, inv_av, 65536u, c, VIDA_FLAG_SIMD_SAVED,
                                                 &syn_av), VIDA_OK);
            CHECK_EQ_U64(syn_av, 0u);
            CHECK(memcmp(fwd_av, fwd_sc, 65536u * sizeof(uint16_t)) == 0);
            CHECK(memcmp(inv_av, all_in, 65536u * sizeof(uint16_t)) == 0);
        }
    }

    /* 6b: Negative Control A (P2 exact theoretical counts) */
    {
        /* F_{5,0,3} */
        uint8_t s8[8] = {0};
        uint32_t d = 0u;
        for (uint32_t h = 0u; h < 8u; ++h) {
            uint32_t y = gen_f_ack(h, 5u, 0u, 3u);
            if (!s8[y]) { s8[y] = 1u; d++; }
        }
        CHECK_EQ_U64(8u - d, 4u);
        CHECK_EQ_U64(gen_f_ack(0u, 5u, 0u, 3u), 0u);
        CHECK_EQ_U64(gen_f_ack(7u, 5u, 0u, 3u), 0u);

        /* F_{5,0,16} */
        memset(seen, 0, 65536u);
        d = 0u;
        uint32_t mfail = 0u;
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint32_t y  = gen_f_ack(h, 5u, 0u, 16u);
            uint32_t ym = gen_f_ack((~h) & 0xFFFFu, 5u, 0u, 16u);
            if (!seen[y]) { seen[y] = 1u; d++; }
            if ((y ^ ym) != 0x8000u) mfail++;
        }
        CHECK_EQ_U64(65536u - d, 16724u);
        CHECK_EQ_U64(mfail, 65536u);
        CHECK_EQ_U64(gen_f_ack(0u, 5u, 0u, 16u), 0x0000u);
        CHECK_EQ_U64(gen_f_ack(29127u, 5u, 0u, 16u), 0x0000u);
        CHECK_EQ_U64(gen_f_ack(36408u, 5u, 0u, 16u), 0x8004u);
        CHECK_EQ_U64(gen_f_ack(65535u, 5u, 0u, 16u), 0x8004u);

        /* F_{2,0,1}, F_{2,0,15}, F_{2,0,16} */
        CHECK_EQ_U64(gen_f_ack(0u, 2u, 0u, 1u), 0u);
        CHECK_EQ_U64(gen_f_ack(1u, 2u, 0u, 1u), 0u);

        memset(seen, 0, 32768u);
        d = 0u;
        for (uint32_t h = 0u; h < 32768u; ++h) {
            uint32_t y = gen_f_ack(h, 2u, 0u, 15u);
            if (!seen[y]) { seen[y] = 1u; d++; }
        }
        CHECK_EQ_U64(32768u - d, 16384u);

        memset(seen, 0, 65536u);
        d = 0u;
        mfail = 0u;
        uint32_t zfail = 0u;
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint32_t y  = gen_f_ack(h, 2u, 0u, 16u);
            uint32_t ym = gen_f_ack((~h) & 0xFFFFu, 2u, 0u, 16u);
            if (!seen[y]) { seen[y] = 1u; d++; }
            if ((y ^ ym) == 0x8001u) mfail++;
            if (gen_zipper_inv_ack(y, 2u, 0u, 16u) != h) zfail++;
        }
        CHECK_EQ_U64(65536u - d, 0u);
        CHECK_EQ_U64(mfail, 65536u);
        CHECK_EQ_U64(zfail, 32768u);

        /* F_{4,0,16} */
        memset(seen, 0, 65536u);
        d = 0u;
        mfail = 0u;
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint32_t y  = gen_f_ack(h, 4u, 0u, 16u);
            uint32_t ym = gen_f_ack((~h) & 0xFFFFu, 4u, 0u, 16u);
            if (!seen[y]) { seen[y] = 1u; d++; }
            if ((y ^ ym) != 0x8000u) mfail++;
        }
        CHECK_EQ_U64(65536u - d, 32768u);
        CHECK_EQ_U64(mfail, 65536u);
    }

    /* 6c: Edge lengths n=0..135, unaligned (buf+1), in-place, OR-accumulation & AVX2 guard */
    uint16_t raw_buf[140], tmp_sc[140], tmp_sw[140], tmp_av[140];
    for (uint16_t i = 0u; i < 140u; ++i) {
        raw_buf[i] = (uint16_t)(i * 0x9E37u + 13u);
    }
    for (size_t n = 0u; n <= 135u; ++n) {
        const uint16_t *in_u = raw_buf + 1u; /* 2-byte unaligned */
        uint16_t *o_sc = tmp_sc + 1u;
        uint16_t *o_sw = tmp_sw + 1u;
        uint16_t *o_av = tmp_av + 1u;

        memcpy(o_sc, in_u, n * sizeof(uint16_t));
        memcpy(o_sw, in_u, n * sizeof(uint16_t));
        memcpy(o_av, in_u, n * sizeof(uint16_t));

        /* In-place forward */
        vida_f16_fwd_batch_scalar(o_sc, o_sc, n, 36u);
        vida_f16_fwd_batch_swar(o_sw, o_sw, n, 36u);
        CHECK(memcmp(o_sc, o_sw, n * sizeof(uint16_t)) == 0);
        if (vida_avx2_compiled()) {
            CHECK_EQ_I64(vida_f16_fwd_batch_avx2(o_av, o_av, n, 36u, VIDA_FLAG_SIMD_SAVED),
                         VIDA_OK);
            CHECK(memcmp(o_sc, o_av, n * sizeof(uint16_t)) == 0);
        }

        /* In-place inverse + pre-seeded OR-accumulation */
        uint32_t s_sc = 0x0101u, s_sw = 0x0101u, s_av = 0x0101u;
        vida_f16_inv_batch_scalar(o_sc, o_sc, n, 36u, &s_sc);
        vida_f16_inv_batch_swar(o_sw, o_sw, n, 36u, &s_sw);
        CHECK_EQ_U64(s_sc, 0x0101u);
        CHECK_EQ_U64(s_sw, 0x0101u);
        CHECK(memcmp(o_sc, in_u, n * sizeof(uint16_t)) == 0);
        CHECK(memcmp(o_sw, in_u, n * sizeof(uint16_t)) == 0);

        if (vida_avx2_compiled()) {
            CHECK_EQ_I64(vida_f16_inv_batch_avx2(o_av, o_av, n, 36u, VIDA_FLAG_SIMD_SAVED, &s_av),
                         VIDA_OK);
            CHECK_EQ_U64(s_av, 0x0101u);
            CHECK(memcmp(o_av, in_u, n * sizeof(uint16_t)) == 0);
        }
    }

    /* NULL safety & AVX2 guard / non-AVX2 stub check */
    vida_f16_fwd_batch_scalar(NULL, tmp_sc, 8u, 36u);
    vida_f16_inv_batch_scalar(NULL, tmp_sc, 8u, 36u, NULL);
    vida_f16_fwd_batch_swar(NULL, tmp_sw, 8u, 36u);
    vida_f16_inv_batch_swar(NULL, tmp_sw, 8u, 36u, NULL);
    vida_f16_inv_batch_swar(raw_buf, tmp_sw, 16u, 36u, NULL);

    tmp_av[0] = 0xDEADu;
    if (vida_avx2_compiled()) {
        CHECK_EQ_I64(vida_f16_fwd_batch_avx2(raw_buf, tmp_av, 16u, 36u, VIDA_FLAG_NONE),
                     VIDA_ERR_SIMD_UNSAFE);
        CHECK_EQ_I64(vida_f16_inv_batch_avx2(raw_buf, tmp_av, 16u, 36u, VIDA_FLAG_NONE, NULL),
                     VIDA_ERR_SIMD_UNSAFE);
        CHECK_EQ_I64(vida_f16_fwd_batch_avx2(NULL, NULL, 0u, 36u, VIDA_FLAG_NONE),
                     VIDA_ERR_SIMD_UNSAFE);
        CHECK_EQ_I64(vida_f16_inv_batch_avx2(NULL, NULL, 0u, 36u, VIDA_FLAG_NONE, NULL),
                     VIDA_ERR_SIMD_UNSAFE);
        CHECK_EQ_U64(tmp_av[0], 0xDEADu);
        CHECK_EQ_I64(vida_f16_fwd_batch_avx2(NULL, tmp_av, 16u, 36u, VIDA_FLAG_SIMD_SAVED),
                     VIDA_ERR_INVAL);
        CHECK_EQ_I64(vida_f16_inv_batch_avx2(raw_buf, NULL, 16u, 36u, VIDA_FLAG_SIMD_SAVED, NULL),
                     VIDA_ERR_INVAL);
        CHECK_EQ_I64(vida_f16_inv_batch_avx2(raw_buf, tmp_av, 16u, 36u, VIDA_FLAG_SIMD_SAVED, NULL),
                     VIDA_OK);
    } else {
        CHECK_EQ_I64(vida_f16_fwd_batch_avx2(raw_buf, tmp_av, 16u, 36u, VIDA_FLAG_SIMD_SAVED),
                     VIDA_ERR_UNSUPPORTED);
        CHECK_EQ_I64(vida_f16_inv_batch_avx2(raw_buf, tmp_av, 16u, 36u, VIDA_FLAG_SIMD_SAVED, NULL),
                     VIDA_ERR_UNSUPPORTED);
        CHECK_EQ_I64(vida_f16_fwd_batch_avx2(raw_buf, tmp_av, 16u, 36u, VIDA_FLAG_NONE),
                     VIDA_ERR_UNSUPPORTED);
        CHECK_EQ_U64(tmp_av[0], 0xDEADu);
    }

    /* 6d: k = 32 (vida_f32_fwd / vida_f32_inv) */
    const uint32_t c32s[] = {0u, 1u, 36u, 0x7FFFFFFFu, 0x80000000u, 0xFFFFFFFEu, 0xFFFFFFFFu};
    const uint32_t h32s[] = {0u, 1u, 2u, 0x7FFFFFFFu, 0x80000000u, 0xFFFFFFFEu, 0xFFFFFFFFu, 0xA55A1234u};
    uint32_t rng = 0x13579BDFu;
    for (size_t ci = 0u; ci < sizeof(c32s) / sizeof(c32s[0]); ++ci) {
        uint32_t c32 = c32s[ci];
        uint32_t syn32 = 0u;
        for (size_t hi = 0u; hi < sizeof(h32s) / sizeof(h32s[0]); ++hi) {
            uint32_t h  = h32s[hi];
            uint32_t y  = vida_f32_fwd(h, c32);
            uint32_t ym = vida_f32_fwd(~h, c32);
            CHECK_EQ_U64(y ^ ym, 0x80000000u);
            CHECK_EQ_U64(vida_f32_inv(y, c32, &syn32), h);
        }
        for (int k = 0; k < 2000; ++k) {
            uint32_t h  = unit_xorshift32(&rng);
            uint32_t y  = vida_f32_fwd(h, c32);
            uint32_t ym = vida_f32_fwd(~h, c32);
            CHECK_EQ_U64(y ^ ym, 0x80000000u);
            CHECK_EQ_U64(vida_f32_inv(y, c32, &syn32), h);
        }
        CHECK_EQ_U64(syn32, 0u);
        CHECK_EQ_U64(vida_f32_inv(vida_f32_fwd(0xDEADBEEFu, c32), c32, NULL), 0xDEADBEEFu);
    }

    /* 6e: Double Inline BIST — 4,608-case blind DMA + seeded + pre-F law + ALU fault models */
    uint16_t seed_sets[3][16];
    for (uint16_t l = 0u; l < 16u; ++l) {
        seed_sets[0][l] = (uint16_t)(0x1234u + l * 0x1111u);
        seed_sets[1][l] = 0x0000u;
        seed_sets[2][l] = 0xFFFFu;
    }

    vida_bist_canary_emit(NULL, 36u, NULL);
    vida_wave_bist_report_t rep;
    uint16_t canary[64], faulted[64];
    CHECK_EQ_I64(vida_bist_canary_verify_blind(NULL, 36u, &rep), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_bist_canary_verify_blind(canary, 36u, NULL), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_bist_canary_verify(NULL, seed_sets[0], 36u, &rep), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_bist_canary_verify(canary, NULL, 36u, &rep), VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_bist_canary_verify(canary, seed_sets[0], 36u, NULL), VIDA_ERR_INVAL);

    uint32_t dma_cases_passed = 0u;
    for (int s = 0; s < 3; ++s) {
        uint16_t c = (uint16_t)(36u + (uint16_t)s * 1000u);
        vida_bist_canary_emit(seed_sets[s], c, canary);

        /* Healthy blind & seeded */
        CHECK_EQ_I64(vida_bist_canary_verify_blind(canary, c, &rep), VIDA_OK);
        CHECK_EQ_U64(rep.ok, 1u);
        CHECK_EQ_U64(rep.dma_canary_mask, 0u);
        CHECK_EQ_U64(rep.alu_syndrome, 0u);
        CHECK_EQ_U64(rep.fault_kind, VIDA_BIST_FAULT_NONE);
        CHECK_EQ_U64(rep.fault_lane, 0xFFu);
        CHECK_EQ_U64(rep.fault_bit, 0xFFu);

        CHECK_EQ_I64(vida_bist_canary_verify(canary, seed_sets[s], c, &rep), VIDA_OK);
        CHECK_EQ_U64(rep.ok, 1u);

        /* 16 lanes x 16 bits x (4 single-word bit flips + bus stuck-0 + bus stuck-1) = 1,536/seed */
        for (uint32_t l = 0u; l < 16u; ++l) {
            for (uint32_t b = 0u; b < 16u; ++b) {
                uint16_t bmask = (uint16_t)(1u << b);
                /* 4 single-word bit flips */
                for (uint32_t w = 0u; w < 4u; ++w) {
                    memcpy(faulted, canary, sizeof(canary));
                    faulted[4u * l + w] ^= bmask;
                    CHECK_EQ_I64(vida_bist_canary_verify_blind(faulted, c, &rep), VIDA_ERR_BIST_DMA);
                    CHECK_EQ_U64(rep.ok, 0u);
                    CHECK_EQ_U64(rep.fault_kind, VIDA_BIST_FAULT_DMA);
                    CHECK_EQ_U64(rep.alu_syndrome, 0u);
                    CHECK_EQ_U64(rep.dma_canary_mask, (uint16_t)(1u << l));
                    CHECK_EQ_U64(rep.fault_lane, l);
                    CHECK_EQ_U64(rep.fault_bit_mask, bmask);
                    CHECK_EQ_U64(rep.fault_bit, b);
                    dma_cases_passed++;
                }
                /* Bus stuck-at-0 */
                memcpy(faulted, canary, sizeof(canary));
                for (uint32_t w = 0u; w < 4u; ++w) {
                    faulted[4u * l + w] &= (uint16_t)(~bmask);
                }
                CHECK_EQ_I64(vida_bist_canary_verify_blind(faulted, c, &rep), VIDA_ERR_BIST_DMA);
                CHECK_EQ_U64(rep.fault_kind, VIDA_BIST_FAULT_DMA);
                CHECK_EQ_U64(rep.dma_canary_mask, (uint16_t)(1u << l));
                CHECK_EQ_U64(rep.fault_lane, l);
                CHECK_EQ_U64(rep.fault_bit_mask, bmask);
                CHECK_EQ_U64(rep.fault_bit, b);
                dma_cases_passed++;

                /* Bus stuck-at-1 */
                memcpy(faulted, canary, sizeof(canary));
                for (uint32_t w = 0u; w < 4u; ++w) {
                    faulted[4u * l + w] |= bmask;
                }
                CHECK_EQ_I64(vida_bist_canary_verify_blind(faulted, c, &rep), VIDA_ERR_BIST_DMA);
                CHECK_EQ_U64(rep.fault_kind, VIDA_BIST_FAULT_DMA);
                CHECK_EQ_U64(rep.dma_canary_mask, (uint16_t)(1u << l));
                CHECK_EQ_U64(rep.fault_lane, l);
                CHECK_EQ_U64(rep.fault_bit_mask, bmask);
                CHECK_EQ_U64(rep.fault_bit, b);
                dma_cases_passed++;
            }
        }
    }
    CHECK_EQ_U64(dma_cases_passed, 4608u);

    /* Seeded verify: preserves exact 1-bit DMA fault_bit_mask & detects wrong-seed canary */
    vida_bist_canary_emit(seed_sets[0], 36u, canary);
    memcpy(faulted, canary, sizeof(canary));
    faulted[4u * 5u + 0u] ^= (uint16_t)(1u << 9u);
    CHECK_EQ_I64(vida_bist_canary_verify(faulted, seed_sets[0], 36u, &rep), VIDA_ERR_BIST_DMA);
    CHECK_EQ_U64(rep.fault_lane, 5u);
    CHECK_EQ_U64(rep.fault_bit_mask, (uint16_t)(1u << 9u));
    CHECK_EQ_U64(rep.fault_bit, 9u);

    uint16_t wrong_seeds[16];
    memcpy(wrong_seeds, seed_sets[0], sizeof(wrong_seeds));
    wrong_seeds[7] ^= 0x0040u;
    CHECK_EQ_I64(vida_bist_canary_verify(canary, wrong_seeds, 36u, &rep), VIDA_ERR_BIST_DMA);
    CHECK_EQ_U64(rep.fault_lane, 7u);
    CHECK_EQ_U64(rep.fault_bit_mask, 0x0040u);
    CHECK_EQ_U64(rep.fault_bit, 6u);

    /* Pre-F differential law: ctz(F(h ^ 2^b) ^ F(h)) == max(0, b - 1) for all b=0..15 */
    for (uint32_t b = 0u; b < 16u; ++b) {
        uint16_t h    = 0x5A3Cu;
        uint16_t diff = (uint16_t)(vida_f16_fwd((uint16_t)(h ^ (1u << b)), 36u) ^
                                   vida_f16_fwd(h, 36u));
        CHECK(diff != 0u);
        uint32_t ctz = 0u;
        while ((((uint32_t)diff >> ctz) & 1u) == 0u) {
            ctz++;
        }
        uint32_t expected_ctz = (b == 0u) ? 0u : (b - 1u);
        CHECK_EQ_U64(ctz, expected_ctz);
    }

    /* In-harness ALU fault models (P4 exact rates) */
    uint32_t det_x_flip = 0u, det_x_s1 = 0u, det_x_s0 = 0u;
    uint32_t det_fx_syn = 0u, det_fx_comb = 0u;
    for (uint32_t b = 0u; b < 16u; ++b) {
        uint16_t s0 = 0u, s1 = 0u, s2 = 0u, s3 = 0u;
        uint16_t rt_err_fx = 0u;
        for (uint32_t i = 0u; i < 256u; ++i) {
            /* Diverse batch exercising both 0 and 1 across all unanchored bits 1..15 of x */
            uint16_t h = (uint16_t)(i * 0x9E37u + 13u);
            uint16_t y = vida_f16_fwd(h, 36u);
            (void)alu_fault_inv_x(y, 36u, 0u, b, &s0);
            (void)alu_fault_inv_x(y, 36u, 1u, b, &s1);
            (void)alu_fault_inv_x(y, 36u, 2u, b, &s2);
            uint16_t h_fx = alu_fault_inv_x(y, 36u, 3u, b, &s3);
            rt_err_fx |= (uint16_t)(vida_f16_fwd(h_fx, 36u) ^ y);
        }
        if (s0 != 0u) det_x_flip++;
        if (s1 != 0u) det_x_s1++;
        if (s2 != 0u) det_x_s0++;
        if (s3 != 0u) det_fx_syn++;
        if (s3 != 0u || rt_err_fx != 0u) det_fx_comb++;
    }
    CHECK_EQ_U64(det_x_flip, 16u);
    CHECK_EQ_U64(det_x_s1, 16u);
    CHECK_EQ_U64(det_x_s0, 15u);
    CHECK_EQ_U64(det_fx_syn, 15u);
    CHECK_EQ_U64(det_fx_comb, 16u);

    free(all_in);
    free(fwd_sc);
    free(fwd_sw);
    free(fwd_av);
    free(inv_sc);
    free(inv_sw);
    free(inv_av);
    free(seen);

    printf("  [Group 6] PASS — F16(65536x5)/F32, NegCtrl A, SWAR/AVX2 (%s), BIST(4608/4608 DMA, ALU 16/16)\n",
           vida_avx2_compiled() ? "AVX2=ON" : "AVX2=STUB");
}

/* =========================================================================
 * Group 7 — End-to-End Unified Frame Codec (i16 & i32, All Flags & Errors)
 * ========================================================================= */

static void test_group7_frame_codec(void) {
    struct vida_wave_ctx enc, dec;
    uint16_t wire[32768];
    uint16_t wire_bypass[32768];
    int32_t  pcm32_in[16 * 256], pcm32_out[16 * 256];
    int16_t  pcm16_in[16 * 256], pcm16_out[16 * 256];
    vida_wave_bist_report_t bist;

    /* 7a: All C in 1..16, all depths {16, 24, 32}, varying frames < 256 and == 256 */
    const uint8_t depths[]    = {16u, 24u, 32u};
    const size_t  frame_cnts[] = {1u, 7u, 63u, 64u, 65u, 127u, 256u};
    uint32_t rng = 0x55AA33CCu;

    for (uint8_t ch = 1u; ch <= 16u; ++ch) {
        for (size_t di = 0u; di < 3u; ++di) {
            uint8_t bps = depths[di];
            size_t  fr  = frame_cnts[(size_t)(ch + di) % (sizeof(frame_cnts) / sizeof(frame_cnts[0]))];
            int32_t s_min = (bps == 16u) ? -32768 : ((bps == 24u) ? -8388608 : INT32_MIN);
            int32_t s_max = (bps == 16u) ?  32767 : ((bps == 24u) ?  8388607 : INT32_MAX);

            for (size_t t = 0u; t < fr; ++t) {
                for (uint8_t c = 0u; c < ch; ++c) {
                    int32_t v;
                    if (t == 0u && fr >= 2u) {
                        v = ((c & 1u) == 0u) ? s_max : s_min;
                    } else if (t == 1u && fr >= 2u) {
                        v = ((c & 1u) == 0u) ? s_min : s_max;
                    } else {
                        double s = unit_sin(6.283185307179586 * (double)t * (double)(c + 1u) / 48.0);
                        double amp = (bps == 16u) ? 20000.0 : ((bps == 24u) ? 4000000.0 : 1000000000.0);
                        v = (int32_t)(s * amp) + (int32_t)(unit_xorshift32(&rng) & 15u);
                    }
                    pcm32_in[t * (size_t)ch + (size_t)c] = v;
                    if (bps == 16u) {
                        pcm16_in[t * (size_t)ch + (size_t)c] = (int16_t)v;
                    }
                }
            }

            /* Single-ctx encode-then-decode (i32) */
            CHECK_EQ_I64(vida_wave_init(&enc, ch, bps, VIDA_FLAG_NONE, 0xABCDULL + ch), VIDA_OK);
            size_t wlen = 0u, dec_fr = 0u;
            CHECK_EQ_I64(vida_wave_encode_frame_i32(&enc, pcm32_in, fr, wire, 32768u, &wlen),
                         VIDA_OK);
            CHECK(wlen >= VIDA_WAVE_FRAME_HEADER_WORDS + ch);
            CHECK_EQ_U64(enc.frame_id, 1u);
            CHECK_EQ_I64(vida_wave_decode_frame_i32(&enc, wire, wlen, pcm32_out, fr, &dec_fr, &bist),
                         VIDA_OK);
            CHECK_EQ_U64(dec_fr, fr);
            CHECK_EQ_U64(bist.ok, 1u);
            CHECK_EQ_U64(enc.last_bist.ok, 1u);
            for (size_t i = 0u; i < fr * (size_t)ch; ++i) {
                CHECK_EQ_I64(pcm32_out[i], pcm32_in[i]);
            }

            /* i16 API check when bps == 16 */
            if (bps == 16u) {
                CHECK_EQ_I64(vida_wave_init(&enc, ch, 16u, VIDA_FLAG_NONE, 0xABCDULL + ch), VIDA_OK);
                CHECK_EQ_I64(vida_wave_init(&dec, ch, 16u, VIDA_FLAG_SIMD_SAVED, 0x9999ULL), VIDA_OK);
                size_t wlen16 = 0u;
                CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, fr, wire, 32768u, &wlen16),
                             VIDA_OK);
                CHECK_EQ_U64(wlen16, wlen); /* identical wire length between i16 & i32 */
                CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire, wlen16, pcm16_out, fr,
                                                        &dec_fr, &bist), VIDA_OK);
                CHECK_EQ_U64(dec_fr, fr);
                CHECK_EQ_U64(bist.ok, 1u);
                for (size_t i = 0u; i < fr * (size_t)ch; ++i) {
                    CHECK_EQ_I64(pcm16_out[i], pcm16_in[i]);
                }
            }
        }
    }

    /* 7b: Multi-frame streaming (frame_id 0..3 -> c=36..39), zero-ancilla size conservation,
     *     VIDA_FLAG_SIMD_SAVED wire parity, and Negative Control B (VIDA_FLAG_PRE_RICE_BIJ) */
    for (size_t t = 0u; t < 256u; ++t) {
        double s = unit_sin(6.283185307179586 * 1000.0 * (double)t / 48000.0);
        pcm16_in[2u * t + 0u] = (int16_t)(s * 28000.0);
        pcm16_in[2u * t + 1u] = (int16_t)(s * 27000.0);
    }

    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_NONE, 12345ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_init(&dec, 2u, 16u, VIDA_FLAG_NONE, 54321ULL), VIDA_OK);
    for (uint32_t fid = 0u; fid < 4u; ++fid) {
        size_t wlen = 0u, dfr = 0u;
        CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire, 4096u, &wlen), VIDA_OK);
        CHECK_EQ_U64(wire[2], fid);
        CHECK_EQ_U64(wire[4], (uint16_t)(VIDA_WAVE_BASE_C + fid));
        CHECK_EQ_U64(wire[1] & VIDA_FLAG_SIMD_SAVED, 0u);
        CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire, wlen, pcm16_out, 256u, &dfr, &bist),
                     VIDA_OK);
        CHECK_EQ_U64(dfr, 256u);
        CHECK_EQ_U64(bist.ok, 1u);
        CHECK(memcmp(pcm16_in, pcm16_out, 512u * sizeof(int16_t)) == 0);
    }

    /* Zero-ancilla size conservation: default post-Rice F == BYPASS_BIJ (exact payload words!) */
    size_t len_post = 0u, len_bypass = 0u, len_simd = 0u, len_pre = 0u;
    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_NONE, 777ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire, 4096u, &len_post), VIDA_OK);

    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_SIMD_SAVED, 777ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire_bypass, 4096u, &len_simd),
                 VIDA_OK);
    CHECK_EQ_U64(len_simd, len_post);
    CHECK(memcmp(wire, wire_bypass, len_post * sizeof(uint16_t)) == 0); /* SIMD_SAVED never on wire */

    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_BYPASS_BIJ, 777ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire_bypass, 4096u, &len_bypass),
                 VIDA_OK);
    CHECK_EQ_U64(len_post, len_bypass);
    size_t dfr = 0u;
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_bypass, pcm16_out, 256u,
                                            &dfr, &bist), VIDA_OK);
    CHECK(memcmp(pcm16_in, pcm16_out, 512u * sizeof(int16_t)) == 0);

    /* Negative Control B: VIDA_FLAG_PRE_RICE_BIJ lossless roundtrip + bps avalanche delta >= +2.0 */
    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_PRE_RICE_BIJ, 777ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire_bypass, 4096u, &len_pre),
                 VIDA_OK);
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_pre, pcm16_out, 256u,
                                            &dfr, &bist), VIDA_OK);
    CHECK_EQ_U64(bist.ok, 1u);
    CHECK(memcmp(pcm16_in, pcm16_out, 512u * sizeof(int16_t)) == 0);
    double bps_post = (double)(len_post - VIDA_WAVE_FRAME_HEADER_WORDS) * 16.0 / 512.0;
    double bps_pre  = (double)(len_pre  - VIDA_WAVE_FRAME_HEADER_WORDS) * 16.0 / 512.0;
    CHECK(bps_pre >= 15.5);
    CHECK((bps_pre - bps_post) >= 2.0);

    /* Also test PRE_RICE_BIJ on 24-bit and 32-bit i32 lossless */
    for (size_t di = 1u; di < 3u; ++di) {
        uint8_t bps = depths[di];
        for (size_t i = 0u; i < 64u * 2u; ++i) {
            pcm32_in[i] = (bps == 24u) ? ((int32_t)i * 5000 - 300000) : ((int32_t)i * 1000000 - 50000000);
        }
        CHECK_EQ_I64(vida_wave_init(&enc, 2u, bps, VIDA_FLAG_PRE_RICE_BIJ, 888ULL), VIDA_OK);
        CHECK_EQ_I64(vida_wave_init(&dec, 2u, bps, VIDA_FLAG_NONE, 999ULL), VIDA_OK);
        size_t wl = 0u;
        CHECK_EQ_I64(vida_wave_encode_frame_i32(&enc, pcm32_in, 64u, wire_bypass, 4096u, &wl), VIDA_OK);
        CHECK_EQ_I64(vida_wave_decode_frame_i32(&dec, wire_bypass, wl, pcm32_out, 64u, &dfr, &bist),
                     VIDA_OK);
        CHECK_EQ_U64(bist.ok, 1u);
        for (size_t i = 0u; i < 128u; ++i) {
            CHECK_EQ_I64(pcm32_out[i], pcm32_in[i]);
        }
    }

    /* 7c: VIDA_FLAG_HYBRID_DITHER (dither_bits=0 lossless; dither_bits={1,2,4} bounded & smaller) */
    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 4242ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_init(&dec, 2u, 16u, VIDA_FLAG_NONE, 0ULL), VIDA_OK);
    enc.dither_bits = 0u;
    size_t len_h0 = 0u;
    CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire_bypass, 4096u, &len_h0),
                 VIDA_OK);
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_h0, pcm16_out, 256u, &dfr, &bist),
                 VIDA_OK);
    CHECK(memcmp(pcm16_in, pcm16_out, 512u * sizeof(int16_t)) == 0);

    const uint8_t qs[] = {1u, 2u, 4u};
    for (size_t qi = 0u; qi < 3u; ++qi) {
        uint8_t q = qs[qi];
        CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 4242ULL), VIDA_OK);
        enc.dither_bits = q;
        size_t len_hq = 0u;
        CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire_bypass, 4096u, &len_hq),
                     VIDA_OK);
        CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_hq, pcm16_out, 256u,
                                                &dfr, &bist), VIDA_OK);
        CHECK_EQ_U64(bist.ok, 1u);
        int64_t bound = ((int64_t)3 << (q - 1u)) + 1LL;
        for (size_t i = 0u; i < 512u; ++i) {
            int64_t err = (int64_t)pcm16_out[i] - (int64_t)pcm16_in[i];
            if (err < 0LL) err = -err;
            CHECK(err <= bound);
        }
        /* Deterministic replay after reset */
        uint16_t wire_rep[4096];
        size_t len_rep = 0u;
        CHECK_EQ_I64(vida_wave_reset(&enc), VIDA_OK);
        CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire_rep, 4096u, &len_rep),
                     VIDA_OK);
        CHECK_EQ_U64(len_rep, len_hq);
        CHECK(memcmp(wire_rep, wire_bypass, len_hq * sizeof(uint16_t)) == 0);
    }

    /* Verify hybrid quantization strictly shrinks payload on broadband noisy signal */
    {
        int16_t noisy16[512];
        uint32_t nrng = 0x76543210u;
        for (size_t i = 0u; i < 512u; ++i) {
            int32_t n = (int32_t)(unit_xorshift32(&nrng) & 0x3FFu) - 512;
            int32_t v = (int32_t)pcm16_in[i] / 2 + n;
            noisy16[i] = (int16_t)v;
        }
        size_t len_n0 = 0u, len_n4 = 0u;
        CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 4242ULL), VIDA_OK);
        enc.dither_bits = 0u;
        CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, noisy16, 256u, wire_bypass, 4096u, &len_n0),
                     VIDA_OK);
        CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 4242ULL), VIDA_OK);
        enc.dither_bits = 4u;
        CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, noisy16, 256u, wire_bypass, 4096u, &len_n4),
                     VIDA_OK);
        CHECK(len_n4 < len_n0);
    }

    /* 7d: Full decode error-precedence matrix & encode NOSPC sweep */
    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_NONE, 777ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_init(&dec, 2u, 16u, VIDA_FLAG_NONE, 777ULL), VIDA_OK);

    /* Encode NOSPC sweep (0..len_post-1) with tight heap buffers under ASan */
    for (size_t cap = 0u; cap < len_post; ++cap) {
        uint16_t *tight = (cap > 0u) ? (uint16_t *)malloc(cap * sizeof(uint16_t)) : wire_bypass;
        CHECK(tight != NULL);
        size_t out_l = 999u;
        CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, tight, cap, &out_l),
                     VIDA_ERR_NOSPC);
        CHECK_EQ_U64(out_l, 0u);
        CHECK_EQ_U64(enc.frame_id, 0u);
        if (cap > 0u) {
            free(tight);
        }
    }

    /* Priority 1: INVAL */
    CHECK_EQ_I64(vida_wave_decode_frame_i16(NULL, wire, len_post, pcm16_out, 256u, &dfr, &bist),
                 VIDA_ERR_INVAL);
    CHECK_EQ_U64(bist.ok, 0u);
    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 24u, VIDA_FLAG_NONE, 0ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 16u, wire_bypass, 4096u, &len_h0),
                 VIDA_ERR_INVAL);
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&enc, wire, len_post, pcm16_out, 256u, &dfr, &bist),
                 VIDA_ERR_INVAL);

    /* Priority 2: CORRUPT (short, bad magic, bad header meta_check, truncated payload) */
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire, 79u, pcm16_out, 256u, &dfr, &bist),
                 VIDA_ERR_CORRUPT);
    CHECK_EQ_U64(bist.ok, 0u);
    CHECK_EQ_U64(dec.last_bist.ok, 0u);

    memcpy(wire_bypass, wire, len_post * sizeof(uint16_t));
    wire_bypass[0] ^= 0x0001u;
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_post, pcm16_out, 256u,
                                            &dfr, &bist), VIDA_ERR_CORRUPT);

    memcpy(wire_bypass, wire, len_post * sizeof(uint16_t));
    wire_bypass[15] ^= 0x0001u;
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_post, pcm16_out, 256u,
                                            &dfr, &bist), VIDA_ERR_CORRUPT);

    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire, len_post - 1u, pcm16_out, 256u,
                                            &dfr, &bist), VIDA_ERR_CORRUPT);

    /* Priority 3: NOSPC (max_frames < hdr_frames, pcm_out untouched!) */
    pcm16_out[0] = 0x1234;
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire, len_post, pcm16_out, 255u, &dfr, &bist),
                 VIDA_ERR_NOSPC);
    CHECK_EQ_I64(pcm16_out[0], 0x1234);
    CHECK_EQ_U64(dfr, 0u);

    /* Priority 4: BIST_DMA (single bit flip in canary word -> exact lane & bit!) */
    memcpy(wire_bypass, wire, len_post * sizeof(uint16_t));
    uint32_t flane = 11u, fbit = 13u;
    wire_bypass[VIDA_WAVE_CANARY_OFFSET + 4u * flane + 2u] ^= (uint16_t)(1u << fbit);
    pcm16_out[0] = 0x2345;
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_post, pcm16_out, 256u,
                                            &dfr, &bist), VIDA_ERR_BIST_DMA);
    CHECK_EQ_U64(bist.ok, 0u);
    CHECK_EQ_U64(bist.fault_kind, VIDA_BIST_FAULT_DMA);
    CHECK_EQ_U64(bist.fault_lane, flane);
    CHECK_EQ_U64(bist.fault_bit, fbit);
    CHECK_EQ_U64(bist.fault_bit_mask, (uint16_t)(1u << fbit));
    CHECK_EQ_U64(dec.last_bist.fault_lane, flane);
    CHECK_EQ_U64(dec.last_bist.fault_bit, fbit);
    CHECK_EQ_I64(pcm16_out[0], 0x2345);

    /* Priority 6: CORRUPT payload word (canary clean, payload bit flipped -> corrupt) */
    memcpy(wire_bypass, wire, len_post * sizeof(uint16_t));
    wire_bypass[VIDA_WAVE_FRAME_HEADER_WORDS] ^= 0xFFFFu;
    vida_wave_err_t corrupt_rc = vida_wave_decode_frame_i16(
        &dec, wire_bypass, len_post, pcm16_out, 256u, &dfr, &bist);
    /* Flipping F16 payload word 0 either fails Rice/padding/range (VIDA_ERR_CORRUPT)
     * or decodes different samples; test deterministic truncation/extra-word corruption too */
    (void)corrupt_rc;
    /* Set invalid k=31 directly in BYPASS_BIJ payload word 0 for deterministic Priority 6 */
    CHECK_EQ_I64(vida_wave_init(&enc, 2u, 16u, VIDA_FLAG_BYPASS_BIJ, 777ULL), VIDA_OK);
    CHECK_EQ_I64(vida_wave_encode_frame_i16(&enc, pcm16_in, 256u, wire_bypass, 4096u, &len_bypass),
                 VIDA_OK);
    wire_bypass[VIDA_WAVE_FRAME_HEADER_WORDS] = (uint16_t)(31u << 11u);
    CHECK_EQ_I64(vida_wave_decode_frame_i16(&dec, wire_bypass, len_bypass, pcm16_out, 256u,
                                            &dfr, &bist), VIDA_ERR_CORRUPT);
    CHECK_EQ_U64(bist.ok, 0u);

    printf("  [Group 7] PASS — Unified Frame Codec i16/i32 (sine bps_post=%.3f, bps_pre=%.3f, delta=+%.3f)\n",
           bps_post, bps_pre, bps_pre - bps_post);
}

/* =========================================================================
 * Group 8 — P5 Throughput Sanity Check (Release Build Only)
 * ========================================================================= */

#ifndef VIDA_SANITIZED

static inline uint64_t unit_rdtscp(void) {
    uint32_t lo = 0u, hi = 0u, aux = 0u;
    __asm__ __volatile__("rdtscp" : "=a"(lo), "=d"(hi), "=c"(aux) :: "memory");
    (void)aux;
    return ((uint64_t)hi << 32u) | (uint64_t)lo;
}

static int cmp_u64(const void *a, const void *b) {
    uint64_t va = *(const uint64_t *)a;
    uint64_t vb = *(const uint64_t *)b;
    return (va < vb) ? -1 : ((va > vb) ? 1 : 0);
}

static void test_group8_p5_throughput(void) {
    enum { N = 4096, WARMUP = 64, REPS = 51 };
    _Alignas(64) static uint16_t in_y[N];
    _Alignas(64) static uint16_t out_sc[N];
    _Alignas(64) static uint16_t out_sw[N];
    _Alignas(64) static uint16_t out_av[N];

    for (uint32_t i = 0u; i < (uint32_t)N; ++i) {
        in_y[i] = vida_f16_fwd((uint16_t)(i * 17u + 3u), VIDA_WAVE_BASE_C);
    }

    uint64_t t_sc[REPS], t_sw[REPS], t_av[REPS];
    uint32_t syn = 0u;

    for (int i = 0; i < WARMUP; ++i) {
        vida_f16_inv_batch_scalar(in_y, out_sc, N, VIDA_WAVE_BASE_C, &syn);
    }
    for (int i = 0; i < REPS; ++i) {
        uint64_t t0 = unit_rdtscp();
        vida_f16_inv_batch_scalar(in_y, out_sc, N, VIDA_WAVE_BASE_C, &syn);
        uint64_t t1 = unit_rdtscp();
        t_sc[i] = t1 - t0;
    }

    for (int i = 0; i < WARMUP; ++i) {
        vida_f16_inv_batch_swar(in_y, out_sw, N, VIDA_WAVE_BASE_C, &syn);
    }
    for (int i = 0; i < REPS; ++i) {
        uint64_t t0 = unit_rdtscp();
        vida_f16_inv_batch_swar(in_y, out_sw, N, VIDA_WAVE_BASE_C, &syn);
        uint64_t t1 = unit_rdtscp();
        t_sw[i] = t1 - t0;
    }

    CHECK_EQ_U64(syn, 0u);
    CHECK(memcmp(out_sc, out_sw, sizeof(out_sc)) == 0);

    qsort(t_sc, REPS, sizeof(uint64_t), cmp_u64);
    qsort(t_sw, REPS, sizeof(uint64_t), cmp_u64);
    double cyc_sc = (double)t_sc[REPS / 2] / (double)N;
    double cyc_sw = (double)t_sw[REPS / 2] / (double)N;
    double sw_vs_sc = cyc_sc / cyc_sw;
    CHECK(sw_vs_sc >= 1.5);

    if (vida_avx2_compiled()) {
        for (int i = 0; i < WARMUP; ++i) {
            CHECK_EQ_I64(vida_f16_inv_batch_avx2(in_y, out_av, N, VIDA_WAVE_BASE_C,
                                                 VIDA_FLAG_SIMD_SAVED, &syn), VIDA_OK);
        }
        for (int i = 0; i < REPS; ++i) {
            uint64_t t0 = unit_rdtscp();
            vida_f16_inv_batch_avx2(in_y, out_av, N, VIDA_WAVE_BASE_C, VIDA_FLAG_SIMD_SAVED, &syn);
            uint64_t t1 = unit_rdtscp();
            t_av[i] = t1 - t0;
        }
        CHECK_EQ_U64(syn, 0u);
        CHECK(memcmp(out_sc, out_av, sizeof(out_sc)) == 0);

        qsort(t_av, REPS, sizeof(uint64_t), cmp_u64);
        double cyc_av   = (double)t_av[REPS / 2] / (double)N;
        double av_vs_sc = cyc_sc / cyc_av;
        double av_vs_sw = cyc_sw / cyc_av;
        CHECK(av_vs_sc >= 4.0);
        CHECK(av_vs_sw >= 1.5);

        printf("  [Group 8] PASS — P5 sanity (N=4096): scalar=%.2f, swar=%.2f (%.2fx), avx2=%.2f (%.2fx vs sc, %.2fx vs sw) cyc/w\n",
               cyc_sc, cyc_sw, sw_vs_sc, cyc_av, av_vs_sc, av_vs_sw);
    } else {
        printf("  [Group 8] PASS — P5 sanity (N=4096, AVX2=STUB): scalar=%.2f, swar=%.2f (%.2fx) cyc/w\n",
               cyc_sc, cyc_sw, sw_vs_sc);
    }
}

#endif /* !VIDA_SANITIZED */

int main(void) {
    printf("VIDA-Wave v%u.%u.%u Kernel Unit Suite (%s, %s)\n",
           VIDA_WAVE_VERSION_MAJOR, VIDA_WAVE_VERSION_MINOR, VIDA_WAVE_VERSION_PATCH,
           vida_avx2_compiled() ? "AVX2=ON" : "AVX2=OFF",
#ifdef VIDA_SANITIZED
           "ASan+UBSan"
#else
           "Release -O2"
#endif
    );

    test_group1_abi();
    test_group2_lifecycle_dma();
    test_group3_module1_lifting_lpc();
    test_group4_module2_zigzag_rice();
    test_group5_module3_dither();
    test_group6_module4_bijection_bist();
    test_group7_frame_codec();
#ifndef VIDA_SANITIZED
    test_group8_p5_throughput();
#endif

    printf("Summary: %llu checks executed, %llu failures.\n",
           (unsigned long long)g_checks, (unsigned long long)g_fails);
    return (g_fails == 0u) ? 0 : 1;
}
