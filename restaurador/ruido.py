"""El soplido de los discos viejos: bajarlo y, después, regenerar los agudos que faltan.

En sencillo:
- BAJAR EL SOPLIDO. El soplido («shhh») está revuelto con la música en las mismas frecuencias:
  no se puede separar perfecto, se puede bajar.
  1. Se mide la «huella» del ruido: cuánto ruido hay en cada frecuencia. Lo mejor es medirla en
     el surco de entrada del disco (los segundos antes de que empiece la música, donde solo hay
     ruido). Si no hay surco de entrada, se usa un respaldo: los momentos más callados y, entre
     frecuencias vecinas, la más baja (la música deja huecos entre sus armónicos; el ruido no).
  2. En cada frecuencia y en cada instante, el explorador estima qué parte es música y qué parte
     es ruido, y deja pasar solo la parte de música. Es el universo más probable si música y ruido
     se suman al azar (filtro de Wiener). Para que no queden «pajaritos» (ruiditos que van y
     vienen), la estimación recuerda el instante anterior (la «decisión dirigida» de Ephraim y
     Malah, 1984). Se corre hacia adelante y hacia atrás en el tiempo, para no comerse el golpe
     de las notas. Arriba del corte (donde ya no hay música que salvar) baja más.
- REGENERAR AGUDOS. Lo que el aparato viejo atenuó hasta enterrarlo en el ruido NO se puede
  recuperar: ya no está en la señal. Como aproximación, se aprovecha una regla: los armónicos de
  una nota caen en múltiplos de la nota base. El explorador toma la última octava que sí se oye y
  la sube una octava con z²/|z| (cada frecuencia por 2). Ojo: eso solo dobla limpio un tono puro;
  con acordes o instrumentos de muchos armónicos (trompetas, piano) también mezcla las notas entre
  sí («intermodulación»), y por eso ahí los armónicos inventados caen casi al azar.
  Después la baja con la caída natural del espectro. El resultado es PLAUSIBLE, no el original:
  la forma exacta de la onda es inventada.
"""

import numpy as np

import explorador as ex

# ---------------------------------------------------------------------- ajustes de desarrollo
# Se escogen SOLO con A1 y con la orquesta de semilla 2026 (fase de desarrollo; ese programa no se incluye aquí).
PERCENTIL = 5               # respaldo: el 5 % de momentos más callados de cada frecuencia
SUAVIZAR_MARCOS = 8         # respaldo: antes, se promedian 8 fotos seguidas (85 ms a 48 kHz)
VECINAS = 8                 # respaldo: se busca la más baja entre 8 cajitas a cada lado (~190 Hz)
REDUCCION_DB = 15           # lo más que se baja una frecuencia con música (el piso del filtro)
REDUCCION_ARRIBA_DB = 30    # lo más que se baja arriba del corte, donde ya no hay música
ALFA = 0.98                 # memoria de la decisión dirigida
FUERZA_DB = -3              # prudencia: los agudos inventados van 3 dB más bajos que la caída natural
HASTA_HZ = 16000            # hasta dónde se inventan agudos
ORILLA = ex.N_VENTANA // ex.SALTO       # fotos de cada orilla que caen en el relleno de ceros
_CORRECCION = {}                        # respaldo: corrección medida con ruido blanco (una vez)


def espectro(x):
    """Espectrograma (fotos × frecuencias) de una señal de un canal."""
    return ex.stft(np.asarray(x, dtype=float))


def volver(S, largo):
    """Del espectrograma a la señal."""
    return ex.istft(S, largo)


