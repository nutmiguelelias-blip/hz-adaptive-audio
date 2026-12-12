"""Una orquesta hecha con matemáticas: música con verdad conocida y con agudos de verdad.

Para qué sirve: los audios de prueba privados con los que se hizo el proyecto (no incluidos aquí)
casi no tienen agudos. Para medir si el explorador adivina bien los agudos que faltan, hace falta
un original que SÍ los tenga. Esta orquesta los
tiene, y como sale de una semilla, se puede volver a tocar idéntica.

Instrumentos (todo sale de cuentas; no hay ninguna grabación):
  cuerdas   notas pulsadas con muchos armónicos; los agudos se apagan antes, como en una guitarra
  voz       un «aaa» con vibrato: sus armónicos pasan por 5 resonancias (los formantes)
  bajo      notas graves, casi sin agudos
  platillos ráfagas de ruido muy agudo; NO siguen la regla de los armónicos

Ojo: es música sintética. Si el explorador gana aquí, eso no prueba que gane con música real.

Uso: import orquesta; muestras = orquesta.tocar(semilla, segundos=15, hz=48000, platillos=True)
     python -I -B orquesta.py <semilla> <salida.wav>   (para escucharla)
"""

import sys

import numpy as np

ESCALA = [0, 2, 4, 5, 7, 9, 11]                 # do mayor, en semitonos
ACORDES = [0, 7, 9, 5]                          # do, sol, la, fa: la vuelta de siempre
PULSO = 0.6                                     # segundos por tiempo (100 por minuto)


def a_hz(midi):
    """Número de nota (69 = la de 440 Hz) a frecuencia."""
    return 440.0 * 2 ** ((midi - 69) / 12)


def sumar_armonicos(t, frecuencias, amplitudes, apagado, fases):
    """Suma senos de varias frecuencias, de 16 en 16 para no gastar mucha memoria."""
    salida = np.zeros(len(t))
    for i in range(0, len(frecuencias), 16):
        s = slice(i, i + 16)
        salida += (amplitudes[s, None] * np.exp(-t[None, :] / apagado[s, None])
                   * np.sin(2 * np.pi * frecuencias[s, None] * t[None, :] + fases[s, None])).sum(axis=0)
    return salida


def cuerda(f0, segundos, hz, rng, brillo=1.1, maximo=None):
    """Una nota pulsada: armónicos con amplitud 1/h^brillo; los agudos duran menos."""
    t = np.arange(int(segundos * hz)) / hz
    h = np.arange(1, int(0.45 * hz / f0) + 1, dtype=float)
    if maximo:
        h = h[:maximo]
    f = h * f0 * np.sqrt(1 + 1e-4 * h ** 2)           # un poco desafinados arriba, como un piano
    h, f = h[f < 0.45 * hz], f[f < 0.45 * hz]
    sonido = sumar_armonicos(t, f, h ** -brillo, 1.2 / (1 + 0.15 * h), rng.uniform(0, 2 * np.pi, len(h)))
    return sonido * np.minimum(1, t / 0.003)          # ataque de 3 ms


def voz(f0, segundos, hz, rng):
    """Un «aaa» cantado: armónicos con vibrato que pasan por los formantes de la a."""
    t = np.arange(int(segundos * hz)) / hz
    base = 2 * np.pi * np.cumsum(f0 * (1 + 0.012 * np.sin(2 * np.pi * 5.5 * t))) / hz
    h = np.arange(1, int(0.45 * hz / f0) + 1, dtype=float)
    formantes = [(700, 110, 1.0), (1220, 120, 0.7), (2600, 160, 0.35), (3400, 250, 0.2), (4500, 350, 0.12)]
    envolvente = sum(g * np.exp(-0.5 * ((h * f0 - F) / B) ** 2) for F, B, g in formantes) + 0.002
    amplitud, fase = envolvente * h ** -0.5, rng.uniform(0, 2 * np.pi, len(h))
    sonido = np.zeros(len(t))
    for i in range(0, len(h), 16):
        s = slice(i, i + 16)
        sonido += (amplitud[s, None] * np.sin(h[s, None] * base[None, :] + fase[s, None])).sum(axis=0)
    rampa = np.minimum(1, np.minimum(t, t[-1] - t) / 0.03)      # entra y sale en 30 ms
    return sonido * rampa


def platillo(segundos, hz, rng):
    """Una ráfaga de ruido que solo tiene agudos (de 6 kHz para arriba)."""
    n = int(segundos * hz)
    espectro = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / hz)
    espectro[f < 6000] = 0
    return np.fft.irfft(espectro, n) * np.exp(-np.arange(n) / hz / 0.05)


def tocar(semilla, segundos=15, hz=48000, platillos=True):
    """La pieza completa, en enteros de 16 bits (un canal).
    Con platillos=False se quitan los platillos (lo único que no sigue la regla de los armónicos);
    los demás instrumentos tocan exactamente igual porque los platillos se sortean al final."""
    rng = np.random.default_rng(semilla)
    n = int(segundos * hz)
    pistas = {nombre: np.zeros(n + 2 * hz) for nombre in ("cuerdas", "voz", "bajo", "platillos")}

    def poner(pista, inicio, sonido):
        i = int(inicio * hz)
        pistas[pista][i:i + len(sonido)] += sonido

    tiempos = int(segundos / PULSO)
    for k in range(0, tiempos, 2):                               # bajo: una nota cada 2 tiempos
        raiz = 36 + ACORDES[(k // 2) % 4]                         # do2 y sus vecinos
        poner("bajo", k * PULSO, cuerda(a_hz(raiz), 2 * PULSO + 0.4, hz, rng, brillo=2.0, maximo=60))
    for k in range(0, 2 * tiempos):                              # cuerdas: corcheas
        if rng.random() < 0.85:
            nota = 60 + ESCALA[int(rng.integers(len(ESCALA)))] + 12 * int(rng.random() < 0.3)
            poner("cuerdas", k * PULSO / 2, cuerda(a_hz(nota), 0.9, hz, rng) * rng.uniform(0.6, 1.0))
    for k in range(0, tiempos, 2):                               # voz: notas largas
        if rng.random() < 0.7:
            nota = 55 + ESCALA[int(rng.integers(len(ESCALA)))]
            poner("voz", k * PULSO, voz(a_hz(nota), 2 * PULSO, hz, rng))
    for k in range(0, 2 * tiempos):                              # platillos: corcheas, fuerte en el tiempo
        poner("platillos", k * PULSO / 2, platillo(0.25, hz, rng) * (1.0 if k % 2 == 0 else 0.6))

    ganancia = {"cuerdas": 1.0, "voz": 0.8, "bajo": 0.9, "platillos": 0.35 if platillos else 0.0}
    mezcla = sum(ganancia[p] * v[:n] / (np.sqrt(np.mean(v[:n] ** 2)) + 1e-12) for p, v in pistas.items())
    mezcla *= 10 ** (-16 / 20) * 32768 / np.sqrt(np.mean(mezcla ** 2))     # volumen: −16 dBFS
    pico = np.max(np.abs(mezcla))
    if pico > 29000:                                             # nunca cerca del tope
        mezcla *= 29000 / pico
    return np.round(mezcla).astype(np.int64)


if __name__ == "__main__":
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))    # con «python -I» la carpeta no se agrega sola
    import explorador as ex
    semilla, salida = int(sys.argv[1]), sys.argv[2]
    ex.escribir_wav(salida, tocar(semilla)[:, None], 48000)
    print("Escrito:", salida)
