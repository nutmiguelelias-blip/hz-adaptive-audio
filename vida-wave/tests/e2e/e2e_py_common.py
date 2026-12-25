#!/usr/bin/env python3
"""Shared pure-stdlib utilities for the VIDA-Wave v1.0.0 Python E2E test suite."""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import io
import json
import math
import os
import re
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Any, Callable

# =============================================================================
# Pinned M1 Baselines & Frozen Interface Contract Constants
# =============================================================================
FROZEN_PREREG_SHA256 = "c2516007456b3bd49fa44c884011c6a2e5fb58117d8648c9c1121bd3bd7a4ae5"
PINNED_LEAN_TOOLCHAIN = "leanprover/lean4:v4.37.1"
RULE03_PAYWALL_TAG = "[Texto completo editorial no abierto localmente; metadatos verificados]"

ORIGINAL_TRACKED_47 = frozenset({
    ".gitattributes",
    ".github/FUNDING.yml",
    ".gitignore",
    "CITATION.cff",
    "LICENSE-MITNC",
    "LICENSE.md",
    "NOTICE.md",
    "README.md",
    "c/archivos.c",
    "c/archivos.h",
    "c/codec.c",
    "c/filtros.c",
    "c/hechizo.h",
    "c/hechizo.manifest",
    "c/hechizo.rc",
    "c/hilos.c",
    "c/hilos.h",
    "c/rango.c",
    "mp3-master/ESCUCHA.md",
    "mp3-master/README.md",
    "mp3-master/RESULTADOS.md",
    "mp3-master/calibrar_huffman.py",
    "mp3-master/gen_tablas.py",
    "mp3-master/hzdec.c",
    "mp3-master/hzmaster2.py",
    "mp3-master/pruebas/banco.py",
    "mp3-master/tablas_huffman.json",
    "python/codec.py",
    "python/filtros.py",
    "python/rango.py",
    "restaurador/README.md",
    "restaurador/TERCEROS.md",
    "restaurador/agudos_v4.py",
    "restaurador/conductores/aidd_rellenar.py",
    "restaurador/conductores/moliner_rellenar.py",
    "restaurador/conductores/wandb.py",
    "restaurador/experimento.py",
    "restaurador/explorador.py",
    "restaurador/explorador_v2.py",
    "restaurador/huecos_ia.py",
    "restaurador/orquesta.py",
    "restaurador/pruebas_huecos_ia.py",
    "restaurador/pruebas_restaurador.py",
    "restaurador/relleno_v3.py",
    "restaurador/restaurar.py",
    "restaurador/ruido.py",
    "restaurador/surco_v3.py",
})

FROZEN_NON_README_46 = ORIGINAL_TRACKED_47 - {"README.md"}

SEALED_LEGACY_PYTHON_SHA256 = {
    "python/codec.py": "9e6a29bf608b81a043d06db8b41d3f84f977fab2e5937b79a42fcd65dec422ec",
    "python/filtros.py": "fed64ab7cd9e27e1f51128c2e18429b119272aa5eeb50a603a8f903017bda340",
    "python/rango.py": "091419342da407c3357b16d3731c9e0770384998cb1bd4a7a9cee70a5725116b",
}

CLEANED_ROOT_ITEMS_5 = ("Makefile", "PROJECT.md", "build", "include", "tests")

REQUIRED_SUBDIRS_10 = (
    "include",
    "src",
    "lean",
    "tests",
    "bench",
    "scripts",
    "evidencia/datos",
    "evidencia/informes",
    "evidencia/figuras",
    "paper",
)

REQUIRED_CSVS = (
    "auditoria_kernel.csv",
    "test1_exactitud.csv",
    "test2_exhaustividad_biyeccion.csv",
    "test3_avalancha_negativo.csv",
    "test4_bist_fallas.csv",
    "test5_benchmark_rendimiento.csv",
    "test6_estabilidad_q15_dither.csv",
    "lean_verificacion.csv",
    "evaluacion_prerregistro.csv",
)

REQUIRED_FIGURES = (
    "fig1_trampa_avalancha",
    "fig2_rendimiento_simd",
    "fig3_bist_mapa_fallas",
    "fig4_estabilidad_q15_2adico",
)

CLASSIC_12_WORKS = (
    "Sweldens",
    "Calderbank",
    "Golomb",
    "Rice",
    "Klimov",
    "Anashin",
    "Landauer",
    "Bennett",
    "Bertrand",
    "FLAC",
    "CCSDS",
    "Steim",
)

FORBIDDEN_SUFFIXES = (
    ".informe.json",
    ".wav",
    ".flac",
    ".mp3",
    ".hz",
    ".parcial",
)

BINARY_EXTENSIONS = frozenset({
    ".png", ".pdf", ".o", ".a", ".so", ".olean", ".ilean", ".c", ".bin", ".gz", ".zip", ".pyc",
}) - {".c"}

