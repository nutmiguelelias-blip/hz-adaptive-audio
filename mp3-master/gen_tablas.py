# gen_tablas.py — Genera todas las tablas enteras constantes para hzdec.c:
#   - Requantización |x|^(4/3) (Q19 para 0..511, Q14 para 512..8206) y 2^(r/4) (Q30)
#   - Estéreo M/S (1/sqrt(2)) e Intensidad (Q26)
#   - Mariposas antialias cs/ca (Q26)
#   - Cosenos y ventanas de IMDCT larga (36) y corta (12) (Q26)
#   - Cosenos de matrizado (64x32) y ventana prototipo PQMF del banco polifásico (512) (Q26)
#   - Árboles binarios compactos de Huffman (int16_t) desde tablas_huffman.json
#
# Inyecta el bloque generado entre las marcas de hzdec.c (sin float ni double en C).
# Dueño: Miguel Elias.

import json
import math
from pathlib import Path

import numpy as np

MARCA_INICIO = "/* === TABLAS_HZDEC_INICIO === */"
MARCA_FIN = "/* === TABLAS_HZDEC_FIN === */"


def redondear_entero(x: float) -> int:
    """Redondeo determinista al entero más cercano (mitad alejándose de cero)."""
    if x >= 0.0:
        return int(math.floor(x + 0.5))
    return -int(math.floor(-x + 0.5))


def construir_arbol_huffman(hojas: dict[str, list[int]], es_cuadrupla: bool) -> list[tuple[int, int]]:
    """Construye un árbol binario de decodificación Huffman compacto.
    Cada nodo interno es (hijo_0, hijo_1) en int16_t:
      - >= 0: índice de otro nodo interno
      - <  0: hoja, donde ~valor codifica el símbolo ((x<<4)|y o (v<<3)|(w<<2)|(x<<1)|y).
    """
    nodos: list[list[int]] = [[-32768, -32768]]  # raíz = 0

    for codigo, vals in sorted(hojas.items(), key=lambda kv: (len(kv[0]), kv[0])):
        if es_cuadrupla:
            simbolo = (vals[0] << 3) | (vals[1] << 2) | (vals[2] << 1) | vals[3]
        else:
            simbolo = (vals[0] << 4) | vals[1]
        hoja_cod = ~simbolo  # negativo: -(simbolo + 1)

        actual = 0
        for i, ch in enumerate(codigo):
            b = 1 if ch == "1" else 0
            if i == len(codigo) - 1:
                assert nodos[actual][b] == -32768, f"Conflicto de prefijo en {codigo}"
                nodos[actual][b] = hoja_cod
            else:
                if nodos[actual][b] == -32768:
                    nuevo = len(nodos)
                    nodos.append([-32768, -32768])
                    nodos[actual][b] = nuevo
                assert nodos[actual][b] >= 0, f"Prefijo ya es hoja en {codigo}"
                actual = nodos[actual][b]

    # Verificar que no quedó ninguna rama sin asignar (árbol completo, Kraft = 1)
    for idx, (c0, c1) in enumerate(nodos):
        assert c0 != -32768 and c1 != -32768, f"Nodo incompleto {idx}"

    return [(c0, c1) for c0, c1 in nodos]


