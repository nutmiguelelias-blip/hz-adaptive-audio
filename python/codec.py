"""Hechizo: codec de audio sin perdida, propio, en el espiritu de FLOW.

Uso:
    python -B hechizo/codec.py encode <entrada.wav> <salida.hz>
    python -B hechizo/codec.py decode <entrada.hz> <salida.wav>

Cadena (al codificar), para cada canal:
  WAV -> estereo (izquierdo/derecho o medio/lado: el codificador prueba los
  dos y se queda con el mas chico) -> prefiltro fijo 31/32 -> LPC de orden 32
  "hacia atras" (los coeficientes se recalculan con muestras ya conocidas, no
  se guardan) -> filtros adaptativos NLMS en cascada de orden alto a bajo
  (1024, 256 y 16 coeficientes) -> residuos -> codificador aritmetico
  adaptativo -> archivo .hz
  (La etapa cruzada entre canales existe pero va apagada: no ayudo, ver RESULTADO.md.)
Al decodificar se hace todo al reves, con las mismas cuentas enteras.

Solo usa Python estandar y numpy. No usa ningun compresor general.
La cabecera WAV y cualquier byte fuera de las muestras se guardan tal cual,
asi el archivo regresa identico byte por byte.
"""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from filtros import prefiltro, etapa_nlms, etapa_cruzada, etapa_lpc_atras  # noqa: E402
from rango import (Codificador, Decodificador, ModeloResiduos,  # noqa: E402
                   codificar_lista, decodificar_lista)

MAGIA = b"HZ1"
MODO_CRUDO = 0      # formato no soportado: se guarda el archivo tal cual
MODO_PCM16 = 1

# Configuracion por omision (se guarda en el archivo, el decodificador la lee de ahi)
PRE = 1                           # 1 = usar el prefiltro fijo 31/32 al principio
LPC = (32, 512, 8192, 14)         # LPC hacia atras: (orden, cada cuantas muestras, ventana, precision); orden 0 = sin LPC
ETAPAS = [(1024, 16), (256, 13), (16, 11)]   # (coeficientes, desplazamiento) de cada filtro NLMS
CRUZ = (0, 10)                    # (coeficientes, desplazamiento) de la etapa cruzada; 0 = sin ella
ESTEREO_MS = 2                    # 1 = medio/lado; 0 = izquierdo/derecho; 2 = probar los dos y quedarse con el menor
DESP = 4                          # velocidad del promedio del modelo de residuos (1/2**DESP)
LENTO = 0                         # 1 = el modelo usa tambien un promedio lento como contexto


def leer_wav(datos):
    """Busca el formato y las muestras dentro del WAV.
    Devuelve (canales, inicio_datos, cuadros) o None si no es PCM de 16 bits mono/estereo."""
    if len(datos) < 12 or datos[0:4] != b"RIFF" or datos[8:12] != b"WAVE":
        return None
    pos = 12
    fmt = None
    while pos + 8 <= len(datos):
        cid = datos[pos:pos + 4]
        tam = int.from_bytes(datos[pos + 4:pos + 8], "little")
        cuerpo = pos + 8
        if cid == b"fmt ":
            fmt = datos[cuerpo:cuerpo + tam]
        elif cid == b"data":
            if fmt is None or len(fmt) < 16:
                return None
            etiqueta, canales, _, _, alineado, bits = struct.unpack("<HHIIHH", fmt[:16])
            if etiqueta not in (1, 0xFFFE) or bits != 16 or canales not in (1, 2):
                return None
            if alineado != 2 * canales:
                return None
            fin = min(cuerpo + tam, len(datos))
            cuadros = (fin - cuerpo) // alineado
            return canales, cuerpo, cuadros
        pos = cuerpo + tam + (tam & 1)
    return None


def _residuos_de_canales(canales_senal, etapas, cruz, pre, lpc):
    """Pasa cada canal por la cadena de prediccion y devuelve sus residuos."""
    residuos = []
    for c, senal in enumerate(canales_senal):
        y = prefiltro(senal, False) if pre else senal.tolist()
        if lpc[0] > 0:
            y = etapa_lpc_atras(y, lpc[0], lpc[1], lpc[2], lpc[3], False)
        for (N, s) in etapas:
            y = etapa_nlms(y, N, s, False)
        if c == 1 and cruz[0] > 0:
            y = etapa_cruzada(y, residuos[0], cruz[0], cruz[1], False)
        residuos.append(y)
    return residuos


def _canales_de_residuos(residuos, etapas, cruz, pre, lpc):
    """Lo contrario de _residuos_de_canales (las etapas en orden inverso)."""
    senales = []
    for c, y in enumerate(residuos):
        if c == 1 and cruz[0] > 0:
            y = etapa_cruzada(y, residuos[0], cruz[0], cruz[1], True)
        for (N, s) in reversed(etapas):
            y = etapa_nlms(y, N, s, True)
        if lpc[0] > 0:
            y = etapa_lpc_atras(y, lpc[0], lpc[1], lpc[2], lpc[3], True)
        senales.append(prefiltro(y, True) if pre else y)
    return senales


