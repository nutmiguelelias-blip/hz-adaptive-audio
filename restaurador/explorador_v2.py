"""Explorador, versión 2: el mismo relleno de chasquidos, pero que se revisa solo.

Por qué existe: en las grabaciones viejas, la versión 1 (explorador.py, sellada; aquí no se toca)
puso chasquidos nuevos. Un diagnóstico (no incluido aquí) encontró la causa:
  1. La cuenta de un hueco reescribía también los huecos vecinos; el último en escribir ganaba.
  2. Esos vecinos quedaban en el borde de la ventana, donde el modelo no tiene a quién mirar.
  3. Con menos ecuaciones que números por aprender, el modelo se lo aprendía de memoria, su error
     parecía cero y el «previo» (el resorte que jala hacia la recta) dejaba de jalar.
  4. El freno miraba el promedio de toda la ventana, y la segunda vuelta deshacía el freno.

Qué cambia (cada cambio responde a una causa):
  1. Cada ventana escribe SOLO su propio hueco.
  2. Si hay menos de 2 × 48 ecuaciones para aprender, se usa la línea recta.
  3. El resorte nunca se suelta: la sorpresa del modelo cuenta, como mínimo, 1/10 000 del
     volumen de la música (a ciegas, el peso del previo nunca baja de 0,1).
  4. El freno revisa CADA hueco: si lo que puso es más del doble de lo más fuerte que hay
     alrededor (solo muestras buenas, 200 a cada lado), usa la recta. Si frena en la primera
     vuelta, no hay segunda; si frena en la segunda, se queda lo de la primera (que ya pasó).
  5. Al final, una autorrevisión vuelve a mirar todos los huecos con la misma regla y cuenta
     cuántos corrigió. Es un segundo cinturón: no debería encontrar nada.

La detección de chasquidos es la misma de la versión 1 (no se cambió).
"""

import numpy as np

import explorador as ex

MINIMO_ECUACIONES = 2          # veces el orden del modelo
PISO_SORPRESA = 1e-4           # la sorpresa nunca cuenta menos que esto × el volumen de la música
VECES = 2.0                    # un hueco «se sale» si pasa de 2 veces lo más fuerte de alrededor
VECINDAD = 200                 # muestras buenas que se miran a cada lado


def tope_de_alrededor(x, faltan, ini, fin, vecindad=VECINDAD):
    """Lo más fuerte entre las muestras buenas de alrededor de un hueco (al menos 1)."""
    a, b = max(0, ini - vecindad), min(len(x), fin + vecindad)
    cerca = np.r_[x[a:ini][~faltan[a:ini]], x[fin:b][~faltan[fin:b]]]
    return max(float(np.max(np.abs(cerca))) if len(cerca) else 0.0, 1.0)


def recta_de_todo(x, faltan):
    """La línea recta de TODOS los huecos de una vez (entre las muestras buenas más cercanas)."""
    buenas = np.flatnonzero(~faltan)
    if len(buenas) == 0:
        return np.zeros(len(x))
    return np.interp(np.arange(len(x)), buenas, np.asarray(x, dtype=float)[buenas])


