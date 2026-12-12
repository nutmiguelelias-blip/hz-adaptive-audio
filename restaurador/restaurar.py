"""Restaurador único: de un audio dañado a uno restaurado, en un solo paso.

Junta las piezas que mejor salieron en las pruebas selladas (ver README.md):
  1. Chasquidos  -> relleno_v3.reparar_chasquidos_v3 (a ciegas: el detector busca los rayones solo).
  2. Soplido     -> ruido.bajar_soplido, con la huella del surco de entrada si surco_v3 lo encuentra
                    en los primeros 20 s (si no, la estima de toda la grabación). Se BAJA, no se quita.
  3. Agudos      -> plausibles, NO los originales: «no» (no inventar), «v2» o «v4».
  4. Techo       -> si la onda reconstruida pasa de 0 dBFS entre muestra y muestra (pico entre
                    muestras, «true peak»), se baja el volumen lo justo para que no se sature al reproducir.

Uso (desde la carpeta del proyecto):
  python -I -B restaurar.py ENTRADA SALIDA.wav [--agudos no|v2|v4] [--principio ARCHIVO] [--corte HZ] [--sin-chasquidos]
                            [--sin-soplido] [--etapas] [--huecos-ia no|auto|moliner|aidd] [--forzar]

  ENTRADA puede ser cualquier audio que ffmpeg entienda (wav, flac, mp3...): se pasa a WAV de 16 bits,
  a 48 kHz si venía con más y a estéreo si traía más de 2 canales (5.1, cuadrafónico...). Junto a SALIDA se escribe un informe con el mismo nombre y .informe.json
  (para restaurado.wav: restaurado.informe.json) con todo lo que se hizo. Hacen falta ffmpeg y ffprobe.
  Con --etapas también se guardan los pasos intermedios (sin chasquidos, sin soplido, lo quitado...).
  Con --principio se da aparte el principio del disco (si ENTRADA es un fragmento de en medio, no trae
  su surco de entrada; el surco se busca en los primeros 20 s de ARCHIVO).
  Con --huecos-ia (opcional) se rellenan antes los cortes digitales con modelos de terceros (ver TERCEROS.md).
  SALIDA debe terminar en .wav y no puede ser la entrada. Si SALIDA (o su informe, o sus etapas) ya existe,
  no se reemplaza salvo que se pida con --forzar. Todo eso se revisa ANTES de empezar a trabajar.

Las piezas no se cambian aquí: solo se usan.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))            # con «python -I» la carpeta del script no se agrega sola

import numpy as np                       # noqa: E402

import explorador as ex                  # noqa: E402
import ruido                             # noqa: E402
import relleno_v3                        # noqa: E402
import surco_v3                          # noqa: E402
import agudos_v4                         # noqa: E402

TOPE_HZ = 48000          # límite de trabajo: lo que venga a más (88,2 o 96 kHz) se baja a 48 kHz y a 16 bits,
                         # redondeando sin «dither». Los agudos se inventan hasta 16 kHz.
SURCO_S = 20             # el surco de entrada se busca en los primeros 20 s
TECHO = 0.99             # pico máximo entre muestras (≈ −0,09 dBTP; 1.0 = 0 dBTP)
MIN_CUADROS = 8192       # menos muestras que esto (≈ 0,17 s a 48 kHz) no alcanzan para medir el ruido
CORTE_MIN_HZ = 200       # --corte dado a mano: entre esto y la mitad de la frecuencia de muestreo
AVISOS = []              # cosas que conviene contar en el informe (por ejemplo, «se mezcló a estéreo»)


# ----------------------------------------------------------------------------- leer y escribir

def leer(ruta):
    """(muestras enteras (cuadros, canales), hz). Si no es WAV de 16 bits, mono o estéreo y a <= 48 kHz,
    lo convierte con ffmpeg. Si algo falla, sale con un mensaje claro (sin traza de Python)."""
    ruta = Path(ruta)
    if not ruta.is_file():
        raise SystemExit(f"No existe el archivo: {ruta}")
    ruta = ruta.resolve()                   # ruta completa: un nombre que empieza con «-» no parece una opción
    try:
        muestras, hz = ex.leer_wav(ruta)
        if hz <= TOPE_HZ and muestras.shape[1] <= 2:
            return muestras, hz
    except (SystemExit, Exception):
        pass
    hz, canales = _datos_de(ruta)
    with tempfile.TemporaryDirectory() as carpeta:
        destino = Path(carpeta) / "entrada.wav"
        orden = ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(ruta), "-map", "0:a:0",
                 "-c:a", "pcm_s16le"]
        if hz > TOPE_HZ:                    # soxr da mejor calidad, pero no todas las compilaciones lo traen
            orden += ["-af", f"aresample={TOPE_HZ}:" + ("resampler=soxr" if _tiene_soxr() else "filter_size=64")]
        if canales > 2:                     # 5.1, cuadrafónico...: ffmpeg los mezcla a estéreo
            orden += ["-ac", "2"]
            AVISOS.append(f"{ruta.name} traía {canales} canales: se mezcló a estéreo")
        orden += ["-map_metadata", "-1", str(destino)]
        _correr_herramienta(orden, f"convertir {ruta.name}")
        return ex.leer_wav(destino)


def _correr_herramienta(orden, que):
    """Corre ffmpeg o ffprobe. Si falta o falla, sale con un mensaje que se entiende."""
    try:
        return subprocess.run(orden, capture_output=True, text=True, errors="replace", check=True)
    except FileNotFoundError:
        raise SystemExit(f"No encuentro «{orden[0]}». Instala ffmpeg (trae ffprobe) y agrégalo al PATH.") from None
    except subprocess.CalledProcessError as fallo:
        lineas = (fallo.stderr or "").strip().splitlines()
        raise SystemExit(f"{orden[0]} no pudo {que}: {lineas[-1] if lineas else 'no dijo por qué'}") from None


def _datos_de(ruta):
    """(frecuencia de muestreo, canales) de la primera pista de audio, según ffprobe."""
    r = _correr_herramienta(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                             "stream=sample_rate,channels", "-of", "default=noprint_wrappers=1", str(ruta)],
                            f"leer {ruta.name}")
    datos = dict(linea.split("=", 1) for linea in r.stdout.splitlines() if "=" in linea)
    if not (datos.get("sample_rate", "").isdigit() and datos.get("channels", "").isdigit()):
        raise SystemExit(f"{ruta.name} no tiene una pista de audio que se pueda leer.")
    return int(datos["sample_rate"]), int(datos["channels"])


def _tiene_soxr():
    """¿Este ffmpeg trae el remuestreador soxr? (lo dice su «configuration»)."""
    return "--enable-libsoxr" in _correr_herramienta(["ffmpeg", "-hide_banner", "-version"], "decir su versión").stdout


def revisar_largo(muestras, hz, nombre):
    """Un audio muy corto no alcanza para medir el ruido: se avisa en vez de fallar a la mitad."""
    if len(muestras) < MIN_CUADROS:
        raise SystemExit(f"{nombre} tiene muy pocas muestras: {len(muestras)} ({len(muestras) / max(hz, 1):.3f} s). "
                         f"Hacen falta al menos {MIN_CUADROS} muestras (≈ {MIN_CUADROS / 48000:.2f} s a 48 kHz).")


def _mismo_archivo(a, b):
    a, b = Path(a), Path(b)
    if a.exists() and b.exists():
        return os.path.samefile(a, b)
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def revisar_salida(salida, protegidos, etapas, forzar):
    """Se revisa ANTES de trabajar: que sea un .wav, que no sea una carpeta, que no pise la entrada y
    que no reemplace nada sin --forzar. Devuelve la ruta de la salida, con su carpeta ya creada."""
    destino = Path(salida)
    if destino.is_dir():
        raise SystemExit(f"La salida es una carpeta, no un archivo: {destino}")
    if destino.suffix.lower() != ".wav":
        raise SystemExit(f"La salida siempre es WAV de 16 bits: ponle la extensión .wav (diste «{destino.name}»).")
    a_escribir = [destino, destino.with_name(destino.stem + ".informe.json")]
    if etapas:
        a_escribir += [destino.with_name(f"{destino.stem}.{n}.wav")
                       for n in ("sin-chasquidos", "sin-soplido", "soplido-quitado", "agudos-inventados")]
    for archivo in a_escribir:
        for otro in protegidos:
            if _mismo_archivo(archivo, otro):
                raise SystemExit(f"No se puede escribir en {archivo}: es tu archivo de entrada y se perdería.")
    existentes = [str(a) for a in a_escribir if a.exists()]
    if existentes and not forzar:
        raise SystemExit("Ya existen y no los reemplazo (agrega --forzar si quieres reemplazarlos):\n  "
                         + "\n  ".join(existentes))
    destino.parent.mkdir(parents=True, exist_ok=True)
    return destino


def a_enteros(x):
    return np.clip(np.round(np.asarray(x, dtype=float)), -32768, 32767).astype(np.int64)


# ----------------------------------------------------------------------------- techo entre muestras (true peak)

def curva_entre_muestras(x, por_muestra=4, taps_por_fase=48):
    """La onda que dibuja el reproductor ENTRE muestra y muestra (4 veces más fina), con un
    filtro sinc con ventana de Kaiser (la vigila prueba_techo_con_audio_saturado en pruebas_restaurador.py)."""
    x = np.asarray(x, dtype=float)
    largo = taps_por_fase * por_muestra
    n = np.arange(largo) - (largo - 1) / 2
    h = np.sinc(n / por_muestra) * np.kaiser(largo, 8.0)
    h *= por_muestra / h.sum()
    salida = np.zeros(len(x) * por_muestra)
    for fase in range(por_muestra):
        salida[fase::por_muestra] = np.convolve(x, h[fase::por_muestra], mode="same")
    return salida


def bajar_al_techo(canales):
    """Si la onda real de algún canal pasa del techo, baja TODOS los canales lo mismo. Devuelve (canales, dB)."""
    pico = max(float(np.max(np.abs(curva_entre_muestras(c / 32768.0)))) for c in canales)
    if pico <= TECHO:
        return canales, 0.0
    g = TECHO / pico
    return [c * g for c in canales], round(20 * np.log10(g), 2)


# ----------------------------------------------------------------------------- restaurar

def restaurar(muestras, hz, agudos="v2", chasquidos=True, soplido=True, principio=None, corte_hz=None):
    """Devuelve (salida (cuadros, canales) en enteros, etapas, informe).
    principio: (muestras, hz) del principio del disco, si `muestras` es un fragmento de en medio.
    corte_hz: la frecuencia (Hz) desde la que se inventan agudos, dada a mano (si no, se mide comparando
              música y ruido; con un audio SIN ruido esa medida falla y pone el corte muy arriba: entonces
              hay que darla)."""
    if len(muestras) < MIN_CUADROS or (principio is not None and len(principio[0]) < MIN_CUADROS):
        raise ValueError(f"audio demasiado corto: hacen falta al menos {MIN_CUADROS} muestras")
    if corte_hz is not None and not (np.isfinite(corte_hz) and CORTE_MIN_HZ <= corte_hz < hz / 2):
        raise ValueError(f"corte_hz debe estar entre {CORTE_MIN_HZ} y {hz / 2:g} Hz")
    t0 = time.time()
    informe = {"hz": hz, "canales": int(muestras.shape[1]), "segundos_de_audio": round(len(muestras) / hz, 2)}
    etapas = {}

    # 1. chasquidos
    if chasquidos:
        limpio, mascara, datos = relleno_v3.reparar_chasquidos_v3(muestras)
        informe["chasquidos"] = {"huecos": len(ex.tramos(mascara)), "fraccion_marcada": round(float(mascara.mean()), 5),
                                 "motivos": [c["motivos"] for c in datos["por_canal"]],
                                 "autorrevision_corrigio": [c["autorrevision_corrigio"] for c in datos["por_canal"]]}
        etapas["sin-chasquidos"] = limpio
    else:
        limpio = muestras
        informe["chasquidos"] = "apagado"

    # 2. soplido. El surco se busca en el principio YA SIN CHASQUIDOS (en mono): en 8 orquestas de
    #    desarrollo (semillas dentro del rango 31-42, surco real de 2,0 s) así se acercó más en las 8; con el audio
    #    crudo los chasquidos lo hacían pasarse hasta 4,2 s (metiendo música en la huella del ruido).
    canales = [limpio[:, k].astype(float) for k in range(limpio.shape[1])]
    if soplido:
        if principio is None:
            fuente, hz_fuente = limpio, hz
        else:
            fuente, hz_fuente = principio
            if chasquidos:
                fuente = relleno_v3.reparar_chasquidos_v3(fuente[:SURCO_S * hz_fuente])[0]
        inicio = fuente[:SURCO_S * hz_fuente].astype(float).mean(axis=1)
        entrada, motivo = surco_v3.buscar_entrada_v3(inicio, hz_fuente, devolver_motivo=True)
        if entrada is not None and hz_fuente != hz:          # la huella de ruido debe tener la misma frecuencia
            entrada, motivo = None, f"surco hallado a {hz_fuente} Hz, distinto de {hz} Hz: no se usa"
        # La mezcla mono solo dice CUÁNTO dura el surco; la huella del ruido se toma de cada canal,
        # porque cada canal tiene su propio volumen (error hallado con un estéreo L, L/2; lo vigila prueba_estereo).
        largo = 0 if entrada is None else len(entrada)
        nuevos, cortes = [], []
        for k, c in enumerate(canales):
            if largo == 0:
                propia = None
            elif principio is None:
                propia = c[:largo]
            else:
                propia = fuente[:largo, min(k, fuente.shape[1] - 1)].astype(float)
            y, datos = ruido.bajar_soplido(c, hz, "explorador", propia)
            nuevos.append(y)
            cortes.append(datos["corte_hz"])
        etapas["soplido-quitado"] = np.stack([a - b for a, b in zip(canales, nuevos)], axis=1)
        canales = nuevos
        etapas["sin-soplido"] = np.stack(canales, axis=1)
        informe["soplido"] = {"surco_s": None if entrada is None else round(len(entrada) / hz, 2),
                              "como_se_busco": motivo, "corte_hz": cortes}
    else:
        cortes = [None] * len(canales)
        informe["soplido"] = "apagado"

    # 3. agudos plausibles
    if agudos != "no" and any(np.any(c) for c in canales):
        nuevos, datos_agudos = [], []
        for c, corte in zip(canales, cortes):
            if not np.any(c):                                  # del silencio no se inventa nada (solo ese canal)
                nuevos.append(c)
                datos_agudos.append({"nota": "canal en silencio: no se inventa nada"})
                continue
            if corte_hz is not None:                           # dado a mano: manda sobre lo medido
                corte = float(corte_hz)
            elif corte is None:                                # sin soplido no hay corte medido: se mide aquí
                corte = ruido.corte_de_la_musica(np.abs(ruido.espectro(c)) ** 2,
                                                 ruido.huella_sin_entrada(np.abs(ruido.espectro(c)) ** 2, hz), hz)
            if agudos == "v4":
                y, _, d = agudos_v4.regenerar_agudos_v4(c, hz, corte, "armonicos")
            else:
                y, _, d = ruido.regenerar_agudos(c, hz, corte, "armonicos")
            nuevos.append(y)
            datos_agudos.append({k: (float(v) if isinstance(v, (np.floating, float)) else v) for k, v in d.items()})
        etapas["agudos-inventados"] = np.stack([a - b for a, b in zip(nuevos, canales)], axis=1)
        canales = nuevos
        informe["agudos"] = {"version": agudos, "por_canal": datos_agudos}
    else:
        informe["agudos"] = "no (no se inventa nada)" if agudos == "no" else "no: todo está en silencio"

    # 4. techo entre muestras
    canales, bajado = bajar_al_techo(canales)
    informe["techo"] = {"bajado_db": bajado, "techo": TECHO}
    salida = a_enteros(np.stack(canales, axis=1))
    informe["segundos_de_trabajo"] = round(time.time() - t0, 1)
    return salida, etapas, informe


def main():
    p = argparse.ArgumentParser(description="Restaurar un audio dañado (chasquidos, soplido y agudos plausibles).")
    p.add_argument("entrada")
    p.add_argument("salida")
    p.add_argument("--agudos", choices=["no", "v2", "v4"], default="v2",
                   help="v2 (por defecto): sigue la caída de abajo; v4: más prudente si la caída es empinada; no: nada")
    p.add_argument("--principio", help="el principio del disco, si ENTRADA es un fragmento de en medio")
    p.add_argument("--corte", type=float,
                   help=f"frecuencia (Hz) desde la que se inventan agudos, dada a mano (si el audio no tiene ruido); "
                        f"entre {CORTE_MIN_HZ} y la mitad de la frecuencia de muestreo")
    p.add_argument("--sin-chasquidos", action="store_true")
    p.add_argument("--sin-soplido", action="store_true")
    p.add_argument("--etapas", action="store_true", help="guardar también los pasos intermedios")
    p.add_argument("--huecos-ia", choices=["no", "auto", "moliner", "aidd"], default="no",
                   help="rellenar CORTES DIGITALES (tramos de ceros de 5 a 1000 ms) con un modelo de difusión. "
                        "Inventa algo plausible, no lo original. Necesita los modelos aparte (ver TERCEROS.md). "
                        "auto: Moliner si el corte dura menos de 125 ms, AIDD si dura 125 ms o más")
    p.add_argument("--forzar", action="store_true", help="reemplazar la salida (y su informe y etapas) si ya existen")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")   # una consola que no entiende «ñ» o «音» no rompe el final

    protegidos = [a.entrada] + ([a.principio] if a.principio else [])
    destino = revisar_salida(a.salida, protegidos, a.etapas, a.forzar)
    muestras, hz = leer(a.entrada)
    revisar_largo(muestras, hz, "La entrada")
    if a.corte is not None and not (np.isfinite(a.corte) and CORTE_MIN_HZ <= a.corte < hz / 2):
        raise SystemExit(f"--corte debe ser un número entre {CORTE_MIN_HZ} y {hz // 2} Hz "
                         f"(la mitad de la frecuencia de muestreo, {hz} Hz); diste {a.corte}.")
    principio = leer(a.principio) if a.principio else None
    if principio is not None:
        revisar_largo(*principio, "El archivo de --principio")
    informe_huecos = None
    if a.huecos_ia != "no":                    # paso 0 (opcional): cortes digitales, con los modelos en su caja
        import huecos_ia
        muestras, informe_huecos = huecos_ia.rellenar(muestras, hz, a.huecos_ia)
    salida, etapas, informe = restaurar(muestras, hz, a.agudos, not a.sin_chasquidos, not a.sin_soplido, principio, a.corte)
    if informe_huecos is not None:
        informe["huecos_ia"] = informe_huecos
    if AVISOS:
        informe["avisos"] = AVISOS
    ex.escribir_wav(destino, salida, hz)
    if a.etapas:
        for nombre, datos in etapas.items():
            ex.escribir_wav(destino.with_name(f"{destino.stem}.{nombre}.wav"), a_enteros(datos), hz)
    informe["entrada"], informe["salida"] = str(Path(a.entrada).resolve()), str(destino.resolve())
    destino.with_name(destino.stem + ".informe.json").write_text(
        json.dumps(informe, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(informe, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
