/*
 * VIDA-Wave v1.0.0 — Freestanding C11 Kernel Public API
 *
 * Deterministic lossless / hybrid reconstructible waveform engine and
 * dual-layer inline algebraic BIST (F_{2c+1,c}) for digital PCM audio
 * and scientific ADC sensor telemetry (1..16 channels; 16/24/32-bit signed).
 *
 * Freestanding contract:
 *   - Strictly ISO C11 freestanding headers ONLY:
 *     <stdint.h>, <stddef.h>, <stdbool.h>, <limits.h>.
 *   - Zero libc, zero dynamic memory allocation, zero floating point in base path.
 *   - Static stack <= 512 bytes per kernel function; caller-allocated 64-byte
 *     aligned context (struct vida_wave_ctx).
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef VIDA_WAVE_H
#define VIDA_WAVE_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <limits.h>

#ifdef __cplusplus
extern "C" {
#endif

/* =========================================================================
 * Version & Architectural Constants
 * ========================================================================= */

#define VIDA_WAVE_VERSION_MAJOR      1u
#define VIDA_WAVE_VERSION_MINOR      0u
#define VIDA_WAVE_VERSION_PATCH      0u

#define VIDA_WAVE_MAX_CHANNELS       16u
#define VIDA_WAVE_MAX_LPC_ORDER      4u
#define VIDA_WAVE_SUBBLOCK_SIZE      64u
#define VIDA_WAVE_FRAME_SAMPLES      256u   /* max samples per channel per frame in DMA ring */
#define VIDA_WAVE_CANARY_LANES       16u
#define VIDA_WAVE_BASE_C             36u    /* F_{73,36} at frame_id = 0 */

/* Wire-format & BIST constants (uint16_t words, endianness-independent) */
#define VIDA_WAVE_FRAME_MAGIC        0x5657u /* 'V'<<8 | 'W' */
#define VIDA_WAVE_META_WORDS         16u     /* words 0..15  (32 bytes) */
#define VIDA_WAVE_CANARY_OFFSET      16u     /* words 16..79 (128 bytes, 32-byte aligned) */
#define VIDA_WAVE_CANARY_WORDS       64u     /* 16 lanes x 4 words */
#define VIDA_WAVE_FRAME_HEADER_WORDS 80u     /* payload starts at word 80 (byte 160, 32-byte aligned) */
#define VIDA_WAVE_MAX_DITHER_BITS    15u

/* BIST fault_kind values & sentinel */
#define VIDA_BIST_FAULT_NONE         0u
#define VIDA_BIST_FAULT_DMA          1u
#define VIDA_BIST_FAULT_ALU          2u
#define VIDA_BIST_FAULT_BOTH         3u
#define VIDA_BIST_NONE_U8            0xFFu

/* Bitflags for vida_wave_flags */
#define VIDA_FLAG_NONE               0x00000000u
#define VIDA_FLAG_SIMD_SAVED         0x00000001u  /* Caller guarantees FPU/XMM/YMM context saved */
#define VIDA_FLAG_HYBRID_DITHER      0x00000002u  /* Optional TPDF dither / hybrid mode */
#define VIDA_FLAG_BYPASS_BIJ         0x00000004u  /* Diagnostic only (not default lossless path) */
#define VIDA_FLAG_PRE_RICE_BIJ       0x00000008u  /* Negative Control B diagnostic mode ONLY */
#define VIDA_FLAG_WIRE_MASK          (VIDA_FLAG_HYBRID_DITHER | VIDA_FLAG_BYPASS_BIJ | VIDA_FLAG_PRE_RICE_BIJ)
#define VIDA_FLAG_ALL_MASK           (VIDA_FLAG_SIMD_SAVED | VIDA_FLAG_WIRE_MASK)

/* Predictor Preset IDs (3-bit, 0..7) */
#define VIDA_PRED_AUTO               0xFFu
#define VIDA_PRED_P0_ZERO            0u   /* {0, 0, 0, 0} */
#define VIDA_PRED_P1_DIFF1           1u   /* {32768, 0, 0, 0} */
#define VIDA_PRED_P2_DIFF2           2u   /* {65536, -32768, 0, 0} */
#define VIDA_PRED_P3_DIFF4           3u   /* {131072, -196608, 131072, -32768} */
#define VIDA_PRED_P4_LEAKY1          4u   /* {31744, 0, 0, 0}  (l1-contractive) */
#define VIDA_PRED_P5_L1_AR4          5u   /* {16384, 8192, 4096, 2048} (l1-contractive) */
#define VIDA_PRED_P6_RES95           6u   /* {61727, -29573, 0, 0} (damped AR2 r=0.95) */
#define VIDA_PRED_P7_RES998          7u   /* {64845, -32637, 0, 0} (damped AR2 r=0.998) */

