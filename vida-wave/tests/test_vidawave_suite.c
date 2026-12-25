/*
 * VIDA-Wave v1.0.0 — Batería experimental (Tests 1, 2, 3 y 6)
 *
 * Uso:  test_vidawave_suite [DIRECTORIO_CSV]
 * Sin argumento solo verifica; con argumento escribe además los CSV crudos.
 * El Test 4 (inyección de fallas) vive en tests/test_bist_mutante.c y el
 * Test 5 (tiempos) en bench/bench_vidawave.c.
 *
 * Este programa MIDE y registra. El veredicto CUMPLE/FALLA de P1..P6 lo emite
 * scripts/evaluar_prerregistro.py leyendo los CSV; aquí el código de salida
 * distinto de cero significa que alguna expectativa registrada no se observó.
 *
 * SPDX-License-Identifier: Apache-2.0
 */
#include "vida_exp_common.h"

static uint64_t g_fallas = 0u;

static void espera(bool ok, const char *que) {
    if (!ok) {
        ++g_fallas;
        fprintf(stderr, "  [NO OBSERVADO] %s\n", que);
    }
}

static void *xmalloc(size_t n) {
    void *p = malloc((n == 0u) ? 1u : n);
    if (p == NULL) {
        fprintf(stderr, "ERROR: sin memoria\n");
        exit(3);
    }
    return p;
}

/* ========================================================================= *
 * TEST 1 — Exactitud bit a bit multidominio (P1)
 * ========================================================================= */
enum { T1_FRAMES = 4096 + 37 }; /* 16 supertramas completas + una parcial */

static const exp_sig_t k_t1_sig[9] = {
    { "silence", E2E_SIG_SILENCE },
    { "impulse_delta", E2E_SIG_IMPULSE },
    { "sine_pure", E2E_SIG_SINE_1K },
    { "chirp", E2E_SIG_CHIRP },
    { "white_noise", E2E_SIG_WHITE_NOISE },
    { "phase_opposition_extreme", E2E_SIG_PHASE_OPP },
    { "seismic_PS", E2E_SIG_SEISMIC_PS },
    { "detector_transient", E2E_SIG_DETECTOR_TRANSIENT },
    { "audio_pcm_sintetico", EXP_SIG_MUSICA },
};

static unsigned bits_con_signo(int64_t v) {
    uint64_t m = (v < 0) ? (uint64_t)(-(v + 1)) : (uint64_t)v;
    unsigned n = 1u;
    while (m != 0u) {
        ++n;
        m >>= 1u;
    }
    return n;
}

static void t1_caso(FILE *f, const exp_sig_t *s, uint8_t ch, uint8_t bits, bool api16) {
    size_t n = (size_t)T1_FRAMES * (size_t)ch;
    int32_t *pcm = (int32_t *)xmalloc(n * sizeof(int32_t));
    uint64_t rng = 0x5649444157415645ULL ^ ((uint64_t)ch << 8u) ^ bits;
    exp_gen(s->tipo, pcm, ch, T1_FRAMES, bits, 0u, &rng);

    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    bool ok = enc != NULL && dec != NULL &&
              vida_wave_init(enc, ch, bits, VIDA_FLAG_NONE, 0x1234u) == VIDA_OK &&
              vida_wave_init(dec, ch, bits, VIDA_FLAG_NONE, 0x1234u) == VIDA_OK;
    uint16_t *tmp = (uint16_t *)xmalloc(exp_cap(ch) * 2u);
    int64_t *planar = (int64_t *)xmalloc(256u * (size_t)ch * sizeof(int64_t));
    uint64_t max_err = 0u, malas = 0u, palabras = 0u, estados_malos = 0u, tramas = 0u;
    unsigned side_bits = 0u;

    for (size_t p = 0u; ok && p < T1_FRAMES; p += 256u) {
        size_t fr = (T1_FRAMES - p < 256u) ? (T1_FRAMES - p) : 256u;
        size_t m = fr * (size_t)ch;
        const int32_t *src = pcm + p * (size_t)ch;
        /* Búferes de tamaño exacto: ASan delata cualquier acceso fuera. */
        int32_t *in32 = (int32_t *)xmalloc(m * 4u);
        int32_t *out32 = (int32_t *)xmalloc(m * 4u);
        int16_t *in16 = (int16_t *)xmalloc(m * 2u);
        int16_t *out16 = (int16_t *)xmalloc(m * 2u);
        memcpy(in32, src, m * 4u);
        size_t wl = 0u, of = 0u;
        vida_wave_bist_report_t rep;
        vida_wave_err_t e1, e2 = VIDA_ERR_INVAL;
        if (api16) {
            for (size_t i = 0u; i < m; ++i) {
                in16[i] = (int16_t)src[i];
            }
            e1 = vida_wave_encode_frame_i16(enc, in16, fr, tmp, exp_cap(ch), &wl);
        } else {
            e1 = vida_wave_encode_frame_i32(enc, in32, fr, tmp, exp_cap(ch), &wl);
        }
        uint16_t *wire = (uint16_t *)xmalloc(wl * 2u);
        memcpy(wire, tmp, wl * 2u);
        memset(&rep, 0, sizeof(rep));
        if (e1 == VIDA_OK) {
            e2 = api16 ? vida_wave_decode_frame_i16(dec, wire, wl, out16, fr, &of, &rep)
                       : vida_wave_decode_frame_i32(dec, wire, wl, out32, fr, &of, &rep);
        }
        if (e1 != VIDA_OK || e2 != VIDA_OK || of != fr || rep.ok != 1u) {
            ++estados_malos;
        } else {
            for (size_t i = 0u; i < m; ++i) {
                int64_t d = (int64_t)(api16 ? (int32_t)out16[i] : out32[i]) - (int64_t)src[i];
                uint64_t ad = (uint64_t)((d < 0) ? -d : d);
                if (ad != 0u) {
                    ++malas;
                }
                if (ad > max_err) {
                    max_err = ad;
                }
            }
        }
        if (ch >= 2u && vida_lifting_fwd_i32(in32, planar, ch, fr, bits) == VIDA_OK) {
            for (size_t i = 0u; i < fr; ++i) { /* plano 1 = Side del primer par */
                unsigned b = bits_con_signo(planar[fr + i]);
                if (b > side_bits) {
                    side_bits = b;
                }
            }
        }
        palabras += wl;
        ++tramas;
        free(wire);
        free(in32);
        free(out32);
        free(in16);
        free(out16);
    }
    bool exacto = ok && estados_malos == 0u && malas == 0u && max_err == 0u;
    char side[16] = "NA";
    if (ch >= 2u) {
        snprintf(side, sizeof(side), "%u", side_bits);
    }
    EXP_ROW(f, "exactitud,%s,%u,%u,%s,%zu,%llu,%llu,%llu,%d,%llu,%s,%.4f,NA,NA,NA,NA\n",
            s->nombre, (unsigned)bits, (unsigned)ch, api16 ? "i16" : "i32", n,
            (unsigned long long)tramas, (unsigned long long)max_err, (unsigned long long)malas,
            exacto ? 1 : 0, (unsigned long long)estados_malos, side,
            (double)palabras * 16.0 / (double)n);
    if (!exacto) {
        espera(false, "P1: reconstrucción exacta");
    }
    if (s->tipo == E2E_SIG_PHASE_OPP && ch >= 2u) {
        espera(side_bits == (unsigned)bits + 1u, "P1: Side de 17/25/33 bits ejercitado");
    }
    free(planar);
    free(tmp);
    free(pcm);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
}

