# Prerregistro Científico Sellado — `VIDA-Wave v1.0.0` (`P1`–`P6`)

- **Proyecto:** `VIDA-Wave v1.0.0` (Programa V.I.D.A. — Serie de Ciencia Abierta / Zenodo)
- **Autor único humano:** Miguel Elías Flores (Dirección de IA, Instituto ODM)
- **Fecha y hora UTC de sellado:** `2026-12-25T16:29:39Z`
- **Commit base del repositorio padre (`hz-adaptive-audio`):** `4878e2b85a11cc804d604f68f23777cfbc4c6914` (rama `main`, 47 archivos originales rastreados intactos)
- **Plataforma de ejecución registrada (inspección de solo lectura previa al desarrollo):** Linux `x86_64` (`Ubuntu 24.04.5 LTS`), Intel Xeon Haswell-EP `@ 2.30 GHz` (4 vCPUs KVM, caché L1d `64 KiB` [2 instancias de `32 KiB`], L2 `512 KiB` [2 instancias de `256 KiB`], L3 `45 MiB`, ISA `avx2`, `bmi2`, `rdtscp`, `constant_tsc`, `nonstop_tsc`), compilador primario `GCC 13.3.0` (`GNU Binutils 2.42`)
- **Archivo de huella criptográfica:** `vida-wave/evidencia/informes/PREDICCIONES-SELLADAS.sha256`
- **Estado del documento:** **INMUTABLE UNA VEZ SELLADO CON SHA-256**

---

## 0. Atestación de Integridad Científica, Reglas 0.2 y 0.3, y Límites de Alcance

### 0.1 Atestación Pre-Implementación
Por la presente se deja constancia explícita y verificable de que, en el instante UTC de sellado registrado en la cabecera (`2026-12-25T16:29:39Z`):

1. **NO** se ha escrito, compilado ni ejecutado ningún archivo del núcleo C11 *freestanding* de `VIDA-Wave` (`vida-wave/include/vida_wave.h`, `vida-wave/src/vida_wave.c`, `vida-wave/src/vida_wave_avx2.c`).
2. **NO** se ha escrito ni compilado ningún módulo de verificación formal en Lean 4 (`vida-wave/lean/*.lean`).
3. **NO** se ha escrito, compilado ni ejecutado ningún arnés de pruebas (`vida-wave/tests/*`) ni de benchmark (`vida-wave/bench/*`), ni se ha generado archivo CSV alguno en `vida-wave/evidencia/datos/`.

Todos los criterios cuantitativos cerrados de `P1` a `P6` que figuran en este documento se derivan exclusivamente de identidades algebraicas exactas, teoría de filtros digitales en punto fijo, especificación de interfaz y análisis microarquitectónico previo, **antes** de construir o medir la implementación real.

### 0.2 Compromiso Inquebrantable con la Regla 0.2 (Cero Datos Inventados, Cero Edición *Post Hoc*)
- Cada predicción `P1` a `P6` será evaluada de forma automatizada contra los archivos CSV crudos generados en `vida-wave/evidencia/datos/` al ejecutar código real en esta máquina, emitiendo un veredicto binario literal: **`CUMPLE`** o **`FALLA`** en `evidencia/datos/evaluacion_prerregistro.csv` y `evidencia/informes/EVALUACION-PRERREGISTRO.md`.
- Queda estrictamente prohibido modificar este archivo (`PREDICCIONES-SELLADAS.md`), regenerar su sello (`PREDICCIONES-SELLADAS.sha256`), suavizar criterios o ajustar umbrales/intervalos *post hoc*.
- Antes de ejecutar la suite experimental (Fase 4), `scripts/build_and_verify.py` ejecutará `sha256sum -c evidencia/informes/PREDICCIONES-SELLADAS.sha256`; cualquier discrepancia de huella abortará la auditoría. Si alguna predicción resulta `FALLA`, se reportará literalmente como `FALLA` en las tablas y en el manuscrito científico, analizándose en la sección obligatoria *«Errores encontrados y corregidos durante el desarrollo»*.

### 0.3 Compromiso con la Regla 0.3 (Autoría, Transparencia de IA y Qué NO Afirmamos)
- **Autoría y revisión por pares:** El único autor humano del depósito es **Miguel Elías Flores** (Dirección de IA, Instituto ODM). No se incluyen coautores humanos ni se atribuye validación técnica a terceros sin consentimiento escrito confirmado. **La revisión por pares humanos independientes está pendiente.**
- **Transparencia sobre asistencia de IA:** Se declara de manera explícita que se emplearon modelos de inteligencia artificial como herramientas de asistencia en ingeniería de software, verificación formal y redacción técnica bajo dirección y responsabilidad del autor.
- **Declaración explícita de NO-afirmaciones:**
  1. La capa $F_{2c+1,c}$ **NO es cifrado criptográfico** ni ofrece confidencialidad, resistencia a criptoanálisis o autenticación criptográfica frente a un adversario activo.
  2. Una biyección 2-ádica por sí sola **NO comprime datos** (preserva cardinalidad $2^k \to 2^k$; colocada antes del codificador entrópico destruye la compresión, como cuantifica `P3`).
  3. El doble BIST algebraico en línea **NO sustituye códigos correctores de errores (ECC)** en canales inalámbricos o ruidosos con alta tasa de error de bit.
  4. La reversibilidad lógica con 0 ancillas **NO produce ahorro energético físico de Landauer** sobre silicio CMOS irreversible contemporáneo.
  5. Las mediciones de `VIDA-Wave v1.0.0` corresponden a una plataforma Linux `x86_64` (KVM) y **NO constituyen aún validación experimental en silicio MCU/RTOS físico**.

---

## Resumen Ejecutivo de Predicciones Selladas (`P1`–`P6`)

