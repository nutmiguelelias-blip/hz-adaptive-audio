# calibrar_huffman.py — Calibra y verifica mediante prueba caja negra contra ffmpeg
# las tablas de Huffman normativas de MPEG-1 Capa III (tablas 1..31 y tabla A).
# Solo se usa durante el desarrollo para generar tablas_huffman.json (nunca en extraer).
# Dueño: Miguel Elias.

import json
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np


def construir_cuadro_mono(gr0_bits: str, global_gain: int = 190, big_values: int = 0,
                          table0: int = 0, count1_sel: int = 1) -> bytes:
    """Construye un cuadro MPEG-1 Capa III mono 48 kHz 320 kbps (960 bytes)."""
    hdr = bytes([0xFF, 0xFB, 0xE4, 0xC0])
    sb: list[int] = []

    def put(val: int, n: int) -> None:
        for i in range(n - 1, -1, -1):
            sb.append((val >> i) & 1)

    put(0, 9)   # main_data_begin
    put(0, 5)   # private_bits
    put(0, 4)   # scfsi
    # gr0
    put(len(gr0_bits), 12)  # part2_3_length
    put(big_values, 9)      # big_values
    put(global_gain, 8)     # global_gain
    put(0, 4)               # scalefac_compress
    put(0, 1)               # window_switching_flag
    put(table0, 5)          # table_select[0]
    put(0, 5)               # table_select[1]
    put(0, 5)               # table_select[2]
    put(4, 4)               # region0_count -> region1Start = 20
    put(0, 3)               # region1_count
    put(0, 1)               # preflag
    put(0, 1)               # scalefac_scale
    put(count1_sel, 1)      # count1table_select
    # gr1 vacío
    put(0, 12); put(0, 9); put(0, 8); put(0, 4); put(0, 1)
    put(0, 5); put(0, 5); put(0, 5); put(0, 4); put(0, 3)
    put(0, 1); put(0, 1); put(0, 1)

    assert len(sb) == 136
    side = bytearray(17)
    for idx, b in enumerate(sb):
        if b:
            side[idx >> 3] |= (0x80 >> (idx & 7))
    main = bytearray(939)
    for idx, ch in enumerate(gr0_bits):
        if ch == "1":
            main[idx >> 3] |= (0x80 >> (idx & 7))
    return hdr + bytes(side) + bytes(main)


SILENCIO = construir_cuadro_mono("", global_gain=0)


def decodificar_lote(frames_bytes: bytes) -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
        tf.write(frames_bytes)
        ruta = Path(tf.name)
    try:
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-c:a", "mp3float", "-i", str(ruta), "-f", "f32le", "-"],
            capture_output=True,
            check=True,
        )
        return np.frombuffer(r.stdout, dtype="<f4")
    finally:
        ruta.unlink(missing_ok=True)


def construir_base_subbanda0() -> np.ndarray:
    """Calcula la matriz pseudoinversa P (18 x 2304) para proyectar sobre las líneas 0..17."""
    frames = []
    for k in range(18):
        q, r = divmod(k, 4)
        quad = ["1", "1", "1", "1"]
        quad[r] = "0"
        bits = "1111" * q + "".join(quad) + "0"
        frames.append(construir_cuadro_mono(bits, global_gain=190, big_values=0, count1_sel=1))
        frames.append(SILENCIO)
    pcm = decodificar_lote(b"".join(frames) + SILENCIO)
    B = np.zeros((2304, 18), dtype=np.float64)
    for k in range(18):
        B[:, k] = pcm[k * 2304 : (k + 1) * 2304]
    # Pseudoinversa (18 x 2304)
    P = np.linalg.pinv(B)
    return P


def u_a_entero(u: float) -> int:
    """Invierte sign(x) * |x|^(4/3) al entero exacto x."""
    if abs(u) < 0.25:
        return 0
    val = int(round(abs(u) ** 0.75))
    return -val if u < 0 else val


