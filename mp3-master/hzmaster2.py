# hzmaster2.py — Empaqueta un máster WAV (16 bits) dentro de un MP3 estándar mediante una «ficha de corrección»
# comprimida con hechizo.exe y guardada en un marco PRIV (hz-adaptive-audio.ficha.v2) de una única etiqueta ID3v2.3.
# Diferencia clave respecto a hzmaster.py: `crear` usa ffmpeg/libmp3lame SOLO para codificar el MP3 y decodifica
# con el decodificador propio entero `hzdec.exe`; `extraer` NO usa ffmpeg en absoluto (solo Python + hzdec.exe + hechizo.exe).
#
# Órdenes:
#   crear   master.wav salida.mp3 [--kbps 320] [--bits-ficha b] [--ganancia-num N --ganancia-den D]
#                                 [--titulo T] [--artista A] [--comentario C]
#   extraer entrada.mp3 salida.wav [--aceptar-ficha-ligera]
#
# Dueño: Miguel Elias. Comentarios en español.

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

CARPETA_LOCAL = Path(__file__).resolve().parent
HECHIZO_POR_DEFECTO = CARPETA_LOCAL.parent / "c" / "hechizo.exe"
HZDEC_POR_DEFECTO = CARPETA_LOCAL / "hzdec.exe"
HZDEC_C_POR_DEFECTO = CARPETA_LOCAL / "hzdec.c"

# Ganancia segura medida en la Parte 1 (-1,0 dB -> 8912/10000 = -1,0005 dB).
GANANCIA_NUM_POR_DEFECTO = 8912
GANANCIA_DEN_POR_DEFECTO = 10000

# Retardo intrínseco del banco IMDCT + polifásico de hzdec (MPEG-1 Capa III estándar).
RETARDO_DECODIFICADOR_HZDEC = 529

# Frecuencias admitidas por MPEG-1 Capa III y hzdec.exe.
FRECUENCIAS_ADMITIDAS = (32000, 44100, 48000)

# Tope razonable para el prefijo (antes de muestras 'data') y sufijo (después) del WAV original.
MAX_ENVOLTORIO_BYTES = 1024 * 1024  # 1 MiB cada uno

# GUID KSDATAFORMAT_SUBTYPE_PCM para validar WAVE_FORMAT_EXTENSIBLE (0xFFFE).
SUBFORMATO_PCM_GUID = b"\x01\x00\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"

# Formato de la carga del marco PRIV (dueño "hz-adaptive-audio.ficha.v2", magia "HZMST02\0"):
#   [8 B magia][4 B meta_len][meta JSON UTF-8][4 B ficha_len][ficha .hz]
# Compatibilidad v2:
#   - Archivos antiguos (sin "envoltura_wav": true en el JSON) terminan tras ficha .hz;
#     al extraer se reconstruye la cabecera WAV simple de 44 bytes (como antes).
#   - Archivos nuevos incluyen "envoltura_wav": true (junto a longitudes y SHA-256 de
#     prefijo y sufijo) y añaden tras ficha .hz:
#     [4 B prefijo_len][prefijo WAV][4 B sufijo_len][sufijo WAV]
#     para devolver el archivo WAV original idéntico byte a byte (incluidos trozos extra).
PRIV_DUENO = b"hz-adaptive-audio.ficha.v2"
MAGIA_CABECERA = b"HZMST02\x00"
NOMBRE_DECODIFICADOR = "hzdec (MPEG-1 Capa III entero propio, sin float/double)"


class ErrorHzMaster(Exception):
    """Error previsible de uso o formato que debe mostrarse en una sola línea sin traza."""

    def __init__(self, mensaje: str, codigo: int = 1):
        super().__init__(mensaje)
        self.codigo = codigo


def sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def correr(cmd: list[str], descripcion: str) -> subprocess.CompletedProcess:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    except FileNotFoundError as exc:
        raise ErrorHzMaster(f"No se pudo ejecutar '{cmd[0]}' en {descripcion}: {exc}") from exc
    if r.returncode != 0:
        detalle = " ".join(r.stderr.strip().splitlines())
        raise ErrorHzMaster(f"Fallo en {descripcion} (código {r.returncode}): {detalle}")
    return r


