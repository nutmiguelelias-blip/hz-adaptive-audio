#include "e2e_common.h"

/* =========================================================================
 * F05 — Context & DMA Ring Boundary / Negative Cases (6 Tests)
 * ========================================================================= */
static int t2_f05_01_init_reset_invalid(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);

    E2E_CHECK_EQ_ERR(vida_wave_init(NULL, 2u, 16u, VIDA_FLAG_NONE, 0u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_reset(NULL), VIDA_ERR_INVAL);

    const uint8_t bad_ch[3] = { 0u, 17u, 255u };
    for (size_t i = 0u; i < 3u; ++i) {
        vida_wave_err_t e = vida_wave_init(ctx, bad_ch[i], 16u, VIDA_FLAG_NONE, 0u);
        if (e != VIDA_ERR_INVAL) {
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("expected VIDA_ERR_INVAL for channels=%u, got %d", (unsigned)bad_ch[i], (int)e);
        }
    }

    const uint8_t bad_bps[6] = { 0u, 8u, 12u, 20u, 48u, 64u };
    for (size_t i = 0u; i < 6u; ++i) {
        vida_wave_err_t e = vida_wave_init(ctx, 2u, bad_bps[i], VIDA_FLAG_NONE, 0u);
        if (e != VIDA_ERR_INVAL) {
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("expected VIDA_ERR_INVAL for bps=%u, got %d", (unsigned)bad_bps[i], (int)e);
        }
    }

    e2e_ctx_free(ctx);
    return 0;
}

static int t2_f05_02_dma_bind_invalid(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    uint16_t ring[16];

    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    vida_wave_err_t e1 = vida_wave_dma_bind(NULL, ring, 16u);
    vida_wave_err_t e2 = vida_wave_dma_bind(ctx, NULL, 16u);
    vida_wave_err_t e3 = vida_wave_dma_bind(ctx, ring, 0u);
    e2e_ctx_free(ctx);

    E2E_CHECK_EQ_ERR(e1, VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(e2, VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(e3, VIDA_ERR_INVAL);
    return 0;
}

static int t2_f05_03_dma_rw_unbound_null(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    uint16_t ring[16], word = 0x1234u;

    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    vida_wave_err_t eu1 = vida_wave_dma_write(ctx, &word, 1u);
    vida_wave_err_t eu2 = vida_wave_dma_read(ctx, &word, 1u);
    vida_wave_err_t eb = vida_wave_dma_bind(ctx, ring, 16u);
    vida_wave_err_t en1 = vida_wave_dma_write(NULL, &word, 1u);
    vida_wave_err_t en2 = vida_wave_dma_write(ctx, NULL, 1u);
    vida_wave_err_t en3 = vida_wave_dma_read(NULL, &word, 1u);
    vida_wave_err_t en4 = vida_wave_dma_read(ctx, NULL, 1u);
    e2e_ctx_free(ctx);

    E2E_CHECK_EQ_ERR(eu1, VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(eu2, VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(eb, VIDA_OK);
    E2E_CHECK_EQ_ERR(en1, VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(en2, VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(en3, VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(en4, VIDA_ERR_INVAL);
    return 0;
}

static int t2_f05_04_dma_exact_cap_overflow(void) {
    const size_t caps[2] = { 1u, 16u };
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);

    for (size_t ci = 0u; ci < 2u; ++ci) {
        size_t cap = caps[ci];
        uint16_t *ring = e2e_u16_alloc_tight(cap);
        uint16_t src[16], dst[16], extra = 0xDEADu;
        E2E_CHECK(ring != NULL);
        for (size_t i = 0u; i < cap; ++i) {
            src[i] = (uint16_t)(0x4000u + i);
        }
        if (vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 1u) != VIDA_OK ||
            vida_wave_dma_bind(ctx, ring, cap) != VIDA_OK ||
            vida_wave_dma_write(ctx, src, cap) != VIDA_OK) {
            free(ring);
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("setup failed for cap=%zu", cap);
        }
        size_t h_before = ctx->dma_ring.head;
        size_t t_before = ctx->dma_ring.tail;
        size_t c_before = ctx->dma_ring.count;
        vida_wave_err_t ov = vida_wave_dma_write(ctx, &extra, 1u);
        bool atomic = (ov == VIDA_ERR_NOSPC &&
                       ctx->dma_ring.head == h_before &&
                       ctx->dma_ring.tail == t_before &&
                       ctx->dma_ring.count == c_before);
        vida_wave_err_t rd = vida_wave_dma_read(ctx, dst, cap);
        bool eq = (rd == VIDA_OK && memcmp(src, dst, cap * sizeof(uint16_t)) == 0);
        free(ring);
        if (!atomic || !eq) {
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("overflow atomicity failed for cap=%zu (ov=%d)", cap, (int)ov);
        }
    }

    e2e_ctx_free(ctx);
    return 0;
}

static int t2_f05_05_dma_underflow_and_zero(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    uint16_t ring[16], buf[4] = { 1u, 2u, 3u, 4u }, out[4] = { 0 };

    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_dma_bind(ctx, ring, 16u), VIDA_OK);

    vida_wave_err_t u1 = vida_wave_dma_read(ctx, out, 1u);
    size_t c1 = ctx->dma_ring.count;
    vida_wave_err_t z1 = vida_wave_dma_write(ctx, buf, 0u);
    vida_wave_err_t z2 = vida_wave_dma_read(ctx, out, 0u);
    vida_wave_err_t w2 = vida_wave_dma_write(ctx, buf, 2u);
    vida_wave_err_t u2 = vida_wave_dma_read(ctx, out, 3u);
    size_t c2 = ctx->dma_ring.count;
    e2e_ctx_free(ctx);

    E2E_CHECK(u1 == VIDA_ERR_NOSPC || u1 == VIDA_ERR_INVAL);
    E2E_CHECK_EQ_U64(c1, 0u);
    E2E_CHECK_EQ_ERR(z1, VIDA_OK);
    E2E_CHECK_EQ_ERR(z2, VIDA_OK);
    E2E_CHECK_EQ_ERR(w2, VIDA_OK);
    E2E_CHECK(u2 == VIDA_ERR_NOSPC || u2 == VIDA_ERR_INVAL);
    E2E_CHECK_EQ_U64(c2, 2u);
    return 0;
}

static int t2_f05_06_dma_size_t_overflow(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    uint16_t ring[16], buf[4] = { 10u, 20u, 30u, 40u };

    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_dma_bind(ctx, ring, 16u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_dma_write(ctx, buf, 4u), VIDA_OK);

    vida_wave_err_t e = vida_wave_dma_write(ctx, buf, SIZE_MAX);
    size_t cnt = ctx->dma_ring.count;
    e2e_ctx_free(ctx);

    E2E_CHECK_EQ_ERR(e, VIDA_ERR_NOSPC);
    E2E_CHECK_EQ_U64(cnt, 4u);
    return 0;
}

/* =========================================================================
 * F06 — Lifting Boundary & Out-of-Range Cases (6 Tests)
 * ========================================================================= */
static int t2_f06_01_16b_extreme_rails(void) {
    const int32_t in[8] = {
        32767, 32767, -32768, -32768, 32767, -32768, -32768, 32767
    };
    int64_t planar[8];
    int32_t out[8];
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(in, planar, 2u, 4u, 16u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(planar, out, 2u, 4u, 16u), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

static int t2_f06_02_24b_exact_limits(void) {
    const int32_t in[8] = {
        8388607, 8388607, -8388608, -8388608,
        8388607, -8388608, -8388608, 8388607
    };
    int64_t planar[8];
    int32_t out[8];
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(in, planar, 2u, 4u, 24u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(planar, out, 2u, 4u, 24u), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

static int t2_f06_03_out_of_range_inval(void) {
    int64_t planar[4];
    const int32_t bad24[4] = { 8388608, -8388609, INT32_MAX, INT32_MIN };
    for (size_t i = 0u; i < 4u; ++i) {
        int32_t pair[2] = { bad24[i], 0 };
        E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pair, planar, 2u, 1u, 24u), VIDA_ERR_INVAL);
        int32_t pair2[2] = { 0, bad24[i] };
        E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pair2, planar, 2u, 1u, 24u), VIDA_ERR_INVAL);
    }

    const int32_t bad16[4] = { 32768, -32769, INT32_MAX, INT32_MIN };
    for (size_t i = 0u; i < 4u; ++i) {
        int32_t pair[2] = { bad16[i], 0 };
        E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pair, planar, 2u, 1u, 16u), VIDA_ERR_INVAL);
        int32_t pair2[2] = { 0, bad16[i] };
        E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pair2, planar, 2u, 1u, 16u), VIDA_ERR_INVAL);
    }
    return 0;
}

