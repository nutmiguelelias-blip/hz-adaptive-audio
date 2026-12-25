# VIDA-Wave

**Comprime sonido y señales de sensores sin perder un solo bit, y al recuperarlas vigila el último paso por si la máquina falla en él.**

Volumen 20 de la V.I.D.A. Open Science Series. Autor: Miguel Elías Flores (Dirección de IA, Instituto ODM). Versión 1.0.0. DOI: [10.5281/zenodo.25641513](https://doi.org/10.5281/zenodo.25641513). **La revisión por pares humanos independientes está pendiente.**

> **In English.** VIDA-Wave is a lossless waveform codec with a built-in self-test: a freestanding C11 kernel, a Lean 4 proof of when its final mixing step can be undone, a sealed preregistration and every raw measurement. It does not detect corrupted payload data and has not been compared with FLAC. The [4-page paper](paper/VOL-20-VIDA-WAVE.pdf) opens with a summary in English.

## Pruébalo

Necesitas Linux de 64 bits, `make` y GCC o Clang.

```bash
git clone https://github.com/nutmiguelelias-blip/hz-adaptive-audio
cd hz-adaptive-audio/vida-wave
make ejemplo
```

Verás esto:

```text
1. Comprimir:  8192 bits -> 3792 bits (con cabecera y canario)
2. Recuperar:  idéntico, alarma en silencio
3. Canario roto en el carril 5, bit 9: la alarma dice carril 5, bit 9
4. Carga útil: de 2512 bits dañados uno por uno, 148 pasaron sin aviso
   Por eso necesitas tu propia suma de verificación si el canal tiene ruido.
```

La línea 4 es el límite más importante: la alarma no vigila los datos comprimidos.

## La idea en un minuto

**Comprimir.** En un sonido, cada número se parece al anterior. VIDA-Wave adivina el siguiente y guarda solo cuánto falló. Los fallos son números pequeños y ocupan menos.

**Mezclar.** Al final pasa cada palabra por una receta llamada `F`: multiplicar por `2c + 1`, sumar `c` y comparar el resultado, cifra por cifra, con la mitad del número. Con esa receta, y solo con esa, nunca se repite un resultado, sea cual sea el tamaño de la palabra. Por eso siempre se puede deshacer.

**Vigilar.** Un número y su «espejo» salen siempre a la misma distancia. Con números del 0 al 15 y `c = 1`:

| Número | Sale | Su espejo | Sale del espejo | Distancia |
| --: | --: | --: | --: | --: |
| 0 | 1 | 15 | 9 | 8 |
| 5 | 2 | 10 | 10 | 8 |
| 7 | 5 | 8 | 13 | 8 |

Si la distancia cambia, la máquina falló. No hace falta saber qué número era. El manuscrito trae la tabla completa para comprobarla con papel y lápiz.

## Úsalo en tu programa

```c
#include "vida_wave.h"

static struct vida_wave_ctx emisor, receptor;   /* unos 37 KB cada uno: fuera de la pila */
static uint16_t trama[2048];

/* onda: 256 instantes de 2 canales intercalados, int16_t */
size_t palabras, instantes;
vida_wave_bist_report_t informe;

vida_wave_init(&emisor,   2, 16, VIDA_FLAG_NONE, 1);
vida_wave_init(&receptor, 2, 16, VIDA_FLAG_NONE, 1);

vida_wave_err_t e = vida_wave_encode_frame_i16(&emisor, onda, 256, trama, 2048, &palabras);
vida_wave_err_t d = vida_wave_decode_frame_i16(&receptor, trama, palabras, salida, 256, &instantes, &informe);

if (d != VIDA_OK) {
    /* No uses la salida. Con VIDA_ERR_BIST_DMA o VIDA_ERR_BIST_ALU, el informe dice qué falló
       y, si se sabe, dónde (255 = no se sabe). Con VIDA_ERR_CORRUPT la trama está dañada y el
       informe no dice dónde. */
}
```

- Compila `src/vida_wave.c` y `src/vida_wave_avx2.c` junto con tu programa y agrega `-Iinclude`.
- Usa un contexto para comprimir y otro para recuperar, y procesa las tramas en orden.
- Revisa siempre el valor devuelto. Cualquier valor distinto de `VIDA_OK` significa que no debes usar la salida.
- Para no perder nada, deja la bandera en `VIDA_FLAG_NONE`. El modo híbrido (`VIDA_FLAG_HYBRID_DITHER`) quita bits a propósito y la alarma no lo avisa.
- De 1 a 16 canales, muestras de 16, 24 o 32 bits y hasta 256 instantes por trama. Para 24 y 32 bits usa las funciones `_i32`.
- El programa completo está en [`ejemplos/hola_vida.c`](ejemplos/hola_vida.c), y todas las funciones, en [`include/vida_wave.h`](include/vida_wave.h).

## Cómo funciona

```text
señal -> 1. juntar canales -> 2. adivinar -> 3. quitar signos -> 4. códigos cortos -> 5. receta F -> trama
          lifting              predictor      ZigZag             Rice                 F(2c+1, c)
                                                                                         |
                                  canario de 64 palabras por trama ----------------------+
```

Recuperar es hacer los cinco pasos al revés. Hay dos vigilantes: el **canario**, que revisa las relaciones de espejo de 64 palabras de prueba y además deshace y rehace `F` sobre ellas, y el **síndrome**, que al deshacer `F` vuelve a calcularla y compara.

## Qué medimos

| Qué | Resultado | Datos |
| :-- | :-- | :-- |
| Configuraciones recuperadas sin un solo error | 576 | `test1_exactitud.csv` |
| Predicciones selladas que se cumplieron, de seis | 6 | `evaluacion_prerregistro.csv` |
| Fallas detectadas en el canario, de 256 por cada tipo | 256 | `test4_bist_fallas.csv` |
| Velocidad del códec con la señal más lenta, en veces tiempo real | 187 | `test5_benchmark_rendimiento.csv` |
| Bits dañados de la carga útil que pasan **sin aviso**, peor señal | 63 % | `exploratorio_payload.csv` |

<!-- Cifras de esta tabla. scripts/auditar_cifras.py las recalcula desde los CSV.
cifra 576 = n:test1_exactitud|caso=exactitud|bit_exact|d
cifra 6 = n:evaluacion_prerregistro|veredicto=CUMPLE|prediccion|d
cifra 256 = min:test4_bist_fallas|capa=canario_dma_ciego|detected|d
cifra 187 = min:test5_benchmark_rendimiento|carga=codec_encode|rtf|d
cifra 63 % = max:exploratorio_payload||aceptados_con_error_silencioso/bits_inyectados|pct0
-->

Todas las señales son sintéticas y todas las fallas, simuladas por software. La velocidad es una mediana medida en una máquina virtual y cambia de una ejecución a otra.

## Qué no hace

- **No detecta datos corruptos en la carga útil** ni vigila el predictor o Rice. Si transmites por un canal ruidoso, agrega tu propia suma de verificación.
- El síndrome no ve una avería permanente en la unidad que calcula `a·h + c`. El canario la descubre si solo afecta a la inversa; si la misma unidad calcula también `F`, un bit invertido se le escapa.
- No es cifrado ni un código corrector de errores.
- No se ha comparado con FLAC ni probado en un microcontrolador.

## Qué leer

| Si quieres | Abre |
| :-- | :-- |
| Lo esencial en cuatro páginas | [Paper del Volumen 20](paper/VOL-20-VIDA-WAVE.pdf) |
| Todo, con ejemplos, tablas, errores y glosario | [Manuscrito en PDF](paper/manuscrito_vida_wave.pdf) o [en Markdown](paper/MANUSCRITO-ZENODO.md) |
| Repetir las mediciones | [REPRODUCIR.md](REPRODUCIR.md) |
| Las predicciones selladas y su resultado | [Predicciones](evidencia/informes/PREDICCIONES-SELLADAS.md) y [evaluación](evidencia/informes/EVALUACION-PRERREGISTRO.md) |
| Qué es nuevo y qué ya existía | [PREVIOS.md](evidencia/informes/PREVIOS.md) |

La receta `F` viene del [Volumen 01](https://doi.org/10.5281/zenodo.25606148) de la serie, que probó que `a = 2c + 1` basta. Aquí se prueba que también es necesario.

## Qué hay en cada carpeta

| Carpeta | Contenido |
| :-- | :-- |
| `include/`, `src/` | Núcleo en C11, sin bibliotecas ni sistema operativo, y ruta AVX2 opcional |
| `ejemplos/` | Un programa mínimo |
| `lean/` | Demostraciones y auditoría de axiomas |
| `tests/`, `bench/` | Pruebas, inyección de fallas y rendimiento |
| `scripts/` | Verificación, evaluación, figuras, manuscrito y auditoría de cifras |
| `evidencia/` | Datos crudos en CSV, figuras e informes |
| `paper/` | Paper, manuscrito y bibliografía |

## Contribuir

Abre un [issue](https://github.com/nutmiguelelias-blip/hz-adaptive-audio/issues) si algo no se reproduce o si conoces un antecedente que falte. Lo que más ayuda:

1. Medir en un microcontrolador o con señales reales.
2. Compararlo con FLAC sobre los mismos archivos.
3. Encontrar un enunciado anterior del criterio `a = 2c + 1`.

Antes de enviar un cambio ejecuta `python3 tests/e2e/run_e2e.py`. No modifiques `PREDICCIONES-SELLADAS.md` ni su sello: si cambian, las pruebas fallan.

## Cómo citar

> Flores, M. E. (2026). *VIDA-Wave — Lossless Waveform Codec with a Mirror-Symmetry Self-Test: Freestanding C11 Kernel, Lean 4 Proof of the a = 2c + 1 Criterion & Sealed Preregistration* (V.I.D.A. Open Science Series, Volume 20; v1.0.0). Zenodo. https://doi.org/10.5281/zenodo.25641513

```bibtex
@misc{flores2026_vol20,
  author       = {Flores, Miguel Elías},
  title        = {{VIDA-Wave — Lossless Waveform Codec with a Mirror-Symmetry Self-Test: Freestanding C11 Kernel, Lean 4 Proof of the a = 2c + 1 Criterion \& Sealed Preregistration}},
  howpublished = {V.I.D.A. Open Science Series, Volume 20, v1.0.0. Zenodo},
  year         = {2026},
  doi          = {10.5281/zenodo.25641513}
}
```

## Licencias

- Código: Apache-2.0 ([LICENSE-CODE](LICENSE-CODE)).
- Texto, figuras y datos CSV de `evidencia/datos/`: CC-BY-4.0 ([LICENSE-DOCS](LICENSE-DOCS)).

Valen solo para esta carpeta. El resto del repositorio conserva las suyas. Se elaboró con asistencia de modelos de IA bajo la dirección del autor; el manuscrito explica qué hizo cada uno.
