# Restaurador de audio viejo

`restaurar.py` toma una grabación vieja o dañada (un disco de 78 rpm, un cilindro, un archivo con cortes) y devuelve una versión restaurada. Hace cuatro pasos:

1. **Chasquidos:** encuentra los rayones y los rellena.
2. **Soplido:** baja el siseo de fondo.
3. **Agudos:** agrega agudos *plausibles* arriba de donde el aparato viejo los cortó.
4. **Techo:** cuida que nada se sature, ni siquiera entre una muestra y la siguiente.

> **Lo que NO hace.**
> - No recupera la grabación original.
> - Los agudos que agrega son **inventados y plausibles**, no los que se perdieron.
> - El soplido se **baja**, no se quita del todo.
> - Los rellenos con inteligencia artificial también son **inventados**: el modelo «alucina» algo que se parece.

## Cómo se usa

Necesitas Python (probado con 3.11), `numpy` y `ffmpeg` con `ffprobe`. Los dos programas de ffmpeg deben estar en el PATH, la lista de carpetas donde Windows busca programas. Desde esta carpeta:

```powershell
python -I -B restaurar.py "mi-disco-viejo.wav" "restaurado.wav"
```

```powershell
python -I -B restaurar.py "mi-disco-viejo.mp3" "restaurado.wav" --agudos v4 --etapas
```

| Opción | Qué hace |
| :--- | :--- |
| `--agudos v2` (por defecto) | inventa agudos que siguen la caída que se ve debajo del corte |
| `--agudos v4` | igual, pero si la caída es muy empinada inventa mucho menos |
| `--agudos no` | no inventa nada: solo limpia |
| `--corte HZ` | indica a mano desde qué frecuencia (en Hz) se inventan agudos, entre 200 Hz y la mitad de la frecuencia de muestreo. Úsalo si el audio **no tiene soplido**: sin ruido, la medida automática se pierde |
| `--principio ARCHIVO` | si tu audio es un pedazo de en medio, aquí das el principio del disco: el surco de entrada (solo ruido) **seguido de** el comienzo de la música |
| `--sin-chasquidos` / `--sin-soplido` | apaga ese paso |
| `--etapas` | guarda también cada paso por separado |
| `--forzar` | reemplaza la salida, su informe y sus etapas si ya existen. Sin esta opción, no se reemplaza nada |
| `--huecos-ia no` (por defecto) / `auto` / `moliner` / `aidd` | **opcional, lento y necesita piezas de terceros** (ver abajo). Rellena **cortes digitales**: tramos de ceros exactos de 5 a 1000 ms en medio de la música. `auto` usa Moliner para los cortes de menos de 125 ms y AIDD para los de 125 ms o más; `moliner` o `aidd` fuerzan uno |

- **Entrada:** cualquier formato que lea ffmpeg (wav, flac, mp3…). Si viene a más de 48 kHz, se baja a 48 kHz. Si trae más de 2 canales (5.1, cuadrafónico), se mezcla a estéreo y el informe lo avisa. Necesita al menos 8192 muestras (unos 0,17 s a 48 kHz).
- **Salida:** WAV de 16 bits, así que el nombre debe terminar en `.wav`. Junto a ella queda un informe con el mismo nombre (para `restaurado.wav`, `restaurado.informe.json`), con todo lo que se hizo.
- **Antes de trabajar** revisa la salida: no acepta que sea la misma entrada, ni una carpeta, ni otra extensión, y no reemplaza archivos sin `--forzar`. Si algo está mal (archivo que no existe, audio sin pista, falta ffmpeg), sale con un mensaje en español.
- **`-I -B`:** `-I` evita que Python cargue código de la carpeta donde estás parado. `-B` evita que deje archivos `.pyc`.

## Qué funciona solo y qué necesita piezas de terceros

| Parte | ¿Funciona solo con este código? |
| :--- | :--- |
| Chasquidos, soplido, agudos v2 y v4, techo | **Sí.** Solo numpy, ffmpeg y ffprobe |
| Pruebas (`pruebas_restaurador.py`, `pruebas_huecos_ia.py`) | **Sí.** Usan música sintética y un modelo falso |
| `--huecos-ia` (Moliner y AIDD) | **No.** Hay que bajar los modelos por cuenta propia: ver [TERCEROS.md](TERCEROS.md) |

