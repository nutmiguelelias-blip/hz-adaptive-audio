<!-- Generado por scripts/construir_manuscrito.py desde paper/manuscrito.fuente.md. No editar a mano. -->

# VIDA-Wave v1.0.0: códec de forma de onda sin pérdida con autodiagnóstico algebraico, núcleo C11 freestanding y prueba en Lean 4 del criterio a = 2c + 1

**Miguel Elías Flores** (Dirección de IA, Instituto ODM)

V.I.D.A. Open Science Series, Volumen 20. Versión 1.0.0, 25 de diciembre de 2026. DOI: 10.5281/zenodo.25641513. Código: Apache-2.0. Texto, datos y figuras: CC-BY-4.0.

**Estado de revisión:** la revisión por pares humanos independientes está pendiente.

## Resumen

VIDA-Wave comprime sin pérdida audio PCM y telemetría de sensores (de 1 a 16 canales; 16, 24 y 32 bits) e incluye un autodiagnóstico: al decodificar vigila la inversión de su biyección final y verifica un canario de 64 palabras por trama. Usa un núcleo C11 freestanding, sin libc, sin memoria dinámica y sin coma flotante. La pieza central es la familia $F_{a,c}(h) = ((ah + c) \bmod 2^k) \oplus (h \gg 1)$, presentada en el Volumen 01 de esta serie. Ese volumen probó que $a = 2c + 1$ basta para que sea biyectiva y dejó abierta la condición necesaria. Aquí la probamos: con $a$ y $c$ naturales, $F_{a,c}$ es biyectiva para todo ancho $k \ge 1$ si y solo si $a = 2c + 1$. La prueba está en Lean 4, con cero sorry y solo axiomas estándar. En ese caso $F$ cumple una simetría espejo que permite el diagnóstico sin señal de referencia. Sellamos seis predicciones y las evaluamos sin cambiar umbrales. Las seis resultaron CUMPLE. El códec reconstruyó sin error 576 configuraciones, y poner la biyección antes del codificador entrópico, en vez de después, elevó la tasa por encima de los 16 bits por muestra del PCM. También medimos lo que el diagnóstico **no** ve. El síndrome aritmético no detectó ninguna falla persistente en la unidad que calcula $ax + c$. El canario sí las descubre si la falla está solo en la inversa; si la misma unidad calcula también $F$, un bit invertido se le escapa. Y, en una trama por señal, un bit alterado en la carga útil pasó inadvertido en entre 4 % y 63 % de los casos, según la señal. Todas las señales son sintéticas y todas las fallas, modelos por software. La revisión por pares humanos independientes está pendiente.

## Abstract

VIDA-Wave losslessly compresses PCM audio and sensor telemetry (1 to 16 channels; 16, 24 and 32 bits) and includes a self-test: while decoding, it watches the inversion of its final bijection and verifies a 64-word canary per frame. It is a freestanding C11 kernel with no libc, no dynamic memory and no floating point. Its core is the family $F_{a,c}(h) = ((ah + c) \bmod 2^k) \oplus (h \gg 1)$, introduced in Volume 01 of this series. That volume proved that $a = 2c + 1$ is enough for bijectivity and left the necessary condition open. Here we prove it: for natural $a$ and $c$, $F_{a,c}$ is bijective for every width $k \ge 1$ if and only if $a = 2c + 1$. The proof is in Lean 4, with zero sorry and standard axioms only. In that case $F$ has a mirror symmetry that allows a self-test without a reference signal. We sealed six predictions and graded them without moving any threshold. All six held. The codec rebuilt 576 configurations without error, and placing the bijection before the entropy coder instead of after it pushed the rate above the 16 bits per sample of plain PCM. We also measured what the self-test does **not** see. The arithmetic syndrome detected no persistent fault in the unit that computes $ax + c$. The canary does find them when the fault is only in the inverse; if the same unit also computes $F$, a flipped bit escapes it. And, in one frame per signal, a flipped payload bit went unnoticed in 4 % to 63 % of cases, depending on the signal. All signals are synthetic and all faults are software models. Independent human peer review is pending.

## La idea, con papel y lápiz

Para esta sección basta saber sumar y multiplicar. Todo lo que dice se puede comprobar a mano. Las demás secciones cuentan lo mismo con más detalle, y las principales empiezan con un recuadro que las resume.

**Guardar sin perder nada.** Un sonido digital es una lista muy larga de números, y casi siempre cada número se parece al anterior. En vez de guardarlos completos, adivinamos que el siguiente será igual al de antes y guardamos solo cuánto falló la adivinanza. Los fallos son números pequeños y caben en menos espacio. Para recuperar el sonido se suman los fallos uno tras otro, y sale la misma lista, sin un solo cambio.

| Número | Adivinanza | Fallo | Espacio que ocuparía (bits) | Espacio que ocupa (bits) |
| --: | --: | --: | --: | --: |
| 1000 | ninguna | se guarda completo | 16 | 16 |
| 1003 | 1000 | 3 | 16 | 5 |
| 1005 | 1003 | 2 | 16 | 4 |
| 1006 | 1005 | 1 | 16 | 3 |
| 1006 | 1006 | 0 | 16 | 2 |
| 1005 | 1006 | -1 | 16 | 2 |
| 1003 | 1005 | -2 | 16 | 3 |
| 1000 | 1003 | -3 | 16 | 4 |

*Tabla 1. Ocho números de un sonido imaginario. Enteros ocupan 128 bits; con los fallos, 39, sin contar la cabecera. Un bit es un cero o un uno. Un fallo de 0 o más ocupa su valor más 2 bits; uno negativo, su valor sin signo más 1. Datos: `evidencia/datos/ejemplo_prediccion.csv`.*

**La receta que mezcla.** Al final pasamos cada número por una receta, a la que llamamos $F$. Probémosla con un reloj de 16 horas, numeradas del 0 al 15:

1. Multiplica tu número por 3 y súmale 1.
2. Dale la vuelta al reloj: si te pasaste, resta 16 hasta quedar dentro.
3. Aparte, saca la mitad de tu número, sin decimales.
4. Escribe los dos resultados con ceros y unos y compáralos cifra por cifra: pon 1 donde sean distintos y 0 donde sean iguales.

Escribir con ceros y unos es fácil: las cuatro cifras valen 8, 4, 2 y 1. El 10 es 8 más 2, así que se escribe 1010.

Con el 5 sale así: por 3 más 1 son 16, que en el reloj es 0. La mitad es 2. Al comparar 0000 con 0010 queda 0010, que es el 2. Llamemos «espejo» de un número al que le falta para llegar a 15. Estos son todos los casos:

| Número | Sale | Su espejo | Sale del espejo | Distancia entre los dos |
| --: | --: | --: | --: | --: |
| 0 | 1 | 15 | 9 | 8 |
| 1 | 4 | 14 | 12 | 8 |
| 2 | 6 | 13 | 14 | 8 |
| 3 | 11 | 12 | 3 | 8 |
| 4 | 15 | 11 | 7 | 8 |
| 5 | 2 | 10 | 10 | 8 |
| 6 | 0 | 9 | 8 | 8 |
| 7 | 5 | 8 | 13 | 8 |

*Tabla 2. La receta «por 3, más 1» en todos los números del reloj. Datos: `evidencia/datos/ejemplo_4_bits.csv`.*

Hay dos cosas que ver en la tabla. Ningún resultado se repite, así que siempre se puede volver atrás y saber de qué número salió. Y un número y su espejo quedan siempre a 8 de distancia, que en este reloj significa uno justo enfrente del otro (figura 1).