static int t2_f06_04_32b_int32_min_max(void) {
    const int32_t in[8] = {
        INT32_MAX, INT32_MAX, INT32_MIN, INT32_MIN,
        INT32_MAX, INT32_MIN, INT32_MIN, INT32_MAX
    };
    int64_t planar[8];
    int32_t out[8];
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(in, planar, 2u, 4u, 32u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(planar, out, 2u, 4u, 32u), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

static int t2_f06_05_odd_ch_min_max_frames(void) {
    const uint8_t chs[6] = { 1u, 3u, 5u, 7u, 15u, 16u };
    const size_t flens[2] = { 1u, 256u };
    uint64_t rng = 31415u;

    for (size_t ci = 0u; ci < 6u; ++ci) {
        for (size_t fi = 0u; fi < 2u; ++fi) {
            uint8_t c = chs[ci];
            size_t f = flens[fi];
            size_t tot = (size_t)c * f;
            int32_t *in = e2e_i32_alloc_tight(tot);
            int32_t *out = e2e_i32_alloc_tight(tot);
            int64_t *planar = e2e_i64_alloc_tight(tot);
            E2E_CHECK(in && out && planar);

            e2e_gen_signal_i32(E2E_SIG_PHASE_OPP, in, c, f, 32u, 0u, &rng);
            vida_wave_err_t ef = vida_lifting_fwd_i32(in, planar, c, f, 32u);
            vida_wave_err_t ei = vida_lifting_inv_i32(planar, out, c, f, 32u);
            bool eq = (memcmp(in, out, tot * sizeof(int32_t)) == 0);
            free(in);
            free(out);
            free(planar);

            E2E_CHECK_EQ_ERR(ef, VIDA_OK);
            E2E_CHECK_EQ_ERR(ei, VIDA_OK);
            E2E_CHECK(eq);
        }
    }
    return 0;
}

static int t2_f06_06_null_inval_and_inv_overflow(void) {
    int32_t pcm[4] = { 0 };
    int64_t pl[4] = { 0 };

    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(NULL, pl, 2u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pcm, NULL, 2u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pcm, pl, 0u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pcm, pl, 17u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pcm, pl, 2u, 2u, 8u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pcm, pl, 2u, 2u, 20u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(pcm, pl, 2u, 2u, 64u), VIDA_ERR_INVAL);

    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(NULL, pcm, 2u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(pl, NULL, 2u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(pl, pcm, 0u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(pl, pcm, 17u, 2u, 16u), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(pl, pcm, 2u, 2u, 12u), VIDA_ERR_INVAL);

    /* Out-of-range planar inverse must fail safely without UB */
    int64_t bad24_a[2] = { 8388608LL, 0LL };
    int64_t bad24_b[2] = { 8388608LL, 8388608LL };
    E2E_CHECK(vida_lifting_inv_i32(bad24_a, pcm, 2u, 1u, 24u) != VIDA_OK ||
              vida_lifting_inv_i32(bad24_b, pcm, 2u, 1u, 24u) != VIDA_OK);

    int64_t bad32_a[2] = { (1LL << 40), 0LL };
    int64_t bad32_b[2] = { 0LL, (1LL << 40) };
    E2E_CHECK(vida_lifting_inv_i32(bad32_a, pcm, 2u, 1u, 32u) != VIDA_OK);
    E2E_CHECK(vida_lifting_inv_i32(bad32_b, pcm, 2u, 1u, 32u) != VIDA_OK);
    return 0;
}

/* =========================================================================
 * F07 — Q15 LPC Boundary, 37-bit Residuals & Full P6a Grids (6 Tests)
 * ========================================================================= */
static int t2_f07_01_q15_int64_extremes(void) {
    const int64_t vals[] = {
        INT64_MIN, INT64_MIN + 1LL, INT64_MIN + 32767LL, INT64_MIN + 32768LL,
        INT64_MAX, INT64_MAX - 1LL, INT64_MAX - 32767LL, INT64_MAX - 32768LL,
        -32769LL, -32768LL, -32767LL, -1LL, 0LL, 1LL, 32767LL, 32768LL, 32769LL
    };
    for (size_t i = 0u; i < sizeof(vals) / sizeof(vals[0]); ++i) {
        E2E_CHECK_EQ_I64(vida_q15_trunc_zero(vals[i]), vals[i] / 32768LL);
    }
    return 0;
}

static int t2_f07_02_lpc_invalid_args(void) {
    int64_t in[8] = { 0 }, res[8] = { 0 }, out[8] = { 0 }, hist[4] = { 0 };
    const uint8_t bad_p[5] = { 8u, 9u, 127u, 254u, 255u };
    for (size_t i = 0u; i < 5u; ++i) {
        E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 8u, bad_p[i], hist), VIDA_ERR_INVAL);
        E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, 8u, bad_p[i], hist), VIDA_ERR_INVAL);
    }
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(NULL, res, 8u, 0u, hist), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, NULL, 8u, 0u, hist), VIDA_ERR_INVAL);
    /* Contrato del núcleo (también fijado en test_kernel_unit.c): hist == NULL es
     * válido y equivale a una historia de ceros que no se devuelve. */
    int64_t sx[8] = { 5, -3, 900, -32768, 32767, 0, 1, -1 };
    int64_t r_nul[8] = { 0 }, r_cero[8] = { 0 }, vuelta[8] = { 0 };
    for (uint8_t p = 0u; p < 8u; ++p) {
        int64_t h0[4] = { 0 };
        E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(sx, r_nul, 8u, p, NULL), VIDA_OK);
        E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(sx, r_cero, 8u, p, h0), VIDA_OK);
        E2E_CHECK(memcmp(r_nul, r_cero, sizeof(r_nul)) == 0);
        E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(r_nul, vuelta, 8u, p, NULL), VIDA_OK);
        E2E_CHECK(memcmp(vuelta, sx, sizeof(sx)) == 0);
    }
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(NULL, out, 8u, 0u, hist), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, NULL, 8u, 0u, hist), VIDA_ERR_INVAL);

    /* Non-crash on invalid preset / NULL outputs */
    vida_lpc_get_preset(255u, NULL, NULL);
    return 0;
}

static int t2_f07_03_p3_diff4_37bit_residual(void) {
    int64_t in[16], res[16], out[16];
    int64_t he[4] = { 0 }, hd[4] = { 0 };
    for (size_t i = 0u; i < 16u; ++i) {
        in[i] = ((i & 1u) == 0u) ? 4294967295LL : -4294967295LL;
    }
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 16u, VIDA_PRED_P3_DIFF4, he), VIDA_OK);
    int64_t max_abs = 0;
    for (size_t i = 0u; i < 16u; ++i) {
        int64_t a = (res[i] < 0) ? -res[i] : res[i];
        if (a > max_abs) {
            max_abs = a;
        }
    }
    E2E_CHECK_EQ_I64(max_abs, 68719476720LL);
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, 16u, VIDA_PRED_P3_DIFF4, hd), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

static int t2_f07_04_lpc_short_blocks_extreme_hist(void) {
    const int64_t prime[4] = { 4294967295LL, -4294967295LL, 4294967295LL, -4294967295LL };
    int64_t tmp[4];

    for (uint8_t p = 0u; p < 8u; ++p) {
        for (size_t n = 1u; n <= 5u; ++n) {
            int64_t he[4] = { 0 }, hd[4] = { 0 };
            E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(prime, tmp, 4u, p, he), VIDA_OK);
            memcpy(hd, he, sizeof(he));

            int64_t in[5] = { -1000000LL, 2000000LL, -4294967295LL, 4294967295LL, 7LL };
            int64_t res[5], out[5];
            E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, n, p, he), VIDA_OK);
            E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, n, p, hd), VIDA_OK);
            E2E_CHECK(memcmp(in, out, n * sizeof(int64_t)) == 0);
        }
    }
    return 0;
}

static int t2_f07_05_p6a_full_grid_p4_p6_p7(void) {
    /* P4_LEAKY1: [-64, 64] (129) + 4 extremes = 133 states */
    for (int64_t x = -64; x <= 64; ++x) {
        int64_t init[1] = { x };
        E2E_CHECK(e2e_lpc_check_zero_convergence(VIDA_PRED_P4_LEAKY1, init, 1u, 20000u, NULL) == 0);
    }
    const int64_t p4_ext[4] = { -100000LL, -32768LL, 32768LL, 100000LL };
    for (size_t i = 0u; i < 4u; ++i) {
        int64_t init[1] = { p4_ext[i] };
        E2E_CHECK(e2e_lpc_check_zero_convergence(VIDA_PRED_P4_LEAKY1, init, 1u, 20000u, NULL) == 0);
    }

    /* P6_RES95 & P7_RES998: [-64, 64]^2 (16,641) + 6 corners = 16,647 states each */
    const uint8_t ar2[2] = { VIDA_PRED_P6_RES95, VIDA_PRED_P7_RES998 };
    const int64_t corners2[6][2] = {
        { 32768LL, 32768LL }, { -32768LL, -32768LL },
        { 32768LL, -32768LL }, { -32768LL, 32768LL },
        { 100000LL, -100000LL }, { -100000LL, 100000LL }
    };
    for (size_t pi = 0u; pi < 2u; ++pi) {
        for (int64_t x0 = -64; x0 <= 64; ++x0) {
            for (int64_t x1 = -64; x1 <= 64; ++x1) {
                int64_t init[2] = { x0, x1 };
                E2E_CHECK(e2e_lpc_check_zero_convergence(ar2[pi], init, 2u, 20000u, NULL) == 0);
            }
        }
        for (size_t ci = 0u; ci < 6u; ++ci) {
            E2E_CHECK(e2e_lpc_check_zero_convergence(ar2[pi], corners2[ci], 2u, 20000u, NULL) == 0);
        }
    }
    E2E_SET_DETAIL("P4=0/133 P6=0/16647 P7=0/16647 limit cycles");
    return 0;
}