/* =========================================================================
 * Status Codes & Core Structures
 * ========================================================================= */

typedef enum vida_wave_err {
    VIDA_OK              =  0,
    VIDA_ERR_INVAL       = -1,
    VIDA_ERR_NOSPC       = -2,
    VIDA_ERR_CORRUPT     = -3,
    VIDA_ERR_BIST_ALU    = -4,
    VIDA_ERR_BIST_DMA    = -5,
    VIDA_ERR_SIMD_UNSAFE = -6,
    VIDA_ERR_UNSUPPORTED = -7
} vida_wave_err_t;

typedef struct vida_wave_bist_report {
    uint32_t alu_syndrome;       /* OR-accumulated 15-bit (fx ^ y) & 0x7FFF */
    uint16_t dma_canary_mask;    /* 16-bit mask of faulted canary lanes (0 = healthy) */
    uint16_t fault_bit_mask;     /* Bitmask of localized faulted bit(s) in first faulted lane */
    uint8_t  fault_lane;         /* First faulted lane 0..15, or 0xFF if none */
    uint8_t  fault_bit;          /* Lowest localized bit 0..15, or 0xFF if none */
    uint8_t  fault_kind;         /* 0=NONE, 1=DMA_CANARY, 2=ALU_SYNDROME, 3=BOTH */
    uint8_t  ok;                 /* 1 if healthy, 0 if fault detected */
} vida_wave_bist_report_t;

typedef struct vida_wave_dma_ring {
    uint16_t *words;             /* Caller-provided DMA circular buffer */
    size_t    capacity;          /* Total capacity in uint16_t words */
    size_t    head;              /* Write index */
    size_t    tail;              /* Read index */
    size_t    count;             /* Current occupied words */
} vida_wave_dma_ring_t;

typedef struct vida_wave_dither_state {
    uint64_t ks_state;           /* Klimov-Shamir single-cycle T-function state */
    uint32_t whiten_c;           /* Bijective F32 whitening parameter */
} vida_wave_dither_state_t;

struct vida_wave_ctx {
    _Alignas(64) uint32_t frame_id;      /* Strictly 64-byte aligned context */
    uint32_t flags;                      /* VIDA_FLAG_* */
    uint8_t  channels;                   /* 1 <= channels <= 16 */
    uint8_t  bits_per_sample;            /* 16, 24, or 32 */
    uint8_t  predictor_mode;             /* VIDA_PRED_AUTO or 0..7 */
    uint8_t  dither_bits;                /* Hybrid quantization bits (0 = lossless) */
    vida_wave_dither_state_t dither;     /* Collapse-free 2-adic synthesizer state */
    vida_wave_bist_report_t  last_bist;  /* Latest inline BIST report */
    vida_wave_dma_ring_t     dma_ring;   /* Caller-bound DMA circular buffer descriptor */
    /* Caller-preallocated working scratch inside ctx so kernel stack stays <= 512 B */
    int64_t  work_ch[VIDA_WAVE_MAX_CHANNELS][VIDA_WAVE_FRAME_SAMPLES];
    int64_t  work_res[VIDA_WAVE_FRAME_SAMPLES];
    uint64_t work_zz[VIDA_WAVE_FRAME_SAMPLES];
    int64_t  lpc_hist[VIDA_WAVE_MAX_CHANNELS][VIDA_WAVE_MAX_LPC_ORDER];
    uint16_t canary_seed[VIDA_WAVE_CANARY_LANES];
};

/* =========================================================================
 * Compile-Time Platform & ABI Guarantees (ISO C11)
 * ========================================================================= */

_Static_assert(CHAR_BIT == 8,
               "VIDA-Wave requires 8-bit bytes");
_Static_assert(((-1) >> 1) == -1 && ((-3) >> 1) == -2,
               "VIDA-Wave requires two's-complement arithmetic right shift (int)");
_Static_assert((((int64_t)-1) >> 1) == (int64_t)-1 &&
               (((int64_t)-3) >> 1) == (int64_t)-2,
               "VIDA-Wave requires two's-complement arithmetic right shift (int64_t)");
