"""Agudos v4: como la v2 y la v3, pero la caída arriba del corte se decide por el «orden» de la caída
que se ve abajo del corte.

En sencillo: un filtro pasabajos de orden n cae 6·n dB por cada octava arriba de su codo. Aquí se ajusta
esa forma (nivel = L0 − 10·log10(1 + (f/fc)^(2n)), con n de 1 a 8) a los tercios de octava de las 4
octavas bajo el corte, y se ve qué n le queda mejor.
  - n de 2 o menos (caída suave, o música normal): se usa la pendiente de la v2, sin cambios.
    Con orden 2 la v2 ya acertaba; la v3 la confundía con un precipicio.
  - n de 3 o más (más empinada): los agudos se inventan con una caída de −6·n + 3 dB por octava
    (n = 3 → −15; n = 4 → −21; n = 8 → −45). La v3 usaba −36 fijo.
Debilidad conocida: a veces una caída de orden 2 se ve como orden 3 y se inventa de menos.
Los números (2, y el +3) se escogieron con piezas de desarrollo: precipicios en 1, 1,5 y 2 kHz y
orquestas con semillas menores de 100. Todo lo demás (doblar con la señal analítica, octava por
octava, FUERZA_DB, hasta 16 kHz) es la v2: se reutiliza ruido.py sin tocarlo. Los agudos siguen
siendo PLAUSIBLES, no los originales.
"""
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import numpy as np     # noqa: E402
import ruido           # noqa: E402

ORDEN_SUAVE_HASTA = 2        # con n <= 2 se usa la pendiente de la v2
EXTRA_DB = 3.0               # con n >= 3, la caída es −6·n + 3 dB por octava
OCTAVAS = 4                  # cuántas octavas bajo el corte se miran


def puntos(x, hz, corte_hz, octavas=OCTAVAS):
    """(frecuencia central, nivel en dB) de cada tercio de octava bajo el corte."""
    media, f = np.mean(ruido.adentro(np.abs(ruido.espectro(x)) ** 2), axis=0), ruido.frecuencias(hz)
    u, v = [], []
    for k in range(octavas * 3):
        b = corte_hz * 2 ** (-k / 3)
        sel = (f >= b * 2 ** (-1 / 3)) & (f < b)
        if sel.any():
            u.append(b * 2 ** (-1 / 6))
            v.append(10 * np.log10(float(media[sel].mean()) + 1e-12))
    return np.array(u), np.array(v)


def orden_de_la_caida(x, hz, corte_hz):
    """El orden n (1 a 8) del filtro pasabajos que mejor imita la caída bajo el corte.
    Se prueban todas las parejas (n, codo) de una rejilla; el nivel L0 se despeja solo.
    Devuelve (n, codo_hz, error_db)."""
    f, v = puntos(x, hz, corte_hz)
    mejor = None
    for n in range(1, 9):
        for codo in corte_hz * 2 ** np.linspace(-5, 0.5, 45):
            forma = -10 * np.log10(1 + (f / codo) ** (2 * n))
            L0 = np.mean(v - forma)
            error = float(np.sqrt(np.mean((v - forma - L0) ** 2)))
            if mejor is None or error < mejor[2]:
                mejor = (n, float(codo), error)
    return mejor


def pendiente_v4(x, hz, corte_hz):
    n, _, _ = orden_de_la_caida(x, hz, corte_hz)
    if n <= ORDEN_SUAVE_HASTA:
        return ruido.pendiente(x, hz, corte_hz)          # caída suave: como la v2
    return float(-6 * n + EXTRA_DB)                       # precipicio: sigue la caída de su orden


def regenerar_agudos_v4(x, hz, corte_hz, modo="armonicos", hasta_hz=ruido.HASTA_HZ, fuerza_db=ruido.FUERZA_DB,
                        semilla=0, caida=None):
    """Como ruido.regenerar_agudos; solo cambia de dónde sale `caida`. Devuelve (señal, inventado, datos)."""
    rng = np.random.default_rng(semilla)
    x = np.asarray(x, dtype=float)
    n = None
    if caida is None and corte_hz < min(hasta_hz, 0.45 * hz):
        n = orden_de_la_caida(x, hz, corte_hz)[0]
        caida = pendiente_v4(x, hz, corte_hz)
    elif caida is None:
        caida = ruido.pendiente(x, hz, corte_hz)          # corte >= 16 kHz: no se inventa nada de todos modos
    ganancia = 10 ** ((caida + 10 * np.log10(2) + fuerza_db) / 20)
    inventado = np.zeros(len(x))
    fuente, desde, hasta = x, corte_hz / 2, corte_hz
    while hasta < min(hasta_hz, 0.45 * hz):
        nuevo = ganancia * ruido.subir_octava(fuente, hz, desde, hasta, modo, rng)
        nuevo = ruido.pasabanda(nuevo, hz, hasta, min(2 * hasta, hasta_hz))
        inventado += nuevo
        fuente, desde, hasta = nuevo, hasta, 2 * hasta
    datos = {"corte_hz": round(corte_hz, 1), "caida_db_por_octava": round(caida, 2), "orden_visto": n,
             "inventado_db": round(10 * np.log10((float(np.sum(inventado ** 2)) + 1e-12) / float(np.sum(x ** 2))), 2)}
    return x + inventado, inventado, datos