| ID | Título | Criterio Cuantitativo Principal (`CUMPLE`) | Control Negativo Obligatorio | Artefacto(s) CSV Objetivo |
| :--- | :--- | :--- | :--- | :--- |
| **`P1`** | Exactitud Bit a Bit Multidominio y Cero UB/ASan | `max_abs_error == 0` (`bit_exact == 1`) en `1..16` canales, `16`/`24`/`32` bits y 8 clases de señal (incl. oposición 17/25/33 bits) + `0` alertas UBSan/ASan | Capacidad insuficiente (`VIDA_ERR_NOSPC`, `0` OOB) y parámetros inválidos (`VIDA_ERR_INVAL`) | `evidencia/datos/test1_exactitud.csv` |
| **`P2`** | Exhaustividad en $k=16$ de $F_{2c+1,c}$ y Control Negativo Algebraico A | `0` colisiones (`65,536/65,536`), `65,536/65,536` simetría espejo (`0x8000`), `0` discrepancias Escalar/SWAR/AVX2 y `0` síndrome ALU en $F_{3,1}$ y $F_{73,36}$ | $F_{5,0}$ ($k=3$: `4` col., `F(0)==F(7)==0`; $k=16$: `16,724` col.), $F_{2,0}$ ($k=1$: `1`; $k=15$: `16,384`; $k=16$: `65,536` fallos espejo y `32,768` cremallera), $F_{4,0}$ ($k=16$: `32,768` col.) | `evidencia/datos/test2_exhaustividad_biyeccion.csv` (+ respaldo formal `evidencia/datos/lean_verificacion.csv`) |
| **`P3`** | Control Negativo B — La Trampa de Avalancha 2-Ádica | En cada una de las 4 ondas estructuradas 16-bit (`sine_1k`, `chirp_audio`, `seismic_PS`, `detector_transient`): $\Delta\text{bps} = \text{bps}_{\text{pre}} - \text{bps}_{\text{post}} \ge +2.0\text{ bps}$, $\text{bps}_{\text{pre}} \ge 15.5\text{ bps}$, `palabras_post == palabras_sin_F`, `max_abs_error == 0` | Orden erróneo pre-entropía (`F_{73,36}` directo sobre onda $\to$ Rice) + referencia informativa de ruido blanco | `evidencia/datos/test3_avalancha_negativo.csv` |
| **`P4`** | Doble BIST en Línea sin Señal de Referencia | Canario DMA ciego (`256/256` detección, `256/256` carril exacto, `256/256` bit exacto en `bit_flip`, `stuck_at_0`, `stuck_at_1`); síndrome ALU 15-bit `100%` en bits no anclados `1..15` de `x` (`>= 15/16 = 93.75%`), `15/15` en bits `0..14` de `fx` + `16/16` (`100%`) combinado con canario en bit 15; `0` falsos positivos | Inyección de fallas simples por modo en los 16 carriles × 16 bits + verificación de ley $\operatorname{ctz}(F(h \oplus 2^b) \oplus F(h)) = \max(0, b-1)$ | `evidencia/datos/test4_bist_fallas.csv` |
| **`P5`** | Ventaja de Throughput por Lotes/SIMD y Huella Acotada de Kernel | En `vida_f16_inv` (`N=4,096` en L1): `SWAR/Escalar >= 1.5x`, `AVX2/Escalar >= 4.0x`, `AVX2/SWAR >= 1.5x`; estéreo 48 kHz *kernel-safe* `RTF_enc >= 10x` y `RTF_dec >= 10x`; `0` FPU/SIMD (`vida_wave.o`), `0` `nm -u`, `alignof == 64`, `sizeof % 64 == 0`, `.su <= 512 B` `static` | Invocación AVX2 sin `VIDA_FLAG_SIMD_SAVED` retorna `VIDA_ERR_SIMD_UNSAFE` | `evidencia/datos/test5_benchmark_rendimiento.csv`, `evidencia/datos/auditoria_kernel.csv` |
| **`P6`** | Ausencia de Ciclos Límite Q15 en Entrada Cero y Sintetizador 2-Ádico Libre de Colapso | **P6a:** `0` ciclos límite bajo `vida_q15_trunc_zero` en `P4_leaky1`, `P5_l1_ar4`, `P6_res95`, `P7_res998`; **P6b:** ciclo exacto `65,536/65,536` en Klimov-Shamir $k=16$ y TPDF 1-LSB (`N >= 65,536`): `0` colapsos, `|mean| < 0.05 LSB`, `|r1| < 0.02`, `var_ratio in [0.95, 1.05]` | **C1:** redondeo `(acc+16384)>>15` produce `> 0` ciclos en los 4 presets Q15; **C2:** `g(h)=((a*h+c)^h) mod 2^16` ($a$ impar) colapsa a `1` estado en `<= 16` pasos (`8` y `12`) | `evidencia/datos/test6_estabilidad_q15_dither.csv` |

---

## Especificación Formal y Falsable de Predicciones (`P1`–`P6`)

---

### Predicción `P1` — Exactitud Bit a Bit Multidominio y Cero UB/ASan

#### 1. Enunciado Formal
La canalización completa *lossless* de `VIDA-Wave v1.0.0` (`Lifting entero multicanal -> Predictor Q15 -> ZigZag 64-bit + Rice adaptativo -> Biyección post-entropía F_{2c+1,c} -> Inversa + BIST -> Reconstrucción`) reconstruye **de manera exacta bit a bit** todas las muestras de entrada en audio PCM y telemetría científica ADC para todo número de canales $C \in \{1, \dots, 16\}$ (pares e impares) y profundidades firmadas de `16`, `24` y `32` bits, con **cero** alertas de *Undefined Behavior* (`UBSan`) y *AddressSanitizer* (`ASan`).

