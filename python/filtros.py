"""Etapas de prediccion del hechizo (todas con enteros, para que el
decodificador repita EXACTAMENTE las mismas cuentas que el codificador).

Cada etapa tiene una sola funcion con la bandera 'decodificar':
- al codificar recibe la senal y devuelve el error de prediccion;
- al decodificar recibe el error y devuelve la senal.
Asi las dos direcciones usan literalmente el mismo codigo de aprendizaje.

De donde viene cada idea (sin copiar codigo):
- prefiltro 31/32 y filtros NLMS de signo-signo en cascada, con pasos que
  se achican con la edad de la muestra: Monkey's Audio (Matthew T. Ashland).
- etapa cruzada entre canales: idea general de prediccion estereo adaptativa
  (Monkey's Audio y OptimFROG la usan); esta version concreta es propia.
"""
import numpy as np


def prefiltro(senal, decodificar):
    """Prediccion fija de primer orden: y[n] = x[n] - (31*x[n-1]) >> 5."""
    if not decodificar:
        x = np.asarray(senal, dtype=np.int64)
        y = x.copy()
        y[1:] -= (31 * x[:-1]) >> 5
        return y.tolist()
    salida = [0] * len(senal)
    ant = 0
    for n, v in enumerate(senal):
        ant = v + ((31 * ant) >> 5)
        salida[n] = ant
    return salida


def _desplazamientos_por_edad(N):
    """Cuanto se achica el paso de aprendizaje segun la edad de cada muestra.
    Edad 1: paso completo; edad 2: la mitad; edades 3 a 8: un cuarto; 9 o mas: un octavo."""
    edades = np.arange(N, 0, -1)
    sh = np.full(N, 3, dtype=np.int64)
    sh[edades <= 8] = 2
    sh[edades == 2] = 1
    sh[edades == 1] = 0
    return sh


def etapa_nlms(entrada, N, s, decodificar):
    """Filtro adaptativo de N coeficientes (signo-signo, estilo Monkey's Audio).

    prediccion = (suma de coef * entradas pasadas) >> s
    Si el error sale positivo, los coeficientes se mueven hacia donde la
    prediccion habria sido mas grande (y al reves si sale negativo).
    """
    total = len(entrada)
    h = np.zeros(total + N, dtype=np.int64)   # historia de la entrada (recortada a 16 bits)
    d = np.zeros(total + N, dtype=np.int64)   # paso de aprendizaje de cada muestra (con signo)
    w = np.zeros(N, dtype=np.int64)           # coeficientes del filtro
    sh = _desplazamientos_por_edad(N)
    rnd = 1 << (s - 1)
    prom = 0                                   # promedio movil de |entrada|
    salida = [0] * total
    punto = np.dot
    for n in range(total):
        i = n + N
        pred = (int(punto(w, h[n:i])) + rnd) >> s
        if decodificar:
            err = entrada[n]
            x = err + pred
            salida[n] = x
        else:
            x = entrada[n]
            err = x - pred
            salida[n] = err
        # aprender: mover los coeficientes segun el signo del error
        if err > 0:
            w += d[n:i] >> sh
        elif err < 0:
            w -= d[n:i] >> sh
        # paso de aprendizaje para esta muestra: mas grande si es una muestra "fuerte"
        a = x if x >= 0 else -x
        if a > prom * 3:
            dd = 32
        elif a > (prom * 4) // 3:
            dd = 16
        elif a:
            dd = 8
        else:
            dd = 0
        d[i] = -dd if x < 0 else dd
        h[i] = x if -32768 <= x <= 32767 else (32767 if x > 0 else -32768)
        prom += (a - prom) >> 4
    return salida


def _ventana_welch(W):
    """Ventana de Welch (una parabola) calculada SOLO con enteros, de 0 a 256."""
    D = W + 1
    n = np.arange(W, dtype=np.int64)
    t = 2 * n - (W - 1)
    return ((D * D - t * t) * 256) // (D * D)


def _levinson(r, p):
    """Levinson-Durbin con flotantes de Python (cuentas escalares IEEE, repetibles).
    Devuelve coeficientes a[1..p] para predecir x[n] ~ suma a[j]*x[n-j]."""
    a = [0.0] * (p + 1)
    err = r[0]
    if err <= 0.0:
        return a[1:]
    for i in range(1, p + 1):
        acc = r[i]
        for j in range(1, i):
            acc -= a[j] * r[i - j]
        k = acc / err
        if k >= 1.0 or k <= -1.0:
            break
        nuevo = a[:]
        nuevo[i] = k
        for j in range(1, i):
            nuevo[j] = a[j] - k * a[i - j]
        a = nuevo
        err *= (1.0 - k * k)
        if err <= 0.0:
            break
    return a[1:]


