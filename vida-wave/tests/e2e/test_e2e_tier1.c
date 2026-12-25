#include "e2e_common.h"

/* =========================================================================
 * F05 — Freestanding C11 Kernel Context & DMA Lifecycle (5 Tests)
 * ========================================================================= */
static int t1_f05_01_ctx_abi(void) {
    E2E_CHECK_EQ_U64(VIDA_WAVE_VERSION_MAJOR, 1u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_VERSION_MINOR, 0u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_VERSION_PATCH, 0u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_MAX_CHANNELS, 16u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_MAX_LPC_ORDER, 4u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_SUBBLOCK_SIZE, 64u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_FRAME_SAMPLES, 256u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_CANARY_LANES, 16u);
    E2E_CHECK_EQ_U64(VIDA_WAVE_BASE_C, 36u);
    E2E_CHECK_EQ_U64(_Alignof(struct vida_wave_ctx), 64u);
    E2E_CHECK_EQ_U64(sizeof(struct vida_wave_ctx) % 64u, 0u);
    E2E_CHECK(sizeof(struct vida_wave_ctx) <= 65536u);

    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    E2E_CHECK_EQ_U64(((uintptr_t)ctx) & 63u, 0u);
    e2e_ctx_free(ctx);

    E2E_SET_DETAIL("alignof=64 sizeof=%zu", sizeof(struct vida_wave_ctx));
    return 0;
}

static int t1_f05_02_ctx_init_valid(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);

    const uint8_t chs[3] = { 1u, 2u, 16u };
    const uint8_t bps[3] = { 16u, 24u, 32u };
    const uint32_t flg[3] = { VIDA_FLAG_NONE, VIDA_FLAG_HYBRID_DITHER, VIDA_FLAG_SIMD_SAVED };

    for (size_t i = 0u; i < 3u; ++i) {
        vida_wave_err_t err = vida_wave_init(ctx, chs[i], bps[i], flg[i], 0x12345678ULL + i);
        if (err != VIDA_OK) {
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("vida_wave_init failed for cfg %zu: err=%d", i, (int)err);
        }
        if (ctx->frame_id != 0u || ctx->channels != chs[i] ||
            ctx->bits_per_sample != bps[i] || ctx->flags != flg[i]) {
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("ctx fields mismatch after init cfg %zu", i);
        }
        for (size_t c = 0u; c < VIDA_WAVE_MAX_CHANNELS; ++c) {
            for (size_t k = 0u; k < VIDA_WAVE_MAX_LPC_ORDER; ++k) {
                if (ctx->lpc_hist[c][k] != 0) {
                    e2e_ctx_free(ctx);
                    E2E_FAIL_MSG("lpc_hist not zeroed after init");
                }
            }
        }
    }

    e2e_ctx_free(ctx);
    return 0;
}

static int t1_f05_03_ctx_reset(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    E2E_CHECK_EQ_ERR(vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 0xCAFEBABEULL), VIDA_OK);

    int32_t pcm32[256 * 2];
    int16_t pcm16[256 * 2];
    uint16_t f0_orig[2048];
    uint16_t f0_after[2048];
    uint16_t tmp[2048];
    size_t len0 = 0u, len_tmp = 0u, len_after = 0u;
    uint64_t rng = 42u;
    e2e_gen_signal_i32(E2E_SIG_SINE_1K, pcm32, 2u, 256u, 16u, 0u, &rng);
    e2e_i32_to_i16(pcm32, pcm16, 512u);

    if (vida_wave_encode_frame_i16(ctx, pcm16, 256u, f0_orig, 2048u, &len0) != VIDA_OK ||
        vida_wave_encode_frame_i16(ctx, pcm16, 256u, tmp, 2048u, &len_tmp) != VIDA_OK ||
        vida_wave_encode_frame_i16(ctx, pcm16, 256u, tmp, 2048u, &len_tmp) != VIDA_OK) {
        e2e_ctx_free(ctx);
        E2E_FAIL_MSG("failed to encode 3 frames before reset");
    }
    if (ctx->frame_id != 3u) {
        uint32_t got_fid = ctx->frame_id;
        e2e_ctx_free(ctx);
        E2E_FAIL_MSG("expected frame_id==3, got %u", got_fid);
    }

    vida_wave_err_t rerr = vida_wave_reset(ctx);
    if (rerr != VIDA_OK || ctx->frame_id != 0u ||
        ctx->channels != 2u || ctx->bits_per_sample != 16u) {
        e2e_ctx_free(ctx);
        E2E_FAIL_MSG("vida_wave_reset did not restore clean state");
    }
    for (size_t c = 0u; c < 2u; ++c) {
        for (size_t k = 0u; k < VIDA_WAVE_MAX_LPC_ORDER; ++k) {
            if (ctx->lpc_hist[c][k] != 0) {
                e2e_ctx_free(ctx);
                E2E_FAIL_MSG("lpc_hist non-zero after reset");
            }
        }
    }

    if (vida_wave_encode_frame_i16(ctx, pcm16, 256u, f0_after, 2048u, &len_after) != VIDA_OK) {
        e2e_ctx_free(ctx);
        E2E_FAIL_MSG("encode after reset failed");
    }
    e2e_ctx_free(ctx);

    E2E_CHECK_EQ_U64(len_after, len0);
    E2E_CHECK(memcmp(f0_orig, f0_after, len0 * sizeof(uint16_t)) == 0);
    return 0;
}

static int t1_f05_04_dma_linear(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    uint16_t *ring = e2e_u16_alloc_tight(512u);
    E2E_CHECK(ring != NULL);

    uint16_t src[256];
    uint16_t dst[256];
    for (size_t i = 0u; i < 256u; ++i) {
        src[i] = (uint16_t)(i * 0x0103u + 7u);
        dst[i] = 0u;
    }

    vida_wave_err_t e1 = vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 1u);
    vida_wave_err_t e2 = vida_wave_dma_bind(ctx, ring, 512u);
    vida_wave_err_t e3 = vida_wave_dma_write(ctx, src, 256u);
    size_t cnt_after_write = ctx->dma_ring.count;
    vida_wave_err_t e4 = vida_wave_dma_read(ctx, dst, 256u);
    size_t cnt_after_read = ctx->dma_ring.count;

    free(ring);
    e2e_ctx_free(ctx);

    E2E_CHECK_EQ_ERR(e1, VIDA_OK);
    E2E_CHECK_EQ_ERR(e2, VIDA_OK);
    E2E_CHECK_EQ_ERR(e3, VIDA_OK);
    E2E_CHECK_EQ_U64(cnt_after_write, 256u);
    E2E_CHECK_EQ_ERR(e4, VIDA_OK);
    E2E_CHECK_EQ_U64(cnt_after_read, 0u);
    E2E_CHECK(memcmp(src, dst, sizeof(src)) == 0);
    return 0;
}

static int t1_f05_05_dma_wraparound(void) {
    struct vida_wave_ctx *ctx = e2e_ctx_alloc();
    E2E_CHECK(ctx != NULL);
    uint16_t *ring = e2e_u16_alloc_tight(64u);
    E2E_CHECK(ring != NULL);

    if (vida_wave_init(ctx, 2u, 16u, VIDA_FLAG_NONE, 9u) != VIDA_OK ||
        vida_wave_dma_bind(ctx, ring, 64u) != VIDA_OK) {
        free(ring);
        e2e_ctx_free(ctx);
        E2E_FAIL_MSG("dma bind failed");
    }

    const size_t chunks[3] = { 17u, 23u, 31u };
    uint16_t wseq = 1u;
    uint16_t rseq = 1u;
    uint16_t buf[32];

    for (size_t cycle = 0u; cycle < 50u; ++cycle) {
        size_t n = chunks[cycle % 3u];
        for (size_t i = 0u; i < n; ++i) {
            buf[i] = wseq++;
        }
        if (vida_wave_dma_write(ctx, buf, n) != VIDA_OK) {
            free(ring);
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("dma_write failed at cycle %zu", cycle);
        }
        memset(buf, 0, sizeof(buf));
        if (vida_wave_dma_read(ctx, buf, n) != VIDA_OK) {
            free(ring);
            e2e_ctx_free(ctx);
            E2E_FAIL_MSG("dma_read failed at cycle %zu", cycle);
        }
        for (size_t i = 0u; i < n; ++i) {
            if (buf[i] != rseq++) {
                free(ring);
                e2e_ctx_free(ctx);
                E2E_FAIL_MSG("FIFO mismatch at cycle %zu idx %zu", cycle, i);
            }
        }
    }

    size_t rem = ctx->dma_ring.count;
    free(ring);
    e2e_ctx_free(ctx);
    E2E_CHECK_EQ_U64(rem, 0u);
    return 0;
}

/* =========================================================================
 * F06 — Multichannel Reversible Integer Lifting (5 Tests)
 * ========================================================================= */
static int t1_f06_01_mono_passthrough(void) {
    int32_t in[128], out[128];
    int64_t planar[128];
    uint64_t rng = 101u;
    e2e_gen_signal_i32(E2E_SIG_SINE_1K, in, 1u, 128u, 16u, 0u, &rng);

    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(in, planar, 1u, 128u, 16u), VIDA_OK);
    for (size_t i = 0u; i < 128u; ++i) {
        E2E_CHECK_EQ_I64(planar[i], (int64_t)in[i]);
    }
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(planar, out, 1u, 128u, 16u), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