## Archivos

| Archivo | Qué es |
| :--- | :--- |
| `restaurar.py` | el restaurador: junta todas las piezas |
| `relleno_v3.py` | chasquidos: la música se puede predecir y un rayón no |
| `surco_v3.py`, `ruido.py` | soplido: busca el surco de entrada y lo usa como huella del ruido; también los agudos v2 |
| `agudos_v4.py` | agudos v4, más prudentes |
| `explorador.py`, `explorador_v2.py` | herramientas base: leer y escribir WAV, predecir la música, marcar sorpresas |
| `huecos_ia.py` | paso opcional: busca cortes digitales y llama a Moliner o AIDD en su propia caja |
| `conductores/` | código propio que conecta `huecos_ia.py` con los modelos de terceros (no contiene código de ellos) |
| `orquesta.py`, `experimento.py` | solo para las pruebas: una orquesta sintética y el daño de chasquidos. `experimento.py` proviene del experimento original; ejecutarlo por separado requiere tus propios WAV (ver su encabezado) |
| `pruebas_restaurador.py`, `pruebas_huecos_ia.py` | las pruebas |

Para correr las pruebas:

```powershell
python -I -B pruebas_restaurador.py
```

```powershell
python -I -B pruebas_huecos_ia.py
```

Deben terminar con «19 de 19 pruebas pasaron» (unos 2 minutos) y «todas bien» (5 pruebas).

## Qué tan bien funciona

**MEDIDO** significa que hay números con una verdad conocida. **No medido** significa que falta la prueba.

Tres palabras que aparecen abajo:
- **dB (decibelios):** una escala para comparar niveles. +10 dB es 10 veces más energía.
- **SNR (relación señal-ruido):** cuánto se parece lo restaurado a la verdad, en dB. **Más alto es mejor.**
- **LSD (distancia log-espectral):** cuánto se parece el «color» del sonido (qué tan fuerte suena cada frecuencia), en dB. **Más bajo es mejor.**

> **Cómo se repite esto.** Las cifras MEDIDO salen de los programas de medición y de las pruebas selladas del proyecto original. Esos programas, sus predicciones y el audio **no vienen en esta carpeta**, así que con lo que hay aquí **no se pueden repetir**. Lo que sí se puede repetir son las 24 pruebas automáticas (19 + 5).

### MEDIDO: orquestas sintéticas envejecidas (verdad conocida)

- **El caso:** 10 orquestas sintéticas con surco de entrada, filtro de fonógrafo, soplido y chasquidos.
- **La medida:** SNR por tramos cortos contra lo que «grabó el fonógrafo».
- **Cómo leer la tabla:** la primera columna es cuánto soplido se le puso, dicho como SNR: **10 dB es mucho soplido y 25 dB es poco.**

| Soplido puesto (SNR de entrada) | Antes | Después | Casos que empeoraron |
| :--- | ---: | ---: | :---: |
| 10 dB | 8,5 dB | 19,1 dB | 0 de 10 |
| 15 dB | 12,4 dB | 22,8 dB | 0 de 10 |
| 20 dB | 16,1 dB | 26,5 dB | 0 de 10 |
| 25 dB | 19,6 dB | 29,8 dB | 0 de 10 |

**Ojo:**
- Las orquestas y el envejecido son sintéticos, hechos con el mismo modelo con el que se diseñó el restaurador. Una grabación real puede ser más difícil.
- La comparación es contra lo que grabó el aparato, no contra la orquesta completa.

### MEDIDO: predicciones selladas

Cada versión se probó con predicciones escritas y selladas (huella SHA-256 y hora) **antes** de medir.

| Versión | Aciertos de las predicciones |
| :--- | :---: |
| v1 (chasquidos) | 26 de 32 |
| v2 (soplido y agudos) | 14 de 19 |
| v3 | 15 de 17 |
| agudos v4 | 6 de 9 |
| huecos con IA (Moliner y AIDD) | 10 de 11 |

### MEDIDO: cortes digitales con `--huecos-ia`

- **Ninguno recupera la forma de onda original.** Lo que ponen es inventado.
- **El «color» del sonido** (LSD, más bajo es mejor) sí mejora mucho en un corte de 300 ms:
  - sin IA: 26 a 40 dB;
  - Moliner: 12 a 18 dB;
  - AIDD: 9 a 10 dB.
