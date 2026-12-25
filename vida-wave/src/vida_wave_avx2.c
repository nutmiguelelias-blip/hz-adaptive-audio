/*
 * VIDA-Wave v1.0.0 — Isolated AVX2 Compute-Kernel (Module 4)
 *
 * Strictly isolated translation unit for optional 256-bit AVX2 acceleration
 * of the 0-ancilla post-entropy bijection F_{2c+1,c} (16 x uint16_t lanes
 * per __m256i vector, 4x unrolled = 64 lanes in flight).
 *
 * Security & Kernel Isolation Contract:
 *   - Compiled with -DVIDA_ENABLE_AVX2 -mavx2 ONLY when enabled; otherwise
 *     compiles as a pure GPR stub under -mgeneral-regs-only returning
 *     VIDA_ERR_UNSUPPORTED with zero SIMD instructions.
 *   - Public entry wrappers (vida_f16_{fwd,inv}_batch_avx2) verify
 *     VIDA_FLAG_SIMD_SAVED before invoking noinline SIMD kernels, ensuring
 *     0 XMM/YMM/VEX instructions execute on the unguarded/unsafe path.
 *   - 100% self-contained scalar tails: strictly 0 undefined symbols (nm -u).
 *   - Static stack <= 512 bytes per function; explicit _mm256_zeroupper().
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "vida_wave.h"

#ifdef VIDA_ENABLE_AVX2

#include <immintrin.h>

#if defined(__GNUC__) || defined(__clang__)
#define VIDA_AVX2_NOINLINE __attribute__((noinline))
#else
#define VIDA_AVX2_NOINLINE
#endif

/* Self-contained scalar tail helpers (guarantees nm -u == 0 on vida_wave_avx2.o) */
static inline uint16_t vida_avx2_scalar_fwd(uint16_t h, uint16_t c) {
    uint32_t a  = ((((uint32_t)c) << 1u) | 1u) & 0xFFFFu;
    uint32_t hu = (uint32_t)h;
    uint32_t cu = (uint32_t)c;
    return (uint16_t)(((a * hu + cu) & 0xFFFFu) ^ (hu >> 1u));
}

static inline uint16_t vida_avx2_scalar_inv(uint16_t y, uint16_t c, uint32_t *syn_acc) {
    uint32_t a  = ((((uint32_t)c) << 1u) | 1u) & 0xFFFFu;
    uint32_t cu = (uint32_t)c;
    uint32_t yu = (uint32_t)y;
    uint32_t x  = 0u;
    for (uint32_t m = 2u; m != 0x10000u; m <<= 1u) {
        x |= (((a * x + cu) ^ yu) << 1u) & m;
    }
    uint32_t diff = (((a * x + cu) & 0xFFFFu) ^ (x >> 1u)) ^ yu;
    *syn_acc |= diff;
    uint32_t mask = (0u - ((diff >> 15u) & 1u)) & 0xFFFFu;
    return (uint16_t)(x ^ mask);
}

