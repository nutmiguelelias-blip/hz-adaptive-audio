#!/usr/bin/env python3
"""Tier 3 Cross-Artifact Consistency E2E Tests (25 checks across CSVs, prereg, figures, paper, bib)."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_py_common as C  # noqa: E402


def _check_figure_pair(fig_dir: Path, base: str) -> str:
    png = C.inspect_png(fig_dir / f"{base}.png")
    assert png["width"] >= 600 and png["height"] >= 400, f"{base}.png too small: {png['width']}x{png['height']}"
    assert png["unit"] == 1 and (png["x_ppm"] or 0) >= 11811 and (png["y_ppm"] or 0) >= 11811, (
        f"{base}.png < 300 DPI: unit={png['unit']} x_ppm={png['x_ppm']} y_ppm={png['y_ppm']}"
    )
    pdf = C.inspect_pdf(fig_dir / f"{base}.pdf")
    assert pdf["pages"] >= 1, f"{base}.pdf has 0 pages"
    assert not pdf["type3_fonts"], f"{base}.pdf has Type 3 fonts: {pdf['type3_fonts']}"
    return f"{base}: PNG {png['width']}x{png['height']}@{png['dpi_x']:.1f}DPI + PDF {pdf['pages']}p 0-Type3"


def main() -> int:
    parser = C.build_arg_parser("VIDA-Wave v1.0.0 Tier 3 Cross-Artifact Consistency E2E Suite")
    args = parser.parse_args()
    repo_root, vw_dir, _build_dir = C.resolve_paths(args)

    runner = C.TestRunner(
        suite="tier3_consistency",
        tier=3,
        script_name=Path(__file__).name,
        repo_root=repo_root,
        vida_wave_dir=vw_dir,
        filter_str=args.filter,
    )

    lean_dir = vw_dir / "lean"
    datos_dir = vw_dir / "evidencia" / "datos"
    inf_dir = vw_dir / "evidencia" / "informes"
    fig_dir = vw_dir / "evidencia" / "figuras"
    paper_dir = vw_dir / "paper"
    scripts_dir = vw_dir / "scripts"

    # =========================================================================
    # Group 1: csv_evidence_integrity (10 Tests)
    # =========================================================================
    def t3_csv_01() -> str:
        headers, rows = C.parse_csv_strict(datos_dir / "auditoria_kernel.csv", min_rows=1)
        flat = (" ".join(headers) + " " + " ".join(" ".join(r) for r in rows)).lower()
        assert "vida_wave" in flat, "auditoria_kernel.csv does not reference vida_wave"
        has_num = any(re.match(r"^[+-]?\d+(?:\.\d+)?$", c.strip()) for r in rows for c in r)
        assert has_num, "auditoria_kernel.csv contains no numeric audit metrics"
        return f"auditoria_kernel.csv valid ({len(rows)} rows, {len(headers)} cols)"

    def t3_csv_02() -> str:
        headers, rows = C.parse_csv_strict(datos_dir / "test1_exactitud.csv", min_rows=8)
        flat = " ".join(" ".join(r) for r in rows).lower()
        for label, pat in (
            ("silence", r"silenc"),
            ("impulse", r"impuls"),
            ("sine", r"sine|seno"),
            ("chirp", r"chirp"),
            ("white_noise", r"white|blanco"),
            ("phase_opp", r"oppos|oposic|phase_opp"),
            ("seismic", r"seism|sism"),
            ("detector", r"detect"),
        ):
            assert re.search(pat, flat), f"test1_exactitud.csv missing signal class '{label}'"
        for depth in ("16", "24", "32"):
            assert re.search(rf"(?<!\d){depth}(?!\d)", flat), f"test1_exactitud.csv missing {depth}-bit depth"
        return f"test1_exactitud.csv valid ({len(rows)} rows, 8 signals, 16/24/32b)"

    def t3_csv_03() -> str:
        _, rows = C.parse_csv_strict(datos_dir / "test2_exhaustividad_biyeccion.csv", min_rows=5)
        flat = " ".join(" ".join(r) for r in rows).lower()
        assert "65536" in flat, "test2_exhaustividad_biyeccion.csv missing 65536-state sweep"
        assert re.search(r"73[,_ ]+36|f_?\{?73,36\}?", flat), "test2 missing F_{73,36}"
        assert re.search(r"(?<!\d)3[,_ ]+1(?!\d)|f_?\{?3,1\}?", flat), "test2 missing F_{3,1}"
        assert re.search(r"(?<!\d)5[,_ ]+0(?!\d)|f_?\{?5,0\}?", flat), "test2 missing negative control F_{5,0}"
        assert re.search(r"(?<!\d)2[,_ ]+0(?!\d)|f_?\{?2,0\}?", flat), "test2 missing negative control F_{2,0}"
        return f"test2_exhaustividad_biyeccion.csv valid ({len(rows)} rows, pos & neg controls)"

    def t3_csv_04() -> str:
        headers, rows = C.parse_csv_strict(datos_dir / "test3_avalancha_negativo.csv", min_rows=4)
        hflat = " ".join(headers).lower()
        assert "bps" in hflat, "test3_avalancha_negativo.csv missing bps columns"
        flat = " ".join(" ".join(r) for r in rows).lower()
        for label, pat in (("sine", r"sine|seno"), ("chirp", r"chirp"),
                           ("seismic", r"seism|sism"), ("detector", r"detect")):
            assert re.search(pat, flat), f"test3_avalancha_negativo.csv missing signal '{label}'"
        return f"test3_avalancha_negativo.csv valid ({len(rows)} rows, 4 structured signals)"

    def t3_csv_05() -> str:
        _, rows = C.parse_csv_strict(datos_dir / "test4_bist_fallas.csv", min_rows=4)
        flat = " ".join(" ".join(r) for r in rows).lower()
        for tok in ("bit_flip", "stuck_at_0", "stuck_at_1", "alu"):
            assert tok in flat, f"test4_bist_fallas.csv missing '{tok}'"
        return f"test4_bist_fallas.csv valid ({len(rows)} rows, DMA + ALU fault modes)"

    def t3_csv_06() -> str:
        _, rows = C.parse_csv_strict(datos_dir / "test5_benchmark_rendimiento.csv", min_rows=3)
        flat = " ".join(" ".join(r) for r in rows).lower()
        assert "scalar" in flat or "escalar" in flat, "test5 missing scalar path"
        assert "swar" in flat or "gpr" in flat, "test5 missing SWAR/GPR path"
        assert "avx2" in flat, "test5 missing AVX2 path"
        pos_nums = [float(c.strip()) for r in rows for c in r
                    if re.match(r"^\d+(?:\.\d+)?$", c.strip()) and float(c.strip()) > 0.0]
        assert len(pos_nums) >= 3, "test5 missing strictly positive timing/throughput metrics"
        return f"test5_benchmark_rendimiento.csv valid ({len(rows)} rows, 3 backends)"

    def t3_csv_07() -> str:
        _, rows = C.parse_csv_strict(datos_dir / "test6_estabilidad_q15_dither.csv", min_rows=4)
        flat = " ".join(" ".join(r) for r in rows).lower()
        for label, pat in (
            ("P4", r"p4|leaky"), ("P5", r"p5|ar4"),
            ("P6", r"p6|res95"), ("P7", r"p7|res998"),
            ("2-adic/TPDF", r"klimov|tpdf|dither"),
        ):
            assert re.search(pat, flat), f"test6_estabilidad_q15_dither.csv missing '{label}'"
        return f"test6_estabilidad_q15_dither.csv valid ({len(rows)} rows, P4..P7 + TPDF)"

    def t3_csv_08() -> str:
        headers, rows = C.parse_csv_strict(datos_dir / "lean_verificacion.csv", min_rows=3)
        flat = " ".join(" ".join(r) for r in rows)
        for mod in ("CaracterizacionF", "LiftingExacto", "ZigZag"):
            assert mod in flat, f"lean_verificacion.csv missing module '{mod}'"
        sorry_cols = [i for i, h in enumerate(headers) if "sorry" in h.lower()]
        for row in rows:
            for ci in sorry_cols:
                v = row[ci].strip()
                if re.match(r"^\d+$", v):
                    assert int(v) == 0, f"lean_verificacion.csv recorded non-zero sorry={v}"
        return f"lean_verificacion.csv valid ({len(rows)} rows, 3 modules, 0 sorry)"

    def t3_csv_09() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        return "evaluacion_prerregistro.csv 6/6 verdicts: " + " ".join(f"{k}={verdicts[k]}" for k in sorted(verdicts))

    def t3_csv_10() -> str:
        assert datos_dir.is_dir(), f"missing {datos_dir}"
        csvs = sorted(datos_dir.glob("*.csv"))
        assert len(csvs) >= len(C.REQUIRED_CSVS), f"expected >= {len(C.REQUIRED_CSVS)} CSVs, found {len(csvs)}"
        for p in csvs:
            C.parse_csv_strict(p, min_rows=1)
        return f"global sweep: {len(csvs)} CSVs valid rectangular UTF-8 LF, 0 NaN/Inf/TODO"

    runner.check("T3_CSV_01", "F16", "csv_evidence", "auditoria_kernel.csv semantic integrity", t3_csv_01)
    runner.check("T3_CSV_02", "F16", "csv_evidence", "test1_exactitud.csv 8 signals & 3 depths", t3_csv_02)
    runner.check("T3_CSV_03", "F16", "csv_evidence", "test2_exhaustividad pos & neg controls", t3_csv_03)
    runner.check("T3_CSV_04", "F16", "csv_evidence", "test3_avalancha_negativo 4 signals & bps", t3_csv_04)
    runner.check("T3_CSV_05", "F16", "csv_evidence", "test4_bist_fallas DMA & ALU modes", t3_csv_05)
    runner.check("T3_CSV_06", "F16", "csv_evidence", "test5_benchmark 3 paths positive metrics", t3_csv_06)
    runner.check("T3_CSV_07", "F16", "csv_evidence", "test6_estabilidad P4..P7 & TPDF", t3_csv_07)
    runner.check("T3_CSV_08", "F13", "csv_evidence", "lean_verificacion 3 modules & 0 sorry", t3_csv_08)
    runner.check("T3_CSV_09", "F16", "csv_evidence", "evaluacion_prerregistro exact P1..P6", t3_csv_09)
    runner.check("T3_CSV_10", "F01", "csv_evidence", "global sweep of all evidencia/datos/*.csv", t3_csv_10)

    # =========================================================================
    # Group 2: preregistration_verdict_consistency (4 Tests)
    # =========================================================================
    def t3_prereg_01() -> str:
        md = inf_dir / "PREDICCIONES-SELLADAS.md"
        sha = inf_dir / "PREDICCIONES-SELLADAS.sha256"
        assert md.is_file() and sha.is_file(), "missing sealed preregistration files"
        got = C.sha256_file(md)
        assert got == C.FROZEN_PREREG_SHA256, f"PREDICCIONES-SELLADAS.md digest tampered: {got}"
        r = C.run_cmd(["sha256sum", "-c", "evidencia/informes/PREDICCIONES-SELLADAS.sha256"],
                      cwd=vw_dir, prepend_elan=False)
        assert r.rc == 0, f"sha256sum -c failed: {r.stderr or r.stdout}"
        return "immutable M1 seal intact & sha256sum -c OK"

    def t3_prereg_02() -> str:
        txt = C.require_utf8_lf(inf_dir / "EVALUACION-PRERREGISTRO.md", min_bytes=150)
        assert C.FROZEN_PREREG_SHA256 in txt, "EVALUACION-PRERREGISTRO.md missing 64-hex sealed SHA-256"
        for soft in ("parcialmente cumple", "cuasi-cumple", "casi cumple"):
            assert soft not in txt.lower(), f"forbidden softened verdict '{soft}' in EVALUACION-PRERREGISTRO.md"
        md_v = C.extract_prereg_verdicts_text(txt)
        missing = [f"P{i}" for i in range(1, 7) if f"P{i}" not in md_v]
        assert not missing, f"EVALUACION-PRERREGISTRO.md missing unambiguous verdicts for {missing}"
        return "EVALUACION-PRERREGISTRO.md cites seal & assigns literal P1..P6 verdicts"

    def t3_prereg_03() -> str:
        csv_v = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        md_txt = C.require_utf8_lf(inf_dir / "EVALUACION-PRERREGISTRO.md", min_bytes=150)
        md_v = C.extract_prereg_verdicts_text(md_txt)
        for i in range(1, 7):
            pid = f"P{i}"
            assert md_v.get(pid) == csv_v[pid], (
                f"{pid} verdict contradiction: CSV={csv_v[pid]} vs EVALUACION-PRERREGISTRO.md={md_v.get(pid)}"
            )
        # Cross-check manuscripts do not contradict any P1..P6 verdict
        for mp in (paper_dir / "MANUSCRITO-ZENODO.md", paper_dir / "manuscrito_vida_wave.tex"):
            mtxt = C.require_utf8_lf(mp, min_bytes=1000)
            mv = C.extract_prereg_verdicts_text(mtxt)
            for pid, v_csv in csv_v.items():
                if pid in mv:
                    assert mv[pid] == v_csv, f"{pid} contradiction in {mp.name}: {mv[pid]} vs CSV {v_csv}"
                elif v_csv == "FALLA":
                    assert re.search(rf"\b{pid}\b[^\n]{{0,120}}\bFALLA\b", mtxt), (
                        f"{mp.name} fails to report literal FALLA for {pid}"
                    )
        return "6/6 P1..P6 verdicts identical across CSV, EVALUACION-PRERREGISTRO.md & manuscripts"

    def t3_prereg_04() -> str:
        a1 = C.parse_lean_axioms_output(C.require_utf8_lf(lean_dir / "AXIOMAS_VERIFICADOS.txt", min_bytes=20))
        a2 = C.parse_lean_axioms_output(C.require_utf8_lf(inf_dir / "LEAN-AXIOMAS.txt", min_bytes=20))
        for thms in C.REQUIRED_LEAN_THEOREMS.values():
            for thm in thms:
                assert thm in a1, f"lean/AXIOMAS_VERIFICADOS.txt missing {thm}"
                assert thm in a2, f"evidencia/informes/LEAN-AXIOMAS.txt missing {thm}"
                assert a1[thm] == a2[thm], f"axiom mismatch for {thm}: {a1[thm]} != {a2[thm]}"
                assert a1[thm] <= C.ALLOWED_STANDARD_AXIOMS, f"forbidden axiom in {thm}: {a1[thm]}"
        return "17/17 Lean theorem axioms identical between lean/AXIOMAS_VERIFICADOS.txt & LEAN-AXIOMAS.txt"

    runner.check("T3_PREREG_01", "F04", "prereg_consistency", "PREDICCIONES-SELLADAS immutable SHA-256", t3_prereg_01)
    runner.check("T3_PREREG_02", "F04", "prereg_consistency", "EVALUACION-PRERREGISTRO seal & literal verdicts", t3_prereg_02)
    runner.check("T3_PREREG_03", "F19", "prereg_consistency", "6/6 CSV vs MD vs manuscripts verdict parity", t3_prereg_03)
    runner.check("T3_PREREG_04", "F13", "prereg_consistency", "AXIOMAS_VERIFICADOS vs LEAN-AXIOMAS parity", t3_prereg_04)

    # =========================================================================
    # Group 3: figures_editorial_quality (6 Tests)
    # =========================================================================
    for idx, base in enumerate(C.REQUIRED_FIGURES, start=1):
        runner.check(
            f"T3_FIG_0{idx}",
            "F17",
            "figures_quality",
            f"{base}.{{png,pdf}} 300 DPI + 0 Type 3",
            lambda b=base: _check_figure_pair(fig_dir, b),
        )

    def t3_fig_05() -> str:
        src = C.require_utf8_lf(scripts_dir / "generar_figuras.py", min_bytes=50)
        ast.parse(src)
        assert "evidencia/datos" in src or ("evidencia" in src and "datos" in src), (
            "generar_figuras.py missing evidencia/datos reference"
        )
        assert re.search(r"""pdf\.fonttype['"]?\s*\]?\s*[:=]\s*42""", src), "generar_figuras.py missing pdf.fonttype=42"
        return "generar_figuras.py AST valid, CSV-backed, pdf.fonttype=42"

    def t3_fig_06() -> str:
        tex = C.require_utf8_lf(paper_dir / "manuscrito_vida_wave.tex", min_bytes=1000).replace("\\_", "_")
        md = C.require_utf8_lf(paper_dir / "MANUSCRITO-ZENODO.md", min_bytes=1000)
        for base in C.REQUIRED_FIGURES:
            assert base in tex, f"manuscrito_vida_wave.tex missing figure '{base}'"
            assert base in md, f"MANUSCRITO-ZENODO.md missing figure '{base}'"
        return "4/4 figures referenced in both .tex and MANUSCRITO-ZENODO.md"

    runner.check("T3_FIG_05", "F17", "figures_quality", "generar_figuras.py AST, CSV-read & fonttype=42", t3_fig_05)
    runner.check("T3_FIG_06", "F19", "figures_quality", "all 4 figures embedded in .tex & .md", t3_fig_06)

    # =========================================================================
    # Group 4: cross_audit_and_bibliography (5 Tests)
    # =========================================================================
    def t3_aud_01() -> str:
        script = scripts_dir / "auditar_cifras.py"
        ast.parse(C.require_utf8_lf(script, min_bytes=50))
        r = C.run_cmd([sys.executable, str(script)], cwd=vw_dir, timeout=120, prepend_elan=True)
        assert r.rc == 0, f"auditar_cifras.py failed (rc={r.rc}): {(r.stderr or r.stdout)[:180]}"
        out = (r.stdout + "\n" + r.stderr).strip()
        assert len(out) > 0, "auditar_cifras.py emitted empty output"
        assert not re.search(r"\b(?:discrepancia|mismatch|error|fail)\s*[:=]\s*[1-9]", out, re.IGNORECASE)
        return f"auditar_cifras.py exit 0, 0 discrepancies ({len(out)} chars)"

    def t3_bib_01() -> str:
        txt = C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        missing = [w for w in C.CLASSIC_12_WORKS if w.lower() not in txt.lower()]
        assert not missing, f"PREVIOS.md missing classic works: {missing}"
        return "PREVIOS.md credits all 12 classic works"

    def t3_bib_02() -> str:
        txt = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        entries = C.parse_bibtex_entries(txt)
        assert len(entries) >= 12, f"bibliografia.bib has {len(entries)} entries (< 12)"
        missing = [w for w in C.CLASSIC_12_WORKS if w.lower() not in txt.lower()]
        assert not missing, f"bibliografia.bib missing classic works: {missing}"
        return f"bibliografia.bib valid ({len(entries)} entries, 12/12 classics)"

    def t3_bib_03() -> str:
        p_txt = C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        b_txt = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        assert C.RULE03_PAYWALL_TAG in p_txt, "PREVIOS.md missing exact Rule 0.3 paywall tag"
        assert C.RULE03_PAYWALL_TAG in b_txt, "bibliografia.bib missing exact Rule 0.3 paywall tag"
        return "Rule 0.3 paywall disclosure tag in PREVIOS.md & bibliografia.bib"

    def t3_bib_04() -> str:
        bib = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        defined = {k for _, k, _ in C.parse_bibtex_entries(bib)}
        tex = C.strip_tex_comments(C.require_utf8_lf(paper_dir / "manuscrito_vida_wave.tex", min_bytes=1000))
        cited: set[str] = set()
        for m in re.finditer(r"\\cite[a-zA-Z*]*\s*(?:\[[^\]]*\]\s*)*\{([^}]+)\}", tex):
            for k in m.group(1).split(","):
                ks = k.strip()
                if ks:
                    cited.add(ks)
        undef = sorted(cited - defined)
        assert not undef, f"undefined \\cite keys in manuscrito_vida_wave.tex: {undef}"
        assert len(cited) >= 12, f"only {len(cited)} bibliography keys cited (need >= 12)"
        return f"{len(cited)} cited keys resolved in bibliografia.bib (0 undefined)"

    runner.check("T3_AUD_01", "F20", "cross_audit_bib", "auditar_cifras.py exits 0 with 0 discrepancies", t3_aud_01)
    runner.check("T3_BIB_01", "F18", "cross_audit_bib", "PREVIOS.md credits all 12 classics", t3_bib_01)
    runner.check("T3_BIB_02", "F18", "cross_audit_bib", "bibliografia.bib >= 12 entries & 12 classics", t3_bib_02)
    runner.check("T3_BIB_03", "F18", "cross_audit_bib", "Rule 0.3 paywall tag in PREVIOS & .bib", t3_bib_03)
    runner.check("T3_BIB_04", "F19", "cross_audit_bib", "all \\cite keys resolved & >= 12 cited", t3_bib_04)

    return runner.finish(json_out=args.json_out, print_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
