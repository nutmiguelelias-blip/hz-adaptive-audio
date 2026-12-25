/*
 * VIDA-Wave v1.0.0 — Test 5: rendimiento y huella de memoria (P5)
 *
 * Uso: bench_vidawave [DIRECTORIO_CSV]
 * Protocolo prerregistrado: 64 pasadas de calentamiento descartadas y luego
 * repeticiones medidas (aquí 201 en los microbenchmarks y 51 en el códec);
 * mediana e intercuartil; doble reloj (rdtscp y CLOCK_MONOTONIC).
 * Compílese SIN sanitizadores.
 * SPDX-License-Identifier: Apache-2.0
 */
#include "vida_exp_common.h"

#if defined(__x86_64__) || defined(__i386__)
#define EXP_TSC 1
static inline uint64_t tsc(void) {
    uint32_t lo, hi, aux;
    __asm__ __volatile__("rdtscp" : "=a"(lo), "=d"(hi), "=c"(aux));
    __asm__ __volatile__("lfence" ::: "memory");
    return ((uint64_t)hi << 32u) | (uint64_t)lo;
}
#else
#define EXP_TSC 0
static inline uint64_t tsc(void) { return 0u; }
#endif

enum { N = 4096, CAL = 64, REP = 201, REP_COD = 51, TRAMAS = 188 };

typedef struct est { double cyc, cyc_iqr, ns, ns_iqr; } est_t;

static double cuantil(double *v, int n, double q) {
    qsort(v, (size_t)n, sizeof(double), e2e_cmp_double);
    return v[(int)(q * (double)(n - 1) + 0.5)];
}

static est_t resume(double *cy, double *ns, int n, double unidades) {
    est_t e;
    for (int i = 0; i < n; ++i) {
        cy[i] /= unidades;
        ns[i] /= unidades;
    }
    e.cyc = cuantil(cy, n, 0.5);
    e.cyc_iqr = cuantil(cy, n, 0.75) - cuantil(cy, n, 0.25);
    e.ns = cuantil(ns, n, 0.5);
    e.ns_iqr = cuantil(ns, n, 0.75) - cuantil(ns, n, 0.25);
    return e;
}

static _Alignas(64) uint16_t g_x[N], g_y[N], g_o[N], g_t[N];
static const uint16_t C36 = 36u;
static uint32_t g_syn = 0u;

/* op: 0 inversa, 1 directa, 2 directa+inversa; r: 0 escalar, 1 SWAR, 2 AVX2 */
static void nucleo(int op, int r) {
    if (op == 0) {
        if (r == 0) {
            vida_f16_inv_batch_scalar(g_y, g_o, N, C36, &g_syn);
        } else if (r == 1) {
            vida_f16_inv_batch_swar(g_y, g_o, N, C36, &g_syn);
        } else {
            (void)vida_f16_inv_batch_avx2(g_y, g_o, N, C36, VIDA_FLAG_SIMD_SAVED, &g_syn);
        }
        return;
    }
    uint16_t *dst = (op == 1) ? g_o : g_t;
    if (r == 0) {
        vida_f16_fwd_batch_scalar(g_x, dst, N, C36);
    } else if (r == 1) {
        vida_f16_fwd_batch_swar(g_x, dst, N, C36);
    } else {
        (void)vida_f16_fwd_batch_avx2(g_x, dst, N, C36, VIDA_FLAG_SIMD_SAVED);
    }
    if (op == 2) {
        if (r == 0) {
            vida_f16_inv_batch_scalar(g_t, g_o, N, C36, &g_syn);
        } else if (r == 1) {
            vida_f16_inv_batch_swar(g_t, g_o, N, C36, &g_syn);
        } else {
            (void)vida_f16_inv_batch_avx2(g_t, g_o, N, C36, VIDA_FLAG_SIMD_SAVED, &g_syn);
        }
    }
}

static const char *k_ruta[3] = { "escalar", "gpr_swar", "avx2" };

