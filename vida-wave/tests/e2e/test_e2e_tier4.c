#include "e2e_common.h"

static int dma_pipe_frame(struct vida_wave_ctx *ring_ctx,
                          const uint16_t *tx,
                          uint16_t *rx,
                          size_t words) {
    size_t sent = 0u, recvd = 0u;
    while (sent < words || recvd < words) {
        if (sent < words) {
            size_t space = ring_ctx->dma_ring.capacity - ring_ctx->dma_ring.count;
            size_t rem = words - sent;
            size_t chunk = (rem < space) ? rem : space;
            if (chunk > 317u) { chunk = 317u; }
            if (chunk > 0u) {
                if (vida_wave_dma_write(ring_ctx, tx + sent, chunk) != VIDA_OK) {
                    return 1;
                }
                sent += chunk;
            }
        }
        if (recvd < words && ring_ctx->dma_ring.count > 0u) {
            size_t chunk = ring_ctx->dma_ring.count;
            if (chunk > 211u) { chunk = 211u; }
            if (vida_wave_dma_read(ring_ctx, rx + recvd, chunk) != VIDA_OK) {
                return 1;
            }
            recvd += chunk;
        }
    }
    return 0;
}

/* =========================================================================
 * Scenario 1 — Studio Audio Mastering Pipeline (16b Stereo + 8-ch 24b + RTF)
 * ========================================================================= */
