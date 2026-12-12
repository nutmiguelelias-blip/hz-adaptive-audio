"""Surco de entrada v3: encontrar el tramo de «solo ruido» del principio del disco, aunque el soplido
sea fuerte (la música solo 10 dB arriba).

En sencillo, son dos pisos:
  1. Primero, la regla de la v2 tal cual (ruido.buscar_entrada: la música debe subir 12 dB sobre el
     surco). Si la encuentra, se usa esa y la v3 da lo mismo que la v2.
  2. Si no, se prueba la misma regla con 6 dB (más sensible). Pero eso solo se acepta si el tramo
     «suena a soplido»: su espectro no sobresale más de 6 dB, en ninguna frecuencia de 100 Hz a 8 kHz
     (percentil 99), sobre el piso de ruido de toda la grabación. Una nota de música sí sobresale
     (en los crescendos de prueba, 47–54 dB), y entonces el tramo se rechaza.
Como buscar a alguien primero por su nombre completo y, si no aparece, por su apodo, pero pidiendo
además su foto.

Los números 6 dB y 6 dB se escogieron con piezas de desarrollo (orquestas 5, 6, 7 y 8, y discos
de prueba de una fase anterior, no incluida aquí). No se cambia ruido.py: se usa tal cual.
"""
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import numpy as np     # noqa: E402
import ruido           # noqa: E402

SALTO_SENSIBLE_DB = 6.0      # segundo piso: la música debe subir 6 dB sobre el surco
SOBRESALE_DB = 6.0           # y el tramo no debe sobresalir más de esto sobre el piso de ruido


def sobresale(x, hz, tramo):
    """Cuánto sobresale (dB, percentil 99 entre 100 Hz y 8 kHz) el espectro del tramo sobre el piso
    de ruido de toda la grabación (medido con el respaldo de ruido.py)."""
    P = np.abs(ruido.espectro(x)) ** 2
    piso = ruido.huella_sin_entrada(P, hz)
    Pt = np.mean(np.abs(ruido.adentro(ruido.espectro(tramo))) ** 2, axis=0)
    f = ruido.frecuencias(hz)
    banda = (f >= 100) & (f <= 8000)
    r = 10 * np.log10((Pt[banda] + 1e-12) / (piso[banda] + 1e-12))
    return float(np.percentile(r, 99))


def buscar_entrada_v3(x, hz, devolver_motivo=False):
    """Como ruido.buscar_entrada: devuelve las muestras del surco, o None si no hay.
    Con devolver_motivo=True devuelve (surco, motivo) para el informe."""
    x = np.asarray(x, dtype=float)
    r = ruido.buscar_entrada(x, hz)                                   # piso 1: la regla de la v2
    if r is not None:
        return (r, "regla v2 (12 dB)") if devolver_motivo else r
    r = ruido.buscar_entrada(x, hz, salto_db=SALTO_SENSIBLE_DB)        # piso 2: más sensible...
    if r is None:
        return (None, "tampoco con 6 dB") if devolver_motivo else None
    s = sobresale(x, hz, r)
    if s > SOBRESALE_DB:                                               # ...solo si suena a soplido
        return (None, f"con 6 dB, pero sobresale {s:.1f} dB") if devolver_motivo else None
    return (r, f"con 6 dB; sobresale {s:.1f} dB") if devolver_motivo else r