def frecuencias(hz):
    """La frecuencia (Hz) de cada cajita del espectrograma."""
    return np.arange(ex.N_VENTANA // 2 + 1) * hz / ex.N_VENTANA


def adentro(P):
    """Las fotos completas (sin las orillas, que tienen ceros de relleno)."""
    return P[ORILLA:len(P) - ORILLA]


def suavizar_frecuencia(v, cajitas=2):
    """Mediana de cada cajita con sus vecinas (quita picos sueltos)."""
    vecinas = np.lib.stride_tricks.sliding_window_view(np.pad(v, cajitas, mode="edge"), 2 * cajitas + 1)
    return np.median(vecinas, axis=1)


# ---------------------------------------------------------------------- 1. la huella del ruido

def buscar_entrada(x, hz, ventana_s=0.05, salto_db=12.0, minimo_s=0.5, maximo_s=15.0):
    """El surco de entrada: los segundos de solo ruido antes de que empiece la música.
    Regla (fijada antes de mirar las grabaciones viejas):
      - Se mide el volumen en pedacitos de 50 ms, suavizado con la mediana de 5 seguidos
        (así un chasquido suelto no cuenta como «empezó la música»).
      - Se saltan los ceros digitales del principio, si los hay.
      - La «base» es el volumen típico de los primeros 0,1 a 0,5 s con sonido.
      - La música empieza donde el volumen pasa 12 dB sobre la base; la entrada acaba 0,1 s antes.
      - Solo cuenta si la entrada dura de 0,5 a 15 s y si, después, la música suena en general
        12 dB o más sobre la base (si no, lo del principio ya era música).
    Devuelve esas muestras, o None si no hay entrada que cumpla."""
    x = np.asarray(x, dtype=float)
    n = int(ventana_s * hz)
    marcos = len(x) // n
    if marcos < 20:
        return None
    rms = np.sqrt(np.mean(x[:marcos * n].reshape(marcos, n) ** 2, axis=1))
    suave = np.array([np.median(rms[max(0, i - 2):i + 3]) for i in range(marcos)])
    con_sonido = np.flatnonzero(suave > 2.0)                    # más de 2 pasos: ya no es cero digital
    if len(con_sonido) == 0:
        return None
    inicio = int(con_sonido[0])
    base = float(np.median(suave[inicio + 2:inicio + 10])) + 1e-9
    umbral = base * 10 ** (salto_db / 20)
    arriba = np.flatnonzero(suave[inicio + 2:] > umbral)
    if len(arriba) == 0:
        return None
    empieza = inicio + 2 + int(arriba[0])
    fin = empieza - 2
    largo_s = (fin - inicio - 2) * ventana_s
    if not (minimo_s <= largo_s <= maximo_s) or float(np.median(suave[empieza:])) < umbral:
        return None
    return x[(inicio + 2) * n:fin * n]


def huella_de_entrada(entrada):
    """Con un pedazo de solo ruido, la huella es su potencia típica en cada frecuencia.
    Se usa la mediana de las fotos (los chasquidos del surco no la mueven) y se pasa a promedio:
    en ruido al azar, la mediana de la potencia es ln 2 = 0,693 veces su promedio."""
    P = adentro(np.abs(espectro(entrada)) ** 2)
    return np.maximum(suavizar_frecuencia(np.median(P, axis=0) / np.log(2)), 1e-12)


def _respaldo_sin_corregir(P):
    adentro_p = adentro(P)
    acumulada = np.cumsum(np.vstack([np.zeros((1, P.shape[1])), adentro_p]), axis=0)
    suave = (acumulada[SUAVIZAR_MARCOS:] - acumulada[:-SUAVIZAR_MARCOS]) / SUAVIZAR_MARCOS
    bajo = np.percentile(suave, PERCENTIL, axis=0)                       # los momentos más callados
    ancho = 2 * VECINAS + 1
    minimo = np.min(np.lib.stride_tricks.sliding_window_view(np.pad(bajo, VECINAS, mode="edge"), ancho), axis=1)
    return np.mean(np.lib.stride_tricks.sliding_window_view(np.pad(minimo, VECINAS, mode="edge"), ancho), axis=1)


def correccion_del_respaldo(hz=48000, segundos=30, semilla=7):
    """Con ruido blanco puro: ¿cuántas veces cabe el respaldo en el ruido verdadero?"""
    if hz not in _CORRECCION:
        x = np.random.default_rng(semilla).standard_normal(int(segundos * hz)) * 1000
        P = np.abs(espectro(x)) ** 2
        verdadero = np.mean(adentro(P), axis=0)
        _CORRECCION[hz] = float(np.median(verdadero[20:-20] / _respaldo_sin_corregir(P)[20:-20]))
    return _CORRECCION[hz]


def huella_sin_entrada(P, hz):
    """Respaldo cuando no hay surco de entrada."""
    piso = 1e-9 * float(np.max(np.mean(P, axis=0))) + 1e-12             # nunca cero (−90 dB)
    return np.maximum(_respaldo_sin_corregir(P) * correccion_del_respaldo(hz), piso)


def corte_de_la_musica(P, N, hz, desde=1000.0, pasos=6, umbral_db=3.0):
    """Hasta qué frecuencia la música se oye por encima del ruido (en Hz).
    Sube de 1 kHz en sextos de octava; para cuando dos pasos seguidos quedan bajo el umbral."""
    media, f = np.mean(adentro(P), axis=0), frecuencias(hz)
    centro, ultimo, debajo = desde, desde, 0
    while centro < 0.45 * hz:
        a, b = centro * 2 ** (-1 / (2 * pasos)), centro * 2 ** (1 / (2 * pasos))
        sel = (f >= a) & (f < b)
        ruido = float(N[sel].sum())
        musica = max(float(media[sel].sum()) - ruido, 1e-12)
        if 10 * np.log10(musica / ruido) >= umbral_db:
            ultimo, debajo = centro, 0
        else:
            debajo += 1
            if debajo >= 2:
                break
        centro *= 2 ** (1 / pasos)
    return float(np.clip(ultimo * 2 ** (1 / (2 * pasos)), 1500.0, 0.4 * hz))


# ---------------------------------------------------------------------- 2. bajar el soplido

def pisos(hz, corte_hz, reduccion_db=REDUCCION_DB, reduccion_arriba_db=REDUCCION_ARRIBA_DB):
    """El piso de cada frecuencia: −15 dB donde hay música; −30 dB arriba del corte
    (con una rampa suave de un tercio de octava)."""
    f = frecuencias(hz)
    t = np.clip(np.log2(np.maximum(f, 1.0) / corte_hz) * 3, 0, 1)        # 0 abajo, 1 un tercio arriba
    rampa = 0.5 - 0.5 * np.cos(np.pi * t)
    return 10 ** (-(reduccion_db + (reduccion_arriba_db - reduccion_db) * rampa) / 20)


def wiener_un_sentido(X, N, piso, alfa=ALFA):
    """En cada foto y frecuencia: ganancia = música estimada / (música estimada + ruido).
    La música estimada recuerda la foto anterior (decisión dirigida): así no hay «pajaritos»."""
    G = np.empty(X.shape)
    anterior = np.zeros(X.shape[1])                      # |música|² estimada en la foto anterior
    for t in range(len(X)):
        gamma = np.abs(X[t]) ** 2 / N                    # cuántas veces el ruido trae esta foto
        xi = alfa * anterior / N + (1 - alfa) * np.maximum(gamma - 1, 0)    # música/ruido estimada
        G[t] = np.maximum(xi / (1 + xi), piso)
        anterior = np.abs(G[t] * X[t]) ** 2
    return G


def filtro_wiener(X, N, piso, alfa=ALFA):
    """El filtro de un sentido llega tarde al golpe de cada nota, porque recuerda el pasado.
    Por eso se corre dos veces, hacia adelante y hacia atrás en el tiempo, y en cada foto y
    frecuencia se queda la ganancia más alta: el ataque lo cuida la pasada hacia atrás y la
    cola de la nota, la pasada hacia adelante. Devuelve (espectrograma filtrado, ganancias)."""
    G = np.maximum(wiener_un_sentido(X, N, piso, alfa), wiener_un_sentido(X[::-1], N, piso, alfa)[::-1])
    return G * X, G


def filtro_fijo(X, N, piso):
    """Comparación simple: la misma cuenta, pero con UNA ganancia por frecuencia para todo el
    audio (como un ecualizador fijo). No se adapta a lo que pasa en cada instante."""
    media = np.mean(adentro(np.abs(X) ** 2), axis=0)
    return X * np.maximum(np.maximum(media - N, 0) / np.maximum(media, 1e-12), piso)[None, :]


def pasabajos(x, hz, corte_hz, orden=8):
    """Comparación clásica: cortar todo lo de arriba (ahí casi solo hay soplido)."""
    X = np.fft.rfft(np.asarray(x, dtype=float))
    f = np.fft.rfftfreq(len(x), 1 / hz)
    return np.fft.irfft(X / np.sqrt(1 + (f / corte_hz) ** (2 * orden)), len(x))


def bajar_soplido(x, hz, modo="explorador", entrada=None):
    """Devuelve (señal sin tanto soplido, datos). modo: explorador | fijo | pasabajos.
    entrada: muestras de solo ruido (el surco de entrada), si las hay."""
    X = espectro(x)
    P = np.abs(X) ** 2
    N = huella_de_entrada(entrada) if entrada is not None else huella_sin_entrada(P, hz)
    corte = corte_de_la_musica(P, N, hz)
    datos = {"corte_hz": round(corte, 1), "huella": "surco de entrada" if entrada is not None else "respaldo"}
    if modo == "pasabajos":
        return pasabajos(x, hz, corte), datos
    piso = pisos(hz, corte)
    S = filtro_fijo(X, N, piso) if modo == "fijo" else filtro_wiener(X, N, piso)[0]
    return volver(S, len(x)), datos


# ---------------------------------------------------------------------- 3. regenerar agudos

def pasabanda(x, hz, desde, hasta, orilla=0.1):
    """Deja solo [desde, hasta) Hz, con orillas suaves de ±10 % (para que no suene a corte)."""
    X, f = np.fft.rfft(np.asarray(x, dtype=float)), np.fft.rfftfreq(len(x), 1 / hz)
    sube = np.clip((f - desde * (1 - orilla)) / (2 * orilla * desde), 0, 1)
    baja = np.clip((hasta * (1 + orilla) - f) / (2 * orilla * hasta), 0, 1)
    H = (0.5 - 0.5 * np.cos(np.pi * sube)) * (0.5 - 0.5 * np.cos(np.pi * baja))
    return np.fft.irfft(X * H, len(x))


def analitica(x):
    """La señal analítica: la onda escrita como una flecha que gira (z = A·e^{iφ})."""
    n = len(x)
    h = np.zeros(n)
    h[0] = 1
    h[1:(n + 1) // 2] = 2
    if n % 2 == 0:
        h[n // 2] = 1
    return np.fft.ifft(np.fft.fft(x) * h)


def subir_octava(fuente, hz, desde, hasta, modo, rng):
    """La octava [desde, hasta) de la fuente, puesta una octava arriba.
    «armonicos»: z²/|z| = A·e^{i2φ}: en un tono puro, misma envolvente y frecuencia doble
                 (en señales con varias notas produce también intermodulación).
    «ruido»: comparación: ruido de esa octava con la misma envolvente, sin estructura."""
    z = analitica(pasabanda(fuente, hz, desde, hasta))
    envolvente = np.abs(z)
    if modo == "armonicos":
        nuevo = np.real(z * z / (envolvente + 1e-9))
    else:
        ruido = pasabanda(rng.standard_normal(len(fuente)), hz, 2 * desde, 2 * hasta)
        nuevo = ruido / (np.sqrt(np.mean(ruido ** 2)) + 1e-12) * envolvente / np.sqrt(2)
    return pasabanda(nuevo, hz, 2 * desde, 2 * hasta)


def pendiente(x, hz, corte_hz, octavas=3):
    """Cómo cae el espectro (dB por octava, en cada cajita) en las 3 octavas bajo el corte."""
    media, f = np.mean(adentro(np.abs(espectro(x)) ** 2), axis=0), frecuencias(hz)
    puntos = []
    for k in range(octavas * 3):                          # tercios de octava
        b = corte_hz * 2 ** (-k / 3)
        sel = (f >= b * 2 ** (-1 / 3)) & (f < b)
        if sel.any():
            puntos.append((np.log2(b), 10 * np.log10(float(media[sel].mean()) + 1e-12)))
    u, v = np.array(puntos).T
    return float(np.clip(np.polyfit(u, v, 1)[0], -18.0, -3.0))


def regenerar_agudos(x, hz, corte_hz, modo="armonicos", hasta_hz=HASTA_HZ, fuerza_db=FUERZA_DB, semilla=0):
    """Agrega arriba del corte, octava por octava, la octava de abajo subida una octava.
    La energía sigue la caída natural: si cada cajita cae «c» dB por octava, una octava entera
    (el doble de cajitas) cae c + 3 dB. Devuelve (señal con agudos, lo inventado, datos)."""
    rng = np.random.default_rng(semilla)
    x = np.asarray(x, dtype=float)
    caida = pendiente(x, hz, corte_hz)
    ganancia = 10 ** ((caida + 10 * np.log10(2) + fuerza_db) / 20)
    inventado = np.zeros(len(x))
    fuente, desde, hasta = x, corte_hz / 2, corte_hz
    while hasta < min(hasta_hz, 0.45 * hz):
        nuevo = ganancia * subir_octava(fuente, hz, desde, hasta, modo, rng)
        nuevo = pasabanda(nuevo, hz, hasta, min(2 * hasta, hasta_hz))
        inventado += nuevo
        fuente, desde, hasta = nuevo, hasta, 2 * hasta
    datos = {"corte_hz": round(corte_hz, 1), "caida_db_por_octava": round(caida, 2),
             "inventado_db": round(10 * np.log10((float(np.sum(inventado ** 2)) + 1e-12) / float(np.sum(x ** 2))), 2)}
    return x + inventado, inventado, datos


# ---------------------------------------------------------------------- 4. medidas con verdad

def snr(verdad, estimado):
    v = np.asarray(verdad, dtype=float)
    e = np.asarray(estimado, dtype=float) - v
    return round(float(10 * np.log10(np.sum(v ** 2) / max(float(np.sum(e ** 2)), 1e-9))), 3)


def snr_segmentos(verdad, estimado, largo=1024):
    """SNR por pedacitos de ~21 ms (de −10 a 35 dB cada uno), promediada: se parece más a lo
    que oye el oído que la SNR de todo junto, porque los pasajes bajitos cuentan igual."""
    v = np.asarray(verdad, dtype=float)
    e = np.asarray(estimado, dtype=float) - v
    n = len(v) // largo
    pv = np.sum(v[:n * largo].reshape(n, largo) ** 2, axis=1)
    pe = np.sum(e[:n * largo].reshape(n, largo) ** 2, axis=1)
    vivos = pv > 1e-6 * pv.max()
    return round(float(np.mean(np.clip(10 * np.log10(pv[vivos] / np.maximum(pe[vivos], 1e-9)), -10, 35))), 3)


def tercios(desde, hasta):
    """Bordes de las bandas de un tercio de octava, de `desde` a `hasta` Hz."""
    bordes = [float(desde)]
    while bordes[-1] * 2 ** (1 / 3) <= hasta * 1.0001:
        bordes.append(bordes[-1] * 2 ** (1 / 3))
    return bordes


def medir_banda(verdad, estimado, hz, desde, hasta):
    """Compara los agudos de `estimado` con los de `verdad` en la banda [desde, hasta) Hz, en tres
    niveles, de lo grueso a lo fino:
      envolvente_db  ¿CUÁNTO agudo y CUÁNDO? Diferencia típica, en dB, de la energía de cada tercio
                     de octava en cada foto (donde alguna de las dos suena: hasta 40 dB bajo el
                     máximo de la verdad; cada diferencia se limita a ±40 dB). Más bajo = mejor.
      picos          ¿DÓNDE? Dentro de cada tercio de octava y en cada foto, qué tanto coinciden los
                     picos del espectro (correlación: 1 = iguales, 0 = nada que ver, como el azar).
                     Se promedia cada tercio pesando las fotos por la energía de la verdad, y luego
                     los tercios por igual. Más alto = mejor.
      onda_db        ¿la MISMA onda? SNR de la onda en la banda. Si es 0 o menos, la onda no se
                     parece: es inventada, no es la original.
      energia_db     cuánta energía hay frente a la verdad (0 = la misma)."""
    V, E = adentro(espectro(verdad)), adentro(espectro(estimado))
    f = frecuencias(hz)
    env_v, env_e, picos = [], [], []
    for a, b in zip(tercios(desde, hasta)[:-1], tercios(desde, hasta)[1:]):
        sel = (f >= a) & (f < b)
        if sel.sum() < 4:
            continue
        mv, me = np.abs(V[:, sel]), np.abs(E[:, sel])
        pv = np.sum(mv ** 2, axis=1)
        env_v.append(pv)
        env_e.append(np.sum(me ** 2, axis=1))
        cv, ce = mv - mv.mean(axis=1, keepdims=True), me - me.mean(axis=1, keepdims=True)
        r = np.sum(cv * ce, axis=1) / (np.sqrt(np.sum(cv ** 2, axis=1) * np.sum(ce ** 2, axis=1)) + 1e-12)
        picos.append(float(np.sum(r * pv) / (np.sum(pv) + 1e-12)))
    ev, ee = np.array(env_v), np.array(env_e)
    tope = float(ev.max())
    vivas = (ev > tope * 1e-4) | (ee > tope * 1e-4)
    d = np.clip(10 * np.log10((ee[vivas] + tope * 1e-12) / (ev[vivas] + tope * 1e-12)), -40, 40)
    sel = (f >= desde) & (f < hasta)
    energia = 10 * np.log10((float(np.sum(np.abs(E[:, sel]) ** 2)) + 1e-12) / (float(np.sum(np.abs(V[:, sel]) ** 2)) + 1e-12))
    onda = 10 * np.log10(float(np.sum(np.abs(V[:, sel]) ** 2)) / max(float(np.sum(np.abs(E[:, sel] - V[:, sel]) ** 2)), 1e-12))
    return {"envolvente_db": round(float(np.sqrt(np.mean(d ** 2))), 2), "picos": round(float(np.mean(picos)), 3),
            "onda_db": round(float(onda), 2), "energia_db": round(float(energia), 2)}


def envejecer(x, hz, semilla, graves=100.0, agudos=4000.0, snr_db=15.0, entrada_s=2.0):
    """Hace «viejo» un audio limpio: le quita graves y agudos como un fonógrafo y le pone soplido
    que respira con cada vuelta del disco (78 por minuto). También hace un surco de entrada de
    2 s, de solo ruido con algunos chasquidos (3 por segundo), como el de un disco de verdad.
    Devuelve (lo que grabó el fonógrafo, lo que se oye, el surco de entrada con su música después).
    Al surco se le pega la música (el disco entero), para que buscar_entrada lo tenga que encontrar."""
    x = np.asarray(x, dtype=float)
    rng = np.random.default_rng(semilla)
    X, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / hz)
    H = 1 / np.sqrt(1 + (f / agudos) ** 16) / np.sqrt(1 + (graves / np.maximum(f, 1e-9)) ** 8)
    grabado = np.fft.irfft(X * H, len(x))
    m = int(entrada_s * hz)
    ruido = rng.standard_normal(m + len(x))
    ruido *= np.sqrt(np.mean(grabado ** 2)) * 10 ** (-snr_db / 20)
    ruido *= 1 + 0.2 * np.sin(2 * np.pi * (78 / 60) * np.arange(m + len(x)) / hz)
    disco = ruido.copy()
    disco[m:] += grabado
    for s in np.sort(rng.choice(np.arange(16, m - 64), size=int(3 * entrada_s), replace=False)):
        largo = int(rng.integers(1, 41))
        t = np.arange(largo)
        disco[s:s + largo] += rng.uniform(0.05, 0.3) * 32767 * rng.choice([-1, 1]) * np.exp(-t / max(1.0, largo / 3))
    disco = np.clip(np.round(disco), -32768, 32767)
    return grabado, disco[m:], disco
