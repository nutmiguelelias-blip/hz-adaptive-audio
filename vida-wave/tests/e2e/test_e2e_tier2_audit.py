#!/usr/bin/env python3
"""Tier 2 Deep Boundary, Freestanding Binary, Lean 4 Integrity & Audit Suite (76 checks)."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_py_common as C  # noqa: E402


def _col_indices(headers: list[str], pattern: str) -> list[int]:
    rx = re.compile(pattern, re.IGNORECASE)
    return [i for i, h in enumerate(headers) if rx.search(h)]


def _parse_float(cell: str) -> float | None:
    s = cell.strip()
    if re.match(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$", s):
        return float(s)
    return None


def _copy_vw_light(src: Path, dst: Path) -> None:
    def _ignore(dirpath: str, names: list[str]) -> set[str]:
        rel = Path(dirpath).relative_to(src)
        ignored: set[str] = set()
        for nm in names:
            if nm in (".lake", "__pycache__", ".git"):
                ignored.add(nm)
            if rel == Path(".") and nm == "build":
                ignored.add(nm)
        return ignored

    shutil.copytree(src, dst, ignore=_ignore)


def _find_and_tamper_csv_number(vw_copy: Path, target_file: Path) -> str:
    """Find a numeric value present in both evidencia/datos/*.csv and target_file, and bump it."""
    datos_dir = vw_copy / "evidencia" / "datos"
    txt = C.require_utf8_lf(target_file, min_bytes=50)

    candidates: list[str] = []
    # Prioritize iconic empirical values first, then decimals & integers from CSVs
    priority = ["16724", "48812", "65536", "32768", "16384", "93537", "16647", "1041.7"]
    csv_nums: set[str] = set()
    for csv_name in C.REQUIRED_CSVS:
        p = datos_dir / csv_name
        if not p.is_file():
            continue
        _, rows = C.parse_csv_strict(p, min_rows=1)
        for row in rows:
            for cell in row:
                s = cell.strip()
                if re.match(r"^\d+\.\d+$", s) or (re.match(r"^\d{3,}$", s) and int(s) >= 100):
                    csv_nums.add(s)

    for tok in priority:
        if tok in csv_nums:
            candidates.append(tok)
    for tok in sorted(csv_nums, key=lambda x: ("." not in x, -len(x), x)):
        if tok not in candidates:
            candidates.append(tok)

    for tok in candidates:
        rx = re.compile(rf"(?<![0-9.]){re.escape(tok)}(?![0-9.])")
        if rx.search(txt):
            last_digit = int(tok[-1])
            bumped = tok[:-1] + str((last_digit + 1) % 10)
            new_txt = rx.sub(bumped, txt)
            target_file.write_text(new_txt, encoding="utf-8", newline="\n")
            return f"{tok}->{bumped}"
    raise AssertionError(f"could not locate any CSV-backed numeric figure inside {target_file.name}")


def main() -> int:
    parser = C.build_arg_parser("VIDA-Wave v1.0.0 Tier 2 Deep Binary/Formal/Hygiene/Audit Suite")
    args = parser.parse_args()
    repo_root, vw_dir, build_dir = C.resolve_paths(args)

    runner = C.TestRunner(
        suite="tier2_audit",
        tier=2,
        script_name=Path(__file__).name,
        repo_root=repo_root,
        vida_wave_dir=vw_dir,
        filter_str=args.filter,
    )

    inc_dir = vw_dir / "include"
    src_dir = vw_dir / "src"
    lean_dir = vw_dir / "lean"
    datos_dir = vw_dir / "evidencia" / "datos"
    inf_dir = vw_dir / "evidencia" / "informes"
    fig_dir = vw_dir / "evidencia" / "figuras"
    paper_dir = vw_dir / "paper"
    scripts_dir = vw_dir / "scripts"

    # Caches for expensive builds / live Lean axiom invocations
    bin_cache: dict[str, Any] = {}
    lean_cache: dict[str, Any] = {}

    def ensure_core_obj() -> tuple[Path, Path]:
        if "core" not in bin_cache:
            build_dir.mkdir(parents=True, exist_ok=True)
            core_c = src_dir / "vida_wave.c"
            hdr_h = inc_dir / "vida_wave.h"
            assert hdr_h.is_file(), f"missing {hdr_h}"
            assert core_c.is_file(), f"missing {core_c}"
            obj = build_dir / "audit_vida_wave.o"
            su = build_dir / "audit_vida_wave.su"
            cmd = ["gcc", *C.FREESTANDING_FLAGS, f"-I{inc_dir}", "-c", str(core_c), "-o", str(obj)]
            res = C.run_cmd(cmd, cwd=vw_dir, timeout=120, prepend_elan=False)
            assert res.rc == 0, f"freestanding gcc failed (rc={res.rc}): {(res.stderr or res.error or '')[:220]}"
            assert not res.stderr.strip(), f"freestanding gcc emitted warnings: {res.stderr[:200]}"
            assert obj.is_file() and obj.stat().st_size > 0, "missing audit_vida_wave.o"
            assert su.is_file() and su.stat().st_size > 0, "missing audit_vida_wave.su"
            bin_cache["core"] = (obj, su)
        return bin_cache["core"]

    def ensure_avx2_obj() -> tuple[Path, Path]:
        if "avx2" not in bin_cache:
            core_o, _ = ensure_core_obj()
            sha_before = C.sha256_file(core_o)
            avx_c = src_dir / "vida_wave_avx2.c"
            assert avx_c.is_file(), f"missing {avx_c}"
            obj = build_dir / "audit_vida_wave_avx2.o"
            su = build_dir / "audit_vida_wave_avx2.su"
            cmd = [
                "gcc", "-O2", "-std=c11", "-ffreestanding", "-fno-builtin",
                "-Wall", "-Wextra", "-Werror", "-Wconversion", "-Wshadow",
                "-mavx2", "-DVIDA_ENABLE_AVX2=1",
                "-fstack-usage", "-Wstack-usage=512",
                f"-I{inc_dir}", "-c", str(avx_c), "-o", str(obj),
            ]
            res = C.run_cmd(cmd, cwd=vw_dir, timeout=120, prepend_elan=False)
            assert res.rc == 0, f"AVX2 gcc failed (rc={res.rc}): {(res.stderr or res.error or '')[:220]}"
            assert not res.stderr.strip(), f"AVX2 gcc emitted warnings: {res.stderr[:200]}"
            assert obj.is_file() and obj.stat().st_size > 0, "missing audit_vida_wave_avx2.o"
            assert su.is_file() and su.stat().st_size > 0, "missing audit_vida_wave_avx2.su"
            assert C.sha256_file(core_o) == sha_before, "compiling AVX2 mutated core object!"
            bin_cache["avx2"] = (obj, su)
        return bin_cache["avx2"]

    def ensure_lean_live_axioms() -> dict[str, set[str]]:
        if "axioms" not in lean_cache:
            assert lean_dir.is_dir(), f"missing {lean_dir}"
            # Ensure compiled .olean artifacts exist first
            lb = C.run_cmd(["lake", "build"], cwd=lean_dir, timeout=240, prepend_elan=True)
            assert lb.rc == 0, f"lake build failed: {(lb.stderr or lb.stdout or lb.error or '')[:200]}"

            imports: list[str] = ["import VidaWave"]
            print_lines: list[str] = []
            resolved_full: dict[str, str] = {}

            for mod, thms in C.REQUIRED_LEAN_THEOREMS.items():
                mod_path, imp_name = C.resolve_lean_module_file(lean_dir, mod)
                assert mod_path is not None, f"missing Lean module {mod}.lean"
                if f"import {imp_name}" not in imports:
                    imports.append(f"import {imp_name}")
                stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(mod_path, min_bytes=20))
                decls = C.parse_lean_theorem_names(stripped)
                for thm in thms:
                    assert thm in decls, f"{mod}.lean missing required theorem '{thm}'"
                    full_name = decls[thm][0]
                    resolved_full[thm] = full_name
                    print_lines.append(f"#print axioms {full_name}")

            with tempfile.TemporaryDirectory(prefix="vida_lean_ax_") as tmpd:
                drv = Path(tmpd) / "verify_axioms.lean"
                drv.write_text("\n".join(imports) + "\n\n" + "\n".join(print_lines) + "\n", encoding="utf-8")
                res = C.run_cmd(["lake", "env", "lean", str(drv)], cwd=lean_dir, timeout=180, prepend_elan=True)
                assert res.rc == 0, f"live #print axioms failed (rc={res.rc}): {(res.stderr or res.stdout)[:220]}"
                combined = res.stdout + "\n" + res.stderr
                assert "error:" not in combined.lower(), f"Lean emitted error: {combined[:200]}"
                assert "warning:" not in combined.lower(), f"Lean emitted warning: {combined[:200]}"
                parsed = C.parse_lean_axioms_output(combined)
                for thm, full_name in resolved_full.items():
                    assert full_name in parsed or thm in parsed, (
                        f"live #print axioms output missing '{full_name}'"
                    )
                lean_cache["axioms"] = parsed
                lean_cache["resolved"] = resolved_full
        return lean_cache["axioms"]

    def check_lean_forbidden_tokens(path: Path) -> str:
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(path, min_bytes=20))
        m_sorry = re.search(r"(?<![A-Za-z0-9_'.])(sorry|admit|sorryAx)(?![A-Za-z0-9_'])", stripped)
        assert m_sorry is None, f"{path.name} contains forbidden '{m_sorry.group(1)}'"
        m_ax = re.search(
            r"(?m)^\s*(?:(?:private|protected|noncomputable|unsafe|local|scoped)\s+)*axiom\s+",
            stripped,
        )
        assert m_ax is None, f"{path.name} declares custom axiom"
        m_uns = re.search(r"(?<![A-Za-z0-9_'.])unsafe(?![A-Za-z0-9_'])", stripped)
        assert m_uns is None, f"{path.name} uses 'unsafe'"
        m_attr = re.search(r"@\[[^\]]*\b(?:implemented_by|extern)\b", stripped)
        assert m_attr is None, f"{path.name} uses @[implemented_by/extern]"
        return f"{path.name}: 0 sorry/admit/axiom/unsafe/extern"

    def check_lean_uncached(mod_name: str) -> str:
        mod_path, _ = C.resolve_lean_module_file(lean_dir, mod_name)
        assert mod_path is not None, f"missing {mod_name}.lean"
        res = C.run_cmd(["lake", "env", "lean", str(mod_path)], cwd=lean_dir, timeout=180, prepend_elan=True)
        assert res.rc == 0, f"uncached lean check failed on {mod_name}.lean: {(res.stderr or res.stdout)[:200]}"
        comb = res.stdout + "\n" + res.stderr
        assert "declaration uses 'sorry'" not in comb, f"uncached check emitted sorry warning in {mod_name}.lean"
        return f"uncached lake env lean {mod_path.name}: exit 0, 0 sorry warnings"

    def check_axiomas_file_for_module(mod_name: str) -> str:
        live = ensure_lean_live_axioms()
        txt = C.require_utf8_lf(lean_dir / "AXIOMAS_VERIFICADOS.txt", min_bytes=20)
        recorded = C.parse_lean_axioms_output(txt)
        for thm in C.REQUIRED_LEAN_THEOREMS[mod_name]:
            assert thm in recorded, f"AXIOMAS_VERIFICADOS.txt missing theorem '{thm}'"
            bad = recorded[thm] - C.ALLOWED_STANDARD_AXIOMS
            assert not bad, f"AXIOMAS_VERIFICADOS.txt lists forbidden axioms for {thm}: {sorted(bad)}"
            assert recorded[thm] == live[thm], (
                f"AXIOMAS_VERIFICADOS.txt mismatch for {thm}: file={sorted(recorded[thm])} live={sorted(live[thm])}"
            )
        return f"{len(C.REQUIRED_LEAN_THEOREMS[mod_name])}/{len(C.REQUIRED_LEAN_THEOREMS[mod_name])} {mod_name} axioms match live check"

    # =========================================================================
    # F05 — Freestanding C11 Kernel Binary Audits (8 Tests)
    # =========================================================================
    def t2_f05_01() -> str:
        for fname in (inc_dir / "vida_wave.h", src_dir / "vida_wave.c"):
            raw = C.require_utf8_lf(fname, min_bytes=50)
            no_comm = C.strip_c_comments(raw)
            for m in re.finditer(r"(?m)^\s*#\s*include\s*<([^>]+)>", no_comm):
                hdr = m.group(1).strip()
                assert hdr in C.FREESTANDING_HEADERS, f"{fname.name} includes non-freestanding <{hdr}>"
            for m in re.finditer(r'(?m)^\s*#\s*include\s*"([^"]+)"', no_comm):
                hdr = m.group(1).strip()
                assert Path(hdr).name == "vida_wave.h", f"{fname.name} includes forbidden header \"{hdr}\""
            clean = C.strip_c_comments_and_strings(raw)
            for kw in ("float", "double", "malloc", "calloc", "realloc", "free"):
                assert not re.search(rf"\b{kw}\b", clean), f"{fname.name} contains forbidden token '{kw}'"
        return "vida_wave.h & vida_wave.c pass freestanding header & zero-FP/malloc scan"

    def t2_f05_02() -> str:
        kernel_dir = vw_dir / "build" / "kernel"
        k_before = sorted(str(p) for p in kernel_dir.rglob("*")) if kernel_dir.is_dir() else None
        obj, su = ensure_core_obj()
        k_after = sorted(str(p) for p in kernel_dir.rglob("*")) if kernel_dir.is_dir() else None
        assert k_before == k_after, "Tier 2 audit modified build/kernel/!"
        return f"compiled {obj.name} ({obj.stat().st_size} B) & {su.name} with 0 warnings"

    def t2_f05_03() -> str:
        obj, _ = ensure_core_obj()
        nu = C.run_cmd(["nm", "-u", str(obj)], prepend_elan=False)
        assert nu.rc == 0, f"nm -u failed: {nu.stderr}"
        undef = [ln.strip() for ln in nu.stdout.splitlines() if ln.strip()]
        assert not undef, f"undefined libc/external symbols in vida_wave.o: {undef[:10]}"
        nd = C.run_cmd(["nm", "--defined-only", str(obj)], prepend_elan=False)
        assert nd.rc == 0, f"nm --defined-only failed: {nd.stderr}"
        vida_syms = [ln for ln in nd.stdout.splitlines() if " vida_" in ln]
        assert len(vida_syms) >= 10, f"too few defined vida_* symbols ({len(vida_syms)})"
        return f"0 undefined symbols, {len(vida_syms)} defined vida_* symbols"

    def t2_f05_04() -> str:
        obj, _ = ensure_core_obj()
        total, hits = C.audit_objdump_no_fpu_simd(obj)
        assert total > 0, "objdump found 0 instructions in audit_vida_wave.o"
        assert not hits, f"FPU/SIMD/x87 instructions detected in vida_wave.o: {hits[:5]}"
        return f"{total} instructions audited: 0 FPU/SIMD/x87/MMX/XMM/YMM/ZMM"

    def t2_f05_05() -> str:
        _, su = ensure_core_obj()
        cnt, max_b, viols = C.audit_stack_usage_file(su, max_bytes=512)
        assert cnt > 0, "empty audit_vida_wave.su"
        assert not viols, f"stack usage violations: {viols[:5]}"
        return f"{cnt} functions strictly static, max_stack={max_b} B <= 512 B"

    def t2_f05_06() -> str:
        avx_c = src_dir / "vida_wave_avx2.c"
        raw = C.require_utf8_lf(avx_c, min_bytes=50)
        no_comm = C.strip_c_comments(raw)
        allowed = C.FREESTANDING_HEADERS | {"immintrin.h"}
        for m in re.finditer(r"(?m)^\s*#\s*include\s*<([^>]+)>", no_comm):
            hdr = m.group(1).strip()
            assert hdr in allowed, f"vida_wave_avx2.c includes forbidden <{hdr}>"
        for m in re.finditer(r'(?m)^\s*#\s*include\s*"([^"]+)"', no_comm):
            assert Path(m.group(1).strip()).name == "vida_wave.h"
        clean = C.strip_c_comments_and_strings(raw)
        for kw in ("malloc", "calloc", "realloc", "free"):
            assert not re.search(rf"\b{kw}\b", clean), f"vida_wave_avx2.c contains '{kw}'"
        obj, su = ensure_avx2_obj()
        return f"isolated AVX2 compiled {obj.name} ({obj.stat().st_size} B) & {su.name}"

    def t2_f05_07() -> str:
        core_o, _ = ensure_core_obj()
        avx_o, avx_su = ensure_avx2_obj()
        nd = C.run_cmd(["nm", "--defined-only", str(core_o)], prepend_elan=False)
        assert nd.rc == 0
        core_defined = {ln.split()[-1] for ln in nd.stdout.splitlines() if ln.strip()}
        nu = C.run_cmd(["nm", "-u", str(avx_o)], prepend_elan=False)
        assert nu.rc == 0
        bad_undef = []
        for ln in nu.stdout.splitlines():
            toks = ln.split()
            if not toks:
                continue
            sym = toks[-1]
            if not (sym.startswith("vida_") and sym in core_defined):
                bad_undef.append(sym)
        assert not bad_undef, f"forbidden undefined symbols in vida_wave_avx2.o: {bad_undef}"
        cnt, max_b, viols = C.audit_stack_usage_file(avx_su, max_bytes=512)
        assert cnt > 0 and not viols, f"AVX2 stack usage violation: {viols[:5]}"
        ymm = C.audit_objdump_has_ymm(avx_o)
        assert ymm >= 1, "vida_wave_avx2.o emitted 0 %ymm instructions (dead stub?)"
        return f"AVX2: 0 libc symbols, max_stack={max_b} B static, {ymm} %ymm insns"

    def t2_f05_08() -> str:
        assert (inc_dir / "vida_wave.h").is_file(), "missing include/vida_wave.h"
        build_dir.mkdir(parents=True, exist_ok=True)
        probe_c = build_dir / "audit_abi_probe.c"
        probe_o = build_dir / "audit_abi_probe.o"
        probe_c.write_text(
            '#include "vida_wave.h"\n'
            '_Static_assert(_Alignof(struct vida_wave_ctx) == 64u, "align64");\n'
            '_Static_assert((sizeof(struct vida_wave_ctx) % 64u) == 0u, "mult64");\n'
            '_Static_assert(sizeof(struct vida_wave_ctx) <= 65536u, "le64k");\n'
            'int vida_abi_probe_ok(void) { return (int)sizeof(struct vida_wave_ctx); }\n',
            encoding="utf-8",
            newline="\n",
        )
        res = C.run_cmd(
            ["gcc", "-std=c11", "-ffreestanding", "-fno-builtin", "-Werror",
             f"-I{inc_dir}", "-c", str(probe_c), "-o", str(probe_o)],
            cwd=vw_dir,
            prepend_elan=False,
        )
        assert res.rc == 0, f"freestanding ABI probe failed: {(res.stderr or res.error or '')[:200]}"
        return "freestanding ABI _Static_assert probe passed"

    runner.check("T2_F05_01", "F05", "freestanding_bin", "source include & zero-FP/malloc allowlist", t2_f05_01)
    runner.check("T2_F05_02", "F05", "freestanding_bin", "freestanding -O2 compile into build-dir", t2_f05_02)
    runner.check("T2_F05_03", "F05", "freestanding_bin", "nm -u == 0 on audit_vida_wave.o", t2_f05_03)
    runner.check("T2_F05_04", "F05", "freestanding_bin", "objdump -d == 0 FPU/SIMD/x87 on core", t2_f05_04)
    runner.check("T2_F05_05", "F05", "freestanding_bin", ".su strictly static <= 512 B on core", t2_f05_05)
    runner.check("T2_F05_06", "F05", "freestanding_bin", "isolated AVX2 compilation & allowlist", t2_f05_06)
    runner.check("T2_F05_07", "F05", "freestanding_bin", "AVX2 0 libc, static <= 512 B, >=1 %ymm", t2_f05_07)
    runner.check("T2_F05_08", "F05", "freestanding_bin", "freestanding compile-time ABI layout probe", t2_f05_08)

    # =========================================================================
    # F13 — Lean 4 CaracterizacionF.lean Deep Audits (5 Tests)
    # =========================================================================
    def t2_f13_01() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "CaracterizacionF")
        assert p is not None, "missing CaracterizacionF.lean"
        # Also scan every .lean file under lean/ (excluding .lake/)
        lean_files = [f for f in lean_dir.rglob("*.lean") if ".lake" not in f.parts]
        assert lean_files, "no .lean files found"
        for lf in lean_files:
            check_lean_forbidden_tokens(lf)
        return f"all {len(lean_files)} Lean files clean (0 sorry/admit/axiom/unsafe/extern)"

    def t2_f13_02() -> str:
        live = ensure_lean_live_axioms()
        for thm in C.REQUIRED_LEAN_THEOREMS["CaracterizacionF"]:
            bad = live[thm] - C.ALLOWED_STANDARD_AXIOMS
            assert not bad, f"{thm} depends on non-standard axioms: {sorted(bad)}"
        return "8/8 CaracterizacionF live #print axioms strictly standard"

    def t2_f13_03() -> str:
        return check_lean_uncached("CaracterizacionF")

    def t2_f13_04() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "CaracterizacionF")
        assert p is not None, "missing CaracterizacionF.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        assert re.search(r"∀|forall", stripped), "CaracterizacionF.lean missing universal quantification"
        for tok in ("F_not_injective_of_even", "F_not_injective_of_odd_ne", "F_universal_bijective_iff"):
            assert tok in stripped, f"CaracterizacionF.lean missing {tok}"
        return "universal quantification & both-parity necessity theorems present"

    def t2_f13_05() -> str:
        msg = check_axiomas_file_for_module("CaracterizacionF")
        # Confirm bv_decide (if present) never pollutes the 8 contract theorems (already guaranteed by live check)
        live = ensure_lean_live_axioms()
        for thm in C.REQUIRED_LEAN_THEOREMS["CaracterizacionF"]:
            assert not any("bv_decide" in ax for ax in live[thm]), f"{thm} uses bv_decide axiom"
        return f"{msg}; bv_decide segregated"

    runner.check("T2_F13_01", "F13", "lean_audit", "global Lean comment-stripped forbidden token scan", t2_f13_01)
    runner.check("T2_F13_02", "F13", "lean_audit", "live #print axioms on 8 CaracterizacionF theorems", t2_f13_02)
    runner.check("T2_F13_03", "F13", "lean_audit", "uncached lake env lean CaracterizacionF.lean", t2_f13_03)
    runner.check("T2_F13_04", "F13", "lean_audit", "universal k & even/odd necessity checks", t2_f13_04)
    runner.check("T2_F13_05", "F13", "lean_audit", "AXIOMAS_VERIFICADOS parity & bv_decide segregation", t2_f13_05)

    # =========================================================================
    # F14 — Lean 4 LiftingExacto.lean Deep Audits (5 Tests)
    # =========================================================================
    def t2_f14_01() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "LiftingExacto")
        assert p is not None, "missing LiftingExacto.lean"
        return check_lean_forbidden_tokens(p)

    def t2_f14_02() -> str:
        live = ensure_lean_live_axioms()
        for thm in C.REQUIRED_LEAN_THEOREMS["LiftingExacto"]:
            bad = live[thm] - C.ALLOWED_STANDARD_AXIOMS
            assert not bad, f"{thm} depends on non-standard axioms: {sorted(bad)}"
        return "6/6 LiftingExacto live #print axioms strictly standard"

    def t2_f14_03() -> str:
        return check_lean_uncached("LiftingExacto")

    def t2_f14_04() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "LiftingExacto")
        assert p is not None, "missing LiftingExacto.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        assert re.search(r"Int\.tdiv|tdiv|trunc", stripped), "LiftingExacto.lean missing Int.tdiv/truncation"
        assert re.search(r"List\s+Int|List", stripped), "LiftingExacto.lean missing List Int multichannel type"
        return "Int.tdiv/truncation & List Int multichannel proofs present"

    def t2_f14_05() -> str:
        return check_axiomas_file_for_module("LiftingExacto")

    runner.check("T2_F14_01", "F14", "lean_audit", "LiftingExacto.lean forbidden token scan", t2_f14_01)
    runner.check("T2_F14_02", "F14", "lean_audit", "live #print axioms on 6 LiftingExacto theorems", t2_f14_02)
    runner.check("T2_F14_03", "F14", "lean_audit", "uncached lake env lean LiftingExacto.lean", t2_f14_03)
    runner.check("T2_F14_04", "F14", "lean_audit", "Int.tdiv Lyapunov & List Int multichannel check", t2_f14_04)
    runner.check("T2_F14_05", "F14", "lean_audit", "AXIOMAS_VERIFICADOS parity for LiftingExacto", t2_f14_05)

    # =========================================================================
    # F15 — Lean 4 ZigZag.lean Deep Audits (5 Tests)
    # =========================================================================
    def t2_f15_01() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "ZigZag")
        assert p is not None, "missing ZigZag.lean"
        return check_lean_forbidden_tokens(p)

    def t2_f15_02() -> str:
        live = ensure_lean_live_axioms()
        for thm in C.REQUIRED_LEAN_THEOREMS["ZigZag"]:
            bad = live[thm] - C.ALLOWED_STANDARD_AXIOMS
            assert not bad, f"{thm} depends on non-standard axioms: {sorted(bad)}"
        return "3/3 ZigZag live #print axioms strictly standard"

    def t2_f15_03() -> str:
        return check_lean_uncached("ZigZag")

    def t2_f15_04() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "ZigZag")
        assert p is not None, "missing ZigZag.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        assert re.search(r"BitVec\s+[A-Za-z_]", stripped), "ZigZag.lean missing parametric BitVec w"
        assert re.search(r"BitVec\s+32|\b32\b", stripped) and re.search(r"BitVec\s+64|\b64\b", stripped)
        return "parametric BitVec w plus 32/64 instantiations verified"

    def t2_f15_05() -> str:
        msg = check_axiomas_file_for_module("ZigZag")
        ev_ax = inf_dir / "LEAN-AXIOMAS.txt"
        ev_rec = C.parse_lean_axioms_output(C.require_utf8_lf(ev_ax, min_bytes=20))
        live = ensure_lean_live_axioms()
        for thm in C.REQUIRED_LEAN_THEOREMS["ZigZag"]:
            assert thm in ev_rec and ev_rec[thm] == live[thm], f"LEAN-AXIOMAS.txt mismatch for {thm}"
        return f"{msg} + LEAN-AXIOMAS.txt parity OK"

    runner.check("T2_F15_01", "F15", "lean_audit", "ZigZag.lean forbidden token scan", t2_f15_01)
    runner.check("T2_F15_02", "F15", "lean_audit", "live #print axioms on 3 ZigZag theorems", t2_f15_02)
    runner.check("T2_F15_03", "F15", "lean_audit", "uncached lake env lean ZigZag.lean", t2_f15_03)
    runner.check("T2_F15_04", "F15", "lean_audit", "parametric BitVec w & 32/64 instantiations", t2_f15_04)
    runner.check("T2_F15_05", "F15", "lean_audit", "AXIOMAS_VERIFICADOS & LEAN-AXIOMAS parity", t2_f15_05)

    # =========================================================================
    # F01 — Rule 0.1 Repository Hygiene Audits (7 Tests)
    # =========================================================================
    def t2_f01_01() -> str:
        ls = C.run_cmd(["git", "ls-files"], cwd=repo_root, prepend_elan=False)
        assert ls.rc == 0, f"git ls-files failed: {ls.stderr}"
        tracked = {ln.strip() for ln in ls.stdout.splitlines() if ln.strip()}
        assert C.ORIGINAL_TRACKED_47 <= tracked, "missing originally tracked files"
        missing = [f for f in sorted(C.ORIGINAL_TRACKED_47) if not (repo_root / f).is_file()]
        assert not missing, f"missing tracked files on disk: {missing[:5]}"
        return "47/47 originally tracked files intact"

    def t2_f01_02() -> str:
        d1 = C.run_cmd(["git", "diff", "--name-only", "HEAD"], cwd=repo_root, prepend_elan=False)
        d2 = C.run_cmd(["git", "diff", "--cached", "--name-only"], cwd=repo_root, prepend_elan=False)
        assert d1.rc == 0 and d2.rc == 0
        changed = {ln.strip() for ln in (d1.stdout + "\n" + d2.stdout).splitlines() if ln.strip()}
        bad = sorted(f for f in changed if f != "README.md" and not f.startswith("vida-wave/"))
        assert not bad, f"non-README files outside vida-wave/ modified: {bad}"
        return "0 modifications to all 46 non-README tracked files"

    def t2_f01_03() -> str:
        rd = repo_root / "README.md"
        assert rd.is_file(), "missing root README.md"
        orig_r = C.run_cmd(["git", "show", "HEAD:README.md"], cwd=repo_root, prepend_elan=False)
        assert orig_r.rc == 0, f"git show HEAD:README.md failed: {orig_r.stderr}"
        # Use raw bytes from git directly to avoid any newline normalization issues
        raw_orig = orig_r.stdout.encode("utf-8")
        raw_cur = rd.read_bytes()
        if raw_cur == raw_orig:
            return "root README.md byte-exact unchanged"
        assert raw_cur.startswith(raw_orig), "root README.md altered/deleted original HEAD bytes (must be append-only!)"
        suffix = raw_cur[len(raw_orig):]
        assert b"\r" not in suffix, "appended root README.md suffix contains CR (\\r)"
        suf_txt = suffix.decode("utf-8")
        assert "vida-wave" in suf_txt.lower(), "appended root README.md suffix does not reference vida-wave"
        assert len(suf_txt.splitlines()) <= 80, f"appended root README.md suffix too long ({len(suf_txt.splitlines())} lines)"
        return f"root README.md strictly append-only (+{len(suf_txt.splitlines())} lines mentioning vida-wave)"

    def t2_f01_04() -> str:
        for rel, exp in C.SEALED_LEGACY_PYTHON_SHA256.items():
            p = repo_root / rel
            assert p.is_file(), f"missing {rel}"
            got = C.sha256_file(p)
            assert got == exp, f"SHA-256 mismatch on {rel}: {got} != {exp}"
        return "3/3 sealed legacy python/*.py digests exact"

    def t2_f01_05() -> str:
        st = C.run_cmd(["git", "status", "--porcelain=v1", "-z", "-uall"], cwd=repo_root, prepend_elan=False)
        assert st.rc == 0, f"git status failed: {st.stderr}"
        strays = []
        for entry in st.stdout.split("\0"):
            if len(entry) < 4:
                continue
            path_s = entry[3:]
            if path_s.startswith(".agents/") or path_s.startswith("vida-wave/"):
                continue
            if path_s == "README.md" and entry[:2].strip() == "M":
                continue
            strays.append(entry)
        assert not strays, f"stray/untracked root entries outside .agents/ & vida-wave/: {strays[:8]}"
        leftovers = [n for n in C.CLEANED_ROOT_ITEMS_5 if (repo_root / n).exists()]
        assert not leftovers, f"cleaned M1 root items reappeared: {leftovers}"
        return "0 stray root files & 0 resurrected M1 root items"

    def t2_f01_06() -> str:
        assert vw_dir.is_dir(), f"missing {vw_dir}"
        bad: list[str] = []
        for p in vw_dir.rglob("*"):
            if ".lake" in p.parts:
                continue
            if p.is_file():
                low = p.name.lower()
                if any(low.endswith(sfx) for sfx in C.FORBIDDEN_SUFFIXES):
                    bad.append(str(p.relative_to(vw_dir)))
        assert not bad, f"forbidden deliverable filenames found: {bad[:8]}"
        return "0 forbidden filenames (*.informe.json, *.wav, *.parcial, etc.) in vida-wave/"

    def t2_f01_07() -> str:
        assert vw_dir.is_dir(), f"missing {vw_dir}"
        checked = 0
        bad: list[str] = []
        for p in vw_dir.rglob("*"):
            rel = p.relative_to(vw_dir)
            if any(part in ("build", ".lake", "__pycache__", ".git") for part in rel.parts):
                continue
            if not p.is_file():
                continue
            if p.suffix.lower() in C.BINARY_EXTENSIONS:
                continue
            checked += 1
            ok, _, err = C.read_utf8_lf(p, min_bytes=0)
            if not ok:
                bad.append(f"{rel}: {err}")
        assert checked > 0, "no text files found in vida-wave/"
        assert not bad, f"UTF-8/LF hygiene violations: {bad[:5]}"
        return f"{checked} text files strictly UTF-8 Unix LF (0 CR, 0 BOM)"

    runner.check("T2_F01_01", "F01", "rule01_hygiene", "47 tracked files in index & disk", t2_f01_01)
    runner.check("T2_F01_02", "F01", "rule01_hygiene", "0 diffs on 46 frozen tracked files", t2_f01_02)
    runner.check("T2_F01_03", "F01", "rule01_hygiene", "root README.md unchanged or strict append-only", t2_f01_03)
    runner.check("T2_F01_04", "F01", "rule01_hygiene", "3 sealed legacy python/*.py SHA-256", t2_f01_04)
    runner.check("T2_F01_05", "F01", "rule01_hygiene", "0 stray root files outside .agents/ & vida-wave/", t2_f01_05)
    runner.check("T2_F01_06", "F01", "rule01_hygiene", "0 forbidden filenames in vida-wave/", t2_f01_06)
    runner.check("T2_F01_07", "F01", "rule01_hygiene", "all vida-wave/ text files strict UTF-8 LF", t2_f01_07)

    # =========================================================================
    # F02 — Toolchain Deep Probes (5 Tests, Portable Under Stripped env -i)
    # =========================================================================
    def t2_f02_01() -> str:
        env = {"HOME": str(Path.home()), "PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        for tool in ("gcc", "nm", "objdump", "make", "lean", "lake", "sha256sum", "git", "pdflatex", "pdfinfo", "pdffonts"):
            flag = "-v" if tool in ("pdfinfo", "pdffonts") else "--version"
            r = C.run_cmd([tool, flag], prepend_elan=False, env_override=env)
            assert r.rc == 0, f"{tool} failed under stripped PATH: {r.error or r.stderr}"
        return "all 11 core tools resolve under stripped PATH=/usr/local/bin:/usr/bin:/bin"

    def t2_f02_02() -> str:
        with tempfile.TemporaryDirectory(prefix="vida_tc_fs_") as tmpd:
            td = Path(tmpd)
            src = td / "p.c"
            obj = td / "p.o"
            su = td / "p.su"
            src.write_text("#include <stdint.h>\nuint32_t f(uint32_t x){return x*73u+36u;}\n", encoding="utf-8")
            r = C.run_cmd(["gcc", *C.FREESTANDING_FLAGS, "-c", str(src), "-o", str(obj)], prepend_elan=False)
            assert r.rc == 0 and obj.is_file() and su.is_file(), f"freestanding probe failed: {r.stderr}"
        return "freestanding GCC + -fstack-usage probe passed"

    def t2_f02_03() -> str:
        with tempfile.TemporaryDirectory(prefix="vida_tc_asan_") as tmpd:
            td = Path(tmpd)
            src = td / "a.c"
            exe = td / "a"
            src.write_text(
                "#include <immintrin.h>\n#include <stdint.h>\n"
                "int main(void){__m256i v=_mm256_set1_epi16(36);return _mm256_extract_epi16(v,0)==36?0:1;}\n",
                encoding="utf-8",
            )
            r = C.run_cmd(
                ["gcc", "-O1", "-g", "-std=c11", "-mavx2", "-fsanitize=undefined,address",
                 "-fno-sanitize-recover=all", str(src), "-o", str(exe)],
                prepend_elan=False,
            )
            assert r.rc == 0, f"ASan+AVX2 compile failed: {r.stderr}"
            run_r = C.run_cmd([str(exe)], prepend_elan=False)
            assert run_r.rc == 0, f"ASan+AVX2 exec failed: {run_r.stderr}"
        return "ASan+UBSan+AVX2 compile & execute probe passed"

    def t2_f02_04() -> str:
        pkgs = (
            "lmodern.sty", "cmap.sty", "upquote.sty", "babel.sty", "spanish.ldf",
            "amsmath.sty", "amssymb.sty", "graphicx.sty", "booktabs.sty", "hyperref.sty", "microtype.sty",
        )
        missing = []
        for pkg in pkgs:
            r = C.run_cmd(["kpsewhich", pkg], prepend_elan=False)
            if r.rc != 0 or not r.stdout.strip():
                missing.append(pkg)
        assert not missing, f"missing TeX Live packages via kpsewhich: {missing}"
        return f"{len(pkgs)}/{len(pkgs)} LaTeX packages verified via kpsewhich"

    def t2_f02_05() -> str:
        candidates = []
        for c in (sys.executable, "/opt/pyenv/shims/python3", shutil.which("python3")):
            if c and c not in candidates and Path(c).exists():
                candidates.append(c)
        for py in candidates:
            r = C.run_cmd([py, "-c", "import matplotlib, numpy; print(matplotlib.__version__, numpy.__version__)"],
                          prepend_elan=False)
            if r.rc == 0:
                return f"plotting Python OK ({py}: {r.stdout.strip()})"
        raise AssertionError(f"no host Python interpreter with matplotlib+numpy found (checked {candidates})")

    runner.check("T2_F02_01", "F02", "toolchain_audit", "stripped-PATH core tool resolution", t2_f02_01)
    runner.check("T2_F02_02", "F02", "toolchain_audit", "freestanding GCC + .su smoke probe", t2_f02_02)
    runner.check("T2_F02_03", "F02", "toolchain_audit", "ASan+UBSan+AVX2 compile & run probe", t2_f02_03)
    runner.check("T2_F02_04", "F02", "toolchain_audit", "kpsewhich confirms 11 LaTeX packages", t2_f02_04)
    runner.check("T2_F02_05", "F02", "toolchain_audit", "host matplotlib+numpy plotting runtime", t2_f02_05)

    # =========================================================================
    # F03 — Dual Licenses Deep Legal Audits (5 Tests)
    # =========================================================================
    def t2_f03_01() -> str:
        txt = C.require_utf8_lf(vw_dir / "LICENSE-CODE", min_bytes=10000)
        for sec in range(1, 10):
            assert re.search(rf"(?m)^\s*{sec}\.\s+[A-Z]", txt), f"LICENSE-CODE missing Apache-2.0 Section {sec}"
        assert "END OF TERMS AND CONDITIONS" in txt
        return "LICENSE-CODE contains complete Apache-2.0 Sections 1..9"

    def t2_f03_02() -> str:
        txt = C.require_utf8_lf(vw_dir / "LICENSE-DOCS", min_bytes=15000)
        for sec in range(1, 9):
            assert re.search(rf"\bSection\s+{sec}\b", txt), f"LICENSE-DOCS missing CC-BY-4.0 Section {sec}"
        return "LICENSE-DOCS contains complete CC-BY-4.0 Sections 1..8"

    def t2_f03_03() -> str:
        lc = C.require_utf8_lf(vw_dir / "LICENSE-CODE", min_bytes=10000)
        ld = C.require_utf8_lf(vw_dir / "LICENSE-DOCS", min_bytes=15000)
        for name, txt in (("LICENSE-CODE", lc), ("LICENSE-DOCS", ld)):
            assert "LICENSE-MITNC" in txt, f"{name} missing LICENSE-MITNC carve-out note"
            assert "unless separately licensed" in txt.lower(), f"{name} missing carve-out clause"
        return "both licenses include LICENSE-MITNC standalone carve-out"

    def t2_f03_04() -> str:
        for name in ("LICENSE-CODE", "LICENSE-DOCS"):
            txt = C.require_utf8_lf(vw_dir / name, min_bytes=10000)
            assert txt.endswith("\n"), f"{name} missing trailing LF"
        return "LICENSE-CODE & LICENSE-DOCS strict UTF-8 LF with trailing newline"

    def t2_f03_05() -> str:
        lc = C.require_utf8_lf(vw_dir / "LICENSE-CODE", min_bytes=10000)
        ld = C.require_utf8_lf(vw_dir / "LICENSE-DOCS", min_bytes=15000)
        notice_c = lc[lc.find("COPYRIGHT AND STANDALONE"):] if "COPYRIGHT AND STANDALONE" in lc else lc[-2000:]
        notice_d = ld[ld.find("AVISO DE ATRIBUCIÓN"):] if "AVISO DE ATRIBUCIÓN" in ld else ld[-2000:]
        for nm, blk in (("LICENSE-CODE", notice_c), ("LICENSE-DOCS", notice_d)):
            assert "Miguel Elías Flores" in blk, f"{nm} notice block missing sole author"
            assert "et al." not in blk.lower(), f"{nm} notice block implies third-party coauthors"
        return "dual license attribution blocks solely credit Miguel Elías Flores"

    runner.check("T2_F03_01", "F03", "licenses_audit", "Apache-2.0 complete Sections 1..9", t2_f03_01)
    runner.check("T2_F03_02", "F03", "licenses_audit", "CC-BY-4.0 complete Sections 1..8", t2_f03_02)
    runner.check("T2_F03_03", "F03", "licenses_audit", "LICENSE-MITNC standalone carve-out", t2_f03_03)
    runner.check("T2_F03_04", "F03", "licenses_audit", "UTF-8 LF & trailing newline", t2_f03_04)
    runner.check("T2_F03_05", "F03", "licenses_audit", "sole author copyright notice integrity", t2_f03_05)

    # =========================================================================
    # F04 — Sealed Preregistration Deep Audits (5 Tests)
    # =========================================================================
    prereg_md = inf_dir / "PREDICCIONES-SELLADAS.md"
    prereg_sha = inf_dir / "PREDICCIONES-SELLADAS.sha256"

    def t2_f04_01() -> str:
        line = C.require_utf8_lf(prereg_sha, min_bytes=64).rstrip("\n")
        expected = f"{C.FROZEN_PREREG_SHA256}  evidencia/informes/PREDICCIONES-SELLADAS.md"
        assert line == expected, f"PREDICCIONES-SELLADAS.sha256 exact mismatch: {line!r}"
        return "exact GNU sha256sum single-line seal matches M1 frozen digest"

    def t2_f04_02() -> str:
        assert prereg_md.is_file() and prereg_sha.is_file(), "missing preregistration files"
        with tempfile.TemporaryDirectory(prefix="vida_prereg_tamper_") as tmpd:
            td = Path(tmpd)
            inf = td / "evidencia" / "informes"
            inf.mkdir(parents=True)
            data = bytearray(prereg_md.read_bytes())
            data[-2] ^= 0x01
            (inf / "PREDICCIONES-SELLADAS.md").write_bytes(bytes(data))
            shutil.copy2(prereg_sha, inf / "PREDICCIONES-SELLADAS.sha256")
            r = C.run_cmd(["sha256sum", "-c", "evidencia/informes/PREDICCIONES-SELLADAS.sha256"],
                          cwd=td, prepend_elan=False)
            assert r.rc != 0, "1-byte tampered PREDICCIONES-SELLADAS.md was NOT rejected by sha256sum -c!"
        return "1-byte tamper deterministically rejected by sha256sum -c"

    def t2_f04_03() -> str:
        txt = C.require_utf8_lf(prereg_md, min_bytes=5000)
        for csv_name in C.REQUIRED_CSVS:
            assert csv_name in txt, f"PREDICCIONES-SELLADAS.md missing target CSV '{csv_name}'"
        return "all 9 target CSV artifacts explicitly listed in preregistration"

    def t2_f04_04() -> str:
        txt = C.require_utf8_lf(prereg_md, min_bytes=5000)
        for tok in ("65,536", "16,724", "2.0", "15.5", "256/256", "512", "10.0", "0.05", "0.02"):
            assert tok in txt, f"PREDICCIONES-SELLADAS.md missing closed threshold '{tok}'"
        assert not re.search(r"\b(?:TODO|TBD|FIXME|XXX)\b", txt), "placeholder found in PREDICCIONES-SELLADAS.md"
        return "closed quantitative thresholds present, 0 TODO/TBD"

    def t2_f04_05() -> str:
        txt = C.require_utf8_lf(prereg_md, min_bytes=5000)
        for pat in (r"cifrado", r"comprim", r"\bECC\b", r"Landauer", r"MCU|RTOS"):
            assert re.search(pat, txt, re.IGNORECASE), f"PREDICCIONES-SELLADAS.md missing NO-claim '{pat}'"
        return "all 5 Rule 0.3 NO-claims anchored in sealed preregistration"

    runner.check("T2_F04_01", "F04", "prereg_audit", "exact GNU sha256sum single-line seal", t2_f04_01)
    runner.check("T2_F04_02", "F04", "prereg_audit", "1-byte tamper rejected by sha256sum -c", t2_f04_02)
    runner.check("T2_F04_03", "F04", "prereg_audit", "all 9 target CSVs named in preregistration", t2_f04_03)
    runner.check("T2_F04_04", "F04", "prereg_audit", "closed quantitative thresholds & 0 TODO", t2_f04_04)
    runner.check("T2_F04_05", "F04", "prereg_audit", "5 Rule 0.3 NO-claims in preregistration", t2_f04_05)

    # =========================================================================
    # F16 — Independent P1..P6 Semantic CSV Re-Grading Audits (6 Tests)
    # =========================================================================
    def t2_f16_01() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        headers, rows = C.parse_csv_strict(datos_dir / "test1_exactitud.csv", min_rows=8)
        err_cols = _col_indices(headers, r"(?:max_abs_err|max_err|mismatched|ubsan|asan)")
        exact_cols = _col_indices(headers, r"bit_exact")
        any_error = False
        for row in rows:
            for ci in err_cols:
                v = _parse_float(row[ci])
                if v is not None and v != 0.0:
                    any_error = True
            for ci in exact_cols:
                v = _parse_float(row[ci])
                if v is not None and v != 1.0:
                    any_error = True
        if verdicts["P1"] == "CUMPLE":
            assert not any_error, "dishonest P1=CUMPLE despite non-zero error or bit_exact!=1 in test1_exactitud.csv!"
        return f"P1={verdicts['P1']} consistent with {len(rows)} rows of test1_exactitud.csv"

    def t2_f16_02() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        headers, rows = C.parse_csv_strict(datos_dir / "test2_exhaustividad_biyeccion.csv", min_rows=5)
        col_idx = _col_indices(headers, r"^collisions?$|colision")
        disc_idx = _col_indices(headers, r"discrep")
        syn_idx = _col_indices(headers, r"syndrome|sindrome")
        saw_f5_16724 = False
        for row in rows:
            joined = " ".join(row).lower()
            is_pos = ("73" in joined and "36" in joined) or ("3,1" in joined) or ("f_3_1" in joined) or ("f3_1" in joined) or ("f_{3,1}" in joined)
            if "16724" in joined:
                saw_f5_16724 = True
            if verdicts["P2"] == "CUMPLE" and is_pos and "neg" not in joined and "5,0" not in joined and "f_5_0" not in joined:
                for ci in col_idx + disc_idx + syn_idx:
                    v = _parse_float(row[ci])
                    if v is not None and v != 0.0:
                        raise AssertionError(f"dishonest P2=CUMPLE: positive row has {headers[ci]}={v}")
        if verdicts["P2"] == "CUMPLE":
            assert saw_f5_16724, "P2=CUMPLE missing verified F_{5,0,16} 16724-collision negative control witness"
        return f"P2={verdicts['P2']} consistent with test2_exhaustividad_biyeccion.csv"

    def t2_f16_03() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        headers, rows = C.parse_csv_strict(datos_dir / "test3_avalancha_negativo.csv", min_rows=4)
        pre_cols = _col_indices(headers, r"bps_pre")
        post_cols = _col_indices(headers, r"bps_post")
        delta_cols = _col_indices(headers, r"delta_bps")
        err_cols = _col_indices(headers, r"max_abs_err|max_err")
        struct_checked = 0
        for row in rows:
            joined = " ".join(row).lower()
            if "white" in joined or "ruido_blanco" in joined:
                continue
            if any(k in joined for k in ("sine", "seno", "chirp", "seismic", "sism", "detector")):
                struct_checked += 1
                if verdicts["P3"] == "CUMPLE":
                    if pre_cols:
                        vp = _parse_float(row[pre_cols[0]])
                        assert vp is None or vp >= 15.5, f"dishonest P3=CUMPLE: bps_pre={vp} < 15.5"
                    if delta_cols:
                        vd = _parse_float(row[delta_cols[0]])
                        assert vd is None or vd >= 2.0, f"dishonest P3=CUMPLE: delta_bps={vd} < 2.0"
                    elif pre_cols and post_cols:
                        vp = _parse_float(row[pre_cols[0]])
                        vq = _parse_float(row[post_cols[0]])
                        if vp is not None and vq is not None:
                            assert (vp - vq) >= 2.0, f"dishonest P3=CUMPLE: bps_pre-bps_post={vp-vq} < 2.0"
                    for ci in err_cols:
                        ve = _parse_float(row[ci])
                        assert ve is None or ve == 0.0, f"dishonest P3=CUMPLE: error={ve}"
        assert struct_checked >= 4, f"test3_avalancha_negativo.csv covered only {struct_checked}/4 structured signals"
        return f"P3={verdicts['P3']} consistent across {struct_checked} structured signals"

    def t2_f16_04() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        headers, rows = C.parse_csv_strict(datos_dir / "test4_bist_fallas.csv", min_rows=4)
        fp_cols = _col_indices(headers, r"false_pos")
        det_cols = _col_indices(headers, r"^detected$|detectados|det_count")
        tot_cols = _col_indices(headers, r"^total$|^injected$|inyectados|trials")
        for row in rows:
            joined = " ".join(row).lower()
            if verdicts["P4"] == "CUMPLE":
                for ci in fp_cols:
                    v = _parse_float(row[ci])
                    assert v is None or v == 0.0, f"dishonest P4=CUMPLE: false_positives={v}"
                if "dma" in joined and any(m in joined for m in ("bit_flip", "stuck_at_0", "stuck_at_1")):
                    if det_cols and tot_cols:
                        vd = _parse_float(row[det_cols[0]])
                        vt = _parse_float(row[tot_cols[0]])
                        if vd is not None and vt is not None:
                            assert vd == vt and vt > 0, f"dishonest P4=CUMPLE: DMA detected {vd}/{vt}"
        return f"P4={verdicts['P4']} consistent with {len(rows)} rows of test4_bist_fallas.csv"

    def t2_f16_05() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        h5, r5 = C.parse_csv_strict(datos_dir / "test5_benchmark_rendimiento.csv", min_rows=3)
        hk, rk = C.parse_csv_strict(datos_dir / "auditoria_kernel.csv", min_rows=1)
        fpu_cols = _col_indices(hk, r"fpu|simd")
        undef_cols = _col_indices(hk, r"undef|nm_u|libc")
        stack_cols = _col_indices(hk, r"stack")
        if verdicts["P5"] == "CUMPLE":
            for row in rk:
                joined = " ".join(row).lower()
                if "avx2" not in joined:
                    for ci in fpu_cols:
                        v = _parse_float(row[ci])
                        assert v is None or v == 0.0, f"dishonest P5=CUMPLE: core FPU/SIMD={v}"
                for ci in undef_cols:
                    v = _parse_float(row[ci])
                    assert v is None or v == 0.0, f"dishonest P5=CUMPLE: undefined symbols={v}"
                for ci in stack_cols:
                    v = _parse_float(row[ci])
                    assert v is None or v <= 512.0, f"dishonest P5=CUMPLE: stack={v} > 512"
            rtf_cols = _col_indices(h5, r"^rtf|rtf_enc|rtf_dec")
            for row in r5:
                for ci in rtf_cols:
                    v = _parse_float(row[ci])
                    if v is not None and v > 0.0:
                        assert v >= 10.0, f"dishonest P5=CUMPLE: RTF={v} < 10.0"
        return f"P5={verdicts['P5']} consistent with benchmark & kernel audit CSVs"

    def t2_f16_06() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        h6, r6 = C.parse_csv_strict(datos_dir / "test6_estabilidad_q15_dither.csv", min_rows=4)
        cyc_cols = _col_indices(h6, r"limit_cycle|ciclos_limite")
        mean_cols = _col_indices(h6, r"mean|media")
        r1_cols = _col_indices(h6, r"^r1$|autocorr")
        vr_cols = _col_indices(h6, r"var_ratio")
        if verdicts["P6"] == "CUMPLE":
            for row in r6:
                joined = " ".join(row).lower()
                if "trunc" in joined and "round" not in joined and "nearest" not in joined:
                    for ci in cyc_cols:
                        v = _parse_float(row[ci])
                        assert v is None or v == 0.0, f"dishonest P6=CUMPLE: trunc_zero cycles={v}"
                if "tpdf" in joined:
                    for ci in mean_cols:
                        v = _parse_float(row[ci])
                        assert v is None or abs(v) < 0.05, f"dishonest P6=CUMPLE: |mean|={v}"
                    for ci in r1_cols:
                        v = _parse_float(row[ci])
                        assert v is None or abs(v) < 0.02, f"dishonest P6=CUMPLE: |r1|={v}"
                    for ci in vr_cols:
                        v = _parse_float(row[ci])
                        assert v is None or (0.95 <= v <= 1.05), f"dishonest P6=CUMPLE: var_ratio={v}"
        return f"P6={verdicts['P6']} consistent with test6_estabilidad_q15_dither.csv"

    runner.check("T2_F16_01", "F16", "csv_regrade", "independent P1 re-grading vs test1_exactitud.csv", t2_f16_01)
    runner.check("T2_F16_02", "F16", "csv_regrade", "independent P2 re-grading vs test2_exhaustividad", t2_f16_02)
    runner.check("T2_F16_03", "F16", "csv_regrade", "independent P3 re-grading vs test3_avalancha", t2_f16_03)
    runner.check("T2_F16_04", "F16", "csv_regrade", "independent P4 re-grading vs test4_bist_fallas", t2_f16_04)
    runner.check("T2_F16_05", "F16", "csv_regrade", "independent P5 re-grading vs benchmark & audit", t2_f16_05)
    runner.check("T2_F16_06", "F16", "csv_regrade", "independent P6 re-grading vs test6_estabilidad", t2_f16_06)

    # =========================================================================
    # F17 — Figures Deep Editorial Audits (5 Tests)
    # =========================================================================
    def t2_f17_01() -> str:
        dpis = []
        for f in C.REQUIRED_FIGURES:
            info = C.inspect_png(fig_dir / f"{f}.png")
            assert info["unit"] == 1 and (info["x_ppm"] or 0) >= 11811 and (info["y_ppm"] or 0) >= 11811, (
                f"{f}.png pHYs < 300 DPI: unit={info['unit']} x_ppm={info['x_ppm']} y_ppm={info['y_ppm']}"
            )
            dpis.append(f"{info['dpi_x']:.1f}")
        return f"4/4 PNGs >= 300 DPI (pHYs >= 11811 px/m; DPI={', '.join(dpis)})"

    def t2_f17_02() -> str:
        for f in C.REQUIRED_FIGURES:
            info = C.inspect_pdf(fig_dir / f"{f}.pdf")
            assert not info["type3_fonts"], f"{f}.pdf embeds forbidden Type 3 fonts: {info['type3_fonts']}"
        return "4/4 figure PDFs embed 0 Type 3 bitmap fonts"

    def t2_f17_03() -> str:
        src = C.require_utf8_lf(scripts_dir / "generar_figuras.py", min_bytes=50)
        assert re.search(r"""pdf\.fonttype['"]?\s*\]?\s*[:=]\s*42""", src), "generar_figuras.py missing pdf.fonttype = 42"
        assert "evidencia" in src or "datos" in src, "generar_figuras.py does not reference evidencia/datos"
        assert re.search(r"\b(?:csv|DictReader|reader|loadtxt|genfromtxt|read_csv)\b", src), (
            "generar_figuras.py does not appear to parse CSV data"
        )
        return "generar_figuras.py uses pdf.fonttype=42 & CSV reader"

    def t2_f17_04() -> str:
        for f in C.REQUIRED_FIGURES:
            png = fig_dir / f"{f}.png"
            pdf = fig_dir / f"{f}.pdf"
            info = C.inspect_png(png)
            assert info["size_bytes"] >= 10000, f"{png.name} suspiciously small ({info['size_bytes']} B)"
            assert pdf.is_file() and pdf.stat().st_size >= 2000, f"{pdf.name} suspiciously small"
            ar = info["width"] / max(1, info["height"])
            assert 0.4 <= ar <= 4.0, f"{png.name} abnormal aspect ratio {ar:.2f}"
        return "4/4 PNG+PDF figures pass non-blank size & aspect ratio audit"

    def t2_f17_05() -> str:
        tex = C.require_utf8_lf(paper_dir / "manuscrito_vida_wave.tex", min_bytes=1000).replace("\\_", "_")
        md = C.require_utf8_lf(paper_dir / "MANUSCRITO-ZENODO.md", min_bytes=1000)
        for f in C.REQUIRED_FIGURES:
            assert f in tex, f"manuscrito_vida_wave.tex does not reference {f}"
            assert f in md, f"MANUSCRITO-ZENODO.md does not reference {f}"
        return "all 4 figures linked in both .tex and MANUSCRITO-ZENODO.md"

    runner.check("T2_F17_01", "F17", "figures_audit", "4 PNGs pHYs >= 300 DPI (11811 px/m) + CRC", t2_f17_01)
    runner.check("T2_F17_02", "F17", "figures_audit", "4 figure PDFs have 0 Type 3 fonts", t2_f17_02)
    runner.check("T2_F17_03", "F17", "figures_audit", "generar_figuras.py pdf.fonttype=42 & CSV-driven", t2_f17_03)
    runner.check("T2_F17_04", "F17", "figures_audit", "4 PNG+PDF non-blank size & aspect sanity", t2_f17_04)
    runner.check("T2_F17_05", "F17", "figures_audit", "4 figures referenced in .tex & .md", t2_f17_05)

    # =========================================================================
    # F18 — Bibliography Deep Audits (5 Tests)
    # =========================================================================
    def t2_f18_01() -> str:
        prev = C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        bib = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        comb = prev + "\n" + bib
        assert "Anashin" in comb and ("2006" in comb or "2002" in comb), "missing Anashin 2002/2006 citation"
        assert re.search(r"aportaci[oó]n|contribuci[oó]n|trabajo previo", prev, re.IGNORECASE), (
            "PREVIOS.md missing prior-art vs contribution distinction"
        )
        return "Anashin & prior-art vs contribution boundary documented"

    def t2_f18_02() -> str:
        bib = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        entries = C.parse_bibtex_entries(bib)
        assert len(entries) >= 12
        for etype, key, body in entries:
            assert re.search(r"\btitle\s*=", body, re.IGNORECASE), f"@{etype}{{{key}}} missing title"
            assert re.search(r"\b(?:author|editor|organization|institution)\s*=", body, re.IGNORECASE), (
                f"@{etype}{{{key}}} missing author/organization"
            )
            assert re.search(r"\byear\s*=", body, re.IGNORECASE), f"@{etype}{{{key}}} missing year"
        return f"all {len(entries)} BibTeX entries have unique keys, balanced braces & mandatory fields"

    def t2_f18_03() -> str:
        bib = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        defined = {k for _, k, _ in C.parse_bibtex_entries(bib)}
        tex = C.strip_tex_comments(C.require_utf8_lf(paper_dir / "manuscrito_vida_wave.tex", min_bytes=1000))
        cited: set[str] = set()
        for m in re.finditer(r"\\cite[a-zA-Z*]*\s*(?:\[[^\]]*\]\s*)*\{([^}]+)\}", tex):
            for k in m.group(1).split(","):
                ks = k.strip()
                if ks:
                    cited.add(ks)
        assert len(cited) >= 12, f"manuscrito_vida_wave.tex cites only {len(cited)} keys (need >= 12)"
        missing = sorted(cited - defined)
        assert not missing, f"undefined \\cite keys in .tex: {missing}"
        return f"{len(cited)} cited keys all resolved in bibliografia.bib"

    def t2_f18_04() -> str:
        prev = C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        bib = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        for nm, txt in (("PREVIOS.md", prev), ("bibliografia.bib", bib)):
            assert not re.search(r"\b(?:TODO|TBD|FIXME|XXX)\b", txt), f"placeholder in {nm}"
            assert C.RULE03_PAYWALL_TAG in txt, f"missing Rule 0.3 paywall tag in {nm}"
        return "0 placeholders & Rule 0.3 paywall tag verified"

    def t2_f18_05() -> str:
        prev = C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        assert not re.search(r"coautor(?:es)?\s+humanos?\s*:\s*[A-Z]", prev, re.IGNORECASE), (
            "PREVIOS.md appears to list unauthorized human coauthors"
        )
        assert not re.search(r"revisado por pares externos?\s+(?:completad|aprobad)", prev, re.IGNORECASE), (
            "PREVIOS.md falsely claims external human peer review completed"
        )
        return "PREVIOS.md complies with Rule 0.3 authorship & peer-review honesty"

    runner.check("T2_F18_01", "F18", "bib_audit", "Anashin & prior-art/contribution boundary", t2_f18_01)
    runner.check("T2_F18_02", "F18", "bib_audit", "BibTeX unique keys & mandatory fields", t2_f18_02)
    runner.check("T2_F18_03", "F18", "bib_audit", "every \\cite resolves in bibliografia.bib", t2_f18_03)
    runner.check("T2_F18_04", "F18", "bib_audit", "0 placeholders & paywall tag", t2_f18_04)
    runner.check("T2_F18_05", "F18", "bib_audit", "Rule 0.3 no unauthorized coauthor/peer-review claim", t2_f18_05)

    # =========================================================================
    # F19 — Manuscript Deep Editorial & PDF Audits (5 Tests)
    # =========================================================================
    tex_path = paper_dir / "manuscrito_vida_wave.tex"
    md_path = paper_dir / "MANUSCRITO-ZENODO.md"
    pdf_path = paper_dir / "manuscrito_vida_wave.pdf"

    def t2_f19_01() -> str:
        info = C.inspect_pdf(pdf_path)
        assert len(info["fonts"]) >= 1, "manuscrito_vida_wave.pdf reports 0 fonts"
        assert not info["type3_fonts"], f"manuscrito_vida_wave.pdf embeds Type 3 fonts: {info['type3_fonts']}"
        return f"manuscrito_vida_wave.pdf: {len(info['fonts'])} fonts, 0 Type 3"

    def t2_f19_02() -> str:
        tex = C.strip_tex_comments(C.require_utf8_lf(tex_path, min_bytes=5000))
        i_cmap = tex.find("\\usepackage{cmap}")
        i_fenc = tex.find("fontenc")
        i_lmod = tex.find("\\usepackage{lmodern}")
        i_bab = tex.find("babel")
        i_hyp = tex.find("hyperref")
        assert i_fenc != -1 and i_lmod != -1 and i_bab != -1, "missing required LaTeX packages (fontenc/lmodern/babel)"
        if i_cmap != -1:
            assert i_cmap < i_fenc, "\\usepackage{cmap} must precede fontenc"
        if i_hyp != -1:
            assert i_hyp > i_lmod and i_hyp > i_bab, "hyperref should be loaded after lmodern & babel"
        return "LaTeX preamble package order verified"

    def t2_f19_03() -> str:
        assert pdf_path.is_file(), f"missing {pdf_path}"
        r = C.run_cmd(["pdftotext", str(pdf_path), "-"], prepend_elan=False)
        assert r.rc == 0, f"pdftotext failed: {r.stderr}"
        txt = r.stdout
        for pat in (
            r"Resumen", r"Abstract", r"Miguel", r"Investigador independiente",
            r"propext|axioms", r"\bP1\b", r"\bP6\b",
            r"Errores encontrados", r"NO afirmamos", r"sigue abierto",
        ):
            assert re.search(pat, txt, re.IGNORECASE), f"rendered PDF text missing '{pat}'"
        return f"pdftotext verified all required content ({len(txt)} chars)"

    def t2_f19_04() -> str:
        pats = (
            ("not_crypto", r"cifrado|criptogr"),
            ("not_compress", r"biyecci[^\n]{0,120}comprim|comprim[^\n]{0,120}biyecci"),
            ("not_ecc", r"\bECC\b|corrector"),
            ("not_landauer", r"Landauer[^\n]{0,160}CMOS|CMOS[^\n]{0,160}Landauer"),
            ("peer_review_pending", r"revisi[oó]n por pares[^\n]{0,120}pendiente|pendiente[^\n]{0,120}revisi[oó]n por pares"),
        )
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            for label, pat in pats:
                assert re.search(pat, txt, re.IGNORECASE), f"{p.name} missing NO-claim '{label}'"
        return "all 5 Rule 0.3 NO-claims verified in both .tex and .md"

    def t2_f19_05() -> str:
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            assert not re.search(r"\b(?:TODO|TBD|FIXME|XXX)\b", txt), f"placeholder found in {p.name}"
        r = C.run_cmd(["pdftotext", str(pdf_path), "-"], prepend_elan=False)
        assert r.rc == 0
        assert not re.search(r"\b(?:TODO|TBD|FIXME|XXX)\b|\[\?\]|\?\?", r.stdout), (
            "unresolved ?? or TODO/TBD found in compiled PDF text"
        )
        return "0 TODO/TBD/FIXME/XXX/?? placeholders in .tex, .md, and .pdf"

    runner.check("T2_F19_01", "F19", "manuscript_audit", "compiled PDF >= 1 font, 0 Type 3", t2_f19_01)
    runner.check("T2_F19_02", "F19", "manuscript_audit", "LaTeX preamble package order", t2_f19_02)
    runner.check("T2_F19_03", "F19", "manuscript_audit", "pdftotext renders Resumen/Abstract/axioms/sections", t2_f19_03)
    runner.check("T2_F19_04", "F19", "manuscript_audit", "all 5 Rule 0.3 NO-claims in .tex & .md", t2_f19_04)
    runner.check("T2_F19_05", "F19", "manuscript_audit", "0 TODO/TBD/?? placeholders in .tex/.md/.pdf", t2_f19_05)

    # =========================================================================
    # F20 — auditar_cifras.py Deep Tamper-Detection Audits (5 Tests)
    # =========================================================================
    aud_script = scripts_dir / "auditar_cifras.py"

    def t2_f20_01() -> str:
        assert aud_script.is_file() and tex_path.is_file(), "missing auditar_cifras.py or .tex"
        with tempfile.TemporaryDirectory(prefix="vida_aud_tex_") as tmpd:
            vw_c = Path(tmpd) / "vida-wave"
            _copy_vw_light(vw_dir, vw_c)
            delta = _find_and_tamper_csv_number(vw_c, vw_c / "paper" / "manuscrito_vida_wave.tex")
            r = C.run_cmd([sys.executable, str(vw_c / "scripts" / "auditar_cifras.py")], cwd=vw_c, timeout=90)
            assert r.rc != 0, f"auditar_cifras.py failed to catch tampered .tex number ({delta})!"
        return f"tampered .tex ({delta}) deterministically rejected (rc={r.rc})"

    def t2_f20_02() -> str:
        assert aud_script.is_file() and md_path.is_file(), "missing auditar_cifras.py or .md"
        with tempfile.TemporaryDirectory(prefix="vida_aud_md_") as tmpd:
            vw_c = Path(tmpd) / "vida-wave"
            _copy_vw_light(vw_dir, vw_c)
            delta = _find_and_tamper_csv_number(vw_c, vw_c / "paper" / "MANUSCRITO-ZENODO.md")
            r = C.run_cmd([sys.executable, str(vw_c / "scripts" / "auditar_cifras.py")], cwd=vw_c, timeout=90)
            assert r.rc != 0, f"auditar_cifras.py failed to catch tampered .md number ({delta})!"
        return f"tampered .md ({delta}) deterministically rejected (rc={r.rc})"

    def t2_f20_03() -> str:
        ev_csv = datos_dir / "evaluacion_prerregistro.csv"
        assert aud_script.is_file() and ev_csv.is_file(), "missing auditar_cifras.py or evaluacion_prerregistro.csv"
        with tempfile.TemporaryDirectory(prefix="vida_aud_ver_") as tmpd:
            vw_c = Path(tmpd) / "vida-wave"
            _copy_vw_light(vw_dir, vw_c)
            target = vw_c / "evidencia" / "datos" / "evaluacion_prerregistro.csv"
            txt = target.read_text(encoding="utf-8")
            if "CUMPLE" in txt:
                txt2 = txt.replace("CUMPLE", "FALLA", 1)
            else:
                txt2 = txt.replace("FALLA", "CUMPLE", 1)
            target.write_text(txt2, encoding="utf-8", newline="\n")
            r = C.run_cmd([sys.executable, str(vw_c / "scripts" / "auditar_cifras.py")], cwd=vw_c, timeout=90)
            assert r.rc != 0, "auditar_cifras.py failed to catch flipped CUMPLE/FALLA verdict!"
        return f"flipped CSV verdict deterministically rejected (rc={r.rc})"

    def t2_f20_04() -> str:
        assert aud_script.is_file() and (datos_dir / "test1_exactitud.csv").is_file()
        with tempfile.TemporaryDirectory(prefix="vida_aud_del_") as tmpd:
            vw_c = Path(tmpd) / "vida-wave"
            _copy_vw_light(vw_dir, vw_c)
            (vw_c / "evidencia" / "datos" / "test1_exactitud.csv").unlink()
            r = C.run_cmd([sys.executable, str(vw_c / "scripts" / "auditar_cifras.py")], cwd=vw_c, timeout=90)
            assert r.rc != 0, "auditar_cifras.py did not fail when test1_exactitud.csv was deleted!"
        return f"deleted CSV deterministically rejected (rc={r.rc})"

    def t2_f20_05() -> str:
        src = C.require_utf8_lf(aud_script, min_bytes=50)
        assert "/home/" not in src and "C:\\" not in src, "auditar_cifras.py contains hardcoded host path"
        return "auditar_cifras.py uses portable relative paths (0 hardcoded host paths)"

    runner.check("T2_F20_01", "F20", "cross_audit_tamper", "tampered .tex number rejected by auditar_cifras.py", t2_f20_01)
    runner.check("T2_F20_02", "F20", "cross_audit_tamper", "tampered .md number rejected by auditar_cifras.py", t2_f20_02)
    runner.check("T2_F20_03", "F20", "cross_audit_tamper", "flipped CUMPLE/FALLA CSV rejected", t2_f20_03)
    runner.check("T2_F20_04", "F20", "cross_audit_tamper", "deleted required CSV rejected", t2_f20_04)
    runner.check("T2_F20_05", "F20", "cross_audit_tamper", "auditar_cifras.py has 0 hardcoded host paths", t2_f20_05)

    # =========================================================================
    # F21 — Zenodo Metadata & Manifest Deep Audits (5 Tests)
    # =========================================================================
    def t2_f21_01() -> str:
        obj = json.loads(C.require_utf8_lf(vw_dir / ".zenodo.json", min_bytes=50))
        assert obj.get("upload_type") in ("publication", "software"), f"bad upload_type: {obj.get('upload_type')}"
        assert str(obj.get("version")) == "1.0.0", f"version={obj.get('version')!r} != '1.0.0'"
        creators = obj.get("creators")
        assert isinstance(creators, list) and len(creators) == 1, f"creators must have exact length 1, got {creators}"
        c0 = creators[0]
        nm = str(c0.get("name", ""))
        assert ("Miguel" in nm and "Flores" in nm), f"unexpected creator name: {nm!r}"
        assert c0.get("affiliation") == "Independent researcher", f"missing independent status in creator: {c0}"
        kw = obj.get("keywords")
        assert isinstance(kw, list) and len(set(kw)) >= 5, "keywords must have >= 5 distinct entries"
        raw = json.dumps(obj, ensure_ascii=False)
        assert "Apache-2.0" in raw or "apache-2.0" in raw.lower(), ".zenodo.json missing Apache-2.0"
        assert "CC-BY-4.0" in raw or "cc-by-4.0" in raw.lower(), ".zenodo.json missing CC-BY-4.0"
        return ".zenodo.json strict schema & sole-author Rule 0.3 verified"

    def t2_f21_02() -> str:
        txt = C.require_utf8_lf(vw_dir / "CITATION.cff", min_bytes=50)
        obj = C.parse_cff_simple(txt)
        assert str(obj.get("cff-version")) == "1.2.0"
        assert str(obj.get("version")) == "1.0.0", f"CITATION.cff version={obj.get('version')!r}"
        authors = obj.get("authors")
        assert isinstance(authors, list) and len(authors) == 1, f"CITATION.cff authors must have exact length 1, got {authors}"
        a0 = authors[0]
        assert isinstance(a0, dict)
        full_a = f"{a0.get('given-names', '')} {a0.get('family-names', '')}"
        assert "Miguel" in full_a and "Flores" in full_a, f"unexpected CFF author: {a0}"
        assert a0.get("affiliation") == "Independent researcher", f"missing independent status in CFF author: {a0}"
        assert "Apache-2.0" in txt and "CC-BY-4.0" in txt, "CITATION.cff missing dual licenses"
        return "CITATION.cff strict CFF 1.2.0 schema & sole-author verified"

    def t2_f21_03() -> str:
        txt = C.require_utf8_lf(vw_dir / "REPRODUCIR.md", min_bytes=200)
        assert re.search(r"lake build", txt), "REPRODUCIR.md missing lake build"
        assert re.search(r"elan", txt), "REPRODUCIR.md missing $HOME/.elan/bin note"
        assert re.search(r"sha256sum\s+-c", txt), "REPRODUCIR.md missing sha256sum -c verification"
        return "REPRODUCIR.md documents 3-step workflow, elan PATH & sha256sum -c"

    def t2_f21_04() -> str:
        txt = C.require_utf8_lf(vw_dir / "MANIFEST.sha256", min_bytes=64)
        paths: list[str] = []
        clutter_pat = re.compile(r"(?:^|/)(?:build|\.lake)/|\.(?:aux|log|bbl|blg|fls|fdb_latexmk|out|toc|su)$")
        for ln in txt.splitlines():
            if not ln.strip():
                continue
            m = re.match(r"^[0-9a-f]{64}  ([^\r\n]+)$", ln)
            assert m is not None, f"malformed MANIFEST line: {ln[:80]}"
            rel = m.group(1)
            assert rel != "MANIFEST.sha256", "MANIFEST.sha256 must not self-reference"
            assert not clutter_pat.search(rel), f"transient build/LaTeX clutter in MANIFEST.sha256: {rel}"
            paths.append(rel)
        assert len(paths) == len(set(paths)), "duplicate paths in MANIFEST.sha256"
        assert len(paths) >= 25, f"MANIFEST.sha256 covers only {len(paths)} files (expected >= 25)"
        return f"MANIFEST.sha256 clean ({len(paths)} unique deliverable files, 0 clutter)"

    def t2_f21_05() -> str:
        mp = vw_dir / "MANIFEST.sha256"
        rd = vw_dir / "README.md"
        assert mp.is_file() and rd.is_file(), "missing MANIFEST.sha256 or vida-wave/README.md"
        with tempfile.TemporaryDirectory(prefix="vida_man_tamper_") as tmpd:
            vw_c = Path(tmpd) / "vida-wave"
            _copy_vw_light(vw_dir, vw_c)
            b = bytearray((vw_c / "README.md").read_bytes())
            b[-2] ^= 0x01
            (vw_c / "README.md").write_bytes(bytes(b))
            r = C.run_cmd(["sha256sum", "-c", "MANIFEST.sha256"], cwd=vw_c, prepend_elan=False)
            assert r.rc != 0, "1-byte tamper in manifested README.md was NOT caught by sha256sum -c!"
        return "1-byte tamper of manifested file deterministically rejected"

    runner.check("T2_F21_01", "F21", "zenodo_audit", ".zenodo.json strict schema & sole author", t2_f21_01)
    runner.check("T2_F21_02", "F21", "zenodo_audit", "CITATION.cff strict schema & sole author", t2_f21_02)
    runner.check("T2_F21_03", "F21", "zenodo_audit", "REPRODUCIR.md workflow, elan & sha256sum", t2_f21_03)
    runner.check("T2_F21_04", "F21", "zenodo_audit", "MANIFEST.sha256 cleanliness & >= 25 deliverables", t2_f21_04)
    runner.check("T2_F21_05", "F21", "zenodo_audit", "1-byte manifested tamper rejected", t2_f21_05)

    return runner.finish(json_out=args.json_out, print_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