static int t2_f07_06_p6a_full_grid_p5_93537(void) {
    /* P5_L1_AR4: [-8, 8]^4 (83,521) + 16 corners + 10,000 deterministic = 93,537 states */
    for (int64_t a = -8; a <= 8; ++a) {
        for (int64_t b = -8; b <= 8; ++b) {
            for (int64_t c = -8; c <= 8; ++c) {
                for (int64_t d = -8; d <= 8; ++d) {
                    int64_t init[4] = { a, b, c, d };
                    E2E_CHECK(e2e_lpc_check_zero_convergence(VIDA_PRED_P5_L1_AR4, init, 4u, 20000u, NULL) == 0);
                }
            }
        }
    }
    for (unsigned mask = 0u; mask < 16u; ++mask) {
        int64_t mag = ((mask & 1u) == 0u) ? 100000LL : 32768LL;
        int64_t init[4];
        for (unsigned k = 0u; k < 4u; ++k) {
            init[k] = (((mask >> k) & 1u) != 0u) ? -mag : mag;
        }
        E2E_CHECK(e2e_lpc_check_zero_convergence(VIDA_PRED_P5_L1_AR4, init, 4u, 20000u, NULL) == 0);
    }
    uint64_t rng = 0x5152535455565758ULL;
    for (size_t i = 0u; i < 10000u; ++i) {
        int64_t init[4];
        for (size_t k = 0u; k < 4u; ++k) {
            init[k] = (int64_t)(e2e_splitmix64(&rng) % 131073u) - 65536LL;
        }
        E2E_CHECK(e2e_lpc_check_zero_convergence(VIDA_PRED_P5_L1_AR4, init, 4u, 20000u, NULL) == 0);
    }
    E2E_SET_DETAIL("P5=0/93537 limit cycles");
    return 0;
}

/* =========================================================================
 * F08 — ZigZag, clz64 & Rice Boundary / Escape / NOSPC Cases (6 Tests)
 * ========================================================================= */
static int t2_f08_01_zigzag32_extremes(void) {
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(INT32_MIN), 0xFFFFFFFFu);
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(INT32_MAX), 0xFFFFFFFEu);
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(INT32_MIN + 1), 0xFFFFFFFDu);
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(INT32_MAX - 1), 0xFFFFFFFCu);

    E2E_CHECK_EQ_I64(vida_zigzag32_dec(0xFFFFFFFFu), (int64_t)INT32_MIN);
    E2E_CHECK_EQ_I64(vida_zigzag32_dec(0xFFFFFFFEu), (int64_t)INT32_MAX);
    E2E_CHECK_EQ_I64(vida_zigzag32_dec(0xFFFFFFFDu), (int64_t)(INT32_MIN + 1));
    E2E_CHECK_EQ_I64(vida_zigzag32_dec(0xFFFFFFFCu), (int64_t)(INT32_MAX - 1));
    return 0;
}

static int t2_f08_02_zigzag64_extremes(void) {
    E2E_CHECK_EQ_U64(vida_zigzag64_enc(INT64_MIN), UINT64_MAX);
    E2E_CHECK_EQ_U64(vida_zigzag64_enc(INT64_MAX), UINT64_MAX - 1ULL);
    E2E_CHECK_EQ_I64(vida_zigzag64_dec(UINT64_MAX), INT64_MIN);
    E2E_CHECK_EQ_I64(vida_zigzag64_dec(UINT64_MAX - 1ULL), INT64_MAX);

    for (unsigned b = 0u; b < 63u; ++b) {
        int64_t p = (1LL << b);
        int64_t vals[4] = { p, -p, p - 1LL, -(p - 1LL) };
        for (size_t i = 0u; i < 4u; ++i) {
            uint64_t u = vida_zigzag64_enc(vals[i]);
            E2E_CHECK_EQ_I64(vida_zigzag64_dec(u), vals[i]);
        }
    }
    return 0;
}

static int t2_f08_03_clz64_corners(void) {
    E2E_CHECK_EQ_U64(vida_clz64(0ULL), 64u);
    E2E_CHECK_EQ_U64(vida_clz64(1ULL), 63u);
    E2E_CHECK_EQ_U64(vida_clz64(1ULL << 63), 0u);
    E2E_CHECK_EQ_U64(vida_clz64(UINT64_MAX), 0u);
    E2E_CHECK_EQ_U64(vida_clz64(0x7FFFFFFFFFFFFFFFULL), 1u);
    E2E_CHECK_EQ_U64(vida_clz64(0xAAAAAAAAAAAAAAAAULL), 0u);
    E2E_CHECK_EQ_U64(vida_clz64(0x5555555555555555ULL), 1u);
    for (uint32_t b = 1u; b < 64u; ++b) {
        uint64_t m = (1ULL << b) - 1ULL;
        E2E_CHECK_EQ_U64(vida_clz64(m), 64u - b);
    }
    return 0;
}

static int t2_f08_04_rice_64b_escape(void) {
    int64_t cases[4][64];
    memset(cases, 0, sizeof(cases));

    /* Case 0: 37-bit P3_DIFF4 alternating extreme residuals */
    for (size_t i = 0u; i < 64u; ++i) {
        cases[0][i] = ((i & 1u) == 0u) ? 68719476720LL : -68719476720LL;
    }
    /* Case 1: 50-bit residuals */
    for (size_t i = 0u; i < 64u; ++i) {
        cases[1][i] = ((i & 1u) == 0u) ? (1LL << 50) : -(1LL << 50);
    }
    /* Case 2: 63 zeros + single INT64_MAX outlier (k=0 outlier guard + 64b escape) */
    cases[2][31] = INT64_MAX;
    /* Case 3: 63 zeros + single INT64_MIN outlier */
    cases[3][63] = INT64_MIN;

    uint16_t words[2048];
    int64_t dec[64];
    for (size_t ci = 0u; ci < 4u; ++ci) {
        size_t written = 0u, consumed = 0u;
        E2E_CHECK_EQ_ERR(vida_rice_encode_block(cases[ci], 64u, 32u, words, 2048u, &written), VIDA_OK);
        E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, written, 64u, 32u, dec, &consumed), VIDA_OK);
        E2E_CHECK_EQ_U64(consumed, written);
        E2E_CHECK(memcmp(cases[ci], dec, sizeof(dec)) == 0);
    }
    return 0;
}

static int t2_f08_05_rice_exact_nospc_asan(void) {
    int64_t res[64], dec[64];
    uint64_t rng = 4242u;
    for (size_t i = 0u; i < 64u; ++i) {
        res[i] = (int64_t)(int16_t)(e2e_splitmix64(&rng) & 0xFFFFu);
    }
    uint16_t full[512];
    size_t req = 0u;
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 16u, full, 512u, &req), VIDA_OK);
    E2E_CHECK(req >= 2u);

    /* cap = 0 with stack sentinel */
    {
        uint16_t sentinel = 0xBEEFu;
        size_t wr = 999u;
        E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 16u, &sentinel, 0u, &wr), VIDA_ERR_NOSPC);
        E2E_CHECK_EQ_U64(sentinel, 0xBEEFu);
    }
    /* Every cap = 1..req-1 on exact tight malloc(cap * 2) */
    for (size_t cap = 1u; cap < req; ++cap) {
        uint16_t *tight = e2e_u16_alloc_tight(cap);
        E2E_CHECK(tight != NULL);
        size_t wr = 0u;
        vida_wave_err_t err = vida_rice_encode_block(res, 64u, 16u, tight, cap, &wr);
        free(tight);
        E2E_CHECK_EQ_ERR(err, VIDA_ERR_NOSPC);
    }
    /* Exact cap == req succeeds on tight malloc(req * 2) */
    {
        uint16_t *tight = e2e_u16_alloc_tight(req);
        E2E_CHECK(tight != NULL);
        size_t wr = 0u;
        vida_wave_err_t err = vida_rice_encode_block(res, 64u, 16u, tight, req, &wr);
        bool match = (err == VIDA_OK && wr == req && memcmp(tight, full, req * sizeof(uint16_t)) == 0);
        free(tight);
        E2E_CHECK(match);
    }
    /* Truncated decode len = 0..req-1 on exact tight malloc */
    for (size_t len = 0u; len < req; ++len) {
        uint16_t *tight = e2e_u16_alloc_tight(len);
        E2E_CHECK(tight != NULL);
        if (len > 0u) {
            memcpy(tight, full, len * sizeof(uint16_t));
        }
        size_t cons = 0u;
        vida_wave_err_t err = vida_rice_decode_block(tight, len, 64u, 16u, dec, &cons);
        free(tight);
        E2E_CHECK(err != VIDA_OK);
    }
    return 0;
}

static int t2_f08_06_rice_lengths_and_inval(void) {
    const size_t lens[] = { 1u, 2u, 63u, 64u, 65u, 127u, 128u, 129u, 255u, 256u };
    int64_t res[256], dec[256];
    uint16_t words[2048];
    uint64_t rng = 7171u;
    for (size_t i = 0u; i < 256u; ++i) {
        res[i] = (int64_t)(e2e_splitmix64(&rng) % 257u) - 128LL;
    }
    for (size_t li = 0u; li < sizeof(lens) / sizeof(lens[0]); ++li) {
        size_t n = lens[li], wr = 0u, cons = 0u;
        E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, n, 16u, words, 2048u, &wr), VIDA_OK);
        E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, wr, n, 16u, dec, &cons), VIDA_OK);
        E2E_CHECK_EQ_U64(cons, wr);
        E2E_CHECK(memcmp(res, dec, n * sizeof(int64_t)) == 0);
    }

    size_t wr = 0u, cons = 0u;
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(NULL, 64u, 16u, words, 2048u, &wr), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 16u, NULL, 2048u, &wr), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 16u, words, 2048u, NULL), VIDA_ERR_INVAL);
    /* Contrato del núcleo: un bloque vacío es válido y ocupa 0 palabras. */
    wr = 99u;
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 0u, 16u, words, 2048u, &wr), VIDA_OK);
    E2E_CHECK_EQ_U64(wr, 0u);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 8u, words, 2048u, &wr), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 20u, words, 2048u, &wr), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 64u, words, 2048u, &wr), VIDA_ERR_INVAL);

    E2E_CHECK_EQ_ERR(vida_rice_decode_block(NULL, 16u, 64u, 16u, dec, &cons), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, 16u, 64u, 16u, NULL, &cons), VIDA_ERR_INVAL);
    cons = 99u;
    E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, 16u, 0u, 16u, dec, &cons), VIDA_OK);
    E2E_CHECK_EQ_U64(cons, 0u);
    E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, 16u, 64u, 12u, dec, &cons), VIDA_ERR_INVAL);
    return 0;
}