#### 2. Corpus Determinista de Verificación (sin archivos de audio externos)
1. **Cobertura completa de canales:** Todos los conteos $C \in \{1, 2, 3, \dots, 16\}$ (cubriendo emparejamiento par e impar con canal residual sin alterar).
2. **Profundidades de muestra:** `16` bits (`[-32768, 32767]`, vía APIs `i16` e `i32`), `24` bits (`[-8388608, 8388607]` en `int32_t`), y `32` bits (`[-2147483648, 2147483647]` en `int32_t`).
3. **Ocho clases obligatorias de señal física y sintética:**
   - `silence`: silencio constante (`0`).
   - `impulse_delta`: impulso delta aislado de amplitud máxima positiva y negativa.
   - `sine_pure`: sinusoide pura (1 kHz @ 48 kHz).
   - `chirp`: barrido suave de frecuencia.
   - `white_noise`: ruido blanco determinista a escala completa.
   - `phase_opposition_extreme`: oposición de fase extrema entre canales emparejados cubriendo la expansión de $+1$ bit del canal `Side`:
     - `16` bits: `(L = +32767, R = -32768)` (`Side = +65535`, 17 bits con signo) y su opuesto `(-32768, +32767)`.
     - `24` bits: `(+8388607, -8388608)` (`Side = +16777215`, 25 bits con signo) y su opuesto.
     - `32` bits: `(INT32_MAX, INT32_MIN)` (`Side = +4294967295`, 33 bits con signo) y su opuesto.
   - `seismic_PS`: traza sísmica sintética con fondo microsísmico + pulsos de onda P y S (16 y 24/32 bits).
   - `detector_transient`: serie temporal de detector ADC con ruido de fondo + transitorio agudo de decaimiento exponencial (16 y 24/32 bits).

#### 3. Criterios Cuantitativos de Veredicto
- **`CUMPLE`** si y solo si se satisfacen simultáneamente:
  1. `max_abs_error == 0` y `bit_exact == 1` (`mismatched_samples == 0`) en el **100%** de los casos registrados en `test1_exactitud.csv` (todas las clases de señal, profundidades `16`/`24`/`32` bits y canales `1..16`, incluidas las oposiciones extremas de 17/25/33 bits).
  2. La ejecución completa del binario de pruebas compilado con `-fsanitize=undefined,address -fno-sanitize-recover=all` (instrumentando tanto el arnés como el núcleo en objetos sanitizados dedicados) finaliza con código de salida `0`, `ubsan_alerts == 0` y `asan_alerts == 0`.
  3. Los controles negativos de frontera pasan al 100% (`VIDA_ERR_NOSPC` y `VIDA_ERR_INVAL`).
- **`FALLA`** si ocurre cualquiera de las condiciones siguientes:
  - `max_abs_error > 0` o `bit_exact != 1` en cualquier muestra o configuración; **O**
  - cualquier alerta, fallo o terminación de UBSan o ASan (`>= 1`); **O**
  - fallo en retornar `VIDA_ERR_NOSPC` o `VIDA_ERR_INVAL` en los controles negativos de frontera.

#### 4. Controles Negativos
- **Control negativo de desbordamiento de búfer:** invocar la codificación con `out_cap_words` estrictamente menor al tamaño requerido debe retornar `VIDA_ERR_NOSPC` con `0` escrituras fuera de límites (verificado bajo ASan).
- **Control negativo de validación de parámetros:** invocar `vida_wave_init` o funciones de trama con `channels == 0`, `channels == 17`, `bits_per_sample == 12`, o punteros `NULL` debe retornar `VIDA_ERR_INVAL`.

#### 5. Artefacto CSV Objetivo
- `vida-wave/evidencia/datos/test1_exactitud.csv`

---

### Predicción `P2` — Exhaustividad en $k=16$ de $F_{2c+1,c}$ y Control Negativo Algebraico A

#### 1. Enunciado Formal
Para el mapa biyectivo post-entropía de 0 ancillas $F_{a,c,k}(h) = ((a h + c) \bmod 2^k) \oplus (h \gg 1)$:
1. Dentro de la familia caracterizada $a = 2c + 1$ ($F_{3,1}$ con $c=1$ y $F_{73,36}$ con $c=36$, $k=16$), el barrido exhaustivo de los $2^{16} = 65,536$ estados exhibe biyectividad total, simetría espejo exacta $F(\bar{h}) \oplus F(h) = \texttt{0x8000}$, inversión exacta por cremallera única sin síndrome ALU, y equivalencia bit a bit entre las tres rutas de cómputo (Escalar, GPR/SWAR *kernel-safe* y AVX2).
2. Fuera de la familia ($a \ne 2c + 1$, **Control Negativo A**), el mismo verificador de inyectividad, simetría espejo y cremallera única detecta positivamente las colisiones y fallos algebraicos exactos predichos por la teoría 2-ádica para $F_{5,0}$, $F_{2,0}$ y $F_{4,0}$.

#### 2. Especificación Exacta de Controles Positivos y Control Negativo A
- **Controles positivos ($k = 16$, $N = 65,536$ estados):**
  - $F_{3,1}$ ($a=3, c=1$) y $F_{73,36}$ ($a=73, c=36$), evaluados mediante las funciones del núcleo `vida_f16_fwd`/`vida_f16_inv` en sus tres variantes (`scalar`, `swar`, `avx2` con `VIDA_FLAG_SIMD_SAVED`).
