# Evaluación literal del prerregistro `P1`–`P6`

Generado por `scripts/evaluar_prerregistro.py` a partir de `evidencia/datos/*.csv`. No se edita a mano.

- Sello SHA-256 verificado antes de evaluar: `c2516007456b3bd49fa44c884011c6a2e5fb58117d8648c9c1121bd3bd7a4ae5`
- Regla: una predicción es `CUMPLE` solo si se cumplen todos sus criterios.

| Predicción | Título | Veredicto | Criterios |
| :-- | :-- | :-- | :-- |
| `P1` | Exactitud bit a bit multidominio y cero UB/ASan | **CUMPLE** | 5/5 |
| `P2` | Exhaustividad en k=16 de F_{2c+1,c} y Control Negativo A | **CUMPLE** | 8/8 |
| `P3` | Control Negativo B: la trampa de avalancha 2-ádica | **CUMPLE** | 4/4 |
| `P4` | Doble BIST en línea sin señal de referencia | **CUMPLE** | 10/10 |
| `P5` | Ventaja de throughput SWAR/AVX2 y huella acotada de kernel | **CUMPLE** | 13/13 |
| `P6` | Ausencia de ciclos límite Q15 y sintetizador 2-ádico sin colapso | **CUMPLE** | 9/9 |

## Detalle de Exactitud bit a bit multidominio y cero UB/ASan

Datos: `test1_exactitud.csv`

| Criterio sellado | Observado | Resultado |
| :-- | :-- | :-- |
| Cobertura completa (8 clases, 16/24/32 bits, 1..16 canales) | 576 configuraciones; faltantes=0 | CUMPLE |
| max_abs_error == 0, mismatched == 0 y bit_exact == 1 en el 100 % | 576/576 | CUMPLE |
| Oposición extrema ejerce Side de 17/25/33 bits | {'16': '17', '24': '25', '32': '33'} | CUMPLE |
| Binarios UBSan/ASan terminan en 0 sin alertas | 3 binarios; ubsan=0; asan=0 | CUMPLE |
| Controles VIDA_ERR_NOSPC y VIDA_ERR_INVAL al 100 % | 2306/2306 | CUMPLE |

## Detalle de Exhaustividad en k=16 de F_{2c+1,c} y Control Negativo A

Datos: `test2_exhaustividad_biyeccion.csv`

| Criterio sellado | Observado | Resultado |
| :-- | :-- | :-- |
| F_{3,1}, k=16: 0 colisiones, espejo e inversa 65536/65536, 0 síndrome, 0 discrepancias | colisiones=0; espejo=65536; inversa=65536; síndrome=0; discrepancias=0; rutas=escalar+swar+avx2 | CUMPLE |
| F_{73,36}, k=16: 0 colisiones, espejo e inversa 65536/65536, 0 síndrome, 0 discrepancias | colisiones=0; espejo=65536; inversa=65536; síndrome=0; discrepancias=0; rutas=escalar+swar+avx2 | CUMPLE |
| F_{5,0}, k=3: collisions=4, testigo_ok=1 | collisions=4, testigo_ok=1 | CUMPLE |
| F_{5,0}, k=16: collisions=16724, distinct_images=48812, mirror_fail=65536, testigo_ok=1 | collisions=16724, distinct_images=48812, mirror_fail=65536, testigo_ok=1 | CUMPLE |
| F_{2,0}, k=1: collisions=1, testigo_ok=1 | collisions=1, testigo_ok=1 | CUMPLE |
| F_{2,0}, k=15: collisions=16384, distinct_images=16384 | collisions=16384, distinct_images=16384 | CUMPLE |
| F_{2,0}, k=16: collisions=0, mirror_fail=65536, zipper_fail=32768, testigo_ok=1 | collisions=0, mirror_fail=65536, zipper_fail=32768, testigo_ok=1 | CUMPLE |
| F_{4,0}, k=16: collisions=32768, mirror_fail=65536 | collisions=32768, mirror_fail=65536 | CUMPLE |

## Detalle de Control Negativo B: la trampa de avalancha 2-ádica

Datos: `test3_avalancha_negativo.csv`

| Criterio sellado | Observado | Resultado |
| :-- | :-- | :-- |
| sine_1k: delta >= +2.0 bps, bps_pre >= 15.5, palabras_post == palabras_sin_F, error 0 | peor delta=10.0857; peor bps_pre=16.5417; variantes=4 | CUMPLE |
| chirp_audio: delta >= +2.0 bps, bps_pre >= 15.5, palabras_post == palabras_sin_F, error 0 | peor delta=7.4241; peor bps_pre=16.5725; variantes=4 | CUMPLE |
| seismic_PS: delta >= +2.0 bps, bps_pre >= 15.5, palabras_post == palabras_sin_F, error 0 | peor delta=9.0876; peor bps_pre=16.5625; variantes=4 | CUMPLE |
| detector_transient: delta >= +2.0 bps, bps_pre >= 15.5, palabras_post == palabras_sin_F, error 0 | peor delta=9.2693; peor bps_pre=16.4062; variantes=4 | CUMPLE |

## Detalle de Doble BIST en línea sin señal de referencia

Datos: `test4_bist_fallas.csv`

