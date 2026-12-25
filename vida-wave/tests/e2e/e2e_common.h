#ifndef VIDA_E2E_COMMON_H
#define VIDA_E2E_COMMON_H

#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <inttypes.h>
#include <limits.h>
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef _WIN32
#include <malloc.h> /* _aligned_malloc: el CRT de Windows no trae aligned_alloc */
#endif

#include "vida_wave.h"

#ifndef VIDA_E2E_BUILD_TAG
#ifdef VIDA_E2E_OPT_BENCH
#define VIDA_E2E_BUILD_TAG "o2"
#else
#define VIDA_E2E_BUILD_TAG "asan"
#endif
#endif

/* =========================================================================
 * Frozen Public ABI Compile-Time Verification (PROJECT.md Interface #1)
 * ========================================================================= */
_Static_assert(VIDA_WAVE_VERSION_MAJOR == 1u, "VIDA_WAVE_VERSION_MAJOR must be 1");
_Static_assert(VIDA_WAVE_VERSION_MINOR == 0u, "VIDA_WAVE_VERSION_MINOR must be 0");
_Static_assert(VIDA_WAVE_VERSION_PATCH == 0u, "VIDA_WAVE_VERSION_PATCH must be 0");
_Static_assert(VIDA_WAVE_MAX_CHANNELS == 16u, "VIDA_WAVE_MAX_CHANNELS must be 16");
_Static_assert(VIDA_WAVE_MAX_LPC_ORDER == 4u, "VIDA_WAVE_MAX_LPC_ORDER must be 4");
_Static_assert(VIDA_WAVE_SUBBLOCK_SIZE == 64u, "VIDA_WAVE_SUBBLOCK_SIZE must be 64");
_Static_assert(VIDA_WAVE_FRAME_SAMPLES == 256u, "VIDA_WAVE_FRAME_SAMPLES must be 256");
_Static_assert(VIDA_WAVE_CANARY_LANES == 16u, "VIDA_WAVE_CANARY_LANES must be 16");
_Static_assert(VIDA_WAVE_BASE_C == 36u, "VIDA_WAVE_BASE_C must be 36");
_Static_assert(_Alignof(struct vida_wave_ctx) == 64u, "struct vida_wave_ctx must be 64-byte aligned");
_Static_assert((sizeof(struct vida_wave_ctx) % 64u) == 0u &&
               sizeof(struct vida_wave_ctx) <= 65536u &&
               (((-1) >> 1) == -1) && (((-3) >> 1) == -2),
               "struct vida_wave_ctx size/alignment or arithmetic right-shift invariant violated");

/* =========================================================================
 * Structured Output Protocol & Assertion Harness
 * ========================================================================= */
typedef int (*e2e_fn_t)(void);

typedef struct e2e_case {
    const char *id;
    const char *feature;
    const char *name;
    e2e_fn_t    fn;
} e2e_case_t;

static char e2e_g_detail[256];

static inline void e2e_detail_clear(void) {
    e2e_g_detail[0] = '\0';
}

static inline void e2e_detail_sanitize(char *s) {
    for (size_t i = 0u; s[i] != '\0'; ++i) {
        if (s[i] == '|' || s[i] == '\n' || s[i] == '\r') {
            s[i] = ' ';
        }
    }
}

static inline void e2e_detail_set(const char *msg) {
    if (msg == NULL) {
        e2e_g_detail[0] = '\0';
        return;
    }
    size_t n = strlen(msg);
    if (n >= sizeof(e2e_g_detail)) {
        n = sizeof(e2e_g_detail) - 1u;
    }
    memcpy(e2e_g_detail, msg, n);
    e2e_g_detail[n] = '\0';
    e2e_detail_sanitize(e2e_g_detail);
}

#define E2E_SET_DETAIL(...)                                                 \
    do {                                                                    \
        (void)snprintf(e2e_g_detail, sizeof(e2e_g_detail), __VA_ARGS__);    \
        e2e_detail_sanitize(e2e_g_detail);                                  \
    } while (0)

#define E2E_FAIL_MSG(...)                                                   \
    do {                                                                    \
        (void)snprintf(e2e_g_detail, sizeof(e2e_g_detail), __VA_ARGS__);    \
        e2e_detail_sanitize(e2e_g_detail);                                  \
        (void)fprintf(stderr, "[FAIL_DETAIL] %s:%d: %s\n",                  \
                      __FILE__, __LINE__, e2e_g_detail);                    \
        return 1;                                                           \
    } while (0)