/* =========================================================================
 * F09 — 2-Adic Synthesizer & Hybrid Dither Boundary Cases (5 Tests)
 * ========================================================================= */
static int t2_f09_01_extreme_seeds(void) {
    const uint64_t seeds[5] = {
        0ULL, 1ULL, UINT64_MAX, (1ULL << 63), 0xAAAAAAAAAAAAAAAAULL
    };
    for (size_t si = 0u; si < 5u; ++si) {
        vida_wave_dither_state_t st;
        vida_dither_init(&st, seeds[si]);
        uint64_t prev_ks = st.ks_state;
        uint32_t first = vida_dither_next_u32(&st);
        bool varied = false;
        E2E_CHECK(st.ks_state != prev_ks);
        prev_ks = st.ks_state;
        for (size_t i = 1u; i < 4096u; ++i) {
            uint32_t v = vida_dither_next_u32(&st);
            E2E_CHECK(st.ks_state != prev_ks);
            prev_ks = st.ks_state;
            if (v != first) {
                varied = true;
            }
        }
        E2E_CHECK(varied);
    }
    return 0;
}

static int t2_f09_02_tpdf_amp_boundaries(void) {
    vida_wave_dither_state_t st;
    vida_dither_init(&st, 0x13579BDF2468ACE0ULL);
    for (size_t i = 0u; i < 1024u; ++i) {
        E2E_CHECK_EQ_I64(vida_dither_tpdf(&st, 0u), 0LL);
    }
    const uint8_t amps[7] = { 15u, 16u, 24u, 30u, 31u, 32u, 255u };
    int64_t sink = 0;
    for (size_t ai = 0u; ai < 7u; ++ai) {
        for (size_t i = 0u; i < 64u; ++i) {
            sink += (int64_t)vida_dither_tpdf(&st, amps[ai]);
        }
    }
    (void)sink;
    return 0;
}

static int t2_f09_03_dither_null_safety(void) {
    vida_dither_init(NULL, 12345ULL);
    E2E_CHECK_EQ_U64(vida_dither_next_u32(NULL), 0u);
    E2E_CHECK_EQ_I64(vida_dither_tpdf(NULL, 1u), 0LL);
    return 0;
}

static int t2_f09_04_tpdf_long_horizon_262144(void) {
    const size_t N = 262144u;
    vida_wave_dither_state_t st;
    vida_dither_init(&st, 0xFEDCBA9876543210ULL);
    double sum = 0.0, sum2 = 0.0, sum_prod = 0.0;
    int32_t prev = 0;
    uint64_t prev_ks = st.ks_state;

    for (size_t i = 0u; i < N; ++i) {
        int32_t v = vida_dither_tpdf(&st, 1u);
        E2E_CHECK(v >= -1 && v <= 1);
        E2E_CHECK(st.ks_state != prev_ks);
        prev_ks = st.ks_state;
        double dv = (double)v;
        sum += dv;
        sum2 += dv * dv;
        if (i > 0u) {
            sum_prod += (double)prev * dv;
        }
        prev = v;
    }
    double mean = sum / (double)N;
    double var = (sum2 / (double)N) - mean * mean;
    double cov1 = (sum_prod / (double)(N - 1u)) - mean * mean;
    double r1 = (var > 0.0) ? (cov1 / var) : 1.0;
    double vr = var / 0.5;
    E2E_CHECK(fabs(mean) < 0.05);
    E2E_CHECK(fabs(r1) < 0.02);
    E2E_CHECK(vr >= 0.95 && vr <= 1.05);
    return 0;
}

static int t2_f09_05_hybrid_dither_rails(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    int16_t in[256 * 2], out[256 * 2];
    for (size_t i = 0u; i < 256u; ++i) {
        in[2u * i] = ((i & 1u) == 0u) ? 32767 : -32768;
        in[2u * i + 1u] = ((i & 1u) == 0u) ? -32768 : 32767;
    }
    uint16_t wire[4096];
    const uint8_t dbs[4] = { 0u, 1u, 2u, 4u };
    int rc = 0;

    for (size_t di = 0u; di < 4u && rc == 0; ++di) {
        uint8_t b = dbs[di];
        if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 0x9999ULL) != VIDA_OK ||
            vida_wave_init(dec, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 0x9999ULL) != VIDA_OK) {
            rc = 1;
            break;
        }
        enc->dither_bits = b;
        dec->dither_bits = b;
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;
        if (vida_wave_encode_frame_i16(enc, in, 256u, wire, 4096u, &wlen) != VIDA_OK ||
            vida_wave_decode_frame_i16(dec, wire, wlen, out, 256u, &ofr, &bist) != VIDA_OK ||
            ofr != 256u || bist.ok != 1u) {
            rc = 1;
            break;
        }
        int64_t max_err = 0;
        for (size_t i = 0u; i < 512u; ++i) {
            int64_t d = (int64_t)in[i] - (int64_t)out[i];
            if (d < 0) { d = -d; }
            if (d > max_err) { max_err = d; }
        }
        if (b == 0u) {
            if (max_err != 0) { rc = 1; }
        } else {
            if (max_err > (1LL << (b + 2u))) { rc = 1; }
        }
    }

    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

/* =========================================================================
 * F10 — Post-Entropy Bijection Boundary & Rollover Cases (6 Tests)
 * ========================================================================= */
static int check_f16_sweep(uint16_t c) {
    uint8_t *seen = (uint8_t *)calloc(65536u, 1u);
    E2E_CHECK(seen != NULL);
    uint16_t syn = 0u;
    for (uint32_t h = 0u; h < 65536u; ++h) {
        uint16_t hu = (uint16_t)h;
        uint16_t y = vida_f16_fwd(hu, c);
        if (seen[y] != 0u) {
            free(seen);
            E2E_FAIL_MSG("collision at c=%u h=%u", (unsigned)c, (unsigned)h);
        }
        seen[y] = 1u;
        if ((uint16_t)(y ^ vida_f16_fwd((uint16_t)(~hu), c)) != 0x8000u ||
            vida_f16_inv(y, c, &syn) != hu) {
            free(seen);
            E2E_FAIL_MSG("mirror/inv failure at c=%u h=%u", (unsigned)c, (unsigned)h);
        }
    }
    free(seen);
    E2E_CHECK_EQ_U64(syn, 0u);
    return 0;
}

static int t2_f10_01_f16_extreme_c(void) {
    if (check_f16_sweep(0u) != 0) { return 1; }
    if (check_f16_sweep(0xFFFFu) != 0) { return 1; }
    const uint16_t spots[2] = { 0x7FFFu, 0x8000u };
    for (size_t si = 0u; si < 2u; ++si) {
        uint16_t syn = 0u;
        for (uint32_t h = 0u; h < 65536u; h += 17u) {
            uint16_t hu = (uint16_t)h;
            uint16_t y = vida_f16_fwd(hu, spots[si]);
            E2E_CHECK_EQ_U64((uint16_t)(y ^ vida_f16_fwd((uint16_t)(~hu), spots[si])), 0x8000u);
            E2E_CHECK_EQ_U64(vida_f16_inv(y, spots[si], &syn), hu);
        }
        E2E_CHECK_EQ_U64(syn, 0u);
    }
    return 0;
}

static int t2_f10_02_f32_extremes(void) {
    const uint32_t hs[] = {
        0u, 1u, 2u, 0x7FFFFFFEu, 0x7FFFFFFFu, 0x80000000u, 0x80000001u, 0xFFFFFFFEu, 0xFFFFFFFFu
    };
    const uint32_t cs[] = {
        0u, 1u, 36u, 0x7FFFFFFFu, 0x80000000u, 0xFFFFFFFFu
    };
    for (size_t ci = 0u; ci < sizeof(cs) / sizeof(cs[0]); ++ci) {
        uint32_t syn = 0u;
        for (size_t hi = 0u; hi < sizeof(hs) / sizeof(hs[0]); ++hi) {
            uint32_t y = vida_f32_fwd(hs[hi], cs[ci]);
            uint32_t ym = vida_f32_fwd(~hs[hi], cs[ci]);
            E2E_CHECK_EQ_U64(y ^ ym, 0x80000000u);
            E2E_CHECK_EQ_U64(vida_f32_inv(y, cs[ci], &syn), hs[hi]);
        }
        E2E_CHECK_EQ_U64(syn, 0u);
    }
    return 0;
}

static int t2_f10_03_syndrome_null_and_or(void) {
    uint16_t y16 = vida_f16_fwd(0x1234u, 36u);
    E2E_CHECK_EQ_U64(vida_f16_inv(y16, 36u, NULL), 0x1234u);
    uint16_t syn16 = 0x5A5Au;
    E2E_CHECK_EQ_U64(vida_f16_inv(y16, 36u, &syn16), 0x1234u);
    E2E_CHECK_EQ_U64(syn16, 0x5A5Au);

    uint32_t y32 = vida_f32_fwd(0x12345678u, 36u);
    E2E_CHECK_EQ_U64(vida_f32_inv(y32, 36u, NULL), 0x12345678u);
    uint32_t syn32 = 0x5A5A1234u;
    E2E_CHECK_EQ_U64(vida_f32_inv(y32, 36u, &syn32), 0x12345678u);
    E2E_CHECK_EQ_U64(syn32, 0x5A5A1234u);
    return 0;
}

