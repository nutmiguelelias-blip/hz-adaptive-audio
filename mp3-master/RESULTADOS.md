# Resultados de las pruebas

Las reglas de estas pruebas se escribieron y se sellaron con una huella SHA-256 **antes** de
medir. El azar sale de esas huellas: los casos no se eligieron a mano. Todo se midió el 13 de
diciembre de 2026 en una sola PC con Windows de 64 bits.

Cada ronda se corrió en una **copia limpia**: una carpeta nueva con solo el código de este
repositorio, compilado ahí mismo.

## En una mirada

| Prueba | Qué comprueba | Ronda 1: la herramienta como estaba | Ronda 2: con el arreglo |
|---|---|---|---|
| M1 | 500 idas y vueltas al azar (WAV → MP3 → WAV) | 500 de 500 idénticas | 500 de 500 idénticas |
| M2 | La canción completa de 3:15 | vuelve idéntica | vuelve idéntica |
| M3 | 200 MP3 dañados a propósito | **no pasó:** 30 entregaron un WAV distinto sin avisar | pasó: ninguno entregó un WAV distinto |
| M4 | Que es un MP3 normal (ffmpeg, Windows, Chrome, Edge) | pasó | pasó |
| M5 | Que todo corre desde una copia limpia del código | sí | sí |
| M6 | Datos personales en lo publicado · origen del código | 0 hallazgos · sin código copiado | 0 hallazgos |

**La ronda 1 no pasó:** encontró un fallo de verdad, que se cuenta abajo. La ronda 2, con el
arreglo, las pasó todas. **La versión de esta carpeta es la de la ronda 2.**

Lo que estas pruebas permiten decir:

> Se puede hacer un MP3 normal de 320 kbps que guarda dentro el máster exacto: los programas que
> probé lo tocan como cualquier MP3 y, con esta herramienta, devuelve el WAV original bit por bit.
> En 500 idas y vueltas al azar no falló ninguna.

## Qué quiere decir «500 de 500»

Con 0 fallos en 500 casos sacados al azar, hay un 99 % de confianza de que la herramienta falla
en menos del 0,92 % de los archivos **de esa familia** (la cuenta es 1 − 0,01^(1/500)). No dice
nada de archivos de otro tipo.

La familia:

Cada caso sortea: frecuencia (48 000, 44 100 o 32 000 Hz), uno o dos canales, duración (de
1 muestra a 60 segundos), tasa del MP3 (128, 160, 192, 256 o 320 kbps), tipo de señal (música,
música con ruido, ruido, tono, barrido, impulsos, onda cuadrada a tope, valores extremos, silencio
o un valor fijo), forma de la cabecera del WAV (normal, con trozos extra, extensible o con el
tamaño mal puesto) y etiquetas (ninguna, en ASCII, con acentos o en otros alfabetos).

## M1 — 500 idas y vueltas

Un caso pasa solo si `crear` termina bien, `extraer` termina bien y el WAV que sale es idéntico
byte por byte al de entrada (mismo tamaño y misma huella SHA-256).

**En la ronda 2: 500 de 500 volvieron idénticos.** Fueron 204 640 793 muestras
(47,7 minutos de audio). El caso más lento tardó 7,9 s.
En la ronda 1, con otros 500 casos distintos: 500 de 500 (228 259 931 muestras).

Reparto de los 500 casos de la ronda 2:

| Señal | Casos | Volvieron idénticos |
|---|---|---|
| música | 143 | 143 |
| música con ruido | 63 | 63 |
| tono | 56 | 56 |
| barrido | 49 | 49 |
| ruido | 41 | 41 |
| impulsos | 36 | 36 |
| valores extremos | 34 | 34 |
| onda cuadrada a tope | 30 | 30 |
| silencio | 26 | 26 |
| valor fijo | 22 | 22 |

| Tasa del MP3 (kbps) | Casos | Volvieron idénticos |
|---|---|---|
| 320 | 283 | 283 |
| 256 | 56 | 56 |
| 192 | 54 | 54 |
| 160 | 29 | 29 |
| 128 | 78 | 78 |

| Frecuencia (Hz) | Casos | Volvieron idénticos |
|---|---|---|
| 48000 | 198 | 198 |
| 44100 | 191 | 191 |
| 32000 | 111 | 111 |

| Canales | Casos | Volvieron idénticos |
|---|---|---|
| 2 | 361 | 361 |
| 1 | 139 | 139 |