def codificar(datos, etapas=None, cruz=None, estereo=None, pre=None, lpc=None, desp=None, lento=None):
    estereo = ESTEREO_MS if estereo is None else estereo
    if estereo == 2:
        # modo automatico: se codifica de las dos formas y se guarda la mas chica
        mejor = None
        for modo in (0, 1):
            z = codificar(datos, etapas, cruz, modo, pre, lpc, desp, lento)
            if mejor is None or len(z) < len(mejor):
                mejor = z
            if z[3] == MODO_CRUDO or leer_wav(datos)[0] == 1:
                break
        return mejor
    desp = DESP if desp is None else desp
    lento = LENTO if lento is None else lento
    pre = PRE if pre is None else pre
    lpc = LPC if lpc is None else lpc
    etapas = ETAPAS if etapas is None else etapas
    cruz = CRUZ if cruz is None else cruz
    info = leer_wav(datos)
    if info is None:
        return MAGIA + bytes([MODO_CRUDO]) + datos
    canales, inicio, cuadros = info
    fin = inicio + cuadros * 2 * canales
    cabecera = datos[:inicio]
    cola = datos[fin:]
    m = np.frombuffer(datos, dtype="<i2", count=cuadros * canales, offset=inicio)
    m = m.astype(np.int64).reshape(cuadros, canales)
    if canales == 2 and estereo == 1:
        lado = m[:, 0] - m[:, 1]                 # S = L - R
        medio = m[:, 1] + (lado >> 1)            # M = R + S/2 (redondeo hacia abajo)
        senales = [medio, lado]
    else:
        senales = [m[:, c] for c in range(canales)]
        if canales == 1:
            estereo = 0
    residuos = _residuos_de_canales(senales, etapas, cruz, pre, lpc)

    cod = Codificador()
    for r in residuos:
        codificar_lista(cod, ModeloResiduos(desp, lento), r)
    carga = cod.terminar()

    partes = [MAGIA, bytes([MODO_PCM16])]
    partes.append(struct.pack("<I", len(cabecera)) + cabecera)
    partes.append(struct.pack("<I", len(cola)) + cola)
    partes.append(struct.pack("<BIB", canales, cuadros, estereo))
    partes.append(struct.pack("<BBB", pre, desp, lento))
    partes.append(struct.pack("<BHIB", *lpc))
    partes.append(struct.pack("<B", len(etapas)))
    for (N, s) in etapas:
        partes.append(struct.pack("<HB", N, s))
    partes.append(struct.pack("<BB", cruz[0], cruz[1]))
    partes.append(carga)
    return b"".join(partes)


def decodificar(z):
    if z[:3] != MAGIA:
        raise ValueError("no es un archivo .hz")
    modo = z[3]
    if modo == MODO_CRUDO:
        return z[4:]
    pos = 4
    (lc,) = struct.unpack_from("<I", z, pos); pos += 4
    cabecera = z[pos:pos + lc]; pos += lc
    (lk,) = struct.unpack_from("<I", z, pos); pos += 4
    cola = z[pos:pos + lk]; pos += lk
    canales, cuadros, estereo = struct.unpack_from("<BIB", z, pos); pos += 6
    pre, desp, lento = struct.unpack_from("<BBB", z, pos); pos += 3
    lpc = struct.unpack_from("<BHIB", z, pos); pos += 8
    (ne,) = struct.unpack_from("<B", z, pos); pos += 1
    etapas = []
    for _ in range(ne):
        N, s = struct.unpack_from("<HB", z, pos); pos += 3
        etapas.append((N, s))
    cruz = struct.unpack_from("<BB", z, pos); pos += 2

    dec = Decodificador(z, pos)
    residuos = [decodificar_lista(dec, ModeloResiduos(desp, lento), cuadros) for _ in range(canales)]
    senales = _canales_de_residuos(residuos, etapas, cruz, pre, lpc)

    if canales == 2 and estereo == 1:
        medio = np.asarray(senales[0], dtype=np.int64)
        lado = np.asarray(senales[1], dtype=np.int64)
        der = medio - (lado >> 1)
        izq = der + lado
        m = np.stack([izq, der], axis=1)
    else:
        m = np.stack([np.asarray(s, dtype=np.int64) for s in senales], axis=1)
    muestras = m.astype("<i2").tobytes()
    return cabecera + muestras + cola


def main(argv):
    if len(argv) != 4 or argv[1] not in ("encode", "decode"):
        print(__doc__)
        return 2
    with open(argv[2], "rb") as f:
        datos = f.read()
    salida = codificar(datos) if argv[1] == "encode" else decodificar(datos)
    with open(argv[3], "wb") as f:
        f.write(salida)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