static int t1_f06_02_stereo_mid_side(void) {
    const int32_t in[8] = { 100, 100, 100, -100, 32767, -32768, -1, 0 };
    int64_t planar[8];
    int32_t out[8];

    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(in, planar, 2u, 4u, 16u), VIDA_OK);
    bool mid_first = true;
    for (size_t t = 0u; t < 4u; ++t) {
        int64_t l = (int64_t)in[2u * t];
        int64_t r = (int64_t)in[2u * t + 1u];
        int64_t side = l - r;
        int64_t mid = r + (side >> 1);
        int64_t p0 = planar[t];
        int64_t p1 = planar[4u + t];
        if (t == 0u) {
            mid_first = (p0 == mid && p1 == side);
        }
        if (mid_first) {
            E2E_CHECK_EQ_I64(p0, mid);
            E2E_CHECK_EQ_I64(p1, side);
        } else {
            E2E_CHECK_EQ_I64(p0, side);
            E2E_CHECK_EQ_I64(p1, mid);
        }
    }
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(planar, out, 2u, 4u, 16u), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

static int t1_f06_03_odd_channels_24b(void) {
    const uint8_t chs[2] = { 3u, 5u };
    for (size_t k = 0u; k < 2u; ++k) {
        uint8_t c = chs[k];
        size_t frames = 64u;
        int32_t *in = e2e_i32_alloc_tight(frames * (size_t)c);
        int32_t *out = e2e_i32_alloc_tight(frames * (size_t)c);
        int64_t *planar = e2e_i64_alloc_tight(frames * (size_t)c);
        E2E_CHECK(in != NULL && out != NULL && planar != NULL);

        uint64_t rng = 300u + k;
        e2e_gen_signal_i32(E2E_SIG_CHIRP, in, c, frames, 24u, 0u, &rng);

        vida_wave_err_t ef = vida_lifting_fwd_i32(in, planar, c, frames, 24u);
        vida_wave_err_t ei = vida_lifting_inv_i32(planar, out, c, frames, 24u);
        bool odd_ok = true;
        for (size_t t = 0u; t < frames; ++t) {
            if (planar[(size_t)(c - 1u) * frames + t] != (int64_t)in[t * (size_t)c + (size_t)(c - 1u)]) {
                odd_ok = false;
                break;
            }
        }
        bool eq = (memcmp(in, out, frames * (size_t)c * sizeof(int32_t)) == 0);
        free(in);
        free(out);
        free(planar);

        E2E_CHECK_EQ_ERR(ef, VIDA_OK);
        E2E_CHECK_EQ_ERR(ei, VIDA_OK);
        E2E_CHECK(odd_ok);
        E2E_CHECK(eq);
    }
    return 0;
}

static int t1_f06_04_all_channels_1_to_16(void) {
    const uint8_t depths[3] = { 16u, 24u, 32u };
    uint64_t rng = 777u;
    for (uint8_t c = 1u; c <= VIDA_WAVE_MAX_CHANNELS; ++c) {
        for (size_t di = 0u; di < 3u; ++di) {
            uint8_t bits = depths[di];
            size_t frames = 64u;
            int32_t *in = e2e_i32_alloc_tight(frames * (size_t)c);
            int32_t *out = e2e_i32_alloc_tight(frames * (size_t)c);
            int64_t *planar = e2e_i64_alloc_tight(frames * (size_t)c);
            E2E_CHECK(in != NULL && out != NULL && planar != NULL);

            e2e_gen_signal_i32(((c + di) & 1u) ? E2E_SIG_WHITE_NOISE : E2E_SIG_SINE_1K,
                               in, c, frames, bits, 0u, &rng);
            vida_wave_err_t ef = vida_lifting_fwd_i32(in, planar, c, frames, bits);
            vida_wave_err_t ei = vida_lifting_inv_i32(planar, out, c, frames, bits);
            bool eq = (memcmp(in, out, frames * (size_t)c * sizeof(int32_t)) == 0);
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

static int t1_f06_05_32b_33b_side(void) {
    const int32_t in[4] = { INT32_MAX, INT32_MIN, INT32_MIN, INT32_MAX };
    int64_t planar[4];
    int32_t out[4];

    E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(in, planar, 2u, 2u, 32u), VIDA_OK);
    bool mid_first = (planar[0] == -1LL && planar[2] == 4294967295LL);
    if (mid_first) {
        E2E_CHECK_EQ_I64(planar[0], -1LL);
        E2E_CHECK_EQ_I64(planar[2], 4294967295LL);
        E2E_CHECK_EQ_I64(planar[1], -1LL);
        E2E_CHECK_EQ_I64(planar[3], -4294967295LL);
    } else {
        E2E_CHECK_EQ_I64(planar[0], 4294967295LL);
        E2E_CHECK_EQ_I64(planar[2], -1LL);
        E2E_CHECK_EQ_I64(planar[1], -4294967295LL);
        E2E_CHECK_EQ_I64(planar[3], -1LL);
    }
    E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(planar, out, 2u, 2u, 32u), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

/* =========================================================================
 * F07 — Limit-Cycle-Free Q15 Integer LPC + Diff 1/2/4 (6 Tests)
 * ========================================================================= */
static int t1_f07_01_q15_trunc_zero(void) {
    const int64_t vals[] = {
        0LL, 1LL, -1LL, 16384LL, -16384LL, 32767LL, -32767LL,
        32768LL, -32768LL, 65535LL, -65535LL, 65536LL, -65536LL,
        1000000LL, -1000000LL
    };
    for (size_t i = 0u; i < sizeof(vals) / sizeof(vals[0]); ++i) {
        int64_t x = vals[i];
        E2E_CHECK_EQ_I64(vida_q15_trunc_zero(x), x / 32768LL);
        E2E_CHECK_EQ_I64(vida_q15_trunc_zero(-x), -vida_q15_trunc_zero(x));
    }
    return 0;
}

static int t1_f07_02_lpc_preset_bank(void) {
    const int32_t exp_c[8][4] = {
        { 0, 0, 0, 0 },
        { 32768, 0, 0, 0 },
        { 65536, -32768, 0, 0 },
        { 131072, -196608, 131072, -32768 },
        { 31744, 0, 0, 0 },
        { 16384, 8192, 4096, 2048 },
        { 61727, -29573, 0, 0 },
        { 64845, -32637, 0, 0 }
    };
    const uint8_t exp_ord[8] = { 0u, 1u, 2u, 4u, 1u, 4u, 2u, 2u };

    for (uint8_t id = 0u; id < 8u; ++id) {
        int32_t coef[4] = { -1, -1, -1, -1 };
        uint8_t ord = 99u;
        vida_lpc_get_preset(id, coef, &ord);
        E2E_CHECK_EQ_U64(ord, exp_ord[id]);
        for (size_t k = 0u; k < 4u; ++k) {
            E2E_CHECK_EQ_I64(coef[k], exp_c[id][k]);
        }
    }
    return 0;
}

static int t1_f07_03_lpc_diff_polynomials(void) {
    int64_t in[64], res[64], out[64];
    int64_t h1[4], h2[4];

    /* P0: res == in */
    for (size_t i = 0u; i < 64u; ++i) {
        in[i] = (int64_t)(i * 7u) - 100LL;
    }
    memset(h1, 0, sizeof(h1));
    memset(h2, 0, sizeof(h2));
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 64u, VIDA_PRED_P0_ZERO, h1), VIDA_OK);
    E2E_CHECK(memcmp(in, res, sizeof(in)) == 0);
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, 64u, VIDA_PRED_P0_ZERO, h2), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);

    /* P1: constant signal -> res[n] == 0 for n >= 1 */
    for (size_t i = 0u; i < 64u; ++i) {
        in[i] = 12345LL;
    }
    memset(h1, 0, sizeof(h1));
    memset(h2, 0, sizeof(h2));
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 64u, VIDA_PRED_P1_DIFF1, h1), VIDA_OK);
    for (size_t i = 1u; i < 64u; ++i) {
        E2E_CHECK_EQ_I64(res[i], 0LL);
    }
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, 64u, VIDA_PRED_P1_DIFF1, h2), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);

    /* P2: linear ramp -> res[n] == 0 for n >= 2 */
    for (size_t i = 0u; i < 64u; ++i) {
        in[i] = (int64_t)i * 37LL - 500LL;
    }
    memset(h1, 0, sizeof(h1));
    memset(h2, 0, sizeof(h2));
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 64u, VIDA_PRED_P2_DIFF2, h1), VIDA_OK);
    for (size_t i = 2u; i < 64u; ++i) {
        E2E_CHECK_EQ_I64(res[i], 0LL);
    }
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, 64u, VIDA_PRED_P2_DIFF2, h2), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);

    /* P3: cubic n^3 -> res[n] == 0 for n >= 4 */
    for (size_t i = 0u; i < 64u; ++i) {
        int64_t x = (int64_t)i;
        in[i] = x * x * x - 4LL * x * x + 9LL * x - 11LL;
    }
    memset(h1, 0, sizeof(h1));
    memset(h2, 0, sizeof(h2));
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 64u, VIDA_PRED_P3_DIFF4, h1), VIDA_OK);
    for (size_t i = 4u; i < 64u; ++i) {
        E2E_CHECK_EQ_I64(res[i], 0LL);
    }
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, 64u, VIDA_PRED_P3_DIFF4, h2), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
    return 0;
}