def rellenar_huecos_v2(x, faltan, orden=48, contexto=256, vueltas=2, suavizado=1e-6, previo=10.0,
                       seguridad=3.0):
    """Como explorador.rellenar_huecos, con los 5 cambios. Devuelve (señal, cuántos huecos por motivo)."""
    x = np.asarray(x, dtype=float)
    faltan = np.asarray(faltan, dtype=bool)
    salida = x.copy()
    rectas = recta_de_todo(x, faltan)              # se calcula una sola vez (es rápido así)
    motivos = {"modelo": 0, "modelo: solo 1 vuelta": 0, "recta: pocas ecuaciones": 0, "recta: se salía": 0,
               "recta: muy fuerte": 0, "recta: ventana corta": 0}
    for ini, fin in ex.tramos(faltan):
        a, b = max(0, ini - contexto), min(len(x), fin + contexto)
        ventana = x[a:b].copy()                    # copia: la ventana ya no escribe en x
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
        filas, indice, conocidas = np.arange(orden, largo), np.arange(largo), ~desconocidas
        recta = np.interp(indice[desconocidas], indice[conocidas], ventana[conocidas])
        potencia_musica = float(np.mean(ventana[conocidas] ** 2)) + 1.0
        tope = tope_de_alrededor(x, faltan, ini, fin)
        resultado, motivo = None, "modelo"
        for vuelta in range(vueltas):
            limpias = ~desconocidas if vuelta == 0 else ~otras
            tramos_limpios = [ventana[s:e] for s, e in ex.tramos(limpias)]
            ecuaciones = sum(max(0, len(t) - orden) for t in tramos_limpios)
            if ecuaciones < MINIMO_ECUACIONES * orden:                     # cambio 2
                motivo = "recta: pocas ecuaciones"
                break
            c, sorpresa = ex.modelo_ar(tramos_limpios, orden, suavizado, True)
            sorpresa = max(sorpresa, PISO_SORPRESA * potencia_musica)       # cambio 3
            filtro = np.r_[1.0, -c]
            A = np.zeros((len(filas), largo))
            for k in range(orden + 1):
                A[np.arange(len(filas)), filas - k] = filtro[k]
            peso = previo * np.sqrt(sorpresa / potencia_musica)
            n_desc = int(desconocidas.sum())
            matriz = np.vstack([A[:, desconocidas], peso * np.eye(n_desc)])
            lado = np.concatenate([-A[:, conocidas] @ ventana[conocidas], peso * recta])
            solucion, *_ = np.linalg.lstsq(matriz, lado, rcond=None)
            propio = solucion[propias[desconocidas]]                       # solo lo de este hueco
            if np.max(np.abs(propio)) > VECES * tope:                      # cambio 4
                motivo = "recta: se salía"
                break
            if np.sqrt(np.mean(propio ** 2)) > seguridad * np.sqrt(potencia_musica):
                motivo = "recta: muy fuerte"
                break
            ventana[desconocidas] = solucion           # para la segunda vuelta (aprender con su hueco)
            resultado = propio
        if resultado is None:
            salida[ini:fin] = recta_propia                                 # frenó en la primera vuelta
            motivos[motivo] += 1
        else:
            salida[ini:fin] = resultado                                    # cambio 1: solo su hueco
            motivos["modelo" if motivo == "modelo" else "modelo: solo 1 vuelta"] += 1
    return salida, motivos


def autorrevision(original, reparado, faltan):
    """Cambio 5: vuelve a mirar cada hueco con la misma regla. Devuelve (señal, lista de corregidos)."""
    salida = np.asarray(reparado, dtype=float).copy()
    original = np.asarray(original, dtype=float)
    corregidos = []
    rectas = recta_de_todo(original, faltan)
    for ini, fin in ex.tramos(faltan):
        tope = tope_de_alrededor(original, faltan, ini, fin)
        if np.max(np.abs(salida[ini:fin])) > VECES * tope:
            salida[ini:fin] = rectas[ini:fin]
            corregidos.append({"inicio": int(ini), "largo": int(fin - ini), "tope": round(tope)})
    return salida, corregidos


def reparar_chasquidos_v2(muestras, mascara=None, orden=48, umbral=2.5, orden_deteccion=32, previo=None):
    """Como explorador.reparar_chasquidos, con el relleno v2 y la autorrevisión.
    Devuelve (muestras reparadas, máscara, informe)."""
    muestras = np.asarray(muestras)
    if previo is None:
        previo = 0.3 if mascara is not None else 10.0           # los mismos ajustes de la versión 1
    if mascara is None:
        mascara = np.zeros(len(muestras), dtype=bool)
        for canal in range(muestras.shape[1]):
            mascara |= ex.detectar_chasquidos(muestras[:, canal], orden_deteccion, umbral)
    salida = np.empty(muestras.shape, dtype=float)
    informe = {"huecos": len(ex.tramos(mascara)), "por_canal": []}
    for canal in range(muestras.shape[1]):
        relleno, motivos = rellenar_huecos_v2(muestras[:, canal], mascara, orden, previo=previo)
        revisado, corregidos = autorrevision(muestras[:, canal], relleno, mascara)
        salida[:, canal] = revisado
        informe["por_canal"].append({"motivos": motivos, "autorrevision_corrigio": len(corregidos),
                                     "corregidos": corregidos[:20]})
    salida = np.clip(np.round(salida), -32768, 32767).astype(np.int64)
    salida[~mascara] = muestras[~mascara]                       # lo que no estaba roto no se toca
    return salida, mascara, informe
