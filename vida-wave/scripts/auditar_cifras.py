#!/usr/bin/env python3
"""Auditoría cruzada de cifras: manuscritos contra CSV y transcripción de Lean.

Solo lee. Sale con 0 si y solo si no hay discrepancias. Comprueba:
  1. Sello del prerregistro y presencia de los CSV obligatorios.
  2. Veredictos, conteos, detalle e informe de P1..P6 recalculados desde los CSV.
  3. MANUSCRITO-ZENODO.md y manuscrito_vida_wave.tex idénticos, carácter por
     carácter, a lo que producen los datos actuales.
  4. Ningún número suelto en la fuente: o es un enlace a un CSV, o está en
     scripts/constantes_declaradas.json con su motivo y, si nombra un archivo
     fuente, aparece literalmente en él.
Límite: comprueba coherencia, no autenticidad. No detecta datos falsificados en
los CSV crudos ni afirmaciones en palabras («noventa señales»), ni que dos
constantes declaradas se intercambien en la fuente.
  5. Todas las cifras enlazadas aparecen en el texto del PDF (si hay pdftotext).
  6. La tabla de resultados del README dice lo mismo que los CSV.
  7. El paper de cuatro páginas (VOL-20-VIDA-WAVE) cumple los puntos 3, 4 y 5.
SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import construir_manuscrito as M  # noqa: E402
import construir_paper as P  # noqa: E402
import evaluar_prerregistro as EV  # noqa: E402

OBLIGATORIOS = ("auditoria_kernel", "test1_exactitud", "test2_exhaustividad_biyeccion", "test3_avalancha_negativo",
                "test4_bist_fallas", "test5_benchmark_rendimiento", "test5_huella_memoria",
                "test6_estabilidad_q15_dither", "lean_verificacion", "evaluacion_prerregistro",
                "exploratorio_payload", "exploratorio_linea_fija", "exploratorio_factorial_F",
                "exploratorio_alu_persistente", "entorno", "compatibilidad_compiladores",
                "ejemplo_4_bits", "ejemplo_prediccion")
NUM = re.compile(r"(?<![\w.])\d+(?:\.\d+)*")  # también con la unidad pegada: 7ns, 900x


def main() -> int:
    mal: list[str] = []
    datos = RAIZ / "evidencia" / "datos"

    for n in OBLIGATORIOS:
        if not (datos / f"{n}.csv").is_file():
            mal.append(f"falta evidencia/datos/{n}.csv")
    h = hashlib.sha256((RAIZ / "evidencia/informes/PREDICCIONES-SELLADAS.md").read_bytes()).hexdigest()
    if h != EV.SELLO:
        mal.append("el prerregistro sellado fue alterado")
    if mal:
        print("\n".join(mal))
        print(f"AUDITORIA: discrepancias={len(mal)}")
        return 1

    # Veredictos, conteos, detalle e informe recalculados desde los datos crudos.
    for nombre, texto in EV.calcula().items():
        if (RAIZ / nombre).read_text(encoding="utf-8") != texto:
            mal.append(f"{nombre} no coincide con lo que dan los CSV crudos")

    fuente = (RAIZ / "paper" / "manuscrito.fuente.md").read_text(encoding="utf-8")
    try:
        enlaces = M.cifras(fuente)
        esperado = M.construye()
        fuente_p = P.FUENTE.read_text(encoding="utf-8")
        enlaces_p = M.cifras(fuente_p)
        esperado[P.SALIDA.name] = P.construye()
    except (OSError, KeyError, ValueError, AssertionError) as exc:
        mal.append(f"no se pudo recalcular el manuscrito: {type(exc).__name__}: {exc}")
        enlaces, esperado, enlaces_p, fuente_p = [], {}, [], ""
    for nombre, texto in esperado.items():
        real = (RAIZ / "paper" / nombre).read_text(encoding="utf-8")
        if real != texto:
            for k, (a, b) in enumerate(zip(real.splitlines(), texto.splitlines()), 1):
                if a != b:
                    j = next((x for x, (p, q) in enumerate(zip(a, b)) if p != q), min(len(a), len(b)))
                    mal.append(f"{nombre}:{k}: dice «{a[max(0, j - 25):j + 25]}», los datos dan «{b[max(0, j - 25):j + 25]}»")
            if len(real.splitlines()) != len(texto.splitlines()):
                mal.append(f"{nombre}: número de líneas distinto al generado")

    # Números sueltos en la fuente (fuera de enlaces, citas y nombres de figura).
    const = json.loads((RAIZ / "scripts" / "constantes_declaradas.json").read_text(encoding="utf-8"))
    suelto = re.sub(r"\[@[\w; @]+\]|(?<=\])\(\w+\)$", " ", M.ENLACE.sub(" ", fuente), flags=re.M)
    # Del paper solo cuenta el texto visible: sin estilos, etiquetas, citas, gráficas ni ORCID.
    visible = re.sub(r"(?s)<style>.*?</style>|<title>.*?</title>|\[@[\w; @]+\]|%%[\w:]+%%|<[^>]+>|\d{4}-\d{4}-\d{4}-\d{3}[\dX]", " ",
                     M.ENLACE.sub(" ", fuente_p))
    suelto += "\n" + re.sub(r"&\w+;", " ", visible)
    vistos = set()
    for ln in suelto.splitlines():
        for t in NUM.findall(re.sub(r"^\d+\. ", "", ln)):
            vistos.add(t)
            if t not in const:
                mal.append(f"número sin origen declarado: {t} en «{ln.strip()[:70]}»")
    for t, c in const.items():
        if t not in vistos:
            mal.append(f"constante declarada que ya no se usa: {t}")
        if c.get("fuente") and not re.search(rf"(?<![\d.]){re.escape(t)}(?![\d.]\d|\d)",
                                             (RAIZ / c["fuente"]).read_text(encoding="utf-8")):
            mal.append(f"la constante {t} no aparece en {c['fuente']}")

    # README: las cifras de su tabla llevan el enlace en un comentario invisible.
    leeme = (RAIZ / "README.md").read_text(encoding="utf-8")
    cifras_leeme = re.findall(r"(?m)^cifra (.+?) = (.+)$", leeme)
    if not cifras_leeme:
        mal.append("README.md no declara de dónde salen sus cifras")
    for dice, enlace in cifras_leeme:
        real = M.valor(enlace)
        if dice != real or not re.search(rf"\|\s*{re.escape(dice)}\s*\|", leeme):
            mal.append(f"README.md dice {dice} y los datos dan {real} ({enlace})")

    en_pdf = "omitida (no hay pdftotext)"
    for pdf, enl in ((RAIZ / "paper" / "manuscrito_vida_wave.pdf", enlaces), (P.SALIDA.with_suffix(".pdf"), enlaces_p)):
        if shutil.which("pdftotext") and pdf.is_file():
            txt = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, encoding="utf-8").stdout
            faltan = sorted({v for e, v in enl if re.fullmatch(r"[+-]?\d+(\.\d+)?", v)
                             and not re.search(rf"(?<![\d.]){re.escape(v.lstrip('+'))}(?![\d]|\.\d)", txt)})
            mal += [f"la cifra {v} no aparece en {pdf.name}" for v in faltan]
            en_pdf = "hecha"

    for x in mal[:40]:
        print("  " + x)
    print(f"Enlaces a datos recalculados: {len(enlaces) + len(enlaces_p) + len(cifras_leeme)}. Constantes declaradas: {len(const)}. Revisión del PDF: {en_pdf}.")
    print(f"AUDITORIA: discrepancias={len(mal)}")
    return 1 if mal else 0


if __name__ == "__main__":
    raise SystemExit(main())
