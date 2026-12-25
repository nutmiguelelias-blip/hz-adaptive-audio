/*
 * VIDA-Wave v1.0.0 — Utilidades compartidas de la batería experimental (Fase 4)
 * Espacio de usuario. No forma parte del núcleo freestanding.
 * SPDX-License-Identifier: Apache-2.0
 */
#ifndef VIDA_EXP_COMMON_H
#define VIDA_EXP_COMMON_H

#include "e2e_common.h"

/* Clase adicional (fuera del prerregistro): audio PCM musical sintético. */
#define EXP_SIG_MUSICA 100

typedef struct exp_sig {
    const char *nombre;
    int         tipo;
} exp_sig_t;

static inline void exp_gen(int tipo, int32_t *dst, uint8_t ch, size_t frames,
                           uint8_t bits, size_t off, uint64_t *rng) {
    if (tipo != EXP_SIG_MUSICA) {
        e2e_gen_signal_i32((enum e2e_sig_kind)tipo, dst, ch, frames, bits, off, rng);
        return;
    }
    /* Acorde de tres notas con cinco armónicos, envolvente percusiva cada
     * 0,5 s y ruido de sala uniforme de +-6 LSB (referido a 16 bits). */
    static const double f0[3] = { 220.0, 277.1826309768721, 329.6275569128699 };
    const double pi2 = 6.28318530717958647692;
    int32_t lo = 0, hi = 0;
    e2e_bit_bounds(bits, &lo, &hi);
    double esc = (bits == 16u) ? 1.0 : ((bits == 24u) ? 256.0 : 65536.0);
    for (size_t i = 0u; i < frames; ++i) {
        double t = (double)(off + i) / 48000.0;
        double env = 0.15 + 0.85 * exp(-6.0 * fmod(t, 0.5));
        for (uint8_t c = 0u; c < ch; ++c) {
            double s = 0.0;
            for (int n = 0; n < 3; ++n) {
                for (int h = 1; h <= 5; ++h) {
                    s += sin(pi2 * f0[n] * (double)h * t + 0.3 * (double)c * (double)n) /
                         (double)(h * h);
                }
            }
            double ruido = (double)((int64_t)(e2e_splitmix64(rng) % 13u) - 6LL);
            dst[i * (size_t)ch + (size_t)c] =
                e2e_clamp_i32((s * env * 5200.0 + ruido) * esc, lo, hi);
        }
    }
}

static inline FILE *exp_csv(const char *dir, const char *nombre, const char *cab) {
    if (dir == NULL) {
        return NULL;
    }
    char ruta[1024];
    snprintf(ruta, sizeof(ruta), "%s/%s", dir, nombre);
    FILE *f = fopen(ruta, "wb"); /* binario: LF también en Windows */
    if (f == NULL) {
        fprintf(stderr, "ERROR: no se pudo abrir %s\n", ruta);
        exit(3);
    }
    fprintf(f, "%s\n", cab);
    return f;
}

#define EXP_ROW(f, ...) do { if ((f) != NULL) { fprintf((f), __VA_ARGS__); } } while (0)

static inline size_t exp_cap(uint8_t ch) {
    return (size_t)VIDA_WAVE_FRAME_HEADER_WORDS + (size_t)ch * 1800u;
}

#endif /* VIDA_EXP_COMMON_H */