def calibrar_tabla_bigvalues(P: np.ndarray, tabla: int, tam_xy: int, linbits: int) -> dict[str, list[int]]:
    """Explora por BFS el árbol prefijo de la tabla Huffman y devuelve {bits: [x, y]}."""
    hojas: dict[str, list[int]] = {}
    frontera = [""]
    esperado_n = tam_xy * tam_xy
    salto_lin = (1 << (linbits - 1)) if linbits > 0 else 0

    for largo in range(1, 24):
        if not frontera:
            break
        candidatos = []
        for pref in frontera:
            candidatos.append(pref + "0")
            candidatos.append(pref + "1")

        # Para cada candidato c, probamos dos tramas:
        #   A: c + '0' + 32 ceros
        #   B: c + '1' + 32 ceros
        # (part2_3_length = len(c) + 33)
        tramas = []
        for c in candidatos:
            bits_a = c + "0" + "0" * 32
            bits_b = c + "1" + "0" * 32
            tramas.append(construir_cuadro_mono(bits_a, global_gain=190, big_values=1, table0=tabla, count1_sel=1))
            tramas.append(SILENCIO)
            tramas.append(construir_cuadro_mono(bits_b, global_gain=190, big_values=1, table0=tabla, count1_sel=1))
            tramas.append(SILENCIO)

        pcm = decodificar_lote(b"".join(tramas) + SILENCIO)
        nueva_frontera = []
        for idx, c in enumerate(candidatos):
            seg_a = pcm[(2 * idx) * 2304 : (2 * idx + 1) * 2304]
            seg_b = pcm[(2 * idx + 1) * 2304 : (2 * idx + 2) * 2304]
            ua = P[:2] @ seg_a
            ub = P[:2] @ seg_b
            xa, ya = u_a_entero(ua[0]), u_a_entero(ua[1])
            xb, yb = u_a_entero(ub[0]), u_a_entero(ub[1])

            es_hoja = False
            if abs(xa) == abs(xb) and abs(ya) == abs(yb):
                es_hoja = True
            elif linbits > 0 and xa == 15 and xb == 15 + salto_lin and ya == yb:
                es_hoja = True
            elif linbits > 0 and xa == 0 and xb == 0 and ya == 15 and yb == 15 + salto_lin:
                es_hoja = True

            if es_hoja:
                hojas[c] = [abs(xa), abs(ya)]
            else:
                nueva_frontera.append(c)

        frontera = nueva_frontera

    # Verificaciones matemáticas estrictas
    assert not frontera, f"Tabla {tabla}: frontera no vacía ({len(frontera)} nodos)"
    assert len(hojas) == esperado_n, f"Tabla {tabla}: {len(hojas)} hojas != {esperado_n}"
    pares = {(xy[0], xy[1]) for xy in hojas.values()}
    assert len(pares) == esperado_n, f"Tabla {tabla}: pares duplicados ({len(pares)} != {esperado_n})"
    for x in range(tam_xy):
        for y in range(tam_xy):
            assert (x, y) in pares, f"Tabla {tabla}: falta par ({x}, {y})"
    kraft = sum(Fraction(1, 1 << len(c)) for c in hojas)
    assert kraft == 1, f"Tabla {tabla}: suma de Kraft = {kraft} != 1"
    return hojas


def calibrar_tabla_a(P: np.ndarray) -> dict[str, list[int]]:
    """Explora por BFS la tabla A de count1 (cuádruplas v, w, x, y en {0,1})."""
    hojas: dict[str, list[int]] = {}
    frontera = [""]
    for largo in range(1, 12):
        if not frontera:
            break
        candidatos = [p + b for p in frontera for b in ("0", "1")]
        tramas = []
        for c in candidatos:
            # Probamos c + '0' + ceros vs c + '1' + ceros (con big_values=0, count1_sel=0)
            tramas.append(construir_cuadro_mono(c + "0" + "0" * 10, global_gain=190, big_values=0, count1_sel=0))
            tramas.append(SILENCIO)
            tramas.append(construir_cuadro_mono(c + "1" + "0" * 10, global_gain=190, big_values=0, count1_sel=0))
            tramas.append(SILENCIO)
        pcm = decodificar_lote(b"".join(tramas) + SILENCIO)
        nueva_frontera = []
        for idx, c in enumerate(candidatos):
            seg_a = pcm[(2 * idx) * 2304 : (2 * idx + 1) * 2304]
            seg_b = pcm[(2 * idx + 1) * 2304 : (2 * idx + 2) * 2304]
            ua = P[:4] @ seg_a
            ub = P[:4] @ seg_b
            qa = [u_a_entero(v) for v in ua]
            qb = [u_a_entero(v) for v in ub]
            if [abs(v) for v in qa] == [abs(v) for v in qb]:
                hojas[c] = [abs(v) for v in qa]
            else:
                nueva_frontera.append(c)
        frontera = nueva_frontera

    assert not frontera and len(hojas) == 16
    assert len({tuple(v) for v in hojas.values()}) == 16
    assert sum(Fraction(1, 1 << len(c)) for c in hojas) == 1
    return hojas


def main() -> None:
    P = construir_base_subbanda0()
    specs = [
        (1, 2, 0), (2, 3, 0), (3, 3, 0),
        (5, 4, 0), (6, 4, 0),
        (7, 6, 0), (8, 6, 0), (9, 6, 0),
        (10, 8, 0), (11, 8, 0), (12, 8, 0),
        (13, 16, 0), (15, 16, 0),
        (16, 16, 1), (24, 16, 4),
    ]
    resultado = {"bigvalues": {}, "table_a": {}}
    for t, tam, lin in specs:
        hojas = calibrar_tabla_bigvalues(P, t, tam, lin)
        max_l = max(len(c) for c in hojas)
        resultado["bigvalues"][str(t)] = hojas
        print(f"Tabla {t:2d}: {len(hojas):3d} hojas OK (long. máx. {max_l}, Kraft=1)")
    hojas_a = calibrar_tabla_a(P)
    resultado["table_a"] = hojas_a
    print(f"Tabla  A: {len(hojas_a):3d} hojas OK (long. máx. {max(len(c) for c in hojas_a)}, Kraft=1)")

    out = Path(__file__).resolve().parent / "tablas_huffman.json"
    out.write_text(json.dumps(resultado, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Guardado en {out}")


if __name__ == "__main__":
    main()