def leer_wav_s16(ruta: Path) -> tuple[np.ndarray, int, int, str, bytes, bytes]:
    """Lee un WAV RIFF/WAVE recorriendo los trozos a mano (sin módulo wave).
    Admite PCM 16 bits (formato 1) y WAVE_FORMAT_EXTENSIBLE (65534) con subformato PCM 16 bits.
    Devuelve (muestras int16 [N, C], hz, canales, sha256_pcm, prefijo, sufijo)."""
    tam_archivo = ruta.stat().st_size
    if tam_archivo < 12:
        raise ErrorHzMaster(f"El archivo '{ruta.name}' no es un WAV RIFF/WAVE válido.")

    with open(ruta, "rb") as f:
        cab = f.read(12)
        if cab[:4] != b"RIFF" or cab[8:12] != b"WAVE":
            raise ErrorHzMaster(f"El archivo '{ruta.name}' no es un WAV RIFF/WAVE válido.")

        fmt_bytes = None
        data_offset = None
        data_size = None
        pos = 12

        while pos + 8 <= tam_archivo:
            f.seek(pos)
            cab_trozo = f.read(8)
            if len(cab_trozo) < 8:
                break
            cid = cab_trozo[:4]
            csz = struct.unpack("<I", cab_trozo[4:8])[0]
            datos_ini = pos + 8
            datos_fin = datos_ini + csz

            if datos_fin > tam_archivo:
                raise ErrorHzMaster(f"Trozo WAV truncado ({cid!r}) en '{ruta.name}'.")

            if cid == b"fmt " and fmt_bytes is None:
                if csz > MAX_ENVOLTORIO_BYTES:
                    raise ErrorHzMaster(f"El trozo 'fmt ' en '{ruta.name}' supera el límite permitido.")
                fmt_bytes = f.read(csz)
            elif cid == b"data" and data_offset is None:
                data_offset = datos_ini
                data_size = csz

            if fmt_bytes is not None and data_offset is not None:
                break

            # En RIFF los trozos de longitud impar llevan 1 byte de relleno antes del siguiente trozo.
            pos = datos_fin + (csz & 1)

        if fmt_bytes is None or data_offset is None or data_size is None:
            raise ErrorHzMaster(f"El archivo '{ruta.name}' no contiene los trozos obligatorios 'fmt ' y 'data'.")

        if len(fmt_bytes) < 16:
            raise ErrorHzMaster(f"Trozo 'fmt ' incompleto ({len(fmt_bytes)} B) en '{ruta.name}'.")

        audio_fmt, canales, hz, _byte_rate, block_align, bits = struct.unpack("<HHIIHH", fmt_bytes[:16])

        # Validar formato PCM de 16 bits (tag 1 o WAVE_FORMAT_EXTENSIBLE con subformato PCM).
        if audio_fmt == 1:
            if bits != 16:
                raise ErrorHzMaster(
                    f"Solo se admiten WAV PCM de 16 bits ('{ruta.name}' tiene {bits} bits)."
                )
        elif audio_fmt == 65534:
            if len(fmt_bytes) < 40:
                raise ErrorHzMaster(
                    f"Cabecera WAVE_FORMAT_EXTENSIBLE incompleta en '{ruta.name}'."
                )
            cb_size, valid_bits = struct.unpack("<HH", fmt_bytes[16:20])
            subformato = fmt_bytes[24:40]
            if (
                cb_size < 22
                or subformato != SUBFORMATO_PCM_GUID
                or bits != 16
                or valid_bits not in (0, 16)
            ):
                raise ErrorHzMaster(
                    f"Solo se admiten WAV PCM de 16 bits ('{ruta.name}' es EXTENSIBLE no PCM de 16 bits)."
                )
        else:
            raise ErrorHzMaster(
                f"Solo se admiten WAV PCM de 16 bits ('{ruta.name}' tiene formato {audio_fmt}, {bits} bits)."
            )

        if canales < 1 or canales > 2:
            raise ErrorHzMaster(
                f"Solo se admiten 1 o 2 canales; '{ruta.name}' tiene {canales} canales."
            )

        if block_align != canales * 2:
            raise ErrorHzMaster(
                f"Alineación de bloque inválida en '{ruta.name}' (esperada {canales * 2}, recibida {block_align})."
            )

        if hz not in FRECUENCIAS_ADMITIDAS:
            raise ErrorHzMaster(
                f"Frecuencia no admitida ({hz} Hz) en '{ruta.name}': este programa solo admite 32, 44,1 y 48 kHz."
            )

        if data_size == 0:
            raise ErrorHzMaster(f"El archivo WAV '{ruta.name}' está vacío (0 muestras).")

        if data_size % (canales * 2) != 0:
            raise ErrorHzMaster(
                f"El trozo 'data' ({data_size} B) no contiene un número entero de cuadros de 16 bits en '{ruta.name}'."
            )

        prefijo_len = data_offset
        sufijo_len = tam_archivo - (data_offset + data_size)
        if prefijo_len > MAX_ENVOLTORIO_BYTES:
            raise ErrorHzMaster(
                f"El prefijo del WAV ({prefijo_len} B) supera el tope de {MAX_ENVOLTORIO_BYTES} B (1 MiB)."
            )
        if sufijo_len > MAX_ENVOLTORIO_BYTES:
            raise ErrorHzMaster(
                f"El sufijo del WAV ({sufijo_len} B) supera el tope de {MAX_ENVOLTORIO_BYTES} B (1 MiB)."
            )

        f.seek(0)
        prefijo = f.read(prefijo_len)
        crudo = f.read(data_size)
        sufijo = f.read(sufijo_len)

    sha_pcm = sha256_bytes(crudo)
    datos = np.frombuffer(crudo, dtype="<i2").reshape(-1, canales)
    return datos, hz, canales, sha_pcm, prefijo, sufijo


def escribir_wav_s16(ruta: Path, datos_s16: np.ndarray, hz: int) -> None:
    """Escribe un WAV PCM estándar de 16 bits (cabecera RIFF/WAVE simple de 44 bytes)."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    crudo = np.ascontiguousarray(datos_s16, dtype="<i2").tobytes()
    canales = int(datos_s16.shape[1])
    data_size = len(crudo)
    cabecera = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + data_size, b"WAVE",
        b"fmt ", 16, 1, canales, int(hz), int(hz) * canales * 2, canales * 2, 16,
        b"data", data_size,
    )
    with open(ruta, "wb") as f:
        f.write(cabecera)
        f.write(crudo)


def escribir_wav_con_envoltura(ruta: Path, datos_s16: np.ndarray, prefijo: bytes, sufijo: bytes) -> None:
    """Escribe un WAV conservando exactamente el prefijo y el sufijo originales."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    crudo = np.ascontiguousarray(datos_s16, dtype="<i2").tobytes()
    with open(ruta, "wb") as f:
        f.write(prefijo)
        f.write(crudo)
        f.write(sufijo)