static int t2_f10_04_frame_id_u16_wraparound(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    int32_t s32[128 * 2];
    int16_t in[128 * 2], out[128 * 2];
    uint16_t wire[2048];
    uint64_t rng = 65499u;
    int rc = 0;

    if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 77u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 77u) != VIDA_OK) {
        rc = 1;
    } else {
        /* Set BOTH enc->frame_id and dec->frame_id to 65499 for full opaque-box compatibility */
        enc->frame_id = 65499u;
        dec->frame_id = 65499u;
        for (size_t f = 0u; f < 5u && rc == 0; ++f) {
            e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 2u, 128u, 16u, f * 128u, &rng);
            e2e_i32_to_i16(s32, in, 256u);
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 2048u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec, wire, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u || bist.alu_syndrome != 0u ||
                memcmp(in, out, sizeof(in)) != 0) {
                E2E_SET_DETAIL("wraparound frame %zu failed (c=%u)", f, (unsigned)(uint16_t)(36u + 65499u + f));
                rc = 1;
            }
        }
    }
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t2_f10_05_white_noise_incompressible(void) {
    const size_t N = 4096u;
    int32_t *s32 = e2e_i32_alloc_tight(N);
    int64_t *res = e2e_i64_alloc_tight(N);
    int64_t *pre = e2e_i64_alloc_tight(N);
    int64_t *dec = e2e_i64_alloc_tight(N);
    uint16_t *w_sin = e2e_u16_alloc_tight(N * 4u);
    uint16_t *w_post = e2e_u16_alloc_tight(N * 4u);
    uint16_t *w_pre = e2e_u16_alloc_tight(N * 4u);
    E2E_CHECK(s32 && res && pre && dec && w_sin && w_post && w_pre);

    uint64_t rng = 0xDEADBEEF12345678ULL;
    e2e_gen_signal_i32(E2E_SIG_WHITE_NOISE, s32, 1u, N, 16u, 0u, &rng);
    for (size_t i = 0u; i < N; ++i) {
        res[i] = (int64_t)s32[i];
        pre[i] = (int64_t)(int16_t)vida_f16_fwd((uint16_t)(int16_t)s32[i], VIDA_WAVE_BASE_C);
    }

    size_t l_sin = 0u, l_pre = 0u, cons = 0u;
    int rc = 0;
    if (vida_rice_encode_block(res, N, 16u, w_sin, N * 4u, &l_sin) != VIDA_OK ||
        vida_rice_encode_block(pre, N, 16u, w_pre, N * 4u, &l_pre) != VIDA_OK) {
        rc = 1;
    } else {
        vida_f16_fwd_batch_scalar(w_sin, w_post, l_sin, VIDA_WAVE_BASE_C);
        uint32_t syn = 0u;
        vida_f16_inv_batch_scalar(w_post, w_sin, l_sin, VIDA_WAVE_BASE_C, &syn);
        double bps_post = (double)l_sin * 16.0 / (double)N;
        double bps_pre = (double)l_pre * 16.0 / (double)N;
        if (syn != 0u ||
            vida_rice_decode_block(w_sin, l_sin, N, 16u, dec, &cons) != VIDA_OK ||
            cons != l_sin || memcmp(res, dec, N * sizeof(int64_t)) != 0 ||
            bps_post < 16.0 || bps_pre < 16.0) {
            E2E_SET_DETAIL("white_noise bps_post=%.2f bps_pre=%.2f", bps_post, bps_pre);
            rc = 1;
        }
    }

    free(s32);
    free(res);
    free(pre);
    free(dec);
    free(w_sin);
    free(w_post);
    free(w_pre);
    return rc;
}

static int t2_f10_06_f16_analytic_formula(void) {
    const uint16_t hs[7] = { 0u, 1u, 0x5555u, 0x7FFFu, 0x8000u, 0xAAAAu, 0xFFFFu };
    for (size_t i = 0u; i < 7u; ++i) {
        uint32_t h = hs[i];
        uint16_t expected = (uint16_t)(((73u * h + 36u) & 0xFFFFu) ^ (h >> 1));
        E2E_CHECK_EQ_U64(vida_f16_fwd(hs[i], 36u), expected);
    }
    return 0;
}

/* =========================================================================
 * F11 — SIMD Batch Boundary, Tail, Misalignment & Aliasing (5 Tests)
 * ========================================================================= */
static int t2_f11_01_batch_tails_tight_asan(void) {
    const size_t lens[] = { 0u, 1u, 2u, 3u, 4u, 5u, 7u, 8u, 9u, 15u, 16u, 17u, 31u, 32u, 33u, 63u, 64u, 65u };
    for (size_t li = 0u; li < sizeof(lens) / sizeof(lens[0]); ++li) {
        size_t n = lens[li];
        uint16_t *in = e2e_u16_alloc_tight(n);
        uint16_t *sc = e2e_u16_alloc_tight(n);
        uint16_t *sw = e2e_u16_alloc_tight(n);
        uint16_t *ax = e2e_u16_alloc_tight(n);
        uint16_t *bk = e2e_u16_alloc_tight(n);
        E2E_CHECK(in && sc && sw && ax && bk);

        for (size_t i = 0u; i < n; ++i) {
            in[i] = (uint16_t)(i * 0x1357u + 0x2468u);
        }
        uint32_t syn_sc = 0u, syn_sw = 0u, syn_ax = 0u;
        vida_f16_fwd_batch_scalar(in, sc, n, 36u);
        vida_f16_fwd_batch_swar(in, sw, n, 36u);
        int rc = 0;
        if (n > 0u && memcmp(sc, sw, n * sizeof(uint16_t)) != 0) {
            rc = 1;
        }
        vida_f16_inv_batch_scalar(sc, bk, n, 36u, &syn_sc);
        if (syn_sc != 0u || (n > 0u && memcmp(in, bk, n * sizeof(uint16_t)) != 0)) {
            rc = 1;
        }
        vida_f16_inv_batch_swar(sw, bk, n, 36u, &syn_sw);
        if (syn_sw != 0u || (n > 0u && memcmp(in, bk, n * sizeof(uint16_t)) != 0)) {
            rc = 1;
        }
        if (vida_avx2_compiled()) {
            if (vida_f16_fwd_batch_avx2(in, ax, n, 36u, VIDA_FLAG_SIMD_SAVED) != VIDA_OK ||
                (n > 0u && memcmp(sc, ax, n * sizeof(uint16_t)) != 0) ||
                vida_f16_inv_batch_avx2(ax, bk, n, 36u, VIDA_FLAG_SIMD_SAVED, &syn_ax) != VIDA_OK ||
                syn_ax != 0u || (n > 0u && memcmp(in, bk, n * sizeof(uint16_t)) != 0)) {
                rc = 1;
            }
        }
        free(in);
        free(sc);
        free(sw);
        free(ax);
        free(bk);
        E2E_CHECK_EQ_I64(rc, 0);
    }
    return 0;
}

static int t2_f11_02_batch_unaligned_ptrs(void) {
    const size_t lens[3] = { 17u, 33u, 65u };
    for (size_t li = 0u; li < 3u; ++li) {
        size_t n = lens[li];
        uint16_t *raw_in = e2e_u16_alloc_tight(n + 4u);
        uint16_t *raw_sc = e2e_u16_alloc_tight(n + 4u);
        uint16_t *raw_sw = e2e_u16_alloc_tight(n + 4u);
        uint16_t *raw_ax = e2e_u16_alloc_tight(n + 4u);
        uint16_t *raw_bk = e2e_u16_alloc_tight(n + 4u);
        E2E_CHECK(raw_in && raw_sc && raw_sw && raw_ax && raw_bk);

        uint16_t *in = raw_in + 1u;
        uint16_t *sc = raw_sc + 1u;
        uint16_t *sw = raw_sw + 1u;
        uint16_t *ax = raw_ax + 1u;
        uint16_t *bk = raw_bk + 1u;

        for (size_t i = 0u; i < n; ++i) {
            in[i] = (uint16_t)(i * 0x9E37u + 11u);
        }
        uint32_t syn = 0u;
        vida_f16_fwd_batch_scalar(in, sc, n, 77u);
        vida_f16_fwd_batch_swar(in, sw, n, 77u);
        int rc = (memcmp(sc, sw, n * sizeof(uint16_t)) != 0) ? 1 : 0;
        vida_f16_inv_batch_swar(sw, bk, n, 77u, &syn);
        if (syn != 0u || memcmp(in, bk, n * sizeof(uint16_t)) != 0) {
            rc = 1;
        }
        if (vida_avx2_compiled()) {
            if (vida_f16_fwd_batch_avx2(in, ax, n, 77u, VIDA_FLAG_SIMD_SAVED) != VIDA_OK ||
                memcmp(sc, ax, n * sizeof(uint16_t)) != 0 ||
                vida_f16_inv_batch_avx2(ax, bk, n, 77u, VIDA_FLAG_SIMD_SAVED, &syn) != VIDA_OK ||
                syn != 0u || memcmp(in, bk, n * sizeof(uint16_t)) != 0) {
                rc = 1;
            }
        }
        free(raw_in);
        free(raw_sc);
        free(raw_sw);
        free(raw_ax);
        free(raw_bk);
        E2E_CHECK_EQ_I64(rc, 0);
    }
    return 0;
}

