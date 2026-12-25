#!/usr/bin/env python3
"""Evalúa P1..P6 literalmente contra los CSV crudos.

Lee EXCLUSIVAMENTE evidencia/datos/*.csv. Los umbrales están copiados de
PREDICCIONES-SELLADAS.md; este script comprueba antes la huella del sello y no
ofrece ninguna opción para cambiarlos. Un criterio sin datos cuenta como FALLA.
SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "evidencia" / "datos"
INFORMES = RAIZ / "evidencia" / "informes"
SELLO = "c2516007456b3bd49fa44c884011c6a2e5fb58117d8648c9c1121bd3bd7a4ae5"
TITULOS = {
    "P1": "Exactitud bit a bit multidominio y cero UB/ASan",
    "P2": "Exhaustividad en k=16 de F_{2c+1,c} y Control Negativo A",
    "P3": "Control Negativo B: la trampa de avalancha 2-ádica",
    "P4": "Doble BIST en línea sin señal de referencia",
    "P5": "Ventaja de throughput SWAR/AVX2 y huella acotada de kernel",
    "P6": "Ausencia de ciclos límite Q15 y sintetizador 2-ádico sin colapso",
}
CSVS = {
    "P1": "test1_exactitud.csv",
    "P2": "test2_exhaustividad_biyeccion.csv",
    "P3": "test3_avalancha_negativo.csv",
    "P4": "test4_bist_fallas.csv",
    "P5": "test5_benchmark_rendimiento.csv;auditoria_kernel.csv;test5_huella_memoria.csv",
    "P6": "test6_estabilidad_q15_dither.csv",
}


def leer(nombre: str) -> list[dict[str, str]]:
    with (DATOS / nombre).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def uno(filas: list[dict[str, str]], **cond: str) -> dict[str, str]:
    r = [f for f in filas if all(f[k] == v for k, v in cond.items())]
    if len(r) != 1:
        raise LookupError(f"se esperaba 1 fila para {cond}, hay {len(r)}")
    return r[0]


Crit = list[tuple[str, str, bool]]  # (criterio, observado, cumple)


def p1() -> Crit:
    t = leer(CSVS["P1"])
    ex = [f for f in t if f["caso"] == "exactitud"]
    clases = {"silence", "impulse_delta", "sine_pure", "chirp", "white_noise",
              "phase_opposition_extreme", "seismic_PS", "detector_transient"}
    pares = {(f["senal"], f["bits"], f["canales"], f["api"]) for f in ex}
    falta = [(s, b, c) for s in clases for b in ("16", "24", "32") for c in range(1, 17)
             if (s, b, str(c), "i32") not in pares]
    falta += [(s, "16", c) for s in clases for c in range(1, 17) if (s, "16", str(c), "i16") not in pares]
    mal = [f for f in ex if f["max_abs_error"] != "0" or f["mismatched_samples"] != "0" or f["bit_exact"] != "1"]
    opo = {b: "/".join(sorted({f["side_bits_max"] for f in ex if f["senal"] == "phase_opposition_extreme"
                               and f["canales"] != "1" and f["bits"] == b})) for b in ("16", "24", "32")}
    ctl = [f for f in t if f["caso"].startswith("control_")]
    ctl_ok = sum(int(f["control_correctos"]) for f in ctl)
    ctl_n = sum(int(f["control_casos"]) for f in ctl)
    san = [f for f in t if f["caso"].startswith("sanitizadores")]
    ub = sum(int(f["ubsan_alerts"]) for f in san)
    asan = sum(int(f["asan_alerts"]) for f in san)
    return [
        ("Cobertura completa (8 clases, 16/24/32 bits, 1..16 canales)",
         f"{len(ex)} configuraciones; faltantes={len(falta)}", not falta),
        ("max_abs_error == 0, mismatched == 0 y bit_exact == 1 en el 100 %",
         f"{len(ex) - len(mal)}/{len(ex)}", bool(ex) and not mal),
        ("Oposición extrema ejerce Side de 17/25/33 bits", f"{opo}",
         opo == {"16": "17", "24": "25", "32": "33"}),
        ("Binarios UBSan/ASan terminan en 0 sin alertas",
         f"{len(san)} binarios; ubsan={ub}; asan={asan}",
         {f["caso"] for f in san} == {"sanitizadores_suite", "sanitizadores_bist_mutante", "sanitizadores_unitarias"}
         and ub == 0 and asan == 0 and all(f["estados_no_ok"] == "0" for f in san)),
        ("Controles VIDA_ERR_NOSPC y VIDA_ERR_INVAL al 100 %", f"{ctl_ok}/{ctl_n}",
         ctl_n > 0 and ctl_ok == ctl_n and {f["caso"] for f in ctl} == {"control_nospc", "control_inval"}),
    ]


def p2() -> Crit:
    t = [f for f in leer(CSVS["P2"]) if f["registro"] == "prerregistrado"]
    out: Crit = []
    for m in ("F_{3,1}", "F_{73,36}"):
        f = uno(t, mapa=m)
        ok = (f["distinct_images"], f["collisions"], f["mirror_ok"], f["inv_exact"], f["alu_syndrome"],
              f["backend_discrepancies"], f["rutas"]) == ("65536", "0", "65536", "65536", "0", "0",
                                                           "escalar+swar+avx2")
        out.append((f"{m}, k=16: 0 colisiones, espejo e inversa 65536/65536, 0 síndrome, 0 discrepancias",
                    f"colisiones={f['collisions']}; espejo={f['mirror_ok']}; inversa={f['inv_exact']}; "
                    f"síndrome={f['alu_syndrome']}; discrepancias={f['backend_discrepancies']}; rutas={f['rutas']}", ok))
    esp = [("F_{5,0}", "3", {"collisions": "4", "testigo_ok": "1"}),
           ("F_{5,0}", "16", {"collisions": "16724", "distinct_images": "48812", "mirror_fail": "65536",
                              "testigo_ok": "1"}),
           ("F_{2,0}", "1", {"collisions": "1", "testigo_ok": "1"}),
           ("F_{2,0}", "15", {"collisions": "16384", "distinct_images": "16384"}),
           ("F_{2,0}", "16", {"collisions": "0", "mirror_fail": "65536", "zipper_fail": "32768",
                              "testigo_ok": "1"}),
           ("F_{4,0}", "16", {"collisions": "32768", "mirror_fail": "65536"})]
    for m, k, e in esp:
        f = uno(t, mapa=m, k=k)
        out.append((f"{m}, k={k}: " + ", ".join(f"{a}={b}" for a, b in e.items()),
                    ", ".join(f"{a}={f[a]}" for a in e), all(f[a] == b for a, b in e.items())))
    return out


def p3() -> Crit:
    t = leer(CSVS["P3"])
    out: Crit = []
    for s in ("sine_1k", "chirp_audio", "seismic_PS", "detector_transient"):
        fs = [f for f in t if f["senal"] == s]
        # Se exige en TODAS las variantes medidas (mono/estéreo, c fija/rotativa).
        d = min(float(f["delta_bps"]) for f in fs)
        p = min(float(f["bps_pre"]) for f in fs)
        ok = (d >= 2.0 and p >= 15.5 and all(int(f["muestras"]) >= 4096 for f in fs)
              and all(f["palabras_post"] == f["palabras_sin_F"] for f in fs)
              and all(f["max_abs_error_post"] == "0" and f["max_abs_error_pre"] == "0" for f in fs))
        out.append((f"{s}: delta >= +2.0 bps, bps_pre >= 15.5, palabras_post == palabras_sin_F, error 0",
                    f"peor delta={d:.4f}; peor bps_pre={p:.4f}; variantes={len(fs)}", ok))
    return out


def p4() -> Crit:
    t = leer(CSVS["P4"])
    s = uno(t, capa="control_sano")
    sanas = int(s["nota"].split("evaluaciones_sanas=")[1])
    out: Crit = [("Control sano: 0 falsos positivos (ok, máscara y síndrome) con al menos 1 evaluación",
                  f"{s['false_positives']} en {sanas}", s["false_positives"] == "0" and sanas > 0)]
    alu = [uno(t, modo=m) for m in ("alu_x_bit_flip", "alu_x_stuck_at_1", "alu_x_stuck_at_0", "alu_fx_bit_flip")]
    out.append(("ALU: 16 bits inyectados por modo sobre lotes de al menos 256 palabras",
                "; ".join(f"{f['injected']} x {f['palabras_lote']}" for f in alu),
                all(f["injected"] == "16" and int(f["palabras_lote"]) >= 256 for f in alu)))
    for m in ("dma_bit_flip", "dma_stuck_at_0", "dma_stuck_at_1"):
        f = uno(t, modo=m)
        out.append((f"{m}: detección, carril y bit 256/256",
                    f"{f['detected']}/{f['carril_exacto']}/{f['bit_exacto']} de {f['injected']}",
                    (f["injected"], f["detected"], f["carril_exacto"], f["bit_exacto"]) == ("256",) * 4))
    for m in ("alu_x_bit_flip", "alu_x_stuck_at_1"):
        f = uno(t, modo=m)
        out.append((f"{m}: 16/16 por síndrome", f"{f['detectado_sindrome']}/16", f["detectado_sindrome"] == "16"))
    f = uno(t, modo="alu_x_stuck_at_0")
    out.append(("alu_x_stuck_at_0: 15/15 en bits 1..15 y 15/16 en total",
                f"{f['bits_no_anclados_detectados']}/15; {f['detectado_sindrome']}/16",
                f["bits_no_anclados_detectados"] == "15" and f["detectado_sindrome"] == "15"))
    f = uno(t, modo="alu_fx_bit_flip")
    out.append(("alu_fx_bit_flip: 15/15 por síndrome (bits 0..14), 15/16 en total y 16/16 con el canario",
                f"{f['bits_no_anclados_detectados']}/15; {f['detectado_sindrome']}/16; {f['detectado_combinado']}/16",
                f["bits_no_anclados_detectados"] == "15" and f["detectado_sindrome"] == "15" and f["detectado_combinado"] == "16"))
    f = uno(t, capa="ley_diferencial_pre_F")
    out.append(("Ley diferencial pre-F: 16/16 bits", f"{f['detected']}/16", f["detected"] == "16"))
    return out


def p5() -> Crit:
    t = leer("test5_benchmark_rendimiento.csv")
    k = leer("auditoria_kernel.csv")
    h = {f["metrica"]: f["valor"] for f in leer("test5_huella_memoria.csv")}
    sw = uno(t, carga="vida_f16_inv", backend="gpr_swar")
    hay = any(f["carga"] == "vida_f16_inv" and f["backend"] == "avx2" for f in t)  # falta si el procesador no la tiene
    av = uno(t, carga="vida_f16_inv", backend="avx2") if hay else {}
    a, b, c = float(sw["razon_vs_escalar"]), *(float(av.get(x, "nan")) for x in ("razon_vs_escalar", "razon_vs_swar"))
    prot = all(uno(t, carga="vida_f16_inv", backend=r)["n_unidades"] == "4096"
               for r in ("escalar", "gpr_swar", *(("avx2",) if hay else ())))
    sin = "sin medir: el procesador no tiene AVX2"
    prot_t = bool(t) and all(int(f["calentamiento"]) >= 64 and int(f["repeticiones"]) >= 51 for f in t)
    en = [float(f["rtf"]) for f in t if f["carga"] == "codec_encode"]
    de = [float(f["rtf"]) for f in t if f["carga"] == "codec_decode"]
    base, avx = uno(k, objeto="vida_wave.o"), uno(k, objeto="vida_wave_avx2.o")
    return [
        ("Protocolo: >= 64 de calentamiento y >= 51 repeticiones en todas las cargas", f"{len(t)} filas", prot_t),
        ("Salidas idénticas bit a bit entre rutas antes de medir", f"{h['salidas_no_identicas']} distintas",
         h["salidas_no_identicas"] == "0"),
        ("SWAR/Escalar >= 1.5x en vida_f16_inv (N=4096, mediana)", f"{a:.3f}x", prot and a >= 1.5),
        ("AVX2/Escalar >= 4.0x", f"{b:.3f}x" if hay else sin, prot and b >= 4.0),
        ("AVX2/SWAR >= 1.5x", f"{c:.3f}x" if hay else sin, prot and c >= 1.5),
        ("RTF_encode >= 10x (peor corpus)", f"{min(en):.1f}x", min(en) >= 10.0),
        ("RTF_decode >= 10x (peor corpus)", f"{min(de):.1f}x", min(de) >= 10.0),
        ("0 instrucciones FPU/SIMD/x87 en vida_wave.o", base["fpu_simd_x87_insns"], base["fpu_simd_x87_insns"] == "0"),
        ("0 símbolos indefinidos en ambos objetos",
         f"{base['undefined_libc_symbols']} y {avx['undefined_libc_symbols']}",
         base["undefined_libc_symbols"] == "0" and avx["undefined_libc_symbols"] == "0"),
        ("alignof == 64, sizeof % 64 == 0, sizeof <= 65536",
         f"{h['alignof_ctx_bytes']}; {h['sizeof_ctx_mod_64']}; {h['sizeof_ctx_bytes']}",
         h["alignof_ctx_bytes"] == "64" and h["sizeof_ctx_mod_64"] == "0" and int(h["sizeof_ctx_bytes"]) <= 65536),
        ("Pila <= 512 B y estrictamente static en todas las funciones",
         f"máx {base['max_stack_bytes']} y {avx['max_stack_bytes']} B; "
         f"no static={base['funciones_no_static']}+{avx['funciones_no_static']}",
         all(int(f["max_stack_bytes"]) <= 512 and f["funciones_no_static"] == "0" for f in (base, avx))),
        ("Compilación estricta con 0 advertencias",
         f"{base['advertencias']} y {avx['advertencias']}", base["advertencias"] == "0" and avx["advertencias"] == "0"),
        ("AVX2 sin VIDA_FLAG_SIMD_SAVED retorna VIDA_ERR_SIMD_UNSAFE",
         f"{h['guarda_simd_fwd_retorno']} y {h['guarda_simd_inv_retorno']}",
         h["guarda_simd_fwd_retorno"] == h["guarda_simd_inv_retorno"] == h["VIDA_ERR_SIMD_UNSAFE"]),
    ]


def p6() -> Crit:
    t = leer(CSVS["P6"])
    out: Crit = []
    for e, n, nc in (("P4_leaky1", "133", "64"), ("P6_res95", "16647", "1088"),
                    ("P7_res998", "16647", "1088"), ("P5_l1_ar4", "93537", "32")):
        f, c = uno(t, parte="P6a", elemento=e), uno(t, parte="P6a_control_C1", elemento=e)
        out.append((f"{e}: 0/{n} ciclos con trunc_zero y C1 > 0",
                    f"{f['limit_cycles']}/{f['estados']}; C1={c['limit_cycles']}/{c['estados']}",
                    f["limit_cycles"] == "0" and f["estados"] == n and c["estados"] == nc
                    and int(c["limit_cycles"]) > 0))
    ks = [f for f in t if f["parte"] == "P6b_ciclo_k16"]
    out.append(("Klimov-Shamir k=16: ciclo 65536 y 0 colapsos", ", ".join(f["longitud_ciclo"] for f in ks),
                len(ks) == 3 and all(f["longitud_ciclo"] == "65536" and f["state_collapses"] == "0" for f in ks)))
    for n in ("65536", "262144"):
        f = uno(t, parte="P6b_tpdf", muestras=n)
        m, r, v = float(f["mean_lsb"]), float(f["r1"]), float(f["var_ratio"])
        out.append((f"TPDF N={f['muestras']}: 0 colapsos, |media|<0.05, |r1|<0.02, var en [0.95, 1.05]",
                    f"{f['state_collapses']}; {m}; {r}; {v}",
                    int(f["muestras"]) >= 65536 and f["state_collapses"] == "0" and abs(m) < 0.05
                    and abs(r) < 0.02 and 0.95 <= v <= 1.05))
    for e, p, x in (("g_{3,1}", "8", "21845"), ("g_{73,36}", "12", "63740")):
        f = uno(t, parte="P6b_control_C2", elemento=e)
        out.append((f"C2 {e}: colapsa a 1 punto fijo ({x}) en {p} pasos",
                    f"{f['puntos_finales']}; {f['pasos_colapso']}; {f['punto_fijo']}",
                    (f["puntos_finales"], f["pasos_colapso"], f["punto_fijo"]) == ("1", p, x)))
    return out


def calcula() -> dict[str, str]:
    """Evalúa y devuelve el contenido exacto de los tres archivos de salida."""
    import io
    det, res = [], []
    for pid, fn in (("P1", p1), ("P2", p2), ("P3", p3), ("P4", p4), ("P5", p5), ("P6", p6)):
        try:
            cr = fn()
        except (OSError, KeyError, LookupError, ValueError) as exc:
            cr = [("Datos disponibles", f"{type(exc).__name__}: {exc}", False)]
        ver = "CUMPLE" if cr and all(c[2] for c in cr) else "FALLA"
        res.append([pid, TITULOS[pid], ver, sum(c[2] for c in cr), len(cr), CSVS[pid]])
        det += [[pid, i, *c[:2], "CUMPLE" if c[2] else "FALLA"] for i, c in enumerate(cr, 1)]
    sal = {}
    for nom, cab, filas in (
        ("evidencia/datos/evaluacion_prerregistro.csv",
         ["prediccion", "titulo", "veredicto", "criterios_cumplidos", "criterios_totales", "csv_fuente"], res),
        ("evidencia/datos/evaluacion_prerregistro_detalle.csv",
         ["prediccion", "criterio_num", "criterio", "observado", "resultado"], det),
    ):
        fh = io.StringIO()
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(cab)
        w.writerows(filas)
        sal[nom] = fh.getvalue()
    L = ["# Evaluación literal del prerregistro `P1`–`P6`", "",
         "Generado por `scripts/evaluar_prerregistro.py` a partir de `evidencia/datos/*.csv`. No se edita a mano.", "",
         f"- Sello SHA-256 verificado antes de evaluar: `{SELLO}`",
         "- Regla: una predicción es `CUMPLE` solo si se cumplen todos sus criterios.", "",
         "| Predicción | Título | Veredicto | Criterios |", "| :-- | :-- | :-- | :-- |"]
    L += [f"| `{r[0]}` | {r[1]} | **{r[2]}** | {r[3]}/{r[4]} |" for r in res]
    for r in res:
        L += ["", f"## Detalle de {r[1]}", "", f"Datos: `{r[5]}`", "",
              "| Criterio sellado | Observado | Resultado |", "| :-- | :-- | :-- |"]
        L += [f"| {d[2]} | {d[3]} | {d[4]} |" for d in det if d[0] == r[0]]
    L += ["", "## Desviaciones y límites de esta evaluación", "",
          "- **Procesador distinto del registrado.** El documento sellado nombra un Haswell-EP con 4 vCPU. Estas",
          "  mediciones salieron del equipo descrito en `evidencia/datos/entorno.csv`. Los umbrales no cambiaron.",
          "- **El sello no prueba por sí solo el orden temporal.** El prerregistro y el código entraron juntos al",
          "  historial público de git, sin marca de tiempo de un tercero. El orden es una declaración del autor.",
          "- **La prueba unitaria ya medía parte de esto.** `tests/test_kernel_unit.c`, anterior a esta fase, comprobaba",
          "  varias de las mismas cantidades, así que estos resultados confirman y no sorprenden.", ""]
    sal["evidencia/informes/EVALUACION-PRERREGISTRO.md"] = "\n".join(L)
    return sal


def main() -> int:
    h = hashlib.sha256((INFORMES / "PREDICCIONES-SELLADAS.md").read_bytes()).hexdigest()
    if h != SELLO:
        print("ERROR: el prerregistro sellado fue alterado; evaluación abortada", file=sys.stderr)
        return 2
    sal = calcula()
    for n, t in sal.items():
        (RAIZ / n).write_text(t, encoding="utf-8", newline="\n")
    for f in leer("evaluacion_prerregistro.csv"):
        print(f"{f['prediccion']} {f['veredicto']} ({f['criterios_cumplidos']}/{f['criterios_totales']}) {f['titulo']}")
    for f in leer("evaluacion_prerregistro_detalle.csv"):
        if f["resultado"] == "FALLA":
            print(f"  FALLA {f['prediccion']}.{f['criterio_num']}: {f['criterio']} -> {f['observado']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