def escribir_wav_s24_escalado(ruta: Path, master_s16: np.ndarray, hz: int, num: int, den: int) -> None:
    """Aplica la ganancia num/den al máster y escribe un WAV PCM de 24 bits para alimentar a libmp3lame."""
    x64 = master_s16.astype(np.int64)
    s24 = (2 * x64 * num * 256 + den) // (2 * den)
    enteros = np.clip(s24, -8388608, 8388607).astype("<i4")
    crudo = enteros.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    _, canales = master_s16.shape
    data_size = len(crudo)
    cabecera = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + data_size, b"WAVE",
        b"fmt ", 16, 1, canales, hz, hz * canales * 3, canales * 3, 24,
        b"data", data_size,
    )
    with open(ruta, "wb") as f:
        f.write(cabecera)
        f.write(crudo)


def leer_enc_delay_lame(mp3_bytes: bytes) -> int:
    """Lee el retardo del codificador (enc_delay) del cuadro Xing/Info (etiqueta LAME o Lavc).
    Si no aparece, devuelve el valor estándar de LAME (576)."""
    ventana = mp3_bytes[:2048]
    for marca in (b"LAME", b"Lavc"):
        idx = ventana.find(marca)
        if idx != -1 and idx + 24 <= len(ventana):
            b0, b1 = ventana[idx + 21], ventana[idx + 22]
            enc_delay = (b0 << 4) | (b1 >> 4)
            if 0 < enc_delay < 4096:
                return enc_delay
    return 576


def decodificar_mp3_hzdec(ruta_mp3: Path, canales: int, ruta_hzdec: Path, dir_tmp: Path) -> np.ndarray:
    """Decodifica el MP3 usando exclusivamente nuestro decodificador entero propio hzdec.exe (sin ffmpeg)."""
    ruta_pcm = dir_tmp / "dec_hzdec.s16le"
    correr(
        [str(ruta_hzdec), str(ruta_mp3), str(ruta_pcm)],
        "decodificación determinista entera con hzdec.exe",
    )
    datos = np.fromfile(ruta_pcm, dtype="<i2").reshape(-1, canales)
    ruta_pcm.unlink(missing_ok=True)
    return datos


def recortar_con_desfase(datos: np.ndarray, desfase: int, n_objetivo: int) -> np.ndarray:
    """Aplica el desplazamiento entero `desfase` y devuelve exactamente `n_objetivo` cuadros (rellenando ceros si faltan)."""
    m, canales = datos.shape
    salida = np.zeros((n_objetivo, canales), dtype=datos.dtype)
    if desfase >= 0:
        if desfase < m:
            disp = min(n_objetivo, m - desfase)
            salida[:disp] = datos[desfase : desfase + disp]
    else:
        ini = -desfase
        if ini < n_objetivo:
            disp = min(n_objetivo - ini, m)
            salida[ini : ini + disp] = datos[:disp]
    return salida


def deshacer_ganancia_entera(dec_s16: np.ndarray, num: int, den: int) -> np.ndarray:
    """Deshace la ganancia num/den usando solo aritmética entera (int64):
    y = piso((2 * d * den + num) / (2 * num)), acotado a int16."""
    d64 = dec_s16.astype(np.int64)
    y64 = (2 * d64 * den + num) // (2 * num)
    return np.clip(y64, -32768, 32767).astype(np.int16)


# --- Etiqueta ID3v2.3 (cabecera synchsafe, tamaños de marco uint32 big-endian) ---

def codificar_synchsafe(n: int) -> bytes:
    if n < 0 or n >= (1 << 28):
        raise ValueError(f"Tamaño de etiqueta ID3v2.3 fuera de rango synchsafe (máx. 256 MiB): {n}")
    return bytes([
        (n >> 21) & 0x7F,
        (n >> 14) & 0x7F,
        (n >> 7) & 0x7F,
        n & 0x7F,
    ])


def decodificar_synchsafe(b: bytes) -> int:
    if len(b) != 4 or any(x & 0x80 for x in b):
        raise ValueError("Tamaño synchsafe inválido en cabecera ID3v2.3.")
    return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]


def construir_marco_id3v23(frame_id: bytes, cuerpo: bytes) -> bytes:
    assert len(frame_id) == 4
    return frame_id + struct.pack(">IH", len(cuerpo), 0) + cuerpo


def construir_marco_texto(frame_id: bytes, texto: str) -> bytes:
    try:
        cuerpo = b"\x00" + texto.encode("latin-1")
    except UnicodeEncodeError:
        cuerpo = b"\x01" + texto.encode("utf-16")
    return construir_marco_id3v23(frame_id, cuerpo)


def construir_marco_comm(texto: str, idioma: bytes = b"spa") -> bytes:
    try:
        cuerpo = b"\x00" + idioma + b"\x00" + texto.encode("latin-1")
    except UnicodeEncodeError:
        cuerpo = b"\x01" + idioma + b"\x00\x00" + texto.encode("utf-16")
    return construir_marco_id3v23(b"COMM", cuerpo)


def construir_marco_priv(dueno: bytes, carga: bytes) -> bytes:
    cuerpo = dueno + b"\x00" + carga
    return construir_marco_id3v23(b"PRIV", cuerpo)