REQUIRED_LEAN_THEOREMS: dict[str, tuple[str, ...]] = {
    "CaracterizacionF": (
        "F_mirror_symmetry",
        "zipperInv_right_inv",
        "zipperInv_left_inv",
        "F_bijective_of_eq",
        "F_not_injective_of_even",
        "F_not_injective_of_odd_ne",
        "F_universal_bijective_iff",
        "F_mirror_iff_mod",
    ),
    "LiftingExacto": (
        "lift_inv_fwd",
        "lift_fwd_inv",
        "lift_bounds",
        "multichannel_lift_inv_fwd",
        "lpc_decode_encode",
        "lpc_zero_input_lyapunov",
    ),
    "ZigZag": (
        "zigzag_dec_enc",
        "zigzag_enc_dec",
        "zigzag_bijective",
    ),
}

ALLOWED_STANDARD_AXIOMS = frozenset({"propext", "Classical.choice", "Quot.sound"})

FREESTANDING_FLAGS = [
    "-O2", "-std=c11", "-ffreestanding", "-fno-builtin",
    "-Wall", "-Wextra", "-Werror", "-Wconversion", "-Wshadow",
    "-mgeneral-regs-only",
    "-mno-sse", "-mno-sse2", "-mno-mmx", "-mno-avx", "-mno-avx2",
    "-mno-80387", "-mno-fp-ret-in-387", "-mno-red-zone",
    "-fno-tree-loop-distribute-patterns",
    "-fstack-usage", "-Wstack-usage=512",
]

FREESTANDING_HEADERS = frozenset({"stdint.h", "stddef.h", "stdbool.h", "limits.h"})


# =============================================================================
# CLI & Coupled Path Resolution (Zero --skip-* Bypass Flags)
# =============================================================================
def build_arg_parser(description: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--repo-root", type=Path, default=None,
                   help="Git repository root directory.")
    p.add_argument("--vida-wave-dir", type=Path, default=None,
                   help="Path to vida-wave/ package directory.")
    p.add_argument("--build-dir", type=Path, default=None,
                   help="Output directory for compiled audit artifacts (never build/kernel/).")
    p.add_argument("--json-out", type=Path, default=None,
                   help="Write structured JSON report to this file path.")
    p.add_argument("--json", action="store_true",
                   help="Print structured JSON report to stdout instead of E2E_CASE lines.")
    p.add_argument("--filter", type=str, default=None,
                   help="Case-insensitive substring filter on test id/feature/group/name (exit 2 on 0 matches).")
    return p


def resolve_paths(args: argparse.Namespace) -> tuple[Path, Path, Path]:
    """Coupled --repo-root / --vida-wave-dir / --build-dir resolution."""
    default_repo = Path(__file__).resolve().parents[3]
    if args.repo_root is None and args.vida_wave_dir is None:
        repo_root = default_repo
        vida_wave_dir = repo_root / "vida-wave"
    elif args.repo_root is not None and args.vida_wave_dir is None:
        repo_root = args.repo_root.resolve()
        vida_wave_dir = repo_root / "vida-wave"
    elif args.repo_root is None and args.vida_wave_dir is not None:
        vida_wave_dir = args.vida_wave_dir.resolve()
        repo_root = vida_wave_dir.parent
    else:
        repo_root = args.repo_root.resolve()
        vida_wave_dir = args.vida_wave_dir.resolve()

    if args.build_dir is not None:
        build_dir = args.build_dir.resolve()
    else:
        build_dir = vida_wave_dir / "build" / "e2e" / "audit"
    return repo_root, vida_wave_dir, build_dir


# =============================================================================
# Subprocess Execution Wrapper (Defensively Prepends $HOME/.elan/bin)
# =============================================================================
@dataclasses.dataclass
class CmdResult:
    rc: int
    stdout: str
    stderr: str
    error: str | None = None


def run_cmd(
    cmd: list[str],
    cwd: Path | None = None,
    timeout: int = 180,
    prepend_elan: bool = True,
    env_override: dict[str, str] | None = None,
) -> CmdResult:
    if env_override is not None:
        env = dict(env_override)
    else:
        env = os.environ.copy()
        env.setdefault("LC_ALL", "C.UTF-8")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        if prepend_elan:
            elan_bin = str(Path.home() / ".elan" / "bin")
            cur_path = env.get("PATH", "")
            parts = cur_path.split(os.pathsep) if cur_path else []
            if elan_bin not in parts:
                env["PATH"] = elan_bin + (os.pathsep + cur_path if cur_path else "")

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd is not None else None,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return CmdResult(rc=proc.returncode, stdout=proc.stdout, stderr=proc.stderr, error=None)
    except FileNotFoundError as exc:
        return CmdResult(rc=127, stdout="", stderr="", error=f"command not found: {cmd[0]} ({exc})")
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return CmdResult(rc=124, stdout=out, stderr=err, error=f"timeout after {timeout}s")
    except Exception as exc:  # pragma: no cover
        return CmdResult(rc=1, stdout="", stderr="", error=f"{type(exc).__name__}: {exc}")


# =============================================================================
# Structured Test Runner (E2E_CASE / E2E_SUMMARY + JSON)
# =============================================================================
def _sanitize_detail(msg: str) -> str:
    clean = msg.replace("|", "/").replace("\r", " ").replace("\n", " ").strip()
    if len(clean) > 260:
        clean = clean[:257] + "..."
    return clean or "ok"