static VIDA_AVX2_NOINLINE void vida_avx2_fwd_kernel(const uint16_t *in,
                                                    uint16_t *out,
                                                    size_t n,
                                                    uint16_t c) {
    size_t i = 0u;

    if (n >= 16u) {
        uint16_t a16 = (uint16_t)(((((uint32_t)c) << 1u) | 1u) & 0xFFFFu);
        __m256i va   = _mm256_set1_epi16((short)a16);
        __m256i vc   = _mm256_set1_epi16((short)c);

        for (; i + 64u <= n; i += 64u) {
            __m256i h0 = _mm256_loadu_si256((const __m256i *)(const void *)(in + i));
            __m256i h1 = _mm256_loadu_si256((const __m256i *)(const void *)(in + i + 16u));
            __m256i h2 = _mm256_loadu_si256((const __m256i *)(const void *)(in + i + 32u));
            __m256i h3 = _mm256_loadu_si256((const __m256i *)(const void *)(in + i + 48u));

            __m256i r0 = _mm256_xor_si256(
                _mm256_add_epi16(_mm256_mullo_epi16(h0, va), vc), _mm256_srli_epi16(h0, 1));
            __m256i r1 = _mm256_xor_si256(
                _mm256_add_epi16(_mm256_mullo_epi16(h1, va), vc), _mm256_srli_epi16(h1, 1));
            __m256i r2 = _mm256_xor_si256(
                _mm256_add_epi16(_mm256_mullo_epi16(h2, va), vc), _mm256_srli_epi16(h2, 1));
            __m256i r3 = _mm256_xor_si256(
                _mm256_add_epi16(_mm256_mullo_epi16(h3, va), vc), _mm256_srli_epi16(h3, 1));

            _mm256_storeu_si256((__m256i *)(void *)(out + i), r0);
            _mm256_storeu_si256((__m256i *)(void *)(out + i + 16u), r1);
            _mm256_storeu_si256((__m256i *)(void *)(out + i + 32u), r2);
            _mm256_storeu_si256((__m256i *)(void *)(out + i + 48u), r3);
        }

        for (; i + 16u <= n; i += 16u) {
            __m256i h0 = _mm256_loadu_si256((const __m256i *)(const void *)(in + i));
            __m256i r0 = _mm256_xor_si256(
                _mm256_add_epi16(_mm256_mullo_epi16(h0, va), vc), _mm256_srli_epi16(h0, 1));
            _mm256_storeu_si256((__m256i *)(void *)(out + i), r0);
        }

        _mm256_zeroupper();
    }

    for (; i < n; ++i) {
        out[i] = vida_avx2_scalar_fwd(in[i], c);
    }
}