| Duración | Casos | Volvieron idénticos |
|---|---|---|
| 1 a 2 000 muestras | 88 | 88 |
| 2 001 muestras a 5 s | 273 | 273 |
| 5 a 20 s | 122 | 122 |
| 20 a 60 s | 17 | 17 |

| Cabecera del WAV | Casos | Volvieron idénticos |
|---|---|---|
| normal de 44 bytes | 363 | 363 |
| trozo extra antes de `data` | 47 | 47 |
| trozo extra después | 31 | 31 |
| `WAVE_FORMAT_EXTENSIBLE` | 33 | 33 |
| tamaño RIFF falso | 26 | 26 |

| Etiquetas | Casos | Volvieron idénticos |
|---|---|---|
| sin título dado | 198 | 198 |
| solo ASCII | 107 | 107 |
| con acentos | 105 | 105 |
| otros alfabetos | 90 | 90 |

Los cinco casos más cortos tenían 14, 19, 20, 55 y 77 muestras por canal.

## M3 — 200 MP3 dañados, y el fallo que encontró

Se hicieron 10 MP3 buenos y a cada uno se le aplicaron 20 daños. Cada archivo dañado se pasó por
`extraer`. Lo que **no** puede pasar: que termine «bien» (código 0) y entregue un WAV que no es el
máster.

| # | Daño | Ronda 1: rechazó · inofensivo · **WAV distinto sin avisar** | Ronda 2: rechazó · inofensivo · **WAV distinto sin avisar** |
|---|---|---|---|
| 1 | un bit cambiado en la cabecera de la etiqueta | 8 · 2 · 0 | 9 · 1 · 0 |
| 2 | un bit cambiado en título, artista o comentario | 2 · 8 · 0 | 3 · 7 · 0 |
| 3 | un bit cambiado en los datos de la ficha | 7 · 3 · 0 | 8 · 2 · 0 |
| 4 | un bit cambiado en la ficha comprimida | 10 · 0 · 0 | 10 · 0 · 0 |
| 5 | un bit cambiado en la cabecera o la cola del WAV guardadas | 10 · 0 · 0 | 10 · 0 · 0 |
| 6 | un bit cambiado en el audio MP3 | 10 · 0 · 0 | 10 · 0 · 0 |
| 7 | archivo cortado en el audio | 10 · 0 · 0 | 10 · 0 · 0 |
| 8 | archivo cortado dentro de la etiqueta | 10 · 0 · 0 | 10 · 0 · 0 |
| 9 | un byte quitado | 10 · 0 · 0 | 10 · 0 · 0 |
| 10 | un byte metido | 10 · 0 · 0 | 10 · 0 · 0 |
| 11 | 512 bytes seguidos invertidos | 10 · 0 · 0 | 10 · 0 · 0 |
| 12 | 128 bytes añadidos al final (como una etiqueta ID3v1) | 10 · 0 · 0 | 10 · 0 · 0 |
| 13 | `bits_ficha` cambiado de 0 a 1 | 0 · 0 · **10** | 10 · 0 · 0 |
| 14 | `bits_ficha` cambiado de 0 a 2 | 0 · 0 · **10** | 10 · 0 · 0 |
| 15 | `bits_ficha` cambiado de 0 a 4 | 0 · 0 · **10** | 10 · 0 · 0 |
| 16 | último dígito de `n_muestras` cambiado | 10 · 0 · 0 | 10 · 0 · 0 |
| 17 | último dígito de `desfase_muestras` cambiado | 10 · 0 · 0 | 8 · 2 · 0 |
| 18 | último dígito de `ganancia_num` cambiado | 10 · 0 · 0 | 8 · 2 · 0 |
| 19 | `canales` cambiado | 10 · 0 · 0 | 10 · 0 · 0 |
| 20 | primera letra de la huella del máster cambiada | 10 · 0 · 0 | 10 · 0 · 0 |
| | **Total** | **157 · 13 · 30** | **186 · 14 · 0** |

En las dos rondas: 0 rechazos con traza de Python, 0 archivos a medias y 0 programas colgados.
«Inofensivo» quiere decir que el daño cayó en un dato que no cambia el resultado: el WAV salió
idéntico al máster.

Sobre los daños 17 y 18 de la ronda 2: dos de sus 10 MP3 de base eran de silencio. Con
silencio, cambiar el desfase o la ganancia no cambia nada, y el WAV salió idéntico.

### El fallo de la ronda 1