static int micro(FILE *f, int rutas) {
    static const char *no[3] = { "vida_f16_inv", "vida_f16_fwd", "vida_f16_fwd+inv" };
    static double cy[REP], ns[REP];
    int malas = 0;
    uint64_t rng = 5u;
    for (int i = 0; i < N; ++i) {
        g_x[i] = (uint16_t)e2e_splitmix64(&rng);
        g_y[i] = vida_f16_fwd(g_x[i], C36);
    }
    for (int op = 0; op < 3; ++op) {
        est_t e[3];
        for (int r = 0; r < rutas; ++r) {
            memset(g_o, 0, sizeof(g_o));
            nucleo(op, r);
            if (memcmp(g_o, (op == 1) ? g_y : g_x, sizeof(g_o)) != 0) {
                ++malas; /* salida idéntica bit a bit ANTES de medir */
            }
            for (int i = 0; i < CAL; ++i) {
                nucleo(op, r);
            }
            for (int i = 0; i < REP; ++i) {
                uint64_t n0 = e2e_now_ns(), t0 = tsc();
                nucleo(op, r);
                uint64_t t1 = tsc(), n1 = e2e_now_ns();
                cy[i] = (double)(t1 - t0);
                ns[i] = (double)(n1 - n0);
            }
            e[r] = resume(cy, ns, REP, (double)N);
        }
        for (int r = 0; r < rutas; ++r) {
            double base = EXP_TSC ? e[r].cyc : e[r].ns;
            double esc = (EXP_TSC ? e[0].cyc : e[0].ns) / base;
            double sw = (EXP_TSC ? e[1].cyc : e[1].ns) / base;
            EXP_ROW(f, "%s,NA,%s,NA,palabra_u16,%d,%d,%d,%.4f,%.4f,%.4f,%.4f,%.1f,%.3f,%.3f,NA,NA,NA\n",
                    no[op], k_ruta[r], N, CAL, REP, e[r].cyc, e[r].cyc_iqr, e[r].ns, e[r].ns_iqr,
                    2000.0 / e[r].ns, esc, sw);
            printf("  %-17s %-9s %8.3f cic/pal %8.3f ns/pal %9.1f MB/s  x%.2f\n", no[op], k_ruta[r],
                   e[r].cyc, e[r].ns, 2000.0 / e[r].ns, esc);
        }
    }
    return malas + ((g_syn != 0u) ? 1 : 0);
}

typedef struct flujo {
    int16_t  *pcm, *out;
    uint16_t *w;
    size_t    len[TRAMAS];
} flujo_t;
enum { CAP = 4096 };

/* ruta < 0: códec normal (biyección integrada). ruta 0..2: códec con BYPASS y
 * la biyección aplicada por lotes con la ruta indicada sobre la carga útil. */
static bool codifica(struct vida_wave_ctx *c, flujo_t *s, int ruta) {
    bool ok = vida_wave_reset(c) == VIDA_OK;
    for (int t = 0; t < TRAMAS; ++t) {
        uint16_t *w = s->w + (size_t)t * CAP;
        ok = vida_wave_encode_frame_i16(c, s->pcm + (size_t)t * 512u, 256u, w, CAP, &s->len[t]) ==
                 VIDA_OK && ok;
        if (ruta >= 0) {
            uint16_t *p = w + VIDA_WAVE_FRAME_HEADER_WORDS;
            size_t n = s->len[t] - VIDA_WAVE_FRAME_HEADER_WORDS;
            if (ruta == 0) {
                vida_f16_fwd_batch_scalar(p, p, n, w[4]);
            } else if (ruta == 1) {
                vida_f16_fwd_batch_swar(p, p, n, w[4]);
            } else {
                ok = vida_f16_fwd_batch_avx2(p, p, n, w[4], VIDA_FLAG_SIMD_SAVED) == VIDA_OK && ok;
            }
        }
    }
    return ok;
}