static int t4_s1_studio_audio_mastering(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    uint16_t *ring = e2e_u16_alloc_tight(2048u);
    int32_t *pcm32 = e2e_i32_alloc_tight(256u * 8u);
    int32_t *out32 = e2e_i32_alloc_tight(256u * 8u);
    int16_t *pcm16 = e2e_i16_alloc_tight(256u * 2u);
    int16_t *out16 = e2e_i16_alloc_tight(256u * 2u);
    uint16_t *wire = e2e_u16_alloc_tight(16384u);
    uint16_t *rx = e2e_u16_alloc_tight(16384u);
    E2E_CHECK(enc && dec && ring && pcm32 && out32 && pcm16 && out16 && wire && rx);

    int rc = 0;
    uint64_t rng = 4001u;

    /* Part A: 0.5 s @ 48 kHz 16-bit stereo mastering (24,000 stereo frames = 95 packets) */
    if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 101u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 101u) != VIDA_OK ||
        vida_wave_dma_bind(enc, ring, 2048u) != VIDA_OK) {
        rc = 1;
    }

    size_t total_frames_done = 0u;
    size_t total_words_stereo = 0u;
    size_t packet_idx = 0u;
    while (total_frames_done < 24000u && rc == 0) {
        size_t flen = (24000u - total_frames_done >= 256u) ? 256u : (24000u - total_frames_done);
        enum e2e_sig_kind sk = E2E_SIG_SINE_1K;
        if (packet_idx < 10u) {
            sk = E2E_SIG_SILENCE;
        } else if (packet_idx < 40u) {
            sk = E2E_SIG_SINE_1K;
        } else if (packet_idx < 70u) {
            sk = E2E_SIG_CHIRP;
        } else if (packet_idx < 80u) {
            sk = E2E_SIG_IMPULSE;
        } else if (packet_idx < 84u) {
            sk = E2E_SIG_PHASE_OPP;
        } else {
            sk = E2E_SIG_SINE_1K;
        }
        e2e_gen_signal_i32(sk, pcm32, 2u, flen, 16u, total_frames_done, &rng);
        e2e_i32_to_i16(pcm32, pcm16, flen * 2u);

        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;
        if (vida_wave_encode_frame_i16(enc, pcm16, flen, wire, 16384u, &wlen) != VIDA_OK ||
            dma_pipe_frame(enc, wire, rx, wlen) != 0 ||
            vida_wave_decode_frame_i16(dec, rx, wlen, out16, flen, &ofr, &bist) != VIDA_OK ||
            ofr != flen || bist.ok != 1u || bist.alu_syndrome != 0u ||
            memcmp(pcm16, out16, flen * 2u * sizeof(int16_t)) != 0) {
            E2E_SET_DETAIL("Part A mastering failed at packet %zu", packet_idx);
            rc = 1;
            break;
        }
        total_words_stereo += wlen;
        total_frames_done += flen;
        ++packet_idx;
    }

    double net_bps = (double)total_words_stereo * 16.0 / (double)(24000u * 2u);
    if (rc == 0 && net_bps >= 14.0) {
        E2E_SET_DETAIL("Part A net mastering bps=%.2f >= 14.0", net_bps);
        rc = 1;
    }

    /* Negative Control B on tonal mastering segment (N=4,096 stereo samples) */
    if (rc == 0) {
        struct vida_wave_ctx *e_post = e2e_ctx_alloc();
        struct vida_wave_ctx *e_byp = e2e_ctx_alloc();
        struct vida_wave_ctx *e_pre = e2e_ctx_alloc();
        if (!e_post || !e_byp || !e_pre ||
            vida_wave_init(e_post, 2u, 16u, VIDA_FLAG_NONE, 1u) != VIDA_OK ||
            vida_wave_init(e_byp, 2u, 16u, VIDA_FLAG_BYPASS_BIJ, 1u) != VIDA_OK ||
            vida_wave_init(e_pre, 2u, 16u, VIDA_FLAG_PRE_RICE_BIJ, 1u) != VIDA_OK) {
            rc = 1;
        } else {
            size_t wp = 0u, wb = 0u, wr = 0u;
            for (size_t f = 0u; f < 8u && rc == 0; ++f) {
                e2e_gen_signal_i32(E2E_SIG_SINE_1K, pcm32, 2u, 256u, 16u, f * 256u, &rng);
                e2e_i32_to_i16(pcm32, pcm16, 512u);
                size_t lp = 0u, lb = 0u, lr = 0u;
                if (vida_wave_encode_frame_i16(e_post, pcm16, 256u, wire, 16384u, &lp) != VIDA_OK ||
                    vida_wave_encode_frame_i16(e_byp, pcm16, 256u, wire, 16384u, &lb) != VIDA_OK ||
                    vida_wave_encode_frame_i16(e_pre, pcm16, 256u, wire, 16384u, &lr) != VIDA_OK) {
                    rc = 1;
                    break;
                }
                wp += lp;
                wb += lb;
                wr += lr;
            }
            double bps_p = (double)wp * 16.0 / (8.0 * 512.0);
            double bps_r = (double)wr * 16.0 / (8.0 * 512.0);
            if (rc == 0 && (wp != wb || (bps_r - bps_p) < 2.0)) {
                E2E_SET_DETAIL("Part A Control B failed: wp=%zu wb=%zu delta=%.2f", wp, wb, bps_r - bps_p);
                rc = 1;
            }
        }
        e2e_ctx_free(e_post);
        e2e_ctx_free(e_byp);
        e2e_ctx_free(e_pre);
    }

    /* Part B: 8-channel 24-bit studio multichannel mix (16 frames x 256 = 32,768 samples) */
    if (rc == 0) {
        if (vida_wave_init(enc, 8u, 24u, VIDA_FLAG_NONE, 202u) != VIDA_OK ||
            vida_wave_init(dec, 8u, 24u, VIDA_FLAG_NONE, 202u) != VIDA_OK ||
            vida_wave_dma_bind(enc, ring, 2048u) != VIDA_OK) {
            rc = 1;
        }
        for (size_t f = 0u; f < 16u && rc == 0; ++f) {
            enum e2e_sig_kind sk = (f == 7u) ? E2E_SIG_PHASE_OPP : ((f & 1u) ? E2E_SIG_CHIRP : E2E_SIG_SINE_1K);
            e2e_gen_signal_i32(sk, pcm32, 8u, 256u, 24u, f * 256u, &rng);
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i32(enc, pcm32, 256u, wire, 16384u, &wlen) != VIDA_OK ||
                dma_pipe_frame(enc, wire, rx, wlen) != 0 ||
                vida_wave_decode_frame_i32(dec, rx, wlen, out32, 256u, &ofr, &bist) != VIDA_OK ||
                ofr != 256u || bist.ok != 1u || bist.alu_syndrome != 0u ||
                memcmp(pcm32, out32, 256u * 8u * sizeof(int32_t)) != 0) {
                E2E_SET_DETAIL("Part B 8-ch 24-bit mix failed at frame %zu", f);
                rc = 1;
            }
        }
    }

    /* Part C: 1.0 s @ 48 kHz 16-bit stereo kernel-safe real-time benchmark (96,000 samples) */
    double rtf_enc = 0.0, rtf_dec = 0.0;
    if (rc == 0) {
        const size_t n_bench_frames = 188u; /* 188 * 256 = 48,128 stereo frames (~1.0027 s) */
        const double audio_sec = (double)(n_bench_frames * 256u) / 48000.0;
        int16_t *bench_in = e2e_i16_alloc_tight(256u * 2u);
        int16_t *bench_out = e2e_i16_alloc_tight(256u * 2u);
        uint16_t *bench_wire = e2e_u16_alloc_tight(2048u);
        if (!bench_in || !bench_out || !bench_wire) {
            rc = 1;
        } else {
            e2e_gen_signal_i32(E2E_SIG_SINE_1K, pcm32, 2u, 256u, 16u, 0u, &rng);
            e2e_i32_to_i16(pcm32, bench_in, 512u);

#ifdef VIDA_E2E_OPT_BENCH
            const size_t warmups = 8u;
            const size_t runs = 21u;
#else
            const size_t warmups = 1u;
            const size_t runs = 3u;
#endif
            double enc_times[21], dec_times[21];
            for (size_t r = 0u; r < warmups + runs && rc == 0; ++r) {
                if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 303u) != VIDA_OK ||
                    vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 303u) != VIDA_OK) {
                    rc = 1;
                    break;
                }
                size_t wlen = 0u;
                uint64_t t0 = e2e_now_ns();
                for (size_t f = 0u; f < n_bench_frames; ++f) {
                    if (vida_wave_encode_frame_i16(enc, bench_in, 256u, bench_wire, 2048u, &wlen) != VIDA_OK) {
                        rc = 1;
                        break;
                    }
                }
                uint64_t t1 = e2e_now_ns();

                /* Prepare frame 0 wire and reset decoder for symmetric decode timing */
                if (rc == 0) {
                    if (vida_wave_reset(enc) != VIDA_OK ||
                        vida_wave_encode_frame_i16(enc, bench_in, 256u, bench_wire, 2048u, &wlen) != VIDA_OK) {
                        rc = 1;
                    }
                }
                uint64_t t2 = e2e_now_ns();
                for (size_t f = 0u; f < n_bench_frames && rc == 0; ++f) {
                    size_t ofr = 0u;
                    vida_wave_bist_report_t bist;
                    dec->frame_id = 0u;
                    if (vida_wave_decode_frame_i16(dec, bench_wire, wlen, bench_out, 256u, &ofr, &bist) != VIDA_OK ||
                        bist.ok != 1u) {
                        rc = 1;
                        break;
                    }
                }
                uint64_t t3 = e2e_now_ns();

                if (rc == 0 && r >= warmups) {
                    enc_times[r - warmups] = (double)(t1 - t0) * 1e-9;
                    dec_times[r - warmups] = (double)(t3 - t2) * 1e-9;
                }
            }
            if (rc == 0) {
                double med_enc = e2e_median_double(enc_times, runs);
                double med_dec = e2e_median_double(dec_times, runs);
                rtf_enc = (med_enc > 0.0) ? (audio_sec / med_enc) : 0.0;
                rtf_dec = (med_dec > 0.0) ? (audio_sec / med_dec) : 0.0;
                (void)fprintf(stderr, "[TELEMETRY] T4_S1 (%s) net_bps=%.2f RTF_enc=%.2fx RTF_dec=%.2fx\n",
                              VIDA_E2E_BUILD_TAG, net_bps, rtf_enc, rtf_dec);
#ifdef VIDA_E2E_OPT_BENCH
                if (!(rtf_enc >= 10.0 && rtf_dec >= 10.0)) {
                    E2E_SET_DETAIL("O2 real-time gate failed: RTF_enc=%.2fx RTF_dec=%.2fx (need >= 10.0x)",
                                   rtf_enc, rtf_dec);
                    rc = 1;
                }
#else
                if (!(rtf_enc > 0.0 && rtf_dec > 0.0)) {
                    rc = 1;
                }
#endif
            }
        }
        free(bench_in);
        free(bench_out);
        free(bench_wire);
    }

    free(ring);
    free(pcm32);
    free(out32);
    free(pcm16);
    free(out16);
    free(wire);
    free(rx);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);

    if (rc == 0) {
        E2E_SET_DETAIL("16b_stereo+8ch_24b exact bps=%.2f RTF_enc=%.1fx RTF_dec=%.1fx",
                       net_bps, rtf_enc, rtf_dec);
    }
    return rc;
}

