# MP3 con el máster dentro

Hice una herramienta, `hzmaster2.py`. Hace un MP3 normal que lleva dentro lo necesario para recuperar el máster WAV exacto, de 16 bits, bit por bit.

Los reproductores que probé (ffmpeg, Windows, Chrome y Edge) ignoran lo añadido y tocan el MP3 como cualquier otro.

> **Estado: experimento.** Pasó sus pruebas en la segunda ronda, después de arreglar un fallo que
> encontró la primera (ver [Pruebas](#pruebas)). Esas pruebas miden que el máster vuelve exacto, no cómo
> suena. No lo uses como única copia de tu música.

## Para qué sirve y para qué no

Medí los tamaños con la canción de prueba. El MP3 con el máster dentro pesa más que el FLAC. También pesa más que el `.hz` de Hechizo. No es la forma más chica de guardar un máster.

Su única ventaja es que es un solo archivo: se reproduce como un MP3 normal y además trae el máster para quien tenga la herramienta.

## Cómo funciona

Son cuatro pasos.

1. Baja el volumen 1 dB (8912/10000) y codifica un MP3 de tasa fija con ffmpeg (libmp3lame).
2. Decodifica ese MP3 con `hzdec`, un decodificador propio que solo usa números enteros. Así está hecho para dar exactamente el mismo resultado en cualquier máquina (yo solo lo medí en la mía).
3. Resta: máster menos lo decodificado. Esa diferencia es la «ficha de corrección». La comprime sin pérdida con el códec Hechizo, de la carpeta `c/` de este repo.
4. Guarda la ficha dentro del MP3, en un marco privado (`PRIV`, dueño `hz-adaptive-audio.ficha.v2`) de una etiqueta ID3v2.3. Junto van la cabecera y la cola del WAV original y las huellas SHA-256 de cada parte.

Para extraer, decodifica con `hzdec`, suma la ficha y compara la huella SHA-256 del resultado con la del máster. Si no coincide, no entrega nada. Con ficha ligera esa comparación no se puede hacer; por eso `extraer` rechaza esos archivos salvo que se le pida (ver «Cómo se usa»). Extraer no usa ffmpeg.

## Qué necesitas

Lo probé solo en Windows de 64 bits.

Hace falta Python 3 con numpy. Lo probé solo con Python 3.11 y numpy 2.4. ffmpeg hace falta solo para `crear`. Extraer no lo usa.

Acepta WAV PCM de 16 bits, con 1 o 2 canales, a 32 000, 44 100 o 48 000 Hz. No acepta 24 bits ni otras frecuencias (por ejemplo 22 050 o 96 000 Hz).

## Cómo se compila

El compilador es clang de llvm-mingw. Es el mismo que pide el README de la raíz.

`hechizo.exe` se compila en `c/`, como dice el README de la raíz. La herramienta lo busca por defecto en `../c/hechizo.exe`.

`hzdec.exe` vive dentro de `mp3-master/`. Lo compilas así:

```
clang -std=c11 -O2 -static -Wall -Wextra -Werror -o hzdec.exe hzdec.c
```

En el repo solo va el código. Los `.exe` no vienen. Cada quien los compila.

## Cómo se usa

En las pruebas usé estas tasas: 128, 160, 192, 256 y 320 kbps.

Crear:

```
python hzmaster2.py crear   master.wav salida.mp3 [--kbps 320] [--titulo T] [--artista A] [--comentario C]
```

Si termina bien, lo primero que se ve en pantalla es esta línea:

```
OK crear (v2): salida.mp3
```

Extraer:

```
python hzmaster2.py extraer entrada.mp3 salida.wav
```

Si termina bien, en pantalla se ve esto (es de la prueba con la canción completa; aquí la huella va recortada):

```
OK extraer (v2): salida.wav (b=0, SHA-256=6c9ee9cd…)
  SHA-256 coincide exactamente con el máster original (sin usar ffmpeg).
```

Ficha ligera: con `--bits-ficha` de 1 a 4 al crear, el archivo queda más chico, pero el resultado ya no es el máster exacto. Solo promete un error máximo por muestra: la mitad de 2^b (1, 2, 4 u 8). La herramienta no puede comprobarlo con huella. Por eso `extraer` se niega ante un archivo que dice llevar ficha ligera (termina con código 11 y no escribe nada), salvo que se le pida con `--aceptar-ficha-ligera`.

Otras opciones, poco usadas: `--ganancia-num`, `--ganancia-den`, `--hechizo`, `--hzdec`, `--hzdec-c`.

## Tamaños medidos

Medí estos tamaños con la canción de prueba «John Week» (3:15, 48 kHz, estéreo, 16 bits).

«John Week» es música generada con IA (ElevenLabs, modelo `music_v2_5`). No es una grabación de instrumentos reales. El audio de la canción no viene en el repo, que no guarda audio de ningún tipo. Las cifras de esta página se midieron con ella. Quien quiera repetir las pruebas puede usar cualquier WAV suyo de 48 kHz, estéreo y 16 bits, de un minuto o más.

| Archivo | Bytes |
|---|---|
| WAV (máster) | 37 440 044 |
| FLAC nivel 8 (hecho con ffmpeg) | 22 533 692 |
| Hechizo `.hz` | 21 415 773 |
| MP3 de 320 kbps, solo el audio | 7 801 920 |
| MP3 de 320 kbps con el máster dentro | 24 125 443 |

Del MP3 con el máster dentro, 16 323 523 bytes son la etiqueta que lleva la ficha.

## Pruebas

Las pruebas y sus resultados están en [RESULTADOS.md](RESULTADOS.md). El banco está en [pruebas/banco.py](pruebas/banco.py).

Las reglas se escribieron y se sellaron antes de medir. Hubo dos rondas, cada una con casos distintos sacados al azar:

| Prueba | Ronda 1: como estaba | Ronda 2: con el arreglo (esta versión) |
|---|---|---|
| 500 idas y vueltas al azar (WAV → MP3 → WAV) | 500 de 500 idénticas | 500 de 500 idénticas |
| La canción completa (3:15) | vuelve idéntica | vuelve idéntica |
| 200 MP3 dañados a propósito | **30 entregaron un WAV distinto sin avisar** | ninguno entregó un WAV distinto |
| ¿ffmpeg, Windows, Chrome y Edge lo leen como un MP3 normal? | sí | sí |

La ronda 1 **no pasó**: encontró un fallo de verdad. Lo arreglé y repetí todo con casos nuevos.

Con 0 fallos en 500 casos al azar hay un 99 % de confianza de que la herramienta falla en menos del 0,92 % de los archivos de la familia que se probó. Estas pruebas no miden el sonido.

## Límites

Donde hay una cifra, está medida.

- Las plataformas de música y muchas redes recomprimen el archivo: el máster de adentro se pierde. Para que sobreviva hay que compartir el archivo tal cual.
- Si algo añade datos al final del archivo, `extraer` se niega. Medido: con 128 bytes añadidos al final, como una etiqueta ID3v1 vieja, se negó las 20 veces que se probó (10 de 10 en la ronda 1 y 10 de 10 en la ronda 2). No se rompe en silencio: avisa y no entrega nada.
- No probé programas de etiquetas reales (los que cambian título o carátula). Si uno quita o cambia el marco privado, el máster se pierde.
- Detecta daños por accidente, no cambios hechos a propósito: quien altere a la vez varios datos de dentro del archivo puede hacer que entregue otro audio sin avisar. Las huellas no llevan firma.
- Con ficha ligera el resultado no es el máster y no se puede comprobar con huella.
- Rutas muy largas: con una ruta de más de 300 letras, `crear` funcionó y `extraer` se negó (código 5). Con rutas normales no pasa.
- Nombres de archivo con acentos, con espacios, en japonés (`音楽`), en griego y con un emoji: funcionaron en mi Windows, que usa UTF-8. Con otra configuración de Windows no lo medí.
- La etiqueta es grande (16 MB en una canción de 3 minutos). No probé reproductores de auto, bocinas ni teléfonos. Sí medí: ffmpeg, el Explorador y el reproductor interno de Windows, Chrome y Edge.
- No probado en Linux ni macOS.
- Trabaja con todo el archivo en la memoria.
- Entre la ronda 1 y la ronda 2, cada programa compilado difiere en 2 bytes. No medí por qué. Lo que se comprueba es el resultado: el MP3 de la canción de prueba salió idéntico byte por byte en las dos rondas.

## Lo que ya existía

Guardar una capa con pérdida más una corrección para llegar a lo exacto es una idea vieja: mp3HD (Thomson, 2009), MPEG-4 SLS (HD-AAC), el modo híbrido de WavPack, OptimFROG DualStream y DTS-HD Master Audio.

Lo mío es una implementación propia, con mi códec y mi decodificador. No es un récord de nada.

## De dónde sale el decodificador

`hzdec.c` es un decodificador propio de MPEG-1 Capa III (el formato MP3, norma ISO/IEC 11172-3), que solo usa números enteros.

No es un decodificador de referencia: su salida no es idéntica a la de ffmpeg. Medido el 12/12/2026 con la canción de prueba: la mayor diferencia fue de 25 unidades (de 32 768). Aquí no importa, porque la ficha se calcula contra la salida de `hzdec`.

`gen_tablas.py` genera las tablas de números enteros de `hzdec.c` (lee `tablas_huffman.json`).

`calibrar_huffman.py` es el programa con el que se obtuvieron las tablas de Huffman: observa desde fuera la salida del decodificador de ffmpeg (caja negra), sin copiar su código.

El código de esta carpeta se escribió con ayuda de modelos de IA, igual que el resto del repositorio (ver «Créditos» en el README de la raíz). Por eso pedí una revisión de origen del decodificador a un modelo de IA de otra empresa, distinta de las que participaron en escribirlo y coordinarlo. El banco de pruebas es otra cosa: en escribirlo sí participó un modelo de esa misma empresa.

Buscó señales de código copiado de minimp3, libmad, mpg123, el decodificador de FFmpeg, Helix y PDMP3. No encontró código copiado. Según esa revisión, el programa sigue las fórmulas y las figuras de la norma de forma directa, no la forma de esos decodificadores. Señaló un solo parecido débil, de vocabulario: la palabra `region1Start` en un comentario. Según la revisión, ese nombre viene del programa de referencia de la norma y también lo usa mpg123. Tampoco encontró restos de licencias ni de nombres de otros autores.

Límites de esa revisión: trabajó de memoria, sin tener esos proyectos delante. Es una opinión razonada, no un peritaje ni asesoría legal. Las tablas que dicta la norma son iguales en todos los decodificadores.

## Lo que no salió

El reto original era lograr un MP3 que sonara mejor. No se logró. Un solo oyente: yo, su autor. El relato está en [ESCUCHA.md](ESCUCHA.md).

## Licencia

La misma del repositorio: ver [LICENSE.md](../LICENSE.md).