static int t1_f07_04_lpc_ar_roundtrip(void) {
    const uint8_t presets[4] = {
        VIDA_PRED_P4_LEAKY1, VIDA_PRED_P5_L1_AR4,
        VIDA_PRED_P6_RES95, VIDA_PRED_P7_RES998
    };
    const enum e2e_sig_kind sigs[3] = {
        E2E_SIG_SINE_1K, E2E_SIG_SEISMIC_PS, E2E_SIG_IMPULSE
    };
    int32_t s32[256];
    int64_t in[256], res[256], out[256];
    uint64_t rng = 909u;

    for (size_t si = 0u; si < 3u; ++si) {
        e2e_gen_signal_i32(sigs[si], s32, 1u, 256u, 24u, 0u, &rng);
        for (size_t i = 0u; i < 256u; ++i) {
            in[i] = (int64_t)s32[i];
        }
        for (size_t pi = 0u; pi < 4u; ++pi) {
            int64_t h1[4] = { 0 }, h2[4] = { 0 };
            E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 256u, presets[pi], h1), VIDA_OK);
            E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res, out, 256u, presets[pi], h2), VIDA_OK);
            E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
        }
    }
    return 0;
}

static int t1_f07_05_lpc_streaming_hist(void) {
    int32_t s32[256];
    int64_t in[256], res_full[256], res_chunk[256], out_chunk[256];
    uint64_t rng = 1234u;
    e2e_gen_signal_i32(E2E_SIG_CHIRP, s32, 1u, 256u, 24u, 0u, &rng);
    for (size_t i = 0u; i < 256u; ++i) {
        in[i] = (int64_t)s32[i];
    }

    for (uint8_t p = 0u; p < 8u; ++p) {
        int64_t hf[4] = { 0 }, hc[4] = { 0 }, hd[4] = { 0 };
        E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res_full, 256u, p, hf), VIDA_OK);
        for (size_t blk = 0u; blk < 4u; ++blk) {
            size_t off = blk * 64u;
            E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in + off, res_chunk + off, 64u, p, hc), VIDA_OK);
            E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res_chunk + off, out_chunk + off, 64u, p, hd), VIDA_OK);
        }
        E2E_CHECK(memcmp(res_full, res_chunk, sizeof(res_full)) == 0);
        E2E_CHECK(memcmp(in, out_chunk, sizeof(in)) == 0);
    }
    return 0;
}

static int t1_f07_06_lpc_zero_input_vs_c1(void) {
    const uint8_t presets[4] = {
        VIDA_PRED_P4_LEAKY1, VIDA_PRED_P5_L1_AR4,
        VIDA_PRED_P6_RES95, VIDA_PRED_P7_RES998
    };
    const int64_t seeds[8] = { 1, -1, 16, -16, 64, -64, 32768, -32768 };

    for (size_t pi = 0u; pi < 4u; ++pi) {
        int32_t coef[4];
        uint8_t ord = 0u;
        vida_lpc_get_preset(presets[pi], coef, &ord);

        /* Truncation toward zero converges to 0 on all tested initial states */
        for (size_t si = 0u; si < 8u; ++si) {
            int64_t init[4] = { seeds[si], seeds[si], seeds[si], seeds[si] };
            E2E_CHECK(e2e_lpc_check_zero_convergence(presets[pi], init, ord, 20000u, NULL) == 0);
        }

        /* Negative Control C1: round-nearest stays trapped from [1,1,1,1] */
        int64_t st[4] = { 1, 1, 1, 1 };
        for (size_t step = 0u; step < 256u; ++step) {
            int64_t acc = 0;
            for (uint8_t k = 0u; k < ord; ++k) {
                acc += (int64_t)coef[k] * st[k];
            }
            int64_t nxt = e2e_q15_round_nearest(acc);
            for (uint8_t k = (uint8_t)(ord - 1u); k > 0u; --k) {
                st[k] = st[k - 1u];
            }
            st[0] = nxt;
        }
        bool any_nonzero = false;
        for (uint8_t k = 0u; k < ord; ++k) {
            if (st[k] != 0) {
                any_nonzero = true;
            }
        }
        E2E_CHECK(any_nonzero);
    }
    return 0;
}

/* =========================================================================
 * F08 — UB-Free 64-bit ZigZag & Portable clz64 Rice Coder (6 Tests)
 * ========================================================================= */
static int t1_f08_01_zigzag32(void) {
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(0), 0u);
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(-1), 1u);
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(1), 2u);
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(-2), 3u);
    E2E_CHECK_EQ_U64(vida_zigzag32_enc(2), 4u);
    for (int32_t e = -4096; e <= 4096; ++e) {
        uint32_t u = vida_zigzag32_enc(e);
        E2E_CHECK_EQ_I64(vida_zigzag32_dec(u), (int64_t)e);
    }
    return 0;
}

static int t1_f08_02_zigzag64(void) {
    E2E_CHECK_EQ_U64(vida_zigzag64_enc(0LL), 0ULL);
    E2E_CHECK_EQ_U64(vida_zigzag64_enc(-1LL), 1ULL);
    E2E_CHECK_EQ_U64(vida_zigzag64_enc(1LL), 2ULL);
    E2E_CHECK_EQ_U64(vida_zigzag64_enc(-2LL), 3ULL);
    E2E_CHECK_EQ_U64(vida_zigzag64_enc(2LL), 4ULL);

    const int64_t samples[] = {
        -32768LL, 32767LL, -8388608LL, 8388607LL,
        -2147483648LL, 2147483647LL, -4294967295LL, 4294967295LL,
        -(1LL << 47), (1LL << 47) - 1LL
    };
    for (size_t i = 0u; i < sizeof(samples) / sizeof(samples[0]); ++i) {
        uint64_t u = vida_zigzag64_enc(samples[i]);
        E2E_CHECK_EQ_I64(vida_zigzag64_dec(u), samples[i]);
    }
    return 0;
}

static int t1_f08_03_clz64_single_bits(void) {
    E2E_CHECK_EQ_U64(vida_clz64(0ULL), 64u);
    for (uint32_t b = 0u; b < 64u; ++b) {
        E2E_CHECK_EQ_U64(vida_clz64(1ULL << b), 63u - b);
    }
    return 0;
}

static int t1_f08_04_rice_estimate_k(void) {
    uint64_t zeros[64];
    uint64_t smalls[64];
    uint64_t larges[64];
    memset(zeros, 0, sizeof(zeros));
    for (size_t i = 0u; i < 64u; ++i) {
        smalls[i] = (uint64_t)(i % 5u);
        larges[i] = 4096ULL + (uint64_t)(i * 37u);
    }
    uint8_t k0 = vida_rice_estimate_k(zeros, 64u, 16u);
    uint8_t ks = vida_rice_estimate_k(smalls, 64u, 16u);
    uint8_t kl = vida_rice_estimate_k(larges, 64u, 16u);
    uint8_t k24 = vida_rice_estimate_k(larges, 64u, 24u);
    uint8_t k32 = vida_rice_estimate_k(larges, 64u, 32u);

    E2E_CHECK_EQ_U64(k0, 0u);
    E2E_CHECK(ks < kl);
    E2E_CHECK(k24 <= 32u && k32 <= 40u);
    return 0;
}

static int t1_f08_05_rice_block_roundtrip(void) {
    const size_t lens[3] = { 64u, 128u, 256u };
    const uint8_t depths[3] = { 16u, 24u, 32u };
    uint64_t rng = 5555u;

    for (size_t li = 0u; li < 3u; ++li) {
        size_t n = lens[li];
        for (size_t di = 0u; di < 3u; ++di) {
            uint8_t bits = depths[di];
            int32_t s32[256];
            int64_t res[256], dec[256];
            uint16_t words[2048];
            size_t written = 0u, consumed = 0u;

            enum e2e_sig_kind sk = (di == 0u) ? E2E_SIG_SINE_1K
                                 : (di == 1u) ? E2E_SIG_SEISMIC_PS
                                              : E2E_SIG_WHITE_NOISE;
            e2e_gen_signal_i32(sk, s32, 1u, n, bits, 0u, &rng);
            for (size_t i = 0u; i < n; ++i) {
                res[i] = (int64_t)s32[i];
            }
            E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, n, bits, words, 2048u, &written), VIDA_OK);
            E2E_CHECK(written > 0u);
            E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, written, n, bits, dec, &consumed), VIDA_OK);
            E2E_CHECK_EQ_U64(consumed, written);
            E2E_CHECK(memcmp(res, dec, n * sizeof(int64_t)) == 0);
        }
    }
    return 0;
}

static int t1_f08_06_rice_compression_gain(void) {
    int64_t res[256], dec[256];
    uint16_t words[512];
    size_t written = 0u, consumed = 0u;
    uint64_t rng = 888u;

    for (size_t i = 0u; i < 256u; ++i) {
        res[i] = (int64_t)(e2e_splitmix64(&rng) % 17u) - 8LL;
    }
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 256u, 16u, words, 512u, &written), VIDA_OK);
    E2E_CHECK(written < 128u);
    E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, written, 256u, 16u, dec, &consumed), VIDA_OK);
    E2E_CHECK_EQ_U64(consumed, written);
    E2E_CHECK(memcmp(res, dec, sizeof(res)) == 0);
    E2E_SET_DETAIL("written=%zu words (%.2f bps)", written, (double)written * 16.0 / 256.0);
    return 0;
}

/* =========================================================================
 * F09 — Collapse-Free 2-Adic Synthesizer & TPDF Dither (5 Tests)
 * ========================================================================= */