def _coeficientes_atras(x, n0, p, W, Q, win_cache):
    """Calcula coeficientes LPC enteros SOLO con las muestras anteriores a n0.
    El decodificador ya conoce esas muestras, asi que llega al mismo resultado."""
    largo = min(W, n0)
    if largo < 4 * p:
        return np.zeros(p, dtype=np.int64)
    seg = x[n0 - largo:n0]
    if largo not in win_cache:
        win_cache[largo] = _ventana_welch(largo)
    xw = (seg * win_cache[largo]) >> 8              # enteros: senal con ventana
    r = [float(int(np.dot(xw[:largo - k], xw[k:]))) for k in range(p + 1)]
    if r[0] <= 0.0:
        return np.zeros(p, dtype=np.int64)
    # pequena correccion de ruido blanco y ventana de retardos (estabilidad)
    r[0] *= 1.0 + 1e-5
    for k in range(1, p + 1):
        r[k] *= 1.0 - (k * k) * 2e-6
    a = _levinson(r, p)
    escala = float(1 << Q)
    c = [int(round(v * escala)) for v in a]
    lim = 1 << 22
    c = [lim if v > lim else (-lim if v < -lim else v) for v in c]
    return np.asarray(c, dtype=np.int64)


def etapa_lpc_atras(entrada, p, B, W, Q, decodificar):
    """Prediccion lineal de orden p con coeficientes recalculados cada B muestras
    a partir de las W muestras YA conocidas (LPC 'hacia atras': no se guardan
    coeficientes en el archivo). Idea clasica (p. ej. el G.728 de la UIT usa
    LPC hacia atras); aqui con autocorrelacion exacta en enteros."""
    total = len(entrada)
    x = np.zeros(total + p, dtype=np.int64)        # senal con p ceros al inicio
    salida = [0] * total
    rnd = 1 << (Q - 1)
    win_cache = {}
    if not decodificar:
        x[p:] = np.asarray(entrada, dtype=np.int64)
        res = np.empty(total, dtype=np.int64)
        for n0 in range(0, total, B):
            n1 = min(n0 + B, total)
            c = _coeficientes_atras(x[p:], n0, p, W, Q, win_cache)
            acc = np.zeros(n1 - n0, dtype=np.int64)
            for j in range(1, p + 1):
                if c[j - 1]:
                    acc += c[j - 1] * x[p + n0 - j:p + n1 - j]
            res[n0:n1] = x[p + n0:p + n1] - ((acc + rnd) >> Q)
        return res.tolist()
    punto = np.dot
    for n0 in range(0, total, B):
        n1 = min(n0 + B, total)
        c = _coeficientes_atras(x[p:], n0, p, W, Q, win_cache)
        crev = c[::-1].copy()                      # alineado con x[n-p .. n-1]
        for n in range(n0, n1):
            v = entrada[n] + ((int(punto(crev, x[n:n + p])) + rnd) >> Q)
            x[n + p] = v
            salida[n] = v
    return salida


def etapa_cruzada(entrada, ref, K, s, decodificar):
    """Predice el residuo de este canal con el residuo FINAL del otro canal.

    El otro canal ya se conoce completo al decodificar (se decodifica antes),
    asi que se pueden usar sus muestras n+1, n, n-1, ..., n-K+2.
    Aprende con signo-signo, como las otras etapas.
    """
    total = len(entrada)
    r = np.zeros(total + K + 2, dtype=np.int64)
    r[K - 1:K - 1 + total] = np.asarray(ref, dtype=np.int64)
    # ventana para la muestra n: r[n+1 .. n+K] en el arreglo con relleno
    # (equivale a ref[n-K+2 .. n+1])
    ra = np.clip(r, -32768, 32767)
    dr = np.sign(r) * 16                       # paso de aprendizaje fijo, con el signo de la referencia
    w = np.zeros(K, dtype=np.int64)
    rnd = 1 << (s - 1)
    salida = [0] * total
    punto = np.dot
    for n in range(total):
        pred = (int(punto(w, ra[n + 1:n + 1 + K])) + rnd) >> s
        if decodificar:
            err = entrada[n]
            salida[n] = err + pred
        else:
            err = entrada[n] - pred
            salida[n] = err
        if err > 0:
            w += dr[n + 1:n + 1 + K]
        elif err < 0:
            w -= dr[n + 1:n + 1 + K]
    return salida
