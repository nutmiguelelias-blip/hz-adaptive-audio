"""Explorador de universos: reconstruye sonido dañado escogiendo, entre todos los originales
posibles, el más probable.

En sencillo:
- Un sonido dañado (un disco viejo, un audio con pocos bits, un audio saturado) pudo salir de
  muchísimos originales distintos. Esos son los «universos posibles».
- Ninguna herramienta puede saber con certeza cuál era el original: varios universos dan
  exactamente el mismo daño. El explorador escoge el MÁS PROBABLE usando dos cosas que sabemos
  de la música:
    1. Cada muestra se parece a las anteriores (se puede predecir, como en FLAC).
    2. La música tonal concentra su energía en pocas frecuencias a la vez (en el espectrograma
       casi todo está vacío, salvo en percusión o ruido).
- Regla de oro (consistencia): lo que entrega es un universo posible de verdad. Si a la
  reconstrucción le aplicas otra vez el mismo daño, sale idéntica, bit a bit, al audio dañado.

Daños que sabe tratar:
  bits       se perdieron los bits de abajo de cada muestra (cuantización)
  recorte    se perdió lo que pasaba de un techo (saturación)
  chasquidos se perdieron algunas muestras (rayones de un disco)

Uso:
  python -B explorador.py chasquidos <entrada.wav> <salida.wav>
  python -B explorador.py bits       <entrada.wav> <salida.wav> --perdidos 8
  python -B explorador.py recorte    <entrada.wav> <salida.wav> --techo 12000

Las ideas vienen de trabajos publicados de predicción lineal y restauración de audio.
"""

import argparse
import time
import wave

import numpy as np

# ======================================================================= 1. Leer y escribir WAV


def leer_wav(ruta):
    """Devuelve (muestras, frecuencia). muestras: enteros de forma (cuadros, canales)."""
    with wave.open(str(ruta), "rb") as w:
        if w.getsampwidth() != 2:
            raise SystemExit("El explorador solo lee WAV PCM de 16 bits.")
        canales, hz = w.getnchannels(), w.getframerate()
        datos = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    return datos.reshape(-1, canales).astype(np.int64), hz


def escribir_wav(ruta, muestras, hz):
    """Escribe un WAV PCM de 16 bits. muestras: enteros (cuadros, canales) o (cuadros,)."""
    m = np.asarray(muestras)
    if m.ndim == 1:
        m = m[:, None]
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(m.shape[1])
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(np.clip(m, -32768, 32767).astype("<i2").tobytes())


# ======================================================================= 2. Herramientas de señal

N_VENTANA, SALTO = 2048, 512
# Ventana de Hann normalizada: con traslape de 3/4, la suma de sus cuadrados vale 1 en cada
# muestra, así que ir al espectrograma y volver no cambia nada (un «marco ajustado»).
VENTANA = np.sin(np.pi * np.arange(N_VENTANA) / N_VENTANA) ** 2 / np.sqrt(1.5)
POTENCIA_VENTANA = float(np.mean(VENTANA ** 2))          # = 1/4


def stft(x):
    """Espectrograma de una señal 1-D: una fila por cada «foto» de 2048 muestras."""
    x = np.asarray(x, dtype=float)
    relleno = np.pad(x, (N_VENTANA, N_VENTANA + (-len(x)) % SALTO))
    n_marcos = 1 + (len(relleno) - N_VENTANA) // SALTO
    indices = np.arange(N_VENTANA)[None, :] + SALTO * np.arange(n_marcos)[:, None]
    return np.fft.rfft(relleno[indices] * VENTANA, norm="ortho")


def istft(C, largo):
    """Regresa del espectrograma a la señal (suma con traslape)."""
    marcos = np.fft.irfft(C, n=N_VENTANA, norm="ortho") * VENTANA
    salida = np.zeros(N_VENTANA + SALTO * (len(C) - 1))
    for k in range(len(C)):
        salida[k * SALTO:k * SALTO + N_VENTANA] += marcos[k]
    return salida[N_VENTANA:N_VENTANA + largo]


def tramos(mascara):
    """Lista de (inicio, fin) de cada tramo seguido de True (el fin no se incluye)."""
    m = np.concatenate([[0], np.asarray(mascara, dtype=np.int8), [0]])
    cambios = np.diff(m)
    return list(zip(np.flatnonzero(cambios == 1).tolist(), np.flatnonzero(cambios == -1).tolist()))