static void t1_controles(FILE *f) {
    /* NOSPC: TODAS las capacidades estrictamente menores que la necesaria. */
    static const uint8_t cfg[4][2] = { { 1u, 16u }, { 2u, 16u }, { 3u, 24u }, { 2u, 32u } };
    for (size_t k = 0u; k < 4u; ++k) {
        uint8_t ch = cfg[k][0], bits = cfg[k][1];
        int32_t pcm[256u * 3u];
        uint64_t rng = 77u;
        exp_gen(E2E_SIG_SEISMIC_PS, pcm, ch, 256u, bits, 1500u, &rng);
        struct vida_wave_ctx *c = e2e_ctx_alloc();
        uint16_t *big = (uint16_t *)xmalloc(exp_cap(ch) * 2u);
        size_t need = 0u, casos = 0u, bien = 0u;
        espera(vida_wave_init(c, ch, bits, 0u, 1u) == VIDA_OK &&
               vida_wave_encode_frame_i32(c, pcm, 256u, big, exp_cap(ch), &need) == VIDA_OK,
               "P1: preparación NOSPC");
        for (size_t cap = 0u; cap < need; ++cap) {
            uint16_t *b = (uint16_t *)xmalloc(cap * 2u);
            size_t wl = 0u;
            (void)vida_wave_reset(c);
            ++casos;
            if (vida_wave_encode_frame_i32(c, pcm, 256u, b, cap, &wl) == VIDA_ERR_NOSPC) {
                ++bien;
            }
            free(b);
        }
        EXP_ROW(f, "control_nospc,seismic_PS,%u,%u,i32,NA,NA,NA,NA,NA,NA,NA,NA,%zu,%zu,NA,NA\n",
                (unsigned)bits, (unsigned)ch, casos, bien);
        espera(casos == bien && casos > 0u, "P1: VIDA_ERR_NOSPC en toda capacidad insuficiente");
        free(big);
        e2e_ctx_free(c);
    }
    /* INVAL */
    struct vida_wave_ctx *c = e2e_ctx_alloc();
    int32_t in[4] = { 1, 2, 3, 4 };
    int32_t out[4];
    uint16_t w[512];
    size_t wl = 0u, of = 0u;
    vida_wave_bist_report_t rep;
    unsigned casos = 0u, bien = 0u;
#define INV(expr) do { ++casos; if ((expr) == VIDA_ERR_INVAL) { ++bien; } } while (0)
    INV(vida_wave_init(NULL, 2u, 16u, 0u, 0u));
    INV(vida_wave_init(c, 0u, 16u, 0u, 0u));
    INV(vida_wave_init(c, 17u, 16u, 0u, 0u));
    INV(vida_wave_init(c, 2u, 12u, 0u, 0u));
    espera(vida_wave_init(c, 2u, 16u, 0u, 0u) == VIDA_OK, "P1: init válido");
    INV(vida_wave_encode_frame_i32(NULL, in, 2u, w, 512u, &wl));
    INV(vida_wave_encode_frame_i32(c, NULL, 2u, w, 512u, &wl));
    INV(vida_wave_encode_frame_i32(c, in, 2u, NULL, 512u, &wl));
    INV(vida_wave_encode_frame_i32(c, in, 2u, w, 512u, NULL));
    INV(vida_wave_encode_frame_i32(c, in, 0u, w, 512u, &wl));
    INV(vida_wave_encode_frame_i32(c, in, 257u, w, 512u, &wl));
    INV(vida_wave_decode_frame_i32(NULL, w, 80u, out, 2u, &of, &rep));
    INV(vida_wave_decode_frame_i32(c, NULL, 80u, out, 2u, &of, &rep));
    INV(vida_wave_decode_frame_i32(c, w, 80u, NULL, 2u, &of, &rep));
    int16_t i16i[4] = { 1, 2, 3, 4 }, i16o[4];
    INV(vida_wave_encode_frame_i16(NULL, i16i, 2u, w, 512u, &wl));
    INV(vida_wave_encode_frame_i16(c, NULL, 2u, w, 512u, &wl));
    INV(vida_wave_encode_frame_i16(c, i16i, 2u, NULL, 512u, &wl));
    INV(vida_wave_encode_frame_i16(c, i16i, 2u, w, 512u, NULL));
    INV(vida_wave_encode_frame_i16(c, i16i, 0u, w, 512u, &wl));
    INV(vida_wave_encode_frame_i16(c, i16i, 257u, w, 512u, &wl));
    INV(vida_wave_decode_frame_i16(NULL, w, 80u, i16o, 2u, &of, &rep));
    INV(vida_wave_decode_frame_i16(c, NULL, 80u, i16o, 2u, &of, &rep));
    INV(vida_wave_decode_frame_i16(c, w, 80u, NULL, 2u, &of, &rep));
#undef INV
    EXP_ROW(f, "control_inval,parametros_invalidos,NA,NA,NA,NA,NA,NA,NA,NA,NA,NA,NA,%u,%u,NA,NA\n",
            casos, bien);
    espera(casos == bien, "P1: VIDA_ERR_INVAL en parámetros inválidos");
    e2e_ctx_free(c);
}

