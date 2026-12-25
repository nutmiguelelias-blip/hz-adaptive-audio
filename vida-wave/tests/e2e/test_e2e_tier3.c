#include "e2e_common.h"

static int t3_p01_lifting_extremes_x_lpc(void) {
    const uint8_t depths[3] = { 16u, 24u, 32u };
    int32_t in[64 * 2], out[64 * 2];
    int64_t planar[64 * 2], res[64 * 2], rec[64 * 2];
    uint64_t rng = 301u;

    for (size_t di = 0u; di < 3u; ++di) {
        uint8_t bits = depths[di];
        e2e_gen_signal_i32(E2E_SIG_PHASE_OPP, in, 2u, 64u, bits, 0u, &rng);
        E2E_CHECK_EQ_ERR(vida_lifting_fwd_i32(in, planar, 2u, 64u, bits), VIDA_OK);

        for (uint8_t p = 0u; p < 8u; ++p) {
            for (size_t ch = 0u; ch < 2u; ++ch) {
                int64_t he[4] = { 0 }, hd[4] = { 0 };
                E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(planar + ch * 64u, res + ch * 64u, 64u, p, he), VIDA_OK);
                E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res + ch * 64u, rec + ch * 64u, 64u, p, hd), VIDA_OK);
            }
            E2E_CHECK_EQ_ERR(vida_lifting_inv_i32(rec, out, 2u, 64u, bits), VIDA_OK);
            E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);
        }
    }
    return 0;
}

static int t3_p02_lpc_x_rice_64b_escape(void) {
    /* Extreme 37-bit P3_DIFF4 residuals -> Rice -> decode -> LPC decode */
    int64_t in[64], res[64], res_dec[64], out[64];
    int64_t he[4] = { 0 }, hd[4] = { 0 };
    uint16_t words[2048];
    size_t wr = 0u, cons = 0u;

    for (size_t i = 0u; i < 64u; ++i) {
        in[i] = ((i & 1u) == 0u) ? 4294967295LL : -4294967295LL;
    }
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(in, res, 64u, VIDA_PRED_P3_DIFF4, he), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 64u, 32u, words, 2048u, &wr), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, wr, 64u, 32u, res_dec, &cons), VIDA_OK);
    E2E_CHECK_EQ_U64(cons, wr);
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(res_dec, out, 64u, VIDA_PRED_P3_DIFF4, hd), VIDA_OK);
    E2E_CHECK(memcmp(in, out, sizeof(in)) == 0);

    /* Smooth 1 kHz sine: P7_RES998 beats P0_ZERO in Rice words */
    int32_t s32[256];
    int64_t sine[256], r0[256], r7[256], d7[256], o7[256];
    uint64_t rng = 302u;
    e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 1u, 256u, 16u, 0u, &rng);
    for (size_t i = 0u; i < 256u; ++i) { sine[i] = (int64_t)s32[i]; }
    int64_t h0[4] = { 0 }, h7e[4] = { 0 }, h7d[4] = { 0 };
    size_t w0 = 0u, w7 = 0u;
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(sine, r0, 256u, VIDA_PRED_P0_ZERO, h0), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(sine, r7, 256u, VIDA_PRED_P7_RES998, h7e), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(r0, 256u, 16u, words, 2048u, &w0), VIDA_OK);
    E2E_CHECK_EQ_ERR(vida_rice_encode_block(r7, 256u, 16u, words, 2048u, &w7), VIDA_OK);
    E2E_CHECK(w7 < w0);
    E2E_CHECK_EQ_ERR(vida_rice_decode_block(words, w7, 256u, 16u, d7, &cons), VIDA_OK);
    E2E_CHECK_EQ_U64(cons, w7);
    E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(d7, o7, 256u, VIDA_PRED_P7_RES998, h7d), VIDA_OK);
    E2E_CHECK(memcmp(sine, o7, sizeof(sine)) == 0);
    return 0;
}

static int t3_p03_rice_x_post_vs_pre_rolling_c(void) {
    int32_t s32[256];
    int64_t pl[256], res[256], pre[256], dec[256], rec[256];
    uint16_t w_raw[2048], w_post[2048], w_inv[2048], w_pre[2048];
    uint64_t rng = 303u;
    size_t tot_post = 0u, tot_pre = 0u;
    int64_t he[4] = { 0 }, hd[4] = { 0 };

    for (uint16_t step = 0u; step < 8u; ++step) {
        uint16_t c = (uint16_t)(VIDA_WAVE_BASE_C + step);
        e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 1u, 256u, 16u, (size_t)step * 256u, &rng);
        for (size_t i = 0u; i < 256u; ++i) {
            pl[i] = (int64_t)s32[i];
            pre[i] = (int64_t)(int16_t)vida_f16_fwd((uint16_t)(int16_t)s32[i], c);
        }
        size_t l_raw = 0u, l_pre = 0u, cons = 0u;
        E2E_CHECK_EQ_ERR(vida_lpc_encode_channel(pl, res, 256u, VIDA_PRED_P2_DIFF2, he), VIDA_OK);
        E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 256u, 16u, w_raw, 2048u, &l_raw), VIDA_OK);
        vida_f16_fwd_batch_scalar(w_raw, w_post, l_raw, c);
        uint32_t syn = 0u;
        vida_f16_inv_batch_scalar(w_post, w_inv, l_raw, c, &syn);
        E2E_CHECK_EQ_U64(syn, 0u);
        E2E_CHECK(memcmp(w_raw, w_inv, l_raw * sizeof(uint16_t)) == 0);
        E2E_CHECK_EQ_ERR(vida_rice_decode_block(w_inv, l_raw, 256u, 16u, dec, &cons), VIDA_OK);
        E2E_CHECK_EQ_U64(cons, l_raw);
        E2E_CHECK_EQ_ERR(vida_lpc_decode_channel(dec, rec, 256u, VIDA_PRED_P2_DIFF2, hd), VIDA_OK);
        E2E_CHECK(memcmp(pl, rec, sizeof(pl)) == 0);

        E2E_CHECK_EQ_ERR(vida_rice_encode_block(pre, 256u, 16u, w_pre, 2048u, &l_pre), VIDA_OK);
        tot_post += l_raw;
        tot_pre += l_pre;
    }

    double bps_post = (double)tot_post * 16.0 / (8.0 * 256.0);
    double bps_pre = (double)tot_pre * 16.0 / (8.0 * 256.0);
    E2E_CHECK(bps_pre >= 15.5);
    E2E_CHECK((bps_pre - bps_post) >= 2.0);
    return 0;
}