def levinson(r, orden):
    """Coeficientes de predicción c con x̂[n] = c1·x[n-1] + … + cp·x[n-p] (Levinson-Durbin)."""
    a = np.zeros(orden + 1)
    a[0] = 1.0
    error = r[0]
    for i in range(1, orden + 1):
        if error <= 1e-12 * r[0]:
            break
        k = -(r[i] + np.dot(a[1:i], r[i - 1:0:-1])) / error
        a[1:i] = a[1:i] + k * a[i - 1:0:-1]
        a[i] = k
        error *= 1.0 - k * k
    return -a[1:]


def modelo_ar(segmentos, orden, suavizado=1e-5, con_varianza=False):
    """Modelo de predicción («autorregresivo») estimado con tramos limpios de la señal.

    Busca los coeficientes c que mejor predicen cada muestra con las `orden` anteriores, por
    mínimos cuadrados («método de covarianza»). Con tramos cortos es mucho más fiel que la
    autocorrelación (que rellena con ceros los bordes y se equivoca).
    Con `con_varianza=True` también devuelve el tamaño típico de la sorpresa (su varianza).
    """
    historias, objetivos = [], []
    for s in segmentos:
        s = np.asarray(s, dtype=float)
        if len(s) <= orden:
            continue
        indices = np.arange(orden, len(s))[:, None] - np.arange(1, orden + 1)[None, :]
        historias.append(s[indices])           # fila n: [s[n-1], s[n-2], …, s[n-orden]]
        objetivos.append(s[orden:])
    if not historias:
        return (np.zeros(orden), 0.0) if con_varianza else np.zeros(orden)
    H, y = np.concatenate(historias), np.concatenate(objetivos)
    G, b = H.T @ H, H.T @ y
    G[np.diag_indices(orden)] += suavizado * (np.trace(G) / orden + 1e-9)   # pizca de estabilidad
    c = np.linalg.solve(G, b)
    if con_varianza:
        return c, float(np.mean((y - H @ c) ** 2))
    return c


# ======================================================================= 3. Chasquidos

def rellenar_huecos(x, faltan, orden=48, contexto=256, vueltas=2, suavizado=1e-6, previo=0.3, seguridad=3.0):
    """Pone en cada muestra perdida el valor MÁS PROBABLE según la música de alrededor.

    Para un hueco de m muestras hay 65 536^m universos posibles. No se recorren uno por uno:
    con un modelo de predicción, el más probable es el que deja la «sorpresa» total más chica,
    y eso se resuelve con una cuenta de mínimos cuadrados (interpolación LSAR).
    """
    x = np.asarray(x, dtype=float).copy()
    faltan = np.asarray(faltan, dtype=bool)
    for ini, fin in tramos(faltan):
        a, b = max(0, ini - contexto), min(len(x), fin + contexto)
        ventana = x[a:b]                       # vista: escribir aquí escribe en x
        desconocidas = faltan[a:b]
        propias = np.zeros(b - a, dtype=bool)
        propias[ini - a:fin - a] = True
        otras = desconocidas & ~propias        # otros huecos que caen en la misma ventana
        largo = b - a
        if largo <= orden + 1:
            continue
        filas = np.arange(orden, largo)
        indice = np.arange(largo)
        conocidas = ~desconocidas
        # Adivinanza simple de respaldo: una línea recta entre las muestras buenas
        recta = np.interp(indice[desconocidas], indice[conocidas], ventana[conocidas])
        potencia_musica = float(np.mean(ventana[conocidas] ** 2)) + 1.0
        for vuelta in range(vueltas):
            # 1) Aprender cómo suena la música alrededor (solo con muestras confiables)
            limpias = ~desconocidas if vuelta == 0 else ~otras
            c, varianza_sorpresa = modelo_ar([ventana[s:e] for s, e in tramos(limpias)], orden, suavizado, True)
            filtro = np.r_[1.0, -c]
            # 2) Matriz de la sorpresa: cada fila es «muestra real − lo que se predijo»
            A = np.zeros((len(filas), largo))
            for k in range(orden + 1):
                A[np.arange(len(filas)), filas - k] = filtro[k]
            # 3) El universo más probable: el que hace mínima la sorpresa total, sabiendo además
            #    que los volúmenes absurdos son improbables (previo bayesiano hacia la recta, con
            #    peso = sorpresa típica / volumen típico de la música).
            peso = previo * np.sqrt(max(varianza_sorpresa, 1e-6) / potencia_musica)
            n_desc = int(desconocidas.sum())
            matriz = np.vstack([A[:, desconocidas], peso * np.eye(n_desc)])
            lado = np.concatenate([-A[:, conocidas] @ ventana[conocidas], peso * recta])
            solucion, *_ = np.linalg.lstsq(matriz, lado, rcond=None)
            # 4) Red de seguridad: si la reparación sale mucho más fuerte que la música de alrededor,
            #    es un universo absurdo; se usa la recta.
            if np.sqrt(np.mean(solucion ** 2)) > seguridad * np.sqrt(potencia_musica):
                solucion = recta
            ventana[desconocidas] = solucion
    return x


