#!/usr/bin/env python3
"""Tier 1 Package, Formal, Evidence & Open Science E2E Tests (65 checks: 5 x 13 features)."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_py_common as C  # noqa: E402


def main() -> int:
    parser = C.build_arg_parser("VIDA-Wave v1.0.0 Tier 1 Package/Formal/Evidence E2E Suite")
    args = parser.parse_args()
    repo_root, vw_dir, _build_dir = C.resolve_paths(args)

    runner = C.TestRunner(
        suite="tier1_pkg",
        tier=1,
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

    # Lazy caches so --filter works cleanly on any single check without duplicate subprocesses
    lake_cache: dict[str, object] = {}
    audit_cache: dict[str, object] = {}

    def ensure_lake_build() -> C.CmdResult:
        if "res" not in lake_cache:
            if not lean_dir.is_dir():
                lake_cache["res"] = C.CmdResult(1, "", "", f"missing directory: {lean_dir}")
            else:
                lake_cache["res"] = C.run_cmd(["lake", "build"], cwd=lean_dir, timeout=240, prepend_elan=True)
        return lake_cache["res"]  # type: ignore[return-value]

    def find_olean(mod_name: str) -> Path | None:
        lib_dir = lean_dir / ".lake" / "build" / "lib"
        if not lib_dir.is_dir():
            return None
        for p in lib_dir.rglob(f"{mod_name}.olean"):
            if p.is_file():
                return p
        return None

    def run_auditar_once() -> dict[str, object]:
        if "ran" not in audit_cache:
            script = scripts_dir / "auditar_cifras.py"
            if not script.is_file():
                audit_cache["ran"] = {"error": f"missing script: {script}"}
                return audit_cache["ran"]  # type: ignore[return-value]
            watched: list[Path] = []
            for csv_name in C.REQUIRED_CSVS:
                p = datos_dir / csv_name
                if p.is_file():
                    watched.append(p)
            for p in (paper_dir / "manuscrito_vida_wave.tex", paper_dir / "MANUSCRITO-ZENODO.md"):
                if p.is_file():
                    watched.append(p)
            before = {str(p): C.sha256_file(p) for p in watched}
            res = C.run_cmd([sys.executable, str(script)], cwd=vw_dir, timeout=120, prepend_elan=True)
            after = {str(p): C.sha256_file(p) for p in watched if p.is_file()}
            audit_cache["ran"] = {
                "error": None,
                "res": res,
                "before": before,
                "after": after,
            }
        return audit_cache["ran"]  # type: ignore[return-value]

    # =========================================================================
    # F01 — Non-Destructive Repo Isolation & Root Cleanup (5 Tests)
    # =========================================================================
    def f01_01() -> str:
        chk = C.run_cmd(["git", "rev-parse", "--is-inside-work-tree"], cwd=repo_root, prepend_elan=False)
        assert chk.rc == 0 and chk.stdout.strip() == "true", f"not a git work tree: {repo_root}"
        ls = C.run_cmd(["git", "ls-files"], cwd=repo_root, prepend_elan=False)
        assert ls.rc == 0, f"git ls-files failed: {ls.stderr}"
        tracked = {ln.strip() for ln in ls.stdout.splitlines() if ln.strip()}
        missing_idx = sorted(C.ORIGINAL_TRACKED_47 - tracked)
        assert not missing_idx, f"missing originally tracked files from git index: {missing_idx[:5]}"
        missing_disk = [f for f in sorted(C.ORIGINAL_TRACKED_47) if not (repo_root / f).is_file()]
        assert not missing_disk, f"missing tracked files on disk: {missing_disk[:5]}"
        return f"47/47 originally tracked files present (index total={len(tracked)})"

    def f01_02() -> str:
        d1 = C.run_cmd(["git", "diff", "--name-only", "HEAD"], cwd=repo_root, prepend_elan=False)
        d2 = C.run_cmd(["git", "diff", "--cached", "--name-only"], cwd=repo_root, prepend_elan=False)
        assert d1.rc == 0 and d2.rc == 0, f"git diff failed: {d1.stderr} {d2.stderr}"
        changed = {ln.strip() for ln in (d1.stdout + "\n" + d2.stdout).splitlines() if ln.strip()}
        viol = sorted(changed & C.FROZEN_NON_README_46)
        assert not viol, f"frozen tracked files modified: {viol}"
        return "0 diffs across all 46 non-README tracked files"

    def f01_03() -> str:
        leftovers = [name for name in C.CLEANED_ROOT_ITEMS_5 if (repo_root / name).exists()]
        assert not leftovers, f"superseded pre-follow-up root items still exist: {leftovers}"
        return "all 5 superseded root items absent"

    def f01_04() -> str:
        missing = [d for d in C.REQUIRED_SUBDIRS_10 if not (vw_dir / d).is_dir()]
        assert not missing, f"missing vida-wave subdirectories: {missing}"
        gi = C.require_utf8_lf(vw_dir / ".gitignore", min_bytes=20)
        for pat in ("build/", "lean/.lake/", "*.su", "paper/*.aux"):
            assert pat in gi, f"vida-wave/.gitignore missing pattern '{pat}'"
        for line in gi.splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                assert s not in ("*.csv", "*.png", "*.pdf", "*.tex", "*.md"), (
                    f"vida-wave/.gitignore must not ignore deliverables ('{s}')"
                )
        return "10/10 vida-wave subdirs and scoped .gitignore verified"

    def f01_05() -> str:
        for rel, expected in C.SEALED_LEGACY_PYTHON_SHA256.items():
            p = repo_root / rel
            assert p.is_file(), f"missing sealed legacy file: {rel}"
            got = C.sha256_file(p)
            assert got == expected, f"SHA-256 mismatch on {rel}: {got} != {expected}"
        return "3/3 sealed legacy python/*.py SHA-256 hashes match"

    runner.check("T1_F01_01", "F01", "repo_isolation", "47 tracked files present", f01_01)
    runner.check("T1_F01_02", "F01", "repo_isolation", "0 diffs on 46 non-README tracked files", f01_02)
    runner.check("T1_F01_03", "F01", "repo_isolation", "5 superseded root items absent", f01_03)
    runner.check("T1_F01_04", "F01", "repo_isolation", "10 vida-wave subdirs and .gitignore", f01_04)
    runner.check("T1_F01_05", "F01", "repo_isolation", "3 sealed legacy python SHA-256s", f01_05)

    # =========================================================================
    # F02 — Toolchain Provisioning (5 Tests)
    # =========================================================================
    def f02_01() -> str:
        for tool in ("gcc", "nm", "objdump", "make"):
            r = C.run_cmd([tool, "--version"], prepend_elan=False)
            assert r.rc == 0, f"{tool} unavailable: {r.error or r.stderr}"
        return "gcc, nm, objdump, make available"

    def f02_02() -> str:
        rl = C.run_cmd(["lean", "--version"], prepend_elan=True)
        rk = C.run_cmd(["lake", "--version"], prepend_elan=True)
        assert rl.rc == 0, f"lean unavailable: {rl.error or rl.stderr}"
        assert rk.rc == 0, f"lake unavailable: {rk.error or rk.stderr}"
        assert "4.37.1" in rl.stdout, f"unexpected lean version: {rl.stdout.strip()}"
        return f"lean={rl.stdout.splitlines()[0].strip()}"

    def f02_03() -> str:
        assert sys.version_info >= (3, 10), f"python3 too old: {sys.version}"
        for tool in ("sha256sum", "git"):
            r = C.run_cmd([tool, "--version"], prepend_elan=False)
            assert r.rc == 0, f"{tool} unavailable: {r.error or r.stderr}"
        return f"python={sys.version_info.major}.{sys.version_info.minor}, sha256sum, git OK"

    def f02_04() -> str:
        for tool in ("pdflatex", "bibtex", "latexmk", "chktex"):
            r = C.run_cmd([tool, "--version"], prepend_elan=False)
            assert r.rc == 0, f"{tool} unavailable: {r.error or r.stderr}"
        return "pdflatex, bibtex, latexmk, chktex available"

    def f02_05() -> str:
        for tool in ("pdfinfo", "pdffonts", "pdftotext"):
            r = C.run_cmd([tool, "-v"], prepend_elan=False)
            assert r.rc == 0, f"{tool} unavailable: {r.error or r.stderr}"
        return "pdfinfo, pdffonts, pdftotext available"

    runner.check("T1_F02_01", "F02", "toolchain", "C11 & binutils tools available", f02_01)
    runner.check("T1_F02_02", "F02", "toolchain", "Lean 4.37.1 & Lake available", f02_02)
    runner.check("T1_F02_03", "F02", "toolchain", "Python 3.10+, sha256sum, git available", f02_03)
    runner.check("T1_F02_04", "F02", "toolchain", "TeX Live editorial tools available", f02_04)
    runner.check("T1_F02_05", "F02", "toolchain", "Poppler PDF tools available", f02_05)

    # =========================================================================
    # F03 — Dual Open Science Licenses (5 Tests)
    # =========================================================================
    def f03_01() -> str:
        txt = C.require_utf8_lf(vw_dir / "LICENSE-CODE", min_bytes=10000)
        return f"LICENSE-CODE present ({len(txt.encode('utf-8'))} B, UTF-8 LF)"

    def f03_02() -> str:
        txt = C.require_utf8_lf(vw_dir / "LICENSE-CODE", min_bytes=10000)
        for marker in (
            "Apache License",
            "Version 2.0, January 2004",
            "http://www.apache.org/licenses/",
            "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION",
            "END OF TERMS AND CONDITIONS",
            "SPDX-License-Identifier: Apache-2.0",
        ):
            assert marker in txt, f"LICENSE-CODE missing canonical marker '{marker}'"
        return "Apache-2.0 canonical header & SPDX verified"

    def f03_03() -> str:
        txt = C.require_utf8_lf(vw_dir / "LICENSE-DOCS", min_bytes=15000)
        return f"LICENSE-DOCS present ({len(txt.encode('utf-8'))} B, UTF-8 LF)"

    def f03_04() -> str:
        txt = C.require_utf8_lf(vw_dir / "LICENSE-DOCS", min_bytes=15000)
        for marker in (
            "Attribution 4.0 International",
            "Creative Commons Corporation",
            "Section 1",
            "Section 8",
            "SPDX-License-Identifier: CC-BY-4.0",
        ):
            assert marker in txt, f"LICENSE-DOCS missing canonical marker '{marker}'"
        return "CC-BY-4.0 canonical header & SPDX verified"

    def f03_05() -> str:
        lc = C.require_utf8_lf(vw_dir / "LICENSE-CODE", min_bytes=10000)
        ld = C.require_utf8_lf(vw_dir / "LICENSE-DOCS", min_bytes=15000)
        for name, txt in (("LICENSE-CODE", lc), ("LICENSE-DOCS", ld)):
            assert "Miguel Elías Flores" in txt, f"{name} missing sole author attribution"
            notice = "Copyright 2026" if name == "LICENSE-CODE" else "Autor:"
            assert f"{notice} Miguel Elías Flores" in txt, f"{name} missing personal attribution"
            assert "vida-wave/" in txt, f"{name} missing standalone vida-wave/ scope"
        return "both licenses credit Miguel Elías Flores within vida-wave/"

    runner.check("T1_F03_01", "F03", "dual_licenses", "LICENSE-CODE full file exists", f03_01)
    runner.check("T1_F03_02", "F03", "dual_licenses", "LICENSE-CODE Apache-2.0 canonical text", f03_02)
    runner.check("T1_F03_03", "F03", "dual_licenses", "LICENSE-DOCS full file exists", f03_03)
    runner.check("T1_F03_04", "F03", "dual_licenses", "LICENSE-DOCS CC-BY-4.0 canonical text", f03_04)
    runner.check("T1_F03_05", "F03", "dual_licenses", "Dual license author & scope attribution", f03_05)

    # =========================================================================
    # F04 — SHA-256 Sealed Preregistration P1..P6 (5 Tests)
    # =========================================================================
    prereg_md = inf_dir / "PREDICCIONES-SELLADAS.md"
    prereg_sha = inf_dir / "PREDICCIONES-SELLADAS.sha256"

    def f04_01() -> str:
        md = C.require_utf8_lf(prereg_md, min_bytes=5000)
        sh = C.require_utf8_lf(prereg_sha, min_bytes=64)
        lines = [ln for ln in sh.splitlines() if ln.strip()]
        assert len(lines) == 1, f"expected 1 line in PREDICCIONES-SELLADAS.sha256, got {len(lines)}"
        return f"PREDICCIONES-SELLADAS.md ({len(md.encode('utf-8'))} B) + .sha256 present"

    def f04_02() -> str:
        assert prereg_sha.is_file(), f"missing {prereg_sha}"
        r = C.run_cmd(["sha256sum", "-c", "evidencia/informes/PREDICCIONES-SELLADAS.sha256"],
                      cwd=vw_dir, prepend_elan=False)
        assert r.rc == 0, f"sha256sum -c failed: {r.stdout} {r.stderr}"
        assert "evidencia/informes/PREDICCIONES-SELLADAS.md: OK" in r.stdout, (
            f"unexpected sha256sum output: {r.stdout.strip()}"
        )
        return "sha256sum -c PREDICCIONES-SELLADAS.sha256: OK"

    def f04_03() -> str:
        assert prereg_md.is_file(), f"missing {prereg_md}"
        got = C.sha256_file(prereg_md)
        assert got == C.FROZEN_PREREG_SHA256, (
            f"PREDICCIONES-SELLADAS.md digest mismatch: {got} != {C.FROZEN_PREREG_SHA256}"
        )
        return f"immutable M1 SHA-256 verified ({got[:16]}...)"

    def f04_04() -> str:
        txt = C.require_utf8_lf(prereg_md, min_bytes=5000)
        for i in range(1, 7):
            assert re.search(rf"\bP{i}\b", txt), f"PREDICCIONES-SELLADAS.md missing P{i}"
        assert "CUMPLE" in txt and "FALLA" in txt, "missing literal CUMPLE/FALLA criteria"
        assert "2026-12-25T16:29:39Z" in txt, "missing sealed UTC timestamp 2026-12-25T16:29:39Z"
        return "P1..P6, CUMPLE/FALLA criteria, and UTC seal timestamp verified"

    def f04_05() -> str:
        txt = C.require_utf8_lf(prereg_md, min_bytes=5000)
        assert "Miguel Elías Flores" in txt, "missing preregistration author"
        assert re.search(r"pre-implementaci[oó]n", txt, re.IGNORECASE), "missing pre-implementation attestation"
        assert re.search(r"NO-afirmaciones|NO afirmamos", txt, re.IGNORECASE), "missing NO-claims block"
        return "Rule 0.3 author, pre-implementation attestation & NO-claims verified"

    runner.check("T1_F04_01", "F04", "preregistration", "PREDICCIONES-SELLADAS .md & .sha256 exist", f04_01)
    runner.check("T1_F04_02", "F04", "preregistration", "sha256sum -c verifies seal", f04_02)
    runner.check("T1_F04_03", "F04", "preregistration", "exact immutable M1 SHA-256 digest", f04_03)
    runner.check("T1_F04_04", "F04", "preregistration", "P1..P6 criteria & UTC timestamp", f04_04)
    runner.check("T1_F04_05", "F04", "preregistration", "author, pre-impl attestation & NO-claims", f04_05)

    # =========================================================================
    # F13 — Lean 4 CaracterizacionF.lean & Lake Project (5 Tests)
    # =========================================================================
    def f13_01() -> str:
        tc = C.require_utf8_lf(lean_dir / "lean-toolchain", min_bytes=10).strip()
        assert tc == C.PINNED_LEAN_TOOLCHAIN, f"lean-toolchain='{tc}' != '{C.PINNED_LEAN_TOOLCHAIN}'"
        return f"lean-toolchain == {tc}"

    def f13_02() -> str:
        lf_toml = lean_dir / "lakefile.toml"
        lf_lean = lean_dir / "lakefile.lean"
        lf = lf_toml if lf_toml.is_file() else (lf_lean if lf_lean.is_file() else None)
        assert lf is not None, f"missing lakefile.toml or lakefile.lean in {lean_dir}"
        txt = C.require_utf8_lf(lf, min_bytes=20)
        assert "VidaWave" in txt, f"{lf.name} does not reference VidaWave"
        assert "mathlib" not in txt.lower(), f"{lf.name} must NOT depend on mathlib"
        return f"{lf.name} valid zero-Mathlib Lake project"

    def f13_03() -> str:
        p, imp = C.resolve_lean_module_file(lean_dir, "CaracterizacionF")
        assert p is not None, "missing CaracterizacionF.lean"
        C.require_utf8_lf(p, min_bytes=50)
        root_txt = C.strip_lean_comments_and_strings(C.require_utf8_lf(lean_dir / "VidaWave.lean", min_bytes=10))
        assert re.search(rf"(?m)^\s*import\s+(?:VidaWave\.)?CaracterizacionF\b", root_txt), (
            "VidaWave.lean does not import CaracterizacionF"
        )
        return f"{p.name} present and imported as {imp}"

    def f13_04() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "CaracterizacionF")
        assert p is not None, "missing CaracterizacionF.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        decls = C.parse_lean_theorem_names(stripped)
        missing = [t for t in C.REQUIRED_LEAN_THEOREMS["CaracterizacionF"] if t not in decls]
        assert not missing, f"CaracterizacionF.lean missing theorems: {missing}"
        return "8/8 CaracterizacionF contract theorems declared"

    def f13_05() -> str:
        res = ensure_lake_build()
        assert res.rc == 0, f"lake build failed (rc={res.rc}): {(res.stderr or res.stdout or res.error or '')[:200]}"
        combined = res.stdout + "\n" + res.stderr
        assert "declaration uses 'sorry'" not in combined, "lake build emitted sorry warning"
        assert find_olean("VidaWave") is not None, "missing compiled VidaWave.olean"
        assert find_olean("CaracterizacionF") is not None, "missing compiled CaracterizacionF.olean"
        ax_txt = C.require_utf8_lf(lean_dir / "AXIOMAS_VERIFICADOS.txt", min_bytes=20)
        assert "axioms" in ax_txt.lower(), "AXIOMAS_VERIFICADOS.txt missing axiom lines"
        return "lake build exit 0, CaracterizacionF.olean & AXIOMAS_VERIFICADOS.txt present"

    runner.check("T1_F13_01", "F13", "lean_caracterizacion", "lean-toolchain pinned v4.37.1", f13_01)
    runner.check("T1_F13_02", "F13", "lean_caracterizacion", "zero-Mathlib lakefile present", f13_02)
    runner.check("T1_F13_03", "F13", "lean_caracterizacion", "CaracterizacionF.lean exists & imported", f13_03)
    runner.check("T1_F13_04", "F13", "lean_caracterizacion", "8 CaracterizacionF theorems declared", f13_04)
    runner.check("T1_F13_05", "F13", "lean_caracterizacion", "lake build & .olean & AXIOMAS_VERIFICADOS", f13_05)

    # =========================================================================
    # F14 — Lean 4 LiftingExacto.lean (5 Tests)
    # =========================================================================
    def f14_01() -> str:
        p, imp = C.resolve_lean_module_file(lean_dir, "LiftingExacto")
        assert p is not None, "missing LiftingExacto.lean"
        C.require_utf8_lf(p, min_bytes=50)
        root_txt = C.strip_lean_comments_and_strings(C.require_utf8_lf(lean_dir / "VidaWave.lean", min_bytes=10))
        assert re.search(rf"(?m)^\s*import\s+(?:VidaWave\.)?LiftingExacto\b", root_txt), (
            "VidaWave.lean does not import LiftingExacto"
        )
        return f"{p.name} present and imported as {imp}"

    def f14_02() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "LiftingExacto")
        assert p is not None, "missing LiftingExacto.lean"
        decls = C.parse_lean_theorem_names(C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50)))
        req = ("lift_inv_fwd", "lift_fwd_inv", "lift_bounds")
        missing = [t for t in req if t not in decls]
        assert not missing, f"LiftingExacto.lean missing pairwise theorems: {missing}"
        return "pairwise lifting theorems (3/3) declared"

    def f14_03() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "LiftingExacto")
        assert p is not None, "missing LiftingExacto.lean"
        decls = C.parse_lean_theorem_names(C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50)))
        assert "multichannel_lift_inv_fwd" in decls, "missing multichannel_lift_inv_fwd"
        return "multichannel_lift_inv_fwd declared"

    def f14_04() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "LiftingExacto")
        assert p is not None, "missing LiftingExacto.lean"
        decls = C.parse_lean_theorem_names(C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50)))
        for t in ("lpc_decode_encode", "lpc_zero_input_lyapunov"):
            assert t in decls, f"LiftingExacto.lean missing {t}"
        return "lpc_decode_encode & lpc_zero_input_lyapunov declared"

    def f14_05() -> str:
        res = ensure_lake_build()
        assert res.rc == 0, f"lake build failed: {(res.stderr or res.error or '')[:180]}"
        assert find_olean("LiftingExacto") is not None, "missing compiled LiftingExacto.olean"
        p, _ = C.resolve_lean_module_file(lean_dir, "LiftingExacto")
        assert p is not None, "missing LiftingExacto.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        assert not re.search(r"(?<![A-Za-z0-9_'.])(sorry|admit|sorryAx)(?![A-Za-z0-9_'])", stripped), (
            "LiftingExacto.lean contains sorry/admit"
        )
        return "LiftingExacto.olean compiled with 0 sorry/admit"

    runner.check("T1_F14_01", "F14", "lean_lifting", "LiftingExacto.lean exists & imported", f14_01)
    runner.check("T1_F14_02", "F14", "lean_lifting", "pairwise lift theorems declared", f14_02)
    runner.check("T1_F14_03", "F14", "lean_lifting", "multichannel_lift_inv_fwd declared", f14_03)
    runner.check("T1_F14_04", "F14", "lean_lifting", "LPC & Lyapunov theorems declared", f14_04)
    runner.check("T1_F14_05", "F14", "lean_lifting", "LiftingExacto.olean compiled cleanly", f14_05)

    # =========================================================================
    # F15 — Lean 4 ZigZag.lean (5 Tests)
    # =========================================================================
    def f15_01() -> str:
        p, imp = C.resolve_lean_module_file(lean_dir, "ZigZag")
        assert p is not None, "missing ZigZag.lean"
        C.require_utf8_lf(p, min_bytes=50)
        root_txt = C.strip_lean_comments_and_strings(C.require_utf8_lf(lean_dir / "VidaWave.lean", min_bytes=10))
        assert re.search(rf"(?m)^\s*import\s+(?:VidaWave\.)?ZigZag\b", root_txt), (
            "VidaWave.lean does not import ZigZag"
        )
        return f"{p.name} present and imported as {imp}"

    def f15_02() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "ZigZag")
        assert p is not None, "missing ZigZag.lean"
        decls = C.parse_lean_theorem_names(C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50)))
        missing = [t for t in C.REQUIRED_LEAN_THEOREMS["ZigZag"] if t not in decls]
        assert not missing, f"ZigZag.lean missing theorems: {missing}"
        return "3/3 ZigZag contract theorems declared"

    def f15_03() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "ZigZag")
        assert p is not None, "missing ZigZag.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        assert "BitVec" in stripped, "ZigZag.lean does not use BitVec formulation"
        return "ZigZag.lean uses BitVec formulation"

    def f15_04() -> str:
        p, _ = C.resolve_lean_module_file(lean_dir, "ZigZag")
        assert p is not None, "missing ZigZag.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        assert re.search(r"BitVec\s+32|\b32\b", stripped) and re.search(r"BitVec\s+64|\b64\b", stripped), (
            "ZigZag.lean missing explicit 32-bit and 64-bit instantiations"
        )
        return "32-bit and 64-bit ZigZag instantiations present"

    def f15_05() -> str:
        res = ensure_lake_build()
        assert res.rc == 0, f"lake build failed: {(res.stderr or res.error or '')[:180]}"
        assert find_olean("ZigZag") is not None, "missing compiled ZigZag.olean"
        p, _ = C.resolve_lean_module_file(lean_dir, "ZigZag")
        assert p is not None, "missing ZigZag.lean"
        stripped = C.strip_lean_comments_and_strings(C.require_utf8_lf(p, min_bytes=50))
        assert not re.search(r"(?<![A-Za-z0-9_'.])(sorry|admit|sorryAx)(?![A-Za-z0-9_'])", stripped), (
            "ZigZag.lean contains sorry/admit"
        )
        return "ZigZag.olean compiled with 0 sorry/admit"

    runner.check("T1_F15_01", "F15", "lean_zigzag", "ZigZag.lean exists & imported", f15_01)
    runner.check("T1_F15_02", "F15", "lean_zigzag", "3 ZigZag contract theorems declared", f15_02)
    runner.check("T1_F15_03", "F15", "lean_zigzag", "BitVec formulation present", f15_03)
    runner.check("T1_F15_04", "F15", "lean_zigzag", "w=32 and w=64 instantiations present", f15_04)
    runner.check("T1_F15_05", "F15", "lean_zigzag", "ZigZag.olean compiled cleanly", f15_05)

    # =========================================================================
    # F16 — Automated Experimental Battery & CSVs (5 Tests)
    # =========================================================================
    def f16_01() -> str:
        for rel in ("Makefile", "tests/test_vidawave_suite.c", "bench/bench_vidawave.c", "scripts/build_and_verify.py"):
            C.require_utf8_lf(vw_dir / rel, min_bytes=50)
        ast.parse(C.require_utf8_lf(scripts_dir / "build_and_verify.py", min_bytes=50))
        return "Makefile, suite/bench C sources, and build_and_verify.py valid"

    def f16_02() -> str:
        missing = [name for name in C.REQUIRED_CSVS if not (datos_dir / name).is_file()]
        assert not missing, f"missing required CSVs: {missing}"
        for name in C.REQUIRED_CSVS:
            C.require_utf8_lf(datos_dir / name, min_bytes=10)
        return "9/9 required CSV files present & valid UTF-8 LF"

    def f16_03() -> str:
        C.require_utf8_lf(inf_dir / "EVALUACION-PRERREGISTRO.md", min_bytes=100)
        C.require_utf8_lf(inf_dir / "LEAN-AXIOMAS.txt", min_bytes=20)
        return "EVALUACION-PRERREGISTRO.md & LEAN-AXIOMAS.txt present"

    def f16_04() -> str:
        total_rows = 0
        for name in C.REQUIRED_CSVS:
            _, rows = C.parse_csv_strict(datos_dir / name, min_rows=1)
            total_rows += len(rows)
        return f"9/9 CSVs valid rectangular UTF-8 tables ({total_rows} total rows, 0 NaN/Inf/TODO)"

    def f16_05() -> str:
        verdicts = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        summary = " ".join(f"{k}={verdicts[k]}" for k in sorted(verdicts))
        return f"P1..P6 literal verdicts: {summary}"

    runner.check("T1_F16_01", "F16", "experimental_csv", "Makefile, suite, bench & build_and_verify.py", f16_01)
    runner.check("T1_F16_02", "F16", "experimental_csv", "9 required CSV deliverables present", f16_02)
    runner.check("T1_F16_03", "F16", "experimental_csv", "EVALUACION-PRERREGISTRO.md & LEAN-AXIOMAS.txt", f16_03)
    runner.check("T1_F16_04", "F16", "experimental_csv", "all 9 CSVs rectangular & finite", f16_04)
    runner.check("T1_F16_05", "F16", "experimental_csv", "evaluacion_prerregistro.csv grades P1..P6", f16_05)

    # =========================================================================
    # F17 — Editorial-Grade Figures from CSVs (5 Tests)
    # =========================================================================
    def f17_01() -> str:
        src = C.require_utf8_lf(scripts_dir / "generar_figuras.py", min_bytes=50)
        ast.parse(src)
        return "scripts/generar_figuras.py parses cleanly"

    def f17_02() -> str:
        missing = [f"{f}.png" for f in C.REQUIRED_FIGURES if not (fig_dir / f"{f}.png").is_file()]
        assert not missing, f"missing PNG figures: {missing}"
        return "4/4 PNG figures exist"

    def f17_03() -> str:
        missing = [f"{f}.pdf" for f in C.REQUIRED_FIGURES if not (fig_dir / f"{f}.pdf").is_file()]
        assert not missing, f"missing PDF figures: {missing}"
        return "4/4 vector PDF figures exist"

    def f17_04() -> str:
        dims = []
        for f in C.REQUIRED_FIGURES:
            info = C.inspect_png(fig_dir / f"{f}.png")
            assert info["width"] >= 600 and info["height"] >= 400, (
                f"{f}.png too small: {info['width']}x{info['height']}"
            )
            dims.append(f"{info['width']}x{info['height']}")
        return f"4/4 PNGs valid CRC+IHDR ({', '.join(dims)})"

    def f17_05() -> str:
        for f in C.REQUIRED_FIGURES:
            info = C.inspect_pdf(fig_dir / f"{f}.pdf")
            assert info["pages"] >= 1, f"{f}.pdf has 0 pages"
        return "4/4 figure PDFs valid (%PDF-/%%EOF, Pages >= 1)"

    runner.check("T1_F17_01", "F17", "figures", "generar_figuras.py valid syntax", f17_01)
    runner.check("T1_F17_02", "F17", "figures", "4 PNG figures exist", f17_02)
    runner.check("T1_F17_03", "F17", "figures", "4 vector PDF figures exist", f17_03)
    runner.check("T1_F17_04", "F17", "figures", "4 PNGs valid CRC-32 & IHDR >= 600x400", f17_04)
    runner.check("T1_F17_05", "F17", "figures", "4 figure PDFs valid via pdfinfo", f17_05)

    # =========================================================================
    # F18 — Rule 0.3 Bibliographic Audit (5 Tests)
    # =========================================================================
    def f18_01() -> str:
        C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        return "PREVIOS.md and paper/bibliografia.bib present"

    def f18_02() -> str:
        txt = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        entries = C.parse_bibtex_entries(txt)
        assert len(entries) >= 12, f"bibliografia.bib has {len(entries)} entries (need >= 12)"
        return f"bibliografia.bib valid ({len(entries)} balanced unique entries)"

    def f18_03() -> str:
        txt = C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        missing = [w for w in C.CLASSIC_12_WORKS if w.lower() not in txt.lower()]
        assert not missing, f"PREVIOS.md missing classic works: {missing}"
        return "PREVIOS.md credits all 12 classic works"

    def f18_04() -> str:
        txt = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        missing = [w for w in C.CLASSIC_12_WORKS if w.lower() not in txt.lower()]
        assert not missing, f"bibliografia.bib missing classic works: {missing}"
        return "bibliografia.bib credits all 12 classic works"

    def f18_05() -> str:
        p_txt = C.require_utf8_lf(inf_dir / "PREVIOS.md", min_bytes=300)
        b_txt = C.require_utf8_lf(paper_dir / "bibliografia.bib", min_bytes=300)
        assert C.RULE03_PAYWALL_TAG in p_txt, "PREVIOS.md missing exact Rule 0.3 paywall tag"
        assert C.RULE03_PAYWALL_TAG in b_txt, "bibliografia.bib missing exact Rule 0.3 paywall tag"
        return "exact Rule 0.3 paywall disclosure tag present in PREVIOS.md & bibliografia.bib"

    runner.check("T1_F18_01", "F18", "bibliography", "PREVIOS.md & bibliografia.bib exist", f18_01)
    runner.check("T1_F18_02", "F18", "bibliography", "bibliografia.bib >= 12 valid entries", f18_02)
    runner.check("T1_F18_03", "F18", "bibliography", "PREVIOS.md credits 12 classics", f18_03)
    runner.check("T1_F18_04", "F18", "bibliography", "bibliografia.bib credits 12 classics", f18_04)
    runner.check("T1_F18_05", "F18", "bibliography", "Rule 0.3 paywall tag present", f18_05)

    # =========================================================================
    # F19 — Scientific Manuscript .tex, .md, .pdf (5 Tests)
    # =========================================================================
    tex_path = paper_dir / "manuscrito_vida_wave.tex"
    md_path = paper_dir / "MANUSCRITO-ZENODO.md"
    pdf_path = paper_dir / "manuscrito_vida_wave.pdf"

    def f19_01() -> str:
        t = C.require_utf8_lf(tex_path, min_bytes=5000)
        m = C.require_utf8_lf(md_path, min_bytes=5000)
        assert pdf_path.is_file() and pdf_path.stat().st_size >= 5000, f"missing or tiny PDF: {pdf_path}"
        return f".tex={len(t)} chars, .md={len(m)} chars, .pdf={pdf_path.stat().st_size} B"

    def f19_02() -> str:
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            assert re.search(r"\bResumen\b", txt, re.IGNORECASE), f"{p.name} missing Spanish Resumen"
            assert re.search(r"\bAbstract\b", txt, re.IGNORECASE), f"{p.name} missing English Abstract"
        return "bilingual Resumen + Abstract present in .tex and .md"

    def f19_03() -> str:
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            assert re.search(r"Errores encontrados y corregidos", txt, re.IGNORECASE), (
                f"{p.name} missing 'Errores encontrados y corregidos'"
            )
            assert re.search(r"Qu[eé]\s+NO\s+afirmamos", txt, re.IGNORECASE), (
                f"{p.name} missing 'Qué NO afirmamos'"
            )
            assert re.search(r"Qu[eé]\s+sigue\s+abierto", txt, re.IGNORECASE), (
                f"{p.name} missing 'Qué sigue abierto'"
            )
        return "all 3 mandatory sections present in .tex and .md"

    def f19_04() -> str:
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            assert "Miguel Elías Flores" in txt or "Miguel El\\'{\\i}as Flores" in txt or "Miguel El\\'ias Flores" in txt, (
                f"{p.name} missing sole author Miguel Elías Flores"
            )
            assert "Investigador independiente" in txt, f"{p.name} missing Investigador independiente"
            assert re.search(r"inteligencia artificial|\bIA\b|modelos de IA", txt, re.IGNORECASE), (
                f"{p.name} missing AI transparency disclosure"
            )
            assert re.search(r"revisi[oó]n por pares.*pendiente|pendiente.*revisi[oó]n por pares",
                             txt, re.IGNORECASE | re.DOTALL), (
                f"{p.name} missing pending human peer review notice"
            )
        return "sole author, AI disclosure, and pending peer review present"

    def f19_05() -> str:
        info = C.inspect_pdf(pdf_path)
        assert info["pages"] >= 1, "compiled manuscript PDF has 0 pages"
        return f"manuscrito_vida_wave.pdf valid ({info['pages']} pages, {info['size_bytes']} B)"

    runner.check("T1_F19_01", "F19", "manuscript", ".tex, .md, and .pdf exist >= 5 KB", f19_01)
    runner.check("T1_F19_02", "F19", "manuscript", "Resumen & Abstract in .tex and .md", f19_02)
    runner.check("T1_F19_03", "F19", "manuscript", "3 mandatory sections present", f19_03)
    runner.check("T1_F19_04", "F19", "manuscript", "Rule 0.3 authorship & AI disclosure", f19_04)
    runner.check("T1_F19_05", "F19", "manuscript", "compiled PDF valid via pdfinfo", f19_05)

    # =========================================================================
    # F20 — Automated CSV-vs-Manuscript Cross-Audit (5 Tests)
    # =========================================================================
    def f20_01() -> str:
        src = C.require_utf8_lf(scripts_dir / "auditar_cifras.py", min_bytes=50)
        ast.parse(src)
        return "scripts/auditar_cifras.py parses cleanly"

    def f20_02() -> str:
        info = run_auditar_once()
        assert info.get("error") is None, str(info.get("error"))
        res: C.CmdResult = info["res"]  # type: ignore[assignment]
        assert res.rc == 0, f"auditar_cifras.py exited {res.rc}: {(res.stderr or res.stdout)[:180]}"
        return "auditar_cifras.py exited 0"

    def f20_03() -> str:
        src = C.require_utf8_lf(scripts_dir / "auditar_cifras.py", min_bytes=50)
        assert "datos" in src and ("csv" in src.lower()), "auditar_cifras.py does not read CSVs"
        assert "manuscrito" in src.lower() or ".tex" in src or ".md" in src, (
            "auditar_cifras.py does not inspect manuscripts"
        )
        return "auditar_cifras.py inspects evidencia/datos CSVs & manuscripts"

    def f20_04() -> str:
        info = run_auditar_once()
        assert info.get("error") is None, str(info.get("error"))
        res: C.CmdResult = info["res"]  # type: ignore[assignment]
        assert res.rc == 0, f"auditar_cifras.py exited {res.rc}"
        out = (res.stdout + "\n" + res.stderr).strip()
        assert len(out) > 0, "auditar_cifras.py emitted empty output"
        assert not re.search(r"\b(?:discrepancia|mismatch|error|fail)\s*[:=]\s*[1-9]", out, re.IGNORECASE), (
            f"auditar_cifras.py reported non-zero discrepancies: {out[:160]}"
        )
        return f"auditar_cifras.py output clean ({len(out)} chars)"

    def f20_05() -> str:
        info = run_auditar_once()
        assert info.get("error") is None, str(info.get("error"))
        before: dict[str, str] = info["before"]  # type: ignore[assignment]
        after: dict[str, str] = info["after"]  # type: ignore[assignment]
        assert before and before == after, "auditar_cifras.py mutated CSV or manuscript files!"
        return f"auditar_cifras.py strictly read-only ({len(before)} files unchanged)"

    runner.check("T1_F20_01", "F20", "cross_audit", "auditar_cifras.py valid syntax", f20_01)
    runner.check("T1_F20_02", "F20", "cross_audit", "auditar_cifras.py exits 0", f20_02)
    runner.check("T1_F20_03", "F20", "cross_audit", "auditar_cifras.py reads CSVs & paper", f20_03)
    runner.check("T1_F20_04", "F20", "cross_audit", "auditar_cifras.py reports 0 discrepancies", f20_04)
    runner.check("T1_F20_05", "F20", "cross_audit", "auditar_cifras.py strictly read-only", f20_05)

    # =========================================================================
    # F21 — Zenodo Packaging & Root README Link (5 Tests)
    # =========================================================================
    def f21_01() -> str:
        txt = C.require_utf8_lf(vw_dir / ".zenodo.json", min_bytes=50)
        obj = json.loads(txt)
        assert isinstance(obj, dict), ".zenodo.json must be a JSON object"
        for k in ("upload_type", "title", "creators", "version", "description"):
            assert k in obj, f".zenodo.json missing key '{k}'"
        return f".zenodo.json valid JSON object (version={obj.get('version')})"

    def f21_02() -> str:
        txt = C.require_utf8_lf(vw_dir / "CITATION.cff", min_bytes=50)
        obj = C.parse_cff_simple(txt)
        assert str(obj.get("cff-version", "")).strip() == "1.2.0", (
            f"CITATION.cff cff-version={obj.get('cff-version')!r} != '1.2.0'"
        )
        return f"CITATION.cff valid CFF 1.2.0 (version={obj.get('version')})"

    def f21_03() -> str:
        C.require_utf8_lf(vw_dir / "REPRODUCIR.md", min_bytes=200)
        rd = C.require_utf8_lf(vw_dir / "README.md", min_bytes=200)
        assert "VIDA-Wave" in rd, "vida-wave/README.md missing VIDA-Wave"
        assert "Apache-2.0" in rd and "CC-BY-4.0" in rd, "vida-wave/README.md missing dual licenses"
        return "REPRODUCIR.md & vida-wave/README.md valid"

    def f21_04() -> str:
        mp = vw_dir / "MANIFEST.sha256"
        txt = C.require_utf8_lf(mp, min_bytes=64)
        lines = [ln for ln in txt.splitlines() if ln.strip()]
        seen: set[str] = set()
        for ln in lines:
            m = re.match(r"^([0-9a-f]{64})  ([^\r\n]+)$", ln)
            assert m is not None, f"malformed MANIFEST.sha256 line: {ln[:80]}"
            rel = m.group(2)
            assert not rel.startswith("/") and ".." not in Path(rel).parts, f"unsafe manifest path: {rel}"
            assert rel not in seen, f"duplicate manifest path: {rel}"
            seen.add(rel)
        r = C.run_cmd(["sha256sum", "-c", "MANIFEST.sha256"], cwd=vw_dir, prepend_elan=False)
        assert r.rc == 0, f"sha256sum -c MANIFEST.sha256 failed: {(r.stderr or r.stdout)[:180]}"
        return f"MANIFEST.sha256 valid ({len(seen)} unique entries, sha256sum -c OK)"

    def f21_05() -> str:
        root_rd = C.require_utf8_lf(repo_root / "README.md", min_bytes=100)
        assert (vw_dir / "README.md").is_file(), "vida-wave/README.md missing"
        assert "vida-wave" in root_rd.lower(), "root README.md missing link/reference to vida-wave/"
        return "root README.md links to vida-wave/"

    runner.check("T1_F21_01", "F21", "zenodo_pkg", ".zenodo.json valid JSON & core keys", f21_01)
    runner.check("T1_F21_02", "F21", "zenodo_pkg", "CITATION.cff valid CFF 1.2.0", f21_02)
    runner.check("T1_F21_03", "F21", "zenodo_pkg", "REPRODUCIR.md & vida-wave/README.md", f21_03)
    runner.check("T1_F21_04", "F21", "zenodo_pkg", "MANIFEST.sha256 format & sha256sum -c", f21_04)
    runner.check("T1_F21_05", "F21", "zenodo_pkg", "root README.md links to vida-wave/", f21_05)

    return runner.finish(json_out=args.json_out, print_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