![Figura 1](../evidencia/figuras/fig0_reloj_espejo.png)

*Figura 1. Un reloj de 16 horas. (a) Cada número unido a su espejo. (b) Adónde los manda la receta: todas las parejas quedan enfrentadas. En naranja, el 5 y el 10, que van al 2 y al 10.*

**La alarma.** Ahí está el truco. Si una máquina calcula un número y su espejo, y los resultados no quedan a 8, algo se dañó. No hace falta saber qué número era ni tener la respuesta correcta para comparar.

**No sirve cualquier receta.** Con «por 5», sin sumar nada, y un reloj de 8 horas, el 7 da 35, que en ese reloj es 3, y su mitad también es 3: al compararlos sale 0. El 0 también da 0, y ya no hay forma de saber cuál era. El Teorema 1 dice qué recetas funcionan en todos los relojes de 2, 4, 8, 16 horas y así sin fin: las que multiplican por el doble de un número más uno y luego suman ese mismo número. Por 1 más 0, por 3 más 1, por 5 más 2, por 7 más 3, y así. Ninguna otra.

**Lo que la alarma no oye.** Solo vigila la mezcla final. Si un dato llega ya cambiado, la receta lo trata como a cualquier otro número y no avisa. Tampoco suena si la avería cambia de la misma manera los dos resultados. Más adelante medimos los dos casos.

## Motivación

Un registrador de campo, un sensor sísmico o una interfaz de audio necesitan dos cosas a la vez: comprimir sin perder un bit y saber si el equipo está fallando. La segunda suele resolverse comparando contra una señal conocida, que en operación no existe. VIDA-Wave explora si una biyección barata, colocada después de la compresión, puede servir de prueba interna sin gastar bits en la carga útil.

La arquitectura de compresión no es nueva. Predicción lineal más códigos Rice es la base de Shorten [1], FLAC [2] y CCSDS 121.0 [3], y la compresión por diferencias de Steim es práctica establecida en sismología [4]. La biyección tampoco es nueva: viene del Volumen 01 de esta serie [5]. Lo que aportamos es la mitad que le faltaba a su caracterización, un canario construido sobre su simetría, un núcleo verificable por inspección binaria y una evaluación con controles negativos.

## Trabajo previo

> **En pocas palabras.** Casi todas las piezas de este trabajo ya existían, y aquí decimos de quién es cada una. Lo que añadimos es una demostración que faltaba y una alarma hecha con la simetría espejo.

El antecedente más directo es del propio autor. El Volumen 01 [5] definió la familia $F$ y probó en Lean 4 que $a = 2c + 1$ basta para que sea biyectiva, su simetría espejo, una inversa bit a bit y que no es una T-función. También dejó escrita como pregunta abierta la condición necesaria, que este trabajo responde. Allí la inversa ya servía para detectar fallas en una FPGA simulada.

El autor tiene además otros códecs de audio sin pérdida: FLOW, en ese mismo volumen, que comprueba una huella SHA-256; HZ2, con CRC-32 [6]; y HZA2 [7]. VIDA-Wave v1.0.0 todavía no protege así su carga útil.

El resto es trabajo de terceros.

- **Código de Gray.** Con $c = 0$ la familia es $h \oplus (h \gg 1)$, el código binario reflejado de Gray [8], y la simetría espejo es su reflexión. $F$ puede leerse como una generalización afín de ese código.
- **Mezcladores de enteros.** Muchas funciones hash encadenan operaciones reversibles, como $x \oplus (x \gg s)$ y la multiplicación por un impar, una después de otra [9]. Una cadena de pasos reversibles es siempre reversible. $F$ hace las dos cosas a la vez sobre la misma entrada, y por eso su biyectividad necesita una prueba propia.
- **Lifting y transformadas enteras.** El esquema de lifting es de Sweldens [10], y su versión de enteros a enteros, de Calderbank, Daubechies, Sweldens y Yeo [11]. Nuestro par medio/diferencia es un caso clásico.
- **Codificación entrópica.** Los códigos de Golomb [12] y Rice [13] sostienen el segundo módulo.
- **Mapas 2-ádicos.** El sintetizador usa la recurrencia de Klimov y Shamir [14]. La teoría de Anashin [15, 16] explica los ciclos únicos módulo $2^k$. Nuestra $F$ no es una T-función, porque el desplazamiento $h \gg 1$ lleva información de un bit alto a uno bajo, así que los criterios de biyectividad para T-funciones [17] no se le aplican directamente. Se parece más a los mapas con retardo de la teoría de autómatas $p$-ádicos. El criterio de Tyapaev para que esos mapas conserven la medida [18] se cumple aquí para cualquier $a$ y $c$, así que no distingue los casos biyectivos; la condición $a = 2c + 1$ aparece solo al recortar a $k$ bits.
- **Ciclos límite.** Truncar hacia cero para evitar oscilaciones en filtros recursivos se estudia desde los trabajos de Claasen, Mecklenbräuker y Peek [19, 20, 21]. Nuestro Teorema 3 es un caso elemental de esa línea.
- **Inversión para detectar fallas.** Bertrand, Mercier y Giambiasi estudiaron la inversa de circuitos y autómatas [22, 23]; según Patel, Hayes y Markov [24], ese grupo usó la reversibilidad para construir pruebas en línea. Thapliyal y Ranganathan llaman «inverse and compare» a regenerar la entrada con la inversa y compararla con la original [25]. Karri y otros la aplicaron a los cifradores por bloques, comparando el cifrado con su descifrado [26]. Nuestro síndrome de ALU es un caso de esa idea.
- **Repetir la cuenta de otra manera.** El método RESO repite la operación con los operandos desplazados [27], y ED4I, con datos transformados [28]. Así una avería persistente no engaña igual a las dos cuentas. Nuestro síndrome no tiene esa protección, y los resultados lo muestran.
- **Pares complementarios.** La lógica alternante ejecuta una función y después su dual, y detecta fallas porque la relación entre las dos respuestas se conoce de antemano [29]. Las bibliotecas de autodiagnóstico para microcontroladores escriben 0x55 y luego 0xAA, que son complementarios, para buscar bits atascados [30]. El canario sigue esa tradición y le añade la relación de $F$.
- **Verificación dentro de un códec.** FLAC guarda la huella MD5 del audio original [2], y su programa puede decodificar mientras codifica para comparar [31]. Eso protege todo el recorrido; nuestro diagnóstico, solo una parte.
- **Reversibilidad física.** Landauer [32] y Bennett [33] fijan el marco del cómputo reversible, del que aquí no reclamamos ningún beneficio.
- **Dither.** La teoría es la de Lipshitz, Wannamaker y Vanderkooy [34].

De la mayoría de estas obras solo se leyó el resumen o los metadatos; `evidencia/informes/PREVIOS.md` dice cuál es cada caso. Buscamos además la familia $F$ y el criterio $a = 2c + 1$ en la literatura de terceros y no encontramos un enunciado previo. Quedaron sin abrir los libros de Knuth y de Warren sobre trucos con bits y las patentes, así que no reclamamos prioridad.

## Fundamentos matemáticos

> **En pocas palabras.** La receta $F$ nunca manda dos números al mismo lugar, sea cual sea el tamaño de la palabra, si, y solo si, multiplica por $2c + 1$ y suma $c$. En un solo tamaño pueden servir otras. Con esa receta, un número y su espejo caen siempre a la misma distancia. Lo primero permite deshacer la mezcla; lo segundo, descubrir averías.

### La familia F y su caracterización