static int t2_f11_03_batch_inplace_aliasing(void) {
    const size_t lens[6] = { 1u, 7u, 16u, 33u, 64u, 256u };
    uint16_t orig[256], ref[256], buf[256];
    for (size_t i = 0u; i < 256u; ++i) {
        orig[i] = (uint16_t)(i * 0x4321u + 5u);
    }
    for (size_t li = 0u; li < 6u; ++li) {
        size_t n = lens[li];
        uint32_t syn = 0u;
        vida_f16_fwd_batch_scalar(orig, ref, n, 36u);

        memcpy(buf, orig, n * sizeof(uint16_t));
        vida_f16_fwd_batch_scalar(buf, buf, n, 36u);
        E2E_CHECK(memcmp(buf, ref, n * sizeof(uint16_t)) == 0);
        vida_f16_inv_batch_scalar(buf, buf, n, 36u, &syn);
        E2E_CHECK_EQ_U64(syn, 0u);
        E2E_CHECK(memcmp(buf, orig, n * sizeof(uint16_t)) == 0);

        memcpy(buf, orig, n * sizeof(uint16_t));
        vida_f16_fwd_batch_swar(buf, buf, n, 36u);
        E2E_CHECK(memcmp(buf, ref, n * sizeof(uint16_t)) == 0);
        vida_f16_inv_batch_swar(buf, buf, n, 36u, &syn);
        E2E_CHECK_EQ_U64(syn, 0u);
        E2E_CHECK(memcmp(buf, orig, n * sizeof(uint16_t)) == 0);

        if (vida_avx2_compiled()) {
            memcpy(buf, orig, n * sizeof(uint16_t));
            E2E_CHECK_EQ_ERR(vida_f16_fwd_batch_avx2(buf, buf, n, 36u, VIDA_FLAG_SIMD_SAVED), VIDA_OK);
            E2E_CHECK(memcmp(buf, ref, n * sizeof(uint16_t)) == 0);
            E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(buf, buf, n, 36u, VIDA_FLAG_SIMD_SAVED, &syn), VIDA_OK);
            E2E_CHECK_EQ_U64(syn, 0u);
            E2E_CHECK(memcmp(buf, orig, n * sizeof(uint16_t)) == 0);
        }
    }
    return 0;
}

static int t2_f11_04_avx2_null_and_guard_prec(void) {
    uint16_t in[16] = { 0 }, out[16] = { 0 };
    uint32_t syn = 0x3C3Cu;

    /* n=0 without SIMD_SAVED must still return VIDA_ERR_SIMD_UNSAFE (UNSUPPORTED in the scalar stub) */
    const vida_wave_err_t guard = vida_avx2_compiled() ? VIDA_ERR_SIMD_UNSAFE : VIDA_ERR_UNSUPPORTED;
    E2E_CHECK_EQ_ERR(vida_f16_fwd_batch_avx2(in, out, 0u, 36u, VIDA_FLAG_NONE), guard);
    E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(in, out, 0u, 36u, VIDA_FLAG_NONE, &syn), guard);

    /* NULL pointers with SIMD_SAVED */
    vida_wave_err_t en1 = vida_f16_fwd_batch_avx2(NULL, out, 16u, 36u, VIDA_FLAG_SIMD_SAVED);
    vida_wave_err_t en2 = vida_f16_fwd_batch_avx2(in, NULL, 16u, 36u, VIDA_FLAG_SIMD_SAVED);
    vida_wave_err_t en3 = vida_f16_inv_batch_avx2(NULL, out, 16u, 36u, VIDA_FLAG_SIMD_SAVED, &syn);
    vida_wave_err_t en4 = vida_f16_inv_batch_avx2(in, NULL, 16u, 36u, VIDA_FLAG_SIMD_SAVED, &syn);
    if (vida_avx2_compiled()) {
        E2E_CHECK_EQ_ERR(en1, VIDA_ERR_INVAL);
        E2E_CHECK_EQ_ERR(en2, VIDA_ERR_INVAL);
        E2E_CHECK_EQ_ERR(en3, VIDA_ERR_INVAL);
        E2E_CHECK_EQ_ERR(en4, VIDA_ERR_INVAL);
    } else {
        E2E_CHECK(en1 == VIDA_ERR_UNSUPPORTED || en1 == VIDA_ERR_INVAL);
        E2E_CHECK(en2 == VIDA_ERR_UNSUPPORTED || en2 == VIDA_ERR_INVAL);
        E2E_CHECK(en3 == VIDA_ERR_UNSUPPORTED || en3 == VIDA_ERR_INVAL);
        E2E_CHECK(en4 == VIDA_ERR_UNSUPPORTED || en4 == VIDA_ERR_INVAL);
    }

    /* alu_syndrome_acc NULL-safe and pre-seeded OR-preserved across all 3 batch inv */
    vida_f16_fwd_batch_scalar(in, out, 16u, 36u);
    vida_f16_inv_batch_scalar(out, in, 16u, 36u, NULL);
    vida_f16_inv_batch_scalar(out, in, 16u, 36u, &syn);
    E2E_CHECK_EQ_U64(syn, 0x3C3Cu);
    vida_f16_inv_batch_swar(out, in, 16u, 36u, NULL);
    vida_f16_inv_batch_swar(out, in, 16u, 36u, &syn);
    E2E_CHECK_EQ_U64(syn, 0x3C3Cu);
    if (vida_avx2_compiled()) {
        E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(out, in, 16u, 36u, VIDA_FLAG_SIMD_SAVED, NULL), VIDA_OK);
        E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(out, in, 16u, 36u, VIDA_FLAG_SIMD_SAVED, &syn), VIDA_OK);
        E2E_CHECK_EQ_U64(syn, 0x3C3Cu);
    }
    return 0;
}

static int t2_f11_05_batch_zero_len_no_touch(void) {
    uint16_t in = 0x1111u, out = 0xBEEFu;
    uint32_t syn = 0x1234u;

    vida_f16_fwd_batch_scalar(&in, &out, 0u, 36u);
    E2E_CHECK_EQ_U64(out, 0xBEEFu);
    vida_f16_inv_batch_scalar(&in, &out, 0u, 36u, &syn);
    E2E_CHECK_EQ_U64(out, 0xBEEFu);
    E2E_CHECK_EQ_U64(syn, 0x1234u);

    vida_f16_fwd_batch_swar(&in, &out, 0u, 36u);
    E2E_CHECK_EQ_U64(out, 0xBEEFu);
    vida_f16_inv_batch_swar(&in, &out, 0u, 36u, &syn);
    E2E_CHECK_EQ_U64(out, 0xBEEFu);
    E2E_CHECK_EQ_U64(syn, 0x1234u);

    if (vida_avx2_compiled()) {
        E2E_CHECK_EQ_ERR(vida_f16_fwd_batch_avx2(&in, &out, 0u, 36u, VIDA_FLAG_SIMD_SAVED), VIDA_OK);
        E2E_CHECK_EQ_U64(out, 0xBEEFu);
        E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(&in, &out, 0u, 36u, VIDA_FLAG_SIMD_SAVED, &syn), VIDA_OK);
        E2E_CHECK_EQ_U64(out, 0xBEEFu);
        E2E_CHECK_EQ_U64(syn, 0x1234u);
    }
    return 0;
}

/* =========================================================================
 * F12 — BIST Multi-Fault & Unified Frame Boundary/Negative Cases (6 Tests)
 * ========================================================================= */
static int t2_f12_01_bist_multi_fault_and_swap(void) {
    uint16_t seeds[16], base[64], faulted[64];
    e2e_canary_map_t map;
    e2e_canary_make_distinct_seeds(36u, seeds);
    E2E_CHECK(e2e_canary_build_map(seeds, 36u, base, &map) == 0);

    /* 2 bits (3 and 11) in lane 5 */
    memcpy(faulted, base, sizeof(base));
    e2e_canary_inject_bitflip(faulted, &map, 5u, 3u);
    e2e_canary_inject_bitflip(faulted, &map, 5u, 11u);
    vida_wave_bist_report_t rep;
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify_blind(faulted, 36u, &rep), VIDA_ERR_BIST_DMA);
    E2E_CHECK_EQ_U64(rep.ok, 0u);
    E2E_CHECK_EQ_U64(rep.fault_lane, 5u);
    E2E_CHECK_EQ_U64(rep.fault_bit, 3u);
    E2E_CHECK_EQ_U64(rep.fault_bit_mask, (uint16_t)((1u << 3u) | (1u << 11u)));

    /* 2 lanes (2 and 13) */
    memcpy(faulted, base, sizeof(base));
    e2e_canary_inject_bitflip(faulted, &map, 2u, 7u);
    e2e_canary_inject_bitflip(faulted, &map, 13u, 14u);
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify_blind(faulted, 36u, &rep), VIDA_ERR_BIST_DMA);
    E2E_CHECK_EQ_U64(rep.fault_lane, 2u);
    E2E_CHECK_EQ_U64(rep.dma_canary_mask, (uint16_t)((1u << 2u) | (1u << 13u)));

    /* All 16 lanes */
    memcpy(faulted, base, sizeof(base));
    for (uint8_t l = 0u; l < 16u; ++l) {
        e2e_canary_inject_bitflip(faulted, &map, l, (uint8_t)(l & 15u));
    }
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify_blind(faulted, 36u, &rep), VIDA_ERR_BIST_DMA);
    E2E_CHECK_EQ_U64(rep.dma_canary_mask, 0xFFFFu);
    E2E_CHECK_EQ_U64(rep.fault_lane, 0u);

    /* Full bitwise inversion (~canary) swaps Pair A <-> Pair B: caught by seeded verify */
    for (size_t i = 0u; i < 64u; ++i) {
        faulted[i] = (uint16_t)(~base[i]);
    }
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify(faulted, seeds, 36u, &rep), VIDA_ERR_BIST_DMA);
    E2E_CHECK_EQ_U64(rep.ok, 0u);
    E2E_CHECK_EQ_U64(rep.dma_canary_mask, 0xFFFFu);
    return 0;
}