static int t3_p04_post_entropy_x_3_backends(void) {
    int32_t s32[128];
    int64_t res[128];
    uint16_t raw[1024], sc[1024], sw[1024], ax[1024], bk[1024];
    uint64_t rng = 304u;

    for (uint16_t step = 0u; step < 16u; ++step) {
        uint16_t c = (uint16_t)(VIDA_WAVE_BASE_C + step);
        e2e_gen_signal_i32((enum e2e_sig_kind)(step % 8u), s32, 1u, 128u, 16u, (size_t)step * 128u, &rng);
        for (size_t i = 0u; i < 128u; ++i) { res[i] = (int64_t)s32[i]; }
        size_t len = 0u;
        E2E_CHECK_EQ_ERR(vida_rice_encode_block(res, 128u, 16u, raw, 1024u, &len), VIDA_OK);

        uint32_t syn = 0u;
        vida_f16_fwd_batch_scalar(raw, sc, len, c);
        vida_f16_fwd_batch_swar(raw, sw, len, c);
        E2E_CHECK(memcmp(sc, sw, len * sizeof(uint16_t)) == 0);
        vida_f16_inv_batch_swar(sc, bk, len, c, &syn);
        E2E_CHECK_EQ_U64(syn, 0u);
        E2E_CHECK(memcmp(raw, bk, len * sizeof(uint16_t)) == 0);

        if (vida_avx2_compiled()) {
            E2E_CHECK_EQ_ERR(vida_f16_fwd_batch_avx2(raw, ax, len, c, VIDA_FLAG_SIMD_SAVED), VIDA_OK);
            E2E_CHECK(memcmp(sc, ax, len * sizeof(uint16_t)) == 0);
            E2E_CHECK_EQ_ERR(vida_f16_inv_batch_avx2(sw, bk, len, c, VIDA_FLAG_SIMD_SAVED, &syn), VIDA_OK);
            E2E_CHECK_EQ_U64(syn, 0u);
            E2E_CHECK(memcmp(raw, bk, len * sizeof(uint16_t)) == 0);
        }
    }
    return 0;
}