/* =========================================================================
 * Scenario 2 — Triaxial Seismic Observatory (Odd C=3, 24-bit AND 32-bit)
 * ========================================================================= */
static int t4_s2_triaxial_seismic_observatory(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_p0 = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_p2 = e2e_ctx_alloc();
    uint16_t *ring = e2e_u16_alloc_tight(4096u);
    int32_t *in = e2e_i32_alloc_tight(256u * 3u);
    int32_t *out = e2e_i32_alloc_tight(256u * 3u);
    uint16_t *wire = e2e_u16_alloc_tight(16384u);
    uint16_t *rx = e2e_u16_alloc_tight(16384u);
    E2E_CHECK(enc && dec && enc_p0 && enc_p2 && ring && in && out && wire && rx);

    const uint8_t depths[2] = { 24u, 32u };
    int rc = 0;

    for (size_t di = 0u; di < 2u && rc == 0; ++di) {
        uint8_t bits = depths[di];
        uint64_t rng = 4200u + di;
        if (vida_wave_init(enc, 3u, bits, VIDA_FLAG_NONE, 21u + di) != VIDA_OK ||
            vida_wave_init(dec, 3u, bits, VIDA_FLAG_NONE, 21u + di) != VIDA_OK ||
            vida_wave_init(enc_p0, 3u, bits, VIDA_FLAG_NONE, 21u + di) != VIDA_OK ||
            vida_wave_init(enc_p2, 3u, bits, VIDA_FLAG_NONE, 21u + di) != VIDA_OK ||
            vida_wave_dma_bind(enc, ring, 4096u) != VIDA_OK) {
            rc = 1;
            break;
        }
        enc->predictor_mode = VIDA_PRED_AUTO;
        enc_p0->predictor_mode = VIDA_PRED_P0_ZERO;
        enc_p2->predictor_mode = VIDA_PRED_P2_DIFF2;

        size_t w_auto = 0u, w_p0 = 0u, w_p2 = 0u;
        for (size_t f = 0u; f < 32u && rc == 0; ++f) {
            e2e_gen_signal_i32(E2E_SIG_SEISMIC_PS, in, 3u, 256u, bits, f * 256u, &rng);
            size_t la = 0u, l0 = 0u, l2 = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i32(enc, in, 256u, wire, 16384u, &la) != VIDA_OK ||
                dma_pipe_frame(enc, wire, rx, la) != 0 ||
                vida_wave_decode_frame_i32(dec, rx, la, out, 256u, &ofr, &bist) != VIDA_OK ||
                ofr != 256u || bist.ok != 1u || bist.alu_syndrome != 0u ||
                memcmp(in, out, 256u * 3u * sizeof(int32_t)) != 0 ||
                vida_wave_encode_frame_i32(enc_p0, in, 256u, wire, 16384u, &l0) != VIDA_OK ||
                vida_wave_encode_frame_i32(enc_p2, in, 256u, wire, 16384u, &l2) != VIDA_OK) {
                E2E_SET_DETAIL("seismic C=3 %u-bit failed at frame %zu", (unsigned)bits, f);
                rc = 1;
                break;
            }
            w_auto += la;
            w_p0 += l0;
            w_p2 += l2;
        }
        if (rc == 0 && (enc->frame_id != 32u || w_auto >= w_p0 || w_p2 >= w_p0)) {
            E2E_SET_DETAIL("seismic %u-bit: fid=%u w_auto=%zu w_p2=%zu w_p0=%zu",
                           (unsigned)bits, enc->frame_id, w_auto, w_p2, w_p0);
            rc = 1;
        }
    }

    /* Post-S-wave zero-input coda convergence under P6_RES95 & P7_RES998 */
    if (rc == 0) {
        const int64_t coda[2] = { 100000LL, -100000LL };
        if (e2e_lpc_check_zero_convergence(VIDA_PRED_P6_RES95, coda, 2u, 20000u, NULL) != 0 ||
            e2e_lpc_check_zero_convergence(VIDA_PRED_P7_RES998, coda, 2u, 20000u, NULL) != 0) {
            E2E_SET_DETAIL("seismic coda zero-input convergence failed");
            rc = 1;
        }
    }

    free(ring);
    free(in);
    free(out);
    free(wire);
    free(rx);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    e2e_ctx_free(enc_p0);
    e2e_ctx_free(enc_p2);

    if (rc == 0) {
        E2E_SET_DETAIL("C=3 24b+32b 32x256 frames exact, AUTO/P2<P0, 0 coda limit cycles");
    }
    return rc;
}