/* Exploratorio (NO prerregistrado): ¿qué pasa si un bit se voltea en la carga
 * útil, donde el canario no mira? F es biyectiva: toda palabra corrupta es una
 * imagen válida y el síndrome ALU no puede delatarla. */
static void t1b_payload(const char *dir) {
    FILE *f = exp_csv(dir, "exploratorio_payload.csv",
        "senal,canales,bits,bits_inyectados,rechazados_corrupt,rechazados_bist,"
        "aceptados_con_error_silencioso,aceptados_sin_cambio");
    static const exp_sig_t sg[4] = {
        { "sine_1k", E2E_SIG_SINE_1K }, { "chirp_audio", E2E_SIG_CHIRP },
        { "seismic_PS", E2E_SIG_SEISMIC_PS }, { "detector_transient", E2E_SIG_DETECTOR_TRANSIENT } };
    for (size_t k = 0u; k < 4u; ++k) {
        int16_t in[512], out[512];
        int32_t p32[512];
        uint64_t rng = 9u;
        exp_gen(sg[k].tipo, p32, 2u, 256u, 16u, 512u, &rng);
        e2e_i32_to_i16(p32, in, 512u);
        struct vida_wave_ctx *c = e2e_ctx_alloc();
        uint16_t *w = (uint16_t *)xmalloc(exp_cap(2u) * 2u);
        size_t wl = 0u;
        espera(vida_wave_init(c, 2u, 16u, 0u, 1u) == VIDA_OK &&
               vida_wave_encode_frame_i16(c, in, 256u, w, exp_cap(2u), &wl) == VIDA_OK,
               "exploratorio: codificación");
        unsigned tot = 0u, corr = 0u, bist = 0u, sil = 0u, igual = 0u;
        for (size_t i = VIDA_WAVE_FRAME_HEADER_WORDS; i < wl; ++i) {
            for (unsigned b = 0u; b < 16u; ++b) {
                w[i] = (uint16_t)(w[i] ^ (1u << b));
                vida_wave_bist_report_t rep;
                size_t of = 0u;
                vida_wave_err_t e = vida_wave_decode_frame_i16(c, w, wl, out, 256u, &of, &rep);
                ++tot;
                if (e == VIDA_ERR_CORRUPT) {
                    ++corr;
                } else if (e != VIDA_OK) {
                    ++bist;
                } else if (memcmp(in, out, sizeof(in)) != 0) {
                    ++sil;
                } else {
                    ++igual;
                }
                w[i] = (uint16_t)(w[i] ^ (1u << b));
            }
        }
        EXP_ROW(f, "%s,2,16,%u,%u,%u,%u,%u\n", sg[k].nombre, tot, corr, bist, sil, igual);
        free(w);
        e2e_ctx_free(c);
    }
    if (f != NULL) {
        fclose(f);
    }
}

/* Exploratorio (NO prerregistrado): línea de datos fija en TODA la supertrama,
 * no solo en el canario. ¿Qué informa la función pública de decodificación, y
 * qué informa el verificador ciego si se le entrega el canario directamente? */
static void t1c_linea_fija(const char *dir) {
    FILE *f = exp_csv(dir, "exploratorio_linea_fija.csv",
        "modo,bits_probados,decode_corrupt_sin_localizar,decode_bist_localizado,decode_ok_con_error,"
        "decode_ok_sin_cambio,canario_directo_detecta_16_carriles,canario_directo_bit_exacto");
    int32_t in[512], out[512];
    uint64_t rng = 9u;
    exp_gen(E2E_SIG_SEISMIC_PS, in, 2u, 256u, 16u, 512u, &rng);
    struct vida_wave_ctx *c = e2e_ctx_alloc();
    uint16_t *w = (uint16_t *)xmalloc(exp_cap(2u) * 2u);
    uint16_t *z = (uint16_t *)xmalloc(exp_cap(2u) * 2u);
    size_t wl = 0u;
    espera(vida_wave_init(c, 2u, 16u, 0u, 1u) == VIDA_OK &&
           vida_wave_encode_frame_i32(c, in, 256u, w, exp_cap(2u), &wl) == VIDA_OK,
           "exploratorio: codificación");
    for (int m = 0; m < 2; ++m) {
        unsigned corr = 0u, loc = 0u, mal = 0u, igual = 0u, todos = 0u, bit = 0u;
        for (unsigned b = 0u; b < 16u; ++b) {
            uint16_t mk = (uint16_t)(1u << b);
            for (size_t i = 0u; i < wl; ++i) {
                z[i] = (m == 0) ? (uint16_t)(w[i] & (uint16_t)~mk) : (uint16_t)(w[i] | mk);
            }
            vida_wave_bist_report_t r;
            size_t of = 0u;
            vida_wave_err_t e = vida_wave_decode_frame_i32(c, z, wl, out, 256u, &of, &r);
            if (e == VIDA_ERR_CORRUPT) {
                ++corr;
            } else if (e != VIDA_OK) {
                ++loc;
            } else if (memcmp(in, out, sizeof(in)) != 0) {
                ++mal;
            } else {
                ++igual;
            }
            (void)vida_bist_canary_verify_blind(&z[VIDA_WAVE_CANARY_OFFSET], w[4], &r);
            todos += (r.dma_canary_mask == 0xFFFFu) ? 1u : 0u;
            bit += (r.fault_bit_mask == mk) ? 1u : 0u;
        }
        EXP_ROW(f, "%s,16,%u,%u,%u,%u,%u,%u\n", (m == 0) ? "linea_fija_0" : "linea_fija_1",
                corr, loc, mal, igual, todos, bit);
    }
    free(w);
    free(z);
    e2e_ctx_free(c);
    if (f != NULL) {
        fclose(f);
    }
}