static VIDA_AVX2_NOINLINE void vida_avx2_inv_kernel(const uint16_t *in,
                                                    uint16_t *out,
                                                    size_t n,
                                                    uint16_t c,
                                                    uint32_t *alu_syndrome_acc) {
    size_t   i   = 0u;
    uint32_t syn = 0u;

    if (n >= 16u) {
        uint16_t a16 = (uint16_t)(((((uint32_t)c) << 1u) | 1u) & 0xFFFFu);
        __m256i va   = _mm256_set1_epi16((short)a16);
        __m256i vc   = _mm256_set1_epi16((short)c);
        __m256i vsyn = _mm256_setzero_si256();

        /* 4x unrolled (64 lanes in flight): hides 5-cycle Haswell vpmullw latency in 16 YMMs */
        for (; i + 64u <= n; i += 64u) {
            __m256i y0   = _mm256_loadu_si256((const __m256i *)(const void *)(in + i));
            __m256i y1   = _mm256_loadu_si256((const __m256i *)(const void *)(in + i + 16u));
            __m256i y2   = _mm256_loadu_si256((const __m256i *)(const void *)(in + i + 32u));
            __m256i y3   = _mm256_loadu_si256((const __m256i *)(const void *)(in + i + 48u));
            __m256i x0   = _mm256_setzero_si256();
            __m256i x1   = _mm256_setzero_si256();
            __m256i x2   = _mm256_setzero_si256();
            __m256i x3   = _mm256_setzero_si256();
            __m256i vbit = _mm256_set1_epi16(2);

            for (uint32_t j = 0u; j < 15u; ++j) {
                __m256i t0 = _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x0, va), vc), y0);
                __m256i t1 = _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x1, va), vc), y1);
                __m256i t2 = _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x2, va), vc), y2);
                __m256i t3 = _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x3, va), vc), y3);

                x0 = _mm256_or_si256(x0, _mm256_and_si256(_mm256_slli_epi16(t0, 1), vbit));
                x1 = _mm256_or_si256(x1, _mm256_and_si256(_mm256_slli_epi16(t1, 1), vbit));
                x2 = _mm256_or_si256(x2, _mm256_and_si256(_mm256_slli_epi16(t2, 1), vbit));
                x3 = _mm256_or_si256(x3, _mm256_and_si256(_mm256_slli_epi16(t3, 1), vbit));
                vbit = _mm256_add_epi16(vbit, vbit);
            }

            __m256i d0 = _mm256_xor_si256(
                _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x0, va), vc),
                                 _mm256_srli_epi16(x0, 1)), y0);
            __m256i d1 = _mm256_xor_si256(
                _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x1, va), vc),
                                 _mm256_srli_epi16(x1, 1)), y1);
            __m256i d2 = _mm256_xor_si256(
                _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x2, va), vc),
                                 _mm256_srli_epi16(x2, 1)), y2);
            __m256i d3 = _mm256_xor_si256(
                _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x3, va), vc),
                                 _mm256_srli_epi16(x3, 1)), y3);

            vsyn = _mm256_or_si256(vsyn, _mm256_or_si256(_mm256_or_si256(d0, d1),
                                                         _mm256_or_si256(d2, d3)));

            _mm256_storeu_si256((__m256i *)(void *)(out + i),
                                _mm256_xor_si256(x0, _mm256_srai_epi16(d0, 15)));
            _mm256_storeu_si256((__m256i *)(void *)(out + i + 16u),
                                _mm256_xor_si256(x1, _mm256_srai_epi16(d1, 15)));
            _mm256_storeu_si256((__m256i *)(void *)(out + i + 32u),
                                _mm256_xor_si256(x2, _mm256_srai_epi16(d2, 15)));
            _mm256_storeu_si256((__m256i *)(void *)(out + i + 48u),
                                _mm256_xor_si256(x3, _mm256_srai_epi16(d3, 15)));
        }

        /* 2x unrolled tail (32 lanes) */
        for (; i + 32u <= n; i += 32u) {
            __m256i y0   = _mm256_loadu_si256((const __m256i *)(const void *)(in + i));
            __m256i y1   = _mm256_loadu_si256((const __m256i *)(const void *)(in + i + 16u));
            __m256i x0   = _mm256_setzero_si256();
            __m256i x1   = _mm256_setzero_si256();
            __m256i vbit = _mm256_set1_epi16(2);

            for (uint32_t j = 0u; j < 15u; ++j) {
                __m256i t0 = _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x0, va), vc), y0);
                __m256i t1 = _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x1, va), vc), y1);

                x0 = _mm256_or_si256(x0, _mm256_and_si256(_mm256_slli_epi16(t0, 1), vbit));
                x1 = _mm256_or_si256(x1, _mm256_and_si256(_mm256_slli_epi16(t1, 1), vbit));
                vbit = _mm256_add_epi16(vbit, vbit);
            }

            __m256i d0 = _mm256_xor_si256(
                _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x0, va), vc),
                                 _mm256_srli_epi16(x0, 1)), y0);
            __m256i d1 = _mm256_xor_si256(
                _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x1, va), vc),
                                 _mm256_srli_epi16(x1, 1)), y1);

            vsyn = _mm256_or_si256(vsyn, _mm256_or_si256(d0, d1));

            _mm256_storeu_si256((__m256i *)(void *)(out + i),
                                _mm256_xor_si256(x0, _mm256_srai_epi16(d0, 15)));
            _mm256_storeu_si256((__m256i *)(void *)(out + i + 16u),
                                _mm256_xor_si256(x1, _mm256_srai_epi16(d1, 15)));
        }

        /* 1x tail (16 lanes) */
        for (; i + 16u <= n; i += 16u) {
            __m256i y0   = _mm256_loadu_si256((const __m256i *)(const void *)(in + i));
            __m256i x0   = _mm256_setzero_si256();
            __m256i vbit = _mm256_set1_epi16(2);

            for (uint32_t j = 0u; j < 15u; ++j) {
                __m256i t0 = _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x0, va), vc), y0);
                x0 = _mm256_or_si256(x0, _mm256_and_si256(_mm256_slli_epi16(t0, 1), vbit));
                vbit = _mm256_add_epi16(vbit, vbit);
            }

            __m256i d0 = _mm256_xor_si256(
                _mm256_xor_si256(_mm256_add_epi16(_mm256_mullo_epi16(x0, va), vc),
                                 _mm256_srli_epi16(x0, 1)), y0);

            vsyn = _mm256_or_si256(vsyn, d0);

            _mm256_storeu_si256((__m256i *)(void *)(out + i),
                                _mm256_xor_si256(x0, _mm256_srai_epi16(d0, 15)));
        }

        /* Single post-loop horizontal OR-reduction of 16 x uint16_t syndrome lanes */
        __m128i s128 = _mm_or_si128(_mm256_castsi256_si128(vsyn),
                                    _mm256_extracti128_si256(vsyn, 1));
        s128 = _mm_or_si128(s128, _mm_srli_si128(s128, 8));
        s128 = _mm_or_si128(s128, _mm_srli_si128(s128, 4));
        s128 = _mm_or_si128(s128, _mm_srli_si128(s128, 2));
        syn  = ((uint32_t)_mm_cvtsi128_si32(s128)) & 0x7FFFu;

        _mm256_zeroupper();
    }

    for (; i < n; ++i) {
        out[i] = vida_avx2_scalar_inv(in[i], c, &syn);
    }

    if (alu_syndrome_acc != NULL) {
        *alu_syndrome_acc |= (syn & 0x7FFFu);
    }
}

