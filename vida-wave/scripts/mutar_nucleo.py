#!/usr/bin/env python3
"""Genera una copia del núcleo con ganchos de falla en la aritmética REAL.

Uso: mutar_nucleo.py src/vida_wave.c SALIDA.c
No reescribe el algoritmo: envuelve expresiones existentes de vida_f16_fwd,
vida_f16_inv y vida_f16_inv_batch_swar con macros VF_*. Aborta si el código
fuente no tiene exactamente las expresiones esperadas.
SPDX-License-Identifier: Apache-2.0
"""
import re
import sys
from pathlib import Path

CAB = """/* COPIA MUTADA PARA EL TEST 4. NO USAR. Generada por scripts/mutar_nucleo.py */
#include <stdint.h>
uint64_t vf_afin(uint64_t v);        /* resultado de a*x + c en la inversa */
uint64_t vf_afin_directa(uint64_t v);/* resultado de a*h + c en la directa */
uint64_t vf_x(uint64_t v);           /* registro x tras la cremallera */
uint64_t vf_fx(uint64_t v);          /* registro F(x) antes de comparar */
"""


def cuerpo(s: str, firma: str) -> tuple[int, int]:
    a = s.index(firma)
    a = s.index("{", a)
    return a, s.index("\n}\n", a)


def cambia(t: str, patron: str, nuevo: str, veces: int) -> str:
    t2, n = re.subn(patron, nuevo, t)
    if n != veces:
        raise SystemExit(f"ERROR: se esperaban {veces} apariciones de {patron!r} y hay {n}")
    return t2


def muta(s: str) -> str:
    a, b = cuerpo(s, "\nuint16_t vida_f16_fwd(")
    t = cambia(s[a:b], r"\(a \* hu \+ cu\)", "(uint32_t)vf_afin_directa(a * hu + cu)", 1)
    s = s[:a] + t + s[b:]

    a, b = cuerpo(s, "\nuint16_t vida_f16_inv(")
    t = cambia(s[a:b], r"\(a \* x \+ cu\)", "(uint32_t)vf_afin(a * x + cu)", 2)
    t = cambia(t, r"(\n    uint32_t fx   = )(.*);\n", r"\n    x = (uint32_t)vf_x(x);\1(uint32_t)vf_fx(\2);\n", 1)
    s = s[:a] + t + s[b:]

    a, b = cuerpo(s, "\nvoid vida_f16_inv_batch_swar(")
    t = cambia(s[a:b], r"\(a \* (x[0-3]) \+ c2\)", r"vf_afin(a * \1 + c2)", 8)
    t = cambia(t, r"\n        uint64_t d0 = ",
               "\n        x0 = vf_x(x0); x1 = vf_x(x1); x2 = vf_x(x2); x3 = vf_x(x3);\n        uint64_t d0 = ", 1)
    t = cambia(t, r"(uint64_t d[0-3] = )(.*) \^ (y[0-3]);", r"\1vf_fx(\2) ^ \3;", 4)
    return CAB + s[:a] + t + s[b:]


if __name__ == "__main__":
    out = Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(muta(Path(sys.argv[1]).read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