class TestRunner:
    def __init__(
        self,
        suite: str,
        tier: int,
        script_name: str,
        repo_root: Path,
        vida_wave_dir: Path,
        filter_str: str | None = None,
    ) -> None:
        self.suite = suite
        self.tier = tier
        self.script_name = script_name
        self.repo_root = repo_root
        self.vida_wave_dir = vida_wave_dir
        self.filter_str = filter_str.lower() if filter_str else None
        self.results: list[dict[str, Any]] = []
        self.t_start = time.monotonic()

    def _matches_filter(self, test_id: str, feature: str, group: str, name: str) -> bool:
        if not self.filter_str:
            return True
        hay = f"{test_id} {feature} {group} {name}".lower()
        return self.filter_str in hay

    def check(
        self,
        test_id: str,
        feature: str,
        group: str,
        name: str,
        fn: Callable[[], str],
    ) -> None:
        if not self._matches_filter(test_id, feature, group, name):
            return
        t0 = time.monotonic()
        try:
            detail = fn()
            status = "PASS"
            msg = _sanitize_detail(detail if isinstance(detail, str) else name)
        except AssertionError as exc:
            status = "FAIL"
            msg = _sanitize_detail(str(exc) or f"assertion failed in {name}")
        except Exception as exc:
            status = "FAIL"
            msg = _sanitize_detail(f"{type(exc).__name__}: {exc}")
        dt_ms = round((time.monotonic() - t0) * 1000.0, 2)
        self.results.append({
            "id": test_id,
            "feature": feature,
            "group": group,
            "name": name,
            "status": status,
            "duration_ms": dt_ms,
            "detail": msg,
        })

    def finish(self, json_out: Path | None = None, print_json: bool = False) -> int:
        total = len(self.results)
        if total == 0:
            sys.stderr.write(f"ERROR: filter '{self.filter_str}' matched 0 tests in {self.script_name}\n")
            return 2

        passed = sum(1 for r in self.results if r["status"] == "PASS")
        failed = total - passed
        dur_ms = round((time.monotonic() - self.t_start) * 1000.0, 2)
        payload = {
            "suite": self.suite,
            "tier": self.tier,
            "script": self.script_name,
            "repo_root": str(self.repo_root),
            "vida_wave_dir": str(self.vida_wave_dir),
            "passed": passed,
            "failed": failed,
            "total": total,
            "duration_ms": dur_ms,
            "status": "PASS" if failed == 0 else "FAIL",
            "tests": self.results,
        }

        if json_out is not None:
            json_out.parent.mkdir(parents=True, exist_ok=True)
            json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        if print_json:
            sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        else:
            for r in self.results:
                sys.stdout.write(
                    f"E2E_CASE|tier={self.tier}|lang=PY|id={r['id']}|feature={r['feature']}"
                    f"|status={r['status']}|detail={r['detail']}\n"
                )
            sys.stdout.write(
                f"E2E_SUMMARY|tier={self.tier}|lang=PY|passed={passed}|failed={failed}|total={total}\n"
            )
        sys.stdout.flush()
        return 0 if failed == 0 else 1


# =============================================================================
# File I/O, UTF-8/LF & Cryptographic Helpers
# =============================================================================
def read_utf8_lf(path: Path, min_bytes: int = 1) -> tuple[bool, str, str]:
    if not path.exists():
        return False, "", f"missing file: {path}"
    if not path.is_file():
        return False, "", f"not a regular file: {path}"
    raw = path.read_bytes()
    if len(raw) < min_bytes:
        return False, "", f"file too small ({len(raw)} < {min_bytes} B): {path.name}"
    if raw.startswith(b"\xef\xbb\xbf"):
        return False, "", f"UTF-8 BOM prohibited: {path.name}"
    if b"\r" in raw:
        return False, "", f"CR (\\r) prohibited (must be Unix LF): {path.name}"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return False, "", f"invalid UTF-8 in {path.name}: {exc}"
    return True, text, ""


def require_utf8_lf(path: Path, min_bytes: int = 1) -> str:
    ok, text, err = read_utf8_lf(path, min_bytes=min_bytes)
    if not ok:
        raise AssertionError(err)
    return text


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


