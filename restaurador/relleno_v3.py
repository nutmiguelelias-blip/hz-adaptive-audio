"""Relleno v3: la v2 (explorador_v2.py, sellada; aquí no se toca) con UN cambio en el «cambio 3».

El hueco que se encontró en las pruebas de la v2: el piso de la sorpresa (1e-4 × volumen de la música) mantiene el
resorte hacia la línea recta. En música con «precipicio» (M2) la sorpresa real queda muy por debajo
del piso, y el resorte jala de más.

Cambio de la v3 (se eligió con datos de desarrollo): el piso solo actúa cuando hay POCAS ecuaciones
(menos de PISO_SOLO_HASTA × orden), que es justo la causa 3 del diagnóstico de la v1 («con pocas
ecuaciones el modelo se lo aprende de memoria y su sorpresa parece cero»). Con muchas ecuaciones la
sorpresa medida es honesta y se usa tal cual. Los cambios 1, 2, 4 y 5 quedan idénticos.

Todo lo demás se reutiliza de explorador_v2 (tope_de_alrededor, recta_de_todo, autorrevision).
"""

import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent         # la carpeta de este archivo
if str(PROYECTO) not in sys.path:
    sys.path.insert(0, str(PROYECTO))

import numpy as np                       # noqa: E402

import explorador as ex                  # noqa: E402
import explorador_v2 as ex2              # noqa: E402

PISO_SORPRESA = ex2.PISO_SORPRESA        # el mismo número de la v2 (1e-4)
PISO_SOLO_HASTA = 4                      # v3: el piso solo cuenta con menos de 4 × orden ecuaciones


def rellenar_huecos_v3(x, faltan, orden=48, contexto=256, vueltas=2, suavizado=1e-6, previo=10.0,
                       seguridad=3.0, piso=PISO_SORPRESA, piso_solo_hasta=PISO_SOLO_HASTA):
    """Igual que ex2.rellenar_huecos_v2, salvo el cambio 3 (ver arriba).
    piso_solo_hasta=None -> el piso actúa siempre (como la v2). Devuelve (señal, motivos)."""
    x = np.asarray(x, dtype=float)
    faltan = np.asarray(faltan, dtype=bool)
    salida = x.copy()
    rectas = ex2.recta_de_todo(x, faltan)
    motivos = {"modelo": 0, "modelo: solo 1 vuelta": 0, "recta: pocas ecuaciones": 0, "recta: se salía": 0,
               "recta: muy fuerte": 0, "recta: ventana corta": 0, "recta: ventana sin datos buenos": 0}
    for ini, fin in ex.tramos(faltan):
        a, b = max(0, ini - contexto), min(len(x), fin + contexto)
        ventana = x[a:b].copy()
        desconocidas = faltan[a:b]
        propias = np.zeros(b - a, dtype=bool)
        propias[ini - a:fin - a] = True
        otras = desconocidas & ~propias
        largo = b - a
        recta_propia = rectas[ini:fin]
        if largo <= orden + 1:
            salida[ini:fin] = recta_propia
            motivos["recta: ventana corta"] += 1
            continue
        if not (~desconocidas).any():               # toda la ventana está dañada: no hay de dónde predecir
            salida[ini:fin] = recta_propia
            motivos["recta: ventana sin datos buenos"] += 1
            continue
        filas, indice, conocidas = np.arange(orden, largo), np.arange(largo), ~desconocidas
        recta = np.interp(indice[desconocidas], indice[conocidas], ventana[conocidas])
        potencia_musica = float(np.mean(ventana[conocidas] ** 2)) + 1.0
        tope = ex2.tope_de_alrededor(x, faltan, ini, fin)
        resultado, motivo = None, "modelo"
        for vuelta in range(vueltas):
            limpias = ~desconocidas if vuelta == 0 else ~otras
            tramos_limpios = [ventana[s:e] for s, e in ex.tramos(limpias)]
            ecuaciones = sum(max(0, len(t) - orden) for t in tramos_limpios)
            if ecuaciones < ex2.MINIMO_ECUACIONES * orden:                 # cambio 2 (igual)
                motivo = "recta: pocas ecuaciones"
                break
            c, sorpresa = ex.modelo_ar(tramos_limpios, orden, suavizado, True)
            # ---- cambio 3 de la v3: el piso solo cuando hay pocas ecuaciones (riesgo de memorizar)
            if piso_solo_hasta is None or ecuaciones < piso_solo_hasta * orden:
                sorpresa = max(sorpresa, piso * potencia_musica)
            # ----
            filtro = np.r_[1.0, -c]
            A = np.zeros((len(filas), largo))
            for k in range(orden + 1):
                A[np.arange(len(filas)), filas - k] = filtro[k]
            peso = previo * np.sqrt(sorpresa / potencia_musica)
            n_desc = int(desconocidas.sum())
            matriz = np.vstack([A[:, desconocidas], peso * np.eye(n_desc)])
            lado = np.concatenate([-A[:, conocidas] @ ventana[conocidas], peso * recta])
            solucion, *_ = np.linalg.lstsq(matriz, lado, rcond=None)
            propio = solucion[propias[desconocidas]]                       # cambio 1 (igual)
            if np.max(np.abs(propio)) > ex2.VECES * tope:                  # cambio 4 (igual)
                motivo = "recta: se salía"
                break
            if np.sqrt(np.mean(propio ** 2)) > seguridad * np.sqrt(potencia_musica):
                motivo = "recta: muy fuerte"
                break
            ventana[desconocidas] = solucion
            resultado = propio
        if resultado is None:
            salida[ini:fin] = recta_propia
            motivos[motivo] += 1
        else:
            salida[ini:fin] = resultado
            motivos["modelo" if motivo == "modelo" else "modelo: solo 1 vuelta"] += 1
    return salida, motivos


def reparar_chasquidos_v3(muestras, mascara=None, orden=48, umbral=2.5, orden_deteccion=32, previo=None,
                          **opciones):
    """Como ex2.reparar_chasquidos_v2 (misma detección, misma autorrevisión = cambio 5), con el relleno v3.
    `opciones` pasa piso / piso_solo_hasta a rellenar_huecos_v3 (solo para medir alternativas)."""
    muestras = np.asarray(muestras)
    if previo is None:
        previo = 0.3 if mascara is not None else 10.0
    if mascara is None:
        mascara = np.zeros(len(muestras), dtype=bool)
        for canal in range(muestras.shape[1]):
            mascara |= ex.detectar_chasquidos(muestras[:, canal], orden_deteccion, umbral)
    salida = np.empty(muestras.shape, dtype=float)
    informe = {"huecos": len(ex.tramos(mascara)), "por_canal": []}
    for canal in range(muestras.shape[1]):
        relleno, motivos = rellenar_huecos_v3(muestras[:, canal], mascara, orden, previo=previo, **opciones)
        revisado, corregidos = ex2.autorrevision(muestras[:, canal], relleno, mascara)
        salida[:, canal] = revisado
        informe["por_canal"].append({"motivos": motivos, "autorrevision_corrigio": len(corregidos),
                                     "corregidos": corregidos[:20]})
    salida = np.clip(np.round(salida), -32768, 32767).astype(np.int64)
    salida[~mascara] = muestras[~mascara]
    return salida, mascara, informe