Dentro del MP3 hay un número, `bits_ficha`, que dice si la ficha es exacta (0) o ligera (1 a 4).
La herramienta solo comparaba la huella final del máster cuando ese número valía 0, y a ese
número no lo protege ninguna huella. Si se dañaba justo ese carácter, `extraer` decía «OK» y
entregaba un WAV equivocado. Pasó en los 30 casos de los daños 13, 14 y 15.

Lo comprobé también a mano, sin el banco, en tres de esos archivos: extraje el dañado, deshice
el cambio, extraje otra vez y comparé muestra por muestra.

| Archivo | Muestras distintas | Diferencia máxima (el tope es 32 768) |
|---|---|---|
| base 0, `bits_ficha` a 1 | 546 999 de 593 064 | 583 |
| base 3, `bits_ficha` a 2 | 371 246 de 371 590 | 7 881 |
| base 7, `bits_ficha` a 4 | 630 866 de 651 432 | 28 425 |

### El arreglo

Ahora `extraer` **se niega** (código 11, sin escribir nada) si el archivo dice llevar una
ficha ligera, salvo que se le pida con `--aceptar-ficha-ligera`. Así, un `bits_ficha` dañado ya
no puede colarse: o el archivo dice 0 y entonces se compara la huella del máster, o se rechaza.

Prueba directa, añadida después de las dos rondas (no está en las reglas selladas): los 30
archivos dañados que fallaron en la ronda 1 se pasaron por la versión con el arreglo. Se rechazaron
30 de 30 con código 11 y ninguno dejó un WAV.

Límite que sigue en pie: esto detecta daños **por accidente**. Quien cambie a propósito varios
datos a la vez (por ejemplo, la ganancia y la huella guardada) puede hacer que entregue otro
audio sin avisar. Las huellas no llevan firma.

## M2 y M4 — la canción completa

Con «John Week» (3:15, 48 kHz, estéreo), hecha con título, artista y comentario:

| Qué se midió | Ronda 1 | Ronda 2 |
|---|---|---|
| El WAV extraído tiene la huella del máster | sí | sí |
| ffmpeg lo decodifica entero | sin avisos; 9 360 000 muestras por canal | sin avisos; 9 360 000 muestras por canal |
| ffprobe | mp3, 48000 Hz, 2 canales, 320000 b/s, 195,000 s | mp3, 48000 Hz, 2 canales, 320000 b/s, 195,000 s |
| Explorador de Windows | 00:03:15 y 320kbps | 00:03:15 y 320kbps |
| Reproductor interno de Windows (en silencio) | lo abre; 195,048 s; avanzó 4,0 s | lo abre; 195,048 s; avanzó 4,0 s |
| Chrome (sin ventana, en silencio) | 195 s; avanzó 3,9 s; sin error | 195 s; avanzó 3,9 s; sin error |
| Edge (sin ventana, en silencio) | 195 s; avanzó 3,9 s; sin error | 195 s; avanzó 3,9 s; sin error |

El MP3 salió **idéntico byte por byte** en las dos rondas (huella `30137c760063c5b6…`), aunque
los programas se compilaron de nuevo cada vez. Mide 24 125 443 bytes.

## M5 y M6

- **M5:** las dos rondas corrieron en su copia limpia, con las rutas por defecto.
  Huellas SHA-256 del código de esta carpeta, tal como se midió:

  | Archivo | SHA-256 |
  | :--- | :--- |
  | `calibrar_huffman.py` | `3113888a4d75c28021d2cd78a07d0818138cc3ec08e8a75b1de4d59923f02ad1` |
  | `gen_tablas.py` | `da6691c7669eb7dd154b430028a900692b55160ac1a8b1e65a49ad808c518beb` |
  | `hzdec.c` | `28e8238beb9f20c6a11c3fb5291a9f643b11e86e28b43a7c9d1f1bc48c412e5b` |
  | `hzmaster2.py` | `a56b42853b148b3aceb09c18a512f1f59e47bfa988c731ca148d226e39e6d001` |
  | `pruebas/banco.py` | `8d062b7c83807cbe86b69705234574454d9390b592beddfaaafc2905c00c4a01` |
  | `tablas_huffman.json` | `3c457f61bac9a9999577cf246fff545245642a90a4cd3db5d896a588e673eec3` |

- **M6a:** se buscaron el nombre de usuario de la PC, rutas de disco, correos y apodos privados
  en el código y en los datos del MP3. 0 hallazgos.
