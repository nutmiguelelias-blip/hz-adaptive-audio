# Trabajo previo y aportación de VIDA-Wave v1.0.0

Auditoría bibliográfica del 2026-12-25. Los metadatos se comprobaron en línea. La columna «Lectura» dice qué se abrió de verdad.

Marca de fuentes no abiertas a texto completo:

> [Texto completo editorial no abierto localmente; metadatos verificados]

## Trabajo previo del propio autor

La familia `F` **no nace en este paquete**. Viene del Volumen 01 de la V.I.D.A. Open Science Series.

| Obra | Lectura | Relación con VIDA-Wave |
| :-- | :-- | :-- |
| Volumen 01, Program V.I.D.A. Stage 1 (2026). <https://doi.org/10.5281/zenodo.25606148> | Manuscrito y código Lean, en parte | Define `F` y prueba la mitad suficiente. Incluye el códec FLOW, con huella SHA-256. |
| Volumen 04, HZ / HZ2 (2026). <https://doi.org/10.5281/zenodo.25605264> | Ficha del depósito | Códec de audio sin pérdida con CRC-32. |
| Volumen 11, HZV Universal Codec (2026). <https://doi.org/10.5281/zenodo.25605712> | Ficha del depósito | Incluye el códec de audio sin pérdida HZA2. |

### Qué viene del Volumen 01 y qué se añade aquí

| Pieza | Volumen 01 | VIDA-Wave v1.0.0 |
| :-- | :-- | :-- |
| Definición de `F` | Sí | Se reutiliza |
| Si `a = 2c + 1`, es biyectiva para todo `k` | Probado: `F_familia_inyectiva`, `F_familia_deshacer` | Prueba nueva del mismo hecho: `F_bijective_of_eq` |
| Simetría espejo | Probada: `F_familia_comp` | Prueba nueva del mismo hecho: `F_mirror_symmetry` |
| Inversa bit a bit | Probada: `deshacerFFamilia` | Mismo procedimiento. Se añade la variante sin saltos: `zipperInvBranchless` |
| Si `a` no es `2c + 1`, falla en algún `k` | Pregunta abierta en su README y su manuscrito; comprobado por barrido en anchos pequeños | **Probado** para `a` y `c` naturales: `F_universal_bijective_iff` |
| En un ancho fijo, hay espejo si y solo si `a` y `2c + 1` son iguales módulo `2^k` | No lo encontramos | Lema probado: `F_mirror_iff_mod`. Es una identidad breve |
| `F` no es una T-función | Probado: `FFamilia_no_compatible_2adica` | Se cita |
| Con `c = 0` sale el código de Gray | Anotado en `ToroideCapas.lean` | Se cita |
| Usar la inversa para detectar fallas | Sí, en una FPGA iCE40 simulada | Mismo principio, por software: el síndrome de ALU |
| Canario por trama basado en la simetría espejo | No lo encontramos | Se añade |

## Trabajo previo de terceros (no es aportación nuestra)