static int t2_f12_02_bist_null_args(void) {
    uint16_t seeds[16] = { 0 }, canary[64] = { 0 };
    vida_wave_bist_report_t rep;

    E2E_CHECK_EQ_ERR(vida_bist_canary_verify(NULL, seeds, 36u, &rep), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify(canary, NULL, 36u, &rep), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify(canary, seeds, 36u, NULL), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify_blind(NULL, 36u, &rep), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify_blind(canary, 36u, NULL), VIDA_ERR_INVAL);

    vida_bist_canary_emit(NULL, 36u, canary);
    vida_bist_canary_emit(seeds, 36u, NULL);
    return 0;
}

static int t2_f12_03_unified_encode_inval_matrix(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);

    int16_t p16[32] = { 0 };
    int32_t p32[32] = { 0 };
    uint16_t wire[512];
    size_t wlen = 0u;

    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(NULL, p16, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, NULL, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, p16, 8u, NULL, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, p16, 8u, wire, 512u, NULL), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, p16, 0u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, p16, 257u, wire, 512u, &wlen), VIDA_ERR_INVAL);

    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(NULL, p32, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, NULL, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, p32, 8u, NULL, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, p32, 8u, wire, 512u, NULL), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, p32, 0u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, p32, 257u, wire, 512u, &wlen), VIDA_ERR_INVAL);

    /* Out-of-range 16b sample via i32 */
    p32[0] = 32768;
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, p32, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    p32[0] = 0;

    /* Invalid predictor_mode */
    const uint8_t bad_pm[4] = { 8u, 9u, 128u, 254u };
    for (size_t i = 0u; i < 4u; ++i) {
        ctx->predictor_mode = bad_pm[i];
        E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, p16, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    }

    /* i16 API called on 24b & 32b ctx */
    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 24u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, p16, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    p32[0] = 8388608;
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, p32, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);
    p32[0] = -8388609;
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i32(ctx, p32, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);

    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 32u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(ctx, p16, 8u, wire, 512u, &wlen), VIDA_ERR_INVAL);

    e2e_ctx_free(ctx);
    return 0;
}

static int t2_f12_04_unified_encode_nospc_asan(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);

    int32_t s32[64 * 2];
    int16_t s16[64 * 2];
    uint16_t full[2048];
    uint64_t rng = 8080u;
    e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 2u, 64u, 16u, 0u, &rng);
    e2e_i32_to_i16(s32, s16, 128u);

    /* Test both i16 and i32 paths */
    for (int mode = 0; mode < 2; ++mode) {
        E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 5u), VIDA_OK);
        size_t req = 0u;
        vida_wave_err_t e0 = (mode == 0)
            ? vida_wave_encode_frame_i16(ctx, s16, 64u, full, 2048u, &req)
            : vida_wave_encode_frame_i32(ctx, s32, 64u, full, 2048u, &req);
        if (e0 != VIDA_OK || req < 65u) {
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("measure encode failed mode=%d req=%zu", mode, req);
        }

        E2E_CHECK_EQ_ERR(vida_wave_reset(ctx), VIDA_OK);
        const size_t probes[] = { 0u, 1u, 2u, 16u, 63u, 64u, req / 2u, req - 2u, req - 1u };
        for (size_t pi = 0u; pi < sizeof(probes) / sizeof(probes[0]); ++pi) {
            size_t cap = probes[pi];
            if (cap >= req) {
                continue;
            }
            uint16_t sentinel = 0xBEEFu;
            uint16_t *buf = (cap == 0u) ? &sentinel : e2e_u16_alloc_tight(cap);
            E2E_CHECK(buf != NULL);
            size_t wr = 0u;
            uint32_t fid_before = ctx->frame_id;
            vida_wave_err_t err = (mode == 0)
                ? vida_wave_encode_frame_i16(ctx, s16, 64u, buf, cap, &wr)
                : vida_wave_encode_frame_i32(ctx, s32, 64u, buf, cap, &wr);
            bool ok = (err == VIDA_ERR_NOSPC && ctx->frame_id == fid_before &&
                       (cap > 0u || sentinel == 0xBEEFu));
            if (cap > 0u) {
                free(buf);
            }
            if (!ok) {
                e2e_ctx_free(ctx);
                E2E_FAIL_MSG("NOSPC failed mode=%d cap=%zu req=%zu err=%d", mode, cap, req, (int)err);
            }
        }

        /* Exact cap == req succeeds and increments frame_id by 1 */
        uint16_t *exact = e2e_u16_alloc_tight(req);
        E2E_CHECK(exact != NULL);
        size_t wr = 0u;
        vida_wave_err_t ex = (mode == 0)
            ? vida_wave_encode_frame_i16(ctx, s16, 64u, exact, req, &wr)
            : vida_wave_encode_frame_i32(ctx, s32, 64u, exact, req, &wr);
        bool match = (ex == VIDA_OK && wr == req && ctx->frame_id == 1u &&
                      memcmp(exact, full, req * sizeof(uint16_t)) == 0);
        free(exact);
        if (!match) {
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("exact cap=%zu failed mode=%d", req, mode);
        }
    }

    e2e_ctx_free(ctx);
    return 0;
}

static int t2_f12_05_unified_decode_trunc_nospc_null(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    int32_t s32[64 * 2], out32[64 * 2];
    int16_t s16[64 * 2], out16[64 * 2];
    uint16_t wire[2048];
    uint64_t rng = 9191u;
    e2e_gen_signal_i32(E2E_SIG_CHIRP, s32, 2u, 64u, 16u, 0u, &rng);
    e2e_i32_to_i16(s32, s16, 128u);

    size_t wlen = 0u, ofr = 0u;
    vida_wave_bist_report_t bist;
    E2E_CHECK_EQ_ERR(vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_encode_frame_i16(enc, s16, 64u, wire, 2048u, &wlen), VIDA_OK);

    /* Truncated tight heap buffers */
    const size_t tlens[] = { 0u, 1u, 4u, 63u, wlen - 1u };
    for (size_t i = 0u; i < sizeof(tlens) / sizeof(tlens[0]); ++i) {
        size_t len = tlens[i];
        if (len >= wlen) { continue; }
        E2E_CHECK_EQ_ERR(vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
        uint16_t *tight = e2e_u16_alloc_tight(len);
        E2E_CHECK(tight != NULL);
        if (len > 0u) { memcpy(tight, wire, len * sizeof(uint16_t)); }
        vida_wave_err_t e = vida_wave_decode_frame_i16(dec, tight, len, out16, 64u, &ofr, &bist);
        free(tight);
        if (e == VIDA_OK) {
            e2e_ctx_free(enc);
            e2e_ctx_free(dec);
            E2E_FAIL_MSG("truncated decode len=%zu unexpectedly returned VIDA_OK", len);
        }
    }

    /* max_frames < encoded_frames on exact tight output buffer -> VIDA_ERR_NOSPC */
    {
        E2E_CHECK_EQ_ERR(vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
        int16_t *small_out = e2e_i16_alloc_tight(63u * 2u);
        E2E_CHECK(small_out != NULL);
        vida_wave_err_t e = vida_wave_decode_frame_i16(dec, wire, wlen, small_out, 63u, &ofr, &bist);
        free(small_out);
        if (e != VIDA_ERR_NOSPC) {
            e2e_ctx_free(enc);
            e2e_ctx_free(dec);
            E2E_FAIL_MSG("expected VIDA_ERR_NOSPC on max_frames=63, got %d", (int)e);
        }
    }

    /* NULL args & i16 on 24b/32b ctx */
    E2E_CHECK_EQ_ERR(vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_decode_frame_i16(NULL, wire, wlen, out16, 64u, &ofr, &bist), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_decode_frame_i16(dec, NULL, wlen, out16, 64u, &ofr, &bist), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_decode_frame_i16(dec, wire, wlen, NULL, 64u, &ofr, &bist), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_decode_frame_i16(dec, wire, wlen, out16, 64u, NULL, &bist), VIDA_ERR_INVAL);

    /* bist_out == NULL must be safe (accept VIDA_OK with last_bist.ok==1 or VIDA_ERR_INVAL) */
    E2E_CHECK_EQ_ERR(vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    vida_wave_err_t eb_null = vida_wave_decode_frame_i16(dec, wire, wlen, out16, 64u, &ofr, NULL);
    E2E_CHECK((eb_null == VIDA_OK && dec->last_bist.ok == 1u) || eb_null == VIDA_ERR_INVAL);

    /* decode_i16 on 24b / 32b ctx */
    E2E_CHECK_EQ_ERR(vida_wave_init(dec, 2u, 24u, VIDA_FLAG_NONE, 1u), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_wave_decode_frame_i16(dec, wire, wlen, out16, 64u, &ofr, &bist), VIDA_ERR_INVAL);
    E2E_CHECK_EQ_ERR(vida_wave_decode_frame_i32(NULL, wire, wlen, out32, 64u, &ofr, &bist), VIDA_ERR_INVAL);

    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return 0;
}

static int t2_f12_06_min_max_frames_and_cross_api(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    const size_t flens[2] = { 1u, 256u };
    const uint8_t chs[2] = { 1u, 16u };
    const uint8_t depths[3] = { 16u, 24u, 32u };
    int32_t *in32 = e2e_i32_alloc_tight(256u * 16u);
    int32_t *out32 = e2e_i32_alloc_tight(256u * 16u);
    int16_t *in16 = e2e_i16_alloc_tight(256u * 16u);
    int16_t *out16 = e2e_i16_alloc_tight(256u * 16u);
    uint16_t *wire = e2e_u16_alloc_tight(32768u);
    E2E_CHECK(in32 && out32 && in16 && out16 && wire);

    uint64_t rng = 6060u;
    int rc = 0;

    for (size_t fi = 0u; fi < 2u && rc == 0; ++fi) {
        for (size_t ci = 0u; ci < 2u && rc == 0; ++ci) {
            for (size_t di = 0u; di < 3u && rc == 0; ++di) {
                size_t f = flens[fi];
                uint8_t c = chs[ci];
                uint8_t b = depths[di];
                e2e_gen_signal_i32(E2E_SIG_PHASE_OPP, in32, c, f, b, 0u, &rng);
                if (vida_wave_init(enc, c, b, VIDA_FLAG_NONE, 11u) != VIDA_OK ||
                    vida_wave_init(dec, c, b, VIDA_FLAG_NONE, 11u) != VIDA_OK) {
                    rc = 1;
                    break;
                }
                size_t wlen = 0u, ofr = 0u;
                vida_wave_bist_report_t bist;
                if (vida_wave_encode_frame_i32(enc, in32, f, wire, 32768u, &wlen) != VIDA_OK ||
                    vida_wave_decode_frame_i32(dec, wire, wlen, out32, f, &ofr, &bist) != VIDA_OK ||
                    ofr != f || bist.ok != 1u ||
                    memcmp(in32, out32, f * (size_t)c * sizeof(int32_t)) != 0) {
                    rc = 1;
                }
            }
        }
    }

    /* Cross-API 16-bit: encode_i16 -> decode_i32 AND encode_i32 -> decode_i16 */
    if (rc == 0) {
        e2e_gen_signal_i32(E2E_SIG_SINE_1K, in32, 2u, 128u, 16u, 0u, &rng);
        e2e_i32_to_i16(in32, in16, 256u);
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;

        if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 19u) != VIDA_OK ||
            vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 19u) != VIDA_OK ||
            vida_wave_encode_frame_i16(enc, in16, 128u, wire, 32768u, &wlen) != VIDA_OK ||
            vida_wave_decode_frame_i32(dec, wire, wlen, out32, 128u, &ofr, &bist) != VIDA_OK ||
            ofr != 128u || bist.ok != 1u ||
            memcmp(in32, out32, 256u * sizeof(int32_t)) != 0) {
            rc = 1;
        }
        if (rc == 0) {
            if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 19u) != VIDA_OK ||
                vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 19u) != VIDA_OK ||
                vida_wave_encode_frame_i32(enc, in32, 128u, wire, 32768u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec, wire, wlen, out16, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u ||
                memcmp(in16, out16, 256u * sizeof(int16_t)) != 0) {
                rc = 1;
            }
        }
    }

    free(in32);
    free(out32);
    free(in16);
    free(out16);
    free(wire);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