Sea $A(h) = (ah + c) \bmod 2^k$ y $F_{a,c,k}(h) = A(h) \oplus (h \gg 1)$ para $0 \le h < 2^k$. Escribimos $\bar h = 2^k - 1 - h$ para el complemento.

**Teorema 1 (caracterización).** Para $a$ y $c$ naturales, $F_{a,c,k}$ es biyectiva para todo $k \ge 1$ si y solo si $a = 2c + 1$. En Lean: `F_universal_bijective_iff`.

**Teorema 2 (simetría espejo).** Si $a = 2c + 1$, entonces $F(\bar h) = F(h) \oplus 2^{k-1}$. En Lean: `F_mirror_symmetry`. Con $k = 16$, la diferencia es siempre 0x8000.

La idea de la prueba cabe en un párrafo. Si $a$ es par, $F(0) = F(1)$ ya con $k = 1$. Si $a$ es impar y distinto de $2c + 1$, sea $k = v_2(a - 2c - 1) + 1$, donde $v_2$ cuenta los ceros binarios finales. En ese ancho el término afín absorbe el bit superior y resulta $F(\bar h) = F(h)$ para todo $h$: colisión en espejo. Si $a = 2c + 1$, el bit $i$ de $F(h)$ depende de los bits $0$ a $i$ de $h$ y del bit $i + 1$, así que fijar $h_0 = 0$ determina los demás uno por uno. Esa es la «cremallera única». El bit superior dice al final si había que complementar.

**Por qué la condición aparece al recortar.** Sobre los enteros 2-ádicos, que tienen infinitos bits, cada valor de $F$ sale de exactamente dos entradas, sean cuales sean $a$ y $c$: elegido $h_0$, cada bit de la salida fija el siguiente bit de la entrada. Al recortar a $k$ bits se añade una ecuación, la del bit superior. $F$ es biyectiva en ese ancho si y solo si la ecuación acepta siempre a una de las dos candidatas y nunca a ambas. Esta explicación es elemental y no está formalizada en Lean.

La palabra «todo» importa. Para un ancho fijo la condición no es necesaria: $F_{2,0}$ es biyectiva con $k = 16$, y el control negativo A lo confirma.

**Qué es nuevo respecto al Volumen 01.** De allí vienen la mitad suficiente del Teorema 1, el Teorema 2 y el procedimiento de la cremallera. Aquí se prueban de nuevo, y la cremallera se lleva a una variante sin saltos con la forma del código C. La mitad necesaria es nueva como prueba: el repositorio de ese volumen solo la había comprobado por barrido en anchos pequeños. Añadimos también un lema para un ancho fijo: la simetría espejo se cumple en $k$ bits si y solo si $a \equiv 2c + 1 \pmod{2^k}$. Es una identidad breve, porque el mapa afín conmuta con el complemento justo en ese caso. En Lean: `F_mirror_iff_mod`.

### Lifting, predicción y ZigZag

Cada par de canales se transforma con $s = x_0 - x_1$ y $m = x_1 + (s \gg 1)$, que se invierte exactamente. La diferencia necesita un bit más que la entrada, es decir 17, 25 o 33 bits (`lift_bounds`). El predictor usa coeficientes Q15 y trunca hacia cero.

**Teorema 3 (sin ciclos límite).** Si la suma de los valores absolutos de los coeficientes es menor que $2^{15}$, la respuesta a entrada cero llega a cero en un número finito de pasos desde cualquier estado. En Lean: `lpc_zero_input_lyapunov`.

El argumento es elemental: truncar hacia cero nunca aumenta el valor absoluto, y una suma de coeficientes menor que uno lo reduce hasta llegar a cero. No lo presentamos como un resultado nuevo; lo que añadimos es su prueba formal.

El códec elige en cada canal y en cada trama entre ocho predictores, de P0 a P7, que no hay que confundir con las predicciones P1 a P6. El teorema cubre P0, P4 y P5. P1, P2 y P3 son diferencias puras y no se apagan a entrada cero; por eso el prerregistro solo puso a prueba los cuatro amortiguados, de P4 a P7. P6 y P7 no cumplen la hipótesis: su estabilidad se midió por barrido y **no está probada**. La reconstrucción exacta no depende de nada de esto.

## Verificación formal en Lean 4

> **En pocas palabras.** Una computadora revisó la demostración paso por paso, sin saltarse ninguno. Eso descarta errores en el razonamiento matemático, pero no errores al escribir el programa en C.

Los módulos se compilan con Lean 4.37.1 [35] sin Mathlib. Contienen 0 sorry, 0 admit y 0 bv_decide.

| Módulo | Líneas | Teoremas en el código | Tiempo (s) | sorry | Axiomas |
| :-- | --: | --: | --: | --: | :-- |
| `CaracterizacionF` | 960 | 63 | 1.996 | 0 | estándar |
| `LiftingExacto` | 727 | 68 | 0.989 | 0 | estándar |
| `ZigZag` | 318 | 40 | 0.652 | 0 | estándar |
| Total | 2005 | 171 | 3.548 | 0 | estándar |

*Tabla 3. Módulos de Lean. El tiempo del total es el de una compilación limpia en paralelo, medida en el equipo de `evidencia/datos/entorno.csv`.*

`leanchecker`, que vuelve a comprobar las declaraciones compiladas con el núcleo de Lean, terminó sin errores en 2.096 s. La auditoría de axiomas recorre 445 constantes de tipo teorema, más que las escritas a mano porque Lean genera lemas auxiliares. Esta es la salida literal de `#print axioms` para los teoremas principales; la lista completa está en `lean/AXIOMAS_VERIFICADOS.txt`.

```
'VidaWave.CaracterizacionF.F_universal_bijective_iff' depends on axioms: [propext, Classical.choice, Quot.sound]
'VidaWave.CaracterizacionF.F_mirror_symmetry' depends on axioms: [propext, Classical.choice, Quot.sound]
'VidaWave.CaracterizacionF.zipperInv_right_inv' depends on axioms: [propext, Classical.choice, Quot.sound]
'VidaWave.Lifting.lift_inv_fwd' depends on axioms: [propext, Classical.choice, Quot.sound]
'VidaWave.Lifting.multichannel_lift_inv_fwd' depends on axioms: [propext, Classical.choice, Quot.sound]
'VidaWave.Lifting.lpc_decode_encode' depends on axioms: [propext, Classical.choice, Quot.sound]
'VidaWave.Lifting.lpc_zero_input_lyapunov' depends on axioms: [propext, Classical.choice, Quot.sound]
'VidaWave.ZigZag.zigzag_bijective' depends on axioms: [propext, Classical.choice, Quot.sound]
```

**Alcance de la prueba.** Los teoremas hablan de modelos sobre naturales, enteros y vectores de bits. No hay una prueba que conecte esos modelos con el código C. Ese puente lo cubren las pruebas ejecutadas, exhaustivas solo para $F$ con $k = 16$ y las constantes $c = 1$ y $c = 36$. El códec cambia $c$ en cada trama. El codificador Rice no está formalizado.

## Arquitectura

> **En pocas palabras.** Comprimir son cinco pasos seguidos, y descomprimir es hacerlos al revés. Con cada trozo viaja un «canario»: 64 palabras cuya relación se conoce de antemano y se revisa al llegar, como el pájaro que avisaba a los mineros.

El flujo de codificación es: lifting multicanal, predictor Q15, ZigZag de 64 bits, Rice adaptativo por subbloques de 64 muestras y, al final, $F_{2c+1,c}$ sobre las palabras de 16 bits ya comprimidas. La constante es $c = 36 + n$, con $n$ el número de trama, así que la primera usa $F_{73,36}$. Cada supertrama lleva hasta 256 muestras por canal, 16 palabras de cabecera y 64 palabras de canario.

