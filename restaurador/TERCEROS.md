# Piezas de terceros (no vienen en este repositorio)

El restaurador funciona solo con su propio código, más numpy, ffmpeg y ffprobe (ver «Lo que necesita siempre»). Las piezas de inteligencia artificial de abajo son **opcionales**:
- **no son de este proyecto** y **no se redistribuyen aquí**;
- quien quiera usarlas debe bajarlas de su fuente oficial y respetar su licencia.

Licencias revisadas en diciembre de 2026. Pueden cambiar: revísalas tú antes de usarlas.

## Lo que necesita siempre

| Pieza | Licencia | Nota |
| :--- | :--- | :--- |
| **Python** | PSF License | probado con 3.11 |
| **NumPy** | BSD-3-Clause | |
| **FFmpeg** (trae `ffprobe`) | LGPL-2.1 o posterior; GPL-2.0 o posterior si la compilación incluye partes GPL | se usa como programa aparte, no se incluye. Para audios de más de 48 kHz usa el remuestreador `soxr` si tu compilación lo trae (`--enable-libsoxr`); si no, usa el de ffmpeg |

## Las que usa `--huecos-ia`

| Pieza | Autores | Para qué | Código | Pesos |
| :--- | :--- | :--- | :--- | :--- |
| **Diffusion-Based Audio Inpainting** («Moliner») | Eloi Moliner, Vesa Välimäki (Universidad Aalto) | cortes de menos de 125 ms | MIT\*, [eloimoliner/audio-inpainting-diffusion](https://github.com/eloimoliner/audio-inpainting-diffusion) | MIT (entrenados con MAESTRO, CC BY-NC-SA 4.0), [Hugging Face: Eloimoliner/audio-inpainting-diffusion](https://huggingface.co/Eloimoliner/audio-inpainting-diffusion) (modelo `maestro_22k_8s-750000.pt`) |
| **AIDD** | Tali Dror, Iftach Shoham, Moshe Buchris, Oren Gal, Haim Permuter, Gilad Katz, Eliya Nachmani (Univ. Ben-Gurión del Néguev y Univ. de Haifa) | cortes de 125 ms o más | MIT, [iftachShoham/AIDD](https://github.com/iftachShoham/AIDD) | MIT (entrenados con MAESTRO, CC BY-NC-SA 4.0), [Hugging Face: TaliDror/AIDD](https://huggingface.co/TaliDror/AIDD) (`checkpoint_maestro.pth`) |
| **WavTokenizer** (lo usa AIDD) | Shengpeng Ji y 16 coautores (Universidad de Zhejiang y Alibaba) | convertir audio en «fichas» y de regreso | MIT, [jishengpeng/WavTokenizer](https://github.com/jishengpeng/WavTokenizer) | MIT, [Hugging Face: novateur/WavTokenizer-medium-music-audio-75token](https://huggingface.co/novateur/WavTokenizer-medium-music-audio-75token) |

\* **MIT con excepción:** el archivo `LICENSE` del repositorio dice MIT, pero **12 archivos** internos traen encabezado de **NVIDIA con licencia CC BY-NC-SA 4.0**. Ver «Letra chica».

**Citas:**
- E. Moliner y V. Välimäki, «Diffusion-Based Audio Inpainting», *Journal of the Audio Engineering Society*, 2024. DOI: [10.17743/jaes.2022.0129](https://doi.org/10.17743/jaes.2022.0129).
- T. Dror, I. Shoham, M. Buchris, O. Gal, H. Permuter, G. Katz y E. Nachmani, «Token-Based Audio Inpainting via Discrete Diffusion», *ICLR 2026*. arXiv: [2507.08333](https://arxiv.org/abs/2507.08333).
- S. Ji y coautores, «WavTokenizer: an Efficient Acoustic Discrete Codec Tokenizer for Audio Language Modeling», *ICLR 2025*. arXiv: [2408.16532](https://arxiv.org/abs/2408.16532).

### Cómo armar la carpeta de modelos

`huecos_ia.py` busca todo dentro de una carpeta de modelos. Por defecto es `modelos/`, junto a `huecos_ia.py`; se cambia con la variable de entorno `MODELOS_HUECOS` (sirve una ruta relativa o completa). Dentro debe haber:

```
modelos/
  mio/                     ← copia aquí los 3 archivos de conductores/
    moliner_rellenar.py
    aidd_rellenar.py
    wandb.py               ← reemplazo vacío de «wandb», para que nada se suba a internet
    paquetes/              ← (opcional) paquetes extra de Python que pida Moliner
  moliner-codigo/          ← el repositorio de Moliner, bajado por ti
  aidd-codigo/             ← el repositorio de AIDD, bajado por ti
    tokenizer/             ← el repositorio de WavTokenizer, clonado aquí (como dice el README de AIDD)
  cuarentena/              ← los pesos y la configuración
    maestro_22k_8s-750000.pt
    checkpoint_maestro.pth
    wavtokenizer_medium_music_audio_320_24k.ckpt
    wavtokenizer_mediumdata_music_audio_frame75_3s_nq1_code4096_dim512_kmeans200_attn.yaml
  entorno-moliner/         ← un entorno de Python para Moliner
  entorno-aidd/            ← un entorno de Python para AIDD
```

**Qué instalar en cada entorno** (además de lo que pida cada repositorio):

| Entorno | Paquetes que importan los conductores | Licencias |
| :--- | :--- | :--- |
| Moliner | PyTorch, numpy, hydra-core, omegaconf | BSD-3 (PyTorch), BSD-3, MIT, BSD-3 |
| AIDD | PyTorch, torchaudio, numpy, soundfile, omegaconf | BSD-3, BSD-2, BSD-3, BSD-3, BSD-3 |

- Los Python de cada entorno se buscan en `entorno-*/Scripts/python.exe`, que es la forma de Windows.
- En otro sistema, da la ruta con las variables `PYTHON_MOLINER` y `PYTHON_AIDD`.
- Antes de empezar, `huecos_ia.py` revisa que estén los Python, los pesos, los conductores, `wandb.py` y las carpetas de código. Si falta algo, dice qué.
- Cada modelo corre en **su propia caja**: su propio Python y su propia carpeta.
- Los conductores apagan wandb (con un reemplazo vacío) y piden a las librerías de Hugging Face que no bajen nada (`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`). **Eso no aísla la red**: si quieres garantizar que no salga nada, córrelo sin conexión o con un cortafuegos.
- `huecos_ia.py` solo les pasa archivos de trabajo y pega lo que devuelven **dentro** del corte.

**Consejos de seguridad** (es lo que se hizo al probarlo):
- Baja los pesos a una carpeta aparte y revísalos con tu antivirus.
- Anota su huella SHA-256.
- El modelo de AIDD se carga en modo seguro (`weights_only=True`: solo números, nada que ejecute órdenes). El de WavTokenizer lo carga el propio código de WavTokenizer, **sin** ese modo seguro: usa solo el archivo oficial.
- **No corras** `tokenizer/infer.py` de WavTokenizer: trae una orden que borra carpetas (`rm -r`).

## Letra chica de las licencias

- **No todo el código de esos repositorios es MIT.** Algunos archivos traen encabezado de **NVIDIA con licencia CC BY-NC-SA 4.0** (no comercial y «compartir igual»), aunque el `LICENSE` de la carpeta diga MIT:
  - 12 en el inpainting de Moliner, en `datasets/`, `training/__init__.py`, `utils/dnnlib/` y `utils/torch_utils/`;
  - 4 en BABE-2;
  - 0 en AIDD.
- Este repositorio **no** contiene ese código. El conductor `conductores/moliner_rellenar.py` **importa** `utils/dnnlib` de tu propia copia al correr; quien la baje debe respetar esos encabezados.
- **Datos de entrenamiento:** MAESTRO, el piano con el que aprendieron Moliner y AIDD, es CC BY-NC-SA 4.0. Por eso el uso comercial de lo que generan esos modelos no está claro.

## Revisada y probada, pero no conectada: BABE-2

- **Qué es:** BABE-2, de Eloi Moliner, Maija Turunen, Filip Elvander y Vesa Välimäki (Universidad Aalto), estima el filtro del aparato viejo y «alucina» agudos.
- **Código:** MIT con excepción (4 archivos de NVIDIA CC BY-NC-SA 4.0), [eloimoliner/BABE2-music-restoration](https://github.com/eloimoliner/BABE2-music-restoration).
- **Pesos:** se bajan del servidor de Aalto y **no declaran licencia**. Se pueden enlazar, pero no volver a subir.
- **Datos de entrenamiento:** el modelo de voz usó datos «solo para investigación» (DAMP-VSEP y NUS-48E) y uno sin obras derivadas (Opencpop).
- **Por qué no está conectado:** se probó a mano y en una tarjeta de video de 4 GB (GTX 1650) tardó unos 8 minutos por cada segundo de audio.
- **Cita:** E. Moliner, M. Turunen, F. Elvander y V. Välimäki, «A Diffusion-Based Generative Equalizer for Music Restoration», *Proc. DAFx24*, 2024. El README de su repositorio dice «2022» por error.

## Por qué Moliner sí y AudioLDM 2 no

Las dos tienen piezas con licencia no comercial (CC BY-NC-SA 4.0). La diferencia es **cómo se usan**:

- **Moliner**: su archivo `LICENSE` dice MIT y sus pesos en Hugging Face también, pero 12 archivos internos son de NVIDIA con CC BY-NC-SA 4.0. **Ninguno se redistribuye aquí**: quien quiera usar Moliner baja su propia copia, y este programa solo la **ejecuta como un programa aparte**.
- **AudioLDM 2**: el modelo entero es CC BY-NC-SA 4.0. Además genera audio a partir de texto, que no sirve para restaurar. No se conectó.

**No redistribuyas todo junto como un solo paquete.** Este repositorio usa **PolyForm Noncommercial 1.0.0**, que no permite volver a licenciarlo con otra licencia. Los archivos de NVIDIA usan **CC BY-NC-SA 4.0**, cuya cláusula «compartir igual» pide que una obra derivada salga con la misma licencia (o una compatible). Las dos no encajan en una obra combinada. Además, los pesos de BABE-2 no tienen licencia para redistribuirse, y el estado de los pesos entrenados con MAESTRO no es concluyente. Por eso este repositorio no trae código ni pesos de terceros: cada quien los baja por separado de sus fuentes oficiales.

*Esto es una explicación sencilla, no asesoría legal.*

## Revisadas y NO usadas, por licencia

| Pieza | Licencia | Por qué no |
| :--- | :--- | :--- |
| **A2SB** (NVIDIA) | NVIDIA Source Code License / OneWay NonCommercial | solo para investigación o evaluación |
| **AudioLDM 2** | CC BY-NC-SA 4.0 | no comercial y «compartir igual»; además es sobre todo texto a audio |
| **Stable Audio Open 1.0** | Stability AI Community License, con descarga cerrada | pide cuenta y datos de contacto; además genera audio nuevo, no restaura |