/* =========================================================================
 * Scenario 3 — 16-Channel 32-bit Scientific ADC Detector Array
 * ========================================================================= */
static int t4_s3_16ch_32b_adc_detector_array(void) {
    struct vida_wave_ctx *enc_ks = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_ks = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_ax = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_ax = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_hy1 = e2e_ctx_alloc();
    struct vida_wave_ctx *enc_hy2 = e2e_ctx_alloc();
    struct vida_wave_ctx *dec_hy = e2e_ctx_alloc();
    uint16_t *ring = e2e_u16_alloc_tight(8192u);
    int32_t *in = e2e_i32_alloc_tight(256u * 16u);
    int32_t *out = e2e_i32_alloc_tight(256u * 16u);
    uint16_t *w_ks = e2e_u16_alloc_tight(32768u);
    uint16_t *w_ax = e2e_u16_alloc_tight(32768u);
    uint16_t *rx = e2e_u16_alloc_tight(32768u);
    E2E_CHECK(enc_ks && dec_ks && enc_ax && dec_ax && enc_hy1 && enc_hy2 && dec_hy &&
              ring && in && out && w_ks && w_ax && rx);

    int rc = 0;
    uint64_t rng = 4300u;

    if (vida_wave_init(enc_ks, 16u, 32u, VIDA_FLAG_NONE, 31u) != VIDA_OK ||
        vida_wave_init(dec_ks, 16u, 32u, VIDA_FLAG_NONE, 31u) != VIDA_OK ||
        vida_wave_init(enc_ax, 16u, 32u, VIDA_FLAG_SIMD_SAVED, 31u) != VIDA_OK ||
        vida_wave_init(dec_ax, 16u, 32u, VIDA_FLAG_SIMD_SAVED, 31u) != VIDA_OK ||
        vida_wave_dma_bind(enc_ks, ring, 8192u) != VIDA_OK) {
        rc = 1;
    }

    /* Pass 1 (kernel-safe lossless) + Pass 2 (AVX2 bit-identical parity) over 64 frames (1 MiB) */
    for (size_t f = 0u; f < 64u && rc == 0; ++f) {
        e2e_gen_signal_i32(E2E_SIG_DETECTOR_TRANSIENT, in, 16u, 256u, 32u, f * 256u, &rng);
        /* Calibration pair (ch 14, ch 15): extreme 33-bit side rails */
        for (size_t t = 0u; t < 256u; ++t) {
            bool alt = (((f + t) & 1u) != 0u);
            in[t * 16u + 14u] = alt ? INT32_MAX : INT32_MIN;
            in[t * 16u + 15u] = alt ? INT32_MIN : INT32_MAX;
        }
        size_t l_ks = 0u, l_ax = 0u, ofr = 0u;
        vida_wave_bist_report_t bist;
        if (vida_wave_encode_frame_i32(enc_ks, in, 256u, w_ks, 32768u, &l_ks) != VIDA_OK ||
            dma_pipe_frame(enc_ks, w_ks, rx, l_ks) != 0 ||
            vida_wave_decode_frame_i32(dec_ks, rx, l_ks, out, 256u, &ofr, &bist) != VIDA_OK ||
            ofr != 256u || bist.ok != 1u || bist.alu_syndrome != 0u ||
            memcmp(in, out, 256u * 16u * sizeof(int32_t)) != 0) {
            E2E_SET_DETAIL("16ch 32b kernel-safe failed at frame %zu", f);
            rc = 1;
            break;
        }
        if (vida_avx2_compiled()) {
            if (vida_wave_encode_frame_i32(enc_ax, in, 256u, w_ax, 32768u, &l_ax) != VIDA_OK ||
                l_ax != l_ks || memcmp(w_ks, w_ax, l_ks * sizeof(uint16_t)) != 0 ||
                vida_wave_decode_frame_i32(dec_ax, w_ax, l_ax, out, 256u, &ofr, &bist) != VIDA_OK ||
                ofr != 256u || bist.ok != 1u ||
                memcmp(in, out, 256u * 16u * sizeof(int32_t)) != 0) {
                E2E_SET_DETAIL("16ch 32b AVX2 parity failed at frame %zu", f);
                rc = 1;
                break;
            }
        }
    }

    /* Pass 3: Hybrid TPDF monitor mode (dither_bits = 2) on 16ch 32b telemetry */
    if (rc == 0) {
        if (vida_wave_init(enc_hy1, 16u, 32u, VIDA_FLAG_HYBRID_DITHER, 0x7777ULL) != VIDA_OK ||
            vida_wave_init(enc_hy2, 16u, 32u, VIDA_FLAG_HYBRID_DITHER, 0x7777ULL) != VIDA_OK ||
            vida_wave_init(dec_hy, 16u, 32u, VIDA_FLAG_HYBRID_DITHER, 0x7777ULL) != VIDA_OK) {
            rc = 1;
        } else {
            enc_hy1->dither_bits = 2u;
            enc_hy2->dither_bits = 2u;
            dec_hy->dither_bits = 2u;
            e2e_gen_signal_i32(E2E_SIG_DETECTOR_TRANSIENT, in, 16u, 256u, 32u, 0u, &rng);
            size_t l1 = 0u, l2 = 0u, ofr = 0u;
            vida_wave_bist_report_t bist;
            if (vida_wave_encode_frame_i32(enc_hy1, in, 256u, w_ks, 32768u, &l1) != VIDA_OK ||
                vida_wave_encode_frame_i32(enc_hy2, in, 256u, w_ax, 32768u, &l2) != VIDA_OK ||
                l1 != l2 || memcmp(w_ks, w_ax, l1 * sizeof(uint16_t)) != 0 ||
                vida_wave_decode_frame_i32(dec_hy, w_ks, l1, out, 256u, &ofr, &bist) != VIDA_OK ||
                ofr != 256u || bist.ok != 1u) {
                E2E_SET_DETAIL("16ch 32b hybrid TPDF monitor decode failed");
                rc = 1;
            } else {
                int64_t max_err = 0;
                for (size_t i = 0u; i < 256u * 16u; ++i) {
                    int64_t d = (int64_t)in[i] - (int64_t)out[i];
                    if (d < 0) { d = -d; }
                    if (d > max_err) { max_err = d; }
                }
                if (max_err > 16LL) {
                    E2E_SET_DETAIL("hybrid TPDF monitor max_err=%" PRId64 " > 16", max_err);
                    rc = 1;
                }
            }
        }
    }

    free(ring);
    free(in);
    free(out);
    free(w_ks);
    free(w_ax);
    free(rx);
    e2e_ctx_free(enc_ks);
    e2e_ctx_free(dec_ks);
    e2e_ctx_free(enc_ax);
    e2e_ctx_free(dec_ax);
    e2e_ctx_free(enc_hy1);
    e2e_ctx_free(enc_hy2);
    e2e_ctx_free(dec_hy);

    if (rc == 0) {
        E2E_SET_DETAIL("16ch 32b 262144 samples exact + AVX2 parity + hybrid TPDF OK");
    }
    return rc;
}