- **La regla `auto`:** Moliner para cortes de menos de 125 ms y AIDD para los de 125 ms o más. Eligió al mejor **según el LSD** (no según el oído) en **18 de 21** cortes:
  - rondas 1 y 2: 12 de 15, en 3 grabaciones viejas;
  - ronda 3: 6 de 6, en 3 canciones modernas.
- **Los dos modelos aprendieron solo con piano clásico** (el conjunto MAESTRO), y trabajan a 22,05 kHz (Moliner) y 24 kHz (AIDD). Dentro del corte relleno no habrá nada arriba de unos 11–12 kHz, y con otros instrumentos pueden funcionar peor.
- **Tiempo por corte**, en una tarjeta de video de 4 GB (GTX 1650):
  - Moliner: 15 a 30 minutos;
  - AIDD: unos 3,5 minutos.

### MEDIDO: dónde falla (trompetas)

- **El caso:** pasajes de banda moderna, envejecidos a propósito.
- **Lo que acierta:** los agudos v2 ponen más o menos la **cantidad** correcta de agudo (unos 3 dB de error).
- **Lo que falla:** en la segunda octava arriba del corte, sus armónicos caen **al azar** (correlación de picos 0,03, donde 1 sería perfecto).
- **Hipótesis medida en un solo banco:** v2 sube la octava de un acorde completo de una vez, y eso mezcla las notas entre sí («intermodulación»). Una versión experimental que sube la octava franja por franja mejora la colocación de los armónicos (0,03 → 0,12), pero empeora la cantidad en la primera octava. **No está incluida.**

### No medido

- **La prueba de oído a ciegas.** Ninguna cifra reemplaza al oído, y esa prueba todavía no se hace.
- **Una sola escucha informal**, de una persona y sin ocultar cuál era cuál: en general le pareció muy buena, pero las trompetas y el piano todavía tienen fallas que se oyen.
- **Grabaciones reales sin verdad conocida** (los discos de 1904 a 1924): solo se pueden escuchar, no medir.
- **Otros sistemas operativos.** El código se probó en Windows 11. Los conductores de `--huecos-ia` buscan `Scripts\python.exe`; en Linux o macOS hay que dar la ruta con las variables de entorno (ver [TERCEROS.md](TERCEROS.md)).

## Límites conocidos

- **`--principio` necesita el surco y el comienzo de la música.** Si le das solo el surco (solo ruido), no ve dónde empieza la música, no lo usa y lo anota en el informe («como_se_busco»). Entonces el ruido se estima de toda la grabación.
- **Audio de más de 48 kHz o de 24 bits:** se baja a 48 kHz y a 16 bits, redondeando sin «dither» (un ruido muy suave que disimula el redondeo). Para la mayoría de los discos viejos no se nota, pero es una pérdida.
- **Remuestreo:** con más de 48 kHz usa el remuestreador `soxr` si tu ffmpeg lo trae; si no, el propio de ffmpeg (un poco menos fino).
- **Techo:** el pico entre muestras («true peak») queda en 0,99 (unos −0,09 dBTP). Si luego conviertes a MP3 o AAC, conviene bajar un poco más el volumen.
- **Rayones en estéreo:** los chasquidos se buscan con una sola máscara para los dos canales. Es una simplificación: un rayón que suena en un solo lado también se repara en el otro.
- **Mezcla a estéreo:** un 5.1 o un cuadrafónico se mezcla con la regla estándar de ffmpeg, no con una pensada para discos.
- **Rapidez:** la prueba `rapidez` pide menos de 30 s para 12 s de audio. En un equipo muy lento u ocupado podría fallar sin que haya un error.
- **WavTokenizer** (lo usa AIDD) carga su modelo sin el modo seguro de PyTorch: usa solo el archivo oficial (ver [TERCEROS.md](TERCEROS.md)).

## Créditos

- **Creador:** Miguel Elías Flores.
- **Co-creador:** Claude (modelo de IA).
- Las piezas de terceros que se pueden usar como complemento, con sus licencias, autores y citas, están en [TERCEROS.md](TERCEROS.md).

Licencia: la del repositorio, [PolyForm Noncommercial 1.0.0](../LICENSE.md). Si lo compartes, conserva también el aviso de [NOTICE.md](../NOTICE.md).