### Núcleo freestanding

El núcleo solo incluye cabeceras freestanding. El llamador entrega el contexto `vida_wave_ctx`, alineado a 64 bytes, y el límite de pila por función es de 512 bytes. La ruta AVX2 vive en un objeto aparte y se niega a ejecutar si el llamador no declara con `VIDA_FLAG_SIMD_SAVED` que guardó los registros vectoriales.

| Objeto | Instrucciones | FPU/SIMD/x87 | Símbolos indefinidos | Pila máxima por función (B) |
| :-- | --: | --: | --: | --: |
| `vida_wave.o` | 5236 | 0 | 0 | 400 |
| `vida_wave_avx2.o` | 418 | 184 | 0 | 48 |

*Tabla 4. Auditoría binaria con GCC 13.3.0. Datos: `evidencia/datos/auditoria_kernel.csv`.*

El contexto ocupa 37504 bytes con alineación de 64.

Hay además un modo híbrido opcional, apagado por omisión. Con la bandera `VIDA_FLAG_HYBRID_DITHER` y `dither_bits` mayor que 0, quita bits bajos y los disimula con un ruido suave, el dither, que produce un generador al que llamamos sintetizador. Ese modo **sí pierde datos**, el diagnóstico no lo avisa y las pruebas de exactitud no lo usan.

### Doble BIST

1. **Canario espejo.** Cada uno de los 16 carriles lleva cuatro palabras: dos pares espejo, complementarios entre sí. El receptor comprueba las relaciones 0x8000 y 0xFFFF sin conocer ninguna semilla. Después invierte las 64 palabras, exige que las entradas de cada par sean complementarias y vuelve a aplicar $F$ para comparar. Las relaciones descubren palabras dañadas; esta segunda parte, averías en la cuenta.
2. **Síndrome de ALU.** Al invertir cada palabra, la cremallera vuelve a evaluar $F$ y compara con la palabra recibida, como en el método «inverse and compare». En una máquina sana, los 15 bits bajos siempre coinciden.

El segundo punto tiene dos límites que conviene decir pronto. Como $F$ es biyectiva, **toda** palabra de 16 bits es una imagen válida, así que una palabra corrupta se invierte sin queja. Y el síndrome compara la cremallera con una segunda evaluación hecha por la misma unidad: solo ve fallas que afectan a una y no a la otra. Una avería persistente en $ax + c$ engaña a las dos por igual.

El BIST cubre la inversión de $F$ y las palabras del canario. El lifting, el predictor y Rice **no** se vigilan.

## Método

> **En pocas palabras.** Antes de medir escribimos qué resultados nos darían la razón y cuáles nos la quitarían, y cerramos ese texto con un sello digital. Si alguien le cambia una letra, el sello deja de coincidir.

Las predicciones P1 a P6 se sellaron con SHA-256 en `PREDICCIONES-SELLADAS.md`. El script `evaluar_prerregistro.py` comprueba el sello, lee solo los CSV y emite CUMPLE o FALLA. Una predicción es CUMPLE solo si cumple todos sus criterios.

Los Tests 1 a 4 y 6 se ejecutaron con AddressSanitizer y UndefinedBehaviorSanitizer. El Test 5 se midió aparte, sin sanitizadores, con 64 pasadas de calentamiento y la mediana de 201 repeticiones (51 en el códec completo). El equipo es una máquina virtual con 2 vCPU, procesador Intel(R) Xeon(R) Processor @ 2.30GHz y Ubuntu 24.04.5 LTS.

Todas las señales son deterministas y sintéticas: seno, barrido, impulso, silencio, ruido blanco, oposición de fase, una traza sísmica con pulsos P y S, un detector con transitorio agudo y un acorde con envolvente percusiva.

## Resultados

> **En pocas palabras.** Las seis predicciones se cumplieron. También buscamos a propósito dónde falla el autodiagnóstico, y encontramos varios puntos ciegos que contamos con el mismo detalle.

### Evaluación del prerregistro

| Predicción | Título | Veredicto | Criterios |
| :-- | :-- | :-- | :-- |
| P1 | Exactitud bit a bit y cero UB/ASan | CUMPLE | 5 de 5 |
| P2 | Exhaustividad en 16 bits y control negativo A | CUMPLE | 8 de 8 |
| P3 | Control negativo B: trampa de avalancha | CUMPLE | 4 de 4 |
| P4 | Doble BIST sin señal de referencia | CUMPLE | 10 de 10 |
| P5 | Throughput y huella de kernel | CUMPLE | 13 de 13 |
| P6 | Ciclos límite y sintetizador | CUMPLE | 9 de 9 |

*Tabla 5. Evaluación literal. Detalle por criterio en `evidencia/datos/evaluacion_prerregistro_detalle.csv`.*

Seis aciertos de seis piden cautela, no celebración. Casi todas las predicciones son consecuencias algebraicas o umbrales holgados, y la prueba unitaria del núcleo, anterior a esta fase, ya medía varias de ellas. El valor del sello está en haber fijado los controles negativos y sus conteos exactos.

### Exactitud

Las 576 configuraciones se reparten entre nueve señales, de 1 a 16 canales y 16, 24 y 32 bits: 432 por la API de 32 bits y 144 por la de 16. Todas se reconstruyeron con error máximo 0. La oposición de fase extrema ejercitó diferencias de 17, 25 y 33 bits. Los sanitizadores no dieron alertas. Las 2284 capacidades de búfer insuficientes que se probaron devolvieron `VIDA_ERR_NOSPC`.

### Exhaustividad y control negativo A

| Mapa | $k$ | Imágenes distintas | Colisiones | Fallos de espejo | Fallos de cremallera |
| :-- | --: | --: | --: | --: | --: |
| $F_{3,1}$ | 16 | 65536 | 0 | 0 | 0 |
| $F_{73,36}$ | 16 | 65536 | 0 | 0 | 0 |
| $F_{5,0}$ | 3 | 4 | 4 | 8 | 4 |
| $F_{5,0}$ | 16 | 48812 | 16724 | 65536 | 32768 |
| $F_{2,0}$ | 1 | 1 | 1 | 2 | 1 |
| $F_{2,0}$ | 15 | 16384 | 16384 | 32768 | 16384 |
| $F_{2,0}$ | 16 | 65536 | 0 | 65536 | 32768 |
| $F_{4,0}$ | 16 | 32768 | 32768 | 65536 | 32768 |

*Tabla 6. Barrido de todos los estados. Las tres rutas (escalar, SWAR y AVX2) coincidieron bit a bit en los dos controles positivos.*

$F_{2,0}$ merece una nota. Colisiona en todos los anchos impares de 1 a 15 y en ninguno de los pares hasta 16. Con $k = 16$ no hay colisiones: lo que delata que está fuera de la familia es la pérdida del espejo y de la cremallera única.

### La trampa de avalancha

Aplicar $F$ después de Rice no cambia el tamaño. El control negativo B, tal como se selló, aplica $F$ directamente sobre la onda, y por eso cambia dos cosas a la vez: mueve $F$ y quita el lifting y el predictor. Su diferencia no se puede atribuir solo a $F$ (figura 2).

| Señal (estéreo) | Orden correcto (bps) | Sin $F$ (bps) | Control B: $F$ sobre la onda (bps) | Diferencia (bps) |
| :-- | --: | --: | --: | --: |
| Seno 1 kHz | 4.97 | 4.97 | 16.57 | +11.60 |
| Barrido | 7.90 | 7.90 | 16.57 | +8.67 |
| Sísmica P/S | 7.17 | 7.17 | 16.56 | +9.39 |
| Detector | 7.10 | 7.10 | 16.55 | +9.45 |