_Static_assert(_Alignof(struct vida_wave_ctx) == 64u,
               "struct vida_wave_ctx must be 64-byte aligned");
_Static_assert((sizeof(struct vida_wave_ctx) % 64u) == 0u,
               "sizeof(struct vida_wave_ctx) must be a multiple of 64 bytes");
_Static_assert(sizeof(struct vida_wave_ctx) <= 65536u,
               "sizeof(struct vida_wave_ctx) must not exceed 65536 bytes");
_Static_assert(sizeof(vida_wave_bist_report_t) == 12u,
               "vida_wave_bist_report_t must be 12 bytes");
_Static_assert(sizeof(vida_wave_dither_state_t) == 16u,
               "vida_wave_dither_state_t must be 16 bytes");

/* =========================================================================
 * Freestanding Volatile-Guarded Memory Helpers (Zero libc Synthesis)
 * ========================================================================= */

static inline void vida_memzero(void *dst, size_t nbytes) {
    if (dst == NULL || nbytes == 0u) {
        return;
    }
    volatile uint8_t *p = (volatile uint8_t *)dst;
    for (size_t i = 0u; i < nbytes; ++i) {
        p[i] = 0u;
    }
}

static inline void vida_memcpy(void *dst, const void *src, size_t nbytes) {
    if (dst == NULL || src == NULL || nbytes == 0u || dst == src) {
        return;
    }
    volatile uint8_t *d = (volatile uint8_t *)dst;
    const volatile uint8_t *s = (const volatile uint8_t *)src;
    for (size_t i = 0u; i < nbytes; ++i) {
        d[i] = s[i];
    }
}

/* =========================================================================
 * 1. Context & DMA Circular Buffer Lifecycle
 * ========================================================================= */

vida_wave_err_t vida_wave_init(struct vida_wave_ctx *ctx,
                               uint8_t channels,
                               uint8_t bits_per_sample,
                               uint32_t flags,
                               uint64_t dither_seed);

vida_wave_err_t vida_wave_reset(struct vida_wave_ctx *ctx);

vida_wave_err_t vida_wave_dma_bind(struct vida_wave_ctx *ctx,
                                   uint16_t *ring_buf,
                                   size_t capacity_words);

/* Atomic write: returns VIDA_ERR_NOSPC without mutating ring on overflow. */
vida_wave_err_t vida_wave_dma_write(struct vida_wave_ctx *ctx,
                                    const uint16_t *src,
                                    size_t words);

/* Atomic read: returns VIDA_ERR_NOSPC without mutating ring/dst on underflow. */
vida_wave_err_t vida_wave_dma_read(struct vida_wave_ctx *ctx,
                                   uint16_t *dst,
                                   size_t words);

/* =========================================================================
 * 2. Module 1 — Multichannel Reversible Lifting & Limit-Cycle-Free Q15 LPC
 * ========================================================================= */

vida_wave_err_t vida_lifting_fwd_i32(const int32_t *interleaved_in,
                                     int64_t *planar_out,
                                     uint8_t channels,
                                     size_t frames,
                                     uint8_t bits_per_sample);

vida_wave_err_t vida_lifting_inv_i32(const int64_t *planar_in,
                                     int32_t *interleaved_out,
                                     uint8_t channels,
                                     size_t frames,
                                     uint8_t bits_per_sample);

int64_t vida_q15_trunc_zero(int64_t acc);

void vida_lpc_get_preset(uint8_t preset_id, int32_t coef_q15[4], uint8_t *order_out);

vida_wave_err_t vida_lpc_encode_channel(const int64_t *in,
                                        int64_t *res_out,
                                        size_t n,
                                        uint8_t preset_id,
                                        int64_t hist[4]);

vida_wave_err_t vida_lpc_decode_channel(const int64_t *res_in,
                                        int64_t *out,
                                        size_t n,
                                        uint8_t preset_id,
                                        int64_t hist[4]);

/* =========================================================================
 * 3. Module 2 — UB-Free ZigZag & Portable clz64 Adaptive Rice
 * ========================================================================= */

uint32_t vida_zigzag32_enc(int32_t e);
int32_t  vida_zigzag32_dec(uint32_t u);
uint64_t vida_zigzag64_enc(int64_t e);
int64_t  vida_zigzag64_dec(uint64_t u);

uint32_t vida_clz64(uint64_t x);

uint8_t vida_rice_estimate_k(const uint64_t *u, size_t n, uint8_t bits_per_sample);