def detectar_chasquidos(x, orden=32, umbral=2.5, bloque=4096):
    """Marca las muestras rotas: donde la sorpresa es enorme mirando hacia adelante Y hacia atrás.

    La música se puede predecir; un rayón no. Un chasquido deja una sorpresa gigante en las dos
    direcciones del tiempo justo donde está (técnica del residuo de predicción).
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    marca = np.zeros(n, dtype=bool)
    for ini in range(0, n, bloque):
        a, b = max(0, ini - 2 * orden), min(n, ini + bloque + 2 * orden)
        trozo = x[a:b]
        c = modelo_ar([trozo], orden)
        filtro = np.r_[1.0, -c]
        adelante = np.convolve(trozo, filtro)[:len(trozo)]
        atras = np.convolve(trozo[::-1], filtro)[:len(trozo)][::-1]
        centro = slice(orden, max(orden + 1, len(trozo) - orden))
        escala_a = 1.4826 * np.median(np.abs(adelante[centro])) + 1e-9   # «tamaño normal» de la sorpresa
        escala_b = 1.4826 * np.median(np.abs(atras[centro])) + 1e-9
        rotas = (np.abs(adelante) > umbral * escala_a) & (np.abs(atras) > umbral * escala_b)
        desde, hasta = ini - a, ini - a + min(bloque, n - ini)
        marca[ini:ini + (hasta - desde)] |= rotas[desde:hasta]
    return ensanchar(cerrar(marca, 4), 2)


def cerrar(marca, hueco):
    """Une tramos marcados separados por menos de `hueco` muestras."""
    marca = marca.copy()
    t = tramos(marca)
    for (_, fin1), (ini2, _) in zip(t, t[1:]):
        if ini2 - fin1 < hueco:
            marca[fin1:ini2] = True
    return marca


def ensanchar(marca, cuanto):
    """Agranda cada tramo marcado `cuanto` muestras por cada lado."""
    salida = marca.copy()
    for d in range(1, cuanto + 1):
        salida[:-d] |= marca[d:]
        salida[d:] |= marca[:-d]
    return salida


def reparar_chasquidos(muestras, mascara=None, orden=48, umbral=2.5, orden_deteccion=32, previo=None, **ajustes):
    """Repara chasquidos en todos los canales. Si no se da la máscara, la detecta (a ciegas).
    Los canales comparten la máscara (simplificación: en muchos discos un rayón suena en los dos
    lados, aunque en estéreo a veces domina en uno solo).
    Ajustes congelados el 10/12/2026 con el audio de desarrollo A1 (nunca con M1 ni M2):
    con mapa, previo suave (0,3); a ciegas, previo fuerte (10): sin saber bien dónde está el
    rayón conviene ser prudente y no alejarse mucho de la línea recta."""
    muestras = np.asarray(muestras)
    if previo is None:
        previo = 0.3 if mascara is not None else 10.0
    if mascara is None:
        mascara = np.zeros(len(muestras), dtype=bool)
        for canal in range(muestras.shape[1]):
            mascara |= detectar_chasquidos(muestras[:, canal], orden_deteccion, umbral)
    salida = np.empty(muestras.shape, dtype=float)
    for canal in range(muestras.shape[1]):
        salida[:, canal] = rellenar_huecos(muestras[:, canal], mascara, orden, previo=previo, **ajustes)
    salida = np.clip(np.round(salida), -32768, 32767).astype(np.int64)
    salida[~mascara] = muestras[~mascara]       # lo que no estaba roto no se toca
    return salida, mascara


# ======================================================================= 4. Bits perdidos y recorte

def proyectar(x, abajo, arriba):
    """Regresa cada muestra a su caja de universos posibles (si se salió, se pega al borde)."""
    return np.minimum(np.maximum(x, abajo), arriba)


def explorar_con_escasez(inicio, abajo, arriba, ruido, iteraciones, nivel_relativo=0.1):
    """Busca, dentro de las cajas [abajo, arriba], la señal más «musical».

    Cada vuelta: (1) en el espectrograma baja un poquito lo que se parece al ruido del daño y deja
    la música (regla tipo Wiener); (2) regresa cada muestra a su caja de universos posibles.
    `ruido`: potencia del ruido por coeficiente. En A1, muchas vueltas suaves (nivel 0,1) ganaron
    a pocas fuertes: limpiar de golpe también borra música.
    """
    x = proyectar(np.asarray(inicio, dtype=float), abajo, arriba)
    nivel = ruido * nivel_relativo
    for i in range(iteraciones):
        C = stft(x)
        potencia = np.abs(C) ** 2
        ganancia = np.maximum(0.0, 1.0 - nivel / np.maximum(potencia, 1e-12))
        x = proyectar(istft(C * ganancia, len(x)), abajo, arriba)
    return x


def a_enteros_en_caja(x, abajo, arriba):
    """Redondea a enteros sin salirse de la caja (la entrega sigue siendo un universo posible)."""
    return proyectar(np.round(x), np.ceil(abajo), np.floor(arriba)).astype(np.int64)


def reparar_bits(muestras, perdidos, iteraciones=None):
    """Cada muestra perdió sus `perdidos` bits de abajo: vive en una caja de 2^perdidos valores.
    Más daño, más vueltas: 10 vueltas con 8 bits perdidos, 20 con 12 (ajustado solo con A1)."""
    if iteraciones is None:
        iteraciones = max(2, round(2.5 * (perdidos - 4)))
    paso = 1 << perdidos
    piso = (np.asarray(muestras) // paso) * paso
    abajo, arriba = piso.astype(float), (piso + paso - 1).astype(float)
    ruido = paso ** 2 / 12.0 * POTENCIA_VENTANA       # potencia del error del punto medio por coeficiente
    salida = np.empty(piso.shape, dtype=np.int64)
    for canal in range(piso.shape[1]):
        medio = (abajo[:, canal] + arriba[:, canal]) / 2
        x = explorar_con_escasez(medio, abajo[:, canal], arriba[:, canal], ruido, iteraciones)
        salida[:, canal] = a_enteros_en_caja(x, abajo[:, canal], arriba[:, canal])
    return salida


def reparar_recorte(muestras, techo, iteraciones=60):
    """Lo que pasaba del techo se perdió: esas muestras valen el techo o más (con su signo)."""
    y = np.asarray(muestras)
    arriba_rec, abajo_rec = y >= techo, y <= -techo
    abajo = np.where(arriba_rec, techo, np.where(abajo_rec, -32768, y)).astype(float)
    arriba = np.where(abajo_rec, -techo, np.where(arriba_rec, 32767, y)).astype(float)
    salida = np.empty(y.shape, dtype=np.int64)
    for canal in range(y.shape[1]):
        x = proyectar(y[:, canal].astype(float), abajo[:, canal], arriba[:, canal])
        # Escasez con umbral duro que baja poco a poco (idea del «IHT consistente»): primero solo
        # las frecuencias más fuertes, luego más, siempre regresando a la caja.
        C = stft(x)
        maximo = float(np.max(np.abs(C))) or 1.0
        for i in range(iteraciones):
            umbral = maximo * 10 ** (-1.0 - 3.0 * i / max(1, iteraciones - 1))
            C = stft(x)
            C[np.abs(C) < umbral] = 0
            x = proyectar(istft(C, len(x)), abajo[:, canal], arriba[:, canal])
        salida[:, canal] = a_enteros_en_caja(x, abajo[:, canal], arriba[:, canal])
    return salida


# ======================================================================= 5. Uso por consola

def main():
    p = argparse.ArgumentParser(description="Explorador de universos: repara sonido dañado.")
    p.add_argument("dano", choices=["chasquidos", "bits", "recorte"])
    p.add_argument("entrada")
    p.add_argument("salida")
    p.add_argument("--perdidos", type=int, default=8, help="bits perdidos por muestra (daño «bits»)")
    p.add_argument("--techo", type=int, help="valor donde se recortó (daño «recorte»); si falta, el máximo")
    args = p.parse_args()
    muestras, hz = leer_wav(args.entrada)
    t0 = time.perf_counter()
    if args.dano == "chasquidos":
        salida, mascara = reparar_chasquidos(muestras)
        detalle = f"{int(mascara.sum())} muestras reparadas en {len(tramos(mascara))} chasquidos"
    elif args.dano == "bits":
        salida = reparar_bits(muestras, args.perdidos)
        detalle = f"{2 ** args.perdidos} universos posibles por muestra"
    else:
        techo = args.techo or int(np.abs(muestras).max())
        salida = reparar_recorte(muestras, techo)
        detalle = f"{int((np.abs(muestras) >= techo).sum())} muestras recortadas en {techo}"
    escribir_wav(args.salida, salida, hz)
    print(f"Listo en {time.perf_counter() - t0:.1f} s: {detalle}.")


if __name__ == "__main__":
    main()