def construir_etiqueta_id3v23(titulo: str, artista: str, comentario: str, carga_priv: bytes) -> bytes:
    lista_marcos = []
    if titulo:
        lista_marcos.append(construir_marco_texto(b"TIT2", titulo))
    if artista:
        lista_marcos.append(construir_marco_texto(b"TPE1", artista))
    if comentario:
        lista_marcos.append(construir_marco_comm(comentario, b"spa"))
    lista_marcos.append(construir_marco_priv(PRIV_DUENO, carga_priv))
    marcos = b"".join(lista_marcos)
    cabecera = b"ID3" + bytes([3, 0, 0]) + codificar_synchsafe(len(marcos))
    return cabecera + marcos


def leer_priv_desde_mp3(ruta_mp3: Path) -> tuple[dict, bytes, bytes | None, bytes | None, int]:
    """Lee la etiqueta ID3v2.3 al inicio del MP3 y extrae:
    (meta_dict, ficha_hz_bytes, prefijo_wav_o_None, sufijo_wav_o_None, offset_audio).
    Los archivos v2 antiguos sin 'envoltura_wav' devuelven None en prefijo y sufijo."""
    with open(ruta_mp3, "rb") as f:
        cab = f.read(10)
        if len(cab) < 10 or cab[:3] != b"ID3":
            raise ValueError("El archivo no comienza con una etiqueta ID3v2.")
        ver_mayor, ver_menor, flags = cab[3], cab[4], cab[5]
        if ver_mayor != 3:
            raise ValueError(f"Se esperaba ID3v2.3, pero el archivo tiene ID3v2.{ver_mayor}.{ver_menor}.")
        if flags != 0:
            raise ValueError(f"Banderas ID3v2.3 no soportadas: 0x{flags:02x}.")
        tam_etiqueta = decodificar_synchsafe(cab[6:10])
        cuerpo_etiqueta = f.read(tam_etiqueta)
        if len(cuerpo_etiqueta) != tam_etiqueta:
            raise ValueError("Etiqueta ID3v2.3 truncada.")

    offset_audio = 10 + tam_etiqueta
    pos = 0
    carga_priv = None
    while pos + 10 <= tam_etiqueta:
        fid = cuerpo_etiqueta[pos : pos + 4]
        if fid == b"\x00\x00\x00\x00":
            break
        ftam, _fflags = struct.unpack(">IH", cuerpo_etiqueta[pos + 4 : pos + 10])
        pos += 10
        if pos + ftam > tam_etiqueta:
            raise ValueError(f"Marco ID3v2.3 truncado ({fid!r}).")
        datos_marco = cuerpo_etiqueta[pos : pos + ftam]
        pos += ftam
        if fid == b"PRIV":
            sep = datos_marco.find(b"\x00")
            if sep != -1 and datos_marco[:sep] == PRIV_DUENO:
                carga_priv = datos_marco[sep + 1 :]
                break

    if carga_priv is None:
        raise ValueError(f"No se encontró el marco PRIV con dueño '{PRIV_DUENO.decode('ascii')}'.")

    if len(carga_priv) < 16 or carga_priv[:8] != MAGIA_CABECERA:
        raise ValueError("Cabecera de ficha inválida dentro del marco PRIV.")

    meta_len = struct.unpack(">I", carga_priv[8:12])[0]
    if 12 + meta_len + 4 > len(carga_priv):
        raise ValueError("Metadatos truncados dentro del marco PRIV.")
    meta_json = carga_priv[12 : 12 + meta_len]
    try:
        meta = json.loads(meta_json.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Metadatos JSON corruptos en el marco PRIV: {exc}") from exc

    pos_f = 12 + meta_len
    ficha_len = struct.unpack(">I", carga_priv[pos_f : pos_f + 4])[0]
    pos_fin_ficha = pos_f + 4 + ficha_len
    if pos_fin_ficha > len(carga_priv):
        raise ValueError("Carga de ficha truncada dentro del marco PRIV.")
    ficha_hz = carga_priv[pos_f + 4 : pos_fin_ficha]

    # Leer prefijo/sufijo WAV si el archivo declara envoltura exacta; si no, compatibilidad v2 clásica.
    if meta.get("envoltura_wav"):
        if pos_fin_ficha + 4 > len(carga_priv):
            raise ValueError("Falta la longitud del prefijo WAV dentro del marco PRIV.")
        prefijo_len = struct.unpack(">I", carga_priv[pos_fin_ficha : pos_fin_ficha + 4])[0]
        if prefijo_len > MAX_ENVOLTORIO_BYTES:
            raise ValueError(f"Longitud de prefijo WAV inválida ({prefijo_len} B).")
        pos_s = pos_fin_ficha + 4 + prefijo_len
        if pos_s + 4 > len(carga_priv):
            raise ValueError("Prefijo WAV truncado dentro del marco PRIV.")
        prefijo_wav = carga_priv[pos_fin_ficha + 4 : pos_s]

        sufijo_len = struct.unpack(">I", carga_priv[pos_s : pos_s + 4])[0]
        if sufijo_len > MAX_ENVOLTORIO_BYTES:
            raise ValueError(f"Longitud de sufijo WAV inválida ({sufijo_len} B).")
        pos_fin_total = pos_s + 4 + sufijo_len
        if pos_fin_total != len(carga_priv):
            raise ValueError("Sufijo WAV truncado o con bytes sobrantes dentro del marco PRIV.")
        sufijo_wav = carga_priv[pos_s + 4 : pos_fin_total]
    else:
        if pos_fin_ficha != len(carga_priv):
            raise ValueError("Bytes sobrantes inesperados al final del marco PRIV.")
        prefijo_wav = None
        sufijo_wav = None

    return meta, ficha_hz, prefijo_wav, sufijo_wav, offset_audio


def sha256_audio_tras_offset(ruta_mp3: Path, offset: int) -> str:
    h = hashlib.sha256()
    with open(ruta_mp3, "rb") as f:
        f.seek(offset)
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


# --- Comandos principales: crear y extraer ---

def cmd_crear(args: argparse.Namespace) -> int:
    ruta_master = Path(args.master).resolve()
    ruta_salida = Path(args.salida).resolve()
    ruta_hechizo = Path(args.hechizo).resolve()
    ruta_hzdec = Path(args.hzdec).resolve()
    ruta_hzdec_c = Path(args.hzdec_c).resolve()
    kbps = int(args.kbps)
    b = int(args.bits_ficha)
    num = int(args.ganancia_num)
    den = int(args.ganancia_den)

    if not ruta_master.is_file():
        print(f"ERROR: No existe el archivo máster: {ruta_master}", file=sys.stderr)
        return 1
    if not ruta_hechizo.is_file():
        print(f"ERROR: No se encuentra hechizo.exe en: {ruta_hechizo}", file=sys.stderr)
        return 1
    if not ruta_hzdec.is_file():
        print(f"ERROR: No se encuentra hzdec.exe en: {ruta_hzdec}", file=sys.stderr)
        return 1
    if not ruta_hzdec_c.is_file():
        print(f"ERROR: No se encuentra hzdec.c en: {ruta_hzdec_c}", file=sys.stderr)
        return 1
    if not (0 <= b <= 4):
        print(f"ERROR: --bits-ficha debe estar entre 0 y 4 (recibido: {b}).", file=sys.stderr)
        return 1
    if num <= 0 or den <= 0 or num > den:
        print(f"ERROR: Fracción de ganancia inválida: {num}/{den}.", file=sys.stderr)
        return 1

    titulo = ruta_master.stem if args.titulo is None else args.titulo
    artista = args.artista
    comentario = args.comentario

    master_s16, hz, canales, sha_master_pcm, prefijo_wav, sufijo_wav = leer_wav_s16(ruta_master)
    n_master = int(master_s16.shape[0])
    sha_master_wav = sha256_archivo(ruta_master)
    sha_hzdec_c = sha256_archivo(ruta_hzdec_c)
    sha_prefijo_wav = sha256_bytes(prefijo_wav)
    sha_sufijo_wav = sha256_bytes(sufijo_wav)

    with tempfile.TemporaryDirectory(prefix="hzmaster2_crear_") as tmp_str:
        dir_tmp = Path(tmp_str)
        wav_escalado = dir_tmp / "escalado_24bit.wav"
        mp3_crudo = dir_tmp / "audio_sin_etiqueta.mp3"
        ficha_wav = dir_tmp / "ficha.wav"
        ficha_hz_path = dir_tmp / "ficha.hz"
        verif_wav = dir_tmp / "verif_extraido.wav"

        # (a) Bajar el máster con ganancia segura num/den y codificar MP3 CBR con libmp3lame
        escribir_wav_s24_escalado(wav_escalado, master_s16, hz, num, den)
        correr(
            [
                "ffmpeg", "-hide_banner", "-nostdin", "-y",
                "-i", str(wav_escalado),
                "-c:a", "libmp3lame",
                "-b:a", f"{kbps}k",
                "-id3v2_version", "0",
                "-write_id3v1", "0",
                "-write_xing", "1",
                "-map_metadata", "-1",
                str(mp3_crudo),
            ],
            f"codificación MP3 CBR {kbps} kbps",
        )
        wav_escalado.unlink(missing_ok=True)

        mp3_bytes = mp3_crudo.read_bytes()
        if mp3_bytes.startswith(b"ID3"):
            raise ErrorHzMaster("ffmpeg escribió una etiqueta ID3v2 pese a -id3v2_version 0.")
        sha_mp3 = sha256_bytes(mp3_bytes)
        enc_delay = leer_enc_delay_lame(mp3_bytes)
        desfase = enc_delay + RETARDO_DECODIFICADOR_HZDEC

        # (b) Decodificar con nuestro decodificador propio entero hzdec.exe
        dec_s16 = decodificar_mp3_hzdec(mp3_crudo, canales, ruta_hzdec, dir_tmp)
        dec_alineado = recortar_con_desfase(dec_s16, desfase, n_master)
        y_s16 = deshacer_ganancia_entera(dec_alineado, num, den)

        # (c) Calcular ficha de corrección (b=0 exacto mod 2^16; b=1..4 cuantizado con q=2^b)
        if b == 0:
            ficha_s16 = (master_s16.astype(np.int32) - y_s16.astype(np.int32)).astype(np.int16)
        else:
            q = 1 << b
            d64 = master_s16.astype(np.int64) - y_s16.astype(np.int64)
            k64 = (2 * d64 + q) // (2 * q)
            k_min, k_max = int(k64.min()), int(k64.max())
            if k_min < -32768 or k_max > 32767:
                raise ErrorHzMaster(f"La ficha cuantizada excede int16: [{k_min}, {k_max}].")
            ficha_s16 = k64.astype(np.int16)

        escribir_wav_s16(ficha_wav, ficha_s16, hz)

        # Comprimir ficha con hechizo.exe
        correr(
            [str(ruta_hechizo), "encode", str(ficha_wav), str(ficha_hz_path)],
            "compresión de ficha con hechizo.exe",
        )
        ficha_hz_bytes = ficha_hz_path.read_bytes()
        sha_ficha = sha256_bytes(ficha_hz_bytes)

        # (d) Construir UNA sola etiqueta ID3v2.3 con metadatos y marco PRIV v2; cuadros MP3 intactos
        meta = {
            "version": 2,
            "envoltura_wav": True,
            "n_muestras": n_master,
            "canales": canales,
            "frecuencia_hz": hz,
            "ganancia_num": num,
            "ganancia_den": den,
            "kbps": kbps,
            "bits_ficha": b,
            "desfase_muestras": desfase,
            "decodificador": NOMBRE_DECODIFICADOR,
            "sha256_hzdec_c": sha_hzdec_c,
            "sha256_master_wav": sha_master_wav,
            "sha256_master_pcm": sha_master_pcm,
            "sha256_ficha_hz": sha_ficha,
            "sha256_prefijo_wav": sha_prefijo_wav,
            "sha256_sufijo_wav": sha_sufijo_wav,
            "sha256_audio_mp3": sha_mp3,
            "ficha_hz_bytes": len(ficha_hz_bytes),
            "prefijo_wav_bytes": len(prefijo_wav),
            "sufijo_wav_bytes": len(sufijo_wav),
            "audio_mp3_bytes": len(mp3_bytes),
        }
        meta_bytes = json.dumps(meta, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        carga_priv = (
            MAGIA_CABECERA
            + struct.pack(">I", len(meta_bytes))
            + meta_bytes
            + struct.pack(">I", len(ficha_hz_bytes))
            + ficha_hz_bytes
            + struct.pack(">I", len(prefijo_wav))
            + prefijo_wav
            + struct.pack(">I", len(sufijo_wav))
            + sufijo_wav
        )
        etiqueta_id3 = construir_etiqueta_id3v23(titulo, artista, comentario, carga_priv)

        # Escribir salida en temporal y validar con extraer (sin ffmpeg) antes de mover
        mp3_final_tmp = dir_tmp / "final_tmp.mp3"
        with open(mp3_final_tmp, "wb") as f:
            f.write(etiqueta_id3)
            f.write(mp3_bytes)

        rc_ext = extraer_interno(mp3_final_tmp, verif_wav, ruta_hechizo, ruta_hzdec, silencioso=True,
                                 aceptar_ligera=(b != 0))
        if rc_ext != 0 or not verif_wav.is_file():
            raise ErrorHzMaster("La verificación interna con extraer falló; no se guardará el MP3.")

        recon_s16, hz_r, ch_r, sha_recon_pcm, prefijo_r, sufijo_r = leer_wav_s16(verif_wav)
        if hz_r != hz or ch_r != canales or recon_s16.shape != master_s16.shape:
            raise ErrorHzMaster("Dimensiones o frecuencia de reconstrucción no coinciden con el máster.")
        if prefijo_r != prefijo_wav or sufijo_r != sufijo_wav:
            raise ErrorHzMaster("El prefijo o sufijo del WAV reconstruido no coincide con el original.")

        err_max = int(np.abs(master_s16.astype(np.int64) - recon_s16.astype(np.int64)).max())
        if b == 0:
            sha_recon_wav = sha256_archivo(verif_wav)
            if err_max != 0 or sha_recon_wav != sha_master_wav or sha_recon_pcm != sha_master_pcm:
                raise ErrorHzMaster(
                    f"Verificación b=0 fallida: err_max={err_max}, "
                    f"sha_recon={sha_recon_wav}, sha_master={sha_master_wav}"
                )
        else:
            cota = (1 << b) // 2
            if err_max > cota:
                raise ErrorHzMaster(
                    f"Garantía de ficha ligera violada para b={b}: err_max={err_max} > q/2={cota}."
                )

        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(mp3_final_tmp), str(ruta_salida))

        tam_total = ruta_salida.stat().st_size
        print(f"OK crear (v2): {ruta_salida.name}")
        print(f"  MP3 sin etiqueta : {len(mp3_bytes):10d} B | Ficha .hz (b={b}) : {len(ficha_hz_bytes):10d} B")
        print(f"  Prefijo/sufijo   : {len(prefijo_wav):10d} B / {len(sufijo_wav)} B | Etiqueta ID3v2.3 : {len(etiqueta_id3):10d} B | Total : {tam_total:10d} B")
        print(f"  Desfase alineado : {desfase} muestras (enc_delay={enc_delay} + {RETARDO_DECODIFICADOR_HZDEC})")
        print(f"  Ganancia segura  : {num}/{den} | Error máximo verificado : {err_max} LSB")
        print(f"  SHA-256 hzdec.c  : {sha_hzdec_c}")
        if b == 0:
            print(f"  SHA-256 verificado igual al máster: {sha_master_wav}")
        else:
            print(f"  Cota garantizada |máster - recon| <= {(1 << b)//2} comprobada en todas las muestras.")
    return 0


def extraer_interno(ruta_entrada: Path, ruta_salida: Path, ruta_hechizo: Path,
                    ruta_hzdec: Path, silencioso: bool = False, aceptar_ligera: bool = False) -> int:
    """Reconstruye el WAV usando SOLO Python + hzdec.exe + hechizo.exe (sin ffmpeg)."""
    if not ruta_entrada.is_file():
        print(f"ERROR: No existe el archivo de entrada: {ruta_entrada}", file=sys.stderr)
        return 1
    if not ruta_hechizo.is_file():
        print(f"ERROR: No se encuentra hechizo.exe en: {ruta_hechizo}", file=sys.stderr)
        return 1
    if not ruta_hzdec.is_file():
        print(f"ERROR: No se encuentra hzdec.exe en: {ruta_hzdec}", file=sys.stderr)
        return 1

    try:
        meta, ficha_hz_bytes, prefijo_wav, sufijo_wav, offset_audio = leer_priv_desde_mp3(ruta_entrada)
    except Exception as exc:
        print(f"ERROR: No se pudo leer la etiqueta ID3v2.3 / ficha v2: {exc}", file=sys.stderr)
        return 2

    # Comprobar integridad de la ficha, de la envoltura WAV (si existe) y de los cuadros de audio MP3
    sha_ficha_actual = sha256_bytes(ficha_hz_bytes)
    if sha_ficha_actual != meta.get("sha256_ficha_hz"):
        print(
            "ERROR: Integridad fallida: la ficha de corrección está dañada "
            f"(SHA-256 esperado {meta.get('sha256_ficha_hz')}, obtenido {sha_ficha_actual}). "
            "No se escribió archivo de salida.",
            file=sys.stderr,
        )
        return 3

    if prefijo_wav is not None and sufijo_wav is not None:
        sha_prefijo_actual = sha256_bytes(prefijo_wav)
        if (
            len(prefijo_wav) != meta.get("prefijo_wav_bytes")
            or sha_prefijo_actual != meta.get("sha256_prefijo_wav")
        ):
            print(
                "ERROR: Integridad fallida: el prefijo WAV guardado en la ficha está dañado "
                f"(SHA-256 esperado {meta.get('sha256_prefijo_wav')}, obtenido {sha_prefijo_actual}). "
                "No se escribió archivo de salida.",
                file=sys.stderr,
            )
            return 10
        sha_sufijo_actual = sha256_bytes(sufijo_wav)
        if (
            len(sufijo_wav) != meta.get("sufijo_wav_bytes")
            or sha_sufijo_actual != meta.get("sha256_sufijo_wav")
        ):
            print(
                "ERROR: Integridad fallida: el sufijo WAV guardado en la ficha está dañado "
                f"(SHA-256 esperado {meta.get('sha256_sufijo_wav')}, obtenido {sha_sufijo_actual}). "
                "No se escribió archivo de salida.",
                file=sys.stderr,
            )
            return 10

    sha_audio_actual = sha256_audio_tras_offset(ruta_entrada, offset_audio)
    if sha_audio_actual != meta.get("sha256_audio_mp3"):
        print(
            "ERROR: Integridad fallida: los cuadros de audio MP3 están dañados "
            f"(SHA-256 esperado {meta.get('sha256_audio_mp3')}, obtenido {sha_audio_actual}). "
            "No se escribió archivo de salida.",
            file=sys.stderr,
        )
        return 4

    try:
        n_master = int(meta["n_muestras"])
        canales = int(meta["canales"])
        hz = int(meta["frecuencia_hz"])
        num = int(meta["ganancia_num"])
        den = int(meta["ganancia_den"])
        b = int(meta["bits_ficha"])
        desfase = int(meta["desfase_muestras"])
        sha_master_esperado = meta["sha256_master_wav"]
    except (KeyError, TypeError, ValueError) as exc:
        print(f"ERROR: Metadatos incompletos o inválidos en el marco PRIV: {exc}", file=sys.stderr)
        return 2

    # Protección: una ficha «ligera» (bits_ficha distinto de 0) no devuelve el máster exacto y su resultado
    # no se puede comprobar contra la huella del máster. Por eso solo se extrae si se pide a propósito.
    # Así, un daño en ese dato del archivo no entrega un WAV distinto sin avisar.
    if b != 0 and not aceptar_ligera:
        print(
            f"ERROR: Este archivo dice llevar una ficha ligera (bits_ficha={b}): el resultado NO sería el máster "
            "exacto y no se puede comprobar. Si es lo que esperas, repite con --aceptar-ficha-ligera. "
            "No se escribió archivo de salida.",
            file=sys.stderr,
        )
        return 11

    with tempfile.TemporaryDirectory(prefix="hzmaster2_extraer_") as tmp_str:
        dir_tmp = Path(tmp_str)
        ficha_hz_path = dir_tmp / "ficha.hz"
        ficha_wav_path = dir_tmp / "ficha.wav"
        wav_tmp_out = dir_tmp / "salida_tmp.wav"

        ficha_hz_path.write_bytes(ficha_hz_bytes)

        # 1. Decodificar MP3 con hzdec.exe (sin ffmpeg)
        try:
            dec_s16 = decodificar_mp3_hzdec(ruta_entrada, canales, ruta_hzdec, dir_tmp)
        except Exception as exc:
            print(f"ERROR: Fallo al decodificar el audio MP3 con hzdec.exe: {exc}", file=sys.stderr)
            return 5

        dec_alineado = recortar_con_desfase(dec_s16, desfase, n_master)
        y_s16 = deshacer_ganancia_entera(dec_alineado, num, den)

        # 2. Decodificar ficha con hechizo.exe
        try:
            correr(
                [str(ruta_hechizo), "decode", str(ficha_hz_path), str(ficha_wav_path)],
                "decodificación de ficha con hechizo.exe",
            )
            ficha_s16, hz_f, ch_f, _, _, _ = leer_wav_s16(ficha_wav_path)
        except Exception as exc:
            print(f"ERROR: Fallo al decodificar la ficha .hz: {exc}", file=sys.stderr)
            return 6

        if hz_f != hz or ch_f != canales or ficha_s16.shape[0] != n_master:
            print("ERROR: Las dimensiones de la ficha no coinciden con la cabecera.", file=sys.stderr)
            return 7

        # 3. Reconstruir señal
        if b == 0:
            recon_s16 = (y_s16.astype(np.int32) + ficha_s16.astype(np.int32)).astype(np.int16)
        elif 1 <= b <= 4:
            q = 1 << b
            recon64 = y_s16.astype(np.int64) + q * ficha_s16.astype(np.int64)
            recon_s16 = np.clip(recon64, -32768, 32767).astype(np.int16)
        else:
            print(f"ERROR: Valor bits_ficha inválido en cabecera: {b}", file=sys.stderr)
            return 8

        # 4. Escribir WAV temporal (con prefijo/sufijo si existen; si no, cabecera simple de 44 B)
        if prefijo_wav is not None and sufijo_wav is not None:
            escribir_wav_con_envoltura(wav_tmp_out, recon_s16, prefijo_wav, sufijo_wav)
        else:
            escribir_wav_s16(wav_tmp_out, recon_s16, hz)
        sha_out = sha256_archivo(wav_tmp_out)

        if b == 0 and sha_out != sha_master_esperado:
            print(
                "ERROR: Verificación (b=0) fallida: el WAV reconstruido NO coincide en SHA-256 con el máster "
                f"(esperado {sha_master_esperado}, obtenido {sha_out}). "
                "Posible versión distinta de hzdec o daño en los datos. "
                "No se dejó archivo de salida.",
                file=sys.stderr,
            )
            return 9

        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(wav_tmp_out), str(ruta_salida))

    if not silencioso:
        print(f"OK extraer (v2): {ruta_salida.name} (b={b}, SHA-256={sha_out})")
        if b == 0:
            print("  SHA-256 coincide exactamente con el máster original (sin usar ffmpeg).")
    return 0