static bool decodifica(struct vida_wave_ctx *c, flujo_t *s, int ruta) {
    static _Alignas(64) uint16_t tmp[CAP];
    bool ok = vida_wave_reset(c) == VIDA_OK;
    for (int t = 0; t < TRAMAS; ++t) {
        const uint16_t *w = s->w + (size_t)t * CAP;
        if (ruta >= 0) {
            size_t n = s->len[t] - VIDA_WAVE_FRAME_HEADER_WORDS;
            memcpy(tmp, w, VIDA_WAVE_FRAME_HEADER_WORDS * 2u);
            const uint16_t *p = w + VIDA_WAVE_FRAME_HEADER_WORDS;
            uint16_t *q = tmp + VIDA_WAVE_FRAME_HEADER_WORDS;
            if (ruta == 0) {
                vida_f16_inv_batch_scalar(p, q, n, w[4], &g_syn);
            } else if (ruta == 1) {
                vida_f16_inv_batch_swar(p, q, n, w[4], &g_syn);
            } else {
                ok = vida_f16_inv_batch_avx2(p, q, n, w[4], VIDA_FLAG_SIMD_SAVED, &g_syn) == VIDA_OK && ok;
            }
            w = tmp;
        }
        size_t of = 0u;
        vida_wave_bist_report_t r;
        ok = vida_wave_decode_frame_i16(c, w, s->len[t], s->out + (size_t)t * 512u, 256u, &of, &r) ==
                 VIDA_OK && r.ok == 1u && ok;
    }
    return ok;
}

static int codec(FILE *f, int rutas) {
    static const exp_sig_t sg[5] = {
        { "audio_pcm_sintetico", EXP_SIG_MUSICA }, { "sine_1k", E2E_SIG_SINE_1K },
        { "chirp_audio", E2E_SIG_CHIRP }, { "seismic_PS", E2E_SIG_SEISMIC_PS },
        { "detector_transient", E2E_SIG_DETECTOR_TRANSIENT } };
    static double cy[REP_COD], ns[REP_COD];
    const size_t m = (size_t)TRAMAS * 512u;
    int malas = 0;
    flujo_t s;
    int32_t *p32 = (int32_t *)malloc(m * 4u);
    s.pcm = (int16_t *)malloc(m * 2u);
    s.out = (int16_t *)malloc(m * 2u);
    s.w = (uint16_t *)malloc((size_t)TRAMAS * CAP * 2u);
    struct vida_wave_ctx *c = e2e_ctx_alloc();
    if (p32 == NULL || s.pcm == NULL || s.out == NULL || s.w == NULL || c == NULL) {
        return 1;
    }
    for (int k = 0; k < 5; ++k) {
        uint64_t rng = 0x5151u, ref = 0u;
        exp_gen(sg[k].tipo, p32, 2u, (size_t)TRAMAS * 256u, 16u, 0u, &rng);
        e2e_i32_to_i16(p32, s.pcm, m);
        for (int r = -1; r < rutas; ++r) {
            /* La ruta escalar con bypass difiere del códec normal en la bandera
             * de cabecera; la carga útil debe ser idéntica bit a bit. */
            if (vida_wave_init(c, 2u, 16u, (r < 0) ? 0u : VIDA_FLAG_BYPASS_BIJ, 7u) != VIDA_OK ||
                !codifica(c, &s, r)) {
                ++malas;
            }
            uint64_t h = 1469598103934665603ULL, pal = 0u;
            for (int t = 0; t < TRAMAS; ++t) {
                for (size_t i = VIDA_WAVE_FRAME_HEADER_WORDS; i < s.len[t]; ++i) {
                    h = (h ^ s.w[(size_t)t * CAP + i]) * 1099511628211ULL;
                }
                pal += s.len[t];
            }
            if (r < 0) {
                ref = h;
            } else if (h != ref) {
                ++malas;
            }
            memset(s.out, 0, m * 2u);
            if (!decodifica(c, &s, r) || memcmp(s.out, s.pcm, m * 2u) != 0) {
                ++malas;
            }
            double bt = (double)pal * 16.0 / (double)m;
            double bp = ((double)pal - (double)TRAMAS * 80.0) * 16.0 / (double)m;
            for (int dir = 0; dir < 2; ++dir) {
                for (int i = -CAL; i < REP_COD; ++i) {
                    uint64_t n0 = e2e_now_ns(), t0 = tsc();
                    bool ok = (dir == 0) ? codifica(c, &s, r) : decodifica(c, &s, r);
                    uint64_t t1 = tsc(), n1 = e2e_now_ns();
                    malas += ok ? 0 : 1;
                    if (i >= 0) {
                        cy[i] = (double)(t1 - t0);
                        ns[i] = (double)(n1 - n0);
                    }
                }
                est_t e = resume(cy, ns, REP_COD, (double)m);
                double rtf = 1e9 / (e.ns * 96000.0);
                const char *carga = (dir == 0) ? ((r < 0) ? "codec_encode" : "codec_encode_bypass+F_lote")
                                               : ((r < 0) ? "codec_decode" : "codec_decode_bypass+F_lote");
                EXP_ROW(f, "%s,%s,%s,2,muestra_canal,%zu,%d,%d,%.4f,%.4f,%.4f,%.4f,%.1f,NA,NA,%.1f,%.4f,%.4f\n",
                        carga, sg[k].nombre, (r < 0) ? "gpr_swar_integrado_kernel_safe" : k_ruta[r], m,
                        CAL, REP_COD, e.cyc, e.cyc_iqr, e.ns, e.ns_iqr, 2000.0 / e.ns, rtf, bp, bt);
                if (r < 0) {
                    printf("  %-13s %-20s %7.2f ns/muestra  RTF %7.1f  %.3f bps (%.3f con cabecera+canario)\n",
                           carga, sg[k].nombre, e.ns, rtf, bp, bt);
                }
            }
        }
    }
    free(p32);
    free(s.pcm);
    free(s.out);
    free(s.w);
    e2e_ctx_free(c);
    return malas + ((g_syn != 0u) ? 1 : 0);
}

