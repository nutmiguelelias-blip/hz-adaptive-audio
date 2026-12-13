# Banco de pruebas: fabrica WAV al azar, empaqueta con hzmaster2, extrae y anota si el viaje vuelve bien.
# Dueño: Miguel Elias. Comentarios en español.
#
# Orden de los sorteos de un caso M1 (etiqueta "M1|<i>"):
#   1 frecuencia, 2 canales, 3 tramo de duración, 4 número de muestras dentro del tramo,
#   5 tasa, 6 señal, 7 cabecera, 8 etiquetas.
#   Después, solo los de la señal elegida, en este orden:
#     música: inicio del recorte
#     mezcla: inicio, bits de bajada del ruido (0..8)
#     ruido: bits de bajada (0 es ruido a tope)
#     tono: hercios, amplitud
#     barrido: hercios de inicio, hercios de fin, amplitud
#     impulsos: cantidad, y por cada golpe la posición y el signo (0 = 32767, 1 = -32768)
#     cuadrada: periodo
#     extremos y silencio: nada
#     continua: el valor fijo
#   Después, solo los de la cabecera elegida:
#     antes: largo del trozo LIST (2..200)
#     despues: largo del trozo final (1..300)
#     riff_falso: 0 -> tamaño 0, 1 -> tamaño 0xFFFFFFFF
#     normal y extensible: nada
#   Los bytes de muestras salen de la etiqueta "M1|<i>|datos".
#   Los bytes de relleno de los trozos salen de "M1|<i>|relleno".
# E1 usa la etiqueta "E1|<i>" y solo los tres primeros tramos (pesos 20, 50 y 25).
#   Si el número 0..99 cae en 95..99, se queda el tramo de 5 a 20 s.
# M3 base usa "M3|base|<j>": frecuencia, canales, muestras de 0,5 s a 8 s (un solo tramo),
#   tasa, señal, parámetros de la señal y, si j es par, los dos largos de trozo.
#   La cabecera par es un trozo antes y otro después; la impar es normal. Etiquetas ASCII fijas.
#   Cada daño usa la etiqueta "M3|<j>|<k>" (k de 1 a 20) para sus posiciones.

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

# La herramienta vive al lado de esta carpeta: mp3-master/hzmaster2.py
HERRAMIENTA_DEFECTO = Path(__file__).resolve().parent.parent / "hzmaster2.py"
HUELLA_MUSICA = "6c9ee9cd0a167448646f92067942a830f16a97d93ba3757667ea2ab468c906d4"
# subprocess es como pedirle a Windows que abra otro programa y esperar a que termine.
TOPE_IDA = 300
TOPE_DANO = 120
SALIDA_OK = 0
SALIDA_FALLO = 2
SALIDA_INCOMPLETO = 3
CANDADO = threading.Lock()
GUID_PCM = bytes((
    0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x10, 0x00,
    0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71,
))
DUENO_PRIV = b"hz-adaptive-audio.ficha.v2"
MAGIA = b"HZMST02\x00"
ALFABETO_SHA = "0123456789abcdef"

FRECUENCIAS = ((48000, 40), (44100, 40), (32000, 20))
CANALES = ((2, 70), (1, 30))
TASAS = ((320, 60), (256, 10), (192, 10), (160, 5), (128, 15))
SENALES = (
    ("musica", 30), ("mezcla", 12), ("ruido", 10), ("tono", 10),
    ("barrido", 8), ("impulsos", 7), ("cuadrada", 7), ("extremos", 7),
    ("silencio", 5), ("continua", 4),
)
CABECERAS = (
    ("normal", 70), ("antes", 10), ("despues", 8),
    ("extensible", 7), ("riff_falso", 5),
)
ETIQUETAS = (("sin", 40), ("ascii", 20), ("acentos", 20), ("otros", 20))
VALORES_EXTREMOS = np.array([-32768, -1, 0, 1, 32767], dtype=np.int16)

NOMBRES_DANO = {
    1: "bit en cabecera ID3",
    2: "bit en marcos de texto",
    3: "bit en JSON",
    4: "bit en ficha comprimida",
    5: "bit en cabecera o cola WAV",
    6: "bit en audio MP3",
    7: "corte en el audio",
    8: "corte en la etiqueta",
    9: "byte quitado",
    10: "byte metido",
    11: "512 bytes invertidos",
    12: "128 bytes al final",
    13: "bits_ficha a 1",
    14: "bits_ficha a 2",
    15: "bits_ficha a 4",
    16: "digito de n_muestras",
    17: "digito de desfase_muestras",
    18: "digito de ganancia_num",
    19: "canales cambiado",
    20: "letra de sha256_master_wav",
}

CLASE_INOFENSIVO = "daño inofensivo"
CLASE_DISTINTO = "FALLO, WAV distinto sin avisar"
CLASE_MEDIAS = "FALLO, archivo a medias"
CLASE_COLGADO = "FALLO, colgado"
CLASE_LIMPIO = "rechazo limpio"
CLASE_TROPIEZO = "rechazo con tropiezo"


def flujo(semilla, etiqueta, n):
    # shake_256 es una ruleta fija: la misma semilla y la misma etiqueta sueltan siempre los mismos bytes.
    return hashlib.shake_256(f"{semilla}|{etiqueta}".encode("utf-8")).digest(n)


class Sorteo:
    """Reparte enteros de 8 en 8 bytes, en orden, sin volver a tirar."""

    def __init__(self, semilla, etiqueta):
        bruto = flujo(semilla, etiqueta, 8 * 512)
        self._bloques = [bruto[i:i + 8] for i in range(0, len(bruto), 8)]
        self._i = 0
        self.etiqueta = etiqueta

    def entero(self, a, b):
        if a > b:
            raise RuntimeError(f"rango vacío {a}..{b} en {self.etiqueta}")
        if self._i >= len(self._bloques):
            raise RuntimeError(f"se acabaron los números de {self.etiqueta}")
        bloque = self._bloques[self._i]
        self._i += 1
        return a + int.from_bytes(bloque, "big") % (b - a + 1)


def elegir(sorteo, opciones):
    """Recorre los pesos en el orden escrito. El número va de 0 a 99."""
    r = sorteo.entero(0, 99)
    acum = 0
    for nombre, peso in opciones:
        acum += peso
        if r < acum:
            return nombre
    return opciones[-1][0]


def elegir_tramo(sorteo, modo):
    r = sorteo.entero(0, 99)
    if modo == "e1":
        if r < 20:
            return 0
        if r < 70:
            return 1
        return 2
    if r < 20:
        return 0
    if r < 70:
        return 1
    if r < 95:
        return 2
    return 3


def limites_tramo(tramo, hz):
    tabla = (
        (1, 2000),
        (2001, 5 * hz),
        (5 * hz + 1, 20 * hz),
        (20 * hz + 1, 60 * hz),
    )
    return tabla[tramo]


def path_io(ruta):
    """En Windows, una ruta de 240 letras o más se abre con el prefijo \\\\?\\."""
    texto = os.path.abspath(str(ruta))
    if os.name == "nt" and len(texto) >= 240 and not texto.startswith("\\\\?\\"):
        return "\\\\?\\" + texto
    return texto


def sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(path_io(ruta), "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def escribir_bytes(ruta, datos):
    destino = Path(ruta)
    os.makedirs(path_io(destino.parent), exist_ok=True)
    with open(path_io(destino), "wb") as f:
        f.write(datos)


def existe_archivo(ruta):
    return os.path.isfile(path_io(ruta))


def tamano_archivo(ruta):
    return os.path.getsize(path_io(ruta))


def leer_bytes(ruta):
    with open(path_io(ruta), "rb") as f:
        return f.read()


def aviso(texto):
    print(texto, file=sys.stderr, flush=True)


def avisar_huella(huella):
    if huella != HUELLA_MUSICA:
        print(
            "Aviso: la música no tiene la huella publicada; los casos no coincidirán con los publicados.",
            flush=True,
        )


def decodificar_synchsafe(cuatro):
    return (cuatro[0] << 21) | (cuatro[1] << 14) | (cuatro[2] << 7) | cuatro[3]


def pcm_desde_bytes(datos):
    """Lee el primer fmt y el primer data. Ignora el tamaño RIFF a propósito."""
    if len(datos) < 12 or datos[:4] != b"RIFF" or datos[8:12] != b"WAVE":
        raise ValueError("no es un WAV RIFF/WAVE")
    pos = 12
    fmt = None
    pcm = None
    while pos + 8 <= len(datos):
        cid = datos[pos:pos + 4]
        csz = struct.unpack_from("<I", datos, pos + 4)[0]
        ini = pos + 8
        fin = ini + csz
        if fin > len(datos):
            raise ValueError("trozo WAV truncado")
        if cid == b"fmt " and fmt is None:
            fmt = datos[ini:fin]
        elif cid == b"data" and pcm is None:
            pcm = datos[ini:fin]
            break
        pos = fin + (csz & 1)
    if fmt is None or pcm is None or len(fmt) < 16:
        raise ValueError("faltan fmt o data")
    etiqueta, canales, hz, _tasa, _alineacion, bits = struct.unpack("<HHIIHH", fmt[:16])
    if bits != 16 or canales < 1:
        raise ValueError(f"se esperaban 16 bits y al menos 1 canal (hay {bits} bits, {canales} canales)")
    if etiqueta not in (1, 0xFFFE):
        raise ValueError(f"formato WAV {etiqueta} no admitido")
    if len(pcm) % (canales * 2) != 0:
        raise ValueError("el data no trae un número entero de muestras")
    muestras = np.frombuffer(pcm, dtype="<i2").reshape(-1, canales).copy()
    return muestras, hz, canales


def leer_pcm(ruta):
    return pcm_desde_bytes(leer_bytes(ruta))


def cargar_musica(ruta):
    datos = Path(ruta).read_bytes()
    huella = hashlib.sha256(datos).hexdigest()
    avisar_huella(huella)
    muestras, _hz, _canales = pcm_desde_bytes(datos)
    if muestras.shape[0] < 1:
        raise RuntimeError("la música no tiene muestras")
    return muestras


def trozo_riff(ident, payload):
    # Si el largo es impar, RIFF pide un byte de relleno. Uso 0.
    relleno = b"\x00" if (len(payload) % 2) else b""
    return struct.pack("<4sI", ident, len(payload)) + payload + relleno


def cuerpo_fmt(hz, canales, extensible):
    base = struct.pack(
        "<HHIIHH",
        0xFFFE if extensible else 1,
        canales,
        hz,
        hz * canales * 2,
        canales * 2,
        16,
    )
    if not extensible:
        return base
    mascara = 0x4 if canales == 1 else 0x3
    extra = struct.pack("<HHI", 22, 16, mascara) + GUID_PCM
    cuerpo = base + extra
    if len(cuerpo) != 40:
        raise RuntimeError("el fmt extensible no mide 40 bytes")
    return cuerpo


def construir_wav(muestras, hz, cabecera, largo_antes=0, largo_despues=0, riff_tamano=None, relleno=b""):
    canales = int(muestras.shape[1])
    pcm = np.ascontiguousarray(muestras, dtype="<i2").tobytes()
    necesario = largo_antes + largo_despues
    if len(relleno) < necesario:
        raise RuntimeError("faltan bytes de relleno para la cabecera")
    partes = [b"WAVE", trozo_riff(b"fmt ", cuerpo_fmt(hz, canales, cabecera == "extensible"))]
    cursor = 0
    if largo_antes:
        partes.append(trozo_riff(b"LIST", relleno[cursor:cursor + largo_antes]))
        cursor += largo_antes
    partes.append(trozo_riff(b"data", pcm))
    if largo_despues:
        partes.append(trozo_riff(b"JUNK", relleno[cursor:cursor + largo_despues]))
    cuerpo = b"".join(partes)
    tam = len(cuerpo) if riff_tamano is None else riff_tamano
    archivo = b"RIFF" + struct.pack("<I", tam & 0xFFFFFFFF) + cuerpo
    if cabecera == "normal" and len(archivo) != 44 + len(pcm):
        raise RuntimeError("la cabecera normal no mide 44 bytes")
    if cabecera == "extensible" and len(archivo) != 68 + len(pcm):
        raise RuntimeError("la cabecera extensible no mide 68 bytes antes de las muestras")
    if cabecera == "riff_falso" and len(archivo) != 44 + len(pcm):
        raise RuntimeError("el RIFF falso debería ser una cabecera de 44 bytes")
    return archivo


def comprobar_escritor_wav():
    """Prueba el escritor sin llamar a la herramienta. Si falla, el banco no mide nada."""
    mono = np.array([[1], [-1], [0], [32767]], dtype=np.int16)
    normal = construir_wav(mono, 48000, "normal")
    leido, hz, ch = pcm_desde_bytes(normal)
    if len(normal) != 44 + 8 or hz != 48000 or ch != 1 or not np.array_equal(leido, mono):
        raise RuntimeError("el WAV normal no se lee igual que se escribió")
    est = np.array([[1, 2], [3, 4]], dtype=np.int16)
    ext = construir_wav(est, 44100, "extensible")
    if struct.unpack_from("<H", ext, 36)[0] != 22:
        raise RuntimeError("cbSize del WAV extensible no es 22")
    if struct.unpack_from("<H", ext, 38)[0] != 16:
        raise RuntimeError("los bits válidos no son 16")
    if struct.unpack_from("<I", ext, 40)[0] != 3:
        raise RuntimeError("la máscara estéreo no es 0x3")
    if GUID_PCM not in ext:
        raise RuntimeError("falta el subformato PCM")
    leido, hz, ch = pcm_desde_bytes(ext)
    if not np.array_equal(leido, est) or hz != 44100 or ch != 2:
        raise RuntimeError("el WAV extensible no se lee igual")
    raro = construir_wav(mono, 32000, "antes", largo_antes=3, relleno=b"abc")
    if b"LIST" not in raro or not np.array_equal(pcm_desde_bytes(raro)[0], mono):
        raise RuntimeError("el trozo LIST tapó las muestras")
    despues = construir_wav(mono, 48000, "despues", largo_despues=1, relleno=b"Z")
    if not np.array_equal(pcm_desde_bytes(despues)[0], mono):
        raise RuntimeError("el trozo final tapó las muestras")
    falso = construir_wav(mono, 48000, "riff_falso", riff_tamano=0)
    if falso[4:8] != b"\x00\x00\x00\x00":
        raise RuntimeError("el tamaño RIFF falso no quedó en 0")
    if not np.array_equal(pcm_desde_bytes(falso)[0], mono):
        raise RuntimeError("el RIFF falso impidió leer las muestras")


def recortar_musica(master, inicio, n, canales):
    trozo = master[inicio:inicio + n]
    if canales == 1:
        return np.ascontiguousarray(trozo[:, 0:1], dtype="<i2")
    if trozo.shape[1] == 1:
        return np.ascontiguousarray(np.repeat(trozo, 2, axis=1), dtype="<i2")
    return np.ascontiguousarray(trozo[:, :2], dtype="<i2")


def a_canales(mono, canales):
    col = np.ascontiguousarray(mono, dtype="<i2").reshape(-1, 1)
    if canales == 2:
        col = np.repeat(col, 2, axis=1)
    return np.ascontiguousarray(col, dtype="<i2")


def seno(n, hz, frecuencias, amplitud):
    # Un seno es una rueda que da vueltas; el barrido acelera la rueda de forma pareja.
    t = np.arange(n, dtype=np.float64) / float(hz)
    if isinstance(frecuencias, tuple):
        f0, f1 = frecuencias
        if n <= 1:
            fase = 2 * np.pi * f0 * t
        else:
            k = (f1 - f0) / (n / float(hz))
            fase = 2 * np.pi * (f0 * t + 0.5 * k * t * t)
    else:
        fase = 2 * np.pi * float(frecuencias) * t
    onda = np.rint(float(amplitud) * np.sin(fase))
    return np.clip(onda, -32768, 32767).astype(np.int16)


def ruido_crudo(semilla, etiqueta, n, canales, bits):
    crudo = np.frombuffer(
        flujo(semilla, f"{etiqueta}|datos", n * canales * 2),
        dtype="<i2",
    ).copy()
    if bits:
        crudo = (crudo.astype(np.int32) >> int(bits)).astype(np.int16)
    return crudo.reshape(n, canales)


def fabricar_muestras(master, semilla, etiqueta, params):
    n = params["n_muestras"]
    canales = params["canales"]
    hz = params["frecuencia_hz"]
    senal = params["senal"]
    if senal == "musica":
        return recortar_musica(master, params["inicio"], n, canales)
    if senal == "mezcla":
        base = recortar_musica(master, params["inicio"], n, canales).astype(np.int32)
        ruido = ruido_crudo(semilla, etiqueta, n, canales, params["bits_bajada"]).astype(np.int32)
        return np.clip(base + ruido, -32768, 32767).astype("<i2")
    if senal == "ruido":
        return ruido_crudo(semilla, etiqueta, n, canales, params["bits_bajada"])
    if senal == "tono":
        return a_canales(seno(n, hz, params["hz_tono"], params["amplitud"]), canales)
    if senal == "barrido":
        return a_canales(
            seno(n, hz, (params["hz_inicio"], params["hz_fin"]), params["amplitud"]),
            canales,
        )
    if senal == "impulsos":
        m = np.zeros((n, canales), dtype=np.int16)
        for pos, signo in zip(params["posiciones"], params["signos"]):
            m[pos, :] = np.int16(32767 if signo == 0 else -32768)
        return m
    if senal == "cuadrada":
        periodo = params["periodo"]
        fase = np.arange(n) % periodo
        valores = np.where(fase < (periodo // 2), -32768, 32767).astype(np.int16)
        return a_canales(valores, canales)
    if senal == "extremos":
        indice = np.frombuffer(flujo(semilla, f"{etiqueta}|datos", n * canales), dtype=np.uint8) % 5
        return VALORES_EXTREMOS[indice].reshape(n, canales).copy()
    if senal == "silencio":
        return np.zeros((n, canales), dtype=np.int16)
    if senal == "continua":
        return np.full((n, canales), params["valor"], dtype=np.int16)
    raise RuntimeError(f"señal desconocida: {senal}")


def fabricar_wav(master, semilla, etiqueta, params):
    muestras = fabricar_muestras(master, semilla, etiqueta, params)
    largo_antes = int(params.get("largo_antes", 0))
    largo_despues = int(params.get("largo_despues", 0))
    relleno = b""
    if largo_antes or largo_despues:
        relleno = flujo(semilla, f"{etiqueta}|relleno", largo_antes + largo_despues)
    return construir_wav(
        muestras,
        params["frecuencia_hz"],
        params["cabecera"],
        largo_antes=largo_antes,
        largo_despues=largo_despues,
        riff_tamano=params.get("riff_tamano"),
        relleno=relleno,
    )


def parametros_senal(sorteo, params, master_n):
    senal = params["senal"]
    n = params["n_muestras"]
    hz = params["frecuencia_hz"]
    if senal in ("musica", "mezcla"):
        if n > master_n:
            raise RuntimeError(f"el recorte de {n} muestras no cabe en la música ({master_n})")
        params["inicio"] = sorteo.entero(0, master_n - n)
    if senal in ("mezcla", "ruido"):
        params["bits_bajada"] = sorteo.entero(0, 8)
    tope = hz // 2 - 1
    if senal == "tono":
        params["hz_tono"] = sorteo.entero(20, tope)
        params["amplitud"] = sorteo.entero(100, 32767)
    if senal == "barrido":
        params["hz_inicio"] = sorteo.entero(20, tope)
        params["hz_fin"] = sorteo.entero(20, tope)
        params["amplitud"] = sorteo.entero(100, 32767)
    if senal == "impulsos":
        golpes = sorteo.entero(1, 50)
        params["golpes"] = golpes
        params["posiciones"] = [sorteo.entero(0, n - 1) for _ in range(golpes)]
        params["signos"] = [sorteo.entero(0, 1) for _ in range(golpes)]
    if senal == "cuadrada":
        params["periodo"] = sorteo.entero(2, 2000)
    if senal == "continua":
        params["valor"] = sorteo.entero(-32768, 32767)


def parametros_cabecera(sorteo, params):
    cab = params["cabecera"]
    if cab == "antes":
        params["largo_antes"] = sorteo.entero(2, 200)
    elif cab == "despues":
        params["largo_despues"] = sorteo.entero(1, 300)
    elif cab == "riff_falso":
        params["riff_tamano"] = 0 if sorteo.entero(0, 1) == 0 else 0xFFFFFFFF
    elif cab == "antes_y_despues":
        params["largo_antes"] = sorteo.entero(2, 200)
        params["largo_despues"] = sorteo.entero(1, 300)


def sortear_caso(semilla, etiqueta, master_n, modo, indice, j=None):
    s = Sorteo(semilla, etiqueta)
    params = {
        "frecuencia_hz": elegir(s, FRECUENCIAS),
        "canales": elegir(s, CANALES),
    }
    hz = params["frecuencia_hz"]
    if modo == "m3":
        params["tramo"] = "0.5s..8s"
        params["tramo_desde"] = hz // 2
        params["tramo_hasta"] = 8 * hz
        params["n_muestras"] = s.entero(params["tramo_desde"], params["tramo_hasta"])
    else:
        tramo = elegir_tramo(s, modo)
        desde, hasta = limites_tramo(tramo, hz)
        params["tramo"] = tramo
        params["tramo_desde"] = desde
        params["tramo_hasta"] = hasta
        params["n_muestras"] = s.entero(desde, hasta)
    params["kbps"] = elegir(s, TASAS)
    params["senal"] = elegir(s, SENALES)
    if modo == "m3":
        params["cabecera"] = "antes_y_despues" if (j % 2 == 0) else "normal"
        params["etiquetas"] = "ascii"
    else:
        params["cabecera"] = elegir(s, CABECERAS)
        params["etiquetas"] = elegir(s, ETIQUETAS)
    parametros_senal(s, params, master_n)
    parametros_cabecera(s, params)
    if modo == "e1":
        params["bits_ficha"] = 1 + (indice % 4)
    else:
        params["bits_ficha"] = 0
    return params


def textos_de(modo, numero):
    if modo == "sin":
        return None
    if modo == "ascii":
        return (f"Caso {numero}", "Banco de pruebas", "Prueba")
    if modo == "acentos":
        return (f"Canción número {numero} — ñandú", "José Pérez", "Música de prueba")
    if modo == "otros":
        return (f"音楽 {numero} Ωmega 🎵", "Ωμέγα", "テスト")
    raise RuntimeError(f"etiquetas desconocidas: {modo}")


def matar_arbol(proc):
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
        )
    else:
        proc.kill()


def correr_orden(cmd, tope):
    """Devuelve código, stdout, stderr, segundos y si se pasó del tope."""
    inicio = time.perf_counter()
    flags = {}
    if os.name == "nt":
        flags["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        **flags,
    )
    try:
        salida, error = proc.communicate(timeout=tope)
        colgado = False
        codigo = proc.returncode
    except subprocess.TimeoutExpired:
        matar_arbol(proc)
        try:
            salida, error = proc.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            salida, error = proc.communicate()
        colgado = True
        codigo = None
    segundos = time.perf_counter() - inicio
    texto_out = (salida or b"").decode("utf-8", errors="replace")
    texto_err = (error or b"").decode("utf-8", errors="replace")
    return codigo, texto_out, texto_err, segundos, colgado


def comando_crear(herramienta, wav, mp3, kbps, bits, etiquetas):
    # sys.executable es «el mismo Python que está corriendo este banco».
    cmd = [
        sys.executable, "-I", "-B", "-X", "utf8", str(herramienta),
        "crear", str(wav), str(mp3),
        "--kbps", str(kbps),
        "--bits-ficha", str(bits),
    ]
    if etiquetas is not None:
        titulo, artista, comentario = etiquetas
        cmd += ["--titulo", titulo, "--artista", artista, "--comentario", comentario]
    return cmd


def comando_extraer(herramienta, mp3, wav, extra=()):
    return [
        sys.executable, "-I", "-B", "-X", "utf8", str(herramienta),
        "extraer", str(mp3), str(wav),
    ] + list(extra)


def detalle_proceso(salida, error):
    if error and error.strip():
        return error.strip()
    if salida and salida.strip():
        return salida.strip()
    return ""


def ultima_linea(texto):
    lineas = [ln.strip() for ln in (texto or "").splitlines() if ln.strip()]
    return lineas[-1] if lineas else ""


def archivos_identicos(a, b):
    if not existe_archivo(a) or not existe_archivo(b):
        return False
    if tamano_archivo(a) != tamano_archivo(b):
        return False
    return sha256_archivo(a) == sha256_archivo(b)


def error_maximo_muestras(wav_a, wav_b):
    a, _hza, _ca = leer_pcm(wav_a)
    b, _hzb, _cb = leer_pcm(wav_b)
    if a.shape != b.shape:
        return None
    return int(np.max(np.abs(a.astype(np.int32) - b.astype(np.int32))))


def asegurar_carpeta(ruta):
    if ruta.exists():
        shutil.rmtree(ruta, ignore_errors=True)
    ruta.mkdir(parents=True, exist_ok=True)


def borrar_carpeta(ruta):
    if not ruta.exists():
        return
    try:
        shutil.rmtree(ruta)
    except OSError as exc:
        aviso(f"Aviso: no pude borrar {ruta}: {exc}")


def guardar_fallo(origen, destino):
    if not origen.exists():
        return
    if destino.exists():
        shutil.rmtree(destino, ignore_errors=True)
    try:
        shutil.copytree(origen, destino)
    except OSError as exc:
        aviso(f"Aviso: no pude guardar el fallo en {destino}: {exc}")


def agregar_jsonl(ruta, obj):
    linea = json.dumps(obj, ensure_ascii=False) + "\n"
    with CANDADO:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with open(ruta, "a", encoding="utf-8", newline="\n") as f:
            f.write(linea)
            f.flush()
            os.fsync(f.fileno())


def leer_jsonl(ruta):
    if not ruta.is_file():
        return []
    filas = []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            try:
                filas.append(json.loads(linea))
            except json.JSONDecodeError:
                aviso(f"Aviso: hay una línea JSON dañada en {ruta}; la salto.")
    return filas


def ida_y_vuelta(herramienta, wav_path, mp3_path, out_path, wav_bytes, kbps, bits, etiquetas, tope,
                 extra_extraer=()):
    escribir_bytes(wav_path, wav_bytes)
    t0 = time.perf_counter()
    cod_c, out_c, err_c, _sc, colg_c = correr_orden(
        comando_crear(herramienta, wav_path, mp3_path, kbps, bits, etiquetas),
        tope,
    )
    texto = detalle_proceso(out_c, err_c)
    cod_e = None
    colg_e = False
    if not colg_c and cod_c == 0 and existe_archivo(mp3_path):
        cod_e, out_e, err_e, _se, colg_e = correr_orden(
            comando_extraer(herramienta, mp3_path, out_path, extra_extraer),
            tope,
        )
        extra = detalle_proceso(out_e, err_e)
        if extra:
            texto = (texto + "\n" + extra).strip() if texto else extra
    segundos = round(time.perf_counter() - t0, 3)
    identico = False
    if cod_c == 0 and cod_e == 0 and not colg_c and not colg_e:
        identico = archivos_identicos(wav_path, out_path)
    if colg_c or colg_e:
        cual = "crear" if colg_c else "extraer"
        texto = (texto + f"\nse pasó del tope de {tope} s en {cual}").strip()
    return {
        "codigo_crear": cod_c,
        "codigo_extraer": cod_e,
        "segundos": segundos,
        "identico": identico,
        "bytes_wav": len(wav_bytes),
        "bytes_mp3": tamano_archivo(mp3_path) if existe_archivo(mp3_path) else 0,
        "sha256_wav": hashlib.sha256(wav_bytes).hexdigest(),
        "detalle": texto[-2000:],
        "colgado": colg_c or colg_e,
        "wav": wav_path,
        "mp3": mp3_path,
        "out": out_path,
    }


def fila_error(i, mensaje):
    return {
        "i": i,
        "parametros": {},
        "sha256_wav": "",
        "bytes_wav": 0,
        "bytes_mp3": 0,
        "codigo_crear": None,
        "codigo_extraer": None,
        "segundos": 0,
        "identico": False,
        "pasa": False,
        "mensaje": mensaje[-300:],
    }


def caso_m1(i, semilla, master, herramienta, salida, tope):
    carpeta = salida / "tmp" / f"m1-{i}"
    etiqueta = f"M1|{i}"
    try:
        asegurar_carpeta(carpeta)
        params = sortear_caso(semilla, etiqueta, master.shape[0], "m1", i)
        wav_bytes = fabricar_wav(master, semilla, etiqueta, params)
        viaje = ida_y_vuelta(
            herramienta,
            carpeta / "entrada.wav",
            carpeta / "salida.mp3",
            carpeta / "extraido.wav",
            wav_bytes,
            params["kbps"],
            params["bits_ficha"],
            textos_de(params["etiquetas"], i),
            tope,
        )
        pasa = bool(viaje["identico"])
        fila = {
            "i": i,
            "parametros": params,
            "sha256_wav": viaje["sha256_wav"],
            "bytes_wav": viaje["bytes_wav"],
            "bytes_mp3": viaje["bytes_mp3"],
            "codigo_crear": viaje["codigo_crear"],
            "codigo_extraer": viaje["codigo_extraer"],
            "segundos": viaje["segundos"],
            "identico": viaje["identico"],
            "pasa": pasa,
        }
        if not pasa:
            fila["mensaje"] = viaje["detalle"][-300:]
            guardar_fallo(carpeta, salida / "fallos" / f"m1-{i}")
        return fila
    except Exception:
        guardar_fallo(carpeta, salida / "fallos" / f"m1-{i}")
        return fila_error(i, traceback.format_exc())
    finally:
        borrar_carpeta(carpeta)


def codigo_salida_casos(filas, esperados, clave_pasa="pasa"):
    if len(filas) < esperados:
        return SALIDA_INCOMPLETO
    if any(not f.get(clave_pasa) for f in filas):
        return SALIDA_FALLO
    return SALIDA_OK


def ultimas_por_i(filas, casos):
    ultimo = {}
    for fila in filas:
        i = fila.get("i")
        if isinstance(i, int) and 0 <= i < casos:
            ultimo[i] = fila
    return ultimo


def cmd_m1(args, master):
    comprobar_escritor_wav()
    salida = Path(args.salida).resolve()
    herramienta = Path(args.herramienta).resolve()
    jsonl = salida / "m1.jsonl"
    hechos = ultimas_por_i(leer_jsonl(jsonl), args.casos)
    pendientes = [i for i in range(args.casos) if i not in hechos]
    trabajos = max(1, args.trabajos)
    aviso(f"m1: {len(pendientes)} casos por hacer, {len(hechos)} ya escritos, {trabajos} a la vez")
    if pendientes:
        # Un hilo es un ayudante que espera a un programa mientras otro caso sigue.
        with ThreadPoolExecutor(max_workers=trabajos) as grupo:
            futuros = [
                grupo.submit(caso_m1, i, args.semilla, master, herramienta, salida, TOPE_IDA)
                for i in pendientes
            ]
            for fut in as_completed(futuros):
                fila = fut.result()
                agregar_jsonl(jsonl, fila)
                aviso(f"m1 {fila['i']}: {'pasa' if fila['pasa'] else 'FALLA'}")
    filas = list(ultimas_por_i(leer_jsonl(jsonl), args.casos).values())
    pasaron = sum(1 for f in filas if f.get("pasa"))
    print(f"M1 {args.semilla}: {pasaron}/{args.casos} pasaron ({len(filas)} escritos)", flush=True)
    return codigo_salida_casos(filas, args.casos)


def leer_mapa(datos):
    """Lee el marco PRIV sin importar hzmaster2. Devuelve regiones por posición en el archivo."""
    if len(datos) < 10 or datos[:3] != b"ID3" or datos[3] != 3:
        raise ValueError("el MP3 no empieza con ID3v2.3")
    if datos[5] != 0:
        raise ValueError("el MP3 trae banderas ID3 que este lector no usa")
    tam = decodificar_synchsafe(datos[6:10])
    fin_etiqueta = 10 + tam
    if fin_etiqueta > len(datos):
        raise ValueError("la etiqueta ID3 está truncada")
    pos = 10
    textos = []
    cuerpo_priv = None
    marco_priv = None
    while pos + 10 <= fin_etiqueta:
        fid = datos[pos:pos + 4]
        if fid == b"\x00\x00\x00\x00":
            break
        ftam = struct.unpack_from(">I", datos, pos + 4)[0]
        ini_cuerpo = pos + 10
        fin_marco = ini_cuerpo + ftam
        if fin_marco > fin_etiqueta:
            raise ValueError(f"marco {fid!r} truncado")
        if fid in (b"TIT2", b"TPE1", b"COMM"):
            textos.append((pos, fin_marco))
        if fid == b"PRIV":
            cuerpo = datos[ini_cuerpo:fin_marco]
            sep = cuerpo.find(b"\x00")
            if sep != -1 and cuerpo[:sep] == DUENO_PRIV:
                cuerpo_priv = cuerpo[sep + 1:]
                marco_priv = ini_cuerpo + sep + 1
        pos = fin_marco
    if cuerpo_priv is None:
        raise ValueError("no está el marco PRIV de la ficha")
    if len(cuerpo_priv) < 16 or cuerpo_priv[:8] != MAGIA:
        raise ValueError("la magia de la ficha no es HZMST02")
    meta_len = struct.unpack_from(">I", cuerpo_priv, 8)[0]
    json_ini = marco_priv + 12
    json_fin = json_ini + meta_len
    if json_fin + 4 > marco_priv + len(cuerpo_priv):
        raise ValueError("el JSON de la ficha no cabe")
    pos_f = 12 + meta_len
    ficha_len = struct.unpack_from(">I", cuerpo_priv, pos_f)[0]
    ficha_ini = marco_priv + pos_f + 4
    ficha_fin = ficha_ini + ficha_len
    pos_p = pos_f + 4 + ficha_len
    if marco_priv + pos_p + 4 > marco_priv + len(cuerpo_priv):
        raise ValueError("falta el largo del prefijo WAV")
    pref_len = struct.unpack_from(">I", cuerpo_priv, pos_p)[0]
    pref_ini = marco_priv + pos_p + 4
    pref_fin = pref_ini + pref_len
    pos_s = pos_p + 4 + pref_len
    if marco_priv + pos_s + 4 > marco_priv + len(cuerpo_priv):
        raise ValueError("falta el largo del sufijo WAV")
    suf_len = struct.unpack_from(">I", cuerpo_priv, pos_s)[0]
    suf_ini = marco_priv + pos_s + 4
    suf_fin = suf_ini + suf_len
    if suf_fin != marco_priv + len(cuerpo_priv):
        raise ValueError("el marco PRIV no termina donde dice el sufijo")
    return {
        "offset_audio": fin_etiqueta,
        "textos": textos,
        "json": (json_ini, json_fin),
        "ficha": (ficha_ini, ficha_fin),
        "prefijo": (pref_ini, pref_fin),
        "sufijo": (suf_ini, suf_fin),
    }


def voltear_bit(datos, sorteo, ini, fin):
    if fin <= ini:
        raise ValueError("la región del daño está vacía")
    pos = ini + sorteo.entero(0, fin - ini - 1)
    bit = sorteo.entero(0, 7)
    nuevo = bytearray(datos)
    nuevo[pos] ^= 1 << bit
    return bytes(nuevo), pos


def texto_json(datos, mapa):
    ini, fin = mapa["json"]
    return datos[ini:fin].decode("utf-8"), ini


def escribir_json(datos, mapa, texto):
    ini, fin = mapa["json"]
    nuevo = texto.encode("utf-8")
    if len(nuevo) != fin - ini:
        raise ValueError("el cambio del JSON no conserva el largo")
    salida = bytearray(datos)
    salida[ini:fin] = nuevo
    return bytes(salida)


def cambiar_ultimo_digito(texto, campo):
    marca = f'"{campo}":'
    i = texto.index(marca) + len(marca)
    if i >= len(texto) or not texto[i].isdigit():
        raise ValueError(f"no hay un número en {campo}")
    k = i
    while k < len(texto) and texto[k].isdigit():
        k += 1
    digito = texto[k - 1]
    nuevo = str((int(digito) + 1) % 10)
    return texto[:k - 1] + nuevo + texto[k:], k - 1


def aplicar_dano(datos, k, sorteo, mapa, semilla, j):
    if k == 1:
        return voltear_bit(datos, sorteo, 0, 10)
    if k == 2:
        planos = []
        for ini, fin in mapa["textos"]:
            planos.extend(range(ini, fin))
        if not planos:
            raise ValueError("no hay marcos de texto")
        pos = planos[sorteo.entero(0, len(planos) - 1)]
        bit = sorteo.entero(0, 7)
        nuevo = bytearray(datos)
        nuevo[pos] ^= 1 << bit
        return bytes(nuevo), pos
    if k == 3:
        ini, fin = mapa["json"]
        return voltear_bit(datos, sorteo, ini, fin)
    if k == 4:
        ini, fin = mapa["ficha"]
        return voltear_bit(datos, sorteo, ini, fin)
    if k == 5:
        pref = mapa["prefijo"]
        suf = mapa["sufijo"]
        regiones = []
        if pref[1] > pref[0]:
            regiones.append(pref)
        if suf[1] > suf[0]:
            regiones.append(suf)
        if not regiones:
            raise ValueError("no hay cabecera ni cola WAV guardadas")
        elegida = regiones[0] if len(regiones) == 1 else regiones[sorteo.entero(0, 1)]
        return voltear_bit(datos, sorteo, elegida[0], elegida[1])
    if k == 6:
        return voltear_bit(datos, sorteo, mapa["offset_audio"], len(datos))
    if k == 7:
        ini = mapa["offset_audio"]
        if len(datos) - ini < 2:
            raise ValueError("el audio es demasiado corto para cortarlo")
        pos = sorteo.entero(ini + 1, len(datos) - 1)
        return datos[:pos], pos
    if k == 8:
        if mapa["offset_audio"] < 2:
            raise ValueError("la etiqueta es demasiado corta para cortarla")
        pos = sorteo.entero(1, mapa["offset_audio"] - 1)
        return datos[:pos], pos
    if k == 9:
        pos = sorteo.entero(0, len(datos) - 1)
        return datos[:pos] + datos[pos + 1:], pos
    if k == 10:
        pos = sorteo.entero(0, len(datos))
        valor = sorteo.entero(0, 255)
        return datos[:pos] + bytes((valor,)) + datos[pos:], pos
    if k == 11:
        if len(datos) < 512:
            raise ValueError("el archivo mide menos de 512 bytes")
        pos = sorteo.entero(0, len(datos) - 512)
        bloque = bytes(b ^ 0xFF for b in datos[pos:pos + 512])
        return datos[:pos] + bloque + datos[pos + 512:], pos
    if k == 12:
        cola = b"TAG" + flujo(semilla, f"M3|{j}|{k}|cola", 125)
        return datos + cola, len(datos)
    texto, json_ini = texto_json(datos, mapa)
    if k in (13, 14, 15):
        valor = {13: 1, 14: 2, 15: 4}[k]
        viejo = '"bits_ficha":0'
        if viejo not in texto:
            raise ValueError("el JSON no tiene bits_ficha 0")
        pos_texto = texto.index(viejo) + len(viejo) - 1
        texto2 = texto.replace(viejo, f'"bits_ficha":{valor}', 1)
        return escribir_json(datos, mapa, texto2), json_ini + pos_texto
    if k == 16:
        texto2, pos_texto = cambiar_ultimo_digito(texto, "n_muestras")
        return escribir_json(datos, mapa, texto2), json_ini + pos_texto
    if k == 17:
        texto2, pos_texto = cambiar_ultimo_digito(texto, "desfase_muestras")
        return escribir_json(datos, mapa, texto2), json_ini + pos_texto
    if k == 18:
        texto2, pos_texto = cambiar_ultimo_digito(texto, "ganancia_num")
        return escribir_json(datos, mapa, texto2), json_ini + pos_texto
    if k == 19:
        if '"canales":1' in texto:
            texto2 = texto.replace('"canales":1', '"canales":2', 1)
        elif '"canales":2' in texto:
            texto2 = texto.replace('"canales":2', '"canales":1', 1)
        else:
            raise ValueError("el JSON no tiene canales 1 o 2")
        pos_texto = texto.index('"canales":') + len('"canales":')
        return escribir_json(datos, mapa, texto2), json_ini + pos_texto
    if k == 20:
        marca = '"sha256_master_wav":"'
        i = texto.index(marca) + len(marca)
        letra = texto[i]
        nueva = ALFABETO_SHA[(ALFABETO_SHA.index(letra) + 1) % 16]
        texto2 = texto[:i] + nueva + texto[i + 1:]
        return escribir_json(datos, mapa, texto2), json_ini + i
    raise RuntimeError(f"daño desconocido: {k}")


def clasificar(codigo, dejo_archivo, identico, traza, colgado):
    if colgado:
        return CLASE_COLGADO
    if codigo == 0 and identico:
        return CLASE_INOFENSIVO
    if codigo == 0 and not identico:
        return CLASE_DISTINTO
    if codigo != 0 and dejo_archivo:
        return CLASE_MEDIAS
    if traza:
        return CLASE_TROPIEZO
    return CLASE_LIMPIO


def clasificar_extraccion(codigo, ruta_salida, ruta_original, texto, colgado):
    dejo = existe_archivo(ruta_salida)
    identico = archivos_identicos(ruta_salida, ruta_original) if dejo else False
    traza = "Traceback (most recent call last)" in (texto or "")
    clase = clasificar(codigo, dejo, identico, traza, colgado)
    return clase, dejo, identico, traza


def comprobar_danos_rapido(mp3, semilla):
    """Toca tres daños en memoria para ver que el lector apunta al sitio correcto."""
    mapa = leer_mapa(mp3)
    texto, _ini = texto_json(mp3, mapa)
    if '"bits_ficha":0' not in texto or '"n_muestras":' not in texto:
        raise RuntimeError("el JSON del MP3 bueno no trae los campos de la ficha")
    nuevo, pos = aplicar_dano(mp3, 1, Sorteo(semilla, "M3|0|1"), mapa, semilla, 0)
    if len(nuevo) != len(mp3) or not (0 <= pos < 10):
        raise RuntimeError("el daño de la cabecera ID3 no cayó en los 10 primeros bytes")
    if bin(mp3[pos] ^ nuevo[pos]).count("1") != 1:
        raise RuntimeError("el daño de un bit cambió más de un bit")
    nuevo, _pos = aplicar_dano(mp3, 13, Sorteo(semilla, "M3|0|13"), mapa, semilla, 0)
    if len(nuevo) != len(mp3) or b'"bits_ficha":1' not in nuevo or b'"bits_ficha":0' in nuevo:
        raise RuntimeError("bits_ficha no pasó de 0 a 1 conservando el largo")
    nuevo, _pos = aplicar_dano(mp3, 20, Sorteo(semilla, "M3|0|20"), mapa, semilla, 0)
    if len(nuevo) != len(mp3):
        raise RuntimeError("la letra del sha256 cambió el largo del archivo")


def hechos_m3(filas):
    pares = set()
    for fila in filas:
        if "j" in fila and "k" in fila:
            pares.add((fila["j"], fila["k"]))
    return pares


def cmd_m3(args, master):
    comprobar_escritor_wav()
    salida = Path(args.salida).resolve()
    herramienta = Path(args.herramienta).resolve()
    jsonl = salida / "m3.jsonl"
    hechos = hechos_m3(leer_jsonl(jsonl))
    for j in range(10):
        pendientes = [k for k in range(1, 21) if (j, k) not in hechos]
        if not pendientes:
            aviso(f"m3 base {j}: ya estaba escrita")
            continue
        carpeta = salida / "tmp" / f"m3-base-{j}"
        try:
            asegurar_carpeta(carpeta)
            etiqueta = f"M3|base|{j}"
            params = sortear_caso(args.semilla, etiqueta, master.shape[0], "m3", j, j=j)
            wav_bytes = fabricar_wav(master, args.semilla, etiqueta, params)
            viaje = ida_y_vuelta(
                herramienta,
                carpeta / "base.wav",
                carpeta / "base.mp3",
                carpeta / "base.extraido.wav",
                wav_bytes,
                params["kbps"],
                0,
                textos_de("ascii", j),
                TOPE_IDA,
            )
            if not viaje["identico"]:
                guardar_fallo(carpeta, salida / "fallos" / f"m3-base-{j}")
                mensaje = viaje["detalle"][-300:] or "la base no regresó idéntica"
                aviso(f"FALLO DE BASE M3 j={j}: no se pudo crear o no regresó idéntica. {mensaje}")
                aviso("Me detengo: esto no es un daño, es un fallo de otro tipo.")
                agregar_jsonl(jsonl, {
                    "tipo": "base", "j": j, "pasa": False, "mensaje": mensaje,
                })
                return SALIDA_INCOMPLETO
            mp3 = leer_bytes(carpeta / "base.mp3")
            try:
                mapa = leer_mapa(mp3)
            except ValueError as exc:
                guardar_fallo(carpeta, salida / "fallos" / f"m3-base-{j}")
                aviso(f"FALLO DE BASE M3 j={j}: no pude leer el marco PRIV. {exc}")
                aviso("Me detengo: esto no es un daño, es un fallo de otro tipo.")
                agregar_jsonl(jsonl, {
                    "tipo": "base", "j": j, "pasa": False, "mensaje": str(exc),
                })
                return SALIDA_INCOMPLETO
            aviso(f"m3 base {j}: lista, {len(pendientes)} daños")
            original = carpeta / "base.wav"
            for k in pendientes:
                carpeta_k = salida / "tmp" / f"m3-{j}-{k}"
                try:
                    asegurar_carpeta(carpeta_k)
                    sorteo = Sorteo(args.semilla, f"M3|{j}|{k}")
                    danado, posicion = aplicar_dano(mp3, k, sorteo, mapa, args.semilla, j)
                    ruta_mp3 = carpeta_k / "danado.mp3"
                    ruta_out = carpeta_k / "extraido.wav"
                    escribir_bytes(ruta_mp3, danado)
                    t0 = time.perf_counter()
                    codigo, salida_txt, error_txt, _seg, colgado = correr_orden(
                        comando_extraer(herramienta, ruta_mp3, ruta_out),
                        TOPE_DANO,
                    )
                    segundos = round(time.perf_counter() - t0, 3)
                    texto = detalle_proceso(salida_txt, error_txt)
                    if colgado:
                        texto = (texto + "\nse pasó del tope de 120 s").strip()
                    clase, dejo, _ident, traza = clasificar_extraccion(
                        codigo, ruta_out, original, (salida_txt or "") + (error_txt or ""), colgado,
                    )
                    fila = {
                        "j": j,
                        "k": k,
                        "dano": NOMBRES_DANO[k],
                        "posicion": posicion,
                        "clase": clase,
                        "codigo": codigo,
                        "traza": traza,
                        "dejo_archivo": dejo,
                        "segundos": segundos,
                        "mensaje": ultima_linea(texto),
                    }
                    agregar_jsonl(jsonl, fila)
                    if clase.startswith("FALLO"):
                        guardar_fallo(carpeta_k, salida / "fallos" / f"m3-{j}-{k}")
                    aviso(f"m3 {j}.{k} {NOMBRES_DANO[k]}: {clase}")
                except Exception:
                    aviso(f"FALLO DE BANCO m3 {j}.{k}: no pude aplicar o clasificar el daño.")
                    aviso(traceback.format_exc()[-500:])
                    return SALIDA_INCOMPLETO
                finally:
                    borrar_carpeta(carpeta_k)
        finally:
            borrar_carpeta(carpeta)
    filas = [f for f in leer_jsonl(jsonl) if "k" in f]
    # Si se reanudó, puede haber repetidos: me quedo con la última línea de cada par.
    ultima = {}
    for fila in filas:
        ultima[(fila["j"], fila["k"])] = fila
    filas = list(ultima.values())
    fallos = sum(1 for f in filas if str(f.get("clase", "")).startswith("FALLO"))
    print(f"M3 {args.semilla}: {len(filas)}/200 daños, {fallos} con FALLO", flush=True)
    if len(filas) < 200:
        return SALIDA_INCOMPLETO
    if fallos:
        return SALIDA_FALLO
    return SALIDA_OK


def caso_e1(i, semilla, master, herramienta, salida, extra_extraer=()):
    carpeta = salida / "tmp" / f"e1-{i}"
    etiqueta = f"E1|{i}"
    try:
        asegurar_carpeta(carpeta)
        params = sortear_caso(semilla, etiqueta, master.shape[0], "e1", i)
        wav_bytes = fabricar_wav(master, semilla, etiqueta, params)
        viaje = ida_y_vuelta(
            herramienta,
            carpeta / "entrada.wav",
            carpeta / "salida.mp3",
            carpeta / "extraido.wav",
            wav_bytes,
            params["kbps"],
            params["bits_ficha"],
            textos_de(params["etiquetas"], i),
            TOPE_IDA,
            extra_extraer,
        )
        cota = (1 << params["bits_ficha"]) // 2
        err = None
        if viaje["codigo_crear"] == 0 and viaje["codigo_extraer"] == 0 and existe_archivo(viaje["out"]):
            try:
                err = error_maximo_muestras(viaje["wav"], viaje["out"])
            except ValueError as exc:
                viaje["detalle"] = (viaje["detalle"] + f"\n{exc}").strip()
        pasa = (
            viaje["codigo_crear"] == 0
            and viaje["codigo_extraer"] == 0
            and err is not None
            and err <= cota
        )
        fila = {
            "i": i,
            "parametros": params,
            "bits_ficha": params["bits_ficha"],
            "cota": cota,
            "err_max": err,
            "codigo_crear": viaje["codigo_crear"],
            "codigo_extraer": viaje["codigo_extraer"],
            "segundos": viaje["segundos"],
            "pasa": pasa,
        }
        if not pasa:
            fila["mensaje"] = (viaje["detalle"] or f"err_max={err} cota={cota}")[-300:]
            guardar_fallo(carpeta, salida / "fallos" / f"e1-{i}")
        return fila
    except Exception:
        guardar_fallo(carpeta, salida / "fallos" / f"e1-{i}")
        return {
            "i": i, "pasa": False, "mensaje": traceback.format_exc()[-300:],
            "codigo_crear": None, "codigo_extraer": None, "err_max": None,
        }
    finally:
        borrar_carpeta(carpeta)


def cmd_e1(args, master):
    comprobar_escritor_wav()
    salida = Path(args.salida).resolve()
    herramienta = Path(args.herramienta).resolve()
    jsonl = salida / "e1.jsonl"
    hechos = ultimas_por_i(leer_jsonl(jsonl), 40)
    pendientes = [i for i in range(40) if i not in hechos]
    aviso(f"e1: {len(pendientes)} casos por hacer")
    if pendientes:
        with ThreadPoolExecutor(max_workers=2) as grupo:
            futuros = [
                grupo.submit(caso_e1, i, args.semilla, master, herramienta, salida, args.opcion_extraer)
                for i in pendientes
            ]
            for fut in as_completed(futuros):
                fila = fut.result()
                agregar_jsonl(jsonl, fila)
                aviso(f"e1 {fila['i']}: {'pasa' if fila.get('pasa') else 'FALLA'}")
    filas = list(ultimas_por_i(leer_jsonl(jsonl), 40).values())
    pasaron = sum(1 for f in filas if f.get("pasa"))
    print(f"E1 {args.semilla}: {pasaron}/40 pasaron", flush=True)
    return codigo_salida_casos(filas, 40)


def wav_musica_2s(master):
    n = min(2 * 48000, master.shape[0])
    if n < 1:
        raise RuntimeError("la música no alcanza para 2 segundos")
    muestras = recortar_musica(master, 0, n, 2 if master.shape[1] >= 2 else 1)
    # Aunque el recorte sea más corto, la cabecera dice 48 kHz estéreo.
    if muestras.shape[1] == 1:
        muestras = np.repeat(muestras, 2, axis=1)
    return construir_wav(muestras, 48000, "normal")


def correr_e2_uno(nombre, wav_path, herramienta, wav_bytes, salida, carpeta):
    mp3_path = wav_path.with_suffix(".mp3")
    out_path = wav_path.with_name(wav_path.stem + ".salida.wav")
    try:
        viaje = ida_y_vuelta(
            herramienta, wav_path, mp3_path, out_path,
            wav_bytes, 320, 0, None, TOPE_IDA,
        )
        fila = {
            "nombre": nombre,
            "codigo_crear": viaje["codigo_crear"],
            "codigo_extraer": viaje["codigo_extraer"],
            "identico": viaje["identico"],
            "pasa": bool(viaje["identico"]),
            "segundos": viaje["segundos"],
            "mensaje": "" if viaje["identico"] else viaje["detalle"][-300:],
        }
    except OSError as exc:
        fila = {
            "nombre": nombre,
            "codigo_crear": None,
            "codigo_extraer": None,
            "identico": False,
            "pasa": False,
            "segundos": 0,
            "mensaje": str(exc)[-300:],
        }
    if not fila["pasa"]:
        guardar_fallo(carpeta, salida / "fallos" / f"e2-{nombre[:20]}")
    return fila


def cmd_e2(args, master):
    comprobar_escritor_wav()
    salida = Path(args.salida).resolve()
    herramienta = Path(args.herramienta).resolve()
    jsonl = salida / "e2.jsonl"
    ya = {f.get("nombre") for f in leer_jsonl(jsonl)}
    wav_bytes = wav_musica_2s(master)
    nombres = ["con espacios", "canción ñandú", "音楽", "Ωmega", "🎵 emoji"]
    for indice, nombre in enumerate(nombres):
        if nombre in ya:
            aviso(f"e2 {nombre}: ya estaba escrito")
            continue
        carpeta = salida / "tmp" / f"e2-{indice}"
        try:
            asegurar_carpeta(carpeta)
            fila = correr_e2_uno(
                nombre, carpeta / f"{nombre}.wav", herramienta, wav_bytes, salida, carpeta,
            )
        except Exception:
            fila = {
                "nombre": nombre, "pasa": False, "identico": False,
                "codigo_crear": None, "codigo_extraer": None, "segundos": 0,
                "mensaje": traceback.format_exc()[-300:],
            }
        finally:
            borrar_carpeta(carpeta)
        agregar_jsonl(jsonl, fila)
        aviso(f"e2 {nombre}: {'pasa' if fila['pasa'] else 'FALLA'}")
    if "ruta larga" not in ya:
        base = (salida / "tmp" / "e2-ruta-larga").resolve()
        carpeta = base
        while len(str(carpeta / "largo.wav")) <= 300:
            carpeta = carpeta / "n"
        try:
            fila = correr_e2_uno(
                "ruta larga", carpeta / "largo.wav", herramienta, wav_bytes, salida, base,
            )
            fila["letras_ruta"] = len(str(carpeta / "largo.wav"))
        except Exception:
            fila = {
                "nombre": "ruta larga", "pasa": False, "identico": False,
                "codigo_crear": None, "codigo_extraer": None,
                "mensaje": traceback.format_exc()[-300:], "segundos": 0,
            }
        finally:
            borrar_carpeta(base)
        agregar_jsonl(jsonl, fila)
        aviso(f"e2 ruta larga: {'pasa' if fila.get('pasa') else 'FALLA'}")
    filas = leer_jsonl(jsonl)
    pasaron = sum(1 for f in filas if f.get("pasa"))
    print(f"E2: {pasaron}/{len(filas)} pasaron", flush=True)
    return SALIDA_OK


def cmd_autoprueba(args, master):
    comprobar_escritor_wav()
    salida = Path(args.salida).resolve()
    herramienta = Path(args.herramienta).resolve()
    carpeta = salida / "tmp" / "autoprueba"
    controles = []
    try:
        asegurar_carpeta(carpeta)
        n = min(2 * 48000, master.shape[0])
        canales = 2 if master.shape[1] >= 2 else 1
        inicio = Sorteo("autoprueba", "bueno").entero(0, master.shape[0] - n)
        params = {
            "frecuencia_hz": 48000,
            "canales": canales,
            "n_muestras": n,
            "kbps": 320,
            "senal": "musica",
            "cabecera": "normal",
            "etiquetas": "sin",
            "inicio": inicio,
            "bits_ficha": 0,
        }
        wav_bytes = fabricar_wav(master, "autoprueba", "bueno", params)
        viaje = ida_y_vuelta(
            herramienta,
            carpeta / "entrada.wav",
            carpeta / "salida.mp3",
            carpeta / "extraido.wav",
            wav_bytes,
            320,
            0,
            None,
            TOPE_IDA,
        )
        c1 = bool(viaje["identico"])
        controles.append(("caso bueno", c1, "" if c1 else viaje["detalle"][-300:]))
        extraido = viaje["out"]
        c2 = False
        detalle2 = "no hubo WAV extraído para cambiarle un byte"
        if existe_archivo(extraido) and tamano_archivo(extraido) > 0:
            cambiado = bytearray(leer_bytes(extraido))
            cambiado[-1] ^= 0x01
            copia = carpeta / "extraido-cambiado.wav"
            escribir_bytes(copia, bytes(cambiado))
            c2 = (not archivos_identicos(copia, extraido)) and archivos_identicos(extraido, extraido)
            detalle2 = "" if c2 else "la comparación no notó el byte cambiado"
        controles.append(("byte cambiado", c2, detalle2))
        c3 = False
        detalle3 = "no hubo viaje bueno para clasificar"
        if c1:
            clase_ok, _d, _i, _t = clasificar_extraccion(
                0, extraido, viaje["wav"], "", False,
            )
            clase_mal, _d, _i, _t = clasificar_extraccion(
                0, copia, viaje["wav"], "", False,
            )
            c3 = clase_ok == CLASE_INOFENSIVO and CLASE_DISTINTO.endswith("WAV distinto sin avisar") and (
                clase_mal == CLASE_DISTINTO
            )
            detalle3 = "" if c3 else f"{clase_ok} / {clase_mal}"
            try:
                comprobar_danos_rapido(leer_bytes(carpeta / "salida.mp3"), "autoprueba")
            except Exception as exc:
                c3 = False
                detalle3 = f"el lector de daños falló: {exc}"
        controles.append(("clasificador", c3, detalle3))
    except Exception:
        controles.append(("excepcion", False, traceback.format_exc()[-300:]))
    finally:
        if not all(ok for _n, ok, _d in controles):
            guardar_fallo(carpeta, salida / "fallos" / "autoprueba")
        borrar_carpeta(carpeta)
    for nombre, ok, detalle in controles:
        print(f"control {nombre}: {'OK' if ok else 'FALLO'}" + (f" ({detalle})" if detalle else ""), flush=True)
    if len(controles) == 3 and all(ok for _n, ok, _d in controles):
        print("AUTOPRUEBA: OK", flush=True)
        return SALIDA_OK
    print("AUTOPRUEBA: FALLO", flush=True)
    return 1


def tabla_m3(filas):
    por_clase = {}
    por_dano = {}
    fallos = []
    for fila in filas:
        clase = fila.get("clase", "?")
        dano = fila.get("dano", "?")
        por_clase[clase] = por_clase.get(clase, 0) + 1
        por_dano.setdefault(dano, {})
        por_dano[dano][clase] = por_dano[dano].get(clase, 0) + 1
        if str(clase).startswith("FALLO"):
            fallos.append({"j": fila.get("j"), "k": fila.get("k"), "dano": dano, "clase": clase})
    return por_clase, por_dano, fallos


def cmd_resumen(directorio):
    salida = Path(directorio).resolve()
    if not salida.is_dir():
        aviso(f"No existe la carpeta {salida}")
        return 1
    resumen = {}
    m1 = list(ultimas_por_i(leer_jsonl(salida / "m1.jsonl"), 10**9).values())
    if m1:
        fallos = [f.get("i") for f in m1 if not f.get("pasa")]
        pasaron = sum(1 for f in m1 if f.get("pasa"))
        resumen["m1"] = {"pasaron": pasaron, "total": len(m1), "fallos": fallos}
        print(f"M1  {pasaron}/{len(m1)} pasaron", flush=True)
        print(f"    fallos: {fallos if fallos else '(ninguno)'}", flush=True)
    else:
        resumen["m1"] = None
        print("M1  no corrido", flush=True)
    m3_filas = []
    ultima = {}
    for fila in leer_jsonl(salida / "m3.jsonl"):
        if "k" in fila:
            ultima[(fila.get("j"), fila.get("k"))] = fila
    m3_filas = list(ultima.values())
    if m3_filas:
        por_clase, por_dano, fallos = tabla_m3(m3_filas)
        resumen["m3"] = {
            "total": len(m3_filas),
            "por_clase": por_clase,
            "por_dano": por_dano,
            "fallos": fallos,
        }
        print(f"M3  {len(m3_filas)} daños", flush=True)
        for clase, n in sorted(por_clase.items()):
            print(f"    {clase}: {n}", flush=True)
    else:
        resumen["m3"] = None
        print("M3  no corrido", flush=True)
    e1 = list(ultimas_por_i(leer_jsonl(salida / "e1.jsonl"), 40).values())
    if e1:
        fallos = [f.get("i") for f in e1 if not f.get("pasa")]
        pasaron = sum(1 for f in e1 if f.get("pasa"))
        resumen["e1"] = {"pasaron": pasaron, "total": len(e1), "fallos": fallos}
        print(f"E1  {pasaron}/{len(e1)} pasaron", flush=True)
        print(f"    fallos: {fallos if fallos else '(ninguno)'}", flush=True)
    else:
        resumen["e1"] = None
        print("E1  no corrido", flush=True)
    e2 = leer_jsonl(salida / "e2.jsonl")
    if e2:
        vistos = {}
        for fila in e2:
            vistos[fila.get("nombre")] = fila
        filas = list(vistos.values())
        fallos = [f.get("nombre") for f in filas if not f.get("pasa")]
        pasaron = sum(1 for f in filas if f.get("pasa"))
        resumen["e2"] = {"pasaron": pasaron, "total": len(filas), "fallos": fallos}
        print(f"E2  {pasaron}/{len(filas)} pasaron", flush=True)
        print(f"    fallos: {fallos if fallos else '(ninguno)'}", flush=True)
    else:
        resumen["e2"] = None
        print("E2  no corrido", flush=True)
    destino = salida / "resumen.json"
    destino.write_text(json.dumps(resumen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Escrito {destino}", flush=True)
    return SALIDA_OK


def preparar(args):
    musica = Path(args.musica).resolve()
    herramienta = Path(args.herramienta).resolve()
    if not musica.is_file():
        aviso(f"No existe la música: {musica}")
        return None
    if not herramienta.is_file():
        aviso(f"No existe la herramienta: {herramienta}")
        return None
    master = cargar_musica(musica)
    Path(args.salida).mkdir(parents=True, exist_ok=True)
    return master


def main(argv=None):
    parser = argparse.ArgumentParser(description="Banco de pruebas de hzmaster2.")
    sub = parser.add_subparsers(dest="orden", required=True)

    def comunes(p, semilla=False):
        if semilla:
            p.add_argument("--semilla", required=True)
        p.add_argument("--musica", required=True)
        p.add_argument("--salida", required=True)
        p.add_argument("--herramienta", default=str(HERRAMIENTA_DEFECTO))

    p_auto = sub.add_parser("autoprueba")
    comunes(p_auto)
    p_m1 = sub.add_parser("m1")
    comunes(p_m1, semilla=True)
    p_m1.add_argument("--casos", type=int, default=500)
    p_m1.add_argument("--trabajos", type=int, default=1)
    p_m3 = sub.add_parser("m3")
    comunes(p_m3, semilla=True)
    p_e1 = sub.add_parser("e1")
    comunes(p_e1, semilla=True)
    # Por si la herramienta pide un permiso extra para extraer una ficha ligera.
    # Se escribe con signo igual: --opcion-extraer=--aceptar-ficha-ligera
    p_e1.add_argument("--opcion-extraer", action="append", default=[])
    p_e2 = sub.add_parser("e2")
    comunes(p_e2)
    p_res = sub.add_parser("resumen")
    p_res.add_argument("directorio")

    args = parser.parse_args(argv)
    if args.orden == "resumen":
        return cmd_resumen(args.directorio)
    master = preparar(args)
    if master is None:
        return 1
    if args.orden == "autoprueba":
        return cmd_autoprueba(args, master)
    if args.orden == "m1":
        if args.casos < 1:
            aviso("--casos debe ser al menos 1")
            return 1
        return cmd_m1(args, master)
    if args.orden == "m3":
        return cmd_m3(args, master)
    if args.orden == "e1":
        return cmd_e1(args, master)
    if args.orden == "e2":
        return cmd_e2(args, master)
    aviso(f"Orden desconocida: {args.orden}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