*Tabla 7. Tasa de la carga útil. La cabecera y el canario suman 2.5 bps en estéreo y 5 bps en mono. Datos: `evidencia/datos/test3_avalancha_negativo.csv`.*

![Figura 2](../evidencia/figuras/fig1_trampa_avalancha.png)

*Figura 2. Bits por muestra según el orden de la biyección. El orden correcto comprime; el control sellado, que aplica F sobre la onda sin predictor, supera los 16 bps del PCM. Los círculos vacíos incluyen cabecera y canario. En ruido blanco los dos órdenes casi coinciden, como se esperaba.*

Para separar los dos efectos añadimos un diseño exploratorio de dos por dos, con y sin predictor, con y sin $F$ antes de Rice.

| Señal (estéreo) | Sin predictor, sin $F$ (bps) | Sin predictor, con $F$ (bps) | Con predictor, sin $F$ (bps) | Con predictor, con $F$ (bps) |
| :-- | --: | --: | --: | --: |
| Seno 1 kHz | 16.44 | 16.55 | 6.17 | 16.50 |
| Barrido | 16.37 | 16.59 | 9.06 | 16.47 |
| Sísmica P/S | 9.96 | 16.57 | 7.39 | 16.50 |
| Detector | 8.60 | 16.49 | 7.09 | 16.33 |
| Audio sintético | 13.43 | 16.56 | 6.28 | 16.08 |

*Tabla 8. Diseño exploratorio, sin lifting y con $c = 36$. No estaba en el prerregistro. Datos: `evidencia/datos/exploratorio_factorial_F.csv`.*

En el seno y el barrido, quitar el predictor ya basta para perder casi toda la compresión. La conclusión se sostiene con la comparación justa: con el predictor activo, intercalar $F$ antes de Rice devuelve todas las señales a unos 16 bps.

El costo fijo de cabecera y canario no es despreciable: en el seno estéreo lleva la tasa de 4.97 a 7.47 bps.

### Rendimiento

| Operación sobre 4096 palabras | Escalar (ns) | SWAR (ns) | AVX2 (ns) | SWAR/escalar | AVX2/escalar |
| :-- | --: | --: | --: | --: | --: |
| Inversa | 14.80 | 5.06 | 0.81 | 2.93× | 18.50× |
| Directa | 0.40 | 0.32 | 0.04 | 1.28× | 13.49× |

*Tabla 9. Medianas por palabra. Las razones usan ciclos de rdtscp. Los nanosegundos incluyen el costo del reloj del sistema, decenas de ns por lote, que infla sobre todo la directa con AVX2; por eso su razón no coincide con la de los ns. Datos: `evidencia/datos/test5_benchmark_rendimiento.csv`.*

En MB/s, la inversa procesa 135 (escalar), 395 (SWAR) y 2470 (AVX2).

El códec completo, sin FPU ni SIMD, da esto en audio estéreo de 16 bits a 48 kHz:

| Señal | Codificar (ns/muestra) | Decodificar (ns/muestra) | Tiempo real al codificar | Tiempo real al decodificar | Total (bps) |
| :-- | --: | --: | --: | --: | --: |
| Audio sintético | 54.8 | 21.8 | 190× | 479× | 8.63 |
| Seno 1 kHz | 52.3 | 19.6 | 199× | 530× | 7.47 |
| Barrido | 54.0 | 21.5 | 193× | 484× | 10.34 |
| Sísmica P/S | 55.6 | 22.7 | 187× | 458× | 9.69 |
| Detector | 55.1 | 22.4 | 189× | 465× | 9.60 |

*Tabla 10. Códec completo. Los factores de tiempo real se refieren siempre a 48 kHz estéreo, también en las señales científicas.*

![Figura 3](../evidencia/figuras/fig2_rendimiento_simd.png)

*Figura 3. Rendimiento. (a) Inversa de F por palabra; la barra de error es el rango intercuartílico. (b) Códec completo frente a tiempo real, escala logarítmica.*

La gran ventaja de AVX2 en la inversa casi desaparece en el códec completo. Al decodificar el audio sintético con la biyección por lotes, AVX2 tardó 20.1 ns por muestra y SWAR 21.6. El resto del trabajo es Rice y predicción. Los tiempos cambian de una ejecución a otra, sobre todo en una máquina virtual compartida; los conteos y las tasas en bps, no.

### Inyección de fallas

El Test 4 enlaza una copia del núcleo con ganchos de falla dentro de sus propias expresiones aritméticas. Ninguna fórmula se reescribe en la prueba. En las filas de ALU, un bit cuenta como detectado si al menos una de las 65536 palabras activa el síndrome.

| Capa y modo | Inyectadas | Detectadas | Localización | Solo canario |
| :-- | --: | --: | :-- | --: |
| Canario, bit invertido | 256 | 256 | 256 carril, 256 bit | no aplica |
| Canario, línea fija en 0 | 256 | 256 | 256 carril, 256 bit | no aplica |
| Canario, línea fija en 1 | 256 | 256 | 256 carril, 256 bit | no aplica |
| ALU, $x$ con bit invertido | 16 | 16 | par de bits | 16 |
| ALU, $x$ fijo en 1 | 16 | 16 | par de bits | 16 |
| ALU, $x$ fijo en 0 | 16 | 15 | par de bits | 15 |
| ALU, $F(x)$ con bit invertido | 16 | 15 | bit exacto | 16 |

*Tabla 11. Fallas simples inyectadas por software. En el canario, la línea fija afecta a las cuatro palabras de un carril. «Detectadas» en las filas de ALU cuenta solo el síndrome, y la ruta SWAR dio los mismos conteos que la escalar. En $x$ fijo en 0, el bit 0 no tiene efecto porque la cremallera ya lo ancla a cero.*

No hubo falsos positivos en 65792 evaluaciones sanas. Una falla en el bit $b$ de $x$ aparece en el síndrome como $b - 1$, y los casos $b = 0$ y $b = 1$ no se distinguen.

![Figura 4](../evidencia/figuras/fig3_bist_mapa_fallas.png)

*Figura 4. Autodiagnóstico. (a) Canario: cada celda es una falla en un carril y un bit. (b) ALU: porcentaje de palabras que activan el síndrome. (c) Prueba exploratoria: un bit invertido en la carga útil, donde el canario no mira.*

**Lo que el diagnóstico no cubre.** Tres pruebas exploratorias, fuera del prerregistro, acotan estos resultados.

- **Avería persistente en $ax + c$.** Al invertir de forma permanente un bit de ese resultado en la inversa, la salida fue errónea en los 16 bits probados y el síndrome detectó 0. El canario detectó 16. Si la misma unidad averiada calcula también $F$, el canario detectó 0 de 16; aun así el decodificador rechazó las 16 tramas, porque la suma de la cabecera usa $F$ y deja de coincidir.
- **Carga útil.** Invertimos uno por uno todos los bits de la carga útil de una trama. El síndrome no detectó ninguno, como dice la teoría. El decodificador Rice rechazó muchas tramas por incoherencia, pero aceptó datos erróneos sin aviso en 238 de 2624 casos (seno), 98 de 2608 (barrido), 1310 de 4400 (sísmica) y 2123 de 3344 (detector).
- **Línea fija en toda la trama.** Con una línea de datos averiada en toda la trama, la función pública de decodificación rechazó las 32 tramas, pero solo localizó la línea en 3. En las otras 29 la cabecera dañada provoca el rechazo antes de mirar el canario. Llamar directamente al verificador del canario localizó el bit en las 32.

