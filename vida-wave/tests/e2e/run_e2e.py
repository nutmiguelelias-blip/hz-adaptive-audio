#!/usr/bin/env python3
"""Master Opaque-Box 4-Tier E2E Test Orchestrator for VIDA-Wave v1.0.0 (Pure Stdlib)."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_py_common as C  # noqa: E402

TIER_MANIFEST: dict[int, dict[str, str]] = {
    1: {"c": "test_e2e_tier1.c", "py": "test_e2e_tier1_pkg.py"},
    2: {"c": "test_e2e_tier2.c", "py": "test_e2e_tier2_audit.py"},
    3: {"c": "test_e2e_tier3.c", "py": "test_e2e_tier3_consistency.py"},
    4: {"c": "test_e2e_tier4.c", "py": "test_e2e_tier4_zenodo.py"},
}


def detect_host_avx2() -> bool:
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        try:
            txt = cpuinfo.read_text(encoding="utf-8", errors="ignore")
            return bool(re.search(r"\bavx2\b", txt))
        except OSError:
            return False
    return False


def parse_tier_specs(raw_specs: list[str] | None, use_all: bool) -> list[int]:
    if use_all and raw_specs:
        sys.stderr.write("ERROR: --all and --tier are mutually exclusive\n")
        raise SystemExit(2)
    if use_all or not raw_specs:
        return [1, 2, 3, 4]
    tiers: set[int] = set()
    for spec in raw_specs:
        for tok in spec.split(","):
            t = tok.strip()
            if t not in ("1", "2", "3", "4"):
                sys.stderr.write(f"ERROR: invalid --tier value '{t}' (valid: 1, 2, 3, 4)\n")
                raise SystemExit(2)
            tiers.add(int(t))
    if not tiers:
        sys.stderr.write("ERROR: no valid tiers specified\n")
        raise SystemExit(2)
    return sorted(tiers)


def validate_json_report_path(path: Path | None) -> None:
    if path is None:
        return
    low = path.name.lower()
    for sfx in C.FORBIDDEN_SUFFIXES:
        if low.endswith(sfx):
            sys.stderr.write(
                f"ERROR: --json-report filename '{path.name}' uses forbidden suffix '{sfx}' "
                "(PROJECT.md Rule 0.1 / .gitignore hazard)\n"
            )
            raise SystemExit(2)


def run_subprocess(
    cmd: list[str],
    cwd: Path,
    timeout: int,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str, str | None]:
    run_env = dict(env) if env is not None else os.environ.copy()
    run_env.setdefault("LC_ALL", "C.UTF-8")
    run_env["PYTHONDONTWRITEBYTECODE"] = "1"
    elan_bin = str(Path.home() / ".elan" / "bin")
    cur_path = run_env.get("PATH", "")
    if elan_bin not in cur_path.split(os.pathsep):
        run_env["PATH"] = elan_bin + (os.pathsep + cur_path if cur_path else "")

    try:
        p = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=run_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return p.returncode, p.stdout, p.stderr, None
    except FileNotFoundError as exc:
        return 127, "", "", f"command not found: {cmd[0]} ({exc})"
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, out, err, f"timeout after {timeout}s"


def parse_e2e_protocol(
    stdout: str,
    stderr: str,
    rc: int,
    timeout_err: str | None,
    label: str,
    verbose: bool,
) -> dict[str, Any]:
    if verbose:
        if stdout:
            sys.stdout.write(stdout)
        if stderr:
            sys.stderr.write(stderr)

    cases: list[dict[str, str]] = []
    summaries: list[dict[str, Any]] = []

    for line in stdout.splitlines():
        if line.startswith("E2E_CASE|"):
            fields: dict[str, str] = {}
            for part in line.split("|")[1:]:
                if "=" in part:
                    k, v = part.split("=", 1)
                    fields[k.strip()] = v.strip()
            cases.append(fields)
        elif line.startswith("E2E_SUMMARY|"):
            fields_s: dict[str, Any] = {}
            for part in line.split("|")[1:]:
                if "=" in part:
                    k, v = part.split("=", 1)
                    fields_s[k.strip()] = v.strip()
            summaries.append(fields_s)

    protocol_errors: list[str] = []
    if timeout_err is not None:
        protocol_errors.append(f"{label}: {timeout_err}")

    if not summaries:
        protocol_errors.append(f"{label}: missing E2E_SUMMARY (rc={rc})")
        failed_cases = [c for c in cases if c.get("status") != "PASS"]
        passed = sum(1 for c in cases if c.get("status") == "PASS")
        failed = len(failed_cases) + 1
        total = passed + failed
        if not verbose:
            for c in failed_cases:
                sys.stdout.write(
                    f"  [FAIL] {label} :: {c.get('id', '?')} ({c.get('feature', '?')}): {c.get('detail', '')}\n"
                )
            for pe in protocol_errors:
                sys.stdout.write(f"  [PROTO_ERR] {pe}\n")
            if stderr.strip():
                sys.stdout.write(f"  [STDERR] {stderr.strip()[-500:]}\n")
        return {
            "label": label,
            "rc": rc,
            "passed": passed,
            "failed": failed,
            "total": total,
            "ok": False,
            "protocol_errors": protocol_errors,
            "cases": cases,
            "stderr_tail": stderr[-600:] if stderr else "",
        }

    sm = summaries[-1]
    try:
        s_passed = int(sm["passed"])
        s_failed = int(sm["failed"])
        s_total = int(sm["total"])
    except (KeyError, ValueError) as exc:
        protocol_errors.append(f"{label}: malformed E2E_SUMMARY ({exc})")
        return {
            "label": label,
            "rc": rc,
            "passed": 0,
            "failed": 1,
            "total": 1,
            "ok": False,
            "protocol_errors": protocol_errors,
            "cases": cases,
            "stderr_tail": stderr[-600:] if stderr else "",
        }

    c_passed = sum(1 for c in cases if c.get("status") == "PASS")
    c_failed = sum(1 for c in cases if c.get("status") == "FAIL")

    if s_total <= 0:
        protocol_errors.append(f"{label}: zero-test violation (total={s_total})")
    if s_passed + s_failed != s_total:
        protocol_errors.append(f"{label}: summary arithmetic mismatch ({s_passed}+{s_failed}!={s_total})")
    if c_passed != s_passed or c_failed != s_failed:
        protocol_errors.append(
            f"{label}: case count mismatch (lines={c_passed}P/{c_failed}F vs summary={s_passed}P/{s_failed}F)"
        )
    if (s_failed == 0) != (rc == 0):
        protocol_errors.append(f"{label}: exit code mismatch (rc={rc}, failed={s_failed})")

    extra_fail = 1 if (protocol_errors and s_failed == 0) else 0
    final_failed = s_failed + extra_fail
    final_total = max(s_total, s_passed + final_failed)
    ok = (final_failed == 0 and final_total > 0 and not protocol_errors and rc == 0)

    if not verbose and not ok:
        for c in cases:
            if c.get("status") != "PASS":
                sys.stdout.write(
                    f"  [FAIL] {label} :: {c.get('id', '?')} ({c.get('feature', '?')}): {c.get('detail', '')}\n"
                )
        for pe in protocol_errors:
            sys.stdout.write(f"  [PROTO_ERR] {pe}\n")
        if stderr.strip() and not cases:
            sys.stdout.write(f"  [STDERR] {stderr.strip()[:400]}\n")

    return {
        "label": label,
        "rc": rc,
        "passed": s_passed,
        "failed": final_failed,
        "total": final_total,
        "ok": ok,
        "protocol_errors": protocol_errors,
        "cases": cases,
        "stderr_tail": stderr[-600:] if stderr else "",
    }


def run_freestanding_gates(
    core_o: Path,
    core_su: Path,
    avx_o: Path,
    avx_su: Path,
    verbose: bool,
) -> dict[str, Any]:
    """Run the 4 hard freestanding binary gates against <build-dir>/opt objects."""
    gate_results: list[dict[str, str]] = []

    def rec(gid: str, ok: bool, detail: str) -> None:
        st = "PASS" if ok else "FAIL"
        gate_results.append({"id": gid, "feature": "F05", "status": st, "detail": detail})
        if verbose or not ok:
            sys.stdout.write(f"  [{st}] {gid}: {detail}\n")

    # Gate 1: nm -u core_o == 0
    r_nm = C.run_cmd(["nm", "-u", str(core_o)], prepend_elan=False)
    undef_core = [ln.strip() for ln in r_nm.stdout.splitlines() if ln.strip()]
    rec("FS_GATE_01_NM_CORE", r_nm.rc == 0 and len(undef_core) == 0,
        "0 undefined symbols" if not undef_core else f"undefined: {undef_core[:6]}")

    # Gate 2: nm -u avx_o subset of defined vida_* in core_o
    r_def = C.run_cmd(["nm", "--defined-only", str(core_o)], prepend_elan=False)
    core_def = {ln.split()[-1] for ln in r_def.stdout.splitlines() if ln.strip()}
    r_avx_nm = C.run_cmd(["nm", "-u", str(avx_o)], prepend_elan=False)
    bad_avx = [
        ln.split()[-1]
        for ln in r_avx_nm.stdout.splitlines()
        if ln.strip() and not (ln.split()[-1].startswith("vida_") and ln.split()[-1] in core_def)
    ]
    rec("FS_GATE_02_NM_AVX2", r_avx_nm.rc == 0 and len(bad_avx) == 0,
        "0 external/libc symbols in AVX2 obj" if not bad_avx else f"forbidden undef: {bad_avx[:6]}")

    # Gate 3: objdump -d 0 FPU/SIMD/x87 on core_o
    try:
        tot_insns, hits = C.audit_objdump_no_fpu_simd(core_o)
        rec("FS_GATE_03_OBJDUMP_NO_FPU_SIMD", tot_insns > 0 and len(hits) == 0,
            f"{tot_insns} insns, 0 FPU/SIMD/x87" if not hits else f"forbidden insns: {hits[:4]}")
    except AssertionError as exc:
        rec("FS_GATE_03_OBJDUMP_NO_FPU_SIMD", False, str(exc))

    # Gate 4: .su strictly static <= 512 B on both core & avx2
    try:
        c1, m1, v1 = C.audit_stack_usage_file(core_su, max_bytes=512)
        c2, m2, v2 = C.audit_stack_usage_file(avx_su, max_bytes=512)
        viols = v1 + v2
        rec("FS_GATE_04_STACK_USAGE", c1 > 0 and c2 > 0 and not viols,
            f"core max={m1}B ({c1} fn), avx2 max={m2}B ({c2} fn), all static <= 512B"
            if not viols else f"violations: {viols[:4]}")
    except AssertionError as exc:
        rec("FS_GATE_04_STACK_USAGE", False, str(exc))

    passed = sum(1 for g in gate_results if g["status"] == "PASS")
    failed = len(gate_results) - passed
    return {
        "label": "freestanding_gates",
        "rc": 0 if failed == 0 else 1,
        "passed": passed,
        "failed": failed,
        "total": len(gate_results),
        "ok": failed == 0,
        "cases": gate_results,
    }


def main() -> int:
    t0_all = time.monotonic()
    p = argparse.ArgumentParser(description="VIDA-Wave v1.0.0 Master 4-Tier E2E Test Runner")
    p.add_argument("--tier", action="append", default=None,
                   help="Tier(s) to run (1..4); repeatable or comma-separated (e.g. --tier 1,2 --tier 4).")
    p.add_argument("--all", action="store_true",
                   help="Run Tiers 1, 2, 3, 4 sequentially (default if --tier omitted).")
    p.add_argument("--c-only", action="store_true", help="Run C11 E2E tests & freestanding gates only.")
    p.add_argument("--pkg-only", action="store_true", help="Run Python package/formal/evidence E2E suites only.")
    p.add_argument("--vida-wave-dir", type=Path, default=None,
                   help="Override SUT vida-wave/ path (default: <repo>/vida-wave).")
    p.add_argument("--repo-root", type=Path, default=None,
                   help="Override git repository root (default: <vida-wave-dir>.parent).")
    p.add_argument("--e2e-dir", type=Path, default=None,
                   help="Override E2E test source directory (default: directory of run_e2e.py).")
    p.add_argument("--build-dir", type=Path, default=None,
                   help="Override compiled artifact dir (default: <vida-wave-dir>/build/e2e).")
    p.add_argument("--json-report", type=Path, default=None,
                   help="Write aggregated JSON report (rejects forbidden *.informe.json/audio names with exit 2).")
    p.add_argument("--no-avx2", action="store_true",
                   help="Force scalar fallback compile of vida_wave_avx2.c (without -mavx2).")
    p.add_argument("--timeout", type=int, default=300,
                   help="Per-command subprocess timeout in seconds (default: 300).")
    p.add_argument("-v", "--verbose", action="store_true", help="Stream verbose child output.")
    args = p.parse_args()

    if args.c_only and args.pkg_only:
        sys.stderr.write("ERROR: --c-only and --pkg-only are mutually exclusive\n")
        return 2
    if args.timeout <= 0:
        sys.stderr.write("ERROR: --timeout must be > 0\n")
        return 2
    validate_json_report_path(args.json_report)
    tiers = parse_tier_specs(args.tier, args.all)

    e2e_dir = args.e2e_dir.resolve() if args.e2e_dir is not None else Path(__file__).resolve().parent
    if args.vida_wave_dir is None and args.repo_root is None:
        vw_dir = Path(__file__).resolve().parents[2]
        repo_root = vw_dir.parent
    elif args.vida_wave_dir is not None and args.repo_root is None:
        vw_dir = args.vida_wave_dir.resolve()
        repo_root = vw_dir.parent
    elif args.vida_wave_dir is None and args.repo_root is not None:
        repo_root = args.repo_root.resolve()
        vw_dir = repo_root / "vida-wave"
    else:
        repo_root = args.repo_root.resolve()
        vw_dir = args.vida_wave_dir.resolve()

    build_dir = args.build_dir.resolve() if args.build_dir is not None else (vw_dir / "build" / "e2e")
    if build_dir == (vw_dir / "build" / "kernel").resolve():
        sys.stderr.write("ERROR: --build-dir must NEVER point to vida-wave/build/kernel/\n")
        return 2

    run_c = not args.pkg_only
    run_py = not args.c_only
    use_avx2 = (not args.no_avx2) and detect_host_avx2()
    avx2_flags = ["-mavx2", "-DVIDA_ENABLE_AVX2=1"] if use_avx2 else []

    san_dir = build_dir / "san"
    opt_dir = build_dir / "opt"
    audit_dir = build_dir / "audit"
    inc_dir = vw_dir / "include"
    src_dir = vw_dir / "src"

    san_env = os.environ.copy()
    san_env["ASAN_OPTIONS"] = "detect_leaks=1:halt_on_error=1:abort_on_error=1:strict_string_checks=1"
    san_env["UBSAN_OPTIONS"] = "print_stacktrace=1:halt_on_error=1"

    records: list[dict[str, Any]] = []
    tier_stats: dict[int, dict[str, tuple[int, int] | None]] = {
        t: {"c_asan": None, "c_o2": None, "py": None} for t in tiers
    }
    fs_gate_rec: dict[str, Any] | None = None
    build_failed = False

    def record_build_failure(label: str, detail: str) -> None:
        nonlocal build_failed
        build_failed = True
        sys.stdout.write(f"  [BUILD_FAIL] {label}: {detail}\n")
        records.append({
            "label": label,
            "rc": 1,
            "passed": 0,
            "failed": 1,
            "total": 1,
            "ok": False,
            "protocol_errors": [detail],
            "cases": [{"id": label, "feature": "F05", "status": "FAIL", "detail": detail}],
        })

    # =========================================================================
    # Build C11 Artifact Sets (Strictly Under --build-dir)
    # =========================================================================
    san_ready = False
    opt_ready = False
    need_opt = run_c and (1 in tiers or 4 in tiers)

    if run_c:
        core_c = src_dir / "vida_wave.c"
        avx_c = src_dir / "vida_wave_avx2.c"
        hdr_h = inc_dir / "vida_wave.h"
        if not (hdr_h.is_file() and core_c.is_file() and avx_c.is_file()):
            missing = [str(x) for x in (hdr_h, core_c, avx_c) if not x.is_file()]
            record_build_failure("C11_SUT_MISSING", f"missing C11 kernel sources: {missing}")
        else:
            san_dir.mkdir(parents=True, exist_ok=True)
            san_core_o = san_dir / "vida_wave_asan.o"
            san_avx_o = san_dir / "vida_wave_avx2_asan.o"

            rc1, _, err1, te1 = run_subprocess(
                ["gcc", "-O1", "-g", "-std=c11", "-Wall", "-Wextra", "-Werror",
                 "-fsanitize=undefined,address", "-fno-sanitize-recover=all",
                 f"-I{inc_dir}", "-c", str(core_c), "-o", str(san_core_o)],
                cwd=vw_dir, timeout=args.timeout,
            )
            rc2, _, err2, te2 = run_subprocess(
                ["gcc", "-O1", "-g", "-std=c11", "-Wall", "-Wextra", "-Werror",
                 *avx2_flags,
                 "-fsanitize=undefined,address", "-fno-sanitize-recover=all",
                 f"-I{inc_dir}", "-c", str(avx_c), "-o", str(san_avx_o)],
                cwd=vw_dir, timeout=args.timeout,
            )
            if rc1 != 0 or te1:
                record_build_failure("BUILD_SAN_CORE", (err1 or te1 or f"rc={rc1}")[:300])
            elif rc2 != 0 or te2:
                record_build_failure("BUILD_SAN_AVX2", (err2 or te2 or f"rc={rc2}")[:300])
            else:
                san_ready = True

            if need_opt:
                opt_dir.mkdir(parents=True, exist_ok=True)
                opt_core_o = opt_dir / "vida_wave_freestanding.o"
                opt_core_su = opt_dir / "vida_wave_freestanding.su"
                opt_avx_o = opt_dir / "vida_wave_avx2_opt.o"
                opt_avx_su = opt_dir / "vida_wave_avx2_opt.su"

                rc3, _, err3, te3 = run_subprocess(
                    ["gcc", *C.FREESTANDING_FLAGS, f"-I{inc_dir}", "-c", str(core_c), "-o", str(opt_core_o)],
                    cwd=vw_dir, timeout=args.timeout,
                )
                rc4, _, err4, te4 = run_subprocess(
                    ["gcc", "-O2", "-std=c11", "-ffreestanding", "-fno-builtin",
                     "-Wall", "-Wextra", "-Werror", "-Wconversion", "-Wshadow",
                     *avx2_flags, "-fstack-usage", "-Wstack-usage=512",
                     f"-I{inc_dir}", "-c", str(avx_c), "-o", str(opt_avx_o)],
                    cwd=vw_dir, timeout=args.timeout,
                )
                if rc3 != 0 or te3:
                    record_build_failure("BUILD_OPT_CORE", (err3 or te3 or f"rc={rc3}")[:300])
                elif rc4 != 0 or te4:
                    record_build_failure("BUILD_OPT_AVX2", (err4 or te4 or f"rc={rc4}")[:300])
                else:
                    opt_ready = True
                    fs_gate_rec = run_freestanding_gates(
                        opt_core_o, opt_core_su, opt_avx_o, opt_avx_su, args.verbose
                    )
                    records.append(fs_gate_rec)

    # =========================================================================
    # Execute Selected Tiers Strictly in Ascending Order [1, 2, 3, 4]
    # =========================================================================
    for t in tiers:
        spec = TIER_MANIFEST[t]

        # 1) C11 ASan + UBSan binary
        if run_c and san_ready:
            c_src = e2e_dir / spec["c"]
            exe_san = san_dir / f"test_e2e_tier{t}_asan"
            rc_b, _, err_b, te_b = run_subprocess(
                ["gcc", "-O1", "-g", "-std=c11", "-D_POSIX_C_SOURCE=200809L",
                 '-DVIDA_E2E_BUILD_TAG="asan"',
                 "-Wall", "-Wextra", "-Werror", "-Wconversion", "-Wshadow",
                 "-fsanitize=undefined,address", "-fno-sanitize-recover=all",
                 f"-I{inc_dir}", f"-I{e2e_dir}",
                 str(c_src),
                 str(san_dir / "vida_wave_asan.o"),
                 str(san_dir / "vida_wave_avx2_asan.o"),
                 "-lm", "-o", str(exe_san)],
                cwd=vw_dir, timeout=args.timeout,
            )
            if rc_b != 0 or te_b:
                record_build_failure(f"BUILD_T{t}_ASAN", (err_b or te_b or f"rc={rc_b}")[:300])
                tier_stats[t]["c_asan"] = (0, 1)
            else:
                rc_r, out_r, err_r, te_r = run_subprocess(
                    [str(exe_san)], cwd=vw_dir, timeout=args.timeout, env=san_env
                )
                rec = parse_e2e_protocol(out_r, err_r, rc_r, te_r, f"T{t}_C_asan", args.verbose)
                records.append(rec)
                tier_stats[t]["c_asan"] = (rec["passed"], rec["total"])

        # 2) C11 Freestanding -O2 linked binary (Tier 1 & Tier 4)
        if run_c and opt_ready and t in (1, 4):
            c_src = e2e_dir / spec["c"]
            exe_opt = opt_dir / f"test_e2e_tier{t}_o2"
            extra_defs = ['-DVIDA_E2E_BUILD_TAG="o2"']
            if t == 4:
                extra_defs.append("-DVIDA_E2E_OPT_BENCH=1")
            rc_b, _, err_b, te_b = run_subprocess(
                ["gcc", "-O2", "-std=c11", "-D_POSIX_C_SOURCE=200809L",
                 *extra_defs,
                 "-Wall", "-Wextra", "-Werror", "-Wconversion", "-Wshadow",
                 f"-I{inc_dir}", f"-I{e2e_dir}",
                 str(c_src),
                 str(opt_dir / "vida_wave_freestanding.o"),
                 str(opt_dir / "vida_wave_avx2_opt.o"),
                 "-lm", "-o", str(exe_opt)],
                cwd=vw_dir, timeout=args.timeout,
            )
            if rc_b != 0 or te_b:
                record_build_failure(f"BUILD_T{t}_O2", (err_b or te_b or f"rc={rc_b}")[:300])
                tier_stats[t]["c_o2"] = (0, 1)
            else:
                rc_r, out_r, err_r, te_r = run_subprocess([str(exe_opt)], cwd=vw_dir, timeout=args.timeout)
                rec = parse_e2e_protocol(out_r, err_r, rc_r, te_r, f"T{t}_C_o2", args.verbose)
                records.append(rec)
                tier_stats[t]["c_o2"] = (rec["passed"], rec["total"])

        # 3) Python package/formal/evidence/Zenodo suite
        if run_py:
            py_src = e2e_dir / spec["py"]
            build_dir.mkdir(parents=True, exist_ok=True)
            py_json = build_dir / f"tier{t}_py.json"
            rc_p, out_p, err_p, te_p = run_subprocess(
                [sys.executable, str(py_src),
                 "--repo-root", str(repo_root),
                 "--vida-wave-dir", str(vw_dir),
                 "--build-dir", str(audit_dir),
                 "--json-out", str(py_json)],
                cwd=vw_dir, timeout=args.timeout,
            )
            rec = parse_e2e_protocol(out_p, err_p, rc_p, te_p, f"T{t}_PY", args.verbose)
            records.append(rec)
            tier_stats[t]["py"] = (rec["passed"], rec["total"])

    # =========================================================================
    # Aggregate Summary Table, Optional JSON Report & Anti-Silent-Failure Exit
    # =========================================================================
    grand_passed = sum(r["passed"] for r in records)
    grand_failed = sum(r["failed"] for r in records)
    grand_total = sum(r["total"] for r in records)
    dur_s = round(time.monotonic() - t0_all, 3)

    def fmt_pair(pair: tuple[int, int] | None) -> str:
        if pair is None:
            return "-"
        return f"{pair[0]}/{pair[1]}"

    sys.stdout.write("\n" + "=" * 78 + "\n")
    sys.stdout.write(f"VIDA-Wave v1.0.0 E2E Summary (AVX2={'ON' if use_avx2 else 'OFF'}, {dur_s:.2f}s)\n")
    sys.stdout.write("-" * 78 + "\n")
    sys.stdout.write(f"{'Tier':<8} | {'C (ASan+UBSan)':<16} | {'C (FS -O2)':<14} | {'Python (Pkg)':<16} | {'Status':<8}\n")
    sys.stdout.write("-" * 78 + "\n")
    for t in tiers:
        st = tier_stats[t]
        pairs = [x for x in (st["c_asan"], st["c_o2"], st["py"]) if x is not None]
        t_ok = bool(pairs) and all(p == tot and tot > 0 for p, tot in pairs)
        sys.stdout.write(
            f"Tier {t:<3} | {fmt_pair(st['c_asan']):<16} | {fmt_pair(st['c_o2']):<14} | "
            f"{fmt_pair(st['py']):<16} | {'PASS' if t_ok else 'FAIL':<8}\n"
        )
    if fs_gate_rec is not None:
        g_st = "PASS" if fs_gate_rec["ok"] else "FAIL"
        sys.stdout.write(
            f"FS Gates | {'-':<16} | {fs_gate_rec['passed']}/{fs_gate_rec['total']:<12} | "
            f"{'-':<16} | {g_st:<8}\n"
        )
    sys.stdout.write("-" * 78 + "\n")
    overall_ok = (not build_failed and grand_total > 0 and grand_failed == 0 and all(r["ok"] for r in records))
    sys.stdout.write(
        f"TOTAL    | passed={grand_passed} failed={grand_failed} total={grand_total} | "
        f"VERDICT={'PASS' if overall_ok else 'FAIL'}\n"
    )
    sys.stdout.write("=" * 78 + "\n")
    sys.stdout.flush()

    if args.json_report is not None:
        report = {
            "version": "1.0.0",
            "repo_root": str(repo_root),
            "vida_wave_dir": str(vw_dir),
            "e2e_dir": str(e2e_dir),
            "build_dir": str(build_dir),
            "tiers": tiers,
            "avx2_enabled": use_avx2,
            "duration_sec": dur_s,
            "passed": grand_passed,
            "failed": grand_failed,
            "total": grand_total,
            "status": "PASS" if overall_ok else "FAIL",
            "runs": records,
        }
        args.json_report.parent.mkdir(parents=True, exist_ok=True)
        args.json_report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
