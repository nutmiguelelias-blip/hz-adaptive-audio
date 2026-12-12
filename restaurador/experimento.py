"""Experimento a ciegas con verdad conocida para el explorador.

EN ESTE REPOSITORIO solo se usa como biblioteca: pruebas_restaurador.py toma de aquí danar_chasquidos.
Ejecutarlo por separado requiere tus propios WAV (A1.wav, M1.wav, M2.wav) en la carpeta ENTRADAS_EXPERIMENTO y,
en modo «prueba», un SELLO.txt propio con tus predicciones selladas.

1. Se toma un audio limpio: la VERDAD.
2. Se daña a propósito, con semilla fija: bits perdidos, recorte o chasquidos.
3. El explorador repara viendo SOLO el audio dañado (y qué daño fue). Nunca ve la verdad.
4. Se compara con la verdad: cuánto se acercó, cuántos bits recuperó en promedio y si lo que
   entregó es un universo posible de verdad (consistencia bit a bit).

Uso:
  python -I -B experimento.py desarrollo   # A1: para ajustar el explorador
  python -I -B experimento.py prueba       # M1 y M2: solo DESPUÉS de sellar las predicciones

Escribe los WAV en la carpeta de la variable AUDIO_EXPERIMENTO (no se publican)
y los números en resultados/<grupo>.json.
"""

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))            # con «python -I» la carpeta del script no se agrega sola

import explorador as ex                   # noqa: E402

ENTRADAS = Path(os.environ.get("ENTRADAS_EXPERIMENTO", "entradas"))      # WAV de prueba propios (no vienen en el repo)
AUDIO = Path(os.environ.get("AUDIO_EXPERIMENTO", "audio-experimento"))
RESULTADOS = AQUI / "resultados"
SEMILLA = 1925                  # año de los discos viejos que queremos salvar
CHASQUIDOS_POR_SEGUNDO = 20
UMBRAL_DANO_FUERTE = 64         # para medir la detección: muestras con daño de más de 64 pasos


def senales(grupo):
    """(nombre, muestras, frecuencia) de cada audio limpio del grupo."""
    if grupo == "desarrollo":
        lista = [("A1", ENTRADAS / "A1.wav", None)]
    else:
        lista = [("M1", ENTRADAS / "M1.wav", None), ("M2", ENTRADAS / "M2.wav", 15)]
    faltan = [str(r) for _, r, _ in lista if not r.is_file()]
    if faltan:
        sys.exit("Faltan tus WAV de entrada (ver el comienzo de este archivo): " + ", ".join(faltan))
    for nombre, ruta, segundos in lista:
        muestras, hz = ex.leer_wav(ruta)
        if segundos:
            muestras = muestras[:segundos * hz]
        yield nombre, muestras, hz


# ----------------------------------------------------------------------------- daños (con semilla)