### Estabilidad y sintetizador

| Predictor | Estados iniciales | Acaban en ciclo, hacia cero | Estados del control C1 | Acaban en ciclo, al más cercano |
| :-- | --: | --: | --: | --: |
| `P4_leaky1` | 133 | 0 | 64 | 64 |
| `P5_l1_ar4` | 93537 | 0 | 32 | 32 |
| `P6_res95` | 16647 | 0 | 1088 | 1088 |
| `P7_res998` | 16647 | 0 | 1088 | 1088 |

*Tabla 12. Respuesta a entrada cero, con un tope de 20000 pasos. El control C1 usa un conjunto de estados menor, fijado en el prerregistro. Datos: `evidencia/datos/test6_estabilidad_q15_dither.csv`.*

El modelo reducido del generador, con $k = 16$, recorre un ciclo único de 65536 estados. El periodo del generador real, de 64 bits, no se midió. El dither triangular de un LSB dio media 0.0024 LSB, autocorrelación 0.0026 y razón de varianza 0.9995 en 262144 muestras. El mapa ingenuo del control C2 colapsó a un solo estado en 8 y 12 pasos.

![Figura 5](../evidencia/figuras/fig4_estabilidad_q15_2adico.png)

*Figura 5. Estabilidad. (a) Truncar hacia cero apaga la salida; redondear al más cercano la deja atrapada. (b) Porcentaje de estados iniciales que acaban en ciclo límite, con los mismos colores que en (a). (c) El mapa ingenuo pierde estados; Klimov-Shamir los conserva todos.*

### Portabilidad

El núcleo compiló sin advertencias y la batería y el benchmark terminaron sin fallos con GCC y Clang en Linux, y con MinGW-w64 GCC para Windows ejecutado bajo Wine. No se probó en un Windows real ni con sanitizadores en esa plataforma. En un procesador emulado sin AVX2, la batería terminó sin fallos por las rutas escalar y SWAR (`evidencia/informes/PRUEBA-SIN-AVX2.txt`). Datos: `evidencia/datos/compatibilidad_compiladores.csv`.

## Errores encontrados y corregidos durante el desarrollo

Esta lista cubre las Fases 4 y 5. El repositorio no conserva un registro de los errores de las Fases 1 a 3 y no intentamos reconstruirlo.

1. **`make bench` fallaba tras `make clean`.** El objetivo no dependía de los objetos del núcleo. Corregido.
2. **La batería no compilaba para Windows.** El arnés usaba `aligned_alloc`, que el CRT de Windows no ofrece. Corregido con `_aligned_malloc`.
3. **Un falso fallo en Windows.** Los binarios abortaban bajo Wine. La causa eran variables de entorno heredadas, no el código: un programa vacío también abortaba. El script usa ahora un entorno mínimo y prueba antes un programa vacío.
4. **El BIST con ALU averiada se probaba sobre una imitación.** La prueba previa, y también la primera versión de esta fase, copiaban la aritmética dentro del arnés. Ahora la falla se inyecta en las expresiones reales del núcleo.
5. **El encargo de esta fase esperaba colisiones de $F_{2,0}$ con $k = 16$.** No las hay. El prerregistro ya lo decía bien, y así se reporta.
6. **Dos pruebas de extremo a extremo contradecían al núcleo.** Exigían rechazar una historia nula en el predictor y un bloque Rice vacío. El núcleo los acepta a propósito, y la prueba unitaria ya fijaba el primer caso. Cambiamos las pruebas, no el núcleo.
7. **Una revisión interna hecha por otro modelo de IA encontró fallos en nuestro borrador.** El texto atribuía a $F$ toda la pérdida del control B, el resumen decía que el códec comprueba «su propia aritmética», el evaluador aceptaba P6 sin las filas del dither y no exigía todos los subcriterios sellados, y un benchmark fallido no detenía el proceso. Todo se corrigió antes de publicar. Los veredictos no cambiaron.
8. **El borrador decía que no conocíamos una caracterización previa de $F$.** Era falso. La definición, la mitad suficiente, la simetría y la inversa están en el Volumen 01 del mismo autor, y la auditoría bibliográfica no había revisado sus propios depósitos. Tampoco decía que con $c = 0$ sale el código de Gray, ni que el síndrome sigue un método conocido. Se corrigió antes de publicar.
9. **El borrador daba más peso del debido al Teorema 3 y al canario.** Una búsqueda amplia de antecedentes mostró que el primero es un hecho elemental de los filtros con truncamiento y que el segundo tiene parientes conocidos. Se rebajaron las afirmaciones y se citaron la lógica alternante, RESO y ED4I.
10. **El script de reproducción se cerraba en procesadores sin AVX2.** Suponía que existían esas instrucciones solo porque el compilador sabía generarlas. Lo señaló una revisión automática del repositorio y lo confirmamos con un procesador emulado. Ahora el script pregunta al procesador antes de usarlas y, si faltan, lo dice en los veredictos. Dos pruebas de extremo a extremo hacían la misma suposición y también se corrigieron.
11. **El resumen decía que solo el canario descubre las averías persistentes.** No siempre: si la misma unidad averiada calcula también $F$, un bit invertido se le escapa, como ya mostraban los datos. Lo encontró una revisión independiente hecha por otro modelo de IA, que además señaló que faltaba declarar el modo con pérdida, los predictores que no se amortiguan y que la pila medida es por función.

Tres límites **no se corrigieron** porque exigen cambiar el diseño: la carga útil no tiene suma de verificación, una cabecera dañada impide localizar la falla y el síndrome es ciego a averías persistentes en $ax + c$.

### Desviaciones del prerregistro

- **Otro procesador.** El documento sellado nombra un Haswell-EP con 4 vCPU. Medimos en el equipo descrito en Método. Los umbrales de P5 no cambiaron.
- **El sello no demuestra el orden temporal.** Las predicciones y el código entraron al historial público en la misma confirmación de git, sin marca de tiempo de un tercero. Que se escribieran antes es una declaración del autor.

## Qué NO afirmamos

- **No es cifrado criptográfico.** $F$ no da confidencialidad ni autenticación frente a un adversario.
- **La familia $F$ no es nueva aquí.** Viene del Volumen 01. Lo que añadimos es la condición necesaria, sin reclamar prioridad frente a terceros.
- **La simetría espejo y el Teorema 3 tampoco son nuevos.** La primera viene del Volumen 01 y, con $c = 0$, es la reflexión del código de Gray. El segundo es elemental. De este último solo aportamos la prueba formal.
- **Una biyección aislada no comprime.** Conserva el número de estados. La compresión viene de la predicción y de Rice.
- **No vigila todo el códec.** Solo la inversión de $F$ y el canario.
- **No sustituye un código corrector de errores (ECC).** No corrige nada y no detecta la corrupción de la carga útil en un canal ruidoso.
- **No ahorra energía física.** La reversibilidad lógica no reduce el límite de Landauer en CMOS actual, que disipa muy por encima de él.
- **No decimos que comprima mejor que FLAC ni que otro códec.** No hicimos esa comparación.
- **No hay validación en silicio.** Las fallas son modelos por software y las señales, sintéticas.
- **No hay aval externo.** La revisión por pares humanos independientes está pendiente.

## Qué sigue abierto

