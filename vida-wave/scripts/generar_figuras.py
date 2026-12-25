#!/usr/bin/env python3
"""Genera las 5 figuras leyendo EXCLUSIVAMENTE evidencia/datos/*.csv.

Cada figura sale en PNG a 300 DPI y en PDF vectorial con fuentes TrueType.
Requiere matplotlib. SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "evidencia" / "datos"
FIGS = RAIZ / "evidencia" / "figuras"

plt.rcParams.update({
    "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
    "font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "legend.frameon": False,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left",
    "axes.linewidth": 0.7, "xtick.direction": "out", "ytick.direction": "out",
})
AZUL, NARANJA, VIOLETA, GRIS = "#2B6C9E", "#D9742B", "#7A6A9B", "#6B6B6B"
NOMBRE = {"sine_1k": "Seno 1 kHz", "chirp_audio": "Barrido", "seismic_PS": "Sísmica P/S",
          "detector_transient": "Detector", "audio_pcm_sintetico": "Audio sintético",
          "white_noise_16b": "Ruido blanco"}


def leer(n: str) -> list[dict[str, str]]:
    with (DATOS / n).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def guarda(fig: plt.Figure, nombre: str) -> None:
    FIGS.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGS / f"{nombre}.png", dpi=300, metadata={"Software": None})
    fig.savefig(FIGS / f"{nombre}.pdf", metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)
    print(f"  -> evidencia/figuras/{nombre}.png y .pdf")


def letra(ax: plt.Axes, s: str) -> None:
    ax.text(-0.02, 1.06, s, transform=ax.transAxes, fontsize=10, fontweight="bold", ha="right", va="bottom")


def fig0() -> None:
    """Reloj de 16 horas: cada número y su espejo, antes y después de la receta F_{3,1}."""
    t = [f for f in leer("ejemplo_4_bits.csv") if f["mapa"] == "F_{3,1}"]
    n = len(t)

    def lugar(v: int, r: float) -> tuple[float, float]:
        g = math.pi / 2 - (v + 0.5) * 2 * math.pi / n  # el 0 queda a la derecha de las doce
        return r * math.cos(g), r * math.sin(g)

    fig, ejes = plt.subplots(1, 2, figsize=(6.9, 3.35), layout="constrained")
    for ax, l, tit, cols in ((ejes[0], "a", "Antes: cada número y su espejo", ("h", "espejo")),
                             (ejes[1], "b", "Después de la receta: uno enfrente del otro", ("F", "F_espejo"))):
        ax.add_patch(plt.Circle((0, 0), 1, fill=False, ec="#C9C9C9", lw=1))
        dest = set()
        for f in t[:n // 2]:
            u, v = int(f[cols[0]]), int(f[cols[1]])
            fuerte = f["h"] == "5"
            (x1, y1), (x2, y2) = lugar(u, 1), lugar(v, 1)
            ax.plot([x1, x2], [y1, y2], color=NARANJA if fuerte else AZUL, lw=2.2 if fuerte else 0.9,
                    alpha=1 if fuerte else 0.55, zorder=3 if fuerte else 2, solid_capstyle="round")
            if fuerte:
                dest |= {u, v}
        for v in range(n):
            x, y = lugar(v, 1)
            ax.plot(x, y, "o", ms=6 if v in dest else 4, color=NARANJA if v in dest else AZUL, zorder=4)
            x, y = lugar(v, 1.17)
            ax.text(x, y, str(v), ha="center", va="center", fontsize=8, color="#9A4A12" if v in dest else "black",
                    fontweight="bold" if v in dest else "normal")
        ax.set_xlim(-1.35, 1.35)
        ax.set_ylim(-1.28, 1.28)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(tit, loc="center")
        letra(ax, l)
    guarda(fig, "fig0_reloj_espejo")


def fig1() -> None:
    t = [f for f in leer("test3_avalancha_negativo.csv") if f["canales"] == "2" and f["constante_c"] == "36+frame_id"]
    fig, ax = plt.subplots(figsize=(6.9, 3.2), layout="constrained")
    for y, f in enumerate(reversed(t)):
        a, b, c = float(f["bps_post"]), float(f["bps_pre"]), float(f["bps_total_supertrama_post"])
        ax.plot([a, b], [y, y], color="#C9C9C9", lw=1.4, zorder=1)
        ax.plot(a, y, "o", color=AZUL, ms=7, label="Rice y después F (carga útil)" if y == 0 else None)
        ax.plot(c, y, "o", mfc="white", mec=AZUL, ms=5.5,
                label="Rice y después F (con cabecera y canario)" if y == 0 else None)
        ax.plot(b, y, "s", color=NARANJA, ms=6.5, label="F antes de Rice (control negativo B)" if y == 0 else None)
        if f["tipo"] != "referencia":
            ax.text(b + 0.65, y, f"+{float(f['delta_bps']):.1f}", va="center", fontsize=7, color="#9A4A12")
    ax.axvline(16, color=GRIS, lw=0.9, ls=(0, (4, 3)), zorder=0)
    ax.text(15.85, len(t) - 0.45, "PCM sin comprimir (16)", ha="right", va="bottom", fontsize=7, color=GRIS)
    ax.set_yticks(range(len(t)), [NOMBRE[f["senal"]] for f in reversed(t)])
    ax.set_ylim(-0.6, len(t) - 0.05)
    ax.set_xlim(0, 20.5)
    ax.set_xticks(range(0, 21, 4))
    ax.set_xlabel("Bits por muestra (estéreo, 16 bits; menos es mejor)")
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#EEEEEE", lw=0.6)
    ax.set_axisbelow(True)
    fig.legend(loc="outside lower center", ncols=3, handletextpad=0.3, columnspacing=1.4)
    guarda(fig, "fig1_trampa_avalancha")


def fig2() -> None:
    t = leer("test5_benchmark_rendimiento.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(6.9, 3.0), layout="constrained", width_ratios=[1, 1.25])
    rutas = [("escalar", "Escalar", GRIS), ("gpr_swar", "GPR/SWAR", AZUL), ("avx2", "AVX2", NARANJA)]
    for i, (r, _, col) in enumerate(rutas):
        f = next(x for x in t if x["carga"] == "vida_f16_inv" and x["backend"] == r)
        v = float(f["ns_mediana"])
        a.bar(i, v, 0.62, color=col)
        a.errorbar(i, v, yerr=float(f["ns_iqr"]) / 2, color="black", lw=0.8, capsize=2)
        rel = "" if r == "escalar" else f"\n{float(f['razon_vs_escalar']):.1f}×"
        a.text(i, v + 0.35, f"{v:.2f} ns{rel}", ha="center", va="bottom", fontsize=7)
    a.set_xticks(range(3), [x[1] for x in rutas])
    a.set_ylim(0, 17.5)
    a.set_ylabel("ns por palabra de 16 bits")
    a.set_title("Inversa de F, lote de 4096 palabras")
    letra(a, "a")
    orden = ["audio_pcm_sintetico", "sine_1k", "chirp_audio", "seismic_PS", "detector_transient"]
    for y, s in enumerate(reversed(orden)):
        for carga, col, mk, nom in (("codec_encode", AZUL, "o", "Codificar"), ("codec_decode", NARANJA, "s", "Decodificar")):
            f = next(x for x in t if x["carga"] == carga and x["corpus"] == s)
            b.plot(float(f["rtf"]), y, mk, color=col, ms=6, label=nom if y == 0 else None)
    b.axvline(10, color=GRIS, lw=0.9, ls=(0, (4, 3)))
    b.text(11, 4.55, "umbral P5 (10×)", fontsize=7, color=GRIS, va="center")
    b.set_xscale("log")
    b.set_xlim(7, 1100)
    b.set_xticks([10, 20, 50, 100, 200, 500, 1000], ["10", "20", "50", "100", "200", "500", "1000"])
    b.minorticks_off()
    b.set_ylim(-0.5, 4.8)
    b.set_yticks(range(5), [NOMBRE[s] for s in reversed(orden)])
    b.tick_params(axis="y", length=0)
    b.grid(axis="both", color="#EEEEEE", lw=0.6)
    b.set_axisbelow(True)
    b.set_xlabel("Veces tiempo real (48 kHz estéreo; más es mejor)")
    b.set_title("Códec completo sin FPU ni SIMD")
    b.legend(loc="lower left", bbox_to_anchor=(0.12, 0.0), handletextpad=0.3)
    letra(b, "b")
    guarda(fig, "fig2_rendimiento_simd")


def fig3() -> None:
    d = leer("test4_bist_detalle.csv")
    fig = plt.figure(figsize=(6.9, 5.3), layout="constrained")
    sup, inf = fig.subfigures(2, 1, height_ratios=[1.0, 1.05])
    cm = matplotlib.colors.ListedColormap(["#F3F3F3", "#9CC3DE", AZUL])
    for i, (ax, m, tit) in enumerate(zip(sup.subplots(1, 3, sharey=True),
                                         ("dma_bit_flip", "dma_stuck_at_0", "dma_stuck_at_1"),
                                         ("Bit invertido", "Línea fija en 0", "Línea fija en 1"))):
        z = [[0] * 16 for _ in range(16)]
        for f in d:
            if f["modo"] == m:
                ok = f["detectado"] == "1"
                loc = ok and f["carril_reportado"] == f["carril"] and f["bit_reportado"] == f["bit"]
                z[int(f["carril"])][int(f["bit"])] = 2 if loc else int(ok)
        ax.pcolormesh(z, cmap=cm, vmin=0, vmax=2, edgecolors="white", lw=0.5)
        n = sum(v == 2 for r in z for v in r)
        ax.set_title(f"{tit}: {n}/256")
        ax.set_aspect("equal")
        ax.set_xticks([0.5, 5.5, 10.5, 15.5], ["0", "5", "10", "15"])
        ax.set_yticks([0.5, 5.5, 10.5, 15.5], ["0", "5", "10", "15"])
        ax.set_xlabel("Bit con falla")
        if i == 0:
            ax.set_ylabel("Carril con falla")
            letra(ax, "a")
    sup.legend(handles=[matplotlib.patches.Patch(color=AZUL, label="Detectada, con carril y bit exactos"),
                        matplotlib.patches.Patch(color="#9CC3DE", label="Solo detectada"),
                        matplotlib.patches.Patch(fc="#F3F3F3", ec="#BBBBBB", label="No detectada")],
               loc="outside lower center", ncols=3)
    b, c = inf.subplots(1, 2, width_ratios=[1.45, 1])
    modos = [("alu_x_bit_flip", "x: bit invertido"), ("alu_x_stuck_at_1", "x: fijo en 1"),
             ("alu_x_stuck_at_0", "x: fijo en 0"), ("alu_fx_bit_flip", "F(x): bit invertido")]
    z = [[0.0] * 16 for _ in modos]
    for f in d:
        for i, (m, _) in enumerate(modos):
            if f["modo"] == m:
                p = 100.0 * int(f["palabras_con_sindrome"]) / int(f["palabras_lote"])
                z[i][int(f["bit"])] = p
                if p == 0:
                    b.text(int(f["bit"]) + 0.5, i + 0.5, "C" if f["canario"] == "1" else "–", ha="center",
                           va="center", fontsize=8, fontweight="bold", color="black")
    im = b.pcolormesh(z, cmap="Blues", vmin=0, vmax=100, edgecolors="white", lw=0.8)
    b.invert_yaxis()
    b.set_yticks([i + 0.5 for i in range(4)], [m[1] for m in modos])
    b.set_xticks([i + 0.5 for i in (0, 5, 10, 15)], ["0", "5", "10", "15"])
    b.tick_params(axis="y", length=0)
    b.set_xlabel("Bit con falla (C: solo lo detecta el canario; –: sin efecto)")
    b.set_title("Fallas persistentes en la ALU")
    inf.colorbar(im, ax=b, shrink=0.8, label="% de palabras con síndrome", ticks=[0, 50, 100])
    letra(b, "b")
    e = leer("exploratorio_payload.csv")
    for y, f in enumerate(reversed(e)):
        n = int(f["bits_inyectados"])
        r = 100 * (int(f["rechazados_corrupt"]) + int(f["rechazados_bist"])) / n
        s = 100 * int(f["aceptados_con_error_silencioso"]) / n
        c.barh(y, r, 0.6, color="#B9CFDF", label="Trama rechazada" if y == 0 else None)
        c.barh(y, s, 0.6, left=r, color=NARANJA, hatch="////", ec="white", lw=0,
               label="Error silencioso" if y == 0 else None)
        c.text(103, y, f"{s:.0f} %", va="center", fontsize=7, color="#9A4A12")
    c.set_yticks(range(len(e)), [NOMBRE[f["senal"]] for f in reversed(e)])
    c.set_xlim(0, 122)
    c.set_xticks([0, 25, 50, 75, 100])
    c.tick_params(axis="y", length=0)
    c.set_xlabel("% de bits de la carga útil")
    c.set_title("Un bit invertido fuera del canario")
    c.legend(loc="upper center", bbox_to_anchor=(0.4, -0.27), ncols=2, handlelength=1.2, columnspacing=1.0)
    letra(c, "c")
    guarda(fig, "fig3_bist_mapa_fallas")


def fig4() -> None:
    tr = leer("test6_trayectorias.csv")
    es = leer("test6_estabilidad_q15_dither.csv")
    co = leer("test6_colapso.csv")
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(6.9, 2.9), layout="constrained", width_ratios=[1.25, 1, 1.15])
    for met, col, ls, nom in (("round_nearest", NARANJA, "--", "Al más cercano"), ("trunc_zero", AZUL, "-", "Hacia cero")):
        p = [(int(f["paso"]), int(f["x"])) for f in tr if int(f["paso"]) <= 80 and f["elemento"] == "P7_res998" and f["metodo"] == met]
        a.plot(*zip(*p), color=col, ls=ls, lw=1.5, label=nom)
    a.set_xlim(-2, 80)
    a.set_ylim(-20, 26)
    a.set_xlabel("Paso con entrada cero")
    a.set_ylabel("Salida del predictor (LSB)")
    a.set_title("P7, desde el estado (16, 16)")
    a.legend(loc="upper right", ncols=1, handlelength=2.2)
    letra(a, "a")
    pre = ["P4_leaky1", "P5_l1_ar4", "P6_res95", "P7_res998"]
    for y, p in enumerate(reversed(pre)):
        for parte, col, mk in (("P6a", AZUL, "o"), ("P6a_control_C1", NARANJA, "s")):
            f = next(x for x in es if x["parte"] == parte and x["elemento"] == p)
            b.plot(100 * int(f["limit_cycles"]) / int(f["estados"]), y, mk, color=col, ms=6)
    b.set_yticks(range(4), [p.split("_")[0] for p in reversed(pre)])
    b.set_ylim(-0.5, 3.5)
    b.set_xlim(-8, 108)
    b.set_xticks([0, 25, 50, 75, 100])
    b.grid(axis="both", color="#EEEEEE", lw=0.6)
    b.set_axisbelow(True)
    b.tick_params(axis="y", length=0)
    b.set_xlabel("% de estados en ciclo límite")
    b.set_title("Los 4 predictores estables")
    letra(b, "b")
    for m, col, ls, mk, nom in (("klimov_shamir", AZUL, "-", None, "Klimov–Shamir"),
                                ("g_{73,36}", VIOLETA, "-.", "^", "g, a = 73"), ("g_{3,1}", NARANJA, "--", "s", "g, a = 3")):
        p = [(int(f["paso"]), int(f["estados_vivos"])) for f in co if f["mapa"] == m]
        c.plot(*zip(*p), color=col, ls=ls, marker=mk, ms=3.5, lw=1.4, label=nom)
    c.set_yscale("log")
    c.set_ylim(0.7, 2e5)
    c.set_yticks([1, 100, 10000, 65536], ["1", "100", "10k", "65 536"])
    c.minorticks_off()
    c.set_xlim(-0.6, 16.6)
    c.set_xticks([0, 4, 8, 12, 16])
    c.set_xlabel("Iteraciones")
    c.set_ylabel("Estados distintos")
    c.set_title("Colapso de estados, k = 16")
    c.legend(loc="center right", bbox_to_anchor=(1.03, 0.62), handlelength=2.4)
    letra(c, "c")
    guarda(fig, "fig4_estabilidad_q15_2adico")


if __name__ == "__main__":
    fig0()
    fig1()
    fig2()
    fig3()
    fig4()
