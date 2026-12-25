#!/usr/bin/env python3
"""Construye paper/MANUSCRITO-ZENODO.md y .tex desde paper/manuscrito.fuente.md.

Cada cifra medida es un enlace {{agr:csv|col=val;col!=val|columna|formato}} a
una celda de evidencia/datos/. La columna puede ser una razón `a/b`.
Agregados: n, min, max, sum. Con --pdf compila además el PDF.
SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import csv
import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PAPEL = RAIZ / "paper"
ENLACE = re.compile(r"\{\{((?:(?!\{\{).)+?)\}\}(?!\})")
_cache: dict[str, list[dict[str, str]]] = {}


def filas(nombre: str) -> list[dict[str, str]]:
    if nombre not in _cache:
        with (RAIZ / "evidencia" / "datos" / f"{nombre}.csv").open(encoding="utf-8", newline="") as fh:
            _cache[nombre] = list(csv.DictReader(fh))
    return _cache[nombre]


def valor(expr: str) -> str:
    p = expr.split("|")
    if p[0] == "axiomas":
        txt = (RAIZ / "lean" / "AXIOMAS_VERIFICADOS.txt").read_text(encoding="utf-8")
        ls = [x for x in txt.splitlines() if x.startswith(f"'{p[1]}' ")]
        if len(ls) != 1:
            raise ValueError(f"{expr}: {len(ls)} líneas de axiomas")
        return ls[0]
    m = re.match(r"(?:(n|min|max|sum):)?(\w+)$", p[0])
    if not m:
        raise ValueError(f"enlace mal formado: {expr}")
    agr, csvn = m.groups()
    sel = filas(csvn)
    for c in filter(None, p[1].split(";")):
        if "!=" in c:
            k, v = c.split("!=", 1)
            sel = [f for f in sel if f[k] != v]
        else:
            k, v = c.split("=", 1)
            sel = [f for f in sel if f[k] == v]
    if not sel or (agr is None and len(sel) != 1):
        raise ValueError(f"{expr}: {len(sel)} filas")
    fmt = p[3] if len(p) > 3 else ""

    def num(f: dict[str, str]) -> float:
        a, _, b = p[2].partition("/")
        return float(f[a]) / float(f[b]) if b else float(f[a])

    if agr is None and not fmt:
        return sel[0][p[2]]
    v = float(len(sel)) if agr == "n" else {None: lambda x: x[0], "min": min, "max": max, "sum": sum}[agr](
        [num(f) for f in sel])
    if fmt == "d":
        return str(int(v))
    if fmt == "pct0":
        return f"{100 * v:.0f} %"
    return format(v, fmt)


def cifras(txt: str) -> list[tuple[str, str]]:
    """Todos los enlaces de la fuente con su valor actual."""
    return [(m.group(1), valor(m.group(1))) for m in ENLACE.finditer(txt)]


def rellena(txt: str) -> str:
    return ENLACE.sub(lambda m: valor(m.group(1)), txt)


# ---------------------------------------------------------------- bibliografía
def biblio() -> dict[str, dict[str, str]]:
    txt = (PAPEL / "bibliografia.bib").read_text(encoding="utf-8")
    r = {}
    for m in re.finditer(r"@\w+\{(\w+),\n(.*?)\n\}", txt, re.S):
        r[m.group(1)] = {k: v.strip("{}") for k, v in re.findall(r"^\s*(\w+) = \{(.*)\},?$", m.group(2), re.M)}
    return r


def a_md(src: str) -> str:
    bib, orden = biblio(), []

    def cita(m: re.Match[str]) -> str:
        ks = [k.strip().lstrip("@") for k in m.group(1).split(";")]
        for k in ks:
            if k not in bib:
                raise ValueError(f"cita sin entrada: {k}")
            if k not in orden:
                orden.append(k)
        return "[" + ", ".join(str(orden.index(k) + 1) for k in ks) + "]"

    out = re.sub(r"\[(@[\w; @]+)\]", cita, src)
    n = [0, 0]

    def fig(m: re.Match[str]) -> str:
        n[0] += 1
        return f"![Figura {n[0]}](../evidencia/figuras/{m.group(2)}.png)\n\n*Figura {n[0]}. {m.group(1)}*"

    def tab(m: re.Match[str]) -> str:
        n[1] += 1
        return f"*Tabla {n[1]}. {m.group(1)}*"

    out = re.sub(r"(?m)^!\[(.+)\]\((\w+)\)$", fig, out)
    out = re.sub(r"(?m)^Tabla(?: fija)?: (.+)$", tab, out)
    refs = ["", "## Referencias", ""]
    for i, k in enumerate(orden, 1):
        b = bib[k]
        donde = b.get("journal") or b.get("booktitle") or b.get("howpublished") or b.get("institution") or ""
        vol = "".join([f" {b['volume']}" if "volume" in b else "",
                       f"({b['number']})" if "number" in b and "volume" in b else "",
                       f", {b['pages'].replace('--', '-')}" if "pages" in b else ""])
        if "number" in b and "volume" not in b:  # informe numerado, como «RFC 9639»
            donde = f"{b.get('type', 'N.º')} {b['number']}, {donde}"
        aut = re.sub(r"[{}]", "", b["author"]).replace(" and ", "; ")
        tit = re.sub(r"\\([&_])", r"\1", b["title"])  # en LaTeX van escapados
        refs.append(f"{i}. {aut} ({b['year']}). {tit}.{f' {donde}{vol}.' if donde else ''} "
                    f"<{b['url']}>. " + re.sub(r"\\url\{[^}]*\}\. ", "", b["note"]))
    return ("<!-- Generado por scripts/construir_manuscrito.py desde paper/manuscrito.fuente.md. No editar a mano. -->\n\n"
            + out.rstrip() + "\n" + "\n".join(refs) + "\n")


# ---------------------------------------------------------------------- LaTeX
PRE = r"""% Generado por scripts/construir_manuscrito.py desde paper/manuscrito.fuente.md. No editar a mano.
\documentclass[11pt,a4paper]{article}
\usepackage{cmap}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{textcomp}
\usepackage[english,spanish,es-tabla,es-nodecimaldot,es-noquoting,es-noshorthands]{babel}
\usepackage[margin=2.4cm]{geometry}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\graphicspath{{../evidencia/figuras/}{evidencia/figuras/}}
\usepackage{booktabs,array,float}
\usepackage{xcolor}
\definecolor{cajafondo}{HTML}{E8F3F3}
\usepackage{upquote}
\usepackage{microtype}
\usepackage{xurl}
\usepackage[hidelinks]{hyperref}
\hypersetup{pdftitle={VIDA-Wave v1.0.0},pdfauthor={Miguel Elías Flores}}
\setlength{\belowcaptionskip}{4pt}
\renewcommand{\topfraction}{0.9}
\renewcommand{\bottomfraction}{0.8}
\renewcommand{\textfraction}{0.07}
\renewcommand{\floatpagefraction}{0.85}
\setcounter{topnumber}{3}
\setcounter{totalnumber}{5}
\setlength{\parskip}{0.45em}
\setlength{\parindent}{0pt}
\setlength{\emergencystretch}{3em}
% Recuadro «En pocas palabras»: líneas que empiezan con «> » en la fuente.
\newcommand{\encorto}[1]{\par\addvspace{0.3em}\noindent\begingroup\setlength{\fboxsep}{7pt}%
\colorbox{cajafondo}{\parbox{\dimexpr\linewidth-2\fboxsep\relax}{\setlength{\parskip}{0pt}#1}}\endgroup\par\addvspace{0.5em}}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}
\newcolumntype{R}[1]{>{\raggedleft\arraybackslash}p{#1}}
"""


def esc(s: str) -> str:
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"),
                 ("{", r"\{"), ("}", r"\}"), ("×", r"\texttimes{}")):
        s = s.replace(a, b) if a != "\\" else s
    return s


def linea(s: str) -> str:
    """Convierte Markdown en línea a LaTeX (código, math, negrita, cursiva, citas)."""
    out = []
    for t in re.split(r"(`[^`]+`|\$[^$]+\$|\[@[\w; @]+\]|\*\*.+?\*\*)", s):
        if not t:
            continue
        if t[0] == "`":
            c = esc(t[1:-1]).replace("/", r"/\allowbreak{}")
            if len(t) > 24:  # solo los nombres largos pueden partirse en un guion bajo
                c = c.replace(r"\_", r"\_\allowbreak{}")
            out.append(r"\texttt{" + c + "}")
        elif t[0] == "$":
            out.append(t)
        elif t.startswith("[@"):
            out.append(r"\cite{" + ",".join(k.strip().lstrip("@") for k in t[1:-1].split(";")) + "}")
        elif t.startswith("**"):
            out.append(r"\textbf{" + linea(t[2:-2]) + "}")
        else:
            out.append(esc(t))
    return "".join(out)


def tabla(ls: list[str], pie: str, sitio: str) -> str:
    celdas = [[c.strip() for c in re.split(r"(?<!\\)\|", x.strip().strip("|"))] for x in ls]
    cab, alin, cuerpo = celdas[0], celdas[1], celdas[2:]
    # Ancho de cada columna proporcional a su contenido, con el total de la caja.
    def visible(c: str) -> str:
        return re.sub(r"[`$*\\{}]", "", c)
    largo = []
    for j in range(len(cab)):
        palabra = max(len(w) for r in celdas[:1] + cuerpo for w in visible(r[j]).split() or [""])
        total = max(len(visible(r[j])) for r in cuerpo)
        largo.append(max(palabra + 1, min(total, 34), 5))
    tot = sum(largo)
    esp = "".join(("R" if a.endswith(":") and not a.startswith(":") else "L")
                  + r"{\dimexpr " + f"{(0.99 * w / tot):.3f}" + r"\linewidth-2\tabcolsep\relax}" for a, w in zip(alin, largo))
    f = [" & ".join(linea(c) for c in r) + r" \\" for r in cuerpo]
    return "\n".join([rf"\begin{{table}}[{sitio}]", r"\centering\footnotesize", r"\setlength{\tabcolsep}{3pt}",
                      r"\caption{" + linea(pie) + "}", r"\begin{tabular}{@{}" + esp + "@{}}", r"\toprule",
                      " & ".join(linea(c) for c in cab) + r" \\", r"\midrule", *f, r"\bottomrule",
                      r"\end{tabular}", r"\end{table}"])


def a_tex(src: str) -> str:
    ls = src.split("\n")
    titulo = ls[0][2:]
    aut = re.match(r"\*\*(.+?)\*\* \((.+)\)", ls[2])
    assert aut
    out = [PRE + r"\title{" + linea(titulo) + "}", r"\author{" + aut.group(1) + r"\\ \small " + aut.group(2) + "}",
           r"\date{" + linea(ls[4]) + "}", r"\begin{document}", r"\maketitle"]
    i, ingles = 5, False
    while i < len(ls):
        s = ls[i]
        if not s.strip():
            out.append("")
        elif s.startswith("```"):
            j = ls.index("```", i + 1)
            # Una línea de axiomas por renglón; se parte tras «depends on axioms:».
            cod = [x.replace(" depends on axioms: ", "\n    depends on axioms: ") for x in ls[i + 1:j]]
            out += [r"{\small", r"\begin{verbatim}", *cod, r"\end{verbatim}", "}"]
            i = j
        elif s.startswith("## ") or s.startswith("### "):
            t = s.lstrip("#").strip()
            if ingles:
                out.append(r"\end{otherlanguage}")
                ingles = False
            if t in ("Resumen", "Abstract"):
                out.append(r"\section*{" + t + "}")
                if t == "Abstract":
                    out.append(r"\begin{otherlanguage}{english}")
                    ingles = True
            else:
                out.append((r"\subsection{" if s.startswith("###") else r"\section{") + linea(t) + "}")
        elif s.startswith("|"):
            j = i
            while j < len(ls) and ls[j].startswith("|"):
                j += 1
            k = j
            while not ls[k].strip():
                k += 1
            m = re.match(r"Tabla( fija)?: (.+)$", ls[k])  # «fija» la deja justo ahí
            if not m:
                raise ValueError(f"tabla sin pie cerca de: {s[:60]}")
            out.append(tabla(ls[i:j], m.group(2), "H" if m.group(1) else "htbp"))
            i = k
        elif s.startswith("!["):
            m = re.match(r"!\[(.+)\]\((\w+)\)$", s)
            assert m
            sitio = "H" if m.group(2).startswith("fig0") else "htbp"  # el ejemplo va junto a su texto
            out += [rf"\begin{{figure}}[{sitio}]", r"\centering",
                    r"\includegraphics[width=\linewidth]{" + m.group(2) + ".pdf}",
                    r"\caption{" + linea(m.group(1)) + "}", r"\end{figure}"]
        elif s.startswith("> "):
            out.append(r"\encorto{" + linea(s[2:]) + "}")
        elif re.match(r"(- |\d+\. )", s):
            env = "itemize" if s.startswith("- ") else "enumerate"
            out.append(rf"\begin{{{env}}}")
            while i < len(ls) and re.match(r"(- |\d+\. )", ls[i]):
                out.append(r"\item " + linea(re.sub(r"^(- |\d+\. )", "", ls[i])))
                i += 1
            out.append(rf"\end{{{env}}}")
            continue
        else:
            out.append(linea(s))
        i += 1
    out += [r"\bibliographystyle{unsrt}", r"{\small", r"\bibliography{bibliografia}", "}", r"\end{document}", ""]
    return "\n".join(out)


def construye() -> dict[str, str]:
    src = rellena((PAPEL / "manuscrito.fuente.md").read_text(encoding="utf-8"))
    if "{{" in src:
        raise ValueError("quedó un enlace sin resolver: " + src[src.index("{{"):][:80])
    return {"MANUSCRITO-ZENODO.md": a_md(src), "manuscrito_vida_wave.tex": a_tex(src)}


def main() -> int:
    for n, t in construye().items():
        (PAPEL / n).write_text(t, encoding="utf-8", newline="\n")
        print(f"  -> paper/{n} ({len(t)} caracteres)")
    if "--pdf" in sys.argv[1:]:
        # Se compila desde vida-wave/ y no desde paper/: así funciona también con
        # instalaciones de TeX que no permiten leer archivos fuera de la carpeta actual.
        env = {**os.environ, "BIBINPUTS": f"paper{os.pathsep}", "SOURCE_DATE_EPOCH": "1798156800",
               "FORCE_SOURCE_DATE": "1"}
        tex = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory=paper",
               "paper/manuscrito_vida_wave.tex"]
        for cmd in (tex, ["bibtex", "paper/manuscrito_vida_wave"], tex, tex, tex):
            p = subprocess.run(cmd, cwd=RAIZ, env=env, capture_output=True, text=True, errors="replace")
            if p.returncode:
                break
        log = (PAPEL / "manuscrito_vida_wave.log").read_text(encoding="latin-1") if p.returncode == 0 else p.stdout[-3000:]
        mal = [x for x in log.splitlines() if re.search(r"undefined|multiply defined|^! |Missing character", x)]
        if p.returncode or mal:
            print("ERROR de LaTeX:", *mal, "" if p.returncode == 0 else log, sep="\n", file=sys.stderr)
            return 1
        anchas = [x for x in log.splitlines() if x.startswith("Overfull \\hbox")]
        print(f"  -> paper/manuscrito_vida_wave.pdf (0 errores, 0 citas sin resolver, {len(anchas)} cajas anchas)")
        for x in anchas:
            print("     ", x)
        for ext in ("aux", "log", "out", "bbl", "blg"):
            (PAPEL / f"manuscrito_vida_wave.{ext}").unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