- **Control Negativo A (evaluado con el mapa general $F_{a,c,k}$ sin UB usando promoción explícita a `uint32_t`):**
  1. **$F_{5,0}$ ($a = 5$ impar $\ne 2(0)+1 = 1$, piso 2-ádico $k = v_2(5 - 1) + 1 = 3$):**
     - En su piso 2-ádico **$k = 3$** ($N = 8$): exactamente `4` imágenes distintas, **`4` colisiones**, incluyendo la colisión espejo constructiva **`F_{5,0,3}(0) == F_{5,0,3}(7) == 0x0000`**.
     - En **$k = 16$** ($N = 65,536$): exactamente `48,812` imágenes distintas, **`16,724` colisiones**, `65,536/65,536` fallos de simetría espejo, incluyendo las parejas verificables **`F_{5,0,16}(0) == F_{5,0,16}(29127) == 0x0000`** y **`F_{5,0,16}(36408) == F_{5,0,16}(65535) == 0x8004`** (confirmando explícitamente que $F_{5,0,16}(0) \ne F_{5,0,16}(65535)$).
  2. **$F_{2,0}$ ($a = 2$ par, operador lineal tridiagonal sobre $\mathbb{F}_2$):**
     - En **$k = 1$** ($N = 2$): **`1` colisión** (`F_{2,0,1}(0) == F_{2,0,1}(1) == 0`).
     - En **$k = 15$** ($N = 32,768$, impar): **`16,384` colisiones** (`16,384` imágenes distintas).
     - En **$k = 16$** ($N = 65,536$, par): aunque $F_{2,0,16}$ resulta $\mathbb{F}_2$-biyectivo (`0` colisiones por $\det_{\mathbb{F}_2}(T_{16}) = 1$), exhibe **`65,536/65,536` fallos de simetría espejo** ($F_{2,0,16}(\bar{h}) \oplus F_{2,0,16}(h) = \texttt{0x8001} \ne \texttt{0x8000}$) y **`32,768/65,536` fallos de inversión por cremallera única**.
  3. **$F_{4,0}$ ($a = 4$ par):**
     - En **$k = 16$** ($N = 65,536$): **`32,768` colisiones** directas (`32,768` imágenes distintas) y `65,536/65,536` fallos de simetría espejo.

#### 3. Criterios Cuantitativos de Veredicto
- **`CUMPLE`** si y solo si:
  1. Para **ambos** controles positivos ($F_{3,1}$ y $F_{73,36}$ en $k=16$): `distinct_images == 65536`, `collisions == 0`, `mirror_ok == 65536`, `inv_exact == 65536`, `alu_syndrome == 0`, y `backend_discrepancies == 0` entre Escalar, GPR/SWAR y AVX2 (tanto en ida como en inversa).
  2. Para **todos** los casos del Control Negativo A, los conteos medidos coinciden exactamente con los valores teóricos especificados:
     - `F_{5,0,3}`: `collisions == 4`, `F(0) == F(7) == 0x0000`;
     - `F_{5,0,16}`: `collisions == 16724`, `F(0) == F(29127) == 0x0000`, `F(36408) == F(65535) == 0x8004`;
     - `F_{2,0,1}`: `collisions == 1`, `F(0) == F(1) == 0`;
     - `F_{2,0,15}`: `collisions == 16384`;
     - `F_{2,0,16}`: `collisions == 0`, `mirror_fail == 65536` (XOR `0x8001`), `zipper_fail == 32768`;
     - `F_{4,0,16}`: `collisions == 32768`, `mirror_fail == 65536`.
- **`FALLA`** si cualquiera de los controles positivos registra `collisions > 0`, `mirror_ok < 65536`, `inv_exact < 65536`, `alu_syndrome != 0`, o `backend_discrepancies > 0`; **O** si cualquiera de los conteos o testigos del Control Negativo A difiere de los valores exactos anteriores.

*(Nota de respaldo formal: la validez universal para todo $k \ge 1$ se verifica de forma complementaria en Lean 4 —`CaracterizacionF.lean`, `LiftingExacto.lean`, `ZigZag.lean`, `0 sorry`, axiomas estándar— registrada separadamente en `evidencia/datos/lean_verificacion.csv`.)*

#### 4. Artefacto CSV Objetivo
- `vida-wave/evidencia/datos/test2_exhaustividad_biyeccion.csv`

---

### Predicción `P3` — Control Negativo B (La Trampa de Avalancha 2-Ádica)

#### 1. Enunciado Formal
Aplicar la biyección 2-ádica $F_{73,36}$ **después** del codificador entrópico Rice (`Lifting -> LPC Q15 -> ZigZag/Rice -> F_{73,36}`) conserva exactamente la longitud comprimida (`0` bits de expansión; tampoco comprime por sí sola). Por el contrario, colocar $F_{73,36}$ **antes** del codificador entrópico (`F_{73,36} directo sobre onda -> ZigZag/Rice`, **Control Negativo B**) destruye la correlación local mediante avalancha 2-ádica y degrada drásticamente la tasa en bits por muestra (`bps`) hasta el nivel del PCM sin comprimir o expansión ($> 15.5\text{ bps}$).

#### 2. Protocolo de Comparación y Señales Estructuradas (16 bits con signo, $N \ge 4,096$ muestras c/u)
Todas las tasas se miden con la **misma definición exacta de carga útil empaquetada en palabras `uint16_t`**: $\text{bps} = (\text{palabras}_{u16} \times 16.0) / N_{\text{muestras}}$ (registrando también en CSV la tasa total de supertrama con canario DMA amortizado):
1. `sine_1k`: sinusoide pura de audio 1 kHz @ 48 kHz (16 bits con signo).
2. `chirp_audio`: barrido de frecuencia suave de audio (200 Hz $\to$ 4,000 Hz @ 48 kHz, 16 bits con signo).
3. `seismic_PS`: traza sísmica sintética con ruido de fondo microsísmico de baja amplitud cruzando cero (amplitud determinista $\approx \pm 24$ LSB) + pulsos P y S (16 bits con signo).
4. `detector_transient`: serie de detector ADC con ruido de fondo determinista de baja amplitud cruzando cero ($\approx \pm 32$ LSB) + transitorio agudo de decaimiento exponencial (16 bits con signo).