static void test1(const char *dir) {
    FILE *f = exp_csv(dir, "test1_exactitud.csv",
        "caso,senal,bits,canales,api,muestras,supertramas,max_abs_error,mismatched_samples,"
        "bit_exact,estados_no_ok,side_bits_max,bps_total,control_casos,control_correctos,"
        "ubsan_alerts,asan_alerts");
    for (size_t s = 0u; s < 9u; ++s) {
        for (uint8_t ch = 1u; ch <= 16u; ++ch) {
            t1_caso(f, &k_t1_sig[s], ch, 16u, true);
            t1_caso(f, &k_t1_sig[s], ch, 16u, false);
            t1_caso(f, &k_t1_sig[s], ch, 24u, false);
            t1_caso(f, &k_t1_sig[s], ch, 32u, false);
        }
    }
    t1_controles(f);
    if (f != NULL) {
        fclose(f);
    }
    t1b_payload(dir);
    t1c_linea_fija(dir);
    printf("  Test 1 terminado\n");
}

/* ========================================================================= *
 * TEST 2 — Exhaustividad algebraica y Control Negativo A (P2)
 * ========================================================================= */
static uint8_t  g_visto[65536];
static uint16_t g_in[65536], g_a[65536], g_b[65536], g_d[65536], g_e[65536];

static void t2_positivo(FILE *f, uint16_t c) {
    uint32_t a = 2u * (uint32_t)c + 1u;
    unsigned dist = 0u, espejo = 0u, inv_ok = 0u;
    uint32_t syn_s = 0u, syn_w = 0u, syn_v = 0u, syn_1 = 0u;
    unsigned disc_fwd = 0u, disc_inv = 0u;
    memset(g_visto, 0, sizeof(g_visto));
    for (uint32_t h = 0u; h < 65536u; ++h) {
        g_in[h] = (uint16_t)h;
        uint16_t y = vida_f16_fwd((uint16_t)h, c);
        if (g_visto[y] == 0u) {
            g_visto[y] = 1u;
            ++dist;
        }
        if ((uint16_t)(y ^ vida_f16_fwd((uint16_t)~h, c)) == 0x8000u) {
            ++espejo;
        }
        uint16_t s1 = 0u;
        if (vida_f16_inv(y, c, &s1) == h) {
            ++inv_ok;
        }
        syn_1 |= s1;
        if ((uint32_t)y != e2e_f_general(h, a, c, 16u)) {
            ++disc_fwd;
        }
    }
    vida_f16_fwd_batch_scalar(g_in, g_a, 65536u, c);
    vida_f16_fwd_batch_swar(g_in, g_b, 65536u, c);
    bool avx = vida_avx2_compiled();
    vida_wave_err_t ev = avx ? vida_f16_fwd_batch_avx2(g_in, g_d, 65536u, c, VIDA_FLAG_SIMD_SAVED)
                             : VIDA_ERR_UNSUPPORTED;
    for (uint32_t i = 0u; i < 65536u; ++i) {
        disc_fwd += (g_a[i] != g_b[i]) ? 1u : 0u;
        disc_fwd += (g_a[i] != vida_f16_fwd((uint16_t)i, c)) ? 1u : 0u;
        if (avx) {
            disc_fwd += (g_a[i] != g_d[i]) ? 1u : 0u;
        }
    }
    memcpy(g_e, g_a, sizeof(g_e));
    vida_f16_inv_batch_scalar(g_e, g_a, 65536u, c, &syn_s);
    vida_f16_inv_batch_swar(g_e, g_b, 65536u, c, &syn_w);
    if (avx) {
        ev = vida_f16_inv_batch_avx2(g_e, g_d, 65536u, c, VIDA_FLAG_SIMD_SAVED, &syn_v);
    }
    for (uint32_t i = 0u; i < 65536u; ++i) {
        disc_inv += (g_a[i] != i) ? 1u : 0u;
        disc_inv += (g_b[i] != i) ? 1u : 0u;
        if (avx) {
            disc_inv += (g_d[i] != i) ? 1u : 0u;
        }
    }
    uint32_t syn = syn_s | syn_w | syn_v | syn_1;
    EXP_ROW(f, "\"F_{%u,%u}\",positivo,prerregistrado,16,65536,%u,%u,%u,%u,%u,%u,%u,%u,%s,NA,NA\n",
            a, (unsigned)c, dist, 65536u - dist, espejo, 65536u - espejo, inv_ok,
            65536u - inv_ok, (unsigned)syn, disc_fwd + disc_inv,
            avx ? "escalar+swar+avx2" : "escalar+swar");
    espera(dist == 65536u && espejo == 65536u && inv_ok == 65536u && syn == 0u &&
           disc_fwd == 0u && disc_inv == 0u && (!avx || ev == VIDA_OK), "P2: control positivo");
}

static unsigned t2_general(FILE *f, uint32_t a, uint32_t c, unsigned k, bool prereg,
                           const char *testigo, int testigo_ok) {
    uint32_t n = 1u << k, comp = n - 1u;
    unsigned dist = 0u, espejo = 0u, crem = 0u;
    memset(g_visto, 0, sizeof(g_visto));
    for (uint32_t h = 0u; h < n; ++h) {
        uint32_t y = e2e_f_general(h, a, c, k);
        if (g_visto[y] == 0u) {
            g_visto[y] = 1u;
            ++dist;
        }
        espejo += ((y ^ e2e_f_general(h ^ comp, a, c, k)) == (1u << (k - 1u))) ? 1u : 0u;
        crem += (e2e_zipper_general(y, a, c, k) == h) ? 1u : 0u;
    }
    EXP_ROW(f, "\"F_{%u,%u}\",negativo,%s,%u,%u,%u,%u,%u,%u,%u,%u,NA,NA,mapa_general,%s,%s\n",
            a, c, prereg ? "prerregistrado" : "exploratorio", k, n, dist, n - dist, espejo,
            n - espejo, crem, n - crem, testigo,
            (testigo_ok < 0) ? "NA" : (testigo_ok != 0 ? "1" : "0"));
    return n - dist;
}

