#!/usr/bin/env python3
"""Construye el paper de cuatro páginas del Volumen 20 desde paper/paper_vol20.fuente.html.

Usa los mismos enlaces {{csv|filtro|columna|formato}} y la misma bibliografía que
el manuscrito. `[@clave]` numera las citas por orden de aparición, `%%figura:x%%`
dibuja una gráfica desde los CSV y `%%referencias%%` pone la lista citada.
Con --pdf imprime con Chrome o Chromium (variable CHROME para indicar otro).
SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import html
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import construir_manuscrito as M  # noqa: E402

FUENTE = M.PAPEL / "paper_vol20.fuente.html"
SALIDA = M.PAPEL / "VOL-20-VIDA-WAVE.html"
AZUL, NARANJA, GRIS, ROJO = "#2B6C9E", "#D9742B", "#5F6B76", "#B3261E"
SENALES = {"sine_1k": "1 kHz sine", "chirp_audio": "Sweep", "seismic_PS": "Seismic P/S",
           "detector_transient": "Detector", "audio_pcm_sintetico": "Synthetic audio"}


def texto(x: float, y: float, s: str, ancla: str = "middle", **k: str) -> str:
    extra = "".join(f' {a.replace("_", "-")}="{v}"' for a, v in k.items())
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancla}"{extra}>{html.escape(s)}</text>'


def lienzo(w: int, h: int, titulo: str, partes: list[str]) -> str:
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(titulo)}">{"".join(partes)}</svg>'


def muestras() -> str:
    """Ocho muestras y el fallo de cada adivinanza."""
    f = M.filas("ejemplo_prediccion")
    v = [int(x["muestra"]) for x in f]
    xs = [16 + 37 * i for i in range(len(v))]
    ys = [58 - 7 * (a - min(v)) for a in v]
    r = [f'<polyline points="{" ".join(f"{x},{y}" for x, y in zip(xs, ys))}" fill="none" stroke="#B8CBDA" stroke-width="1.6"/>']
    for i, (x, y) in enumerate(zip(xs, ys)):
        r.append(f'<circle cx="{x}" cy="{y}" r="3.8" fill="{AZUL}"/>')
        if i:
            e = int(f[i]["fallo"])
            r.append(texto((x + xs[i - 1]) / 2, 80, f"{e:+d}" if e else "0", fill="#9A4A12", font_weight="700"))
    return lienzo(292, 86, "Ocho muestras y sus fallos", r)


def relojes() -> str:
    """El reloj antes y después de la receta: la imagen del Teorema 2."""
    t = [f for f in M.filas("ejemplo_4_bits") if f["mapa"] == "F_{3,1}"]
    n, radio, out = len(t), 62, []

    def lugar(cx: float, v: int, rad: float) -> tuple[float, float]:
        g = math.pi / 2 - (v + 0.5) * 2 * math.pi / n  # el 0 queda a la derecha de las doce
        return cx + rad * math.cos(g), 98 - rad * math.sin(g)

    for cx, tit, a, b in ((88, "Antes", "h", "espejo"), (272, "Después de la receta", "F", "F_espejo")):
        out.append(texto(cx, 10, tit, font_weight="700", fill="#14213D"))
        out.append(f'<circle cx="{cx}" cy="98" r="{radio}" fill="none" stroke="#C9D3DB" stroke-width="1.2"/>')
        lineas: list[tuple[bool, str]] = []
        dest: set[int] = set()
        for f in t[:n // 2]:
            u, v = int(f[a]), int(f[b])
            fuerte = f["h"] == "5"
            (x1, y1), (x2, y2) = lugar(cx, u, radio), lugar(cx, v, radio)
            lineas.append((fuerte, f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                                   f'stroke="{NARANJA if fuerte else AZUL}" stroke-width="{3 if fuerte else 1.1}" '
                                   f'stroke-linecap="round" opacity="{1 if fuerte else .55}"/>'))
            if fuerte:
                dest |= {u, v}
        out += [s for _, s in sorted(lineas, key=lambda q: q[0])]
        for v in range(n):
            x, y = lugar(cx, v, radio)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4 if v in dest else 2.4}" fill="{NARANJA if v in dest else AZUL}"/>')
            x, y = lugar(cx, v, radio + 12)
            out.append(texto(x, y + 3.3, str(v), font_weight="800" if v in dest else "400",
                             fill="#9A4A12" if v in dest else "#22303C"))
    out.append(f'<path d="M171 98 h17 m-5.5 -5 l5.5 5 l-5.5 5" fill="none" stroke="{GRIS}" stroke-width="1.8" '
               'stroke-linecap="round" stroke-linejoin="round"/>')
    return lienzo(360, 180, "Un reloj de dieciséis horas antes y después de la receta", out)


def orden() -> str:
    """Bits por muestra con F después o antes del codificador entrópico."""
    t = [f for f in M.filas("test3_avalancha_negativo")
         if f["canales"] == "2" and f["constante_c"] == "36+frame_id" and f["senal"] in SENALES]
    x0, esc, r = 84, 12.4, []
    fondo = 14 + 21 * len(t)
    for v in range(0, 21, 4):
        r.append(f'<line x1="{x0 + v * esc:.1f}" y1="4" x2="{x0 + v * esc:.1f}" y2="{fondo}" stroke="#E7ECF0"/>')
        r.append(texto(x0 + v * esc, fondo + 11, str(v), fill=GRIS))
    r.append(f'<line x1="{x0 + 16 * esc:.1f}" y1="4" x2="{x0 + 16 * esc:.1f}" y2="{fondo}" stroke="{GRIS}" stroke-dasharray="4 3"/>')
    for i, f in enumerate(t):
        y, a, b = 16 + 21 * i, x0 + float(f["bps_post"]) * esc, x0 + float(f["bps_pre"]) * esc
        r.append(texto(x0 - 8, y + 3.2, SENALES[f["senal"]], "end"))
        r.append(f'<line x1="{a:.1f}" y1="{y}" x2="{b:.1f}" y2="{y}" stroke="#C9D3DB" stroke-width="2"/>')
        r.append(f'<circle cx="{a:.1f}" cy="{y}" r="4.4" fill="{AZUL}"/>'
                 f'<rect x="{b - 4:.1f}" y="{y - 4}" width="8" height="8" fill="{NARANJA}"/>')
        r.append(texto(a - 8, y + 3.2, f"{float(f['bps_post']):.1f}", "end", fill="#1F4E73", font_weight="700"))
        r.append(texto(b + 8, y + 3.2, f"{float(f['bps_pre']):.1f}", "start", fill="#9A4A12", font_weight="700"))
    r.append(texto(x0 + 10 * esc, fondo + 24, "bits per sample, less is better", fill=GRIS))
    return lienzo(350, fondo + 28, "Bits per sample with the mixing step after or before the entropy coder", r)


def silencio() -> str:
    """Qué parte de los bits dañados de la carga útil se acepta sin aviso."""
    t = M.filas("exploratorio_payload")
    x0, w, r = 84, 212, []
    for i, f in enumerate(t):
        y = 4 + 23 * i
        p = float(f["aceptados_con_error_silencioso"]) / float(f["bits_inyectados"])
        r.append(texto(x0 - 8, y + 10.5, SENALES[f["senal"]], "end"))
        r.append(f'<rect x="{x0}" y="{y}" width="{w}" height="14" fill="#C7D7E3"/>')
        r.append(f'<rect x="{x0 + w * (1 - p):.1f}" y="{y}" width="{w * p:.1f}" height="14" fill="{ROJO}"/>')
        r.append(texto(x0 + w + 7, y + 10.8, f"{100 * p:.0f} %", "start", fill=ROJO, font_weight="800"))
    return lienzo(350, 23 * len(t) + 2, "Share of damaged payload bits accepted without warning", r)


FIGURAS = {"muestras": muestras, "relojes": relojes, "orden": orden, "silencio": silencio}


def referencias(citadas: list[str], bib: dict[str, dict[str, str]]) -> str:
    out = []
    for i, k in enumerate(citadas, 1):
        b = bib[k]
        aut = re.sub(r"[{}]", "", b["author"]).replace(" and ", "; ").replace("(usuario de GitHub)", "(GitHub user)")
        donde = b.get("journal") or b.get("booktitle") or b.get("howpublished") or b.get("institution") or ""
        vol = "".join([f" {b['volume']}" if "volume" in b else "",
                       f"({b['number']})" if "number" in b and "volume" in b else "",
                       f":{b['pages'].replace('--', '–')}" if "pages" in b else ""])
        if "number" in b and "volume" not in b:  # informe numerado, como «RFC 9639»
            donde = f"{b.get('type', 'No.')} {b['number']}, {donde}"
        tit = re.sub(r"\\([&_])", r"\1", b["title"])  # en el .bib van escapados para LaTeX
        cab = html.escape(f"{aut} ({b['year'].replace('s. f.', 'n.d.')}). {tit}. ")
        cab += f"<i>{html.escape(donde)}</i>{html.escape(vol)}. " if donde else ""
        u = b["url"]
        ver = "doi:" + u.removeprefix("https://doi.org/") if "//doi.org/" in u else u.removeprefix("https://")
        ver = ver if len(ver) < 58 else ver[:44] + "…"
        cerrada = "no abierto localmente" in b["note"] and "versión abierta" not in b["note"]
        nota = " <em>†</em>" if cerrada else ""
        out.append(f'<li id="ref-{i}">{cab}<a href="{html.escape(u)}">{html.escape(ver)}</a>{nota}</li>')
    return "<ol>" + "".join(out) + "</ol>"


def construye() -> str:
    s = M.rellena(FUENTE.read_text(encoding="utf-8"))
    if "{{" in s:
        raise ValueError("quedó un enlace sin resolver: " + s[s.index("{{"):][:80])
    bib, citadas = M.biblio(), []

    def cita(m: re.Match[str]) -> str:
        ks = [k.strip().lstrip("@") for k in m.group(1).split(";")]
        for k in ks:
            if k not in bib:
                raise ValueError(f"cita sin entrada: {k}")
            if k not in citadas:
                citadas.append(k)
        return "[" + ", ".join(f'<a class="cita" href="#ref-{citadas.index(k) + 1}">{citadas.index(k) + 1}</a>'
                               for k in ks) + "]"

    s = re.sub(r"\[(@[\w; @]+)\]", cita, s)
    s = re.sub(r"%%figura:(\w+)%%", lambda m: FIGURAS[m.group(1)](), s)
    s = s.replace("%%referencias%%", referencias(citadas, bib))
    return ("<!DOCTYPE html>\n<!-- Generado por scripts/construir_paper.py desde paper/paper_vol20.fuente.html. "
            "No editar a mano. -->\n" + s)


def chrome() -> str | None:
    for c in (os.environ.get("CHROME"), "google-chrome", "chromium", "chromium-browser", "chrome"):
        if c and (r := shutil.which(c)):
            return r
    return None


def main() -> int:
    SALIDA.write_text(construye(), encoding="utf-8", newline="\n")
    print(f"  -> paper/{SALIDA.name}")
    if "--pdf" in sys.argv[1:]:
        nav = chrome()
        if not nav:
            print("ERROR: no encuentro Chrome ni Chromium; indica la ruta con la variable CHROME", file=sys.stderr)
            return 1
        pdf = SALIDA.with_suffix(".pdf")
        with tempfile.TemporaryDirectory() as perfil:
            p = subprocess.run([nav, "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={perfil}",
                                "--font-render-hinting=none", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", SALIDA.as_uri()],
                               capture_output=True, text=True, errors="replace", timeout=180)
        if p.returncode or not pdf.is_file():
            print(p.stderr[-1500:], file=sys.stderr)
            return 1
        print(f"  -> paper/{pdf.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