Para cada señal se miden:
- $\text{bps}_{\text{post}}$: orden correcto `Lifting -> LPC Q15 -> ZigZag/Rice -> F_{73,36}`.
- $\text{bps}_{\text{sin\_F}}$: control de conservación de longitud `Lifting -> LPC Q15 -> ZigZag/Rice` (sin aplicar $F_{73,36}$).
- $\text{bps}_{\text{pre}}$: **Control Negativo B** en orden erróneo `F_{73,36} directo sobre muestras de 16 bits -> ZigZag/Rice` (registrando adicionalmente la variante diagnóstica `F_{73,36} -> Lifting/LPC -> ZigZag/Rice` como columna informativa).

#### 3. Criterios Cuantitativos de Veredicto
- **`CUMPLE`** si y solo si:
  1. En **cada una** de las 4 señales estructuradas (`sine_1k`, `chirp_audio`, `seismic_PS`, `detector_transient`):
     - Degradación mínima por avalancha: $\Delta\text{bps} = \text{bps}_{\text{pre}} - \text{bps}_{\text{post}} \ge +2.0\text{ bps}$, **Y**
     - Colapso absoluto de compresión en orden erróneo: $\text{bps}_{\text{pre}} \ge 15.5\text{ bps}$.
  2. Conservación exacta de tamaño post-entropía: $\text{palabras}_{\text{post}} == \text{palabras}_{\text{sin\_F}}$ ($\text{bps}_{\text{post}} - \text{bps}_{\text{sin\_F}} = 0.0\text{ bps}$) en las 4 señales (prueba directa de que $F_{73,36}$ ni comprime ni añade ancillas).
  3. Reconstrucción exacta bit a bit (`max_abs_error == 0`) tanto en el orden correcto como en el orden erróneo `pre` (descartando que la diferencia de tasa provenga de un error de codificación).
- **`FALLA`** si cualquiera de las 4 señales estructuradas obtiene $\Delta\text{bps} < +2.0\text{ bps}$ o $\text{bps}_{\text{pre}} < 15.5\text{ bps}$; **O** si $\text{palabras}_{\text{post}} \ne \text{palabras}_{\text{sin\_F}}$; **O** si `max_abs_error > 0`.

#### 4. Controles Negativos y Referencia Informativa
- El orden erróneo `F_{73,36} directo sobre onda -> Rice` constituye el **Control Negativo B** principal.
- Como **referencia informativa no comprimible** (excluida del umbral $\Delta\text{bps} \ge +2.0$ por tener entropía cercana al máximo teórico de 16 bits), se registrará también `white_noise_16b` esperando $\text{bps}_{\text{post}} \ge 16.0$ y $\text{bps}_{\text{pre}} \ge 16.0$.

#### 5. Artefacto CSV Objetivo
- `vida-wave/evidencia/datos/test3_avalancha_negativo.csv`

---

### Predicción `P4` — Doble BIST en Línea sin Señal de Referencia

#### 1. Enunciado Formal
El autodiagnóstico algebraico en línea de doble capa opera **de forma completamente ciega** (sin archivo WAV de referencia, sin señal original ni semilla externa en el decodificador) combinando:
1. **Canario Espejo DMA Dual-Complementario (16 carriles × 4 palabras por supertrama):** Par A $(y_{A0}, y_{A1}) = (F(h_A), F(\bar{h}_A))$ y Par B $(y_{B0}, y_{B1}) = (F(h_B), F(\bar{h}_B))$ con $h_B = F^{-1}(\sim y_{A0})$, verificados mediante `vida_bist_canary_verify_blind` comprobando $y_{A0} \oplus y_{A1} = \texttt{0x8000}$, $y_{B0} \oplus y_{B1} = \texttt{0x8000}$, $y_{A0} \oplus y_{B0} = \texttt{0xFFFF}$, $y_{A1} \oplus y_{B1} = \texttt{0xFFFF}$, más ida y vuelta $\operatorname{inv}(y_{A0}) \oplus \operatorname{inv}(y_{A1}) = \texttt{0xFFFF}$, $\operatorname{inv}(y_{B0}) \oplus \operatorname{inv}(y_{B1}) = \texttt{0xFFFF}$, $F(\operatorname{inv}(y_{A0})) = y_{A0}$ y síndrome ALU nulo.
2. **Síndrome de ALU en Vuelo de 15 bits `(fx ^ y) & 0x7FFF`:** acumulado durante la inversión de cremallera única para detectar fallas de ejecución internas entre el estado de cremallera `x` y la evaluación final `fx = F(x)`.

#### 2. Matriz Exhaustiva de Inyección de Fallas
1. **Control sano (0 fallas inyectadas):** supertrama íntegra evaluada con `vida_bist_canary_verify_blind` y decodificación de lote.
2. **Inyección DMA ciega (16 carriles × 16 bits = `256` fallas por modo; `768` fallas totales):**
   - `dma_bit_flip`: inversión de 1 bit en la palabra `yA0` del carril $l \in \{0,\dots,15\}$, bit $b \in \{0,\dots,15\}$.
   - `dma_stuck_at_0`: línea del bit $b$ fijada a `0` en las 4 palabras del carril $l$.
   - `dma_stuck_at_1`: línea del bit $b$ fijada a `1` en las 4 palabras del carril $l$.
3. **Inyección de fallas en la ALU de la cremallera única (16 bits $b \in \{0,\dots,15\}$, evaluada sobre un lote diverso de $\ge 256$ palabras que ejerce valores `0` y `1` en todos los bits no anclados `1..15`):**
   - `alu_x_bit_flip`: inversión del bit $b$ del estado `x` antes de evaluar `fx = F(x)`.
   - `alu_x_stuck_at_1`: bit $b$ del estado `x` fijado a `1` antes de evaluar `fx = F(x)`.
   - `alu_x_stuck_at_0`: bit $b$ del estado `x` fijado a `0` antes de evaluar `fx = F(x)` (*límite estructural exacto:* como la cremallera ancla $x_0 \equiv 0$, `stuck-at-0` en $b=0$ es matemáticamente identidad; los 15 bits no anclados $b \in \{1,\dots,15\}$ son 100% observables).
   - `alu_fx_bit_flip`: inversión del bit $b$ del registro final `fx` antes del síndrome y la máscara espejo (*límite estructural exacto:* bits `0..14` caen en la máscara `0x7FFF` y son 100% detectados por el síndrome de 15 bits; bit `15` elude `0x7FFF` e invierte el resultado a $\bar{h}$, siendo detectado al 100% por la verificación ciega de ida y vuelta del canario `inv(yA0)^inv(yA1)==0xFFFF` / `F(inv(yA0))==yA0`).