static int t3_p05_dma_ring_wrap_x_multiframe(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    uint16_t *ring = e2e_u16_alloc_tight(512u);
    E2E_CHECK(enc && dec && ring);

    int32_t s32[128 * 2];
    int16_t in[128 * 2], out[128 * 2];
    uint16_t wire[1024], rx[1024];
    uint64_t rng = 305u;
    int rc = 0;

    if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 12u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 12u) != VIDA_OK ||
        vida_wave_dma_bind(enc, ring, 512u) != VIDA_OK) {
        rc = 1;
    }

    for (size_t f = 0u; f < 24u && rc == 0; ++f) {
        e2e_gen_signal_i32((f % 3u == 0u) ? E2E_SIG_SINE_1K : E2E_SIG_CHIRP,
                           s32, 2u, 128u, 16u, f * 128u, &rng);
        e2e_i32_to_i16(s32, in, 256u);
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;
        if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 1024u, &wlen) != VIDA_OK) {
            rc = 1;
            break;
        }
        /* Stream encoded frame through wrapping 512-word DMA ring in chunks <= 256 */
        size_t sent = 0u, recvd = 0u;
        while (sent < wlen || recvd < wlen) {
            if (sent < wlen) {
                size_t space = enc->dma_ring.capacity - enc->dma_ring.count;
                size_t rem = wlen - sent;
                size_t chunk = (rem < space) ? rem : space;
                if (chunk > 173u) { chunk = 173u; }
                if (chunk > 0u) {
                    if (vida_wave_dma_write(enc, wire + sent, chunk) != VIDA_OK) { rc = 1; break; }
                    sent += chunk;
                }
            }
            if (recvd < wlen && enc->dma_ring.count > 0u) {
                size_t chunk = enc->dma_ring.count;
                if (chunk > 113u) { chunk = 113u; }
                if (vida_wave_dma_read(enc, rx + recvd, chunk) != VIDA_OK) { rc = 1; break; }
                recvd += chunk;
            }
        }
        if (rc != 0 ||
            vida_wave_decode_frame_i16(dec, rx, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
            ofr != 128u || bist.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
            rc = 1;
        }
    }

    free(ring);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p06_reset_midstream_lpc_and_fid(void) {
    struct vida_wave_ctx *ctx_a = e2e_ctx_alloc();
    struct vida_wave_ctx *ctx_b = e2e_ctx_alloc();
    E2E_CHECK(ctx_a && ctx_b);

    int32_t s32[128 * 2];
    int16_t in[128 * 2];
    uint16_t w_tmp[2048], w_a[2048], w_b[2048];
    size_t l_tmp = 0u, l_a = 0u, l_b = 0u;
    uint64_t rng = 306u;
    int rc = 0;

    if (vida_wave_init(ctx_a, 2u, 16u, VIDA_FLAG_NONE, 44u) != VIDA_OK ||
        vida_wave_init(ctx_b, 2u, 16u, VIDA_FLAG_NONE, 44u) != VIDA_OK) {
        rc = 1;
    } else {
        ctx_a->predictor_mode = VIDA_PRED_P7_RES998;
        ctx_b->predictor_mode = VIDA_PRED_P7_RES998;
        for (size_t f = 0u; f < 5u && rc == 0; ++f) {
            e2e_gen_signal_i32(E2E_SIG_SEISMIC_PS, s32, 2u, 128u, 16u, f * 128u, &rng);
            e2e_i32_to_i16(s32, in, 256u);
            if (vida_wave_encode_frame_i16(ctx_a, in, 128u, w_tmp, 2048u, &l_tmp) != VIDA_OK) {
                rc = 1;
            }
        }
        if (rc == 0) {
            e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 2u, 128u, 16u, 0u, &rng);
            e2e_i32_to_i16(s32, in, 256u);
            if (vida_wave_reset(ctx_a) != VIDA_OK) {
                rc = 1;
            } else {
                ctx_a->predictor_mode = VIDA_PRED_P7_RES998;
                if (vida_wave_encode_frame_i16(ctx_a, in, 128u, w_a, 2048u, &l_a) != VIDA_OK ||
                    vida_wave_encode_frame_i16(ctx_b, in, 128u, w_b, 2048u, &l_b) != VIDA_OK ||
                    l_a != l_b || memcmp(w_a, w_b, l_a * sizeof(uint16_t)) != 0) {
                    rc = 1;
                }
            }
        }
    }

    e2e_ctx_free(ctx_a);
    e2e_ctx_free(ctx_b);
    return rc;
}

static int t3_p07_pred_auto_all_signals_depths_ch(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    int32_t *in = e2e_i32_alloc_tight(128u * 16u);
    int32_t *out = e2e_i32_alloc_tight(128u * 16u);
    uint16_t *wire = e2e_u16_alloc_tight(32768u);
    E2E_CHECK(enc && dec && in && out && wire);

    const uint8_t chs[5] = { 1u, 2u, 3u, 7u, 16u };
    const uint8_t depths[3] = { 16u, 24u, 32u };
    const enum e2e_sig_kind sigs[5] = {
        E2E_SIG_SILENCE, E2E_SIG_SINE_1K, E2E_SIG_SEISMIC_PS,
        E2E_SIG_DETECTOR_TRANSIENT, E2E_SIG_PHASE_OPP
    };
    uint64_t rng = 307u;
    int rc = 0;

    for (size_t ci = 0u; ci < 5u && rc == 0; ++ci) {
        for (size_t di = 0u; di < 3u && rc == 0; ++di) {
            uint8_t c = chs[ci];
            uint8_t b = depths[di];
            enum e2e_sig_kind sk = sigs[(ci + di) % 5u];
            e2e_gen_signal_i32(sk, in, c, 128u, b, 0u, &rng);
            if (vida_wave_init(enc, c, b, VIDA_FLAG_NONE, 5u) != VIDA_OK ||
                vida_wave_init(dec, c, b, VIDA_FLAG_NONE, 5u) != VIDA_OK) {
                rc = 1;
                break;
            }
            enc->predictor_mode = VIDA_PRED_AUTO;
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i32(enc, in, 128u, wire, 32768u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i32(dec, wire, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u ||
                memcmp(in, out, 128u * (size_t)c * sizeof(int32_t)) != 0) {
                rc = 1;
            }
        }
    }

    /* AUTO strictly beats P0_ZERO on 1 kHz sine and seismic */
    if (rc == 0) {
        const enum e2e_sig_kind cmp_s[2] = { E2E_SIG_SINE_1K, E2E_SIG_SEISMIC_PS };
        const size_t cmp_off[2] = { 0u, 1500u };
        for (size_t si = 0u; si < 2u && rc == 0; ++si) {
            e2e_gen_signal_i32(cmp_s[si], in, 2u, 256u, 16u, cmp_off[si], &rng);
            size_t w_auto = 0u, w_p0 = 0u;
            if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 5u) != VIDA_OK) { rc = 1; break; }
            enc->predictor_mode = VIDA_PRED_AUTO;
            if (vida_wave_encode_frame_i32(enc, in, 256u, wire, 32768u, &w_auto) != VIDA_OK) { rc = 1; break; }
            if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 5u) != VIDA_OK) { rc = 1; break; }
            enc->predictor_mode = VIDA_PRED_P0_ZERO;
            if (vida_wave_encode_frame_i32(enc, in, 256u, wire, 32768u, &w_p0) != VIDA_OK) { rc = 1; break; }
            if (w_auto >= w_p0) {
                E2E_SET_DETAIL("sig %zu: AUTO (%zu) did not beat P0 (%zu)", si, w_auto, w_p0);
                rc = 1;
            }
        }
    }

    free(in);
    free(out);
    free(wire);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p08_simd_saved_vs_kernel_safe_interop(void) {
    struct vida_wave_ctx *enc_ks = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_ax = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_ks = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_ax = e2e_ctx_alloc();
    E2E_CHECK(enc_ks && enc_ax && dec_ks && dec_ax);

    int32_t s32[256 * 2];
    int16_t in[256 * 2], out1[256 * 2], out2[256 * 2];
    uint16_t w_ks[4096], w_ax[4096];
    uint64_t rng = 308u;
    int rc = 0;

    if (vida_wave_init(enc_ks, 2u, 16u, VIDA_FLAG_NONE, 88u) != VIDA_OK ||
        vida_wave_init(enc_ax, 2u, 16u, VIDA_FLAG_SIMD_SAVED, 88u) != VIDA_OK ||
        vida_wave_init(dec_ks, 2u, 16u, VIDA_FLAG_NONE, 88u) != VIDA_OK ||
        vida_wave_init(dec_ax, 2u, 16u, VIDA_FLAG_SIMD_SAVED, 88u) != VIDA_OK) {
        rc = 1;
    }

    for (size_t f = 0u; f < 4u && rc == 0; ++f) {
        e2e_gen_signal_i32(E2E_SIG_CHIRP, s32, 2u, 256u, 16u, f * 256u, &rng);
        e2e_i32_to_i16(s32, in, 512u);
        size_t l_ks = 0u, l_ax = 0u, ofr1 = 0u, ofr2 = 0u;
        vida_wave_bist_report_t b1, b2;
        if (vida_wave_encode_frame_i16(enc_ks, in, 256u, w_ks, 4096u, &l_ks) != VIDA_OK ||
            vida_wave_encode_frame_i16(enc_ax, in, 256u, w_ax, 4096u, &l_ax) != VIDA_OK ||
            l_ks != l_ax || memcmp(w_ks, w_ax, l_ks * sizeof(uint16_t)) != 0 ||
            vida_wave_decode_frame_i16(dec_ax, w_ks, l_ks, out1, 256u, &ofr1, &b1) != VIDA_OK ||
            vida_wave_decode_frame_i16(dec_ks, w_ax, l_ax, out2, 256u, &ofr2, &b2) != VIDA_OK ||
            ofr1 != 256u || ofr2 != 256u || b1.ok != 1u || b2.ok != 1u ||
            memcmp(in, out1, sizeof(in)) != 0 || memcmp(in, out2, sizeof(in)) != 0) {
            rc = 1;
        }
    }

    e2e_ctx_free(enc_ks);
    e2e_ctx_free(enc_ax);
    e2e_ctx_free(dec_ks);
    e2e_ctx_free(dec_ax);
    return rc;
}