static int t1_f09_01_dither_determinism(void) {
    vida_wave_dither_state_t a, b, c, d;
    vida_dither_init(&a, 0x123456789ABCDEF0ULL);
    vida_dither_init(&b, 0x123456789ABCDEF0ULL);
    vida_dither_init(&c, 0ULL);
    vida_dither_init(&d, 1ULL);

    bool diff_ac = false, diff_ad = false, diff_cd = false;
    for (size_t i = 0u; i < 1024u; ++i) {
        uint32_t va = vida_dither_next_u32(&a);
        uint32_t vb = vida_dither_next_u32(&b);
        uint32_t vc = vida_dither_next_u32(&c);
        uint32_t vd = vida_dither_next_u32(&d);
        E2E_CHECK_EQ_U64(va, vb);
        if (va != vc) { diff_ac = true; }
        if (va != vd) { diff_ad = true; }
        if (vc != vd) { diff_cd = true; }
    }
    E2E_CHECK(diff_ac && diff_ad && diff_cd);
    return 0;
}

static int t1_f09_02_dither_collapse_free(void) {
    vida_wave_dither_state_t st;
    vida_dither_init(&st, 0x55AA55AA11223344ULL);
    uint64_t prev_ks = st.ks_state;
    uint32_t seen_ones = 0u;
    uint32_t seen_zeros = 0u;

    for (size_t i = 0u; i < 65536u; ++i) {
        uint32_t v = vida_dither_next_u32(&st);
        E2E_CHECK(st.ks_state != prev_ks);
        prev_ks = st.ks_state;
        seen_ones |= v;
        seen_zeros |= ~v;
    }
    E2E_CHECK_EQ_U64(seen_ones, 0xFFFFFFFFu);
    E2E_CHECK_EQ_U64(seen_zeros, 0xFFFFFFFFu);
    return 0;
}

static int t1_f09_03_tpdf_1lsb_stats(void) {
    const size_t N = 65536u;
    vida_wave_dither_state_t st;
    vida_dither_init(&st, 0x20260101DEADBEEFULL);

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
    double var_ratio = var / 0.5;

    E2E_CHECK(fabs(mean) < 0.05);
    E2E_CHECK(fabs(r1) < 0.02);
    E2E_CHECK(var_ratio >= 0.95 && var_ratio <= 1.05);
    E2E_SET_DETAIL("mean=%.4f r1=%.4f var_ratio=%.4f", mean, r1, var_ratio);
    return 0;
}

static int t1_f09_04_tpdf_multibit(void) {
    const uint8_t bits_list[4] = { 1u, 2u, 4u, 8u };
    const size_t N = 16384u;

    for (size_t bi = 0u; bi < 4u; ++bi) {
        uint8_t b = bits_list[bi];
        int32_t bound = (1 << b) - 1;
        double exp_var = (double)((1u << (2u * b)) - 1u) / 6.0;
        vida_wave_dither_state_t st;
        vida_dither_init(&st, 0xABCDE000ULL + (uint64_t)b);

        double sum = 0.0, sum2 = 0.0;
        for (size_t i = 0u; i < N; ++i) {
            int32_t v = vida_dither_tpdf(&st, b);
            E2E_CHECK(v >= -bound && v <= bound);
            double dv = (double)v;
            sum += dv;
            sum2 += dv * dv;
        }
        double mean = sum / (double)N;
        double var = (sum2 / (double)N) - mean * mean;
        E2E_CHECK(fabs(mean) < 0.05 * (double)(1 << b));
        E2E_CHECK(var >= 0.90 * exp_var && var <= 1.10 * exp_var);
    }
    return 0;
}

static int t1_f09_05_ks_cycle_and_ctrl_c2(void) {
    const uint16_t cs[3] = { 5u, 7u, 0x79B5u };
    for (size_t ci = 0u; ci < 3u; ++ci) {
        uint16_t c = cs[ci];
        uint16_t s = 0u;
        size_t steps = 0u;
        do {
            uint32_t sq = (uint32_t)s * (uint32_t)s;
            s = (uint16_t)((uint32_t)s + (sq | (uint32_t)c));
            ++steps;
        } while (s != 0u && steps <= 70000u);
        E2E_CHECK_EQ_U64(steps, 65536u);
    }

    /* Negative Control C2: odd-a g(h) = ((a*h + c) ^ h) mod 2^16 collapses in <= 16 steps */
    const uint32_t ca[2] = { 3u, 73u };
    const uint32_t cc[2] = { 1u, 36u };
    const size_t exp_steps[2] = { 8u, 12u };
    const uint16_t exp_fp[2] = { 21845u, 63740u };

    uint16_t *cur = e2e_u16_alloc_tight(65536u);
    E2E_CHECK(cur != NULL);
    for (size_t m = 0u; m < 2u; ++m) {
        for (uint32_t h = 0u; h < 65536u; ++h) {
            cur[h] = (uint16_t)h;
        }
        size_t step = 0u;
        bool collapsed = false;
        while (step < 16u) {
            ++step;
            uint16_t first = (uint16_t)(((ca[m] * (uint32_t)cur[0] + cc[m]) & 0xFFFFu) ^ (uint32_t)cur[0]);
            cur[0] = first;
            bool all_same = true;
            for (uint32_t h = 1u; h < 65536u; ++h) {
                uint16_t nx = (uint16_t)(((ca[m] * (uint32_t)cur[h] + cc[m]) & 0xFFFFu) ^ (uint32_t)cur[h]);
                cur[h] = nx;
                if (nx != first) {
                    all_same = false;
                }
            }
            if (all_same) {
                collapsed = true;
                if (step != exp_steps[m] || first != exp_fp[m]) {
                    free(cur);
                    E2E_FAIL_MSG("Control C2 mode %zu: step=%zu fp=%u", m, step, (unsigned)first);
                }
                break;
            }
        }
        if (!collapsed) {
            free(cur);
            E2E_FAIL_MSG("Control C2 mode %zu did not collapse in <= 16 steps", m);
        }
    }
    free(cur);
    return 0;
}

/* =========================================================================
 * F10 — Post-Entropy F_{2c+1,c} (k=16 & k=32) + Single-Zipper Inverse (6 Tests)
 * ========================================================================= */
static int check_f16_exhaustive(uint16_t c) {
    uint8_t *seen = (uint8_t *)calloc(65536u, 1u);
    E2E_CHECK(seen != NULL);
    uint16_t syn = 0u;

    for (uint32_t h = 0u; h < 65536u; ++h) {
        uint16_t hu = (uint16_t)h;
        uint16_t y = vida_f16_fwd(hu, c);
        if (seen[y] != 0u) {
            free(seen);
            E2E_FAIL_MSG("collision at c=%u h=%u y=%u", (unsigned)c, (unsigned)h, (unsigned)y);
        }
        seen[y] = 1u;
        uint16_t ym = vida_f16_fwd((uint16_t)(~hu), c);
        if ((uint16_t)(y ^ ym) != 0x8000u) {
            free(seen);
            E2E_FAIL_MSG("mirror violation at c=%u h=%u", (unsigned)c, (unsigned)h);
        }
        uint16_t h_inv = vida_f16_inv(y, c, &syn);
        if (h_inv != hu) {
            free(seen);
            E2E_FAIL_MSG("inverse mismatch at c=%u h=%u got=%u", (unsigned)c, (unsigned)h, (unsigned)h_inv);
        }
    }
    free(seen);
    E2E_CHECK_EQ_U64(syn, 0u);
    return 0;
}

static int t1_f10_01_f16_exhaustive_f3_1(void) {
    return check_f16_exhaustive(1u);
}

static int t1_f10_02_f16_exhaustive_f73_36(void) {
    return check_f16_exhaustive(36u);
}

static int t1_f10_03_f32_mirror_roundtrip(void) {
    const uint32_t cs[3] = { 1u, 36u, 1000u };
    uint64_t rng = 0x9988776655443322ULL;

    for (size_t ci = 0u; ci < 3u; ++ci) {
        uint32_t c = cs[ci];
        uint32_t syn = 0u;
        for (size_t i = 0u; i < 4096u; ++i) {
            uint32_t h = (uint32_t)e2e_splitmix64(&rng);
            uint32_t y = vida_f32_fwd(h, c);
            uint32_t ym = vida_f32_fwd(~h, c);
            E2E_CHECK_EQ_U64(y ^ ym, 0x80000000u);
            uint32_t h_inv = vida_f32_inv(y, c, &syn);
            E2E_CHECK_EQ_U64(h_inv, h);
        }
        E2E_CHECK_EQ_U64(syn, 0u);
    }
    return 0;
}