- **M6b:** la revisión de origen del decodificador está contada en el [README](README.md).
  Resultado: sin código copiado; es la opinión de un modelo de IA, no un peritaje.

## Pruebas informativas

No deciden nada. Se publican salgan como salgan.

**E1, ficha ligera:** 40 de 40 casos quedaron dentro del error que promete (en la ronda 2, pidiéndolo con `--aceptar-ficha-ligera`).

| Bits de la ficha | Casos | Error máximo prometido | Error máximo medido |
|---|---|---|---|
| 1 | 10 | 1 | 1 |
| 2 | 10 | 2 | 2 |
| 3 | 10 | 4 | 4 |
| 4 | 10 | 8 | 8 |

**E2, nombres de archivo:**

| Nombre | `crear` | `extraer` | Volvió idéntico |
|---|---|---|---|
| `con espacios` | código 0 | código 0 | sí |
| `canción ñandú` | código 0 | código 0 | sí |
| `音楽` | código 0 | código 0 | sí |
| `Ωmega` | código 0 | código 0 | sí |
| `🎵 emoji` | código 0 | código 0 | sí |
| ruta de más de 300 letras | código 0 | código 5 | no |

Estos nombres funcionaron en un Windows que usa UTF-8. Con otra configuración no se midió.

**E3, reproductor interno de Windows:** está en la tabla de arriba: lo abre y avanza.

**E4, repetición de las pruebas del 12/12:** 11 de 11 piezas de música completas volvieron idénticas
(124 084 558 bytes de WAV). De 23 casos raros, 20 volvieron idénticos y 3 se
rechazaron al crear, con un mensaje claro: un WAV de 22 050 Hz, un WAV vacío, un WAV de 24 bits.
Rechazos que dejaron un archivo o una traza de Python: 0. Casos que se crearon y no volvieron idénticos: 0.

## Lo que estas pruebas no dicen

- **No miden el sonido.** Lo que pasó al escuchar está en [ESCUCHA.md](ESCUCHA.md).
- Una sola PC y un solo Windows. En Linux y macOS no se ha corrido.
- El 99 % vale para la familia de casos descrita arriba, no para cualquier archivo.
- Los daños son 20 tipos, no todos los posibles, y son daños por accidente.
- No se probaron reproductores de auto, bocinas ni teléfonos.
- Los casos de «música» salen de la canción de prueba, que no viene en el repo. Con otro WAV
  el banco funciona igual, pero los 500 casos no serán los mismos.

## Cómo repetirlas

Con los dos programas compilados (ver el [README](README.md)) y un WAV propio de 48 kHz, estéreo,
16 bits y un minuto o más:

    python pruebas/banco.py autoprueba --musica mi.wav --salida resultados
    python pruebas/banco.py m1 --semilla cualquier-texto --musica mi.wav --salida resultados --trabajos 2
    python pruebas/banco.py m3 --semilla cualquier-texto --musica mi.wav --salida resultados
    python pruebas/banco.py resumen resultados

`autoprueba` comprueba primero que el banco sabe distinguir un caso bueno de uno malo. Las 500
idas y vueltas tardaron 7,8 minutos en la ronda 1 y 7,1 en la ronda 2, en mi PC.

## Huellas de los documentos sellados

Los guardo fuera del repo. Sus huellas SHA-256, por si un día hay que demostrar que no cambiaron:

| Documento | Sellado | Huella |
|---|---|---|
| Las reglas de las pruebas | 13/12/2026 11:14 | `5f5a18e42c9e4f4dbf7168e494dbfbdd0d87a2863559ed89bfb8a2b8daa0f1a4` |
| Mi predicción de cómo saldrían | 13/12/2026 11:15 | `bcd47520abe82ddede7a442af2f83aac72b52f47efed8a68477080e2d479483f` |
| Instrumentos de la ronda 1 | 13/12/2026 11:57 | `bff076a0fe450253a48b9c04218f88405c6c0903dcacbe6d97964a73e74768cc` |
| Veredicto de la ronda 1 | 13/12/2026 12:12 | `341dfa7befd7de915b63505056e5157778db0f068ad8c28df32f97b4cd904fb9` |
| Instrumentos de la ronda 2 | 13/12/2026 12:13 | `0f3bc3e4ee2aa87a8ed41793bf7f2c17f38206617c398418817b65605add49b7` |
| Veredicto de la ronda 2 | 13/12/2026 12:30 | `3a18fb402a186f9389ac26276e116e945c89bbd2dedf22602ae01cb552ec0c9b` |