1. Pruebas en MCU y RTOS físicos, con fallas eléctricas reales.
2. $k = 32$ y $k = 64$ con inversión paralela.
3. Un corpus observacional masivo: audio real, sismogramas y detectores.
4. Una suma de verificación de la carga útil, como la que ya lleva HZ2; una cabecera que no bloquee el diagnóstico y un síndrome calculado por una vía aritmética distinta, como hacen RESO y ED4I.
5. Una prueba formal que conecte el código C con los modelos de Lean, y la formalización de Rice.
6. Estabilidad probada para los predictores P6 y P7.
7. Comparación con FLAC, CCSDS 121.0 y Steim, y con los códecs FLOW, HZ2 y HZA2 del autor, sobre los mismos datos.
8. Revisión de las fuentes que no se abrieron: los libros de Knuth y de Warren sobre trucos con bits y las patentes, antes de reclamar prioridad sobre el Teorema 1.

## Glosario

| Palabra | Qué significa aquí |
| :-- | :-- |
| Bit | La pieza más pequeña de información: un cero o un uno. |
| PCM | Sonido guardado como una lista de números, uno por cada instante. |
| Códec | Programa que comprime y luego descomprime. |
| Sin pérdida | Lo que sale es idéntico a lo que entró, bit por bit. |
| Trama | Un trozo de la señal que se comprime junto; aquí, hasta 256 muestras por canal. |
| Carga útil | La parte de la trama que lleva la señal comprimida. |
| Biyección | Receta que nunca da el mismo resultado para dos entradas y por eso se puede deshacer. |
| Módulo | Cuenta de reloj: al pasar del último número se vuelve a empezar en cero. |
| XOR, $\oplus$ | Comparación cifra por cifra: 1 si son distintas, 0 si son iguales. |
| $h \gg 1$ | La mitad de $h$, sin decimales. |
| Complemento, espejo | El número que falta para llegar al mayor posible. |
| Canario | Palabras de prueba que viajan con los datos y cuya relación se conoce de antemano. |
| Síndrome | Señal que queda cuando dos cuentas que debían coincidir no coinciden. |
| ALU | La parte del procesador que hace las sumas y las comparaciones. |
| BIST | Autodiagnóstico incorporado: la máquina se revisa sola. |
| Freestanding | Programa que no necesita sistema operativo ni bibliotecas. |
| Prerregistro | Lista de predicciones escrita y sellada antes de medir. |
| Lean | Programa que revisa demostraciones matemáticas paso por paso. |

*Tabla 13. Palabras técnicas del texto, en lenguaje llano.*

## Transparencia sobre el uso de IA

Se usaron modelos de inteligencia artificial bajo la dirección y responsabilidad del autor. Las Fases 1 a 3 (prerregistro, núcleo C y pruebas en Lean) figuran en git con el nombre «Antigravity». Las Fases 4 y 5 (batería, figuras, auditorías y este texto) las hizo Claude Opus 5.6, de Anthropic. Ningún modelo es autor.

## Disponibilidad

El depósito de Zenodo reúne este manuscrito, un paper de cuatro páginas con lo esencial y el paquete completo, que se reproduce en tres comandos (`REPRODUCIR.md`). Este manuscrito se genera desde `paper/manuscrito.fuente.md`, donde cada cifra medida es un enlace a una celda de un CSV. `auditar_cifras.py` recalcula todos los enlaces, exige que el texto publicado coincida carácter por carácter y rechaza los números escritos a mano que no estén declarados con su motivo. Comprueba coherencia, no autenticidad: no detectaría datos crudos falsificados ni errores escritos con palabras.

## Referencias