static int t1_f10_04_neg_ctrl_a(void) {
    /* F_{5,0,3}: 4 collisions, F(0)==F(7)==0 */
    {
        uint8_t seen[8] = { 0 };
        size_t col = 0u;
        for (uint32_t h = 0u; h < 8u; ++h) {
            uint32_t y = e2e_f_general(h, 5u, 0u, 3u);
            if (seen[y]) { ++col; } else { seen[y] = 1u; }
        }
        E2E_CHECK_EQ_U64(col, 4u);
        E2E_CHECK_EQ_U64(e2e_f_general(0u, 5u, 0u, 3u), 0u);
        E2E_CHECK_EQ_U64(e2e_f_general(7u, 5u, 0u, 3u), 0u);
    }

    uint8_t *seen16 = (uint8_t *)malloc(65536u);
    E2E_CHECK(seen16 != NULL);

    /* F_{5,0,16}: 16724 collisions, F(0)==F(29127)==0, F(36408)==F(65535)==0x8004 */
    {
        memset(seen16, 0, 65536u);
        size_t col = 0u, mfail = 0u;
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint32_t y = e2e_f_general(h, 5u, 0u, 16u);
            uint32_t ym = e2e_f_general((~h) & 0xFFFFu, 5u, 0u, 16u);
            if (seen16[y]) { ++col; } else { seen16[y] = 1u; }
            if ((y ^ ym) != 0x8000u) { ++mfail; }
        }
        if (col != 16724u || mfail != 65536u ||
            e2e_f_general(0u, 5u, 0u, 16u) != 0u ||
            e2e_f_general(29127u, 5u, 0u, 16u) != 0u ||
            e2e_f_general(36408u, 5u, 0u, 16u) != 0x8004u ||
            e2e_f_general(65535u, 5u, 0u, 16u) != 0x8004u) {
            free(seen16);
            E2E_FAIL_MSG("F_{5,0,16} witness mismatch (col=%zu mfail=%zu)", col, mfail);
        }
    }

    /* F_{2,0,1}: 1 collision */
    E2E_CHECK_EQ_U64(e2e_f_general(0u, 2u, 0u, 1u), 0u);
    E2E_CHECK_EQ_U64(e2e_f_general(1u, 2u, 0u, 1u), 0u);

    /* F_{2,0,15}: 16384 collisions */
    {
        memset(seen16, 0, 32768u);
        size_t col = 0u;
        for (uint32_t h = 0u; h < 32768u; ++h) {
            uint32_t y = e2e_f_general(h, 2u, 0u, 15u);
            if (seen16[y]) { ++col; } else { seen16[y] = 1u; }
        }
        if (col != 16384u) {
            free(seen16);
            E2E_FAIL_MSG("F_{2,0,15} col=%zu expected 16384", col);
        }
    }

    /* F_{2,0,16}: 0 col, 65536 mirror fail (XOR==0x8001), 32768 zipper fail */
    {
        memset(seen16, 0, 65536u);
        size_t col = 0u, mfail = 0u, zfail = 0u;
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint32_t y = e2e_f_general(h, 2u, 0u, 16u);
            uint32_t ym = e2e_f_general((~h) & 0xFFFFu, 2u, 0u, 16u);
            if (seen16[y]) { ++col; } else { seen16[y] = 1u; }
            if ((y ^ ym) == 0x8001u) { ++mfail; }
            if (e2e_zipper_general(y, 2u, 0u, 16u) != h) { ++zfail; }
        }
        if (col != 0u || mfail != 65536u || zfail != 32768u) {
            free(seen16);
            E2E_FAIL_MSG("F_{2,0,16} mismatch col=%zu mfail=%zu zfail=%zu", col, mfail, zfail);
        }
    }

    /* F_{4,0,16}: 32768 collisions, 65536 mirror fails */
    {
        memset(seen16, 0, 65536u);
        size_t col = 0u, mfail = 0u;
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint32_t y = e2e_f_general(h, 4u, 0u, 16u);
            uint32_t ym = e2e_f_general((~h) & 0xFFFFu, 4u, 0u, 16u);
            if (seen16[y]) { ++col; } else { seen16[y] = 1u; }
            if ((y ^ ym) != 0x8000u) { ++mfail; }
        }
        if (col != 32768u || mfail != 65536u) {
            free(seen16);
            E2E_FAIL_MSG("F_{4,0,16} mismatch col=%zu mfail=%zu", col, mfail);
        }
    }

    free(seen16);
    return 0;
}

static int t1_f10_05_neg_ctrl_b_unified(void) {
    const enum e2e_sig_kind sigs[4] = {
        E2E_SIG_SINE_1K, E2E_SIG_CHIRP, E2E_SIG_SEISMIC_PS, E2E_SIG_DETECTOR_TRANSIENT
    };
    const size_t n_frames = 16u;
    const size_t fsz = 256u;

    struct vida_wave_ctx *enc_post = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_post = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_byp = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_byp = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_pre = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_pre = e2e_ctx_alloc();
    E2E_CHECK(enc_post && dec_post && enc_byp && dec_byp && enc_pre && dec_pre);

    int32_t s32[256];
    int16_t s16[256], out16[256];
    uint16_t buf[2048];
    int rc = 0;

    for (size_t si = 0u; si < 4u && rc == 0; ++si) {
        uint64_t rng = 4000u + si;
        size_t w_post = 0u, w_byp = 0u, w_pre = 0u;
        if (vida_wave_init(enc_post, 1u, 16u, VIDA_FLAG_NONE, 1u) != VIDA_OK ||
            vida_wave_init(dec_post, 1u, 16u, VIDA_FLAG_NONE, 1u) != VIDA_OK ||
            vida_wave_init(enc_byp, 1u, 16u, VIDA_FLAG_BYPASS_BIJ, 1u) != VIDA_OK ||
            vida_wave_init(dec_byp, 1u, 16u, VIDA_FLAG_BYPASS_BIJ, 1u) != VIDA_OK ||
            vida_wave_init(enc_pre, 1u, 16u, VIDA_FLAG_PRE_RICE_BIJ, 1u) != VIDA_OK ||
            vida_wave_init(dec_pre, 1u, 16u, VIDA_FLAG_PRE_RICE_BIJ, 1u) != VIDA_OK) {
            rc = 1;
            break;
        }
        for (size_t f = 0u; f < n_frames; ++f) {
            e2e_gen_signal_i32(sigs[si], s32, 1u, fsz, 16u, f * fsz, &rng);
            e2e_i32_to_i16(s32, s16, fsz);
            size_t lp = 0u, lb = 0u, lr = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;

            if (vida_wave_encode_frame_i16(enc_post, s16, fsz, buf, 2048u, &lp) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec_post, buf, lp, out16, fsz, &ofr, &bist) != VIDA_OK ||
                ofr != fsz || memcmp(s16, out16, sizeof(s16)) != 0 || bist.ok != 1u) {
                E2E_SET_DETAIL("post-Rice codec failed on sig %zu frame %zu", si, f);
                rc = 1;
                break;
            }
            if (vida_wave_encode_frame_i16(enc_byp, s16, fsz, buf, 2048u, &lb) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec_byp, buf, lb, out16, fsz, &ofr, &bist) != VIDA_OK ||
                ofr != fsz || memcmp(s16, out16, sizeof(s16)) != 0) {
                E2E_SET_DETAIL("bypass codec failed on sig %zu frame %zu", si, f);
                rc = 1;
                break;
            }
            if (vida_wave_encode_frame_i16(enc_pre, s16, fsz, buf, 2048u, &lr) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec_pre, buf, lr, out16, fsz, &ofr, &bist) != VIDA_OK ||
                ofr != fsz || memcmp(s16, out16, sizeof(s16)) != 0) {
                E2E_SET_DETAIL("pre-Rice codec failed on sig %zu frame %zu", si, f);
                rc = 1;
                break;
            }
            w_post += lp;
            w_byp += lb;
            w_pre += lr;
        }
        if (rc == 0) {
            double bps_post = (double)w_post * 16.0 / (double)(n_frames * fsz);
            double bps_pre = (double)w_pre * 16.0 / (double)(n_frames * fsz);
            if (w_post != w_byp || (bps_pre - bps_post) < 2.0) {
                E2E_SET_DETAIL("sig %zu: w_post=%zu w_byp=%zu bps_post=%.2f bps_pre=%.2f",
                               si, w_post, w_byp, bps_post, bps_pre);
                rc = 1;
            }
        }
    }

    e2e_ctx_free(enc_post);
    e2e_ctx_free(dec_post);
    e2e_ctx_free(enc_byp);
    e2e_ctx_free(dec_byp);
    e2e_ctx_free(enc_pre);
    e2e_ctx_free(dec_pre);
    return rc;
}