| Obra | Tema | Lectura | Relación con VIDA-Wave |
| :-- | :-- | :-- | :-- |
| Gray (1953). <https://patents.google.com/patent/US2632058> | Código binario reflejado | Texto de la patente, en parte | Con `c = 0`, `F` es exactamente este código, y la simetría espejo es su reflexión. |
| Sweldens (1996). <https://doi.org/10.1006/acha.1996.0015> | Lifting | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Base del Módulo 1. |
| Calderbank, Daubechies, Sweldens y Yeo (1998). <https://doi.org/10.1006/acha.1997.0238> | Transformadas de enteros a enteros | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | El par Mid/Side entero de VIDA-Wave es un caso clásico de esta familia. No es aportación nuestra. |
| Golomb (1966). <https://doi.org/10.1109/TIT.1966.1053907> | Códigos de longitud de racha | Solo metadatos. [Texto completo editorial no abierto localmente; metadatos verificados] | Antecedente de la codificación entrópica. |
| Rice (1979). <https://ntrs.nasa.gov/citations/19790014634> | Codificación Rice | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | El Módulo 2 es un codificador Rice adaptativo con escape. |
| Klimov y Shamir (2002). <https://doi.org/10.1007/3-540-36400-5_34> | Mapas invertibles, T-funciones | Solo metadatos. [Texto completo editorial no abierto localmente; metadatos verificados] | El sintetizador usa su recurrencia `s + (s*s \| C)`. |
| Anashin (2006), AIP. <https://doi.org/10.1063/1.2193107> | Ergodicidad p-ádica | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Marco que explica los ciclos únicos módulo `2^k`. |
| Anashin (2006), arXiv. <https://doi.org/10.48550/arXiv.cs/0612038> | T-funciones y análisis 2-ádico | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Define el marco 2-ádico. `F` no es una T-función, porque `h >> 1` lleva información de un bit alto a uno bajo. |
| Anashin, Khrennikov y Yurova (2014). <https://doi.org/10.1007/s10623-012-9741-z> | Criterios de biyectividad para T-funciones | Solo metadatos. [Texto completo editorial no abierto localmente; metadatos verificados] | No se aplica directamente, porque `F` no es una T-función. |
| Tyapaev (2017). <https://doi.org/10.48550/arXiv.1709.02644> | Autómatas con retardo y mapas `p`-ádicos | Texto del preprint abierto, en parte | Es el marco más cercano a la forma de `F`, que es un mapa con un paso de retardo. Su criterio de conservación de la medida se cumple para cualquier `a` y `c`, así que ni contiene ni implica el Teorema 1. No trata la biyectividad de los mapas recortados a `k` bits ni menciona desplazamientos o códigos de Gray. |
| Landauer (1961). <https://doi.org/10.1147/rd.53.0183> | Costo físico de borrar información | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Se cita para acotar lo que NO afirmamos. |
| Bennett (1973). <https://doi.org/10.1147/rd.176.0525> | Cómputo lógicamente reversible | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Se cita para acotar lo que NO afirmamos. |
| Bertrand, Mercier y Giambiasi (1974). <https://zbmath.org/3501391> | Inversa de un circuito combinacional | Solo metadatos. [Texto completo editorial no abierto localmente; metadatos verificados] | Según Patel, Hayes y Markov (2004), el grupo usó la reversibilidad para construir pruebas en línea. El contenido propio no se leyó. |
| Bertrand, Giambiasi y Mercier (1974). <https://zbmath.org/3448481> | Inversa de un autómata | Solo metadatos. [Texto completo editorial no abierto localmente; metadatos verificados] | Trabajo hermano del anterior. El Volumen 01 de la serie cita los dos. |
| Patel, Hayes y Markov (2004). <https://doi.org/10.1109/TCAD.2004.831576> | Prueba de fallas en circuitos reversibles | En parte, en la versión abierta arXiv:quant-ph/0404003. [Texto completo editorial no abierto localmente; metadatos verificados] | Muestra que la reversibilidad simplifica la prueba de fallas y menciona los dos trabajos de 1974. |
| Thapliyal y Ranganathan (2010). <https://doi.org/10.1109/NANO.2010.5697743> | «Inverse and compare» | En parte, en la versión abierta arXiv:1101.4222. [Texto completo editorial no abierto localmente; metadatos verificados] | Regenera la entrada con la inversa y la compara con la original. El síndrome de ALU de VIDA-Wave es un caso de ese método. |
| Karri, Wu, Mishra y Kim (2002). <https://doi.org/10.1109/TCAD.2002.804378> | Detección concurrente en cifradores por bloques | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Compara el cifrado con su descifrado para descubrir fallas. Misma idea que nuestro síndrome. |
| Patel y Fung (1982). <https://doi.org/10.1109/TC.1982.1676055> | RESO: repetir con operandos desplazados | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Detecta también averías persistentes de la ALU, que nuestro síndrome no ve. |
| Oh, Mitra y McCluskey (2002). <https://doi.org/10.1109/12.980007> | ED4I: repetir con datos transformados | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Misma ventaja que RESO, hecha por software. |
| Reynolds y Metze (1978). <https://doi.org/10.1109/TC.1978.1675011> | Lógica alternante | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Ejecuta una función y después su dual. El canario se apoya en la misma idea: conocer de antemano la relación entre dos respuestas. |
| Microchip, biblioteca Class B v5.0.1. <https://onlinedocs.microchip.com/oxy/GUID-D49FCFE9-D64F-4A4D-9532-13FC58BD2802-en-US-1/GUID-1B86D635-F48A-4CE1-A3F2-03143F3BBA75.html> | Prueba de registros con 0x55 y 0xAA | Página en línea | Práctica industrial con patrones complementarios. El canario usa pares complementarios y añade la relación de `F`. |
| skeeto, Hash Function Prospector. <https://github.com/skeeto/hash-prospector> | Funciones hash enteras reversibles | Página del repositorio | Encadena `x ^= x >> s` y productos por un impar. `F` combina ambas cosas sobre la misma entrada, no en cadena. |
| Manual de flac 1.4.3. <https://manpages.ubuntu.com/manpages/noble/en/man1/flac.1.html> | Verificación al codificar | Página del manual | `--verify` decodifica mientras codifica y compara. Protege todo el recorrido; VIDA-Wave, solo una parte. |
| FLAC, RFC 9639 (2024). <https://doi.org/10.17487/RFC9639> | FLAC | Texto oficial, en parte | Predicción lineal con residuo Rice en enteros. Ya incluye CRC por trama y MD5 del audio, protección que VIDA-Wave v1.0.0 no tiene para la carga útil. |
| CCSDS 121.0-B-3 (2020). <https://ccsds.org/Pubs/121x0b3.pdf> | Compresión sin pérdida espacial (CCSDS 121.0) | Texto oficial, en parte | Predictor, mapeo del error y Rice adaptativo: la misma arquitectura general. |
| Steim, en el manual SEED 2.4 (2012). <https://www.fdsn.org/pdf/SEEDManual_V2.4.pdf> | Compresión Steim (SEED) | Texto oficial, en parte | Práctica establecida en sismología. La nota original de Steim de 1994 no se pudo verificar, así que se cita el manual SEED. |
| Robinson, Shorten (1994). <https://mi.eng.cam.ac.uk/reports/abstracts/robinson_tr156.html> | Shorten | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Predicción simple más residuo con código de Huffman/Rice. |
| Claasen, Mecklenbräuker y Peek (1973). <https://doi.org/10.1049/el:19730391> | Truncamiento de magnitud | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Antecedente directo de `vida_q15_trunc_zero`. |
| Claasen, Mecklenbräuker y Peek (1975). <https://doi.org/10.1109/TCS.1975.1084033> | Criterios de ausencia de ciclos límite | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Criterios generales en frecuencia. Nuestro Teorema 3 es un caso elemental de esa línea: solo aportamos su prueba formal. |
| Claasen, Mecklenbräuker y Peek (1976). <https://doi.org/10.1109/TASSP.1976.1162863> | Efectos de cuantización en filtros recursivos | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Revisión del problema. |
| Lipshitz, Wannamaker y Vanderkooy (1992). <https://www.aes.org/e-lib/browse.cfm?elib=7047> | Teoría del dither | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Marco de la TPDF. |
| De Moura y Ullrich, Lean 4 (2021). <https://doi.org/10.1007/978-3-030-79876-5_37> | Lean 4 | Resumen. [Texto completo editorial no abierto localmente; metadatos verificados] | Herramienta de verificación formal. |