static void test2(const char *dir) {
    FILE *f = exp_csv(dir, "test2_exhaustividad_biyeccion.csv",
        "mapa,control,registro,k,estados,distinct_images,collisions,mirror_ok,mirror_fail,"
        "inv_exact,zipper_fail,alu_syndrome,backend_discrepancies,rutas,testigo,testigo_ok");
    t2_positivo(f, 1u);
    t2_positivo(f, 36u);
#define G(h, a, k) e2e_f_general((h), (a), 0u, (k))
    espera(t2_general(f, 5u, 0u, 3u, true, "F(0)==F(7)==0x0000",
                      G(0u, 5u, 3u) == 0u && G(7u, 5u, 3u) == 0u) == 4u, "P2: F_{5,0,3}");
    bool w5 = G(0u, 5u, 16u) == 0u && G(29127u, 5u, 16u) == 0u &&
              G(36408u, 5u, 16u) == 0x8004u && G(65535u, 5u, 16u) == 0x8004u;
    espera(w5 && t2_general(f, 5u, 0u, 16u, true,
                            "F(0)==F(29127)==0x0000;F(36408)==F(65535)==0x8004", w5) == 16724u,
           "P2: F_{5,0,16}");
    espera(t2_general(f, 2u, 0u, 1u, true, "F(0)==F(1)==0",
                      G(0u, 2u, 1u) == 0u && G(1u, 2u, 1u) == 0u) == 1u, "P2: F_{2,0,1}");
    espera(t2_general(f, 2u, 0u, 15u, true, "NA", -1) == 16384u, "P2: F_{2,0,15}");
    bool xor8001 = true;
    for (uint32_t h = 0u; h < 65536u; ++h) {
        if ((G(h, 2u, 16u) ^ G(h ^ 0xFFFFu, 2u, 16u)) != 0x8001u) {
            xor8001 = false;
        }
    }
    espera(xor8001 && t2_general(f, 2u, 0u, 16u, true, "XOR_espejo==0x8001_en_todos", xor8001) == 0u,
           "P2: F_{2,0,16}");
    espera(t2_general(f, 4u, 0u, 16u, true, "NA", -1) == 32768u, "P2: F_{4,0,16}");
#undef G
    /* Barrido exploratorio de colisiones para todo k = 1..16. */
    static const uint32_t as[3] = { 2u, 4u, 5u };
    for (size_t i = 0u; i < 3u; ++i) {
        for (unsigned k = 1u; k <= 16u; ++k) {
            (void)t2_general(f, as[i], 0u, k, false, "NA", -1);
        }
    }
    if (f != NULL) {
        fclose(f);
    }
    printf("  Test 2 terminado\n");
}

/* ========================================================================= *
 * TEST 3 — Trampa de avalancha, Control Negativo B (P3)
 * ========================================================================= */
enum { T3_FRAMES = 65536 };

/* Codifica con `flags`; devuelve palabras de carga útil. `rotar` = la constante
 * c avanza con frame_id (códec real); si no, se reinicia para usar F_{73,36}. */
static uint64_t t3_codifica(const int16_t *pcm, uint8_t ch, uint32_t flags, bool rotar,
                            bool pre_f, uint64_t *max_err, uint64_t *totales) {
    struct vida_wave_ctx *enc = e2e_ctx_alloc();
    struct vida_wave_ctx *dec = e2e_ctx_alloc();
    uint16_t *w = (uint16_t *)xmalloc(exp_cap(ch) * 2u);
    int16_t in[512], out[512];
    uint64_t carga = 0u;
    if (vida_wave_init(enc, ch, 16u, flags, 1u) != VIDA_OK ||
        vida_wave_init(dec, ch, 16u, flags, 1u) != VIDA_OK) {
        espera(false, "P3: init");
    }
    for (size_t p = 0u; p < T3_FRAMES; p += 256u) {
        size_t m = 256u * (size_t)ch, wl = 0u, of = 0u;
        const int16_t *src = pcm + p * (size_t)ch;
        for (size_t i = 0u; i < m; ++i) {
            in[i] = pre_f ? (int16_t)vida_f16_fwd((uint16_t)src[i], 36u) : src[i];
        }
        if (!rotar) {
            (void)vida_wave_reset(enc);
            (void)vida_wave_reset(dec);
        }
        vida_wave_bist_report_t rep;
        if (vida_wave_encode_frame_i16(enc, in, 256u, w, exp_cap(ch), &wl) != VIDA_OK ||
            vida_wave_decode_frame_i16(dec, w, wl, out, 256u, &of, &rep) != VIDA_OK) {
            espera(false, "P3: codificación/decodificación");
            *max_err = UINT64_MAX;
            break;
        }
        for (size_t i = 0u; i < m; ++i) {
            int32_t v = pre_f ? (int32_t)(int16_t)vida_f16_inv((uint16_t)out[i], 36u, NULL)
                              : (int32_t)out[i];
            int32_t d = v - (int32_t)src[i];
            uint64_t ad = (uint64_t)((d < 0) ? -d : d);
            if (ad > *max_err) {
                *max_err = ad;
            }
        }
        carga += wl - VIDA_WAVE_FRAME_HEADER_WORDS;
        *totales += wl;
    }
    free(w);
    e2e_ctx_free(enc);
    e2e_ctx_free(dec);
    return carga;
}

/* Exploratorio (NO prerregistrado): diseño 2x2 que separa el efecto de quitar
 * el predictor del efecto de F. El control negativo B sellado cambia ambas
 * cosas a la vez. Aquí cada canal se codifica solo, sin lifting; el residuo se
 * toma módulo 2^16 (invertible) y el predictor es el de menor tamaño. */
static uint64_t t3_celda(const int16_t *p, uint8_t ch, bool pred, bool con_f, bool *ok) {
    uint64_t total = 0u;
    int64_t x[256], e[256], v[256], r[256];
    uint16_t w[2048];
    for (size_t t = 0u; t < T3_FRAMES; t += 256u) {
        for (uint8_t c = 0u; c < ch; ++c) {
            for (size_t i = 0u; i < 256u; ++i) {
                x[i] = p[(t + i) * ch + c];
            }
            size_t mejor = SIZE_MAX;
            for (uint8_t pid = 0u; pid < (pred ? 8u : 1u); ++pid) {
                size_t wl = 0u, cons = 0u;
                *ok = vida_lpc_encode_channel(x, e, 256u, pid, NULL) == VIDA_OK && *ok;
                for (size_t i = 0u; i < 256u; ++i) {
                    uint16_t u = (uint16_t)((uint64_t)e[i] & 0xFFFFu);
                    v[i] = (int16_t)(con_f ? vida_f16_fwd(u, 36u) : u);
                }
                *ok = vida_rice_encode_block(v, 256u, 16u, w, 2048u, &wl) == VIDA_OK &&
                      vida_rice_decode_block(w, wl, 256u, 16u, r, &cons) == VIDA_OK &&
                      memcmp(r, v, sizeof(r)) == 0 && *ok;
                mejor = (wl < mejor) ? wl : mejor;
            }
            total += mejor;
        }
    }
    return total;
}