static int t1_f10_06_neg_ctrl_b_payload(void) {
    const enum e2e_sig_kind sigs[4] = {
        E2E_SIG_SINE_1K, E2E_SIG_CHIRP, E2E_SIG_SEISMIC_PS, E2E_SIG_DETECTOR_TRANSIENT
    };
    const size_t N = 4096u;
    int32_t *s32 = e2e_i32_alloc_tight(N);
    int64_t *planar = e2e_i64_alloc_tight(N);
    int64_t *res = e2e_i64_alloc_tight(N);
    int64_t *pre_in = e2e_i64_alloc_tight(N);
    int64_t *dec = e2e_i64_alloc_tight(N);
    uint16_t *w_sin = e2e_u16_alloc_tight(N * 4u);
    uint16_t *w_post = e2e_u16_alloc_tight(N * 4u);
    uint16_t *w_pre = e2e_u16_alloc_tight(N * 4u);
    uint16_t *w_inv = e2e_u16_alloc_tight(N * 4u);
    E2E_CHECK(s32 && planar && res && pre_in && dec && w_sin && w_post && w_pre && w_inv);

    int rc = 0;
    for (size_t si = 0u; si < 4u && rc == 0; ++si) {
        uint64_t rng = 6000u + si;
        e2e_gen_signal_i32(sigs[si], s32, 1u, N, 16u, 0u, &rng);
        for (size_t i = 0u; i < N; ++i) {
            planar[i] = (int64_t)s32[i];
        }
        int64_t h_enc[4] = { 0 }, h_dec[4] = { 0 };
        size_t len_sin = 0u, len_pre = 0u, cons = 0u;
        uint8_t preset = (si < 2u) ? VIDA_PRED_P2_DIFF2 : VIDA_PRED_P1_DIFF1;

        if (vida_lpc_encode_channel(planar, res, N, preset, h_enc) != VIDA_OK ||
            vida_rice_encode_block(res, N, 16u, w_sin, N * 4u, &len_sin) != VIDA_OK) {
            rc = 1;
            break;
        }
        vida_f16_fwd_batch_scalar(w_sin, w_post, len_sin, VIDA_WAVE_BASE_C);
        uint32_t syn = 0u;
        vida_f16_inv_batch_scalar(w_post, w_inv, len_sin, VIDA_WAVE_BASE_C, &syn);
        if (syn != 0u || memcmp(w_sin, w_inv, len_sin * sizeof(uint16_t)) != 0 ||
            vida_rice_decode_block(w_inv, len_sin, N, 16u, dec, &cons) != VIDA_OK ||
            cons != len_sin ||
            vida_lpc_decode_channel(dec, res, N, preset, h_dec) != VIDA_OK ||
            memcmp(planar, res, N * sizeof(int64_t)) != 0) {
            E2E_SET_DETAIL("post-Rice payload roundtrip failed on sig %zu", si);
            rc = 1;
            break;
        }

        /* Erroneous pre-Rice order: F_{73,36} directly on 16-bit PCM -> Rice */
        for (size_t i = 0u; i < N; ++i) {
            uint16_t u = (uint16_t)(int16_t)s32[i];
            uint16_t scr = vida_f16_fwd(u, VIDA_WAVE_BASE_C);
            pre_in[i] = (int64_t)(int16_t)scr;
        }
        if (vida_rice_encode_block(pre_in, N, 16u, w_pre, N * 4u, &len_pre) != VIDA_OK ||
            vida_rice_decode_block(w_pre, len_pre, N, 16u, dec, &cons) != VIDA_OK ||
            cons != len_pre) {
            rc = 1;
            break;
        }
        uint16_t syn16 = 0u;
        for (size_t i = 0u; i < N; ++i) {
            uint16_t inv_u = vida_f16_inv((uint16_t)(int16_t)dec[i], VIDA_WAVE_BASE_C, &syn16);
            if ((int32_t)(int16_t)inv_u != s32[i]) {
                rc = 1;
                break;
            }
        }
        double bps_post = (double)len_sin * 16.0 / (double)N;
        double bps_pre = (double)len_pre * 16.0 / (double)N;
        if (rc == 0 && (syn16 != 0u || bps_pre < 15.5 || (bps_pre - bps_post) < 2.0)) {
            E2E_SET_DETAIL("sig %zu: bps_post=%.2f bps_pre=%.2f delta=%.2f",
                           si, bps_post, bps_pre, bps_pre - bps_post);
            rc = 1;
        }
    }

    free(s32);
    free(planar);
    free(res);
    free(pre_in);
    free(dec);
    free(w_sin);
    free(w_post);
    free(w_pre);
    free(w_inv);
    return rc;
}

/* =========================================================================
 * F11 — Two-Tier SIMD Isolation: GPR/SWAR & Optional AVX2 (5 Tests)
 * ========================================================================= */
static int t1_f11_01_batch_scalar_65536(void) {
    uint16_t *in = e2e_u16_alloc_tight(65536u);
    uint16_t *out = e2e_u16_alloc_tight(65536u);
    uint16_t *back = e2e_u16_alloc_tight(65536u);
    E2E_CHECK(in && out && back);

    for (uint32_t i = 0u; i < 65536u; ++i) {
        in[i] = (uint16_t)i;
    }
    vida_f16_fwd_batch_scalar(in, out, 65536u, 36u);
    uint32_t syn = 0u;
    vida_f16_inv_batch_scalar(out, back, 65536u, 36u, &syn);

    int rc = 0;
    if (syn != 0u) {
        rc = 1;
    }
    for (uint32_t i = 0u; i < 65536u && rc == 0; ++i) {
        if (out[i] != vida_f16_fwd((uint16_t)i, 36u) || back[i] != (uint16_t)i) {
            rc = 1;
        }
    }
    free(in);
    free(out);
    free(back);
    return rc;
}

static int t1_f11_02_batch_swar_65536(void) {
    uint16_t *in = e2e_u16_alloc_tight(65536u);
    uint16_t *sc_fwd = e2e_u16_alloc_tight(65536u);
    uint16_t *sw_fwd = e2e_u16_alloc_tight(65536u);
    uint16_t *sw_inv = e2e_u16_alloc_tight(65536u);
    E2E_CHECK(in && sc_fwd && sw_fwd && sw_inv);

    for (uint32_t i = 0u; i < 65536u; ++i) {
        in[i] = (uint16_t)i;
    }
    const uint16_t cs[2] = { 1u, 36u };
    int rc = 0;
    for (size_t ci = 0u; ci < 2u && rc == 0; ++ci) {
        uint32_t syn = 0u;
        vida_f16_fwd_batch_scalar(in, sc_fwd, 65536u, cs[ci]);
        vida_f16_fwd_batch_swar(in, sw_fwd, 65536u, cs[ci]);
        vida_f16_inv_batch_swar(sw_fwd, sw_inv, 65536u, cs[ci], &syn);
        if (syn != 0u ||
            memcmp(sc_fwd, sw_fwd, 65536u * sizeof(uint16_t)) != 0 ||
            memcmp(in, sw_inv, 65536u * sizeof(uint16_t)) != 0) {
            rc = 1;
        }
    }
    free(in);
    free(sc_fwd);
    free(sw_fwd);
    free(sw_inv);
    return rc;
}

static int t1_f11_03_batch_avx2_65536(void) {
    uint16_t *in = e2e_u16_alloc_tight(65536u);
    uint16_t *sc_fwd = e2e_u16_alloc_tight(65536u);
    uint16_t *ax_fwd = e2e_u16_alloc_tight(65536u);
    uint16_t *ax_inv = e2e_u16_alloc_tight(65536u);
    E2E_CHECK(in && sc_fwd && ax_fwd && ax_inv);

    for (uint32_t i = 0u; i < 65536u; ++i) {
        in[i] = (uint16_t)i;
    }
    int rc = 0;
    if (vida_avx2_compiled()) {
        const uint16_t cs[2] = { 1u, 36u };
        for (size_t ci = 0u; ci < 2u && rc == 0; ++ci) {
            uint32_t syn = 0u;
            vida_f16_fwd_batch_scalar(in, sc_fwd, 65536u, cs[ci]);
            vida_wave_err_t ef = vida_f16_fwd_batch_avx2(in, ax_fwd, 65536u, cs[ci], VIDA_FLAG_SIMD_SAVED);
            vida_wave_err_t ei = vida_f16_inv_batch_avx2(ax_fwd, ax_inv, 65536u, cs[ci], VIDA_FLAG_SIMD_SAVED, &syn);
            if (ef != VIDA_OK || ei != VIDA_OK || syn != 0u ||
                memcmp(sc_fwd, ax_fwd, 65536u * sizeof(uint16_t)) != 0 ||
                memcmp(in, ax_inv, 65536u * sizeof(uint16_t)) != 0) {
                rc = 1;
            }
        }
        E2E_SET_DETAIL("avx2_compiled=true 65536-state parity OK");
    } else {
        uint32_t syn = 0u;
        vida_wave_err_t ef = vida_f16_fwd_batch_avx2(in, ax_fwd, 64u, 36u, VIDA_FLAG_SIMD_SAVED);
        vida_wave_err_t ei = vida_f16_inv_batch_avx2(in, ax_inv, 64u, 36u, VIDA_FLAG_SIMD_SAVED, &syn);
        if (ef != VIDA_ERR_UNSUPPORTED || ei != VIDA_ERR_UNSUPPORTED) {
            rc = 1;
        }
        E2E_SET_DETAIL("avx2_compiled=false returned VIDA_ERR_UNSUPPORTED");
    }
    free(in);
    free(sc_fwd);
    free(ax_fwd);
    free(ax_inv);
    return rc;
}

static int t1_f11_04_avx2_simd_unsafe(void) {
    uint16_t in[32], out[32];
    for (size_t i = 0u; i < 32u; ++i) {
        in[i] = (uint16_t)(i * 19u + 3u);
        out[i] = 0xBEEFu;
    }
    const uint32_t bad_flags[3] = {
        VIDA_FLAG_NONE, VIDA_FLAG_HYBRID_DITHER, VIDA_FLAG_BYPASS_BIJ
    };
    /* The scalar stub built for hosts without AVX2 always answers UNSUPPORTED. */
    const vida_wave_err_t guard = vida_avx2_compiled() ? VIDA_ERR_SIMD_UNSAFE : VIDA_ERR_UNSUPPORTED;
    uint32_t syn = 0u;
    for (size_t i = 0u; i < 3u; ++i) {
        E2E_CHECK_EQ_ERR(vida_f16_fwd_batch_avx2(in, out, 32u, 36u, bad_flags[i]), guard);
        E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(in, out, 32u, 36u, bad_flags[i], &syn), guard);
        for (size_t j = 0u; j < 32u; ++j) {
            E2E_CHECK_EQ_U64(out[j], 0xBEEFu);
        }
    }
    return 0;
}

