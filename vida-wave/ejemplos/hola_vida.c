/*
 * hola_vida.c — VIDA-Wave en una pantalla.
 *
 * 1. Comprime un trozo de onda.   2. Lo recupera y compara.
 * 3. Daña el canario: la alarma suena y dice dónde.
 * 4. Daña la carga útil bit por bit: cuenta cuántas veces NO suena nada.
 *
 * Uso: make ejemplo
 * SPDX-License-Identifier: Apache-2.0
 */
#include "vida_wave.h"

#include <stdio.h>
#include <string.h>

enum { INSTANTES = 256, CANALES = 2, MUESTRAS = INSTANTES * CANALES, TOPE = 2048 };

/* El contexto ocupa unos 37 KB: va en memoria estática, no en la pila. */
static struct vida_wave_ctx emisor, receptor;
static int16_t  onda[MUESTRAS], salida[MUESTRAS];
static uint16_t trama[TOPE];
static size_t   palabras;

static vida_wave_err_t lee(vida_wave_bist_report_t *informe) {
    size_t n = 0u;
    if (vida_wave_init(&receptor, CANALES, 16u, VIDA_FLAG_NONE, 1u) != VIDA_OK) {
        return VIDA_ERR_INVAL;
    }
    memset(salida, 0, sizeof salida);
    return vida_wave_decode_frame_i16(&receptor, trama, palabras, salida, INSTANTES, &n, informe);
}

int main(void) {
    /* Una onda suave hecha con enteros; el segundo canal es la mitad del primero. */
    for (int i = 0; i < INSTANTES; ++i) {
        int p = i % 128 - 64;
        int v = 9000 - (9000 * p * p) / 4096;
        onda[2 * i]     = (int16_t)v;
        onda[2 * i + 1] = (int16_t)(v / 2);
    }

    vida_wave_bist_report_t informe;
    if (vida_wave_init(&emisor, CANALES, 16u, VIDA_FLAG_NONE, 1u) != VIDA_OK ||
        vida_wave_encode_frame_i16(&emisor, onda, INSTANTES, trama, TOPE, &palabras) != VIDA_OK) {
        puts("No se pudo comprimir.");
        return 1;
    }
    printf("1. Comprimir:  %d bits -> %zu bits (con cabecera y canario)\n", MUESTRAS * 16, palabras * 16u);

    vida_wave_err_t r = lee(&informe);
    int igual = r == VIDA_OK && memcmp(onda, salida, sizeof onda) == 0;
    printf("2. Recuperar:  %s, alarma %s\n", igual ? "idéntico" : "DISTINTO", informe.ok ? "en silencio" : "SONANDO");

    trama[VIDA_WAVE_CANARY_OFFSET + 4u * 5u] ^= (uint16_t)(1u << 9);
    r = lee(&informe);
    int avisa = r == VIDA_ERR_BIST_DMA && informe.fault_lane == 5u && informe.fault_bit == 9u;
    printf("3. Canario roto en el carril 5, bit 9: la alarma dice carril %u, bit %u\n",
           (unsigned)informe.fault_lane, (unsigned)informe.fault_bit);
    trama[VIDA_WAVE_CANARY_OFFSET + 4u * 5u] ^= (uint16_t)(1u << 9);

    unsigned total = 0u, callados = 0u;
    for (size_t w = VIDA_WAVE_FRAME_HEADER_WORDS; w < palabras; ++w) {
        for (unsigned b = 0u; b < 16u; ++b, ++total) {
            trama[w] ^= (uint16_t)(1u << b);
            if (lee(&informe) == VIDA_OK && memcmp(onda, salida, sizeof onda) != 0) {
                ++callados;
            }
            trama[w] ^= (uint16_t)(1u << b);
        }
    }
    printf("4. Carga útil: de %u bits dañados uno por uno, %u pasaron sin aviso\n", total, callados);
    puts("   Por eso necesitas tu propia suma de verificación si el canal tiene ruido.");
    return igual && avisa ? 0 : 1;
}