4. **Ley diferencial pre-$F$:** confirmación exacta de $\operatorname{ctz}(F(h \oplus 2^b) \oplus F(h)) = \max(0, b-1)$ para los 16 bits $b \in \{0,\dots,15\}$ (localización en $\{b, b-1\}$ ante fallas previas a $F$).

#### 3. Criterios Cuantitativos de Veredicto
- **`CUMPLE`** si y solo si se cumplen simultáneamente:
  1. **Control sano:** `false_positives == 0` (`report.ok == 1`, `dma_canary_mask == 0`, `alu_syndrome == 0`).
  2. **Canario Espejo DMA ciego (cero referencia externa):** en **cada uno** de los 3 modos (`dma_bit_flip`, `dma_stuck_at_0`, `dma_stuck_at_1`):
     - Detección: **`256/256` (`100.0%`)**,
     - Localización exacta de carril (`0..15`): **`256/256` (`100.0%`)**,
     - Localización exacta de bit (`0..15`): **`256/256` (`100.0%`)**.
  3. **Síndrome de ALU en vuelo de 15 bits + verificación combinada de canario:**
     - `alu_x_bit_flip`: **`16/16` (`100.0%`)** detectado por síndrome de 15 bits;
     - `alu_x_stuck_at_1`: **`16/16` (`100.0%`)** detectado por síndrome de 15 bits;
     - `alu_x_stuck_at_0`: **`15/15` (`100.0%`)** en bits no anclados `1..15` (**`15/16 = 93.75%`** sobre los 16 bits, confirmando el ancla estructural $x_0 = 0$);
     - `alu_fx_bit_flip`: **`15/15` (`100.0%`)** en bits `0..14` vía síndrome de 15 bits (**`15/16 = 93.75%`**), y **`16/16` (`100.0%`)** combinado con la verificación ciega de ida y vuelta del canario (capturando el bit `15` al `100%`).
  4. **Ley diferencial pre-$F$:** `16/16` bits cumplen $\operatorname{ctz}(F(h \oplus 2^b) \oplus F(h)) = \max(0, b-1)$.
- **`FALLA`** si existe cualquier falso positivo en control sano (`> 0`), O cualquier detección/localización `< 256/256` en los 3 modos DMA ciegos, O detección `< 16/16` en `alu_x_bit_flip`/`alu_x_stuck_at_1`, O detección `< 15/15` en bits `1..15` de `alu_x_stuck_at_0`, O detección `< 15/15` en bits `0..14` de `alu_fx_bit_flip` por síndrome, O detección combinada `< 16/16` en `alu_fx_bit_flip` (bit 15 no capturado por canario), O cualquier desviación de la ley pre-$F$.

#### 4. Artefacto CSV Objetivo
- `vida-wave/evidencia/datos/test4_bist_fallas.csv`

---

### Predicción `P5` — Ventaja de Throughput por Lotes/SIMD y Huella Acotada de Kernel

#### 1. Enunciado Formal
1. **Aceleración por paralelismo sin FPU (GPR/SWAR) y SIMD aislado (AVX2):** En el núcleo latencia-crítico de la inversa de cremallera única de 15 pasos serie (`vida_f16_inv`) ejecutado sobre lotes residentes en caché L1/L2 en este procesador Haswell-EP (`2.30 GHz`), el empaquetado GPR/SWAR *kernel-safe* (4×/8× carriles en `uint64_t` libres de acarreo) supera significativamente a la ruta escalar simple, y la ruta opcional aislada AVX2 (`16 × uint16_t` en `__m256i` desenrollada) supera significativamente tanto a escalar como a GPR/SWAR.
2. **Desempeño en tiempo real en ruta *kernel-safe*:** El códec completo extremo a extremo en ruta base *kernel-safe* (cero FPU/SIMD) opera con amplio margen sobre tiempo real para audio estéreo PCM de 16 bits a `48 kHz` (`96,000 muestras/s`, `192 KB/s`).
3. **Huella estrictamente acotada y cumplimiento *freestanding*:** El objeto base del núcleo `vida_wave.o` compila limpio en C11 *freestanding* con cero instrucciones FPU/SIMD/x87, cero símbolos indefinidos de `libc`, alineación DMA de 64 bytes y pila estática $\le 512$ bytes por función.

#### 2. Protocolo Reproducible de Medición (Mitigación de Jitter KVM)
- **Temporización dual:** cada lote se mide simultáneamente mediante `rdtscp` (`ciclos/palabra` y `ciclos/muestra`) y `clock_gettime(CLOCK_MONOTONIC)` (`ns/palabra`, `ns/muestra`, `MB/s`).
- **Estadístico robusto:** `>= 64` pasadas de calentamiento (*warm-up*) descartadas seguidas de `>= 51` repeticiones medidas, usando la **mediana** para las razones de aceleración (`speedup`) y registrando el rango intercuartílico (IQR) como medida de dispersión KVM.
- **Carga primaria (compuerta de aceleración):** `vida_f16_inv` sobre búferes alineados a 64 bytes de `N = 4,096` palabras `uint16_t` (`8 KiB` entrada + `8 KiB` salida = `16 KiB`, residente en L1d de `32 KiB`), comparando `vida_f16_inv_batch_scalar`, `vida_f16_inv_batch_swar` y `vida_f16_inv_batch_avx2` (con `VIDA_FLAG_SIMD_SAVED` y verificación previa de salida idéntica bit a bit).
- **Cargas secundarias registradas en CSV:** `vida_f16_fwd` (`scalar`, `swar`, `avx2`), ciclo `fwd + inv` (`scalar`, `swar`, `avx2`), y códec extremo a extremo (audio estéreo 16 bits @ `48 kHz`, ruta *kernel-safe*, codificación y decodificación completas con doble BIST).

