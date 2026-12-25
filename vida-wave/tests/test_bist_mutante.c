/*
 * VIDA-Wave v1.0.0 — Test 4: inyección exhaustiva de fallas en el BIST (P4)
 *
 * Se enlaza contra una copia del núcleo con ganchos de falla, generada por
 * scripts/mutar_nucleo.py. Los ganchos envuelven expresiones que ya existen en
 * vida_f16_fwd, vida_f16_inv y vida_f16_inv_batch_swar; aquí no se reescribe
 * ninguna aritmética. Con g_modo == SANO los ganchos son la identidad.
 *
 * Límite: son modelos de falla por software, no fallas físicas.
 *
 * Uso: test_bist_mutante [DIRECTORIO_CSV]
 * SPDX-License-Identifier: Apache-2.0
 */
#include "vida_exp_common.h"

uint64_t vf_afin(uint64_t v);
uint64_t vf_afin_directa(uint64_t v);
uint64_t vf_x(uint64_t v);
uint64_t vf_fx(uint64_t v);

enum modo { SANO = 0, X_FLIP, X_SA1, X_SA0, FX_FLIP, AF_FLIP, AF_SA1, AF_SA0 };
static enum modo g_modo = SANO;
static unsigned  g_bit = 0u;
static bool      g_directa = false; /* la misma ALU averiada también calcula F */

/* El bit b de cada carril: carriles de 16 bits en las posiciones 0 y 32. */
static uint64_t averia(uint64_t v, int tipo) {
    uint64_t m = (1ULL << g_bit) | (1ULL << (g_bit + 32u));
    return (tipo == 0) ? (v ^ m) : ((tipo == 1) ? (v | m) : (v & ~m));
}
uint64_t vf_x(uint64_t v) {
    return (g_modo >= X_FLIP && g_modo <= X_SA0) ? averia(v, (int)g_modo - (int)X_FLIP) : v;
}
uint64_t vf_fx(uint64_t v) {
    return (g_modo == FX_FLIP) ? averia(v, 0) : v;
}
uint64_t vf_afin(uint64_t v) {
    return (g_modo >= AF_FLIP) ? averia(v, (int)g_modo - (int)AF_FLIP) : v;
}
uint64_t vf_afin_directa(uint64_t v) {
    return (g_modo >= AF_FLIP && g_directa) ? averia(v, (int)g_modo - (int)AF_FLIP) : v;
}

static unsigned g_fallas = 0u;
static void espera(bool ok, const char *q) {
    if (!ok) {
        ++g_fallas;
        fprintf(stderr, "  [NO OBSERVADO] %s\n", q);
    }
}

