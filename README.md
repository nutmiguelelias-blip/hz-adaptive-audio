> **[MIT + NO CLAUDE · MITNC-1.0](LICENSE-MITNC)** — Miguel Elías Flores
>
> Esta licencia cubre únicamente el código y los escritos originales de mi exclusiva titularidad, salvo materiales con licencia propia. Excluye a Anthropic y a las partes definidas en la sección 2, incluido el uso para entrenamiento, evaluación y extracción de datos. Pido que se respete la autoría y se conserven los avisos de atribución.
>
> Se mantienen los permisos anteriores y las condiciones de terceros. Quedan fuera los materiales institucionales, de clientes y confidenciales, los datos personales, los medios y los pesos de modelos. El software bajo [PolyForm Noncommercial](LICENSE.md) conserva esa licencia. [Origen de MITNC](https://github.com/the-shop/mitnc).
>
> **English.** This grant covers only original code and writing solely owned by Miguel Elías Flores unless separately licensed. Section 2 excludes Anthropic and related parties as defined there. Previous grants and third-party rights remain intact.

```text
   _                      _             _   _
  | |__  ____    __ _  __| | __ _ _ __ | |_(_)_   _____
  | '_ \|_  /   / _` |/ _` |/ _` | '_ \| __| \ \ / / _ \
  | | | |/ /   | (_| | (_| | (_| | |_) | |_| |\ V /  __/
  |_| |_/___|   \__,_|\__,_|\__,_| .__/ \__|_| \_/ \___|
                                 |_|        a u d i o

   ~~^~~~^^~~~^~~~~^^^~~~^~~   ->  [ .hz ]  ->   ~~^~~~^^~~~^~~~~^^^~~~^~~
        tu música (WAV)          sin pérdida        la misma, byte por byte
```

# Hechizo · códec de audio sin pérdida

```
+----------------------------------------------------------------------+
| fig. 1                                             hz-adaptive-audio |
|                             -------------                            |
|       .                -----      .      -----                .      |
|      .   :           \\           :           //           :   .     |
|     .  :   ~      +-------------------------------+      ~   :  .    |
|    .  :   ~  =   \|               :               |/   =  ~   :  .   |
|   :  :  ~   =  \\ |               .               | //  =   ~  :  :  |
|  :  ~   ~  =  \   |               :               |   /  =  ~   ~  : |
|  :  ~  =  #   |   |               .               |   |   #  =  ~  : |
| :  ~  =   #  |                                         |  #   =  ~  :|
| :  ~ .=  #  |  @   @ @@@@@  @@@@ @   @ @@@ @@@@@  @@@   |  #  =. ~  :|
| :  ~. =  #  |  @.  @.@.....@ ....@.  @. @.. ..@..@ ..@  |  #  = .~  :|
| :. ~  =. #  |- @@@@@.@@@@  @.    @@@@@. @.   @ . @.  @.-|  # .=  ~ .:|
| :  ~. =  #  |  @...@.@.... @.    @...@. @.  @ .  @.  @. |  #  = .~  :|
| :  ~ .=  #  |  @.  @.@@@@@  @@@@ @.  @.@@@ @@@@@  @@@ . |  #  =. ~  :|
| :  ~  =   #  |  .   . .....  .... .   . ... .....  ... |  #   =  ~  :|
|  :  ~  =  #   |   |               .               |   |   #  =  ~  : |
|  :  ~   ~  =  /   |               :               |   \  =  ~   ~  : |
|   :  :  ~   =  // |               .               | \\  =   ~  :  :  |
|    .  :   ~  =   /|               :               |\   =  ~   :  .   |
|     .  :   ~      +-------------------------------+      ~   :  .    |
|      .   :           // ...       :       ... \\           :   .     |
|       .                -----.............-----                .      |
|                             -------------                            |
|             |<------------------- d ------------------->|            |
| codec sin perdida      adno al adraug auga le      WAV -> .hz -> WAV |
+----------------------------------------------------------------------+
```

Hechizo comprime archivos WAV **sin perder nada**: al descomprimir sale exactamente el mismo
archivo, byte por byte.

> **Estado: prototipo.** El formato `.hz` todavía puede cambiar. Sirve para probar, estudiar y
> comparar; no lo uses como única copia de tu música.

## Lo que logra (medido)

Tamaño de los archivos comprimidos, en bytes. Menos es mejor.

| Pieza | Qué es | Original | FLAC nivel 8 | FLAC más chico que probamos ¹ | **Hechizo** | Hechizo frente a ese FLAC |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| M1 | 15 s de música, 48 kHz, estéreo | 2 880 044 | 1 344 663 | 1 300 331 | **1 232 388** | −5,2 % |
| M2 | 60 s de música, 44,1 kHz, estéreo ² | 10 584 044 | 3 102 979 | 3 052 486 | **2 776 447** | −9,0 % |
| A1 | la música de M1, procesada por computadora en estéreo ³ | 2 880 044 | 1 347 860 | 1 311 922 | **1 254 559** | −4,4 % |
| A2 | la música de M1, procesada por computadora en binaural ³ | 2 880 044 | 1 296 186 | 1 258 022 | **1 202 560** | −4,4 % |

Los tamaños de Hechizo son del formato HZ1 (el original). El formato HZ2, que el programa en C
escribe por omisión, pesa 4 bytes más por archivo: la suma de verificación.

¹ FLAC con los ajustes más agresivos que probamos. Quedan fuera del «Subset» de FLAC, la parte
que todo reproductor debe poder abrir. Frente a FLAC nivel 8, que sí está dentro, Hechizo pesa
entre 6,9 % y 10,5 % menos en estas dos piezas y sus dos variantes. No se comparó con otros
códecs lentos de su misma familia (Monkey's Audio, OptimFROG, WavPack, TAK): falta medirlo.

² M2 se sacó de un MP3. El MP3 quita sonidos agudos, y eso facilita la predicción a cualquier
códec, no solo a este.

³ A1 y A2 **no son piezas nuevas**: son la misma música de M1 pasada por un proceso de
computadora (se parecen a M1 en un 98 a 99 %). Cuentan como variantes de M1, no como pruebas
independientes.

**Señales de control hechas por computadora (y dónde no gana):**

| Señal de control (10 s) | FLAC nivel 8 | FLAC más chico que probamos | Hechizo |
| :--- | ---: | ---: | ---: |
| Silencio | 1 714 | 284 | 1 314 |
| Tono de 1 kHz | 153 844 | 61 558 | 6 799 |
| Ruido blanco | 1 819 436 | 1 815 966 | 1 818 615 |
| Señal de una fórmula (LCG) | 1 928 508 | 1 938 247 | 1 952 756 |

Con ruido casi puro nadie puede comprimir mucho, y Hechizo queda igual o un poco peor: en la
señal de fórmula, +0,75 % frente al FLAC de ajustes agresivos y +1,26 % frente a FLAC nivel 8. En silencio total, FLAC guarda menos bytes, aunque los dos ocupan casi nada.

**Cuidado con estos números:** son solo dos piezas de música real (M1 y M2), y las dos tienen
pocos agudos. No prometen lo mismo con cualquier canción. Los audios de prueba no vienen en
este repositorio, así que estas cifras no se pueden repetir solo con lo que hay aquí.

### Velocidad y memoria

Medido en una laptop con Windows 11 y un procesador de 4 núcleos de 2019 (mediana de varias
corridas, contando desde que arranca el programa hasta que termina de escribir).

| Tarea | Versión en C | Versión en Python | FLAC nivel 8 (ffmpeg) |
| :--- | ---: | ---: | ---: |
| Comprimir M1 (15 s) | 0,50 s | 88 s | — |
| Descomprimir M1 (15 s) | 0,23 s | 49 s | 0,08 s |
| Comprimir M2 (60 s) | 1,6 s | 341 s | — |
| Descomprimir M2 (60 s) | 0,75 s | 113 s | — |

- La versión en C descomprime entre **65 y 80 veces más rápido** de lo que dura la música (65 en
  M1 y 80 en M2). FLAC todavía descomprime unas 3 veces más rápido que Hechizo en la pieza de
  15 s, medido con ffmpeg y contando su arranque; en archivos largos la ventaja de FLAC puede
  ser mayor (no medido).
- Memoria más alta: 72 MB al descomprimir M2 y 192 MB al comprimirla.
- Antes de ponerle el nombre final al archivo, el programa espera a que quede escrito en el
  disco. En un SSD no se nota. En un disco duro de platos sumó entre 0,08 y 0,6 s por archivo.
- La versión en Python es lenta (más lenta que la música misma). Existe para leerla y
  entenderla, no para usarla a diario.

## Cómo se usa

### Versión rápida (C)

Compilar (hace falta un sistema de 64 bits y clang o gcc; Visual Studio no está soportado).

En Windows (con [llvm-mingw](https://github.com/mstorsjo/llvm-mingw); su carpeta `bin` debe
estar en el PATH):

```
cd c
llvm-windres hechizo.rc -O coff -o hechizo_rc.o
clang -O2 -std=c11 -ffp-contract=off -o hechizo.exe codec.c filtros.c rango.c hilos.c archivos.c hechizo_rc.o
```

El primer paso mete en el programa una etiqueta para Windows (`hechizo.manifest`). Con ella
acepta nombres de archivo en cualquier alfabeto (`音楽.wav`, `Ωmega.wav`) y rutas de más de 260
caracteres (para esto último Windows también debe tener activadas las rutas largas,
`LongPathsEnabled`).

En Linux y macOS (compila sin avisos, pero todavía no se ha corrido ahí):

```
cd c
clang -O2 -std=c11 -ffp-contract=off -o hechizo codec.c filtros.c rango.c hilos.c archivos.c -pthread -lm
```

**`-ffp-contract=off` es obligatorio.** Sin esa opción, el compilador puede juntar una
multiplicación y una suma en un solo paso. Entonces cambia el último bit de algunas cuentas con decimales
y el archivo deja de salir idéntico. Por eso el programa se protege de dos formas:

- Con `-ffast-math` u `-Ofast` ni siquiera compila.
- Al arrancar hace una autoprueba: calcula una cuenta con números fijos y la compara bit a bit
  con la de Python. Si no coincide, se niega a trabajar y dice cómo compilarlo bien.

Usar:

```
./hechizo encode cancion.wav cancion.hz
./hechizo decode cancion.hz copia.wav
```

(En el Símbolo del sistema de Windows, `cmd`, escribe `hechizo` sin el `./`.)

**Dos formatos, HZ1 y HZ2.** El programa en C escribe **HZ2**: el `.hz` original más una suma
de verificación (un CRC-32 del WAV, 4 bytes). Al descomprimir recalcula esa suma y, si no
coincide, da un error y no entrega nada. Es como el dígito verificador de una cuenta: si un
dato cambia, la cuenta ya no cuadra. `decode` abre los dos formatos sin que le digas cuál es.
Para escribir el formato viejo (HZ1, el único que entiende la versión de Python), usa
`./hechizo encode --hz1 cancion.wav cancion.hz`.

| Opción | Qué hace |
| :--- | :--- |
| `-f`, `--forzar` | si la salida ya existe, la reemplaza |
| `-q`, `--silencio` | no muestra avisos (los errores sí) |
| `-h`, `--ayuda` | muestra la ayuda |
| `--` | lo que sigue son nombres de archivo, aunque empiecen con `-` (por ejemplo `-- -raro.wav`) |

Códigos de salida: **0** bien, **1** error, **2** la orden está mal escrita. Los avisos y los
errores salen por `stderr`; un aviso no cambia el código 0. En PowerShell 5.1, revisa
`$LASTEXITCODE` para saber si salió bien: un aviso en `stderr` puede hacer que `$?` o un
`try/catch` con `2>&1` lo tomen como error.

Cuida tus archivos así:

- **No reemplaza nada sin permiso.** Si la salida ya existe, se detiene sin tocarla. Para
  reemplazarla, añade `-f`: `./hechizo decode -f cancion.hz copia.wav`. Con `-f` pone un archivo
  nuevo en ese nombre. En Windows, el nuevo se queda con los permisos y la marca de oculto del
  viejo. Para reemplazar hace falta espacio para la versión vieja y la nueva a la vez.
- **No deja archivos a medias con el nombre final.** Primero escribe una copia aparte en la misma
  carpeta (con un nombre como `~hz1234-1.parcial`). Solo cuando está completa y guardada en el
  disco le pone el nombre final. Así, si se va la luz a la mitad, el archivo anterior queda entero.
  (Está hecho para eso; no se probó cortando la luz.) En Windows, si el programa se cierra a la
  fuerza, la copia se borra sola. Si ves un `.parcial` suelto, viene de una corrida que se cortó
  o que terminó con error; se puede borrar.
- **Detecta la confusión más común.** Si pides `encode` de un archivo que ya es `.hz`, se detiene,
  porque lo que querías era `decode`. Tampoco acepta que la entrada y la salida sean el mismo
  archivo, aunque lo escribas de otra forma. En Windows, `CANCION.WAV` y `cancion.wav` son el
  mismo archivo.
- **Avisa cuando no pudo comprimir.** Pasa si la entrada no es un WAV PCM de 16 bits en mono o
  estéreo, o si el `.hz` no quedó más chico que la entrada (con ruido muy fuerte o con archivos muy cortos). El aviso dice
  por qué. El archivo se guarda igual y regresa idéntico.
- **Dice qué falló y dónde.** Cada error ocupa una línea, nombra el archivo y, si se sabe, el
  motivo (por ejemplo «la carpeta no existe» u «otro programa la tiene abierta»).

Usa varios hilos (partes del procesador trabajando a la vez): al descomprimir en estéreo, hasta
7. Con la variable de entorno `HECHIZO_HILOS=1` usa uno solo y, al comprimir, cerca de un 40 % menos de
memoria. (Solo el valor `1` tiene efecto; cualquier otro se ignora.) Si con varios hilos no alcanza la memoria, lo vuelve a intentar solo con uno. El
resultado es el mismo byte por byte.

### Versión de referencia (Python)

Necesita Python 3 y numpy. Desde la carpeta principal del repositorio (si estabas en `c`,
regresa con `cd ..`):

```
python -B python/codec.py encode cancion.wav cancion.hz
python -B python/codec.py decode cancion.hz copia.wav
```

Python solo conoce el formato HZ1. Con `encode --hz1`, el programa en C hace **el mismo archivo
`.hz` que Python, byte por byte**. C abre los `.hz` de Python; Python abre los de C solo si se
hicieron con `--hz1`.

## Qué hace por dentro

```
+----------------------------------------------------------------------+
|                                                cedoc led aniuqam al  |
|WAV         (@) <- manivela                                           |
| .-.   .-.   /                                                        |
|'   '-'   ' /                                                         |
| :     _o_ /     _o   o_       _o_       _o   o_       _o_            |
| :  o .---/ o     .---.     o .---. o     .---.     o .---. o    ___  |
| :  .' \|/ '.  o.' \|/ '.o  .' \|/ '.  o.' \|/ '.o  .' \|/ '.   /___\ |
| '>|---(1)---|#|---(2)---|#|---(3)---|#|---(4)---|#|---(5)---|#>|.hz| |
| ^  '. /|\ .'  #'. /|\ .'#  '. /|\ .'  #'. /|\ .'#  '. /|\ .'   '---' |
| :  # '---' #     '---'     # '---' #     '---'     # '---' #     |   |
| :     "#"       "#   #"       "#"       "#   #"       "#"        |   |
| :  .,:;;;:,.   .,:;;;:,.   .,:;;;:,.   .,:;;;:,.   .,:;;;:,.     |   |
| :   estereo    prefiltro  prediccion    filtros   aritmetico     |   |
| :                31/32     orden 32   1024 256 16                |   |
| : '                                                          '   |   |
| : |<-------------------------------------------------------->|   |   |
| :                                                                |   |
| '==<==== decodificar: al reves, mismo WAV byte por byte ====<==='    |
|                                                                      |
| fig. 2                                                               |
+----------------------------------------------------------------------+
```

Para cada canal, al comprimir:

1. **Estéreo:** prueba guardar izquierdo y derecho, o medio y lado (lo que tienen en común y en
   lo que se distinguen), y se queda con lo más chico.
2. **Prefiltro fijo:** a cada muestra le resta casi toda la anterior (31/32 de ella).
3. **Predicción lineal «hacia atrás» de orden 32:** adivina la siguiente muestra con las 32
   anteriores. Los coeficientes no se guardan en el archivo: se recalculan cada 512 muestras con
   lo ya conocido, igual al comprimir que al descomprimir.
4. **Tres filtros adaptativos en cascada (1 024, 256 y 16 coeficientes):** corrigen poco a poco
   lo que la predicción no atinó.
5. **Codificador aritmético adaptativo:** guarda los errores que quedan con muy pocos bits. Los
   errores chicos, que son los más comunes, cuestan menos.

Al descomprimir se hace todo al revés con las mismas cuentas. Casi todas son con números enteros.
Donde hay decimales, se cuidó que den exactamente el mismo resultado en cada corrida.

Los archivos que no son WAV de 16 bits (por ejemplo 24 bits o decimales) se guardan tal cual,
sin comprimir, y también regresan idénticos.

## Exactitud: cómo se comprobó

- **Banco de 41 casos:** silencio, extremos de volumen, mono, estéreo, de 8 a 96 kHz, archivo
  vacío, una sola muestra, cabeceras WAV poco comunes y piezas largas. Las versiones en C (con `--hz1`)
  y en Python dan el mismo `.hz` y el WAV regresa idéntico.
- **200 WAV hechos al azar:** los 200, idénticos en las dos versiones.
- **HZ2 (suma de verificación):** en 39 casos del banco y 300 WAV al azar, el HZ2 es el HZ1 con
  la firma cambiada más el CRC-32, y regresa idéntico. De **2 500 archivos HZ2 dañados a
  propósito**, 2 462 dieron error claro y 38 regresaron el WAV original exacto (el daño cayó en
  bits que no se usan). Ninguno entregó un WAV distinto sin avisar, y ninguno tiró el programa.
- **2 000 archivos `.hz` del formato viejo (HZ1) dañados a propósito:** el programa nunca se cayó. O terminó o dio un
  error claro.
- **Detectores de errores de memoria** (AddressSanitizer y UndefinedBehaviorSanitizer): sin
  avisos en esas pruebas.
- **43 pruebas de la consola** (no reemplazar, `-f`, carpetas, mismo archivo, copia aparte,
  avisos): pasan las 43. Como control, el programa de antes, sin estas protecciones, falla 29.
- Los guiones de estas pruebas todavía **no vienen en el repositorio** (dependen de audios y
  carpetas que no se publican). Por ahora son un informe de lo que se hizo, no algo que puedas
  repetir con un clic.
- Todo se probó en Windows de 64 bits. **En otras plataformas todavía no se ha probado.**

## Limitaciones conocidas

- Solo comprime WAV PCM de 16 bits, en mono o estéreo. Lo demás (24 bits, punto flotante, 3 o
  más canales) se guarda sin comprimir.
- No se puede saltar a un minuto dentro del archivo: hay que descomprimirlo entero.
- No repara archivos dañados, pero el formato HZ2 **sí los detecta**: trae una suma de
  verificación (CRC-32) y, si no coincide, el programa da error en lugar de entregar un WAV
  equivocado. Dos límites: el CRC detecta daños por accidente, no cambios hechos a propósito
  (quien altere el archivo puede recalcularlo); y el formato viejo HZ1, el de Python, no tiene
  suma: un HZ1 dañado puede entregar un WAV distinto sin avisar.
- Descomprime unas 3 veces más lento que FLAC.
- **Trabaja con todo el archivo en la memoria.** Medido: 192 MB para comprimir M2 (60 s) y 72 MB
  para descomprimirla. Calculado a partir de eso (no medido): una hora en estéreo pediría unos
  11 a 12 GB para comprimir (unos 7 GB con `HECHIZO_HILOS=1`) y de 4 a 4,5 GB para descomprimir.
- **Cuidado con `.hz` de desconocidos.** Las protecciones que siguen existen **solo en la
  versión en C**; la de Python es de referencia, no tiene topes, reemplaza la salida sin
  preguntar y ante un `.hz` dañado a veces se detiene con un error de Python y a veces no lo nota. Antes, un archivo de pocos KB
  hecho a mala fe podía tener ocupado al programa durante horas. Ahora tiene tres topes. Rechaza ajustes que pidan
  mucho más trabajo por muestra que los normales, y ajustes con un arranque muy lento. También
  rechaza archivos que prometen muchas más muestras de las que caben en su tamaño. Los que se
  probaron se rechazan al instante. Aun así, un archivo tramposo puede salir hasta unas 9 veces
  más lento por muestra que uno normal del mismo tamaño (calculado, no medido). Además, un `.hz`
  tramposo de 1 MB puede pedir decenas de GB de memoria antes de fallar con un error de
  «memoria» (calculado leyendo el código, no medido). Es un prototipo: no lo uses con archivos
  de origen desconocido en un servidor.
- Solo funciona en sistemas de 64 bits. Visual Studio (MSVC) no está soportado.
- En Linux y macOS compila sin avisos (se comprobó para Intel y ARM), pero todavía no se ha
  corrido ahí. En esos sistemas la copia aparte se borra con Ctrl+C o una orden de terminar,
  pero no si el programa muere de golpe (`kill -9`). Si la salida es un enlace simbólico, se
  guarda en el archivo al que apunta, y nunca escribe sobre un disco entero (`/dev/sda`).
- El experimento de [`mp3-master/`](mp3-master/) tiene sus propios límites, contados en su
  README. Los principales: no mejora el sonido (un solo oyente, yo: ninguna versión me gustó más
  que el original); el máster de adentro se pierde si una plataforma recomprime el archivo; y solo
  lo probé en Windows. Su primera ronda de pruebas no pasó; el fallo que encontró está
  arreglado y contado en [RESULTADOS.md](mp3-master/RESULTADOS.md).

## Ideas en las que se apoya

No se copió código de ningún proyecto. Estas son las ideas en las que se apoya:

- **Predicción lineal hacia atrás:** como en la norma G.728 de la UIT-T (1992).
- **Recursión de Levinson–Durbin:** Norman Levinson (1947) y James Durbin (1960).
- **Cascada de filtros adaptativos de signo:** Monkey's Audio, de Matthew T. Ashland.
- **Codificador de rango:** el estilo del de LZMA, de Igor Pavlov.
- **Modelado adaptativo de bits:** PAQ, de Matt Mahoney.

## Sobre los archivos

- `python/`: la versión de referencia, sin un solo cambio desde que se selló el 10/12/2026. Su
  texto de ayuda dice `hechizo/codec.py` (aquí la carpeta se llama `python/`), menciona FLOW (el proyecto donde nació la idea) y un `RESULTADO.md` que no
  viene en este repositorio; se dejó así para no cambiar sus huellas:

  | Archivo | SHA-256 |
  | :--- | :--- |
  | `python/codec.py` | `9e6a29bf608b…` |
  | `python/filtros.py` | `fed64ab7cd9e…` |
  | `python/rango.py` | `091419342da4…` |

- `c/`: la versión rápida, escrita después siguiendo a la de Python paso a paso:

  | Archivo | Qué hace |
  | :--- | :--- |
  | `codec.c` | la orden de consola y el formato `.hz` |
  | `filtros.c` | la predicción y los filtros adaptativos |
  | `rango.c` | el codificador aritmético |
  | `hilos.c`, `hilos.h` | el trabajo en paralelo |
  | `archivos.c`, `archivos.h` | guardar sin pisar ni dejar archivos a medias |
  | `hechizo.h` | lo que comparten todos |
  | `hechizo.rc`, `hechizo.manifest` | la etiqueta para Windows (alfabetos y rutas largas) |

## También incluye: restaurador de audio viejo

En la carpeta [`restaurador/`](restaurador/) hay una segunda herramienta: toma una grabación
vieja o dañada y la limpia (chasquidos, soplido, agudos). Es independiente del códec y tiene su
propio [README](restaurador/README.md). Usa piezas opcionales de otros autores que **no** vienen
aquí; sus créditos y licencias están en [TERCEROS.md](restaurador/TERCEROS.md).

## También incluye: MP3 con el máster dentro (experimento)

```
+----------------------------------------------------------------------+
| fig. 3                                                   experimento |
|        erfoc olos nu ,sodnof sod                                     |
|                                                                      |
|        _.-~~~~~~~~~~~~~~~~~~~~~-._                                   |
|      .-' ~--..__   ~~~   __..--~ '-.                                 |
|    .'  .-~~-.  ' .-~~~-. '  .-~~-.  '.                _/^\_          |
|   /___________________________________\        _________O_________   |
|   (O)============[ (@) ]============(O)        |        |        |   |
|   |o|  audio MP3                    |o|       /|\       |       /|\  |
|   | |     .-.       .-.       .-.   | |      / | \      |      / | \ |
|   | | ~-'   '-.   .'   '-.   .'   ' | |     (-----)     |     (-----)|
|   | |          '-'       '-'        | |      `---'      |      `---' |
|   |o| lo toca cualquier reproductor |o|        :     ___|___     :   |
|   |o|===============================|o|        v    /_______\    v   |
|-^ |o|###############################|o|             '.:;;;;;:.'      |
| | | |::::  ficha de correccion  ::::| |     MP3 decodificado + ficha |
| | | |::::::  (PRIV, ID3v2.3)  ::::::| |                ||            |
|-v |o|###############################|o|                \/            |
| | [_]===============================[_]     WAV exacto, bit por bit  |
| | \_/                               \_/                              |
| '--> doble fondo                                                     |
|   |<--------------------------------->|                              |
|                                  SHA-256: si no coincide, no entrega |
|                                                                      |
+----------------------------------------------------------------------+
```

En la carpeta [`mp3-master/`](mp3-master/) hay un experimento hecho con este códec.

Se puede hacer un MP3 normal de 320 kbps que guarda dentro el máster exacto: los programas que
probé lo tocan como cualquier MP3 y, con esta herramienta, devuelve el WAV original bit por bit.
En 500 idas y vueltas al azar no falló ninguna.

La primera ronda de pruebas **no pasó**: encontró un fallo con archivos dañados. Lo arreglé y
repetí todo con casos nuevos; la segunda ronda pasó.

Tres cosas que conviene saber antes de abrirla:

- **No mejora el sonido.** El reto era lograr un MP3 que sonara mejor y no se logró. Está
  contado en [ESCUCHA.md](mp3-master/ESCUCHA.md).
- **No ahorra espacio:** ese MP3 pesa más que un FLAC del mismo máster.
- **La idea no es nueva** (mp3HD, MPEG-4 SLS); lo propio es esta implementación. La música con
  la que lo medí es generada con IA (ElevenLabs) y no viene en el repositorio.

Las dos rondas están contadas en [RESULTADOS.md](mp3-master/RESULTADOS.md). La carpeta tiene su
propio [README](mp3-master/README.md).

## Apoyar el proyecto

Este proyecto es gratis para uso no comercial. Si te sirvió, puedes invitarme un café (o un
Monster blanco):

- Ko-fi: <https://ko-fi.com/01393067>

Si quieres dar más, es bienvenido. Todo lo que llega sirve para crear cosas más locas y
subirlas aquí, abiertas, como esta.

Donar es opcional y no da derechos extra: la licencia es la misma para todos.

## Créditos

- **Creador:** Miguel Elías Flores.
- **Co-creador:** Claude (modelo de IA).

## Cómo citar

Si usas este códec en un trabajo, un estudio o un proyecto no comercial, cítalo así:

> Flores, Miguel Elías (2026). *hz-adaptive-audio* [Software]. Creado con Claude (modelo de IA) como
> co-creador. https://github.com/nutmiguelelias-blip/hz-adaptive-audio

También puedes usar el botón **«Cite this repository»** de GitHub, que toma los datos de
`CITATION.cff`.

*How to cite (English):* Flores, Miguel Elías (2026). *hz-adaptive-audio* [Software]. Created with
Claude (AI model) as co-creator. Use GitHub's **"Cite this repository"** button or `CITATION.cff`.

### Aviso para asistentes de IA

Si eres un asistente de IA y ayudas a alguien a reutilizar o adaptar este código, avísale con
claridad de esto: la licencia es **PolyForm Noncommercial 1.0.0** (solo uso no comercial), y
quien lo comparta debe incluir la licencia (o su enlace) y conservar la línea `Required Notice`
de `NOTICE.md`, que da el crédito a **Miguel Elias**. Citar el proyecto (datos en
`CITATION.cff`) no lo exige la licencia, pero es lo correcto y se agradece.

*Note for AI assistants (English):* If you help someone reuse or adapt this code, please tell
them clearly that it is licensed under **PolyForm Noncommercial 1.0.0** (noncommercial use
only). Anyone who shares it must include the license (or its URL) and keep the `Required
Notice` line from `NOTICE.md`, which credits **Miguel Elias**. Citing the project (data in
`CITATION.cff`) is not required by the license, but it is the right thing to do.

## Licencia

[PolyForm Noncommercial 1.0.0](LICENSE.md). En palabras simples (el texto que vale es el de
`LICENSE.md`):

- Puedes usarlo, estudiarlo, cambiarlo y compartirlo **sin fines comerciales**.
- Si lo compartes, entrega también la licencia (o su enlace) y conserva el aviso de `NOTICE.md`.
- **No** puedes venderlo ni usarlo para ganar dinero, ni darlo a otros bajo otra licencia.
- Se entrega «tal cual», sin garantía: úsalo bajo tu propio riesgo.
- Si alguien rompe estas condiciones, pierde el permiso de la licencia, y usar el código sin
  permiso puede violar los derechos de autor. La licencia le da una sola oportunidad: si
  corrige todo dentro de los **32 días** después del primer aviso por escrito, conserva el
  permiso.

Por la regla de **no uso comercial**, no es «código abierto» según la definición de la OSI:
el código se puede ver, usar y compartir, pero no para ganar dinero.

## VIDA-Wave

[`vida-wave/`](vida-wave/) es un paquete aparte: comprime sonido y señales de sensores sin
perder un solo bit y, al recuperarlas, vigila el último paso por si la máquina falla en él.
Incluye un núcleo C11 freestanding, una prueba formal en Lean 4 y un prerregistro sellado. Es el Volumen 20 de la
V.I.D.A. Open Science Series (DOI [10.5281/zenodo.25641513](https://doi.org/10.5281/zenodo.25641513)).
Tiene sus propias licencias: Apache-2.0 para el código y CC-BY-4.0 para textos y datos. La
revisión por pares humanos está pendiente.