static int t3_p09_hybrid_dither_x_bist(void) {
    struct vida_wave_ctx *enc1 = e2e_ctx_alloc();
    struct vida_wave_ctx *enc2 = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc1 && enc2 && dec);

    int32_t s32[256 * 2];
    int16_t in[256 * 2], out[256 * 2];
    uint16_t w1[4096], w2[4096];
    const enum e2e_sig_kind sigs[2] = { E2E_SIG_SINE_1K, E2E_SIG_SEISMIC_PS };
    const uint8_t dbs[4] = { 0u, 1u, 2u, 4u };
    uint64_t rng = 309u;
    int rc = 0;

    for (size_t si = 0u; si < 2u && rc == 0; ++si) {
        e2e_gen_signal_i32(sigs[si], s32, 2u, 256u, 16u, 0u, &rng);
        e2e_i32_to_i16(s32, in, 512u);
        for (size_t di = 0u; di < 4u && rc == 0; ++di) {
            uint8_t b = dbs[di];
            if (vida_wave_init(enc1, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 0xCAFE1234ULL) != VIDA_OK ||
                vida_wave_init(enc2, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 0xCAFE1234ULL) != VIDA_OK ||
                vida_wave_init(dec, 2u, 16u, VIDA_FLAG_HYBRID_DITHER, 0xCAFE1234ULL) != VIDA_OK) {
                rc = 1;
                break;
            }
            enc1->dither_bits = b;
            enc2->dither_bits = b;
            dec->dither_bits = b;
            size_t l1 = 0u, l2 = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i16(enc1, in, 256u, w1, 4096u, &l1) != VIDA_OK ||
                vida_wave_encode_frame_i16(enc2, in, 256u, w2, 4096u, &l2) != VIDA_OK ||
                l1 != l2 || memcmp(w1, w2, l1 * sizeof(uint16_t)) != 0 ||
                vida_wave_decode_frame_i16(dec, w1, l1, out, 256u, &ofr, &bist) != VIDA_OK ||
                ofr != 256u || bist.ok != 1u) {
                rc = 1;
                break;
            }
            int64_t max_e = 0;
            for (size_t i = 0u; i < 512u; ++i) {
                int64_t d = (int64_t)in[i] - (int64_t)out[i];
                if (d < 0) { d = -d; }
                if (d > max_e) { max_e = d; }
            }
            if ((b == 0u && max_e != 0) || (b > 0u && max_e > (1LL << (b + 2u)))) {
                rc = 1;
            }
        }
    }

    e2e_ctx_free(enc1);
    e2e_ctx_free(enc2);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p10_dither_synth_x_lossless(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    vida_wave_dither_state_t st;
    vida_dither_init(&st, 0x31003100ULL);
    int32_t in[128 * 2], out[128 * 2];
    uint16_t wire[8192];
    const uint8_t depths[3] = { 16u, 24u, 32u };
    const uint8_t preds[9] = { 0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, VIDA_PRED_AUTO };
    int rc = 0;

    for (size_t di = 0u; di < 3u && rc == 0; ++di) {
        uint8_t b = depths[di];
        for (size_t i = 0u; i < 256u; ++i) {
            uint32_t u = vida_dither_next_u32(&st);
            int32_t tpdf = vida_dither_tpdf(&st, 4u);
            if (b == 16u) {
                in[i] = (int32_t)(int16_t)(uint16_t)(u ^ (uint32_t)tpdf);
            } else if (b == 24u) {
                int32_t v = (int32_t)(u & 0x00FFFFFFu);
                if (v >= 0x00800000) { v -= 0x01000000; }
                in[i] = v;
            } else {
                in[i] = (int32_t)u;
            }
        }
        for (size_t pi = 0u; pi < 9u && rc == 0; ++pi) {
            if (vida_wave_init(enc, 2u, b, VIDA_FLAG_NONE, 1u) != VIDA_OK ||
                vida_wave_init(dec, 2u, b, VIDA_FLAG_NONE, 1u) != VIDA_OK) {
                rc = 1;
                break;
            }
            enc->predictor_mode = preds[pi];
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i32(enc, in, 128u, wire, 8192u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i32(dec, wire, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
                rc = 1;
            }
        }
    }

    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p11_midstream_dma_corrupt_recovery(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    uint16_t *ring = e2e_u16_alloc_tight(4096u);
    E2E_CHECK(enc && dec && ring);

    int32_t s32[128 * 2];
    int16_t in[128 * 2], out[128 * 2];
    uint16_t wire[2048], rx[2048], probe[2048];
    uint64_t rng = 311u;
    int rc = 0;

    if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 61u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 61u) != VIDA_OK ||
        vida_wave_dma_bind(enc, ring, 4096u) != VIDA_OK) {
        rc = 1;
    }

    /* Stream 5 healthy frames through dma_ring */
    for (size_t f = 0u; f < 5u && rc == 0; ++f) {
        e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 2u, 128u, 16u, f * 128u, &rng);
        e2e_i32_to_i16(s32, in, 256u);
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;
        if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 2048u, &wlen) != VIDA_OK ||
            vida_wave_dma_write(enc, wire, wlen) != VIDA_OK ||
            vida_wave_dma_read(enc, rx, wlen) != VIDA_OK ||
            vida_wave_decode_frame_i16(dec, rx, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
            ofr != 128u || bist.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
            rc = 1;
        }
    }

    /* Frame #5: encode, transport through dma_ring, corrupt live embedded canary (opaque-box discovery) */
    if (rc == 0) {
        e2e_gen_signal_i32(E2E_SIG_CHIRP, s32, 2u, 128u, 16u, 5u * 128u, &rng);
        e2e_i32_to_i16(s32, in, 256u);
        size_t wlen = 0u, ofr = 0u;
        if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 2048u, &wlen) != VIDA_OK ||
            vida_wave_dma_write(enc, wire, wlen) != VIDA_OK ||
            vida_wave_dma_read(enc, rx, wlen) != VIDA_OK) {
            rc = 1;
        } else {
            /* Full-bus SA0 on bit 0 must fail */
            memcpy(probe, rx, wlen * sizeof(uint16_t));
            for (size_t i = 0u; i < wlen; ++i) { probe[i] = (uint16_t)(probe[i] & ~1u); }
            vida_wave_bist_report_t bist_sa0;
            vida_wave_err_t esa0 = vida_wave_decode_frame_i16(dec, probe, wlen, out, 128u, &ofr, &bist_sa0);
            if (esa0 == VIDA_OK) { rc = 1; }

            /* Discover a live canary word opaque-box and verify BIST_DMA + last_bist sync */
            bool found_canary_bist = false;
            for (size_t idx = 0u; idx < wlen && !found_canary_bist; ++idx) {
                memcpy(probe, rx, wlen * sizeof(uint16_t));
                probe[idx] = (uint16_t)(probe[idx] ^ 1u);
                vida_wave_bist_report_t btest;
                vida_wave_err_t et = vida_wave_decode_frame_i16(dec, probe, wlen, out, 128u, &ofr, &btest);
                if (et == VIDA_ERR_BIST_DMA && btest.ok == 0u && dec->last_bist.ok == 0u) {
                    found_canary_bist = true;
                }
            }
            if (!found_canary_bist) { rc = 1; }
        }
    }

    /* Reset both contexts and recover cleanly for 5 new frames */
    if (rc == 0) {
        if (vida_wave_reset(enc) != VIDA_OK || vida_wave_reset(dec) != VIDA_OK) {
            rc = 1;
        }
        for (size_t f = 0u; f < 5u && rc == 0; ++f) {
            e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 2u, 128u, 16u, f * 128u, &rng);
            e2e_i32_to_i16(s32, in, 256u);
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 2048u, &wlen) != VIDA_OK ||
                vida_wave_dma_write(enc, wire, wlen) != VIDA_OK ||
                vida_wave_dma_read(enc, rx, wlen) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec, rx, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
                rc = 1;
            }
        }
    }

    free(ring);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p12_bypass_bij_length_invariance(void) {
    struct vida_wave_ctx *enc_d = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_d = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_b = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_b = e2e_ctx_alloc();
    E2E_CHECK(enc_d && dec_d && enc_b && dec_b);

    int32_t in[128 * 2], o1[128 * 2], o2[128 * 2];
    uint16_t w1[4096], w2[4096];
    const uint8_t depths[2] = { 16u, 24u };
    uint64_t rng = 312u;
    int rc = 0;

    for (size_t di = 0u; di < 2u && rc == 0; ++di) {
        uint8_t b = depths[di];
        if (vida_wave_init(enc_d, 2u, b, VIDA_FLAG_NONE, 7u) != VIDA_OK ||
            vida_wave_init(dec_d, 2u, b, VIDA_FLAG_NONE, 7u) != VIDA_OK ||
            vida_wave_init(enc_b, 2u, b, VIDA_FLAG_BYPASS_BIJ, 7u) != VIDA_OK ||
            vida_wave_init(dec_b, 2u, b, VIDA_FLAG_BYPASS_BIJ, 7u) != VIDA_OK) {
            rc = 1;
            break;
        }
        for (size_t f = 0u; f < 4u && rc == 0; ++f) {
            e2e_gen_signal_i32(E2E_SIG_SINE_1K, in, 2u, 128u, b, f * 128u, &rng);
            size_t l1 = 0u, l2 = 0u, of1 = 0u, of2 = 0u;
            vida_wave_bist_report_t b1, b2;
            if (vida_wave_encode_frame_i32(enc_d, in, 128u, w1, 4096u, &l1) != VIDA_OK ||
                vida_wave_encode_frame_i32(enc_b, in, 128u, w2, 4096u, &l2) != VIDA_OK ||
                l1 != l2 || memcmp(w1, w2, l1 * sizeof(uint16_t)) == 0 ||
                vida_wave_decode_frame_i32(dec_d, w1, l1, o1, 128u, &of1, &b1) != VIDA_OK ||
                vida_wave_decode_frame_i32(dec_b, w2, l2, o2, 128u, &of2, &b2) != VIDA_OK ||
                of1 != 128u || of2 != 128u ||
                memcmp(in, o1, sizeof(in)) != 0 || memcmp(in, o2, sizeof(in)) != 0) {
                rc = 1;
            }
        }
    }

    e2e_ctx_free(enc_d);
    e2e_ctx_free(dec_d);
    e2e_ctx_free(enc_b);
    e2e_ctx_free(dec_b);
    return rc;
}