static void test3(const char *dir) {
    FILE *fx = exp_csv(dir, "exploratorio_factorial_F.csv",
        "senal,canales,bps_sin_predictor_sin_F,bps_sin_predictor_con_F,bps_con_predictor_sin_F,"
        "bps_con_predictor_con_F,efecto_F_con_predictor,ida_y_vuelta_ok");
    FILE *f = exp_csv(dir, "test3_avalancha_negativo.csv",
        "senal,tipo,canales,bits,muestras,constante_c,palabras_post,palabras_sin_F,palabras_pre,"
        "bps_post,bps_sin_F,bps_pre,delta_bps,bps_diag_F_lpc_rice,bps_total_supertrama_post,"
        "max_abs_error_post,max_abs_error_pre");
    static const exp_sig_t sg[6] = {
        { "sine_1k", E2E_SIG_SINE_1K },
        { "chirp_audio", E2E_SIG_CHIRP },
        { "seismic_PS", E2E_SIG_SEISMIC_PS },
        { "detector_transient", E2E_SIG_DETECTOR_TRANSIENT },
        { "audio_pcm_sintetico", EXP_SIG_MUSICA },
        { "white_noise_16b", E2E_SIG_WHITE_NOISE },
    };
    for (size_t s = 0u; s < 6u; ++s) {
        for (uint8_t ch = 1u; ch <= 2u; ++ch) {
            size_t n = (size_t)T3_FRAMES * ch;
            int32_t *p32 = (int32_t *)xmalloc(n * 4u);
            int16_t *p16 = (int16_t *)xmalloc(n * 2u);
            uint64_t rng = 0xABCDEFu;
            exp_gen(sg[s].tipo, p32, ch, T3_FRAMES, 16u, 0u, &rng);
            e2e_i32_to_i16(p32, p16, n);
            {
                bool ok = true;
                double q = 16.0 / (double)n;
                double a = q * (double)t3_celda(p16, ch, false, false, &ok);
                double b = q * (double)t3_celda(p16, ch, false, true, &ok);
                double c = q * (double)t3_celda(p16, ch, true, false, &ok);
                double d = q * (double)t3_celda(p16, ch, true, true, &ok);
                EXP_ROW(fx, "%s,%u,%.4f,%.4f,%.4f,%.4f,%.4f,%d\n", sg[s].nombre, (unsigned)ch,
                        a, b, c, d, d - c, ok ? 1 : 0);
                espera(ok, "exploratorio: factorial ida y vuelta");
            }
            for (int rot = 0; rot < 2; ++rot) {
                uint64_t e_post = 0u, e_sin = 0u, e_pre = 0u, e_dg = 0u, tot = 0u, x = 0u;
                uint64_t wp = t3_codifica(p16, ch, VIDA_FLAG_NONE, rot != 0, false, &e_post, &tot);
                uint64_t ws = t3_codifica(p16, ch, VIDA_FLAG_BYPASS_BIJ, rot != 0, false, &e_sin, &x);
                uint64_t wr = t3_codifica(p16, ch, VIDA_FLAG_PRE_RICE_BIJ, rot != 0, false, &e_pre, &x);
                uint64_t wd = t3_codifica(p16, ch, VIDA_FLAG_BYPASS_BIJ, rot != 0, true, &e_dg, &x);
                double q = 16.0 / (double)n;
                double post = (double)wp * q, pre = (double)wr * q;
                const char *tipo = (s < 4u) ? "estructurada" : ((s == 4u) ? "exploratoria" : "referencia");
                EXP_ROW(f, "%s,%s,%u,16,%zu,%s,%llu,%llu,%llu,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%llu,%llu\n",
                        sg[s].nombre, tipo, (unsigned)ch, n, (rot != 0) ? "36+frame_id" : "36",
                        (unsigned long long)wp, (unsigned long long)ws, (unsigned long long)wr,
                        post, (double)ws * q, pre, pre - post, (double)wd * q, (double)tot * q,
                        (unsigned long long)e_post, (unsigned long long)e_pre);
                if (s < 4u) {
                    espera(pre - post >= 2.0 && pre >= 15.5 && wp == ws && e_post == 0u && e_pre == 0u,
                           "P3: señal estructurada");
                }
                espera(e_sin == 0u && e_dg == 0u, "P3: variantes diagnósticas exactas");
            }
            free(p32);
            free(p16);
        }
    }
    if (f != NULL) {
        fclose(f);
        fclose(fx);
    }
    printf("  Test 3 terminado\n");
}

/* ========================================================================= *
 * TEST 6 — Ciclos límite Q15 y sintetizador 2-ádico (P6)
 * ========================================================================= */
enum { T6_PASOS = 20000 };

typedef struct t6_acc {
    uint64_t estados, ciclos;
    size_t   pasos_max;
} t6_acc_t;

static void t6_prueba(t6_acc_t *a, uint8_t pid, const int64_t *v, uint8_t ord) {
    size_t st = 0u;
    ++a->estados;
    if (e2e_lpc_check_zero_convergence(pid, v, ord, T6_PASOS, &st) != 0) {
        ++a->ciclos;
    } else if (st > a->pasos_max) {
        a->pasos_max = st;
    }
}

/* Control C1: ¿la recursión con redondeo al más cercano vuelve a un estado no
 * nulo? Se exige recurrencia exacta, no solo «seguir siendo distinto de cero». */