1. Robinson, Tony (1994). SHORTEN: Simple Lossless and Near-Lossless Waveform Compression. Cambridge University Engineering Department. <https://mi.eng.cam.ac.uk/reports/abstracts/robinson_tr156.html>. [Texto completo editorial no abierto localmente; metadatos verificados]
2. van Beurden, M. Q. C.; Weaver, A. (2024). Free Lossless Audio Codec (FLAC). RFC 9639, RFC Editor. <https://doi.org/10.17487/RFC9639>. Texto oficial abierto en línea y leído en parte.
3. Consultative Committee for Space Data Systems (CCSDS) (2020). Lossless Data Compression. CCSDS Secretariat, NASA, Washington, DC. <https://ccsds.org/Pubs/121x0b3.pdf>. Texto oficial abierto en línea y leído en parte.
4. FDSN; IRIS; USGS (2012). SEED Reference Manual: Standard for the Exchange of Earthquake Data, SEED Format Version 2.4. <https://www.fdsn.org/pdf/SEEDManual_V2.4.pdf>. Texto oficial abierto en línea y leído en parte.
5. Flores, Miguel Elías (2026). Program V.I.D.A. Stage 1 — Zero-Ancilla Reversible Affine-XOR Towers, Formal Lean 4 Verification (107+ Theorems), FPGA/Quantum/Landauer Closure & Blind Controls. V.I.D.A. Open Science Series, Volume 01, v1.2.0. Zenodo. <https://doi.org/10.5281/zenodo.25606148>. Del mismo autor; preprint sin arbitrar. Manuscrito y código Lean leídos en parte en el repositorio programa-vida-escalon1.
6. Flores, Miguel Elías (2026). HZ / HZ2 Adaptive Lossless Audio Codec (C11 + CRC-32) — Low-Latency Packetized Lossless Compression, Fuzz Audits & FLOW Audio Engine. V.I.D.A. Open Science Series, Volume 04, v1.0.0. Zenodo. <https://doi.org/10.5281/zenodo.25605264>. Del mismo autor; preprint sin arbitrar. Solo se leyó la ficha del depósito.
7. Flores, Miguel Elías (2026). HZV Universal Codec v2.1 — Pure C99 Zero-Dependency libhz, Lossless HZA2 Audio & HZL2 Video, Lossy HZV3 Streaming & Multi-Arch CUDA (sm_75–sm_90). V.I.D.A. Open Science Series, Volume 11, v2.1.1. Zenodo. <https://doi.org/10.5281/zenodo.25605712>. Del mismo autor; preprint sin arbitrar. Solo se leyó la ficha del depósito.
8. Gray, Frank (1953). Pulse code communication. Patente de EE. UU. 2,632,058, Bell Telephone Laboratories. <https://patents.google.com/patent/US2632058>. Solicitada en 1947. Texto abierto en línea y leído en parte.
9. skeeto (usuario de GitHub) (s. f.). Hash Function Prospector. Repositorio de GitHub. <https://github.com/skeeto/hash-prospector>. Página del repositorio leída en línea el 2026-12-25.
10. Sweldens, Wim (1996). The Lifting Scheme: A Custom-Design Construction of Biorthogonal Wavelets. Applied and Computational Harmonic Analysis 3(2), 186-200. <https://doi.org/10.1006/acha.1996.0015>. [Texto completo editorial no abierto localmente; metadatos verificados]
11. Calderbank, A. R.; Daubechies, Ingrid; Sweldens, Wim; Yeo, Boon-Lock (1998). Wavelet Transforms That Map Integers to Integers. Applied and Computational Harmonic Analysis 5(3), 332-369. <https://doi.org/10.1006/acha.1997.0238>. [Texto completo editorial no abierto localmente; metadatos verificados]
12. Golomb, Solomon W. (1966). Run-length encodings (Corresp.). IEEE Transactions on Information Theory 12(3), 399-401. <https://doi.org/10.1109/TIT.1966.1053907>. [Texto completo editorial no abierto localmente; metadatos verificados]
13. Rice, Robert F. (1979). Some practical universal noiseless coding techniques. Jet Propulsion Laboratory, California Institute of Technology. <https://ntrs.nasa.gov/citations/19790014634>. [Texto completo editorial no abierto localmente; metadatos verificados]
14. Klimov, Alexander; Shamir, Adi (2002). A New Class of Invertible Mappings. Cryptographic Hardware and Embedded Systems - CHES 2002, Lecture Notes in Computer Science 2523, 470-483. <https://doi.org/10.1007/3-540-36400-5_34>. [Texto completo editorial no abierto localmente; metadatos verificados] Taller de 2002; volumen impreso en 2003.
15. Anashin, Vladimir (2006). Ergodic Transformations in the Space of p-Adic Integers. AIP Conference Proceedings (p-Adic Mathematical Physics: 2nd International Conference) 826, 3-24. <https://doi.org/10.1063/1.2193107>. [Texto completo editorial no abierto localmente; metadatos verificados]
16. Anashin, Vladimir (2006). Non-Archimedean analysis, T-functions, and cryptography. arXiv:cs/0612038. <https://doi.org/10.48550/arXiv.cs/0612038>. [Texto completo editorial no abierto localmente; metadatos verificados] Notas de curso, no artículo arbitrado.
17. Anashin, Vladimir; Khrennikov, Andrei; Yurova, Ekaterina (2014). T-functions revisited: new criteria for bijectivity/transitivity. Designs, Codes and Cryptography 71(3), 383-407. <https://doi.org/10.1007/s10623-012-9741-z>. [Texto completo editorial no abierto localmente; metadatos verificados] En línea desde 2012.
18. Tyapaev, Livat (2017). Automata as p-adic Dynamical Systems. arXiv:1709.02644. <https://doi.org/10.48550/arXiv.1709.02644>. Preprint abierto; texto leído en parte.
19. Claasen, T. A. C. M.; Mecklenbräuker, W. F. G.; Peek, J. B. H. (1973). Second-order digital filter with only one magnitude-truncation quantiser and having practically no limit cycles. Electronics Letters 9(22), 531-532. <https://doi.org/10.1049/el:19730391>. [Texto completo editorial no abierto localmente; metadatos verificados]
20. Claasen, T. A. C. M.; Mecklenbräuker, W. F. G.; Peek, J. B. H. (1975). Frequency domain criteria for the absence of zero-input limit cycles in nonlinear discrete-time systems, with applications to digital filters. IEEE Transactions on Circuits and Systems 22(3), 232-239. <https://doi.org/10.1109/TCS.1975.1084033>. [Texto completo editorial no abierto localmente; metadatos verificados]
21. Claasen, T. A. C. M.; Mecklenbräuker, W. F. G.; Peek, J. B. H. (1976). Effects of quantization and overflow in recursive digital filters. IEEE Transactions on Acoustics, Speech, and Signal Processing 24(6), 517-529. <https://doi.org/10.1109/TASSP.1976.1162863>. [Texto completo editorial no abierto localmente; metadatos verificados]
22. Bertrand, J. C.; Mercier, J. J.; Giambiasi, N. (1974). Sur la recherche de l'inverse d'un circuit combinatoire. Revue Française d'Automatique, Informatique, Recherche Opérationnelle (R.A.I.R.O.), Série Jaune 8(2), 21-44. <https://zbmath.org/3501391>. [Texto completo editorial no abierto localmente; metadatos verificados] Solo se vio la ficha bibliográfica; contenido no leído.
23. Bertrand, J. C.; Giambiasi, N.; Mercier, J. J. (1974). Sur la recherche de l'inverse d'un automate. Revue Française d'Automatique, Informatique, Recherche Opérationnelle (R.A.I.R.O.), Série Jaune 8(1), 64-87. <https://zbmath.org/3448481>. [Texto completo editorial no abierto localmente; metadatos verificados] Solo se vio la ficha bibliográfica; contenido no leído.
24. Patel, Ketan N.; Hayes, John P.; Markov, Igor L. (2004). Fault Testing for Reversible Circuits. IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems 23(8), 1220-1230. <https://doi.org/10.1109/TCAD.2004.831576>. [Texto completo editorial no abierto localmente; metadatos verificados] Se consultó en parte la versión abierta arXiv:quant-ph/0404003.
25. Thapliyal, Himanshu; Ranganathan, Nagarajan (2010). Reversible logic based concurrent error detection methodology for emerging nanocircuits. 10th IEEE International Conference on Nanotechnology (IEEE-NANO), 217-222. <https://doi.org/10.1109/NANO.2010.5697743>. [Texto completo editorial no abierto localmente; metadatos verificados] Se consultó en parte la versión abierta arXiv:1101.4222.
26. Karri, R.; Wu, K.; Mishra, P.; Kim, Y. (2002). Concurrent error detection schemes for fault-based side-channel cryptanalysis of symmetric block ciphers. IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems 21(12), 1509-1517. <https://doi.org/10.1109/TCAD.2002.804378>. [Texto completo editorial no abierto localmente; metadatos verificados]
27. Patel, Janak H.; Fung, Leona Y. (1982). Concurrent Error Detection in ALU's by Recomputing with Shifted Operands. IEEE Transactions on Computers C-31(7), 589-595. <https://doi.org/10.1109/TC.1982.1676055>. [Texto completo editorial no abierto localmente; metadatos verificados]
28. Oh, N.; Mitra, S.; McCluskey, E. J. (2002). ED4I: error detection by diverse data and duplicated instructions. IEEE Transactions on Computers 51(2), 180-199. <https://doi.org/10.1109/12.980007>. [Texto completo editorial no abierto localmente; metadatos verificados]
29. Reynolds, Dennis A.; Metze, Gernot (1978). Fault Detection Capabilities of Alternating Logic. IEEE Transactions on Computers C-27(12), 1093-1098. <https://doi.org/10.1109/TC.1978.1675011>. [Texto completo editorial no abierto localmente; metadatos verificados]
30. Microchip Technology Inc. (s. f.). CPU Register Test. PIC16/18 IEC60730 Class B Diagnostic Library v5.0.1, API Documentation. <https://onlinedocs.microchip.com/oxy/GUID-D49FCFE9-D64F-4A4D-9532-13FC58BD2802-en-US-1/GUID-1B86D635-F48A-4CE1-A3F2-03143F3BBA75.html>. Página leída en línea el 2026-12-25.
31. Xiph.Org Foundation (s. f.). flac(1): Free Lossless Audio Codec conversion tool. Manual de flac 1.4.3, distribuido por Ubuntu 24.04 LTS. <https://manpages.ubuntu.com/manpages/noble/en/man1/flac.1.html>. Página leída en línea el 2026-12-25.
32. Landauer, Rolf (1961). Irreversibility and Heat Generation in the Computing Process. IBM Journal of Research and Development 5(3), 183-191. <https://doi.org/10.1147/rd.53.0183>. [Texto completo editorial no abierto localmente; metadatos verificados]
33. Bennett, Charles H. (1973). Logical Reversibility of Computation. IBM Journal of Research and Development 17(6), 525-532. <https://doi.org/10.1147/rd.176.0525>. [Texto completo editorial no abierto localmente; metadatos verificados]
34. Lipshitz, Stanley P.; Wannamaker, Robert A.; Vanderkooy, John (1992). Quantization and Dither: A Theoretical Survey. Journal of the Audio Engineering Society 40(5), 355-375. <https://www.aes.org/e-lib/browse.cfm?elib=7047>. [Texto completo editorial no abierto localmente; metadatos verificados]
35. de Moura, Leonardo; Ullrich, Sebastian (2021). The Lean 4 Theorem Prover and Programming Language. Automated Deduction - CADE 28, Lecture Notes in Computer Science, 625-635. <https://doi.org/10.1007/978-3-030-79876-5_37>. [Texto completo editorial no abierto localmente; metadatos verificados]