static int t3_p13_cross_api_i16_i32_multiframe(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    int32_t *in32 = e2e_i32_alloc_tight(128u * 16u);
    int32_t *out32 = e2e_i32_alloc_tight(128u * 16u);
    int16_t *in16 = e2e_i16_alloc_tight(128u * 16u);
    int16_t *out16 = e2e_i16_alloc_tight(128u * 16u);
    uint16_t *wire = e2e_u16_alloc_tight(32768u);
    E2E_CHECK(enc && dec && in32 && out32 && in16 && out16 && wire);

    const uint8_t chs[5] = { 1u, 2u, 3u, 5u, 16u };
    uint64_t rng = 313u;
    int rc = 0;

    for (size_t ci = 0u; ci < 5u && rc == 0; ++ci) {
        uint8_t c = chs[ci];
        /* encode_i16 -> decode_i32 across 4 consecutive frames */
        if (vida_wave_init(enc, c, 16u, VIDA_FLAG_NONE, 13u) != VIDA_OK ||
            vida_wave_init(dec, c, 16u, VIDA_FLAG_NONE, 13u) != VIDA_OK) { rc = 1; break; }
        for (size_t f = 0u; f < 4u && rc == 0; ++f) {
            e2e_gen_signal_i32(E2E_SIG_DETECTOR_TRANSIENT, in32, c, 128u, 16u, f * 128u, &rng);
            e2e_i32_to_i16(in32, in16, 128u * (size_t)c);
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i16(enc, in16, 128u, wire, 32768u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i32(dec, wire, wlen, out32, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u ||
                memcmp(in32, out32, 128u * (size_t)c * sizeof(int32_t)) != 0) {
                rc = 1;
            }
        }
        /* encode_i32 -> decode_i16 across 4 consecutive frames */
        if (rc == 0) {
            if (vida_wave_init(enc, c, 16u, VIDA_FLAG_NONE, 14u) != VIDA_OK ||
                vida_wave_init(dec, c, 16u, VIDA_FLAG_NONE, 14u) != VIDA_OK) { rc = 1; break; }
            for (size_t f = 0u; f < 4u && rc == 0; ++f) {
                e2e_gen_signal_i32(E2E_SIG_CHIRP, in32, c, 128u, 16u, f * 128u, &rng);
                e2e_i32_to_i16(in32, in16, 128u * (size_t)c);
                size_t wlen = 0u, ofr = 0u;
                vida_wave_bist_report_t bist;
                if (vida_wave_encode_frame_i32(enc, in32, 128u, wire, 32768u, &wlen) != VIDA_OK ||
                    vida_wave_decode_frame_i16(dec, wire, wlen, out16, 128u, &ofr, &bist) != VIDA_OK ||
                    ofr != 128u || bist.ok != 1u ||
                    memcmp(in16, out16, 128u * (size_t)c * sizeof(int16_t)) != 0) {
                    rc = 1;
                }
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

static int t3_p14_nospc_midstream_retry(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    int32_t s32[128 * 2];
    int16_t in[128 * 2], out[128 * 2];
    uint16_t wire[4096];
    uint64_t rng = 314u;
    int rc = 0;

    if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 9u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 9u) != VIDA_OK) {
        rc = 1;
    }

    for (size_t f = 0u; f < 6u && rc == 0; ++f) {
        e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 2u, 128u, 16u, f * 128u, &rng);
        e2e_i32_to_i16(s32, in, 256u);
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;

        if (f == 3u) {
            uint16_t *small = e2e_u16_alloc_tight(64u);
            E2E_CHECK(small != NULL);
            uint32_t fid_pre = enc->frame_id;
            vida_wave_err_t en = vida_wave_encode_frame_i16(enc, in, 128u, small, 64u, &wlen);
            free(small);
            if (en != VIDA_ERR_NOSPC || enc->frame_id != fid_pre) {
                rc = 1;
                break;
            }
        }

        if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 4096u, &wlen) != VIDA_OK ||
            vida_wave_decode_frame_i16(dec, wire, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
            ofr != 128u || bist.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
            rc = 1;
        }
    }

    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p15_per_frame_predictor_switching(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    int32_t in[128 * 2], out[128 * 2];
    uint16_t wire[8192];
    const uint8_t modes[9] = { 0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, VIDA_PRED_AUTO };
    uint64_t rng = 315u;
    int rc = 0;

    if (vida_wave_init(enc, 2u, 24u, VIDA_FLAG_NONE, 15u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 24u, VIDA_FLAG_NONE, 15u) != VIDA_OK) {
        rc = 1;
    } else {
        dec->predictor_mode = VIDA_PRED_AUTO;
        for (size_t f = 0u; f < 9u && rc == 0; ++f) {
            enc->predictor_mode = modes[f];
            e2e_gen_signal_i32((enum e2e_sig_kind)(f % 8u), in, 2u, 128u, 24u, f * 128u, &rng);
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i32(enc, in, 128u, wire, 8192u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i32(dec, wire, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
                rc = 1;
            }
        }
    }

    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p16_variable_frame_lengths(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    const size_t flens[8] = { 1u, 7u, 63u, 64u, 65u, 128u, 255u, 256u };
    int32_t in[256 * 3], out[256 * 3];
    uint16_t wire[16384];
    uint64_t rng = 316u;
    size_t offset = 0u;
    int rc = 0;

    if (vida_wave_init(enc, 3u, 24u, VIDA_FLAG_NONE, 16u) != VIDA_OK ||
        vida_wave_init(dec, 3u, 24u, VIDA_FLAG_NONE, 16u) != VIDA_OK) {
        rc = 1;
    }

    for (size_t fi = 0u; fi < 8u && rc == 0; ++fi) {
        size_t f = flens[fi];
        e2e_gen_signal_i32(E2E_SIG_SEISMIC_PS, in, 3u, f, 24u, offset, &rng);
        offset += f;
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;
        if (vida_wave_encode_frame_i32(enc, in, f, wire, 16384u, &wlen) != VIDA_OK ||
            vida_wave_decode_frame_i32(dec, wire, wlen, out, f, &ofr, &bist) != VIDA_OK ||
            ofr != f || bist.ok != 1u ||
            memcmp(in, out, f * 3u * sizeof(int32_t)) != 0) {
            rc = 1;
        }
    }

    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p17_frame_id_rollover_x_simd_bist(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    E2E_CHECK(enc && dec);

    int32_t s32[128 * 2];
    int16_t in[128 * 2], out[128 * 2];
    uint16_t wire[4096];
    uint64_t rng = 317u;
    int rc = 0;

    if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_SIMD_SAVED, 17u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 16u, VIDA_FLAG_SIMD_SAVED, 17u) != VIDA_OK) {
        rc = 1;
    } else {
        enc->frame_id = 65498u;
        dec->frame_id = 65498u;
        for (size_t f = 0u; f < 5u && rc == 0; ++f) {
            e2e_gen_signal_i32(E2E_SIG_CHIRP, s32, 2u, 128u, 16u, f * 128u, &rng);
            e2e_i32_to_i16(s32, in, 256u);
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 4096u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec, wire, wlen, out, 128u, &ofr, &bist) != VIDA_OK ||
                ofr != 128u || bist.ok != 1u || bist.alu_syndrome != 0u ||
                memcmp(in, out, sizeof(in)) != 0) {
                rc = 1;
            }
        }
    }

    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return rc;
}

static int t3_p18_dual_interleaved_contexts(void) {
    struct vida_wave_ctx *ea = e2e_ctx_alloc();
    struct vida_wave_ctx *da = e2e_ctx_alloc();
    struct vida_wave_ctx *eb = e2e_ctx_alloc();
    struct vida_wave_ctx *db = e2e_ctx_alloc();
    uint16_t *ring_a = e2e_u16_alloc_tight(4096u);
    uint16_t *ring_b = e2e_u16_alloc_tight(16384u);
    E2E_CHECK(ea && da && eb && db && ring_a && ring_b);

    int32_t s32a[128 * 2], inb[128 * 5], outb[128 * 5];
    int16_t ina[128 * 2], outa[128 * 2];
    uint16_t wa[2048], rxa[2048], wb[8192], rxb[8192];
    uint64_t rng_a = 3181u, rng_b = 3182u;
    int rc = 0;

    if (vida_wave_init(ea, 2u, 16u, VIDA_FLAG_NONE, 100u) != VIDA_OK ||
        vida_wave_init(da, 2u, 16u, VIDA_FLAG_NONE, 100u) != VIDA_OK ||
        vida_wave_init(eb, 5u, 32u, VIDA_FLAG_SIMD_SAVED, 200u) != VIDA_OK ||
        vida_wave_init(db, 5u, 32u, VIDA_FLAG_SIMD_SAVED, 200u) != VIDA_OK ||
        vida_wave_dma_bind(ea, ring_a, 4096u) != VIDA_OK ||
        vida_wave_dma_bind(eb, ring_b, 16384u) != VIDA_OK) {
        rc = 1;
    }

    for (size_t f = 0u; f < 8u && rc == 0; ++f) {
        e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32a, 2u, 128u, 16u, f * 128u, &rng_a);
        e2e_i32_to_i16(s32a, ina, 256u);
        e2e_gen_signal_i32(E2E_SIG_DETECTOR_TRANSIENT, inb, 5u, 128u, 32u, f * 128u, &rng_b);

        size_t la = 0u, lb = 0u, oa = 0u, ob = 0u;
        vida_wave_bist_report_t ba, bb;
        if (vida_wave_encode_frame_i16(ea, ina, 128u, wa, 2048u, &la) != VIDA_OK ||
            vida_wave_encode_frame_i32(eb, inb, 128u, wb, 8192u, &lb) != VIDA_OK ||
            vida_wave_dma_write(ea, wa, la) != VIDA_OK ||
            vida_wave_dma_write(eb, wb, lb) != VIDA_OK ||
            vida_wave_dma_read(ea, rxa, la) != VIDA_OK ||
            vida_wave_dma_read(eb, rxb, lb) != VIDA_OK ||
            vida_wave_decode_frame_i16(da, rxa, la, outa, 128u, &oa, &ba) != VIDA_OK ||
            vida_wave_decode_frame_i32(db, rxb, lb, outb, 128u, &ob, &bb) != VIDA_OK ||
            oa != 128u || ob != 128u || ba.ok != 1u || bb.ok != 1u ||
            memcmp(ina, outa, sizeof(ina)) != 0 || memcmp(inb, outb, sizeof(inb)) != 0) {
            rc = 1;
        }
    }

    free(ring_a);
    free(ring_b);
    e2e_ctx_free(ea);
    e2e_ctx_free(da);
    e2e_ctx_free(eb);
    e2e_ctx_free(db);
    return rc;
}