def cmd_extraer(args: argparse.Namespace) -> int:
    return extraer_interno(
        Path(args.entrada).resolve(),
        Path(args.salida).resolve(),
        Path(args.hechizo).resolve(),
        Path(args.hzdec).resolve(),
        aceptar_ligera=args.aceptar_ficha_ligera,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="hzmaster2.py",
        description="Empaqueta y extrae un máster WAV dentro de un MP3 estándar usando decodificador entero propio hzdec.exe.",
    )
    sub = parser.add_subparsers(dest="orden", required=True)

    p_crear = sub.add_parser("crear", help="Crea un MP3 estándar con ficha de corrección v2 incrustada.")
    p_crear.add_argument("master", help="Ruta al archivo máster WAV (16 bits).")
    p_crear.add_argument("salida", help="Ruta al archivo MP3 de salida.")
    p_crear.add_argument("--kbps", type=int, default=320, help="Tasa de bits MP3 CBR en kbps (por defecto 320).")
    p_crear.add_argument("--bits-ficha", type=int, default=0, help="Bits de cuantización de la ficha: 0 (exacto) o 1..4 (ligera).")
    p_crear.add_argument("--ganancia-num", type=int, default=GANANCIA_NUM_POR_DEFECTO, help="Numerador entero de ganancia segura.")
    p_crear.add_argument("--ganancia-den", type=int, default=GANANCIA_DEN_POR_DEFECTO, help="Denominador entero de ganancia segura.")
    p_crear.add_argument("--titulo", default=None, help="Título ID3v2.3 (por defecto, nombre del WAV sin extensión).")
    p_crear.add_argument("--artista", default="", help="Artista ID3v2.3 (vacío por defecto: no se escribe marco TPE1).")
    p_crear.add_argument("--comentario", default="", help="Comentario ID3v2.3 (vacío por defecto: no se escribe marco COMM).")
    p_crear.add_argument("--hechizo", default=str(HECHIZO_POR_DEFECTO), help="Ruta a hechizo.exe.")
    p_crear.add_argument("--hzdec", default=str(HZDEC_POR_DEFECTO), help="Ruta a hzdec.exe.")
    p_crear.add_argument("--hzdec-c", default=str(HZDEC_C_POR_DEFECTO), help="Ruta a hzdec.c (para registrar su SHA-256).")
    p_crear.set_defaults(func=cmd_crear)

    p_ext = sub.add_parser("extraer", help="Extrae el WAV reconstruido desde un MP3 v2 (sin ffmpeg).")
    p_ext.add_argument("entrada", help="Ruta al MP3 con ficha v2.")
    p_ext.add_argument("salida", help="Ruta al WAV de salida.")
    p_ext.add_argument("--hechizo", default=str(HECHIZO_POR_DEFECTO), help="Ruta a hechizo.exe.")
    p_ext.add_argument("--hzdec", default=str(HZDEC_POR_DEFECTO), help="Ruta a hzdec.exe.")
    p_ext.add_argument("--aceptar-ficha-ligera", action="store_true",
                       help="Permite extraer un archivo con ficha ligera (1..4 bits): el resultado no es el máster exacto.")
    p_ext.set_defaults(func=cmd_extraer)

    args = parser.parse_args()
    try:
        return args.func(args)
    except ErrorHzMaster as exc:
        msg = " ".join(str(exc).splitlines()).strip()
        print(f"ERROR: {msg}", file=sys.stderr)
        return exc.codigo
    except (ValueError, RuntimeError, OverflowError, OSError) as exc:
        msg = " ".join(str(exc).splitlines()).strip()
        print(f"ERROR: {msg}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