/* =========================================================================
 * Scenario 4 — Blind BIST Fault Detection & Localization on Live Superframes
 * ========================================================================= */
static int t4_s4_blind_bist_corrupted_dma_transport(void) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    uint16_t *ring = e2e_u16_alloc_tight(4096u);
    E2E_CHECK(enc && dec && ring);

    int32_t s32[128 * 2];
    int16_t in[128 * 2], out[128 * 2];
    uint16_t wire[2048], rx[2048], probe[2048];
    uint64_t rng = 4400u;
    int rc = 0;

    if (vida_wave_init(enc, 2u, 16u, VIDA_FLAG_NONE, 44u) != VIDA_OK ||
        vida_wave_init(dec, 2u, 16u, VIDA_FLAG_NONE, 44u) != VIDA_OK ||
        vida_wave_dma_bind(enc, ring, 4096u) != VIDA_OK) {
        rc = 1;
    }

    /* (A) 16 healthy live superframes (64-word canary + encoded audio frame) -> 0 FP */
    for (size_t f = 0u; f < 16u && rc == 0; ++f) {
        uint16_t c = (uint16_t)(VIDA_WAVE_BASE_C + (uint16_t)f);
        uint16_t seeds[16], can[64], rx_can[64];
        e2e_canary_make_distinct_seeds(c, seeds);
        vida_bist_canary_emit(seeds, c, can);

        e2e_gen_signal_i32(E2E_SIG_SINE_1K, s32, 2u, 128u, 16u, f * 128u, &rng);
        e2e_i32_to_i16(s32, in, 256u);
        size_t wlen = 0u, ofr = 0u;
        vida_wave_bist_report_t rep_c, rep_f;

        if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 2048u, &wlen) != VIDA_OK ||
            vida_wave_dma_write(enc, can, 64u) != VIDA_OK ||
            vida_wave_dma_write(enc, wire, wlen) != VIDA_OK ||
            vida_wave_dma_read(enc, rx_can, 64u) != VIDA_OK ||
            vida_wave_dma_read(enc, rx, wlen) != VIDA_OK ||
            vida_bist_canary_verify_blind(rx_can, c, &rep_c) != VIDA_OK ||
            rep_c.ok != 1u || rep_c.dma_canary_mask != 0u || rep_c.alu_syndrome != 0u ||
            vida_wave_decode_frame_i16(dec, rx, wlen, out, 128u, &ofr, &rep_f) != VIDA_OK ||
            ofr != 128u || rep_f.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
            E2E_SET_DETAIL("healthy superframe %zu failed", f);
            rc = 1;
        }
    }

    /* (B) 16 x 16 x 3 = 768 live DMA ring fault injections verified blindly */
    if (rc == 0) {
        uint16_t seeds[16], base_can[64], rx_can[64];
        e2e_canary_map_t map;
        e2e_canary_make_distinct_seeds(VIDA_WAVE_BASE_C, seeds);
        if (e2e_canary_build_map(seeds, VIDA_WAVE_BASE_C, base_can, &map) != 0) {
            rc = 1;
        }
        for (uint8_t mode = 0u; mode < 3u && rc == 0; ++mode) {
            for (uint8_t l = 0u; l < 16u && rc == 0; ++l) {
                for (uint8_t b = 0u; b < 16u && rc == 0; ++b) {
                    if (vida_wave_dma_write(enc, base_can, 64u) != VIDA_OK ||
                        vida_wave_dma_read(enc, rx_can, 64u) != VIDA_OK) {
                        rc = 1;
                        break;
                    }
                    if (mode == 0u) {
                        e2e_canary_inject_bitflip(rx_can, &map, l, b);
                    } else if (mode == 1u) {
                        e2e_canary_inject_sa0(rx_can, &map, l, b);
                    } else {
                        e2e_canary_inject_sa1(rx_can, &map, l, b);
                    }
                    vida_wave_bist_report_t rep;
                    vida_wave_err_t err = vida_bist_canary_verify_blind(rx_can, VIDA_WAVE_BASE_C, &rep);
                    if (err != VIDA_ERR_BIST_DMA || rep.ok != 0u ||
                        rep.fault_lane != l || rep.fault_bit != b ||
                        rep.dma_canary_mask != (uint16_t)(1u << l)) {
                        E2E_SET_DETAIL("blind DMA mode=%u lane=%u bit=%u failed (err=%d fl=%u fb=%u)",
                                       (unsigned)mode, (unsigned)l, (unsigned)b,
                                       (int)err, (unsigned)rep.fault_lane, (unsigned)rep.fault_bit);
                        rc = 1;
                    }
                }
            }
        }
    }

    /* (C) Live encoded frame full-bus SA0/SA1 (32/32) + opaque-box embedded canary discovery */
    if (rc == 0) {
        if (vida_wave_reset(enc) != VIDA_OK || vida_wave_reset(dec) != VIDA_OK) {
            rc = 1;
        }
        e2e_gen_signal_i32(E2E_SIG_CHIRP, s32, 2u, 128u, 16u, 0u, &rng);
        e2e_i32_to_i16(s32, in, 256u);
        size_t wlen = 0u, ofr = 0u;
        if (rc == 0 && vida_wave_encode_frame_i16(enc, in, 128u, wire, 2048u, &wlen) != VIDA_OK) {
            rc = 1;
        }
        /* 32/32 full-bus SA0 and SA1 must never silently return VIDA_OK */
        for (unsigned b = 0u; b < 16u && rc == 0; ++b) {
            uint16_t bitm = (uint16_t)(1u << b);
            vida_wave_bist_report_t rep;

            memcpy(probe, wire, wlen * sizeof(uint16_t));
            for (size_t i = 0u; i < wlen; ++i) { probe[i] = (uint16_t)(probe[i] & (uint16_t)(~bitm)); }
            dec->frame_id = 0u;
            if (vida_wave_decode_frame_i16(dec, probe, wlen, out, 128u, &ofr, &rep) == VIDA_OK) {
                E2E_SET_DETAIL("full-bus SA0 bit %u silently returned VIDA_OK", b);
                rc = 1;
                break;
            }
            memcpy(probe, wire, wlen * sizeof(uint16_t));
            for (size_t i = 0u; i < wlen; ++i) { probe[i] = (uint16_t)(probe[i] | bitm); }
            dec->frame_id = 0u;
            if (vida_wave_decode_frame_i16(dec, probe, wlen, out, 128u, &ofr, &rep) == VIDA_OK) {
                E2E_SET_DETAIL("full-bus SA1 bit %u silently returned VIDA_OK", b);
                rc = 1;
                break;
            }
        }
        /* Opaque-box single-word canary discovery across entire live encoded frame */
        if (rc == 0) {
            size_t canary_words = 0u;
            uint16_t lanes_seen = 0u;
            size_t first_canary_idx = SIZE_MAX;
            for (size_t idx = 0u; idx < wlen; ++idx) {
                memcpy(probe, wire, wlen * sizeof(uint16_t));
                probe[idx] = (uint16_t)(probe[idx] ^ 1u);
                dec->frame_id = 0u;
                vida_wave_bist_report_t rep;
                vida_wave_err_t e = vida_wave_decode_frame_i16(dec, probe, wlen, out, 128u, &ofr, &rep);
                if (e == VIDA_ERR_BIST_DMA && rep.ok == 0u) {
                    ++canary_words;
                    lanes_seen = (uint16_t)(lanes_seen | rep.dma_canary_mask);
                    if (first_canary_idx == SIZE_MAX) {
                        first_canary_idx = idx;
                    }
                }
            }
            if (canary_words < 32u || lanes_seen != 0xFFFFu || first_canary_idx == SIZE_MAX) {
                E2E_SET_DETAIL("live embedded canary discovery: words=%zu lanes=0x%04x",
                               canary_words, (unsigned)lanes_seen);
                rc = 1;
            } else {
                for (unsigned b = 0u; b < 16u && rc == 0; ++b) {
                    memcpy(probe, wire, wlen * sizeof(uint16_t));
                    probe[first_canary_idx] = (uint16_t)(probe[first_canary_idx] ^ (uint16_t)(1u << b));
                    dec->frame_id = 0u;
                    vida_wave_bist_report_t rep;
                    vida_wave_err_t e = vida_wave_decode_frame_i16(dec, probe, wlen, out, 128u, &ofr, &rep);
                    if (e != VIDA_ERR_BIST_DMA || rep.ok != 0u || rep.fault_bit != (uint8_t)b) {
                        E2E_SET_DETAIL("live canary bit %u localization failed (got %u)", b, (unsigned)rep.fault_bit);
                        rc = 1;
                    }
                }
            }
        }
    }

    /* (D) Mid-stream reset recovery */
    if (rc == 0) {
        if (vida_wave_reset(enc) != VIDA_OK || vida_wave_reset(dec) != VIDA_OK) {
            rc = 1;
        } else {
            size_t wlen = 0u, ofr = 0u;
            vida_wave_bist_report_t rep;
            if (vida_wave_encode_frame_i16(enc, in, 128u, wire, 2048u, &wlen) != VIDA_OK ||
                vida_wave_decode_frame_i16(dec, wire, wlen, out, 128u, &ofr, &rep) != VIDA_OK ||
                ofr != 128u || rep.ok != 1u || memcmp(in, out, sizeof(in)) != 0) {
                E2E_SET_DETAIL("post-fault reset recovery failed");
                rc = 1;
            }
        }
    }

    /* (E) Single-zipper ALU fault matrix (stride 0x9E37) + pre-F ctz law */
    if (rc == 0) {
        const uint16_t c = VIDA_WAVE_BASE_C;
        uint16_t ys[256];
        for (size_t i = 0u; i < 256u; ++i) {
            ys[i] = vida_f16_fwd((uint16_t)(i * 0x9E37u + 0x5151u), c);
        }
        size_t xf = 0u, xs1 = 0u, xs0 = 0u, fxs = 0u, fxc = 0u;
        for (unsigned b = 0u; b < 16u; ++b) {
            uint16_t bitm = (uint16_t)(1u << b);
            uint16_t s1 = 0u, s2 = 0u, s3 = 0u, s4 = 0u;
            bool caught15 = false;
            for (size_t i = 0u; i < 256u; ++i) {
                uint16_t y = ys[i], x = 0u;
                for (unsigned j = 0u; j < 15u; ++j) {
                    uint16_t fxj = vida_f16_fwd(x, c);
                    uint32_t bit = (((uint32_t)fxj ^ (uint32_t)y) >> j) & 1u;
                    x = (uint16_t)((uint32_t)x | (bit << (j + 1u)));
                }
                s1 = (uint16_t)((uint32_t)s1 | (((uint32_t)vida_f16_fwd((uint16_t)(x ^ bitm), c) ^ (uint32_t)y) & 0x7FFFu));
                s2 = (uint16_t)((uint32_t)s2 | (((uint32_t)vida_f16_fwd((uint16_t)(x | bitm), c) ^ (uint32_t)y) & 0x7FFFu));
                s3 = (uint16_t)((uint32_t)s3 | (((uint32_t)vida_f16_fwd((uint16_t)(x & (uint16_t)(~bitm)), c) ^ (uint32_t)y) & 0x7FFFu));
                uint16_t fx_bad = (uint16_t)(vida_f16_fwd(x, c) ^ bitm);
                s4 = (uint16_t)((uint32_t)s4 | (((uint32_t)fx_bad ^ (uint32_t)y) & 0x7FFFu));
                uint16_t mask = (uint16_t)(0u - ((((uint32_t)fx_bad ^ (uint32_t)y) >> 15) & 1u));
                if (vida_f16_fwd((uint16_t)(x ^ mask), c) != y) {
                    caught15 = true;
                }
            }
            if (s1 != 0u) { ++xf; }
            if (s2 != 0u) { ++xs1; }
            if (s3 != 0u) { ++xs0; }
            if (s4 != 0u) { ++fxs; }
            if (s4 != 0u || caught15) { ++fxc; }

            uint32_t exp_ctz = (b == 0u) ? 0u : (b - 1u);
            uint16_t h = 0x3A5Cu;
            uint16_t d = (uint16_t)(vida_f16_fwd((uint16_t)(h ^ bitm), c) ^ vida_f16_fwd(h, c));
            if (e2e_ctz16(d) != exp_ctz) {
                rc = 1;
            }
        }
        if (xf != 16u || xs1 != 16u || xs0 != 15u || fxs != 15u || fxc != 16u) {
            E2E_SET_DETAIL("ALU matrix mismatch: xf=%zu xs1=%zu xs0=%zu fxs=%zu fxc=%zu",
                           xf, xs1, xs0, fxs, fxc);
            rc = 1;
        }
    }

    free(ring);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);

    if (rc == 0) {
        E2E_SET_DETAIL("0 FP + 768/768 blind DMA + 32/32 bus + 16/16 live canary + ALU matrix OK");
    }
    return rc;
}

int main(void) {
    const e2e_case_t cases[] = {
        { "T4_S1", "S01", "studio_audio_mastering_16b_stereo_8ch_24b_rtf", t4_s1_studio_audio_mastering },
        { "T4_S2", "S02", "triaxial_seismic_observatory_3ch_24b_32b", t4_s2_triaxial_seismic_observatory },
        { "T4_S3", "S03", "scientific_adc_detector_array_16ch_32b", t4_s3_16ch_32b_adc_detector_array },
        { "T4_S4", "S04", "blind_bist_live_superframe_corrupted_dma", t4_s4_blind_bist_corrupted_dma_transport }
    };
    return e2e_run_suite(4, cases, sizeof(cases) / sizeof(cases[0]));
}