def disenar_prototipo_pqmf() -> np.ndarray:
    """Diseña el filtro prototipo PQMF de 512 coeficientes (32 bandas, simétrico en n=256)
    mediante optimización matemática de Gauss-Newton (complementariedad de potencia
    |H(w)|^2 + |H(pi/32 - w)|^2 = 1 en [0, pi/32] + atenuación > 96 dB en banda de rechazo),
    normalizado a ganancia DC 64,0 y con alternancia de signo (-1)^floor(i/64)."""
    m_fft = 4096
    k_trans = m_fft // 64  # pi / 32
    w_grid = 2.0 * np.pi * np.arange(m_fft // 2 + 1, dtype=np.float64) / m_fft
    m_arr = np.arange(256, dtype=np.float64)

    # Base coseno para filtro simétrico tipo I centrado en n=256:
    # H(w) = x[0] + 2 * sum_{m=1..255} x[m] * cos(m * w)
    C = 2.0 * np.cos(np.outer(w_grid, m_arr))
    C[:, 0] = 1.0
    C_pc1 = C[: k_trans // 2 + 1]
    C_pc2 = C[k_trans : k_trans - k_trans // 2 - 1 : -1]
    C_sb = C[k_trans:]

    # Semilla inicial: sinc con ventana de Kaiser
    n = np.arange(512, dtype=np.float64)
    h0 = np.sinc((n - 256.0) / 56.02) * np.kaiser(513, 10.6)[:512]
    h0[0] = 0.0
    h0 *= 64.0 / np.sum(h0)
    x = h0[256:0:-1].copy()

    # Peso de banda de rechazo elegido para cumplir >= 96 dB (norma MPEG-1)
    w_sb = math.sqrt(75.0)
    for _ in range(15):
        H1 = (C_pc1 @ x) / 64.0
        H2 = (C_pc2 @ x) / 64.0
        r_pc = H1 * H1 + H2 * H2 - 1.0
        J_pc = (2.0 * H1[:, None] * C_pc1 + 2.0 * H2[:, None] * C_pc2) / 64.0
        r_sb = w_sb * (C_sb @ x) / 64.0
        J_sb = w_sb * C_sb / 64.0
        dx = np.linalg.lstsq(np.vstack([J_pc, J_sb]), -np.concatenate([r_pc, r_sb]), rcond=None)[0]
        x += dx
        if float(np.linalg.norm(dx)) < 1e-12:
            break

    h = np.zeros(512, dtype=np.float64)
    h[256] = x[0]
    for m in range(1, 256):
        h[256 - m] = x[m]
        h[256 + m] = x[m]
    h *= 64.0 / np.sum(h)
    D = np.array([h[i] * (-1.0 if (i // 64) % 2 else 1.0) for i in range(512)], dtype=np.float64)
    return D


def formatear_arreglo(tipo: str, nombre: str, valores: list[int], por_linea: int = 8, sufijo: str = "") -> str:
    lineas = [f"static const {tipo} {nombre}[{len(valores)}] = {{"]
    for i in range(0, len(valores), por_linea):
        trozo = ", ".join(f"{v}{sufijo}" for v in valores[i : i + por_linea])
        lineas.append(f"    {trozo},")
    lineas.append("};")
    return "\n".join(lineas)


def formatear_matriz(tipo: str, nombre: str, filas: list[list[int]], por_linea: int = 9) -> str:
    n_f = len(filas)
    n_c = len(filas[0])
    lineas = [f"static const {tipo} {nombre}[{n_f}][{n_c}] = {{"]
    for fila in filas:
        lineas.append("    {")
        for i in range(0, n_c, por_linea):
            trozo = ", ".join(str(v) for v in fila[i : i + por_linea])
            lineas.append(f"        {trozo},")
        lineas.append("    },")
    lineas.append("};")
    return "\n".join(lineas)


def generar_codigo_tablas(ruta_huff: Path) -> str:
    huff_data = json.loads(ruta_huff.read_text(encoding="utf-8"))
    bloques: list[str] = []
    bloques.append("/* Tablas generadas automáticamente por gen_tablas.py — SOLO aritmética entera. */")

    # 1. Requantización: |x|^(4/3)
    # 0..511 en Q19 (máx 511^(4/3) * 2^19 = 2.14e9 < 2^31)
    # 512..8206 en Q14 (máx 8206^(4/3) * 2^14 = 2.72e9 < 2^32)
    pow43_lo = [redondear_entero((v ** (4.0 / 3.0)) * (1 << 19)) for v in range(512)]
    pow43_hi = [redondear_entero((v ** (4.0 / 3.0)) * (1 << 14)) for v in range(512, 8207)]
    bloques.append(formatear_arreglo("uint32_t", "TAB_POW43_LO_Q19", pow43_lo, 8, "U"))
    bloques.append(formatear_arreglo("uint32_t", "TAB_POW43_HI_Q14", pow43_hi, 8, "U"))

    # 2^(r/4) en Q30 (r = 0..3)
    pow2_frac = [redondear_entero((2.0 ** (r / 4.0)) * (1 << 30)) for r in range(4)]
    bloques.append(formatear_arreglo("int32_t", "TAB_POW2_FRAC_Q30", pow2_frac, 4))

    # 2. Estéreo M/S e Intensidad (Q26)
    Q26 = 1 << 26
    inv_sqrt2 = redondear_entero((1.0 / math.sqrt(2.0)) * Q26)
    bloques.append(f"static const int32_t CONST_INV_SQRT2_Q26 = {inv_sqrt2};")

    is_kl = []
    is_kr = []
    for pos in range(7):
        t = math.tan(pos * math.pi / 12.0)
        is_kl.append(redondear_entero((t / (1.0 + t)) * Q26))
        is_kr.append(redondear_entero((1.0 / (1.0 + t)) * Q26))
    bloques.append(formatear_arreglo("int32_t", "TAB_IS_KL_Q26", is_kl, 7))
    bloques.append(formatear_arreglo("int32_t", "TAB_IS_KR_Q26", is_kr, 7))

    # 3. Mariposas antialias (ISO/IEC 11172-3, Q26)
    ci = [-0.6, -0.535, -0.33, -0.185, -0.095, -0.041, -0.0142, -0.0037]
    aa_cs = [redondear_entero((1.0 / math.sqrt(1.0 + c * c)) * Q26) for c in ci]
    aa_ca = [redondear_entero((c / math.sqrt(1.0 + c * c)) * Q26) for c in ci]
    bloques.append(formatear_arreglo("int32_t", "TAB_AA_CS_Q26", aa_cs, 8))
    bloques.append(formatear_arreglo("int32_t", "TAB_AA_CA_Q26", aa_ca, 8))

    # 4. Cosenos de IMDCT larga (36 x 18) y corta (12 x 6) en Q26
    imdct36 = [
        [redondear_entero(math.cos(math.pi / 72.0 * (2 * i + 19) * (2 * k + 1)) * Q26) for k in range(18)]
        for i in range(36)
    ]
    imdct12 = [
        [redondear_entero(math.cos(math.pi / 24.0 * (2 * i + 7) * (2 * k + 1)) * Q26) for k in range(6)]
        for i in range(12)
    ]
    bloques.append(formatear_matriz("int32_t", "TAB_IMDCT36_COS_Q26", imdct36, 9))
    bloques.append(formatear_matriz("int32_t", "TAB_IMDCT12_COS_Q26", imdct12, 6))

    # 5. Ventanas IMDCT (0=normal, 1=inicio, 2=corta sin uso aquí, 3=fin) y corta (12) en Q26
    win_long = [[0] * 36 for _ in range(4)]
    for i in range(36):
        win_long[0][i] = redondear_entero(math.sin(math.pi / 36.0 * (i + 0.5)) * Q26)
    for i in range(18):
        win_long[1][i] = redondear_entero(math.sin(math.pi / 36.0 * (i + 0.5)) * Q26)
    for i in range(18, 24):
        win_long[1][i] = Q26
    for i in range(24, 30):
        win_long[1][i] = redondear_entero(math.sin(math.pi / 12.0 * (i - 18 + 0.5)) * Q26)
    for i in range(6, 12):
        win_long[3][i] = redondear_entero(math.sin(math.pi / 12.0 * (i - 6 + 0.5)) * Q26)
    for i in range(12, 18):
        win_long[3][i] = Q26
    for i in range(18, 36):
        win_long[3][i] = redondear_entero(math.sin(math.pi / 36.0 * (i + 0.5)) * Q26)
    win_short = [redondear_entero(math.sin(math.pi / 12.0 * (i + 0.5)) * Q26) for i in range(12)]

    bloques.append(formatear_matriz("int32_t", "TAB_WIN_LONG_Q26", win_long, 9))
    bloques.append(formatear_arreglo("int32_t", "TAB_WIN_SHORT_Q26", win_short, 6))

    # 6. Banco polifásico de síntesis: cosenos (64 x 32) y ventana prototipo D (512) en Q26
    synth_cos = [
        [redondear_entero(math.cos(math.pi / 64.0 * (16 + i) * (2 * k + 1)) * Q26) for k in range(32)]
        for i in range(64)
    ]
    D = disenar_prototipo_pqmf()
    synth_d = [redondear_entero(float(v) * Q26) for v in D]
    bloques.append(formatear_matriz("int32_t", "TAB_SYNTH_COS_Q26", synth_cos, 8))
    bloques.append(formatear_arreglo("int32_t", "TAB_SYNTH_D_Q26", synth_d, 8))

    # 7. Árboles de Huffman empaquetados en un solo arreglo plano de nodos int16_t [N][2]
    # Tablas 0..31: guardamos offset de raíz (-1 si vacía/sin uso) y linbits.
    nodos_todos: list[tuple[int, int]] = []
    raiz_tabla = [-1] * 32
    linbits_tabla = [
        0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0,
        1, 2, 3, 4, 6, 8, 10, 13,
        4, 5, 6, 7, 8, 9, 11, 13,
    ]
    for tid_str, hojas in sorted(huff_data["bigvalues"].items(), key=lambda kv: int(kv[0])):
        tid = int(tid_str)
        base = len(nodos_todos)
        arbol = construir_arbol_huffman(hojas, es_cuadrupla=False)
        for c0, c1 in arbol:
            n0 = (c0 + base) if c0 >= 0 else c0
            n1 = (c1 + base) if c1 >= 0 else c1
            nodos_todos.append((n0, n1))
        raiz_tabla[tid] = base

    # Tablas 17..23 comparten árbol 16; 25..31 comparten árbol 24
    for tid in range(17, 24):
        raiz_tabla[tid] = raiz_tabla[16]
    for tid in range(25, 32):
        raiz_tabla[tid] = raiz_tabla[24]

    # Tabla A (count1 == 0)
    raiz_tabla_a = len(nodos_todos)
    arbol_a = construir_arbol_huffman(huff_data["table_a"], es_cuadrupla=True)
    for c0, c1 in arbol_a:
        n0 = (c0 + raiz_tabla_a) if c0 >= 0 else c0
        n1 = (c1 + raiz_tabla_a) if c1 >= 0 else c1
        nodos_todos.append((n0, n1))

    bloques.append(formatear_arreglo("int16_t", "TAB_HUFF_RAIZ", raiz_tabla, 8))
    bloques.append(formatear_arreglo("uint8_t", "TAB_HUFF_LINBITS", linbits_tabla, 8))
    bloques.append(f"static const int16_t TAB_HUFF_RAIZ_A = {raiz_tabla_a};")

    lineas_nodos = [f"static const int16_t TAB_HUFF_NODOS[{len(nodos_todos)}][2] = {{"]
    for i in range(0, len(nodos_todos), 6):
        trozo = ", ".join(f"{{{c0},{c1}}}" for c0, c1 in nodos_todos[i : i + 6])
        lineas_nodos.append(f"    {trozo},")
    lineas_nodos.append("};")
    bloques.append("\n".join(lineas_nodos))

    return "\n\n".join(bloques)


def main() -> None:
    carpeta = Path(__file__).resolve().parent
    ruta_huff = carpeta / "tablas_huffman.json"
    ruta_c = carpeta / "hzdec.c"
    if not ruta_huff.is_file():
        raise FileNotFoundError(f"Falta {ruta_huff}. Ejecuta primero calibrar_huffman.py.")
    if not ruta_c.is_file():
        raise FileNotFoundError(f"Falta {ruta_c}.")

    codigo_tablas = generar_codigo_tablas(ruta_huff)
    texto = ruta_c.read_text(encoding="utf-8")
    i0 = texto.index(MARCA_INICIO)
    i1 = texto.index(MARCA_FIN)
    nuevo = (
        texto[: i0 + len(MARCA_INICIO)]
        + "\n"
        + codigo_tablas
        + "\n"
        + texto[i1:]
    )
    ruta_c.write_text(nuevo, encoding="utf-8")
    print(f"Tablas enteras generadas e insertadas en {ruta_c} ({len(nuevo)} bytes).")


if __name__ == "__main__":
    main()