#### 3. Criterios Cuantitativos de Veredicto
- **`CUMPLE`** si y solo si se satisfacen simultáneamente las tres familias de criterios:
  1. **Aceleración en kernel primario `vida_f16_inv` (`N = 4,096`, mediana):**
     - `speedup(GPR/SWAR vs Escalar) >= 1.5x`
     - `speedup(AVX2 vs Escalar) >= 4.0x`
     - `speedup(AVX2 vs GPR/SWAR) >= 1.5x`
  2. **Factor de tiempo real extremo a extremo (audio estéreo 16 bits @ `48 kHz`, ruta *kernel-safe* sin FPU/SIMD):**
     - `RTF_encode >= 10.0x` **Y** `RTF_decode >= 10.0x` (es decir, `<= 1041.7 ns/muestra` por canal-muestra en cada dirección).
  3. **Compuertas binarias y de huella del núcleo (`auditoria_kernel.csv`):**
     - `fpu_simd_x87_insns(vida_wave.o) == 0` (auditado vía `objdump -d`);
     - `undefined_libc_symbols(vida_wave.o) == 0` y `undefined_libc_symbols(vida_wave_avx2.o) == 0` (auditado vía `nm -u`);
     - `_Alignof(struct vida_wave_ctx) == 64` y `sizeof(struct vida_wave_ctx) % 64 == 0`, con `sizeof(struct vida_wave_ctx) <= 65536` bytes (`0` llamadas a `malloc`/`free`);
     - `max_stack_bytes <= 512` bytes con calificador estrictamente `static` (cero VLA/`alloca`) en **todas** las funciones de `vida_wave.o` y `vida_wave_avx2.o` (auditado vía `-fstack-usage -Wstack-usage=512` sobre `.su`);
     - Compilación limpia (`0` advertencias bajo `-std=c11 -ffreestanding -fno-builtin -Wall -Wextra -Werror -Wconversion -Wshadow`);
     - **Control negativo de guarda SIMD:** invocar `vida_f16_fwd_batch_avx2` y `vida_f16_inv_batch_avx2` **sin** `VIDA_FLAG_SIMD_SAVED` retorna `VIDA_ERR_SIMD_UNSAFE`.
- **`FALLA`** si cualquier razón de aceleración cae por debajo de su umbral (`< 1.5x`, `< 4.0x`, o `< 1.5x`), O `RTF_encode < 10.0x`, O `RTF_decode < 10.0x`, O existe $\ge 1$ instrucción FPU/SIMD/x87 en `vida_wave.o`, O $\ge 1$ símbolo indefinido en `nm -u`, O `alignof != 64`, O `sizeof % 64 != 0`, O `sizeof > 65536`, O cualquier función excede `512 B` o usa pila `dynamic` en `.su`, O falla la guarda `VIDA_ERR_SIMD_UNSAFE`.

#### 4. Artefactos CSV Objetivo
- `vida-wave/evidencia/datos/test5_benchmark_rendimiento.csv`
- `vida-wave/evidencia/datos/auditoria_kernel.csv`

---

### Predicción `P6` — Ausencia de Ciclos Límite Q15 en Entrada Cero y Sintetizador 2-Ádico Libre de Colapso

#### 1. Enunciado Formal
Esta predicción evalúa dos garantías dinámicas de estabilidad a largo plazo en aritmética entera pura:
- **Parte `P6a` (Estabilidad en entrada cero del predictor Q15):** Bajo truncamiento de magnitud hacia cero (`vida_q15_trunc_zero(acc) = (acc + ((acc >> 63) & 32767LL)) >> 15`), todos los presets autorregresivos estrictamente estables del banco Q15 (`P4_leaky1`, `P5_l1_ar4`, `P6_res95`, `P7_res998`) convergen a estado nulo `0` ante entrada cero ($e[n] = 0$) con **cero ciclos límite no nulos**, en contraste directo con el redondeo clásico al más cercano `(acc + 16384LL) >> 15` (**Control Negativo C1**), que queda atrapado en ciclos límite persistentes. *(Los modos diferenciales puros `P0_zero`, `P1_diff1`, `P2_diff2` y `P3_diff4` poseen coeficientes múltiplos exactos de $2^{15}$ con error de redondeo idénticamente nulo y polos unitarios integradores, por lo que quedan fuera de la prueba de convergencia asintótica a cero.)*
- **Parte `P6b` (Sintetizador 2-ádico libre de colapso y calidad TPDF):** El núcleo 2-ádico de Klimov-Shamir (`s <- s + ((s*s) | C)` con $C \equiv 5 \text{ o } 7 \pmod 8$) alcanza periodo máximo exacto sin colapso y, acoplado al blanqueamiento biyectivo de 2 rondas `rotl32(F32)`, produce un sintetizador TPDF de 1 LSB (`amplitude_bits = 1`, rango `{-1, 0, +1}`, varianza teórica `0.5 LSB^2`) sin colapsos de estado, sin sesgo apreciable y sin autocorrelación lag-1 significativa — en contraste directo con el mapa ingenuo de $a$ impar `g(h) = ((a*h + c) ^ h) mod 2^16` (**Control Negativo C2**), que colapsa todos los estados a un único punto fijo en $\le 16$ pasos.

