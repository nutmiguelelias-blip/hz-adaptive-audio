"""Rellenar CORTES DIGITALES (tramos de ceros exactos) con modelos de difusión: Moliner o AIDD.

Qué es un «corte digital»: un pedazo donde el audio vale exactamente 0, en medio de música. Pasa cuando
se pierden datos (un CD rayado que se lee mal, un archivo dañado, una transmisión que se cortó).

Lo que hacen los modelos es INVENTAR algo plausible para ese pedazo: no recuperan lo original
(mediciones en README.md: la forma de onda nunca se parece; el «color» del sonido sí).

Los modelos NO corren aquí: corren en su propia caja, con su propio Python, en la carpeta de modelos (ver TERCEROS.md).
Este archivo solo: (1) encuentra los cortes, (2) los prepara en el formato que se usó en las pruebas
selladas de los huecos (no incluidas en este repositorio), (3) llama al modelo, (4) pega lo inventado SOLO dentro del corte.

Regla «auto». Rondas 1 y 2: 3 grabaciones viejas, 15 huecos, eligió al mejor en 12. Ronda 3: 3 canciones
modernas, 6 huecos, eligió al mejor en 6. En total, 18 de 21. La mejor elección también depende de la grabación.
Las cifras de abajo son de las rondas 1 y 2:
    corte < 125 ms -> Moliner (mejor en 5 de 6 huecos de 20-100 ms; tarda ~15-30 min por corte)
    corte >= 125 ms -> AIDD   (mejor en 7 de 9 huecos de 150-300 ms; tarda ~3,5 min por corte)
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

import explorador as ex

# ------------------------------------------------------------------ dónde viven los modelos (fuera del repo)
# Ver TERCEROS.md: cada quien baja los modelos y arma esta carpeta. Se puede cambiar con variables de entorno.
# .resolve() vuelve absolutas las rutas relativas: los modelos corren con su carpeta como «carpeta actual»,
# y una ruta relativa se leería desde ahí (y se perdería).
MODELOS = Path(os.environ.get("MODELOS_HUECOS", Path(__file__).resolve().parent / "modelos")).resolve()
PY_MOLINER = Path(os.environ.get("PYTHON_MOLINER", MODELOS / "entorno-moliner" / "Scripts" / "python.exe")).resolve()
PY_AIDD = Path(os.environ.get("PYTHON_AIDD", MODELOS / "entorno-aidd" / "Scripts" / "python.exe")).resolve()
PESOS_MOLINER = MODELOS / "cuarentena" / "maestro_22k_8s-750000.pt"
PESOS_AIDD = MODELOS / "cuarentena" / "checkpoint_maestro.pth"
TOK_AIDD = MODELOS / "cuarentena" / "wavtokenizer_medium_music_audio_320_24k.ckpt"
CFG_AIDD = MODELOS / "cuarentena" / "wavtokenizer_mediumdata_music_audio_frame75_3s_nq1_code4096_dim512_kmeans200_attn.yaml"

HZ_MOLINER = 22050
LARGO_MOLINER = 184184            # ventana del modelo (8,35 s a 22,05 kHz); igual que en las pruebas selladas
HZ_AIDD = 24000
RELLENO_S = 5.0                   # silencio que se agrega a los lados para que la ventana nunca se salga

CORTE_MIN_MS = 5                  # menos que esto lo arregla el relleno de chasquidos de siempre
CORTE_MAX_MS = 1000               # más que esto probablemente es un silencio de verdad (una pausa)
FRONTERA_MS = 125                 # regla «auto»: debajo Moliner, arriba AIDD (ver README.md)


def cambiar_hz(x, desde, hasta):
    """Cambia la frecuencia de muestreo usando ffmpeg (el Python del proyecto no tiene scipy).
    Analogía: es como volver a dibujar la misma curva en papel con cuadrícula más fina o más gruesa."""
    if desde == hasta:
        return np.asarray(x, float).copy()
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f64le", "-ar", str(desde), "-ac", "1", "-i", "pipe:0",
                        "-af", f"aresample={hasta}:filter_size=64", "-f", "f64le", "-ar", str(hasta), "pipe:1"],
                       input=np.asarray(x, "<f8").tobytes(), capture_output=True, check=True)
    return np.frombuffer(r.stdout, "<f8").copy()


def buscar_cortes(canal, hz, min_ms=CORTE_MIN_MS, max_ms=CORTE_MAX_MS):
    """Devuelve [(inicio, largo)] de tramos de ceros exactos que parecen cortes y no silencios de verdad."""
    canal = np.asarray(canal)
    cortes = []
    for i0, fin in ex.tramos(canal == 0):            # ex.tramos da (inicio, fin), con fin excluido
        n = fin - i0
        if not (min_ms * hz / 1000 <= n <= max_ms * hz / 1000):
            continue
        if i0 == 0 or i0 + n >= len(canal):           # pegado al principio o al final: es silencio del archivo
            continue
        lado = int(0.05 * hz)                          # 50 ms a cada lado
        antes, despues = canal[max(0, i0 - lado):i0], canal[i0 + n:i0 + n + lado]
        # si alrededor también casi no hay sonido, es una pausa de verdad, no un corte
        if np.sqrt(np.mean(antes.astype(float) ** 2)) < 30 or np.sqrt(np.mean(despues.astype(float) ** 2)) < 30:
            continue
        cortes.append((int(i0), int(n)))
    return cortes


def elegir(n, hz, modo):
    if modo in ("moliner", "aidd"):
        return modo
    return "moliner" if n * 1000 / hz < FRONTERA_MS else "aidd"


def _faltan_modelos(cuales):
    falta = []
    mio = MODELOS / "mio"
    if "moliner" in cuales:
        falta += [p for p in (PY_MOLINER, PESOS_MOLINER, mio / "moliner_rellenar.py", mio / "wandb.py",
                              MODELOS / "moliner-codigo") if not p.exists()]
    if "aidd" in cuales:
        falta += [p for p in (PY_AIDD, PESOS_AIDD, TOK_AIDD, CFG_AIDD, mio / "aidd_rellenar.py",
                              MODELOS / "aidd-codigo", MODELOS / "aidd-codigo" / "tokenizer") if not p.exists()]
    return falta


def rellenar(muestras, hz, modo="auto", carpeta=None, avisar=print):
    """muestras: enteros (cuadros, canales). Devuelve (nuevas muestras, informe).
    modo: auto | moliner | aidd. carpeta: dónde dejar los archivos de trabajo (si no, una temporal)."""
    t0 = time.time()
    salida = np.asarray(muestras).astype(np.int64).copy()
    trabajo = []                                           # (canal, inicio, largo, modelo)
    for k in range(salida.shape[1]):
        for i0, n in buscar_cortes(salida[:, k], hz):
            trabajo.append((k, i0, n, elegir(n, hz, modo)))
    informe = {"modo": modo, "cortes": [{"canal": k, "inicio_s": round(i0 / hz, 3), "ms": round(n * 1000 / hz, 1),
                                         "modelo": m} for k, i0, n, m in trabajo]}
    if not trabajo:
        informe["nota"] = "no se encontraron cortes digitales"
        return salida, informe
    falta = _faltan_modelos({m for *_, m in trabajo})
    if falta:
        raise SystemExit("Faltan archivos de los modelos (ver TERCEROS.md):\n  "
                         + "\n  ".join(map(str, falta)))

    temporal = carpeta is None
    carpeta = Path(tempfile.mkdtemp(prefix="huecos-ia-")) if temporal else Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    pad = int(RELLENO_S * hz)
    try:
        # 1. preparar: un WAV mono por canal (con silencio a los lados) y un «caso» por corte
        casos = []
        for k in range(salida.shape[1]):
            ex.escribir_wav(carpeta / f"{k:02d}-verdad.wav", np.pad(salida[:, k], pad), hz)
        corto = {}
        for j, (k, i0, n, m) in enumerate(trabajo):
            nombre = f"{k:02d}-c{j:03d}"
            casos.append({"caso": nombre, "grabacion": f"{k:02d}", "hz": hz, "inicio": i0 + pad, "largo": n,
                          "modelo": m})
            if m == "moliner":                             # mismo cálculo que en las pruebas selladas
                if k not in corto:
                    corto[k] = cambiar_hz(np.pad(salida[:, k], pad).astype(float), hz, HZ_MOLINER)
                c0 = int(round((i0 + pad) * HZ_MOLINER / hz)); cn = int(np.ceil(n * HZ_MOLINER / hz)) + 2
                v0 = c0 + cn // 2 - LARGO_MOLINER // 2
                ventana = np.zeros(LARGO_MOLINER)
                trozo = corto[k][max(0, v0):v0 + LARGO_MOLINER] / 32768.0
                ventana[max(0, -v0):max(0, -v0) + len(trozo)] = trozo
                mascara = np.ones(LARGO_MOLINER); mascara[c0 - 1 - v0:c0 - 1 - v0 + cn] = 0
                np.savez(carpeta / f"{nombre}.moliner-entrada.npz", y=ventana * mascara, mascara=mascara,
                         v0=v0, hz=HZ_MOLINER)
        # AIDD lee casos.json: solo se le pasan los suyos
        (carpeta / "casos.json").write_text(json.dumps([c for c in casos if c["modelo"] == "aidd"], indent=1),
                                            encoding="utf-8")

        # 2. correr cada modelo en su caja (los dos usan la tarjeta de video: uno después del otro)
        if any(c["modelo"] == "moliner" for c in casos):
            avisar(f"Moliner: {sum(c['modelo'] == 'moliner' for c in casos)} corte(s), ~15-30 min cada uno…")
            entorno = dict(os.environ, PYTHONPATH=str(MODELOS / "mio" / "paquetes"))
            _correr([str(PY_MOLINER), "-B", "mio/moliner_rellenar.py", str(carpeta), str(PESOS_MOLINER), "0"],
                    entorno, carpeta / "moliner.log")
        if any(c["modelo"] == "aidd" for c in casos):
            avisar(f"AIDD: {sum(c['modelo'] == 'aidd' for c in casos)} corte(s), ~3-4 min cada uno…")
            entorno = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            _correr([str(PY_AIDD), "-B", "mio/aidd_rellenar.py", str(carpeta), str(PESOS_AIDD), str(TOK_AIDD),
                     str(CFG_AIDD)], entorno, carpeta / "aidd.log")

        # 3. pegar lo inventado SOLO dentro de cada corte
        for c, (k, i0, n, m) in zip(casos, trabajo):
            # «with» cierra cada .npz al terminar: en Windows un archivo abierto no se deja borrar
            if m == "moliner":
                with np.load(carpeta / f"{c['caso']}.moliner-salida.npz") as d:
                    hz_m, ini, pred = HZ_MOLINER, int(d["v0"]), d["pred"]
            else:
                with np.load(carpeta / f"{c['caso']}.aidd-salida.npz") as d:
                    hz_m, ini, pred = HZ_AIDD, int(d["inicio_24k"]), d["pred"]
            # se reconstruye solo un pedazo alrededor del corte (más rápido que remuestrear todo)
            margen = int(0.5 * hz_m)
            a0 = max(0, int((i0 + pad) * hz_m / hz) - margen)
            a1 = int((i0 + pad + n) * hz_m / hz) + margen
            pedazo = np.zeros(a1 - a0)
            p0, p1 = max(a0, ini), min(a1, ini + len(pred))
            pedazo[p0 - a0:p1 - a0] = pred[p0 - ini:p1 - ini] * 32768.0
            arriba = cambiar_hz(pedazo, hz_m, hz)
            # posición de i0 dentro de «arriba»
            desde = i0 + pad - int(round(a0 * hz / hz_m))
            salida[i0:i0 + n, k] = np.clip(np.round(arriba[desde:desde + n]), -32768, 32767).astype(np.int64)
    except BaseException:
        avisar(f"Algo falló; los archivos de trabajo se quedan para revisarlos en: {carpeta}")
        raise
    if temporal:                                           # todo salió bien: se borra la carpeta temporal
        shutil.rmtree(carpeta, ignore_errors=True)
    informe["segundos_de_trabajo"] = round(time.time() - t0, 1)
    informe["aviso"] = "lo que hay dentro de cada corte es INVENTADO (plausible), no lo original"
    return salida, informe


def _correr(orden, entorno, bitacora):
    with open(bitacora, "w", encoding="utf-8", errors="replace") as log:
        r = subprocess.run(orden, cwd=MODELOS, env=entorno, stdout=log, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise SystemExit(f"El modelo falló (código {r.returncode}). Mira la bitácora: {bitacora}")