int main(void) {
    const e2e_case_t cases[] = {
        { "T3_P01", "F06xF07", "lifting_extremes_x_all_8_lpc_presets", t3_p01_lifting_extremes_x_lpc },
        { "T3_P02", "F07xF08", "lpc_residuals_x_rice_64b_escape", t3_p02_lpc_x_rice_64b_escape },
        { "T3_P03", "F08xF10", "rice_x_post_vs_pre_bijection_rolling_c", t3_p03_rice_x_post_vs_pre_rolling_c },
        { "T3_P04", "F10xF11", "post_entropy_f_x_3_backends_rolling_c", t3_p04_post_entropy_x_3_backends },
        { "T3_P05", "F05xF12", "dma_ring_wrap_x_multiframe_codec", t3_p05_dma_ring_wrap_x_multiframe },
        { "T3_P06", "F05xF07", "reset_midstream_x_lpc_hist_and_frame_id", t3_p06_reset_midstream_lpc_and_fid },
        { "T3_P07", "F06xF12", "pred_auto_x_all_signals_depths_channels", t3_p07_pred_auto_all_signals_depths_ch },
        { "T3_P08", "F11xF12", "simd_saved_vs_kernel_safe_frame_interop", t3_p08_simd_saved_vs_kernel_safe_interop },
        { "T3_P09", "F09xF12", "hybrid_dither_x_unified_frame_bist", t3_p09_hybrid_dither_x_bist },
        { "T3_P10", "F09xF06", "dither_synth_vectors_x_full_lossless_codec", t3_p10_dither_synth_x_lossless },
        { "T3_P11", "F05xF12", "midstream_dma_corruption_and_recovery", t3_p11_midstream_dma_corrupt_recovery },
        { "T3_P12", "F10xF12", "bypass_bij_vs_default_length_invariance", t3_p12_bypass_bij_length_invariance },
        { "T3_P13", "F06xF12", "cross_api_i16_i32_odd_even_multiframe", t3_p13_cross_api_i16_i32_multiframe },
        { "T3_P14", "F05xF08", "nospc_midstream_retry_state_integrity", t3_p14_nospc_midstream_retry },
        { "T3_P15", "F07xF12", "per_frame_predictor_mode_switching", t3_p15_per_frame_predictor_switching },
        { "T3_P16", "F06xF08", "variable_frame_lengths_in_stream", t3_p16_variable_frame_lengths },
        { "T3_P17", "F10xF11", "frame_id_rollover_x_simd_saved_bist", t3_p17_frame_id_rollover_x_simd_bist },
        { "T3_P18", "F05xF12", "dual_interleaved_contexts_zero_global_state", t3_p18_dual_interleaved_contexts }
    };
    return e2e_run_suite(3, cases, sizeof(cases) / sizeof(cases[0]));
}