## Aportación propuesta

La aportación es de **cierre formal e integración ingenieril**, no de invención de las piezas:

1. La mitad necesaria de la caracterización de `F_{a,c}(h) = ((a·h + c) mod 2^k) XOR (h >> 1)`, probada en Lean 4. Con la mitad suficiente del Volumen 01 da el resultado completo: para `a` y `c` naturales, es biyectiva en todo ancho `k >= 1` si y solo si `a = 2c + 1`.
2. Un canario por trama basado en la simetría espejo, que no necesita una señal conocida. El síndrome que lo acompaña es un caso de un método anterior. Se miden los puntos ciegos de los dos.
3. Un núcleo C11 freestanding que reúne lifting, predicción Q15, Rice, la biyección y el diagnóstico, con controles negativos.
4. Un prerregistro sellado y un paquete reproducible en el que cada cifra se audita contra su CSV.

Buscamos la familia y el criterio `a = 2c + 1` en la literatura de terceros y **no encontramos un enunciado previo**. La búsqueda tiene huecos, que se listan abajo, y no reclamamos prioridad.

## Dudas abiertas de esta auditoría

- **Fuentes que no se abrieron:** los libros de Knuth (*The Art of Computer Programming*, trucos con bits y códigos de Gray) y de Warren (*Hacker's Delight*), HAKMEM, el archivo ePrint de la IACR y las bases de patentes. Deben revisarse antes de reclamar prioridad sobre el Teorema 1.
- **Resúmenes, no textos completos.** De casi todos los artículos de editorial solo se leyó el resumen. La columna «Lectura» lo dice en cada caso.
- **Anashin (2006)** son dos obras y se citan ambas. También se citan las dos de 1974 del grupo de Bertrand.
- La revisión por pares humanos independientes está pendiente.