vida_wave_err_t vida_rice_encode_block(const int64_t *res,
                                       size_t n,
                                       uint8_t bits_per_sample,
                                       uint16_t *out_words,
                                       size_t cap_words,
                                       size_t *written_words);

vida_wave_err_t vida_rice_decode_block(const uint16_t *in_words,
                                       size_t in_word_count,
                                       size_t n,
                                       uint8_t bits_per_sample,
                                       int64_t *res_out,
                                       size_t *consumed_words);

/* =========================================================================
 * 4. Module 3 — Collapse-Free 2-Adic Synthesizer & TPDF Dither
 * ========================================================================= */

void     vida_dither_init(vida_wave_dither_state_t *st, uint64_t seed);
uint32_t vida_dither_next_u32(vida_wave_dither_state_t *st);
int32_t  vida_dither_tpdf(vida_wave_dither_state_t *st, uint8_t amplitude_bits);

/* =========================================================================
 * 5. Module 4 — Post-Entropy Bijection F_{2c+1,c}, SWAR/AVX2 & Double BIST
 * ========================================================================= */

uint16_t vida_f16_fwd(uint16_t h, uint16_t c);
uint16_t vida_f16_inv(uint16_t y, uint16_t c, uint16_t *alu_syndrome_acc);
uint32_t vida_f32_fwd(uint32_t h, uint32_t c);
uint32_t vida_f32_inv(uint32_t y, uint32_t c, uint32_t *alu_syndrome_acc);

void vida_f16_fwd_batch_scalar(const uint16_t *in, uint16_t *out, size_t n, uint16_t c);
void vida_f16_inv_batch_scalar(const uint16_t *in, uint16_t *out, size_t n, uint16_t c,
                               uint32_t *alu_syndrome_acc);

void vida_f16_fwd_batch_swar(const uint16_t *in, uint16_t *out, size_t n, uint16_t c);
void vida_f16_inv_batch_swar(const uint16_t *in, uint16_t *out, size_t n, uint16_t c,
                             uint32_t *alu_syndrome_acc);

bool vida_avx2_compiled(void);

vida_wave_err_t vida_f16_fwd_batch_avx2(const uint16_t *in, uint16_t *out,
                                        size_t n, uint16_t c, uint32_t flags);

vida_wave_err_t vida_f16_inv_batch_avx2(const uint16_t *in, uint16_t *out,
                                        size_t n, uint16_t c, uint32_t flags,
                                        uint32_t *alu_syndrome_acc);

void vida_bist_canary_emit(const uint16_t seeds[16], uint16_t c, uint16_t out_canary[64]);

vida_wave_err_t vida_bist_canary_verify(const uint16_t canary[64],
                                        const uint16_t expected_seeds[16],
                                        uint16_t c,
                                        vida_wave_bist_report_t *report);

vida_wave_err_t vida_bist_canary_verify_blind(const uint16_t canary[64],
                                              uint16_t c,
                                              vida_wave_bist_report_t *report);

/* =========================================================================
 * 6. Unified End-to-End Frame Codec (int32_t & int16_t)
 * ========================================================================= */

vida_wave_err_t vida_wave_encode_frame_i32(struct vida_wave_ctx *ctx,
                                           const int32_t *pcm_interleaved,
                                           size_t frames,
                                           uint16_t *out_words,
                                           size_t out_cap_words,
                                           size_t *out_len_words);

vida_wave_err_t vida_wave_decode_frame_i32(struct vida_wave_ctx *ctx,
                                           const uint16_t *in_words,
                                           size_t in_len_words,
                                           int32_t *pcm_interleaved,
                                           size_t max_frames,
                                           size_t *out_frames,
                                           vida_wave_bist_report_t *bist_out);

vida_wave_err_t vida_wave_encode_frame_i16(struct vida_wave_ctx *ctx,
                                           const int16_t *pcm_interleaved,
                                           size_t frames,
                                           uint16_t *out_words,
                                           size_t out_cap_words,
                                           size_t *out_len_words);

vida_wave_err_t vida_wave_decode_frame_i16(struct vida_wave_ctx *ctx,
                                           const uint16_t *in_words,
                                           size_t in_len_words,
                                           int16_t *pcm_interleaved,
                                           size_t max_frames,
                                           size_t *out_frames,
                                           vida_wave_bist_report_t *bist_out);

#ifdef __cplusplus
}
#endif

#endif /* VIDA_WAVE_H */