#define E2E_CHECK(cond)                                                     \
    do {                                                                    \
        if (!(cond)) {                                                      \
            E2E_FAIL_MSG("check failed at line %d: %s", __LINE__, #cond);   \
        }                                                                   \
    } while (0)

#define E2E_CHECK_EQ_I64(actual, expected)                                  \
    do {                                                                    \
        int64_t e2e_a_ = (int64_t)(actual);                                 \
        int64_t e2e_e_ = (int64_t)(expected);                               \
        if (e2e_a_ != e2e_e_) {                                             \
            E2E_FAIL_MSG("line %d: %s == %" PRId64 ", expected %" PRId64,   \
                         __LINE__, #actual, e2e_a_, e2e_e_);                \
        }                                                                   \
    } while (0)

#define E2E_CHECK_EQ_U64(actual, expected)                                  \
    do {                                                                    \
        uint64_t e2e_a_ = (uint64_t)(actual);                               \
        uint64_t e2e_e_ = (uint64_t)(expected);                             \
        if (e2e_a_ != e2e_e_) {                                             \
            E2E_FAIL_MSG("line %d: %s == 0x%" PRIx64 " (%" PRIu64           \
                         "), expected 0x%" PRIx64 " (%" PRIu64 ")",         \
                         __LINE__, #actual, e2e_a_, e2e_a_,                 \
                         e2e_e_, e2e_e_);                                   \
        }                                                                   \
    } while (0)

#define E2E_CHECK_EQ_ERR(actual, expected)                                  \
    do {                                                                    \
        vida_wave_err_t e2e_a_ = (actual);                                  \
        vida_wave_err_t e2e_e_ = (expected);                                \
        if (e2e_a_ != e2e_e_) {                                             \
            E2E_FAIL_MSG("line %d: %s == %d, expected %d (%s)",             \
                         __LINE__, #actual, (int)e2e_a_, (int)e2e_e_,       \
                         #expected);                                        \
        }                                                                   \
    } while (0)

#define E2E_CHECK_NEAR(actual, expected, tol)                               \
    do {                                                                    \
        double e2e_a_ = (double)(actual);                                   \
        double e2e_e_ = (double)(expected);                                 \
        double e2e_t_ = (double)(tol);                                      \
        if (!(fabs(e2e_a_ - e2e_e_) <= e2e_t_)) {                           \
            E2E_FAIL_MSG("line %d: %s == %.6f, expected %.6f +- %.6f",      \
                         __LINE__, #actual, e2e_a_, e2e_e_, e2e_t_);        \
        }                                                                   \
    } while (0)

static inline int e2e_run_suite(int tier, const e2e_case_t *cases, size_t count) {
    size_t passed = 0u;
    size_t failed = 0u;
    for (size_t i = 0u; i < count; ++i) {
        e2e_detail_clear();
        int rc = cases[i].fn();
        const char *detail = (e2e_g_detail[0] != '\0') ? e2e_g_detail : cases[i].name;
        if (rc == 0) {
            ++passed;
            (void)printf("E2E_CASE|tier=%d|lang=C|build=%s|id=%s|feature=%s|status=PASS|detail=%s\n",
                         tier, VIDA_E2E_BUILD_TAG, cases[i].id, cases[i].feature, detail);
        } else {
            ++failed;
            (void)printf("E2E_CASE|tier=%d|lang=C|build=%s|id=%s|feature=%s|status=FAIL|detail=%s\n",
                         tier, VIDA_E2E_BUILD_TAG, cases[i].id, cases[i].feature, detail);
        }
        (void)fflush(stdout);
    }
    (void)printf("E2E_SUMMARY|tier=%d|lang=C|build=%s|passed=%zu|failed=%zu|total=%zu\n",
                 tier, VIDA_E2E_BUILD_TAG, passed, failed, count);
    (void)fflush(stdout);
    return (failed == 0u && count > 0u) ? 0 : 1;
}

/* =========================================================================
 * UBSan-Safe Aligned Context Allocator & Tight ASan Heap Helpers
 * ========================================================================= */
static inline struct vida_wave_ctx *e2e_ctx_alloc(void) {
#ifdef _WIN32
    void *p = _aligned_malloc(sizeof(struct vida_wave_ctx), 64u);
#else
    void *p = aligned_alloc(64u, sizeof(struct vida_wave_ctx));
#endif
    if (p == NULL) {
        return NULL;
    }
    memset(p, 0, sizeof(struct vida_wave_ctx));
    return (struct vida_wave_ctx *)p;
}

static inline void e2e_ctx_free(struct vida_wave_ctx *ctx) {
#ifdef _WIN32
    _aligned_free(ctx);
#else
    free(ctx);
#endif
}

static inline uint16_t *e2e_u16_alloc_tight(size_t n) {
    size_t bytes = (n == 0u) ? sizeof(uint16_t) : (n * sizeof(uint16_t));
    uint16_t *p = (uint16_t *)malloc(bytes);
    if (p != NULL) {
        for (size_t i = 0u; i < ((n == 0u) ? 1u : n); ++i) {
            p[i] = 0xA5A5u;
        }
    }
    return p;
}

static inline int16_t *e2e_i16_alloc_tight(size_t n) {
    size_t bytes = (n == 0u) ? sizeof(int16_t) : (n * sizeof(int16_t));
    int16_t *p = (int16_t *)malloc(bytes);
    if (p != NULL) {
        memset(p, 0x5A, bytes);
    }
    return p;
}

static inline int32_t *e2e_i32_alloc_tight(size_t n) {
    size_t bytes = (n == 0u) ? sizeof(int32_t) : (n * sizeof(int32_t));
    int32_t *p = (int32_t *)malloc(bytes);
    if (p != NULL) {
        memset(p, 0x5A, bytes);
    }
    return p;
}

static inline int64_t *e2e_i64_alloc_tight(size_t n) {
    size_t bytes = (n == 0u) ? sizeof(int64_t) : (n * sizeof(int64_t));
    int64_t *p = (int64_t *)malloc(bytes);
    if (p != NULL) {
        memset(p, 0x5A, bytes);
    }
    return p;
}

/* =========================================================================
 * Deterministic Zero-External-File Waveform Generators (8 Signal Classes)
 * ========================================================================= */
enum e2e_sig_kind {
    E2E_SIG_SILENCE = 0,
    E2E_SIG_IMPULSE = 1,
    E2E_SIG_SINE_1K = 2,
    E2E_SIG_CHIRP = 3,
    E2E_SIG_WHITE_NOISE = 4,
    E2E_SIG_PHASE_OPP = 5,
    E2E_SIG_SEISMIC_PS = 6,
    E2E_SIG_DETECTOR_TRANSIENT = 7
};

static inline uint64_t e2e_splitmix64(uint64_t *st) {
    uint64_t z = (*st += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

static inline void e2e_bit_bounds(uint8_t bits, int32_t *lo, int32_t *hi) {
    if (bits == 16u) {
        *lo = -32768;
        *hi = 32767;
    } else if (bits == 24u) {
        *lo = -8388608;
        *hi = 8388607;
    } else {
        *lo = INT32_MIN;
        *hi = INT32_MAX;
    }
}

static inline int32_t e2e_clamp_i32(double v, int32_t lo, int32_t hi) {
    double dlo = (double)lo;
    double dhi = (double)hi;
    if (v <= dlo) {
        return lo;
    }
    if (v >= dhi) {
        return hi;
    }
    return (int32_t)llround(v);
}

static inline void e2e_gen_signal_i32(enum e2e_sig_kind kind,
                                      int32_t *dst,
                                      uint8_t ch,
                                      size_t frames,
                                      uint8_t bits,
                                      size_t sample_offset,
                                      uint64_t *rng) {
    const double pi2 = 6.28318530717958647692;
    int32_t lo = 0;
    int32_t hi = 0;
    e2e_bit_bounds(bits, &lo, &hi);
    double peak = (double)hi;
    double scale16 = (bits == 16u) ? 1.0 : ((bits == 24u) ? 256.0 : 65536.0);
    uint64_t local_rng = (rng != NULL) ? *rng : 0xD1B54A32D192ED03ULL;

    for (size_t i = 0u; i < frames; ++i) {
        size_t t = sample_offset + i;
        double td = (double)t;
        for (uint8_t c = 0u; c < ch; ++c) {
            int32_t val = 0;
            switch (kind) {
            case E2E_SIG_SILENCE:
                val = 0;
                break;
            case E2E_SIG_IMPULSE:
                if (frames == 1u) {
                    val = ((c & 1u) == 0u) ? hi : lo;
                } else if (frames <= 16u) {
                    if (i == 0u) {
                        val = hi;
                    } else if (i == frames - 1u) {
                        val = lo;
                    } else {
                        val = 0;
                    }
                } else {
                    size_t m = t % 128u;
                    if (m == (size_t)(16u + (c % 4u))) {
                        val = hi;
                    } else if (m == (size_t)(80u + (c % 4u))) {
                        val = lo;
                    } else {
                        val = 0;
                    }
                }
                break;
            case E2E_SIG_SINE_1K: {
                double phase = pi2 * 1000.0 * td / 48000.0 + (double)c * 0.12;
                val = e2e_clamp_i32(0.75 * peak * sin(phase), lo, hi);
                break;
            }
            case E2E_SIG_CHIRP: {
                double norm = fmod(td, 4096.0);
                double f0 = 200.0;
                double f1 = 4000.0;
                double rate = (f1 - f0) / 4096.0;
                double phase = pi2 * ((f0 * norm + 0.5 * rate * norm * norm) / 48000.0) +
                               (double)c * 0.08;
                val = e2e_clamp_i32(0.70 * peak * sin(phase), lo, hi);
                break;
            }
            case E2E_SIG_WHITE_NOISE: {
                uint64_t r = e2e_splitmix64(&local_rng);
                if (bits == 16u) {
                    val = (int32_t)(int16_t)(uint16_t)(r & 0xFFFFu);
                } else if (bits == 24u) {
                    int32_t u = (int32_t)(r & 0x00FFFFFFu);
                    if (u >= 0x00800000) {
                        u -= 0x01000000;
                    }
                    val = u;
                } else {
                    val = (int32_t)(uint32_t)(r & 0xFFFFFFFFu);
                }
                break;
            }
            case E2E_SIG_PHASE_OPP: {
                bool flip = ((t & 1u) != 0u);
                bool odd_ch = ((c & 1u) != 0u);
                val = (flip ^ odd_ch) ? lo : hi;
                break;
            }
            case E2E_SIG_SEISMIC_PS: {
                /* Zero-crossing low-amplitude microseismic background (+-24 LSB at 16b)
                 * plus damped P-wave and S-wave arrivals. */
                uint64_t r = e2e_splitmix64(&local_rng);
                int32_t bg16 = (int32_t)((int64_t)(r % 49u) - 24LL);
                double s = (double)bg16 * scale16;
                size_t m = t % 4096u;
                double pol = (c == 0u) ? 1.0 : ((c % 3u == 1u) ? 0.85 : -0.70);
                if (m >= 500u && m < 1200u) {
                    double dt = (double)(m - 500u);
                    s += pol * 0.25 * peak * exp(-dt / 180.0) * sin(pi2 * dt / 26.0);
                }
                if (m >= 1500u && m < 3100u) {
                    double dt = (double)(m - 1500u);
                    s += pol * 0.72 * peak * exp(-dt / 340.0) * sin(pi2 * dt / 58.0);
                }
                val = e2e_clamp_i32(s, lo, hi);
                break;
            }
            case E2E_SIG_DETECTOR_TRANSIENT: {
                /* Zero-crossing background (+-32 LSB at 16b) plus sharp exponential transient. */
                uint64_t r = e2e_splitmix64(&local_rng);
                int32_t bg16 = (int32_t)((int64_t)(r % 65u) - 32LL);
                double s = (double)bg16 * scale16;
                size_t trig = (t + (size_t)c * 23u) % 1024u;
                if (trig >= 120u && trig < 520u) {
                    double dt = (double)(trig - 120u);
                    double sign = ((c & 1u) == 0u) ? 1.0 : -1.0;
                    s += sign * 0.80 * peak * exp(-dt / 42.0);
                }
                val = e2e_clamp_i32(s, lo, hi);
                break;
            }
            }
            dst[i * (size_t)ch + (size_t)c] = val;
        }
    }

    if (rng != NULL) {
        *rng = local_rng;
    }
}

static inline void e2e_i32_to_i16(const int32_t *src, int16_t *dst, size_t n) {
    for (size_t i = 0u; i < n; ++i) {
        int32_t v = src[i];
        if (v < -32768) {
            v = -32768;
        } else if (v > 32767) {
            v = 32767;
        }
        dst[i] = (int16_t)v;
    }
}

/* =========================================================================
 * Opaque-Box AoS/SoA-Agnostic Canary Layout Mapper & Fault Injectors
 * ========================================================================= */
typedef struct e2e_canary_map {
    uint8_t idx[VIDA_WAVE_CANARY_LANES][4]; /* [lane][0..3] = yA0, yA1, yB0, yB1 */
} e2e_canary_map_t;

static inline void e2e_canary_make_distinct_seeds(uint16_t c, uint16_t seeds[16]) {
    uint16_t used[64];
    size_t used_cnt = 0u;
    uint16_t cand = 0x1234u;
    for (size_t l = 0u; l < 16u; ++l) {
        for (;;) {
            uint16_t yA0 = vida_f16_fwd(cand, c);
            uint16_t yA1 = (uint16_t)(yA0 ^ 0x8000u);
            uint16_t yB0 = (uint16_t)(~yA0);
            uint16_t yB1 = (uint16_t)(~yA1);
            bool conflict = false;
            for (size_t k = 0u; k < used_cnt; ++k) {
                if (used[k] == yA0 || used[k] == yA1 || used[k] == yB0 || used[k] == yB1) {
                    conflict = true;
                    break;
                }
            }
            if (!conflict) {
                seeds[l] = cand;
                used[used_cnt++] = yA0;
                used[used_cnt++] = yA1;
                used[used_cnt++] = yB0;
                used[used_cnt++] = yB1;
                cand = (uint16_t)(cand + 0x09E3u);
                break;
            }
            cand = (uint16_t)(cand + 0x09E3u);
        }
    }
}

static inline int e2e_canary_build_map(const uint16_t seeds[16],
                                       uint16_t c,
                                       uint16_t canary[64],
                                       e2e_canary_map_t *map) {
    vida_bist_canary_emit(seeds, c, canary);
    bool seen[64];
    memset(seen, 0, sizeof(seen));

    for (size_t l = 0u; l < 16u; ++l) {
        uint16_t yA0 = vida_f16_fwd(seeds[l], c);
        uint16_t yA1 = (uint16_t)(yA0 ^ 0x8000u);
        uint16_t yB0 = (uint16_t)(~yA0);
        uint16_t yB1 = (uint16_t)(~yA1);
        uint16_t want[4] = { yA0, yA1, yB0, yB1 };
        for (size_t w = 0u; w < 4u; ++w) {
            bool found = false;
            for (size_t idx = 0u; idx < 64u; ++idx) {
                if (!seen[idx] && canary[idx] == want[w]) {
                    seen[idx] = true;
                    map->idx[l][w] = (uint8_t)idx;
                    found = true;
                    break;
                }
            }
            if (!found) {
                return 1;
            }
        }
    }
    return 0;
}

static inline void e2e_canary_inject_bitflip(uint16_t canary[64],
                                             const e2e_canary_map_t *map,
                                             uint8_t lane,
                                             uint8_t bit) {
    canary[map->idx[lane][0]] = (uint16_t)(canary[map->idx[lane][0]] ^ (uint16_t)(1u << bit));
}

static inline void e2e_canary_inject_sa0(uint16_t canary[64],
                                         const e2e_canary_map_t *map,
                                         uint8_t lane,
                                         uint8_t bit) {
    uint16_t mask = (uint16_t)(~(uint16_t)(1u << bit));
    for (size_t w = 0u; w < 4u; ++w) {
        canary[map->idx[lane][w]] = (uint16_t)(canary[map->idx[lane][w]] & mask);
    }
}

static inline void e2e_canary_inject_sa1(uint16_t canary[64],
                                         const e2e_canary_map_t *map,
                                         uint8_t lane,
                                         uint8_t bit) {
    uint16_t mask = (uint16_t)(1u << bit);
    for (size_t w = 0u; w < 4u; ++w) {
        canary[map->idx[lane][w]] = (uint16_t)(canary[map->idx[lane][w]] | mask);
    }
}

/* =========================================================================
 * Reference Mathematical Helpers (Negative Controls A, C1, C2 & Timing)
 * ========================================================================= */
static inline uint32_t e2e_f_general(uint32_t h, uint32_t a, uint32_t c, unsigned k) {
    uint64_t mod_mask = (k >= 32u) ? 0xFFFFFFFFULL : ((1ULL << k) - 1ULL);
    uint64_t lin = (((uint64_t)a * (uint64_t)h) + (uint64_t)c) & mod_mask;
    return (uint32_t)(lin ^ ((uint64_t)h >> 1));
}

static inline uint32_t e2e_zipper_general(uint32_t y, uint32_t a, uint32_t c, unsigned k) {
    uint32_t x = 0u;
    for (unsigned j = 0u; j + 1u < k; ++j) {
        uint32_t fx = e2e_f_general(x, a, c, k);
        uint32_t bit = ((fx ^ y) >> j) & 1u;
        x |= (bit << (j + 1u));
    }
    uint32_t fx = e2e_f_general(x, a, c, k);
    uint32_t top = ((fx ^ y) >> (k - 1u)) & 1u;
    uint32_t mod_mask = (k >= 32u) ? 0xFFFFFFFFu : ((1u << k) - 1u);
    uint32_t inv_mask = (0u - top) & mod_mask;
    return x ^ inv_mask;
}

static inline int64_t e2e_q15_round_nearest(int64_t acc) {
    return (acc + 16384LL) >> 15;
}

static inline uint32_t e2e_ctz16(uint16_t x) {
    if (x == 0u) {
        return 16u;
    }
    uint32_t n = 0u;
    while ((x & 1u) == 0u) {
        x = (uint16_t)(x >> 1);
        ++n;
    }
    return n;
}

static inline uint64_t e2e_now_ns(void) {
    struct timespec ts;
    (void)clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static inline int e2e_cmp_double(const void *a, const void *b) {
    double da = *(const double *)a;
    double db = *(const double *)b;
    return (da > db) - (da < db);
}

static inline double e2e_median_double(double *vals, size_t n) {
    if (n == 0u) {
        return 0.0;
    }
    qsort(vals, n, sizeof(double), e2e_cmp_double);
    if ((n & 1u) != 0u) {
        return vals[n / 2u];
    }
    return 0.5 * (vals[(n / 2u) - 1u] + vals[n / 2u]);
}

/* =========================================================================
 * Opaque-Box LPC State Convergence Helper (Independent of hist[] Ordering)
 * ========================================================================= */
static inline int e2e_lpc_check_zero_convergence(uint8_t preset_id,
                                                 const int64_t *init_vals,
                                                 uint8_t order,
                                                 size_t max_steps,
                                                 size_t *steps_out) {
    int64_t hist[VIDA_WAVE_MAX_LPC_ORDER] = { 0, 0, 0, 0 };
    int64_t tmp_res[VIDA_WAVE_MAX_LPC_ORDER] = { 0, 0, 0, 0 };
    static const int64_t zeros[64] = { 0 };
    int64_t out[64];

    if (order == 0u || order > VIDA_WAVE_MAX_LPC_ORDER) {
        return 1;
    }
    /* Prime hist[] strictly via public API so internal hist[] ordering is irrelevant. */
    if (vida_lpc_encode_channel(init_vals, tmp_res, (size_t)order, preset_id, hist) != VIDA_OK) {
        return 1;
    }

    size_t done = 0u;
    while (done < max_steps) {
        size_t chunk = (max_steps - done < 64u) ? (max_steps - done) : 64u;
        if (vida_lpc_decode_channel(zeros, out, chunk, preset_id, hist) != VIDA_OK) {
            return 1;
        }
        done += chunk;
        bool tail_zero = true;
        for (size_t k = 0u; k < (size_t)order && k < chunk; ++k) {
            if (out[chunk - 1u - k] != 0) {
                tail_zero = false;
                break;
            }
        }
        if (tail_zero) {
            if (steps_out != NULL) {
                *steps_out = done;
            }
            return 0;
        }
    }
    return 1;
}

#endif /* VIDA_E2E_COMMON_H */