| Criterio sellado | Observado | Resultado |
| :-- | :-- | :-- |
| Control sano: 0 falsos positivos (ok, máscara y síndrome) con al menos 1 evaluación | 0 en 65792 | CUMPLE |
| ALU: 16 bits inyectados por modo sobre lotes de al menos 256 palabras | 16 x 65536; 16 x 65536; 16 x 65536; 16 x 65536 | CUMPLE |
| dma_bit_flip: detección, carril y bit 256/256 | 256/256/256 de 256 | CUMPLE |
| dma_stuck_at_0: detección, carril y bit 256/256 | 256/256/256 de 256 | CUMPLE |
| dma_stuck_at_1: detección, carril y bit 256/256 | 256/256/256 de 256 | CUMPLE |
| alu_x_bit_flip: 16/16 por síndrome | 16/16 | CUMPLE |
| alu_x_stuck_at_1: 16/16 por síndrome | 16/16 | CUMPLE |
| alu_x_stuck_at_0: 15/15 en bits 1..15 y 15/16 en total | 15/15; 15/16 | CUMPLE |
| alu_fx_bit_flip: 15/15 por síndrome (bits 0..14), 15/16 en total y 16/16 con el canario | 15/15; 15/16; 16/16 | CUMPLE |
| Ley diferencial pre-F: 16/16 bits | 16/16 | CUMPLE |

## Detalle de Ventaja de throughput SWAR/AVX2 y huella acotada de kernel

Datos: `test5_benchmark_rendimiento.csv;auditoria_kernel.csv;test5_huella_memoria.csv`

| Criterio sellado | Observado | Resultado |
| :-- | :-- | :-- |
| Protocolo: >= 64 de calentamiento y >= 51 repeticiones en todas las cargas | 49 filas | CUMPLE |
| Salidas idénticas bit a bit entre rutas antes de medir | 0 distintas | CUMPLE |
| SWAR/Escalar >= 1.5x en vida_f16_inv (N=4096, mediana) | 2.927x | CUMPLE |
| AVX2/Escalar >= 4.0x | 18.498x | CUMPLE |
| AVX2/SWAR >= 1.5x | 6.320x | CUMPLE |
| RTF_encode >= 10x (peor corpus) | 187.3x | CUMPLE |
| RTF_decode >= 10x (peor corpus) | 458.5x | CUMPLE |
| 0 instrucciones FPU/SIMD/x87 en vida_wave.o | 0 | CUMPLE |
| 0 símbolos indefinidos en ambos objetos | 0 y 0 | CUMPLE |
| alignof == 64, sizeof % 64 == 0, sizeof <= 65536 | 64; 0; 37504 | CUMPLE |
| Pila <= 512 B y estrictamente static en todas las funciones | máx 400 y 48 B; no static=0+0 | CUMPLE |
| Compilación estricta con 0 advertencias | 0 y 0 | CUMPLE |
| AVX2 sin VIDA_FLAG_SIMD_SAVED retorna VIDA_ERR_SIMD_UNSAFE | -6 y -6 | CUMPLE |

## Detalle de Ausencia de ciclos límite Q15 y sintetizador 2-ádico sin colapso

Datos: `test6_estabilidad_q15_dither.csv`

| Criterio sellado | Observado | Resultado |
| :-- | :-- | :-- |
| P4_leaky1: 0/133 ciclos con trunc_zero y C1 > 0 | 0/133; C1=64/64 | CUMPLE |
| P6_res95: 0/16647 ciclos con trunc_zero y C1 > 0 | 0/16647; C1=1088/1088 | CUMPLE |
| P7_res998: 0/16647 ciclos con trunc_zero y C1 > 0 | 0/16647; C1=1088/1088 | CUMPLE |
| P5_l1_ar4: 0/93537 ciclos con trunc_zero y C1 > 0 | 0/93537; C1=32/32 | CUMPLE |
| Klimov-Shamir k=16: ciclo 65536 y 0 colapsos | 65536, 65536, 65536 | CUMPLE |
| TPDF N=65536: 0 colapsos, |media|<0.05, |r1|<0.02, var en [0.95, 1.05] | 0; 0.003357; 0.002803; 0.993813 | CUMPLE |
| TPDF N=262144: 0 colapsos, |media|<0.05, |r1|<0.02, var en [0.95, 1.05] | 0; 0.002361; 0.00263; 0.999539 | CUMPLE |
| C2 g_{3,1}: colapsa a 1 punto fijo (21845) en 8 pasos | 1; 8; 21845 | CUMPLE |
| C2 g_{73,36}: colapsa a 1 punto fijo (63740) en 12 pasos | 1; 12; 63740 | CUMPLE |

## Desviaciones y límites de esta evaluación

- **Procesador distinto del registrado.** El documento sellado nombra un Haswell-EP con 4 vCPU. Estas
  mediciones salieron del equipo descrito en `evidencia/datos/entorno.csv`. Los umbrales no cambiaron.
- **El sello no prueba por sí solo el orden temporal.** El prerregistro y el código entraron juntos al
  historial público de git, sin marca de tiempo de un tercero. El orden es una declaración del autor.
- **La prueba unitaria ya medía parte de esto.** `tests/test_kernel_unit.c`, anterior a esta fase, comprobaba
  varias de las mismas cantidades, así que estos resultados confirman y no sorprenden.