bool vida_avx2_compiled(void) {
    return true;
}

vida_wave_err_t vida_f16_fwd_batch_avx2(const uint16_t *in,
                                        uint16_t *out,
                                        size_t n,
                                        uint16_t c,
                                        uint32_t flags) {
    if ((flags & VIDA_FLAG_SIMD_SAVED) == 0u) {
        return VIDA_ERR_SIMD_UNSAFE;
    }
    if (in == NULL || out == NULL) {
        return VIDA_ERR_INVAL;
    }
    if (n == 0u) {
        return VIDA_OK;
    }
    vida_avx2_fwd_kernel(in, out, n, c);
    return VIDA_OK;
}

vida_wave_err_t vida_f16_inv_batch_avx2(const uint16_t *in,
                                        uint16_t *out,
                                        size_t n,
                                        uint16_t c,
                                        uint32_t flags,
                                        uint32_t *alu_syndrome_acc) {
    if ((flags & VIDA_FLAG_SIMD_SAVED) == 0u) {
        return VIDA_ERR_SIMD_UNSAFE;
    }
    if (in == NULL || out == NULL) {
        return VIDA_ERR_INVAL;
    }
    if (n == 0u) {
        return VIDA_OK;
    }
    vida_avx2_inv_kernel(in, out, n, c, alu_syndrome_acc);
    return VIDA_OK;
}

#else /* !VIDA_ENABLE_AVX2 */

bool vida_avx2_compiled(void) {
    return false;
}

vida_wave_err_t vida_f16_fwd_batch_avx2(const uint16_t *in,
                                        uint16_t *out,
                                        size_t n,
                                        uint16_t c,
                                        uint32_t flags) {
    (void)in;
    (void)out;
    (void)n;
    (void)c;
    (void)flags;
    return VIDA_ERR_UNSUPPORTED;
}

vida_wave_err_t vida_f16_inv_batch_avx2(const uint16_t *in,
                                        uint16_t *out,
                                        size_t n,
                                        uint16_t c,
                                        uint32_t flags,
                                        uint32_t *alu_syndrome_acc) {
    (void)in;
    (void)out;
    (void)n;
    (void)c;
    (void)flags;
    (void)alu_syndrome_acc;
    return VIDA_ERR_UNSUPPORTED;
}

#endif /* VIDA_ENABLE_AVX2 */