# =============================================================================
# C11 Comment/String Stripping & Binary Audit Parsers
# =============================================================================
def strip_c_comments(src: str) -> str:
    """Strip C /* ... */ and // ... comments while preserving strings and newlines."""
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if src[i] == "*" and i + 1 < n and src[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
        elif c == "/" and nxt == "/":
            i += 2
            while i < n and src[i] != "\n":
                i += 1
        elif c in ('"', "'"):
            q = c
            out.append(q)
            i += 1
            while i < n:
                ch = src[i]
                out.append(ch)
                i += 1
                if ch == "\\" and i < n:
                    out.append(src[i])
                    i += 1
                elif ch == q:
                    break
        else:
            out.append(c)
            i += 1
    return "".join(out)


def strip_c_comments_and_strings(src: str) -> str:
    """Strip C comments AND string/char literal bodies while preserving newlines."""
    no_comm = strip_c_comments(src)
    out: list[str] = []
    i = 0
    n = len(no_comm)
    while i < n:
        c = no_comm[i]
        if c in ('"', "'"):
            q = c
            out.append(" ")
            i += 1
            while i < n:
                ch = no_comm[i]
                i += 1
                if ch == "\\" and i < n:
                    out.append("\n" if no_comm[i] == "\n" else " ")
                    i += 1
                elif ch == q:
                    out.append(" ")
                    break
                else:
                    out.append("\n" if ch == "\n" else " ")
        else:
            out.append(c)
            i += 1
    return "".join(out)


_X86_PREFIXES = frozenset({
    "lock", "rep", "repe", "repz", "repne", "repnz",
    "data16", "addr16", "bnd", "notrack",
    "cs", "ds", "es", "fs", "gs", "ss",
    "rex", "rex.w", "rex.r", "rex.x", "rex.b",
    "rex.wr", "rex.wx", "rex.wb", "rex.rx", "rex.rb", "rex.xb",
    "rex.wrx", "rex.wrb", "rex.wxb", "rex.rxb", "rex.wrxb",
})

_RE_FORBIDDEN_REGS = re.compile(r"%(?:[xyz]mm\d+|mm[0-7]|st(?:\([0-7]\))?|k[0-7])\b", re.IGNORECASE)
_RE_X87_MNEM = re.compile(
    r"^f(?:2xm1|abs|add|bld|bstp|chs|clex|cmov|com|cos|decstp|div|emms|free|"
    r"iadd|icom|idiv|ild|imul|incstp|init|ist|isub|ld|mul|nclex|ninit|nop|"
    r"nsave|nst|patan|prem|ptan|rndint|rstor|save|scale|sin|sqrt|st|sub|tst|"
    r"ucom|wait|xam|xch|xrstor|xsave|xtract|yl2x)[a-z0-9]*$",
    re.IGNORECASE,
)
_RE_VEX_SIMD_MNEM = re.compile(
    r"^(?:v[a-z0-9]+|emms|femms|ldmxcsr|stmxcsr|fxsave[a-z0-9]*|fxrstor[a-z0-9]*|"
    r"xsave[a-z0-9]*|xrstor[a-z0-9]*|wait)$",
    re.IGNORECASE,
)
_RE_SIMD_SUFFIX_MNEM = re.compile(r"^[a-z0-9]+(?:ps|pd|ss|sd|dqa|dqu)$", re.IGNORECASE)


def audit_objdump_no_fpu_simd(obj_path: Path) -> tuple[int, list[str]]:
    """Inspect objdump -d --no-show-raw-insn strictly on instruction lines.
    Returns (total_instructions, forbidden_hits)."""
    res = run_cmd(["objdump", "-d", "--no-show-raw-insn", str(obj_path)], prepend_elan=False)
    if res.rc != 0:
        raise AssertionError(f"objdump failed ({res.rc}): {res.stderr or res.error}")

    total_insns = 0
    hits: list[str] = []
    for line in res.stdout.splitlines():
        m = re.match(r"^\s*[0-9a-f]+:\t(.+)$", line)
        if not m:
            continue
        body = m.group(1)
        body = re.sub(r"#.*$", "", body)
        body = re.sub(r"<[^>]+>", "", body).strip()
        if not body:
            continue
        tokens = body.split()
        idx = 0
        while idx < len(tokens) and tokens[idx].lower() in _X86_PREFIXES:
            idx += 1
        if idx >= len(tokens):
            continue
        mnem = tokens[idx]
        operands = " ".join(tokens[idx + 1:])
        total_insns += 1
        if (
            _RE_FORBIDDEN_REGS.search(operands)
            or _RE_X87_MNEM.match(mnem)
            or _RE_VEX_SIMD_MNEM.match(mnem)
            or _RE_SIMD_SUFFIX_MNEM.match(mnem)
        ):
            hits.append(f"{mnem} {operands}".strip())
    return total_insns, hits


def audit_objdump_has_ymm(obj_path: Path) -> int:
    """Count instructions referencing %ymm registers in an AVX2 object."""
    res = run_cmd(["objdump", "-d", "--no-show-raw-insn", str(obj_path)], prepend_elan=False)
    if res.rc != 0:
        raise AssertionError(f"objdump failed ({res.rc}): {res.stderr or res.error}")
    ymm_count = 0
    for line in res.stdout.splitlines():
        m = re.match(r"^\s*[0-9a-f]+:\t(.+)$", line)
        if not m:
            continue
        body = re.sub(r"#.*$", "", m.group(1))
        body = re.sub(r"<[^>]+>", "", body)
        if re.search(r"%ymm\d+\b", body, re.IGNORECASE):
            ymm_count += 1
    return ymm_count


def audit_stack_usage_file(su_path: Path, max_bytes: int = 512) -> tuple[int, int, list[str]]:
    """Parse GCC .su file: returns (func_count, max_seen_bytes, violations)."""
    text = require_utf8_lf(su_path, min_bytes=1)
    entries = 0
    max_seen = 0
    violations: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = re.match(r"^(.+?)\t(\d+)\t(\S+)$", line)
        if not m:
            violations.append(f"malformed .su line: {line}")
            continue
        func_loc, bytes_s, qual = m.group(1), int(m.group(2)), m.group(3)
        entries += 1
        if bytes_s > max_seen:
            max_seen = bytes_s
        if qual not in ("static", "dynamic,bounded"):
            violations.append(f"{func_loc}: unbounded stack qualifier '{qual}' ({bytes_s} B)")
        if bytes_s > max_bytes:
            violations.append(f"{func_loc}: stack {bytes_s} B > {max_bytes} B")
    return entries, max_seen, violations


# =============================================================================
# Lean 4 Nested-Comment Parser, Namespace/Theorem Resolver & Axiom Parser
# =============================================================================
def strip_lean_comments_and_strings(src: str) -> str:
    """Nested /- ... -/ comment, -- line comment, string, and char literal stripper."""
    out: list[str] = []
    i = 0
    n = len(src)
    depth = 0
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if depth > 0:
            if c == "/" and nxt == "-":
                depth += 1
                out.append("  ")
                i += 2
            elif c == "-" and nxt == "/":
                depth -= 1
                out.append("  ")
                i += 2
            else:
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue

        if c == "/" and nxt == "-":
            depth = 1
            out.append("  ")
            i += 2
        elif c == "-" and nxt == "-":
            out.append("  ")
            i += 2
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
        elif c == '"':
            out.append(" ")
            i += 1
            while i < n:
                ch = src[i]
                i += 1
                if ch == "\\" and i < n:
                    out.append("\n" if src[i] == "\n" else " ")
                    i += 1
                elif ch == '"':
                    out.append(" ")
                    break
                else:
                    out.append("\n" if ch == "\n" else " ")
        elif c == "'" and (i == 0 or not re.match(r"[A-Za-z0-9_']", src[i - 1])):
            # Lean character literal like 'a' or '\n' (not identifier prime h')
            if i + 2 < n and src[i + 1] != "\\" and src[i + 2] == "'":
                out.append("   ")
                i += 3
            elif i + 3 < n and src[i + 1] == "\\" and src[i + 3] == "'":
                out.append("    ")
                i += 4
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def resolve_lean_module_file(lean_dir: Path, mod_name: str) -> tuple[Path | None, str]:
    flat = lean_dir / f"{mod_name}.lean"
    if flat.is_file():
        return flat, mod_name
    nested = lean_dir / "VidaWave" / f"{mod_name}.lean"
    if nested.is_file():
        return nested, f"VidaWave.{mod_name}"
    return None, mod_name


def parse_lean_theorem_names(src_stripped: str) -> dict[str, list[str]]:
    """Extract theorem/lemma declarations resolving active namespace/section scopes."""
    scope_stack: list[tuple[str, list[str]]] = []  # ("ns"|"sec", parts)
    found: dict[str, list[str]] = {}

    re_ns = re.compile(r"^\s*namespace\s+([A-Za-z_][A-Za-z0-9_.']*)\b")
    re_sec = re.compile(r"^\s*section(?:\s+([A-Za-z_][A-Za-z0-9_.']*))?\b")
    re_end = re.compile(r"^\s*end(?:\s+([A-Za-z_][A-Za-z0-9_.']*))?\b")
    re_decl = re.compile(
        r"^\s*(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|noncomputable|local|scoped)\s+)*"
        r"(?:theorem|lemma)\s+([A-Za-z_][A-Za-z0-9_.']*)\b"
    )

    for line in src_stripped.splitlines():
        m_ns = re_ns.match(line)
        if m_ns:
            parts = [p for p in m_ns.group(1).split(".") if p]
            scope_stack.append(("ns", parts))
            continue
        m_sec = re_sec.match(line)
        if m_sec:
            parts = [p for p in (m_sec.group(1) or "").split(".") if p]
            scope_stack.append(("sec", parts))
            continue
        m_end = re_end.match(line)
        if m_end:
            if scope_stack:
                scope_stack.pop()
            continue
        m_decl = re_decl.match(line)
        if m_decl:
            raw_name = m_decl.group(1)
            if raw_name.startswith("_root_."):
                full = raw_name[len("_root_."):]
            else:
                active_ns: list[str] = []
                for kind, parts in scope_stack:
                    if kind == "ns":
                        active_ns.extend(parts)
                full = ".".join(active_ns + [raw_name]) if active_ns else raw_name
            short = full.split(".")[-1]
            found.setdefault(short, [])
            if full not in found[short]:
                found[short].append(full)
    return found


def parse_lean_axioms_output(text: str) -> dict[str, set[str]]:
    """Parse Lean 4 `#print axioms` output into {theorem_name: set(axioms)} (both full and short)."""
    result: dict[str, set[str]] = {}
    re_none = re.compile(r"'([^']+)'\s+does not depend on any axioms")
    re_some = re.compile(r"'([^']+)'\s+depends on axioms:\s*\[([^\]]*)\]")

    for line in text.splitlines():
        m0 = re_none.search(line)
        if m0:
            name = m0.group(1).strip()
            result[name] = set()
            result[name.split(".")[-1]] = set()
            continue
        m1 = re_some.search(line)
        if m1:
            name = m1.group(1).strip()
            axs = {tok.strip() for tok in m1.group(2).split(",") if tok.strip()}
            result[name] = axs
            result[name.split(".")[-1]] = axs
    return result


# =============================================================================
# Pure-Stdlib PNG (CRC-32 + IHDR + pHYs) & Poppler PDF Inspectors
# =============================================================================
def inspect_png(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise AssertionError(f"missing PNG file: {path}")
    data = path.read_bytes()
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError(f"invalid PNG signature: {path.name}")

    pos = 8
    width = 0
    height = 0
    x_ppm: int | None = None
    y_ppm: int | None = None
    unit: int | None = None
    saw_ihdr = False
    saw_iend = False
    chunks = 0

    while pos + 12 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        pos += 8
        if pos + length + 4 > len(data):
            raise AssertionError(f"truncated PNG chunk {ctype!r} in {path.name}")
        cdata = data[pos:pos + length]
        pos += length
        stored_crc, = struct.unpack(">I", data[pos:pos + 4])
        pos += 4
        calc_crc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        if calc_crc != stored_crc:
            raise AssertionError(
                f"PNG CRC-32 mismatch in chunk {ctype!r} of {path.name}: "
                f"stored=0x{stored_crc:08x} calc=0x{calc_crc:08x}"
            )
        chunks += 1
        if ctype == b"IHDR" and length == 13:
            width, height = struct.unpack(">II", cdata[:8])
            saw_ihdr = True
        elif ctype == b"pHYs" and length == 9:
            x_ppm, y_ppm, unit = struct.unpack(">IIB", cdata)
        elif ctype == b"IEND":
            saw_iend = True
            break

    if not saw_ihdr or not saw_iend:
        raise AssertionError(f"PNG missing IHDR or IEND: {path.name}")

    dpi_x = (x_ppm * 0.0254) if (unit == 1 and x_ppm is not None) else 0.0
    dpi_y = (y_ppm * 0.0254) if (unit == 1 and y_ppm is not None) else 0.0
    return {
        "size_bytes": len(data),
        "width": width,
        "height": height,
        "x_ppm": x_ppm,
        "y_ppm": y_ppm,
        "unit": unit,
        "dpi_x": dpi_x,
        "dpi_y": dpi_y,
        "chunks": chunks,
    }


def inspect_pdf(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise AssertionError(f"missing PDF file: {path}")
    raw = path.read_bytes()
    if len(raw) < 64 or not raw.startswith(b"%PDF-"):
        raise AssertionError(f"invalid PDF header: {path.name}")
    if b"%%EOF" not in raw[-1024:]:
        raise AssertionError(f"missing %%EOF trailer in PDF: {path.name}")

    info = run_cmd(["pdfinfo", str(path)], prepend_elan=False)
    if info.rc != 0:
        raise AssertionError(f"pdfinfo failed on {path.name}: {info.stderr or info.error}")
    m_pages = re.search(r"(?m)^Pages:\s*(\d+)\s*$", info.stdout)
    if not m_pages:
        raise AssertionError(f"pdfinfo did not report Pages on {path.name}")
    pages = int(m_pages.group(1))

    ff = run_cmd(["pdffonts", str(path)], prepend_elan=False)
    if ff.rc != 0:
        raise AssertionError(f"pdffonts failed on {path.name}: {ff.stderr or ff.error}")

    fonts: list[dict[str, str]] = []
    type3_fonts: list[str] = []
    lines = ff.stdout.splitlines()
    if len(lines) >= 2:
        sep = lines[1]
        spans = [(m.start(), m.end()) for m in re.finditer(r"-+", sep)]
        if len(spans) >= 2:
            for row in lines[2:]:
                if not row.strip():
                    continue
                name = row[spans[0][0]:spans[0][1]].strip()
                ftype = row[spans[1][0]:spans[1][1]].strip()
                enc = row[spans[2][0]:spans[2][1]].strip() if len(spans) > 2 else ""
                emb = row[spans[3][0]:spans[3][1]].strip() if len(spans) > 3 else ""
                fonts.append({"name": name, "type": ftype, "encoding": enc, "emb": emb})
                if ftype.lower() == "type 3":
                    type3_fonts.append(name)

    return {
        "size_bytes": len(raw),
        "pages": pages,
        "fonts": fonts,
        "type3_fonts": type3_fonts,
    }


# =============================================================================
# Pure-Stdlib CITATION.cff 1.2.0 YAML Subset Parser
# =============================================================================
def _strip_yaml_comment(line: str) -> str:
    in_sq = False
    in_dq = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and in_dq:
            i += 2
            continue
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif ch == "#" and not in_sq and not in_dq and (i == 0 or line[i - 1].isspace()):
            return line[:i].rstrip()
        i += 1
    if in_sq or in_dq:
        raise ValueError(f"unclosed quote in YAML line: {line!r}")
    return line.rstrip()


def _parse_yaml_scalar(val: str) -> Any:
    s = val.strip()
    if not s:
        return ""
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        items: list[str] = []
        cur: list[str] = []
        in_sq = False
        in_dq = False
        for ch in inner:
            if ch == "'" and not in_dq:
                in_sq = not in_sq
                cur.append(ch)
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
                cur.append(ch)
            elif ch == "," and not in_sq and not in_dq:
                items.append(str(_parse_yaml_scalar("".join(cur))))
                cur = []
            else:
                cur.append(ch)
        if in_sq or in_dq:
            raise ValueError(f"unclosed quote in flow list: {val!r}")
        items.append(str(_parse_yaml_scalar("".join(cur))))
        return items
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        if len(s) < 2:
            raise ValueError(f"malformed quoted scalar: {val!r}")
        return s[1:-1]
    return s


def parse_cff_simple(text: str) -> dict[str, Any]:
    """Pure-stdlib strict parser for CITATION.cff 1.2.0 YAML subset."""
    if "\t" in text:
        raise ValueError("tab indentation is forbidden in YAML/CITATION.cff")

    raw_lines = text.splitlines()
    lines: list[tuple[int, str]] = []
    for ln in raw_lines:
        stripped = _strip_yaml_comment(ln)
        if not stripped.strip() or stripped.strip() in ("---", "..."):
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        lines.append((indent, stripped.strip()))

    def parse_block(idx: int, min_indent: int) -> tuple[Any, int]:
        if idx >= len(lines):
            return {}, idx
        base_indent = lines[idx][0]
        if base_indent < min_indent:
            return {}, idx
        if lines[idx][1].startswith("- ") or lines[idx][1] == "-":
            arr: list[Any] = []
            while idx < len(lines) and lines[idx][0] == base_indent:
                content = lines[idx][1]
                if not (content.startswith("- ") or content == "-"):
                    break
                rest = content[2:].strip() if content.startswith("- ") else ""
                idx += 1
                if not rest:
                    val, idx = parse_block(idx, base_indent + 1)
                    arr.append(val)
                elif ":" in rest and not rest.startswith(('"', "'")):
                    k, v = rest.split(":", 1)
                    item: dict[str, Any] = {}
                    k = k.strip()
                    v = v.strip()
                    if v in ("|", ">", "|-", ">-"):
                        blk_lines: list[str] = []
                        while idx < len(lines) and lines[idx][0] > base_indent:
                            blk_lines.append(lines[idx][1])
                            idx += 1
                        item[k] = " ".join(blk_lines)
                    elif v == "":
                        sub, idx = parse_block(idx, base_indent + 2)
                        item[k] = sub
                    else:
                        item[k] = _parse_yaml_scalar(v)
                    while idx < len(lines) and lines[idx][0] > base_indent:
                        sub_ind, sub_txt = lines[idx]
                        if ":" not in sub_txt:
                            raise ValueError(f"expected key: value inside list mapping: {sub_txt!r}")
                        sk, sv = sub_txt.split(":", 1)
                        sk = sk.strip()
                        sv = sv.strip()
                        idx += 1
                        if sv in ("|", ">", "|-", ">-"):
                            blk: list[str] = []
                            while idx < len(lines) and lines[idx][0] > sub_ind:
                                blk.append(lines[idx][1])
                                idx += 1
                            item[sk] = " ".join(blk)
                        elif sv == "":
                            subv, idx = parse_block(idx, sub_ind + 1)
                            item[sk] = subv
                        else:
                            item[sk] = _parse_yaml_scalar(sv)
                    arr.append(item)
                else:
                    arr.append(_parse_yaml_scalar(rest))
            return arr, idx

        mapping: dict[str, Any] = {}
        while idx < len(lines) and lines[idx][0] == base_indent:
            content = lines[idx][1]
            if content.startswith("- "):
                break
            if ":" not in content:
                raise ValueError(f"expected 'key: value' in CFF mapping: {content!r}")
            k, v = content.split(":", 1)
            k = k.strip()
            v = v.strip()
            idx += 1
            if v in ("|", ">", "|-", ">-"):
                blk_lines = []
                while idx < len(lines) and lines[idx][0] > base_indent:
                    blk_lines.append(lines[idx][1])
                    idx += 1
                mapping[k] = " ".join(blk_lines)
            elif v == "":
                if idx < len(lines) and lines[idx][0] > base_indent:
                    sub, idx = parse_block(idx, base_indent + 1)
                    mapping[k] = sub
                else:
                    mapping[k] = ""
            else:
                mapping[k] = _parse_yaml_scalar(v)
        return mapping, idx

    parsed, _ = parse_block(0, 0)
    if not isinstance(parsed, dict):
        raise ValueError("top-level CITATION.cff must be a YAML mapping")
    return parsed


# =============================================================================
# CSV & BibTeX Parsers
# =============================================================================
_FORBIDDEN_CSV_CELLS = frozenset({
    "nan", "-nan", "+nan", "inf", "-inf", "+inf", "infinity",
    "todo", "tbd", "xxx", "fixme", "placeholder",
})


def parse_csv_strict(path: Path, min_rows: int = 1) -> tuple[list[str], list[list[str]]]:
    text = require_utf8_lf(path, min_bytes=5)
    reader = csv.reader(io.StringIO(text))
    all_rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not all_rows:
        raise AssertionError(f"CSV has no rows: {path.name}")
    headers = [h.strip() for h in all_rows[0]]
    if len(headers) < 2 or any(not h for h in headers):
        raise AssertionError(f"CSV invalid header in {path.name}: {headers}")
    if len(set(headers)) != len(headers):
        raise AssertionError(f"CSV duplicate header columns in {path.name}: {headers}")
    rows = all_rows[1:]
    if len(rows) < min_rows:
        raise AssertionError(f"CSV {path.name} has {len(rows)} data rows (need >= {min_rows})")

    ncols = len(headers)
    for ridx, row in enumerate(rows, start=2):
        if len(row) != ncols:
            raise AssertionError(f"jagged CSV row {ridx} in {path.name}: {len(row)} != {ncols}")
        for cell in row:
            c = cell.strip()
            cl = c.lower()
            if cl in _FORBIDDEN_CSV_CELLS:
                raise AssertionError(f"forbidden token '{c}' in {path.name} row {ridx}")
            # If cell looks numeric, ensure it parses as finite float
            if re.match(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$", c):
                val = float(c)
                if not math.isfinite(val):
                    raise AssertionError(f"non-finite numeric cell '{c}' in {path.name} row {ridx}")
    return headers, rows


def extract_prereg_verdicts_csv(path: Path) -> dict[str, str]:
    headers, rows = parse_csv_strict(path, min_rows=6)
    verdicts: dict[str, str] = {}
    for row in rows:
        pid = None
        verdict = None
        for cell in row:
            c = cell.strip()
            if re.match(r"^P[1-6]$", c):
                pid = c
            elif c in ("CUMPLE", "FALLA"):
                verdict = c
        if pid is not None:
            if pid in verdicts:
                raise AssertionError(f"duplicate prediction {pid} in {path.name}")
            if verdict is None:
                raise AssertionError(f"prediction {pid} missing literal CUMPLE/FALLA in {path.name}")
            verdicts[pid] = verdict
    missing = [f"P{i}" for i in range(1, 7) if f"P{i}" not in verdicts]
    if missing:
        raise AssertionError(f"missing predictions {missing} in {path.name} (headers={headers})")
    return verdicts


def extract_prereg_verdicts_text(text: str) -> dict[str, str]:
    """Extract unambiguous P1..P6 -> CUMPLE/FALLA verdicts from Markdown/LaTeX tables or bullets."""
    verdicts: dict[str, str] = {}
    for line in text.splitlines():
        m_p = re.search(r"(?<![A-Za-z0-9_])`?\**(P[1-6])`?\**(?![A-Za-z0-9_a-z])", line)
        if not m_p:
            continue
        pid = m_p.group(1)
        has_c = bool(re.search(r"\bCUMPLE\b", line))
        has_f = bool(re.search(r"\bFALLA\b", line))
        if has_c and not has_f:
            verdicts[pid] = "CUMPLE"
        elif has_f and not has_c:
            verdicts[pid] = "FALLA"
    return verdicts


def parse_bibtex_entries(text: str) -> list[tuple[str, str, str]]:
    """Parse @type{key, ...} BibTeX entries verifying balanced braces and no duplicate keys."""
    entries: list[tuple[str, str, str]] = []
    seen_keys: set[str] = set()
    i = 0
    n = len(text)
    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        m = re.match(r"@([A-Za-z]+)\s*([{(])", text[at:])
        if not m:
            i = at + 1
            continue
        etype = m.group(1).lower()
        open_ch = m.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        start_body = at + m.end()
        depth = 1
        j = start_body
        while j < n and depth > 0:
            if text[j] == open_ch:
                depth += 1
            elif text[j] == close_ch:
                depth -= 1
            j += 1
        if depth != 0:
            raise AssertionError(f"unbalanced braces in BibTeX entry @{etype} at offset {at}")
        body = text[start_body:j - 1]
        if etype not in ("comment", "preamble", "string"):
            comma = body.find(",")
            if comma == -1:
                raise AssertionError(f"BibTeX entry @{etype} missing citation key comma")
            key = body[:comma].strip()
            if not key:
                raise AssertionError(f"empty BibTeX key in @{etype}")
            if key in seen_keys:
                raise AssertionError(f"duplicate BibTeX key: {key}")
            seen_keys.add(key)
            entries.append((etype, key, body[comma + 1:]))
        i = j
    return entries


def strip_tex_comments(text: str) -> str:
    out_lines: list[str] = []
    for line in text.splitlines():
        # Strip unescaped % comments
        m = re.search(r"(?<!\\)%", line)
        out_lines.append(line[:m.start()] if m else line)
    return "\n".join(out_lines)