int main(int argc, char **argv) {
    const char *dir = (argc > 1) ? argv[1] : NULL;
    const uint16_t c = 36u;
    FILE *f = exp_csv(dir, "test4_bist_fallas.csv",
        "capa,modo,injected,detected,tasa_deteccion,carril_exacto,bit_exacto,"
        "detectado_sindrome,detectado_sindrome_swar,detectado_solo_canario,detectado_combinado,bits_no_anclados_detectados,false_positives,"
        "palabras_lote,nota");
    FILE *g = exp_csv(dir, "test4_bist_detalle.csv",
        "modo,carril,bit,detectado,carril_reportado,bit_reportado,palabras_con_sindrome,"
        "palabras_lote,canario");

    static uint16_t y[65536], z[65536];
    for (uint32_t i = 0u; i < 65536u; ++i) {
        y[i] = (uint16_t)i;
    }

    /* ---- Control sano: canario ciego en 65,536 valores de c + un códec ---- */
    unsigned fp = 0u, controles = 0u;
    uint16_t seeds[16], can[64];
    uint64_t rng = 4u;
    for (uint32_t k = 0u; k < 65536u; ++k) {
        for (int i = 0; i < 16; ++i) {
            seeds[i] = (uint16_t)e2e_splitmix64(&rng);
        }
        vida_wave_bist_report_t r;
        vida_bist_canary_emit(seeds, (uint16_t)k, can);
        ++controles;
        if (vida_bist_canary_verify_blind(can, (uint16_t)k, &r) != VIDA_OK || r.ok != 1u ||
            r.dma_canary_mask != 0u || r.alu_syndrome != 0u) {
            ++fp;
        }
    }
    struct vida_wave_ctx *e = e2e_ctx_alloc(), *d = e2e_ctx_alloc();
    espera(vida_wave_init(e, 2u, 16u, 0u, 1u) == VIDA_OK &&
           vida_wave_init(d, 2u, 16u, 0u, 1u) == VIDA_OK, "P4: init");
    for (size_t k = 0u; k < 256u; ++k) {
        int32_t p[512], q[512];
        uint16_t w[4096];
        size_t wl = 0u, of = 0u;
        vida_wave_bist_report_t r;
        exp_gen(E2E_SIG_DETECTOR_TRANSIENT, p, 2u, 256u, 16u, k * 256u, &rng);
        ++controles;
        if (vida_wave_encode_frame_i32(e, p, 256u, w, 4096u, &wl) != VIDA_OK ||
            vida_wave_decode_frame_i32(d, w, wl, q, 256u, &of, &r) != VIDA_OK ||
            r.ok != 1u || r.dma_canary_mask != 0u || r.alu_syndrome != 0u) {
            ++fp;
        }
    }
    EXP_ROW(f, "control_sano,sin_falla,0,0,NA,NA,NA,NA,NA,NA,NA,NA,%u,%u,evaluaciones_sanas=%u\n",
            fp, 64u, controles);
    espera(fp == 0u, "P4: 0 falsos positivos");

    /* ---- Capa 1: canario DMA ciego, 16 carriles x 16 bits x 3 modos ---- */
    static const char *md[3] = { "dma_bit_flip", "dma_stuck_at_0", "dma_stuck_at_1" };
    for (int i = 0; i < 16; ++i) {
        seeds[i] = (uint16_t)e2e_splitmix64(&rng);
    }
    for (int m = 0; m < 3; ++m) {
        unsigned det = 0u, carril = 0u, bit = 0u;
        for (unsigned l = 0u; l < 16u; ++l) {
            for (unsigned b = 0u; b < 16u; ++b) {
                vida_bist_canary_emit(seeds, c, can);
                uint16_t mk = (uint16_t)(1u << b);
                if (m == 0) {
                    can[4u * l] = (uint16_t)(can[4u * l] ^ mk);
                } else {
                    for (unsigned w = 0u; w < 4u; ++w) {
                        uint16_t v = can[4u * l + w];
                        can[4u * l + w] = (m == 1) ? (uint16_t)(v & (uint16_t)~mk) : (uint16_t)(v | mk);
                    }
                }
                vida_wave_bist_report_t r;
                vida_wave_err_t er = vida_bist_canary_verify_blind(can, c, &r);
                bool dd = er != VIDA_OK && r.ok == 0u;
                det += dd ? 1u : 0u;
                carril += (dd && r.fault_lane == l && r.dma_canary_mask == (1u << l)) ? 1u : 0u;
                bit += (dd && r.fault_bit == b && r.fault_bit_mask == mk) ? 1u : 0u;
                EXP_ROW(g, "%s,%u,%u,%d,%u,%u,NA,NA,NA\n", md[m], l, b, dd ? 1 : 0,
                        (unsigned)r.fault_lane, (unsigned)r.fault_bit);
            }
        }
        EXP_ROW(f, "canario_dma_ciego,%s,256,%u,%.4f,%u,%u,NA,NA,NA,NA,NA,NA,NA,1_falla_simple_por_prueba\n",
                md[m], det, (double)det / 256.0, carril, bit);
        espera(det == 256u && carril == 256u && bit == 256u, "P4: canario DMA 256/256");
    }

    /* ---- Capa 2: síndrome ALU de 15 bits + canario con la ALU averiada ---- */
    static const char *ma[4] = { "alu_x_bit_flip", "alu_x_stuck_at_1", "alu_x_stuck_at_0",
                                 "alu_fx_bit_flip" };
    for (int m = 0; m < 4; ++m) {
        unsigned sin = 0u, sw = 0u, can_n = 0u, comb = 0u, noancl = 0u, loc = 0u;
        for (unsigned b = 0u; b < 16u; ++b) {
            uint32_t acc = 0u;
            unsigned pal = 0u;
            g_modo = (enum modo)(m + 1);
            g_bit = b;
            for (uint32_t i = 0u; i < 65536u; ++i) {
                uint16_t s = 0u;
                (void)vida_f16_inv(y[i], c, &s);
                acc |= s;
                pal += (s != 0u) ? 1u : 0u;
            }
            uint32_t acc_sw = 0u;
            vida_f16_inv_batch_swar(y, z, 65536u, c, &acc_sw);
            /* El canario se emite sano y se verifica con la falla persistente. */
            g_modo = SANO;
            vida_bist_canary_emit(seeds, c, can);
            g_modo = (enum modo)(m + 1);
            vida_wave_bist_report_t r;
            vida_wave_err_t er = vida_bist_canary_verify_blind(can, c, &r);
            g_modo = SANO;
            bool s_ok = acc != 0u, k_ok = er != VIDA_OK, co = s_ok || k_ok;
            sin += s_ok ? 1u : 0u;
            sw += (acc_sw != 0u) ? 1u : 0u;
            can_n += k_ok ? 1u : 0u;
            comb += co ? 1u : 0u;
            if ((m == 3) ? (b <= 14u) : (b >= 1u)) {
                noancl += s_ok ? 1u : 0u;
            }
            /* Localización: fallas en x => {b, b-1}; fallas en fx => b exacto. */
            unsigned lb = 16u;
            for (unsigned q = 0u; q < 16u; ++q) {
                if (((acc >> q) & 1u) != 0u) {
                    lb = q;
                    break;
                }
            }
            unsigned esp = (m == 3) ? b : ((b == 0u) ? 0u : (b - 1u));
            loc += (s_ok && lb == esp) ? 1u : 0u;
            char lbs[8] = "NA";
            if (lb < 16u) {
                snprintf(lbs, sizeof(lbs), "%u", lb);
            }
            EXP_ROW(g, "%s,NA,%u,%d,NA,%s,%u,65536,%d\n", ma[m], b, s_ok ? 1 : 0, lbs, pal, k_ok ? 1 : 0);
        }
        EXP_ROW(f, "sindrome_alu_15b,%s,16,%u,%.4f,NA,%u,%u,%u,%u,%u,%u,NA,65536,%s\n", ma[m], sin,
                (double)sin / 16.0, loc, sin, sw, can_n, comb, noancl,
                (m == 3) ? "bits_observables=0..14;bit_15_via_canario"
                         : ((m == 2) ? "localiza_max(0_b-1);bit_0_anclado_es_identidad" : "localiza_max(0_b-1);b=0_y_b=1_indistinguibles"));
        espera((m < 2) ? (sin == 16u) : (noancl == 15u), "P4: síndrome ALU");
        espera(m != 3 || comb == 16u, "P4: fx combinado con canario 16/16");
    }

    /* ---- Exploratorio (NO prerregistrado): falla persistente en a*x + c ----
     * El lazo y la comprobación final comparten la avería, así que el síndrome
     * puede quedar ciego. Se mide también con la directa compartiendo la ALU. */
    FILE *pf = exp_csv(dir, "exploratorio_alu_persistente.csv",
        "unidad,modo,alcance,bits,bits_con_salida_erronea,sindrome_escalar,sindrome_swar,canario,"
        "tramas_rechazadas,tramas_con_error_silencioso,tramas_correctas");
    static const char *mp[3] = { "bit_flip", "stuck_at_1", "stuck_at_0" };
    int32_t pcm[512], rec[512];
    static uint16_t wt[4096];
    size_t wl = 0u;
    exp_gen(E2E_SIG_SEISMIC_PS, pcm, 2u, 256u, 16u, 512u, &rng);
    (void)vida_wave_reset(e);
    espera(vida_wave_encode_frame_i32(e, pcm, 256u, wt, 4096u, &wl) == VIDA_OK, "P4: trama sana");
    for (int al = 0; al < 2; ++al) {
        for (int m = 0; m < 3; ++m) {
            unsigned err = 0u, s1 = 0u, s2 = 0u, ca = 0u, rech = 0u, sil = 0u, bien = 0u;
            for (unsigned b = 0u; b < 16u; ++b) {
                g_modo = SANO;
                vida_f16_inv_batch_swar(y, z, 65536u, c, NULL);
                vida_bist_canary_emit(seeds, c, can);
                g_modo = (enum modo)((int)AF_FLIP + m);
                g_bit = b;
                g_directa = (al == 1);
                uint32_t a1 = 0u, a2 = 0u;
                bool mala = false;
                for (uint32_t i = 0u; i < 65536u; ++i) {
                    uint16_t s = 0u;
                    mala = (vida_f16_inv(y[i], c, &s) != z[i]) || mala;
                    a1 |= s;
                }
                static uint16_t z2[65536];
                vida_f16_inv_batch_swar(y, z2, 65536u, c, &a2);
                vida_wave_bist_report_t r;
                ca += (vida_bist_canary_verify_blind(can, c, &r) != VIDA_OK) ? 1u : 0u;
                size_t of = 0u;
                vida_wave_err_t er = vida_wave_decode_frame_i32(d, wt, wl, rec, 256u, &of, &r);
                g_modo = SANO;
                g_directa = false;
                err += mala ? 1u : 0u;
                s1 += (a1 != 0u) ? 1u : 0u;
                s2 += (a2 != 0u) ? 1u : 0u;
                if (er != VIDA_OK) {
                    ++rech;
                } else if (memcmp(rec, pcm, sizeof(rec)) != 0) {
                    ++sil;
                } else {
                    ++bien;
                }
            }
            EXP_ROW(pf, "a*x+c,%s,%s,16,%u,%u,%u,%u,%u,%u,%u\n", mp[m],
                    (al == 0) ? "solo_inversa" : "inversa_y_directa", err, s1, s2, ca, rech, sil, bien);
        }
    }
    if (pf != NULL) {
        fclose(pf);
    }

    /* ---- Ley diferencial pre-F, verificada en los 65,536 estados ---- */
    unsigned ley = 0u;
    for (unsigned b = 0u; b < 16u; ++b) {
        bool ok = true;
        uint32_t esp = (b == 0u) ? 0u : (b - 1u);
        for (uint32_t h = 0u; h < 65536u; ++h) {
            uint16_t df = (uint16_t)(vida_f16_fwd((uint16_t)(h ^ (1u << b)), c) ^
                                     vida_f16_fwd((uint16_t)h, c));
            if (e2e_ctz16(df) != esp) {
                ok = false;
            }
        }
        ley += ok ? 1u : 0u;
    }
    EXP_ROW(f, "ley_diferencial_pre_F,ctz_igual_max_0_b_menos_1,16,%u,%.4f,NA,%u,NA,NA,NA,NA,NA,NA,65536,"
               "verificada_en_todos_los_h\n", ley, (double)ley / 16.0, ley);
    espera(ley == 16u, "P4: ley diferencial 16/16");

    if (f != NULL) {
        fclose(f);
        fclose(g);
    }
    e2e_ctx_free(e);
    e2e_ctx_free(d);
    printf("  Test 4 terminado\nSUITE|no_observadas=%u\n", g_fallas);
    return (g_fallas == 0u) ? 0 : 1;
}