int main(int argc, char **argv) {
    const char *dir = (argc > 1) ? argv[1] : NULL;
    int rutas = vida_avx2_compiled() ? 3 : 2;
    uint32_t syn = 0u;
    uint16_t a[16] = { 0u }, b[16];
    vida_wave_err_t g1 = vida_f16_fwd_batch_avx2(a, b, 16u, 36u, VIDA_FLAG_NONE);
    vida_wave_err_t g2 = vida_f16_inv_batch_avx2(a, b, 16u, 36u, VIDA_FLAG_NONE, &syn);
    printf("VIDA-Wave v1.0.0 - Test 5 (AVX2=%s, sizeof(ctx)=%zu, alignof=%zu)\n",
           (rutas == 3) ? "si" : "no", sizeof(struct vida_wave_ctx), _Alignof(struct vida_wave_ctx));

    FILE *h = exp_csv(dir, "test5_huella_memoria.csv", "metrica,valor");
    EXP_ROW(h, "sizeof_ctx_bytes,%zu\nalignof_ctx_bytes,%zu\nsizeof_ctx_mod_64,%zu\n",
            sizeof(struct vida_wave_ctx), _Alignof(struct vida_wave_ctx),
            sizeof(struct vida_wave_ctx) % 64u);
    EXP_ROW(h, "guarda_simd_fwd_retorno,%d\nguarda_simd_inv_retorno,%d\nVIDA_ERR_SIMD_UNSAFE,%d\n",
            (int)g1, (int)g2, (int)VIDA_ERR_SIMD_UNSAFE);
    EXP_ROW(h, "avx2_compilado,%d\n", (rutas == 3) ? 1 : 0);
    FILE *f = exp_csv(dir, "test5_benchmark_rendimiento.csv",
        "carga,corpus,backend,canales,unidad,n_unidades,calentamiento,repeticiones,"
        "ciclos_mediana,ciclos_iqr,ns_mediana,ns_iqr,mb_s,razon_vs_escalar,razon_vs_swar,rtf,"
        "bps_payload,bps_total");
    int malas = micro(f, rutas);
    malas += codec(f, rutas);
    EXP_ROW(h, "salidas_no_identicas,%d\n", malas);
    if (f != NULL) {
        fclose(f);
        fclose(h);
    }
    printf("BENCH|salidas_no_identicas=%d\n", malas);
    /* Sin permiso, la ruta AVX2 se niega; si no está compilada, dice que no existe. */
    vida_wave_err_t guarda = (rutas == 3) ? VIDA_ERR_SIMD_UNSAFE : VIDA_ERR_UNSUPPORTED;
    return (malas == 0 && g1 == guarda && g2 == guarda) ? 0 : 1;
}