static int t1_f11_05_cross_backend_interop(void) {
    uint16_t in[1024], mid[1024], out[1024];
    for (size_t i = 0u; i < 1024u; ++i) {
        in[i] = (uint16_t)(i * 0x9E37u + 0x1111u);
    }
    const uint16_t cs[3] = { 36u, 37u, 100u };
    for (size_t ci = 0u; ci < 3u; ++ci) {
        uint32_t syn = 0u;
        vida_f16_fwd_batch_scalar(in, mid, 1024u, cs[ci]);
        vida_f16_inv_batch_swar(mid, out, 1024u, cs[ci], &syn);
        E2E_CHECK_EQ_U64(syn, 0u);
        E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);

        vida_f16_fwd_batch_swar(in, mid, 1024u, cs[ci]);
        vida_f16_inv_batch_scalar(mid, out, 1024u, cs[ci], &syn);
        E2E_CHECK_EQ_U64(syn, 0u);
        E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);

        if (vida_avx2_compiled()) {
            E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(mid, out, 1024u, cs[ci], VIDA_FLAG_SIMD_SAVED, &syn), VIDA_OK);
            E2E_CHECK_EQ_U64(syn, 0u);
            E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);

            E2E_CHECK_EQ_ERR(vida_f16_fwd_batch_avx2(in, mid, 1024u, cs[ci], VIDA_FLAG_SIMD_SAVED), VIDA_OK);
            vida_f16_inv_batch_scalar(mid, out, 1024u, cs[ci], &syn);
            E2E_CHECK_EQ_U64(syn, 0u);
            E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
        }
    }
    return 0;
}

/* =========================================================================
 * F12 — Double Inline BIST & Unified End-to-End Frame Codec (6 Tests)
 * ========================================================================= */
static int t1_f12_01_bist_healthy_zero_fp(void) {
    uint16_t seeds[16], canary[64];
    e2e_canary_map_t map;
    e2e_canary_make_distinct_seeds(36u, seeds);
    E2E_CHECK(e2e_canary_build_map(seeds, 36u, canary, &map) == 0);

    vida_wave_bist_report_t rep1, rep2;
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify(canary, seeds, 36u, &rep1), VIDA_OK);
    E2E_CHECK_EQ_U64(rep1.ok, 1u);
    E2E_CHECK_EQ_U64(rep1.dma_canary_mask, 0u);
    E2E_CHECK_EQ_U64(rep1.alu_syndrome, 0u);
    E2E_CHECK_EQ_U64(rep1.fault_lane, 0xFFu);
    E2E_CHECK_EQ_U64(rep1.fault_bit, 0xFFu);
    E2E_CHECK_EQ_U64(rep1.fault_kind, 0u);

    E2E_CHECK_EQ_ERR(vida_bist_canary_verify_blind(canary, 36u, &rep2), VIDA_OK);
    E2E_CHECK_EQ_U64(rep2.ok, 1u);
    E2E_CHECK_EQ_U64(rep2.dma_canary_mask, 0u);
    E2E_CHECK_EQ_U64(rep2.alu_syndrome, 0u);
    E2E_CHECK_EQ_U64(rep2.fault_lane, 0xFFu);
    E2E_CHECK_EQ_U64(rep2.fault_bit, 0xFFu);
    E2E_CHECK_EQ_U64(rep2.fault_kind, 0u);
    return 0;
}

static int t1_f12_02_bist_blind_768(void) {
    uint16_t seeds[16], base[64], faulted[64];
    e2e_canary_map_t map;
    e2e_canary_make_distinct_seeds(36u, seeds);
    E2E_CHECK(e2e_canary_build_map(seeds, 36u, base, &map) == 0);

    for (uint8_t mode = 0u; mode < 3u; ++mode) {
        for (uint8_t l = 0u; l < 16u; ++l) {
            for (uint8_t b = 0u; b < 16u; ++b) {
                memcpy(faulted, base, sizeof(base));
                if (mode == 0u) {
                    e2e_canary_inject_bitflip(faulted, &map, l, b);
                } else if (mode == 1u) {
                    e2e_canary_inject_sa0(faulted, &map, l, b);
                } else {
                    e2e_canary_inject_sa1(faulted, &map, l, b);
                }
                vida_wave_bist_report_t rep;
                vida_wave_err_t err = vida_bist_canary_verify_blind(faulted, 36u, &rep);
                E2E_CHECK_EQ_ERR(err, VIDA_ERR_BIST_DMA);
                E2E_CHECK_EQ_U64(rep.ok, 0u);
                E2E_CHECK_EQ_U64(rep.fault_lane, l);
                E2E_CHECK_EQ_U64(rep.fault_bit, b);
                E2E_CHECK_EQ_U64(rep.dma_canary_mask, (uint16_t)(1u << l));
            }
        }
    }
    E2E_SET_DETAIL("768/768 blind DMA faults detected with exact lane & bit");
    return 0;
}

static int t1_f12_03_bist_seeded_mismatch(void) {
    uint16_t seeds[16], bad_seeds[16], canary[64];
    e2e_canary_make_distinct_seeds(36u, seeds);
    vida_bist_canary_emit(seeds, 36u, canary);

    for (uint8_t l = 0u; l < 16u; ++l) {
        memcpy(bad_seeds, seeds, sizeof(seeds));
        bad_seeds[l] = (uint16_t)(bad_seeds[l] ^ 1u);
        vida_wave_bist_report_t rep;
        E2E_CHECK_EQ_ERR(vida_bist_canary_verify(canary, bad_seeds, 36u, &rep), VIDA_ERR_BIST_DMA);
        E2E_CHECK_EQ_U64(rep.ok, 0u);
        E2E_CHECK((rep.dma_canary_mask & (uint16_t)(1u << l)) != 0u);
    }
    vida_wave_bist_report_t rep_c;
    E2E_CHECK_EQ_ERR(vida_bist_canary_verify(canary, seeds, 37u, &rep_c), VIDA_ERR_BIST_DMA);
    E2E_CHECK_EQ_U64(rep_c.ok, 0u);
    return 0;
}