int main(void) {
    const e2e_case_t cases[] = {
        /* F05 (6) */
        { "T2_F05_01", "F05", "init_and_reset_invalid_args", t2_f05_01_init_reset_invalid },
        { "T2_F05_02", "F05", "dma_bind_invalid_args", t2_f05_02_dma_bind_invalid },
        { "T2_F05_03", "F05", "dma_rw_unbound_and_null", t2_f05_03_dma_rw_unbound_null },
        { "T2_F05_04", "F05", "dma_exact_capacity_and_overflow_atomic", t2_f05_04_dma_exact_cap_overflow },
        { "T2_F05_05", "F05", "dma_underflow_and_zero_len", t2_f05_05_dma_underflow_and_zero },
        { "T2_F05_06", "F05", "dma_size_t_overflow_write", t2_f05_06_dma_size_t_overflow },
        /* F06 (6) */
        { "T2_F06_01", "F06", "lifting_16b_extreme_rails", t2_f06_01_16b_extreme_rails },
        { "T2_F06_02", "F06", "lifting_24b_exact_signed_limits", t2_f06_02_24b_exact_limits },
        { "T2_F06_03", "F06", "lifting_out_of_range_16b_24b_inval", t2_f06_03_out_of_range_inval },
        { "T2_F06_04", "F06", "lifting_32b_int32_min_max_rails", t2_f06_04_32b_int32_min_max },
        { "T2_F06_05", "F06", "lifting_odd_channels_min_max_frames", t2_f06_05_odd_ch_min_max_frames },
        { "T2_F06_06", "F06", "lifting_null_inval_and_inv_overflow", t2_f06_06_null_inval_and_inv_overflow },
        /* F07 (6) */
        { "T2_F07_01", "F07", "q15_trunc_zero_int64_extremes", t2_f07_01_q15_int64_extremes },
        { "T2_F07_02", "F07", "lpc_invalid_preset_and_null_args", t2_f07_02_lpc_invalid_args },
        { "T2_F07_03", "F07", "lpc_p3_diff4_37bit_extreme_residual", t2_f07_03_p3_diff4_37bit_residual },
        { "T2_F07_04", "F07", "lpc_short_blocks_n1_to_n5_extreme_hist", t2_f07_04_lpc_short_blocks_extreme_hist },
        { "T2_F07_05", "F07", "q15_p6a_full_grid_p4_p6_p7", t2_f07_05_p6a_full_grid_p4_p6_p7 },
        { "T2_F07_06", "F07", "q15_p6a_full_grid_p5_93537", t2_f07_06_p6a_full_grid_p5_93537 },
        /* F08 (6) */
        { "T2_F08_01", "F08", "zigzag32_int32_min_max_ub_free", t2_f08_01_zigzag32_extremes },
        { "T2_F08_02", "F08", "zigzag64_int64_min_max_and_pow2", t2_f08_02_zigzag64_extremes },
        { "T2_F08_03", "F08", "clz64_corner_bit_patterns", t2_f08_03_clz64_corners },
        { "T2_F08_04", "F08", "rice_64bit_escape_extreme_residuals", t2_f08_04_rice_64b_escape },
        { "T2_F08_05", "F08", "rice_exact_nospc_and_trunc_asan", t2_f08_05_rice_exact_nospc_asan },
        { "T2_F08_06", "F08", "rice_subblock_lengths_and_inval", t2_f08_06_rice_lengths_and_inval },
        /* F09 (5) */
        { "T2_F09_01", "F09", "dither_extreme_seeds_no_fixed_point", t2_f09_01_extreme_seeds },
        { "T2_F09_02", "F09", "dither_tpdf_amp_zero_and_large_ub", t2_f09_02_tpdf_amp_boundaries },
        { "T2_F09_03", "F09", "dither_null_pointer_safety", t2_f09_03_dither_null_safety },
        { "T2_F09_04", "F09", "dither_tpdf_long_horizon_262144", t2_f09_04_tpdf_long_horizon_262144 },
        { "T2_F09_05", "F09", "hybrid_dither_rails_and_zero_bits", t2_f09_05_hybrid_dither_rails },
        /* F10 (6) */
        { "T2_F10_01", "F10", "f16_extreme_c_0_and_65535_exhaustive", t2_f10_01_f16_extreme_c },
        { "T2_F10_02", "F10", "f32_extreme_inputs_and_c_corners", t2_f10_02_f32_extremes },
        { "T2_F10_03", "F10", "f16_f32_syndrome_null_and_or_acc", t2_f10_03_syndrome_null_and_or },
        { "T2_F10_04", "F10", "frame_id_u16_c_wraparound", t2_f10_04_frame_id_u16_wraparound },
        { "T2_F10_05", "F10", "white_noise_incompressible_ref", t2_f10_05_white_noise_incompressible },
        { "T2_F10_06", "F10", "f16_analytic_formula_corners", t2_f10_06_f16_analytic_formula },
        /* F11 (5) */
        { "T2_F11_01", "F11", "batch_tails_0_to_65_tight_asan", t2_f11_01_batch_tails_tight_asan },
        { "T2_F11_02", "F11", "batch_unaligned_u16_pointers", t2_f11_02_batch_unaligned_ptrs },
        { "T2_F11_03", "F11", "batch_inplace_aliasing", t2_f11_03_batch_inplace_aliasing },
        { "T2_F11_04", "F11", "avx2_null_and_guard_precedence", t2_f11_04_avx2_null_and_guard_prec },
        { "T2_F11_05", "F11", "batch_zero_len_no_touch", t2_f11_05_batch_zero_len_no_touch },
        /* F12 (6) */
        { "T2_F12_01", "F12", "bist_multi_bit_multi_lane_and_swap", t2_f12_01_bist_multi_fault_and_swap },
        { "T2_F12_02", "F12", "bist_canary_null_args", t2_f12_02_bist_null_args },
        { "T2_F12_03", "F12", "unified_encode_inval_matrix", t2_f12_03_unified_encode_inval_matrix },
        { "T2_F12_04", "F12", "unified_encode_nospc_asan_no_advance", t2_f12_04_unified_encode_nospc_asan },
        { "T2_F12_05", "F12", "unified_decode_trunc_nospc_null", t2_f12_05_unified_decode_trunc_nospc_null },
        { "T2_F12_06", "F12", "unified_min_max_frames_and_cross_api", t2_f12_06_min_max_frames_and_cross_api }
    };
    return e2e_run_suite(2, cases, sizeof(cases) / sizeof(cases[0]));
}