#### 2. Dominios Exactos de Evaluación y Controles Negativos
- **Parte `P6a` (estados iniciales bajo `vida_q15_trunc_zero`, $e[n] = 0$, límite de pasos $\le 20,000$):**
  1. `P4_leaky1` (`{31744}`, orden 1, $\ell_1$-contractivo): barrido exhaustivo de `[-64, 64]` (`129` estados) + 4 extremos `{±32768, ±100000}` (`133` estados totales).
  2. `P6_res95` (`{61727, -29573}`, orden 2, AR2 amortiguado $r=0.95$): barrido exhaustivo de `[-64, 64]^2` (`16,641` estados) + 6 esquinas extremas en `{±32768, ±100000}^2` (`16,647` estados totales).
  3. `P7_res998` (`{64845, -32637}`, orden 2, AR2 amortiguado $r=0.998$): barrido exhaustivo de `[-64, 64]^2` (`16,641` estados) + 6 esquinas extremas en `{±32768, ±100000}^2` (`16,647` estados totales).
  4. `P5_l1_ar4` (`{16384, 8192, 4096, 2048}`, orden 4, $\ell_1$-contractivo con $\sum |a_k| = 30720 < 32768$ y convergencia global probada en `LiftingExacto.lean` para todo $\mathbb{Z}^4$): barrido exhaustivo de la caja 4D `[-8, 8]^4` (`83,521` estados) + 16 esquinas extremas en `{±32768, ±100000}^4` + `10,000` estados deterministas en `[-65536, 65536]^4` (`93,537` estados totales).
  - **Control Negativo C1 (redondeo al más cercano `(acc + 16384LL) >> 15`):** evaluado en los mismos 4 presets sobre estados no nulos (`[-32, 32] \ {0}` para `P4_leaky1`, `[-16, 16]^2 \ {(0,0)}` para `P6_res95` y `P7_res998`, y diagonal `{(x,x,x,x) : x in [-16, 16] \ {0}}` para `P5_l1_ar4`).
- **Parte `P6b` (sintetizador 2-ádico):**
  1. **Ciclo exacto en núcleo reducido $k=16$:** `s <- (s + ((s*s) | C)) mod 2^16` con $C \equiv 5 \text{ o } 7 \pmod 8$ (`C = 0x79B5` / `C = 5` / `C = 7`) partiendo de `s = 0`.
  2. **Estadística TPDF 1-LSB (`vida_dither_tpdf(&st, 1)`):** $N \ge 65,536$ muestras consecutivas (fijado en $N = 65,536$ o $262,144$), verificando `state_collapses`, media $|\bar{d}|$ en LSB, autocorrelación lag-1 $|r_1|$, y razón de varianza $\text{var}_{\text{emp}} / 0.5$.
  - **Control Negativo C2 (colapso de $a$ impar):** iterar `g(h) = ((a*h + c) ^ h) mod 2^16` desde el conjunto completo de los `65,536` estados de $k=16$ para `(a=3, c=1)` y `(a=73, c=36)`.

#### 3. Criterios Cuantitativos de Veredicto
- **`CUMPLE`** si y solo si se satisfacen simultáneamente `P6a` y `P6b`:
  1. **`P6a`:** `limit_cycles_trunc_zero == 0` en el 100% de los estados evaluados para **los 4 presets** (`P4_leaky1`: `0/133`, `P6_res95`: `0/16,647`, `P7_res998`: `0/16,647`, `P5_l1_ar4`: `0/93,537`), **Y** el Control Negativo C1 produce `limit_cycles_round_nearest > 0` en **los 4 presets**.
  2. **`P6b`:**
     - Núcleo Klimov-Shamir $k=16$: longitud de ciclo exacto `== 65,536` (`0` colapsos);
     - Generador TPDF 1-LSB (`amplitude_bits = 1`, $N \ge 65,536$): `state_collapses == 0`, `|mean_lsb| < 0.05`, `|r1| < 0.02`, y `0.95 <= var_ratio <= 1.05`;
     - Control Negativo C2: tanto `g_{3,1}` como `g_{73,36}` colapsan los `65,536` estados a exactamente `1` punto fijo en `<= 16` pasos (`8` pasos para `(3,1)` $\to \{21845\}$ y `12` pasos para `(73,36)` $\to \{63740\}$).
- **`FALLA`** si cualquier preset de `P4..P7` exhibe $\ge 1$ ciclo límite bajo `vida_q15_trunc_zero`, O si cualquier preset del Control Negativo C1 muestra `0` ciclos límite bajo redondeo al más cercano, O si el núcleo Klimov-Shamir $k=16$ tiene ciclo `< 65,536`, O si el sintetizador TPDF 1-LSB muestra cualquier colapso, `|mean_lsb| >= 0.05`, `|r1| >= 0.02`, o `var_ratio` fuera de `[0.95, 1.05]`, O si el Control Negativo C2 no colapsa a `1` punto fijo en `<= 16` pasos.

#### 4. Artefacto CSV Objetivo
- `vida-wave/evidencia/datos/test6_estabilidad_q15_dither.csv`

---

## Protocolo de Sellado y Verificación Criptográfica (`SHA-256`)

Este archivo fue codificado en UTF-8 con finales de línea Unix LF (`\n`) y sellado **antes** de escribir, compilar o ejecutar cualquier código fuente C11, prueba Lean 4, suite de pruebas o benchmark de `VIDA-Wave v1.0.0`, mediante:

```bash
(cd vida-wave && sha256sum evidencia/informes/PREDICCIONES-SELLADAS.md > evidencia/informes/PREDICCIONES-SELLADAS.sha256)
```

Verificación reproducible obligatoria antes de cualquier ejecución experimental y durante la auditoría final del depósito Zenodo:

```bash
(cd vida-wave && sha256sum -c evidencia/informes/PREDICCIONES-SELLADAS.sha256)
# Salida esperada (código 0):
# evidencia/informes/PREDICCIONES-SELLADAS.md: OK
```

*(Fin del Prerregistro Científico Sellado — `VIDA-Wave v1.0.0`. Prohibida toda edición posterior al sellado.)*