def danar_bits(x, perdidos):
    paso = 1 << perdidos
    return (x // paso) * paso


def danar_chasquidos(x, hz):
    """Rayones de disco: ráfagas cortas y fuertes, iguales en los dos canales."""
    rng = np.random.default_rng(SEMILLA)
    n, canales = x.shape
    cuantos = int(round(CHASQUIDOS_POR_SEGUNDO * n / hz))
    inicios = np.sort(rng.choice(np.arange(16, n - 64), size=cuantos, replace=False))
    y = x.astype(float).copy()
    for s in inicios:
        largo = int(rng.integers(1, 41))
        t = np.arange(largo)
        rafaga = (rng.uniform(0.3, 1.0) * 32767 * rng.choice([-1, 1]) * np.exp(-t / max(1.0, largo / 3))
                  * (1 + 0.5 * rng.standard_normal(largo)))
        for canal in range(canales):
            y[s:s + largo, canal] += rafaga * rng.uniform(0.8, 1.2)
    y = np.clip(np.round(y), -32768, 32767).astype(np.int64)
    return y, np.any(y != x, axis=1)


def interpolar_lineal(y, mascara):
    """La reparación más simple: una línea recta entre las muestras buenas de cada lado."""
    salida = y.astype(float).copy()
    indice = np.arange(len(y))
    for canal in range(y.shape[1]):
        salida[mascara, canal] = np.interp(indice[mascara], indice[~mascara], y[~mascara, canal])
    return np.round(salida).astype(np.int64)


# ----------------------------------------------------------------------------- medidas

def snr_db(verdad, estimado, donde=None):
    """Relación señal a error en decibeles (más alto = más cerca de la verdad)."""
    v = verdad.astype(float)
    e = estimado.astype(float) - v
    if donde is not None:
        v, e = v[donde], e[donde]
    potencia_error = float(np.sum(e ** 2))
    return float("inf") if potencia_error == 0 else round(10 * np.log10(float(np.sum(v ** 2)) / potencia_error), 3)


def huella(muestras):
    return hashlib.sha256(np.clip(muestras, -32768, 32767).astype("<i2").tobytes()).hexdigest()


def comparar(verdad, base, reparado, donde=None):
    """Medidas de la reparación contra la verdad, y de la adivinanza simple (base) para comparar."""
    m = {"snr_base_db": snr_db(verdad, base), "snr_reparado_db": snr_db(verdad, reparado),
         "exactas_base": round(float(np.mean(base == verdad)), 6),
         "exactas_reparado": round(float(np.mean(reparado == verdad)), 6),
         "error_maximo_reparado": int(np.max(np.abs(reparado - verdad)))}
    m["bits_recuperados"] = round((m["snr_reparado_db"] - m["snr_base_db"]) / 6.0206, 3)
    if donde is not None:
        m["snr_base_en_danadas_db"] = snr_db(verdad, base, donde)
        m["snr_reparado_en_danadas_db"] = snr_db(verdad, reparado, donde)
        m["mejora_en_danadas_db"] = round(m["snr_reparado_en_danadas_db"] - m["snr_base_en_danadas_db"], 3)
    return m


def cifras_de_universos(log10_universos):
    """Cuántas cifras tiene el número de universos posibles."""
    return int(np.floor(log10_universos)) + 1


# ----------------------------------------------------------------------------- un audio, todos los daños

def probar(nombre, x, hz):
    resultados = {}
    guardar = lambda caso, tipo, m: ex.escribir_wav(AUDIO / f"{nombre}.{caso}.{tipo}.wav", m, hz)

    # 1 y 2) Bits perdidos: cada muestra vive en una caja de 2^k valores
    for perdidos in (8, 12):
        caso = f"bits-{perdidos}"
        y = danar_bits(x, perdidos)
        medio = y + (1 << perdidos) // 2                       # la adivinanza simple: el centro de la caja
        t0 = time.perf_counter()
        reparado = ex.reparar_bits(y, perdidos)
        segundos = time.perf_counter() - t0
        m = comparar(x, medio, reparado)
        m.update(segundos=round(segundos, 1), azar_exacto=round(1 / (1 << perdidos), 6),
                 consistente=bool(np.array_equal(danar_bits(reparado, perdidos), y)),
                 huella_danado=huella(y), huella_reparado_vuelto_a_danar=huella(danar_bits(reparado, perdidos)),
                 cifras_universos=cifras_de_universos(x.size * perdidos * np.log10(2)))
        resultados[caso] = m
        for tipo, datos in (("danado", y), ("base", medio), ("reparado", reparado)):
            guardar(caso, tipo, datos)
        print(f"  {nombre} {caso}: {m['snr_base_db']} -> {m['snr_reparado_db']} dB "
              f"({m['bits_recuperados']:+.3f} bits) consistente={m['consistente']} {segundos:.0f} s", flush=True)

    # 3) Recorte: se pierde lo que pasaba del techo (el 2 % más fuerte)
    caso = "recorte"
    techo = int(np.percentile(np.abs(x), 98))
    y = np.clip(x, -techo, techo)
    recortadas = np.any(np.abs(y) >= techo, axis=1)
    t0 = time.perf_counter()
    reparado = ex.reparar_recorte(y, techo)
    segundos = time.perf_counter() - t0
    m = comparar(x, y, reparado, recortadas)
    n_rec = int(np.sum(np.abs(y) >= techo))
    log10_u = float(np.sum(np.where(y >= techo, np.log10(32767 - techo + 1), 0))
                    + np.sum(np.where(y <= -techo, np.log10(32768 - techo + 1), 0)))
    m.update(segundos=round(segundos, 1), techo=techo, muestras_recortadas=n_rec,
             fraccion_recortada=round(n_rec / x.size, 4),
             consistente=bool(np.array_equal(np.clip(reparado, -techo, techo), y)),
             huella_danado=huella(y), huella_reparado_vuelto_a_danar=huella(np.clip(reparado, -techo, techo)),
             cifras_universos=cifras_de_universos(log10_u))
    resultados[caso] = m
    for tipo, datos in (("danado", y), ("reparado", reparado)):
        guardar(caso, tipo, datos)
    print(f"  {nombre} {caso}: en las recortadas {m['snr_base_en_danadas_db']} -> {m['snr_reparado_en_danadas_db']} dB, "
          f"todo {m['snr_base_db']} -> {m['snr_reparado_db']} dB, consistente={m['consistente']} {segundos:.0f} s", flush=True)

    # 4 y 5) Chasquidos: con el mapa de los rayones y a ciegas
    y, mapa = danar_chasquidos(x, hz)
    fuerte = np.any(np.abs(y - x) > UMBRAL_DANO_FUERTE, axis=1)
    lineal = interpolar_lineal(y, mapa)
    guardar("chasquidos", "danado", y)
    guardar("chasquidos", "lineal", lineal)
    for caso, mascara_dada in (("chasquidos-mapa", mapa), ("chasquidos-ciegas", None)):
        t0 = time.perf_counter()
        reparado, usada = ex.reparar_chasquidos(y, mascara_dada)
        segundos = time.perf_counter() - t0
        base = lineal if mascara_dada is not None else y
        m = comparar(x, base, reparado, mapa)
        m.update(segundos=round(segundos, 1), chasquidos=len(ex.tramos(mapa)),
                 muestras_danadas=int(mapa.sum()), base=("línea recta" if mascara_dada is not None else "sin reparar"),
                 consistente=bool(np.array_equal(reparado[~usada], y[~usada])),
                 cifras_universos=cifras_de_universos(float(usada.sum()) * x.shape[1] * np.log10(65536)))
        if mascara_dada is None:
            m.update(detectadas=int(usada.sum()), recall_fuertes=round(float(np.mean(usada[fuerte])), 4),
                     precision=round(float(np.mean(mapa[usada])), 4) if usada.any() else 0.0,
                     snr_lineal_mismo_mapa_db=snr_db(x, interpolar_lineal(y, usada)))
        resultados[caso] = m
        guardar(caso, "reparado", reparado)
        extra = f" recall={m.get('recall_fuertes')} precision={m.get('precision')}" if mascara_dada is None else ""
        print(f"  {nombre} {caso}: todo {m['snr_base_db']} -> {m['snr_reparado_db']} dB; en dañadas "
              f"{m['snr_base_en_danadas_db']} -> {m['snr_reparado_en_danadas_db']} dB{extra} {segundos:.0f} s", flush=True)
    return resultados


def main():
    grupo = sys.argv[1] if len(sys.argv) > 1 else "desarrollo"
    if grupo not in ("desarrollo", "prueba"):
        sys.exit("Uso: python -I -B experimento.py desarrollo|prueba")
    if grupo == "prueba" and not (AQUI / "SELLO.txt").is_file():
        sys.exit("Primero hay que sellar las predicciones (falta SELLO.txt).")
    senales_del_grupo = list(senales(grupo))           # primero se revisan las entradas; luego se crean carpetas
    AUDIO.mkdir(parents=True, exist_ok=True)
    RESULTADOS.mkdir(exist_ok=True)
    todo = {"grupo": grupo, "semilla": SEMILLA,
            "huella_explorador": hashlib.sha256((AQUI / "explorador.py").read_bytes()).hexdigest(),
            "senales": {}}
    for nombre, x, hz in senales_del_grupo:
        print(f"{nombre}: {len(x) / hz:.1f} s, {hz} Hz, {x.shape[1]} canales", flush=True)
        todo["senales"][nombre] = {"hz": hz, "segundos": round(len(x) / hz, 3), "huella_verdad": huella(x),
                                   "casos": probar(nombre, x, hz)}
    (RESULTADOS / f"{grupo}.json").write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Escrito:", RESULTADOS / f"{grupo}.json")


if __name__ == "__main__":
    main()