static int t1_f12_04_unified_i16_all_8_signals(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    int32_t s32[256 * 2];
    int16_t in16[256 * 2], out16[256 * 2];
    uint16_t wire[4096];
    int rc = 0;

    for (int k = 0; k < 8 && rc == 0; ++k) {
        uint64_t rng = 1000u + (uint64_t)k;
        e2e_gen_signal_i32((enum e2e_sig_kind)k, s32, 2u, 256u, 16u, 0u, &rng);
        e2e_i32_to_i16(s32, in16, 512u);

        if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 17u) != VIDA_OK ||
            vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 17u) != VIDA_OK) {
            rc = 1;
            break;
        }
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;
        if (vida_wave_encode_frame_i16(enc, in16, 256u, wire, 4096u, &wlen) != VIDA_OK ||
            vida_wave_decode_frame_i16(dec, wire, wlen, out16, 256u, &ofr, &bist) != VIDA_OK ||
            ofr != 256u || bist.ok != 1u || bist.alu_syndrome != 0u ||
            memcmp(in16, out16, sizeof(in16)) != 0) {
            E2E_SET_DETAIL("i16 unified codec failed on signal class %d", k);
            rc = 1;
        }
    }
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t1_f12_05_unified_i32_multich(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    const uint8_t depths[3] = { 16u, 24u, 32u };
    const uint8_t chs[5] = { 1u, 2u, 3u, 8u, 16u };
    int32_t *in32 = e2e_i32_alloc_tight(256u * 16u);
    int32_t *out32 = e2e_i32_alloc_tight(256u * 16u);
    uint16_t *wire = e2e_u16_alloc_tight(32768u);
    E2E_CHECK(in32 && out32 && wire);

    uint64_t rng = 2026u;
    int rc = 0;
    for (size_t di = 0u; di < 3u && rc == 0; ++di) {
        for (size_t ci = 0u; ci < 5u && rc == 0; ++ci) {
            uint8_t bits = depths[di];
            uint8_t c = chs[ci];
            size_t frames = 128u;
            enum e2e_sig_kind sk = (ci == 1u) ? E2E_SIG_PHASE_OPP : E2E_SIG_SEISMIC_PS;
            e2e_gen_signal_i32(sk, in32, c, frames, bits, 0u, &rng);

            if (vida_wave_init(enc, c, bits, VIDA_FLAG_NONE, 33u) != VIDA_OK ||
                vida_wave_init(dec, c, bits, VIDA_FLAG_NONE, 33u) != VIDA_OK) {
                rc = 1;
                break;
            }
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i32(enc, in32, frames, wire, 32768u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i32(dec, wire, wlen, out32, frames, &ofr, &bist) != VIDA_OK ||
                ofr != frames || bist.ok != 1u ||
                memcmp(in32, out32, frames * (size_t)c * sizeof(int32_t)) != 0) {
                E2E_SET_DETAIL("i32 codec failed for bits=%u ch=%u", (unsigned)bits, (unsigned)c);
                rc = 1;
            }
        }
    }

    free(in32);
    free(out32);
    free(wire);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t1_f12_06_alu_syndrome_and_pre_f_law(void) {
    /* Diverse 256-word batch (stride 0x9E37) exercises 0 and 1 on all bits 1..15 */
    const uint16_t c = VIDA_WAVE_BASE_C;
    uint16_t ys[256];
    for (size_t i = 0u; i < 256u; ++i) {
        uint16_t h = (uint16_t)(i * 0x9E37u + 0x1357u);
        ys[i] = vida_f16_fwd(h, c);
    }

    size_t det_x_flip = 0u, det_x_sa1 = 0u, det_x_sa0 = 0u;
    size_t det_fx_syn = 0u, det_fx_comb = 0u;

    for (unsigned b = 0u; b < 16u; ++b) {
        uint16_t bitm = (uint16_t)(1u << b);
        uint16_t syn_xf = 0u, syn_xs1 = 0u, syn_xs0 = 0u, syn_fxf = 0u;
        bool fxf_canary_caught = false;

        for (size_t i = 0u; i < 256u; ++i) {
            uint16_t y = ys[i];
            /* Single zipper anchored at x0 = 0 */
            uint16_t x = 0u;
            for (unsigned j = 0u; j < 15u; ++j) {
                uint16_t fxj = vida_f16_fwd(x, c);
                uint32_t bit = (((uint32_t)fxj ^ (uint32_t)y) >> j) & 1u;
                x = (uint16_t)((uint32_t)x | (bit << (j + 1u)));
            }
            uint16_t fx_xf = vida_f16_fwd((uint16_t)(x ^ bitm), c);
            uint16_t fx_xs1 = vida_f16_fwd((uint16_t)(x | bitm), c);
            uint16_t fx_xs0 = vida_f16_fwd((uint16_t)(x & (uint16_t)(~bitm)), c);
            uint16_t fx_ok = vida_f16_fwd(x, c);
            uint16_t fx_fxf = (uint16_t)(fx_ok ^ bitm);

            syn_xf = (uint16_t)((uint32_t)syn_xf | (((uint32_t)fx_xf ^ (uint32_t)y) & 0x7FFFu));
            syn_xs1 = (uint16_t)((uint32_t)syn_xs1 | (((uint32_t)fx_xs1 ^ (uint32_t)y) & 0x7FFFu));
            syn_xs0 = (uint16_t)((uint32_t)syn_xs0 | (((uint32_t)fx_xs0 ^ (uint32_t)y) & 0x7FFFu));
            syn_fxf = (uint16_t)((uint32_t)syn_fxf | (((uint32_t)fx_fxf ^ (uint32_t)y) & 0x7FFFu));

            /* Combined blind check: F(h_hat) == y catches bit 15 fx flip 100% */
            uint16_t mask = (uint16_t)(0u - ((((uint32_t)fx_fxf ^ (uint32_t)y) >> 15) & 1u));
            uint16_t h_hat = (uint16_t)(x ^ mask);
            if (vida_f16_fwd(h_hat, c) != y) {
                fxf_canary_caught = true;
            }
        }
        if (syn_xf != 0u) { ++det_x_flip; }
        if (syn_xs1 != 0u) { ++det_x_sa1; }
        if (syn_xs0 != 0u) { ++det_x_sa0; }
        if (syn_fxf != 0u) { ++det_fx_syn; }
        if (syn_fxf != 0u || fxf_canary_caught) { ++det_fx_comb; }
    }

    E2E_CHECK_EQ_U64(det_x_flip, 16u);
    E2E_CHECK_EQ_U64(det_x_sa1, 16u);
    E2E_CHECK_EQ_U64(det_x_sa0, 15u);
    E2E_CHECK_EQ_U64(det_fx_syn, 15u);
    E2E_CHECK_EQ_U64(det_fx_comb, 16u);

    /* Pre-F differential ctz law: ctz(F(h ^ (1<<b)) ^ F(h)) == max(0, b - 1) */
    for (unsigned b = 0u; b < 16u; ++b) {
        uint32_t exp_ctz = (b == 0u) ? 0u : (b - 1u);
        for (size_t i = 0u; i < 64u; ++i) {
            uint16_t h = (uint16_t)(i * 0x9E37u + 0x2468u);
            uint16_t diff = (uint16_t)(vida_f16_fwd((uint16_t)(h ^ (uint16_t)(1u << b)), c) ^
                                       vida_f16_fwd(h, c));
            E2E_CHECK_EQ_U64(e2e_ctz16(diff), exp_ctz);
        }
    }
    return 0;
}

int main(void) {
    const e2e_case_t cases[] = {
        /* F05 (5) */
        { "T1_F05_01", "F05", "ctx_abi_alignment_and_constants", t1_f05_01_ctx_abi },
        { "T1_F05_02", "F05", "ctx_init_valid_configs", t1_f05_02_ctx_init_valid },
        { "T1_F05_03", "F05", "ctx_reset_restores_clean_state", t1_f05_03_ctx_reset },
        { "T1_F05_04", "F05", "dma_ring_linear_fifo", t1_f05_04_dma_linear },
        { "T1_F05_05", "F05", "dma_ring_wraparound_fifo", t1_f05_05_dma_wraparound },
        /* F06 (5) */
        { "T1_F06_01", "F06", "lifting_mono_passthrough_16b", t1_f06_01_mono_passthrough },
        { "T1_F06_02", "F06", "lifting_stereo_mid_side_exact", t1_f06_02_stereo_mid_side },
        { "T1_F06_03", "F06", "lifting_odd_channels_24b", t1_f06_03_odd_channels_24b },
        { "T1_F06_04", "F06", "lifting_all_channel_counts_1_to_16", t1_f06_04_all_channels_1_to_16 },
        { "T1_F06_05", "F06", "lifting_32b_full_dynamic_33b_side", t1_f06_05_32b_33b_side },
        /* F07 (6) */
        { "T1_F07_01", "F07", "q15_trunc_zero_exact_and_odd", t1_f07_01_q15_trunc_zero },
        { "T1_F07_02", "F07", "lpc_get_preset_bank_p0_to_p7", t1_f07_02_lpc_preset_bank },
        { "T1_F07_03", "F07", "lpc_diff_presets_polynomial_nulling", t1_f07_03_lpc_diff_polynomials },
        { "T1_F07_04", "F07", "lpc_ar_presets_p4_to_p7_roundtrip", t1_f07_04_lpc_ar_roundtrip },
        { "T1_F07_05", "F07", "lpc_streaming_hist_continuity", t1_f07_05_lpc_streaming_hist },
        { "T1_F07_06", "F07", "lpc_zero_input_convergence_vs_c1", t1_f07_06_lpc_zero_input_vs_c1 },
        /* F08 (6) */
        { "T1_F08_01", "F08", "zigzag32_canonical_roundtrip", t1_f08_01_zigzag32 },
        { "T1_F08_02", "F08", "zigzag64_canonical_roundtrip", t1_f08_02_zigzag64 },
        { "T1_F08_03", "F08", "clz64_all_single_bit_positions", t1_f08_03_clz64_single_bits },
        { "T1_F08_04", "F08", "rice_estimate_k_monotonic_adaptation", t1_f08_04_rice_estimate_k },
        { "T1_F08_05", "F08", "rice_block_roundtrip_16_24_32b", t1_f08_05_rice_block_roundtrip },
        { "T1_F08_06", "F08", "rice_compression_gain_smooth", t1_f08_06_rice_compression_gain },
        /* F09 (5) */
        { "T1_F09_01", "F09", "dither_determinism_and_seed_diversity", t1_f09_01_dither_determinism },
        { "T1_F09_02", "F09", "dither_u32_collapse_free_65536", t1_f09_02_dither_collapse_free },
        { "T1_F09_03", "F09", "dither_tpdf_1lsb_p6b_stats", t1_f09_03_tpdf_1lsb_stats },
        { "T1_F09_04", "F09", "dither_tpdf_multibit_scaling", t1_f09_04_tpdf_multibit },
        { "T1_F09_05", "F09", "klimov_shamir_k16_cycle_and_ctrl_c2", t1_f09_05_ks_cycle_and_ctrl_c2 },
        /* F10 (6) */
        { "T1_F10_01", "F10", "f16_exhaustive_65536_f3_1", t1_f10_01_f16_exhaustive_f3_1 },
        { "T1_F10_02", "F10", "f16_exhaustive_65536_f73_36", t1_f10_02_f16_exhaustive_f73_36 },
        { "T1_F10_03", "F10", "f32_mirror_and_roundtrip", t1_f10_03_f32_mirror_roundtrip },
        { "T1_F10_04", "F10", "neg_ctrl_a_exact_collisions", t1_f10_04_neg_ctrl_a },
        { "T1_F10_05", "F10", "neg_ctrl_b_unified_codec_p3", t1_f10_05_neg_ctrl_b_unified },
        { "T1_F10_06", "F10", "neg_ctrl_b_payload_pipeline_p3", t1_f10_06_neg_ctrl_b_payload },
        /* F11 (5) */
        { "T1_F11_01", "F11", "batch_scalar_matches_elementwise_65536", t1_f11_01_batch_scalar_65536 },
        { "T1_F11_02", "F11", "batch_swar_matches_scalar_65536", t1_f11_02_batch_swar_65536 },
        { "T1_F11_03", "F11", "batch_avx2_matches_scalar_65536", t1_f11_03_batch_avx2_65536 },
        { "T1_F11_04", "F11", "avx2_simd_unsafe_guard", t1_f11_04_avx2_simd_unsafe },
        { "T1_F11_05", "F11", "cross_backend_fwd_inv_interop", t1_f11_05_cross_backend_interop },
        /* F12 (6) */
        { "T1_F12_01", "F12", "bist_canary_healthy_zero_fp", t1_f12_01_bist_healthy_zero_fp },
        { "T1_F12_02", "F12", "bist_canary_blind_16x16x3_exhaustive", t1_f12_02_bist_blind_768 },
        { "T1_F12_03", "F12", "bist_canary_seeded_mismatch_detection", t1_f12_03_bist_seeded_mismatch },
        { "T1_F12_04", "F12", "unified_frame_i16_all_8_signals", t1_f12_04_unified_i16_all_8_signals },
        { "T1_F12_05", "F12", "unified_frame_i32_16_24_32b_multich", t1_f12_05_unified_i32_multich },
        { "T1_F12_06", "F12", "bist_alu_syndrome_and_pre_f_law", t1_f12_06_alu_syndrome_and_pre_f_law }
    };
    return e2e_run_suite(1, cases, sizeof(cases) / sizeof(cases[0]));
}