static bool t6_ciclo_redondeo(const int32_t co[4], uint8_t ord, const int64_t *v) {
    int64_t h[4] = { 0, 0, 0, 0 }, r[4];
    for (uint8_t i = 0u; i < ord; ++i) {
        h[i] = v[ord - 1u - i];
    }
    for (int fase = 0; fase < 2; ++fase) {
        memcpy(r, h, sizeof(r));
        for (int t = 0; t < T6_PASOS; ++t) {
            int64_t acc = 0;
            for (int i = 0; i < 4; ++i) {
                acc += (int64_t)co[i] * h[i];
            }
            int64_t x = e2e_q15_round_nearest(acc);
            h[3] = h[2];
            h[2] = h[1];
            h[1] = h[0];
            h[0] = x;
            if (fase == 1 && memcmp(h, r, (size_t)ord * sizeof(int64_t)) == 0) {
                for (uint8_t i = 0u; i < ord; ++i) {
                    if (h[i] != 0) {
                        return true;
                    }
                }
                return false;
            }
        }
    }
    return false;
}

static int cmp_u64s(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x < y) ? -1 : ((x > y) ? 1 : 0);
}

static void test6(const char *dir) {
    FILE *f = exp_csv(dir, "test6_estabilidad_q15_dither.csv",
        "parte,elemento,metodo,estados,limit_cycles,pasos_max_convergencia,longitud_ciclo,"
        "state_collapses,muestras,mean_lsb,r1,var_ratio,puntos_finales,pasos_colapso,punto_fijo");
    static const char *nom[4] = { "P4_leaky1", "P5_l1_ar4", "P6_res95", "P7_res998" };
    static const uint64_t esperado[4] = { 133u, 93537u, 16647u, 16647u };
    static const int64_t esq2[6][2] = {
        { 32768LL, 32768LL }, { -32768LL, -32768LL }, { 100000LL, 100000LL },
        { -100000LL, -100000LL }, { 100000LL, -100000LL }, { -100000LL, 100000LL } };

    for (uint8_t p = 0u; p < 4u; ++p) {
        uint8_t pid = (uint8_t)(4u + p), ord = 0u;
        int32_t co[4];
        vida_lpc_get_preset(pid, co, &ord);
        t6_acc_t a = { 0u, 0u, 0u };
        uint64_t c1_n = 0u, c1_c = 0u;
        if (ord == 1u) {
            for (int64_t x = -64; x <= 64; ++x) {
                t6_prueba(&a, pid, &x, 1u);
            }
            static const int64_t ex[4] = { -100000LL, -32768LL, 32768LL, 100000LL };
            for (int i = 0; i < 4; ++i) {
                t6_prueba(&a, pid, &ex[i], 1u);
            }
            for (int64_t x = -32; x <= 32; ++x) {
                if (x != 0) {
                    ++c1_n;
                    c1_c += t6_ciclo_redondeo(co, 1u, &x) ? 1u : 0u;
                }
            }
        } else if (ord == 2u) {
            for (int64_t x = -64; x <= 64; ++x) {
                for (int64_t y = -64; y <= 64; ++y) {
                    int64_t v[2] = { x, y };
                    t6_prueba(&a, pid, v, 2u);
                }
            }
            for (int i = 0; i < 6; ++i) {
                t6_prueba(&a, pid, esq2[i], 2u);
            }
            for (int64_t x = -16; x <= 16; ++x) {
                for (int64_t y = -16; y <= 16; ++y) {
                    if (x != 0 || y != 0) {
                        int64_t v[2] = { x, y };
                        ++c1_n;
                        c1_c += t6_ciclo_redondeo(co, 2u, v) ? 1u : 0u;
                    }
                }
            }
        } else {
            int64_t v[4];
            for (v[0] = -8; v[0] <= 8; ++v[0]) {
                for (v[1] = -8; v[1] <= 8; ++v[1]) {
                    for (v[2] = -8; v[2] <= 8; ++v[2]) {
                        for (v[3] = -8; v[3] <= 8; ++v[3]) {
                            int64_t w[4] = { v[0], v[1], v[2], v[3] };
                            t6_prueba(&a, pid, w, 4u);
                        }
                    }
                }
            }
            for (unsigned m = 0u; m < 16u; ++m) {
                int64_t mag = ((m & 1u) == 0u) ? 100000LL : 32768LL;
                int64_t w[4];
                for (unsigned i = 0u; i < 4u; ++i) {
                    w[i] = (((m >> i) & 1u) != 0u) ? mag : -mag;
                }
                t6_prueba(&a, pid, w, 4u);
            }
            uint64_t rng = 2026u;
            for (int j = 0; j < 10000; ++j) {
                int64_t w[4];
                for (int i = 0; i < 4; ++i) {
                    w[i] = (int64_t)(e2e_splitmix64(&rng) % 131073u) - 65536LL;
                }
                t6_prueba(&a, pid, w, 4u);
            }
            for (int64_t x = -16; x <= 16; ++x) {
                if (x != 0) {
                    int64_t w[4] = { x, x, x, x };
                    ++c1_n;
                    c1_c += t6_ciclo_redondeo(co, 4u, w) ? 1u : 0u;
                }
            }
        }
        EXP_ROW(f, "P6a,%s,trunc_zero,%llu,%llu,%zu,NA,NA,NA,NA,NA,NA,NA,NA,NA\n", nom[p],
                (unsigned long long)a.estados, (unsigned long long)a.ciclos, a.pasos_max);
        EXP_ROW(f, "P6a_control_C1,%s,round_nearest,%llu,%llu,NA,NA,NA,NA,NA,NA,NA,NA,NA,NA\n",
                nom[p], (unsigned long long)c1_n, (unsigned long long)c1_c);
        espera(a.estados == esperado[p] && a.ciclos == 0u, "P6a: 0 ciclos límite con trunc_zero");
        espera(c1_c > 0u, "P6a: el control C1 exhibe ciclos límite");
    }

    static const uint32_t cs[3] = { 0x79B5u, 5u, 7u };
    for (int i = 0; i < 3; ++i) {
        uint32_t s = 0u, n = 0u;
        memset(g_visto, 0, sizeof(g_visto));
        while (g_visto[s] == 0u) {
            g_visto[s] = 1u;
            ++n;
            s = (s + ((s * s) | cs[i])) & 0xFFFFu;
        }
        bool cierra = (s == 0u);
        EXP_ROW(f, "P6b_ciclo_k16,klimov_shamir_C=0x%04X,iteracion_completa,65536,NA,NA,%u,%u,NA,NA,NA,NA,NA,NA,NA\n",
                cs[i], n, cierra ? 65536u - n : 65536u);
        espera(n == 65536u && cierra, "P6b: ciclo único de 65536");
    }

    static const size_t ns[2] = { 65536u, 262144u };
    for (int i = 0; i < 2; ++i) {
        size_t n = ns[i];
        vida_wave_dither_state_t st;
        vida_dither_init(&st, 0x5EEDu);
        uint64_t *est = (uint64_t *)xmalloc(n * 8u);
        double *d = (double *)xmalloc(n * sizeof(double));
        double suma = 0.0, v = 0.0, c = 0.0;
        for (size_t t = 0u; t < n; ++t) {
            est[t] = st.ks_state;
            d[t] = (double)vida_dither_tpdf(&st, 1u);
            suma += d[t];
        }
        double media = suma / (double)n;
        for (size_t t = 0u; t < n; ++t) {
            v += (d[t] - media) * (d[t] - media);
            if (t > 0u) {
                c += (d[t] - media) * (d[t - 1u] - media);
            }
        }
        double r1 = c / v, vr = (v / (double)n) / 0.5;
        qsort(est, n, sizeof(uint64_t), cmp_u64s);
        unsigned rep = 0u;
        for (size_t t = 1u; t < n; ++t) {
            rep += (est[t] == est[t - 1u]) ? 1u : 0u;
        }
        EXP_ROW(f, "P6b_tpdf,tpdf_1lsb,klimov_shamir+F32,NA,NA,NA,NA,%u,%zu,%.6f,%.6f,%.6f,NA,NA,NA\n",
                rep, n, media, r1, vr);
        espera(rep == 0u && fabs(media) < 0.05 && fabs(r1) < 0.02 && vr >= 0.95 && vr <= 1.05,
               "P6b: estadística TPDF");
        free(est);
        free(d);
    }

    /* Trayectorias a entrada cero desde (16, 16), para la figura 4. */
    FILE *tr = exp_csv(dir, "test6_trayectorias.csv", "elemento,metodo,paso,x");
    for (uint8_t pid = 6u; tr != NULL && pid <= 7u; ++pid) {
        uint8_t ord = 0u;
        int32_t co[4];
        vida_lpc_get_preset(pid, co, &ord);
        for (int met = 0; met < 2; ++met) {
            int64_t x1 = 16, x2 = 16;
            for (int t = 0; t < 400; ++t) {
                EXP_ROW(tr, "%s,%s,%d,%lld\n", nom[pid - 4u],
                        (met == 0) ? "trunc_zero" : "round_nearest", t, (long long)x1);
                int64_t acc = (int64_t)co[0] * x1 + (int64_t)co[1] * x2;
                x2 = x1;
                x1 = (met == 0) ? vida_q15_trunc_zero(acc) : e2e_q15_round_nearest(acc);
            }
        }
    }
    if (tr != NULL) {
        fclose(tr);
    }

    FILE *co2 = exp_csv(dir, "test6_colapso.csv", "mapa,paso,estados_vivos");
    static const uint32_t c2[2][2] = { { 3u, 1u }, { 73u, 36u } };
    for (int i = 0; i < 2; ++i) {
        uint32_t *s = (uint32_t *)xmalloc(65536u * 4u);
        for (uint32_t h = 0u; h < 65536u; ++h) {
            s[h] = h;
        }
        unsigned pasos = 0u, vivos = 65536u;
        EXP_ROW(co2, "\"g_{%u,%u}\",0,65536\n", c2[i][0], c2[i][1]);
        while (vivos > 1u && pasos < 64u) {
            memset(g_visto, 0, sizeof(g_visto));
            vivos = 0u;
            for (uint32_t h = 0u; h < 65536u; ++h) {
                s[h] = ((c2[i][0] * s[h] + c2[i][1]) ^ s[h]) & 0xFFFFu;
                if (g_visto[s[h]] == 0u) {
                    g_visto[s[h]] = 1u;
                    ++vivos;
                }
            }
            ++pasos;
            EXP_ROW(co2, "\"g_{%u,%u}\",%u,%u\n", c2[i][0], c2[i][1], pasos, vivos);
        }
        bool fijo = (((c2[i][0] * s[0] + c2[i][1]) ^ s[0]) & 0xFFFFu) == s[0];
        EXP_ROW(f, "P6b_control_C2,\"g_{%u,%u}\",mapa_ingenuo_a_impar,65536,NA,NA,NA,NA,NA,NA,NA,NA,%u,%u,%u\n",
                c2[i][0], c2[i][1], vivos, pasos, s[0]);
        espera(vivos == 1u && pasos <= 16u && fijo, "P6b: el control C2 colapsa");
        free(s);
    }
    /* Contraste: el núcleo Klimov-Shamir aplicado al mismo conjunto completo. */
    for (uint32_t h = 0u; h < 65536u; ++h) {
        g_in[h] = (uint16_t)h;
    }
    for (unsigned p = 0u; p <= 16u; ++p) {
        unsigned vivos = 0u;
        memset(g_visto, 0, sizeof(g_visto));
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint32_t v = g_in[h];
            vivos += (g_visto[v] == 0u) ? 1u : 0u;
            g_visto[v] = 1u;
            g_in[h] = (uint16_t)(v + ((v * v) | 0x79B5u));
        }
        EXP_ROW(co2, "klimov_shamir,%u,%u\n", p, vivos);
        espera(vivos == 65536u, "P6b: Klimov-Shamir conserva todos los estados");
    }
    if (co2 != NULL) {
        fclose(co2);
    }
    if (f != NULL) {
        fclose(f);
    }
    printf("  Test 6 terminado\n");
}

int main(int argc, char **argv) {
    const char *dir = (argc > 1) ? argv[1] : NULL;
    printf("VIDA-Wave v1.0.0 - bateria experimental (Tests 1, 2, 3 y 6)\n");
    test1(dir);
    test2(dir);
    test3(dir);
    test6(dir);
    printf("SUITE|no_observadas=%llu\n", (unsigned long long)g_fallas);
    return (g_fallas == 0u) ? 0 : 1;
}
