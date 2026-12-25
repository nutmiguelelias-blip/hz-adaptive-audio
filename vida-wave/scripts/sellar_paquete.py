#!/usr/bin/env python3
"""Genera MANIFEST.sha256 con todos los entregables del paquete.

Excluye compilados, cachés, auxiliares de LaTeX y el propio manifiesto.
Verificación: cd vida-wave && sha256sum -c MANIFEST.sha256
SPDX-License-Identifier: Apache-2.0
"""
import hashlib
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FUERA = re.compile(r"(^|/)(build|\.lake|__pycache__|\.git)/|\.(aux|log|bbl|blg|fls|fdb_latexmk|out|toc|su|o|d|pyc)$"
                   r"|^MANIFEST\.sha256$")


def main() -> None:
    rutas = sorted(p.relative_to(RAIZ).as_posix() for p in RAIZ.rglob("*") if p.is_file())
    rutas = [r for r in rutas if not FUERA.search(r)]
    txt = "".join(f"{hashlib.sha256((RAIZ / r).read_bytes()).hexdigest()}  {r}\n" for r in rutas)
    (RAIZ / "MANIFEST.sha256").write_text(txt, encoding="utf-8", newline="\n")
    print(f"MANIFEST.sha256: {len(rutas)} archivos")


if __name__ == "__main__":
    main()
