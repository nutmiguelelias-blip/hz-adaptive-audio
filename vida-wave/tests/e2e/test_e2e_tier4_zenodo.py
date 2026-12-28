#!/usr/bin/env python3
"""Tier 4 Scenario 5 — Skeptical-Reviewer Zenodo Open Science Full Package Suite (20 checks)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_py_common as C  # noqa: E402


def _has_sole_author(text: str) -> bool:
    return (
        "Miguel Elías Flores" in text
        or "Miguel El\\'{\\i}as Flores" in text
        or "Miguel El\\'ias Flores" in text
    ) and "Investigador independiente" in text


def _section_body_len(text: str, heading_pattern: str) -> int:
    m = re.search(heading_pattern, text, re.IGNORECASE)
    if not m:
        return -1
    rest = text[m.end():]
    m_next = re.search(r"(?m)^(?:##+\s+|\\section\{|\\subsection\{|\\bibliography|\\end\{document\})", rest)
    body = rest[:m_next.start()] if m_next else rest
    return len(body.strip())


def _parse_manifest_entries(manifest_path: Path) -> dict[str, str]:
    txt = C.require_utf8_lf(manifest_path, min_bytes=64)
    entries: dict[str, str] = {}
    for ln in txt.splitlines():
        if not ln.strip():
            continue
        m = re.match(r"^([0-9a-f]{64})  ([^\r\n]+)$", ln)
        assert m is not None, f"malformed MANIFEST.sha256 line: {ln[:80]}"
        digest, rel = m.group(1), m.group(2)
        assert rel not in entries, f"duplicate path in MANIFEST.sha256: {rel}"
        entries[rel] = digest
    return entries


def main() -> int:
    parser = C.build_arg_parser("VIDA-Wave v1.0.0 Tier 4 Scenario 5 Zenodo Open Science Suite")
    args = parser.parse_args()
    repo_root, vw_dir, _build_dir = C.resolve_paths(args)

    runner = C.TestRunner(
        suite="tier4_zenodo",
        tier=4,
        script_name=Path(__file__).name,
        repo_root=repo_root,
        vida_wave_dir=vw_dir,
        filter_str=args.filter,
    )

    lean_dir = vw_dir / "lean"
    datos_dir = vw_dir / "evidencia" / "datos"
    paper_dir = vw_dir / "paper"
    tex_path = paper_dir / "manuscrito_vida_wave.tex"
    md_path = paper_dir / "MANUSCRITO-ZENODO.md"
    pdf_path = paper_dir / "manuscrito_vida_wave.pdf"
    manifest_path = vw_dir / "MANIFEST.sha256"

    # =========================================================================
    # Group 1: zenodo_metadata (4 Tests)
    # =========================================================================
    def t4_zen_01() -> str:
        obj = json.loads(C.require_utf8_lf(vw_dir / ".zenodo.json", min_bytes=50))
        assert isinstance(obj, dict), ".zenodo.json must be JSON object"
        assert obj.get("upload_type") in ("publication", "software"), f"bad upload_type: {obj.get('upload_type')}"
        assert str(obj.get("version")) == "1.0.0", f"version={obj.get('version')!r} != '1.0.0'"
        assert "VIDA-Wave" in str(obj.get("title", "")), "title missing VIDA-Wave"
        desc = str(obj.get("description", ""))
        assert len(desc) >= 80, "description too short"
        has_es = bool(re.search(r"\b(?:compresi[oó]n|audio|verificaci[oó]n|biyecci[oó]n|reproducible)\b", desc, re.IGNORECASE))
        has_en = bool(re.search(r"\b(?:lossless|audio|verification|freestanding|open|deterministic|bijection)\b", desc, re.IGNORECASE))
        assert has_es and has_en, "description must be bilingual (Spanish + English)"
        kws = obj.get("keywords")
        assert isinstance(kws, list) and len(set(str(k) for k in kws)) >= 5, "keywords must have >= 5 distinct strings"
        return f".zenodo.json schema OK (upload_type={obj['upload_type']}, {len(kws)} keywords)"

    def t4_zen_02() -> str:
        obj = json.loads(C.require_utf8_lf(vw_dir / ".zenodo.json", min_bytes=50))
        creators = obj.get("creators")
        assert isinstance(creators, list) and len(creators) == 1, f"creators must have exact length 1, got {creators}"
        c0 = creators[0]
        nm = str(c0.get("name", ""))
        assert "Miguel" in nm and "Flores" in nm, f"creator name mismatch: {nm!r}"
        assert c0.get("affiliation") == "Independent researcher", f"creator missing independent status: {c0}"
        raw = json.dumps(obj, ensure_ascii=False).lower()
        assert "apache-2.0" in raw, ".zenodo.json missing Apache-2.0"
        assert "cc-by-4.0" in raw, ".zenodo.json missing CC-BY-4.0 documentation/dataset license"
        return "sole creator Miguel Elías Flores (independent researcher) + Apache-2.0 & CC-BY-4.0"

    def t4_zen_03() -> str:
        txt = C.require_utf8_lf(vw_dir / "CITATION.cff", min_bytes=50)
        obj = C.parse_cff_simple(txt)
        assert str(obj.get("cff-version")) == "1.2.0", f"cff-version={obj.get('cff-version')!r}"
        assert str(obj.get("version")) == "1.0.0", f"version={obj.get('version')!r}"
        assert "VIDA-Wave" in str(obj.get("title", "")), "CITATION.cff title missing VIDA-Wave"
        authors = obj.get("authors")
        assert isinstance(authors, list) and len(authors) == 1, f"CITATION.cff authors must have length 1: {authors}"
        a0 = authors[0]
        assert isinstance(a0, dict)
        full_a = f"{a0.get('given-names', '')} {a0.get('family-names', '')}"
        assert "Miguel" in full_a and "Flores" in full_a, f"unexpected author: {a0}"
        assert a0.get("affiliation") == "Independent researcher", f"missing independent status in CFF author"
        assert "Apache-2.0" in txt and "CC-BY-4.0" in txt, "CITATION.cff missing Apache-2.0 & CC-BY-4.0"
        return "CITATION.cff 1.2.0 sole author & dual license verified"

    def t4_zen_04() -> str:
        lc = C.require_utf8_lf(vw_dir / "LICENSE-CODE", min_bytes=10000)
        ld = C.require_utf8_lf(vw_dir / "LICENSE-DOCS", min_bytes=15000)
        rd = C.require_utf8_lf(vw_dir / "README.md", min_bytes=200)
        assert "Apache License" in lc and "Miguel Elías Flores" in lc
        assert "Attribution 4.0 International" in ld and "Miguel Elías Flores" in ld
        assert "Apache-2.0" in rd and "CC-BY-4.0" in rd, "vida-wave/README.md missing dual licenses"
        assert re.search(r"evidencia/datos|csv|datos", rd, re.IGNORECASE), (
            "vida-wave/README.md missing CC-BY-4.0 coverage note for CSV datasets in evidencia/datos/"
        )
        return "LICENSE-CODE, LICENSE-DOCS & vida-wave/README.md dual licensing verified"

    runner.check("T4_ZEN_01", "F21", "zenodo_metadata", ".zenodo.json strict bilingual schema", t4_zen_01)
    runner.check("T4_ZEN_02", "F21", "zenodo_metadata", ".zenodo.json sole author & dual licensing", t4_zen_02)
    runner.check("T4_ZEN_03", "F21", "zenodo_metadata", "CITATION.cff 1.2.0 sole author & dual licensing", t4_zen_03)
    runner.check("T4_ZEN_04", "F03", "zenodo_metadata", "dual licenses & README CSV dataset scope", t4_zen_04)

    # =========================================================================
    # Group 2: reproducibility_guide (3 Tests)
    # =========================================================================
    def t4_rep_01() -> str:
        txt = C.require_utf8_lf(vw_dir / "REPRODUCIR.md", min_bytes=200)
        assert re.search(r"\bmake\b|build_and_verify\.py", txt), "REPRODUCIR.md missing C11 build/verify command"
        assert "lake build" in txt and "elan" in txt.lower(), "REPRODUCIR.md missing Lean 4 lake build + elan PATH"
        assert "generar_figuras.py" in txt and "auditar_cifras.py" in txt, (
            "REPRODUCIR.md missing figure/audit regeneration commands"
        )
        return "REPRODUCIR.md covers all 3 reproduction stages (C11, Lean 4, figures+audit)"

    def t4_rep_02() -> str:
        txt = C.require_utf8_lf(vw_dir / "REPRODUCIR.md", min_bytes=200)
        assert "sha256sum -c" in txt, "REPRODUCIR.md missing sha256sum -c"
        assert "PREDICCIONES-SELLADAS.sha256" in txt, "REPRODUCIR.md missing PREDICCIONES-SELLADAS.sha256"
        assert "MANIFEST.sha256" in txt, "REPRODUCIR.md missing MANIFEST.sha256"
        return "REPRODUCIR.md documents sha256sum -c on both preregistration & MANIFEST"

    def t4_rep_03() -> str:
        C.require_utf8_lf(vw_dir / "REPRODUCIR.md", min_bytes=200)
        required_refs = (
            "scripts/build_and_verify.py",
            "scripts/generar_figuras.py",
            "scripts/auditar_cifras.py",
            "Makefile",
            "MANIFEST.sha256",
            "evidencia/informes/PREDICCIONES-SELLADAS.sha256",
        )
        missing = [r for r in required_refs if not (vw_dir / r).is_file()]
        assert not missing, f"files referenced by REPRODUCIR.md missing on disk: {missing}"
        return f"{len(required_refs)}/{len(required_refs)} files referenced in REPRODUCIR.md exist"

    runner.check("T4_REP_01", "F21", "reproducibility", "REPRODUCIR.md 3-stage reviewer workflow", t4_rep_01)
    runner.check("T4_REP_02", "F04", "reproducibility", "REPRODUCIR.md cryptographic sha256sum -c", t4_rep_02)
    runner.check("T4_REP_03", "F02", "reproducibility", "all REPRODUCIR.md referenced files exist", t4_rep_03)

    # =========================================================================
    # Group 3: manuscript_completeness (7 Tests — BOTH .tex AND .md)
    # =========================================================================
    def t4_pap_01() -> str:
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            assert not re.search(r"\b(?:TODO|TBD|FIXME|XXX)\b", txt), f"placeholder in {p.name}"
            assert re.search(r"\bResumen\b", txt, re.IGNORECASE), f"{p.name} missing Resumen"
            assert re.search(r"\bAbstract\b", txt, re.IGNORECASE), f"{p.name} missing Abstract"
        return "both .tex & .md >= 5 KB, UTF-8 LF, 0 placeholders, Resumen + Abstract"

    def t4_pap_02() -> str:
        req_toks = (
            "CaracterizacionF", "LiftingExacto", "ZigZag",
            "F_universal_bijective_iff", "F_mirror_symmetry",
            "lift_inv_fwd", "lpc_decode_encode", "zigzag_bijective",
            "propext", "Classical.choice", "Quot.sound",
        )
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            norm = txt.replace("\\_", "_")
            for tok in req_toks:
                assert tok in norm, f"{p.name} missing Lean formal verification item '{tok}'"
            assert re.search(r"0\s+`?sorry|sorry`?\s*[:=]\s*0|cero\s+`?sorry", norm, re.IGNORECASE), (
                f"{p.name} missing explicit 0 sorry attestation"
            )
        return "Lean 4 table, key theorems, standard axioms & 0 sorry documented in .tex & .md"

    def t4_pap_03() -> str:
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            norm = txt.replace("\\_", "_")
            for pat in (r"freestanding", r"\b512\b", r"\b64\b", r"vida_wave_ctx",
                        r"SWAR|GPR", r"AVX2", r"VIDA_FLAG_SIMD_SAVED", r"BIST", r"0x8000|8000"):
                assert re.search(pat, norm, re.IGNORECASE), f"{p.name} missing C11/BIST detail '{pat}'"
        return "C11 freestanding, stack/align, GPR/SWAR/AVX2 & Double BIST in .tex & .md"

    def t4_pap_04() -> str:
        csv_v = C.extract_prereg_verdicts_csv(datos_dir / "evaluacion_prerregistro.csv")
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            norm = txt.replace("\\_", "_")
            assert "evidencia/datos" in norm or ".csv" in norm, f"{p.name} missing CSV data link"
            assert "PREDICCIONES-SELLADAS" in norm, f"{p.name} missing PREDICCIONES-SELLADAS reference"
            for i in range(1, 7):
                assert re.search(rf"\bP{i}\b", norm), f"{p.name} missing P{i}"
            assert "CUMPLE" in norm or "FALLA" in norm, f"{p.name} missing literal CUMPLE/FALLA"
            mv = C.extract_prereg_verdicts_text(norm)
            for pid, vc in csv_v.items():
                if pid in mv:
                    assert mv[pid] == vc, f"{p.name} contradicts CSV on {pid}: {mv[pid]} != {vc}"
        return "CSV links, PREDICCIONES-SELLADAS & consistent P1..P6 verdicts in .tex & .md"

    def t4_pap_05() -> str:
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            blen = _section_body_len(txt, r"(?:##+\s*|\\section\{)[^\n]*Errores encontrados y corregidos[^\n]*")
            assert blen >= 200, f"{p.name} 'Errores encontrados y corregidos' missing or too short ({blen} chars)"
        return "'Errores encontrados y corregidos' substantive (>= 200 chars) in .tex & .md"

    def t4_pap_06() -> str:
        disclaimers = (
            ("not_crypto", r"cifrado|criptogr"),
            ("not_compress", r"biyecci[^\n]{0,140}comprim|comprim[^\n]{0,140}biyecci"),
            ("not_ecc", r"\bECC\b|corrector"),
            ("not_landauer", r"Landauer[^\n]{0,160}CMOS|CMOS[^\n]{0,160}Landauer"),
            ("peer_review_pending", r"revisi[oó]n por pares[^\n]{0,140}pendiente|pendiente[^\n]{0,140}revisi[oó]n por pares"),
        )
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            blen = _section_body_len(txt, r"(?:##+\s*|\\section\{)[^\n]*Qu[eé]\s+NO\s+afirmamos[^\n]*")
            assert blen >= 150, f"{p.name} missing dedicated 'Qué NO afirmamos' section"
            for label, pat in disclaimers:
                assert re.search(pat, txt, re.IGNORECASE), f"{p.name} missing NO-claim '{label}'"
        return "'Qué NO afirmamos' + all 5 disclaimers verified in .tex & .md"

    def t4_pap_07() -> str:
        open_items = (
            ("mcu_rtos", r"\bMCU\b|\bRTOS\b"),
            ("k32_k64", r"k\s*=\s*32|32/64|64\s*bits"),
            ("observational_corpora", r"corpus|observacional"),
        )
        for p in (tex_path, md_path):
            txt = C.require_utf8_lf(p, min_bytes=5000)
            blen = _section_body_len(txt, r"(?:##+\s*|\\section\{)[^\n]*Qu[eé]\s+sigue\s+abierto[^\n]*")
            assert blen >= 120, f"{p.name} missing dedicated 'Qué sigue abierto' section"
            for label, pat in open_items:
                assert re.search(pat, txt, re.IGNORECASE), f"{p.name} missing open item '{label}'"
            assert _has_sole_author(txt), f"{p.name} missing Miguel Elías Flores / Investigador independiente"
            assert re.search(r"inteligencia artificial|modelos de IA|\bIA\b", txt, re.IGNORECASE), (
                f"{p.name} missing AI transparency disclosure"
            )
            assert re.search(r"revisi[oó]n por pares[^\n]{0,140}pendiente|pendiente[^\n]{0,140}revisi[oó]n por pares",
                             txt, re.IGNORECASE), f"{p.name} missing pending peer-review notice"
        return "'Qué sigue abierto' (3 items) + Rule 0.3 authorship & AI disclosure in .tex & .md"

    runner.check("T4_PAP_01", "F19", "manuscript_complete", ".tex & .md size, UTF-8 LF, Resumen & Abstract", t4_pap_01)
    runner.check("T4_PAP_02", "F13", "manuscript_complete", "Lean 4 table, theorems, #print axioms & 0 sorry", t4_pap_02)
    runner.check("T4_PAP_03", "F05", "manuscript_complete", "C11 freestanding, SIMD isolation & Double BIST", t4_pap_03)
    runner.check("T4_PAP_04", "F04", "manuscript_complete", "CSV links & literal P1..P6 verdicts parity", t4_pap_04)
    runner.check("T4_PAP_05", "F19", "manuscript_complete", "mandatory section 'Errores encontrados y corregidos'", t4_pap_05)
    runner.check("T4_PAP_06", "F19", "manuscript_complete", "mandatory section 'Qué NO afirmamos' (5 claims)", t4_pap_06)
    runner.check("T4_PAP_07", "F19", "manuscript_complete", "mandatory 'Qué sigue abierto' (3 items) & Rule 0.3", t4_pap_07)

    # =========================================================================
    # Group 4: compiled_pdf_audit (3 Tests)
    # =========================================================================
    def t4_pdf_01() -> str:
        info = C.inspect_pdf(pdf_path)
        assert info["size_bytes"] >= 5000, f"manuscrito_vida_wave.pdf too small ({info['size_bytes']} B)"
        assert info["pages"] >= 1, "manuscrito_vida_wave.pdf has 0 pages"
        return f"manuscrito_vida_wave.pdf valid ({info['pages']} pages, {info['size_bytes']} B)"

    def t4_pdf_02() -> str:
        info = C.inspect_pdf(pdf_path)
        assert len(info["fonts"]) >= 1, "pdffonts reported 0 fonts"
        assert not info["type3_fonts"], f"manuscrito_vida_wave.pdf embeds Type 3 fonts: {info['type3_fonts']}"
        return f"pdffonts clean ({len(info['fonts'])} fonts, 0 Type 3)"

    def t4_pdf_03() -> str:
        tex = C.strip_tex_comments(C.require_utf8_lf(tex_path, min_bytes=5000))
        for tok in ("\\documentclass", "\\begin{document}", "\\end{document}",
                    "\\usepackage{lmodern}", "fontenc"):
            assert tok in tex, f"manuscrito_vida_wave.tex missing '{tok}'"
        assert "\\bibliography" in tex or "\\printbibliography" in tex, "missing \\bibliography in .tex"
        entries = _parse_manifest_entries(manifest_path)
        clutter_pat = re.compile(r"(?:^|/)(?:build|\.lake)/|\.(?:aux|log|bbl|blg|fls|fdb_latexmk|out|toc|su)$")
        bad = [rel for rel in entries if clutter_pat.search(rel)]
        assert not bad, f"build/LaTeX clutter found in MANIFEST.sha256: {bad}"
        return "LaTeX structure valid & MANIFEST.sha256 has 0 build/LaTeX clutter"

    runner.check("T4_PDF_01", "F19", "compiled_pdf", "manuscrito_vida_wave.pdf >= 5 KB & Pages >= 1", t4_pdf_01)
    runner.check("T4_PDF_02", "F02", "compiled_pdf", "pdffonts >= 1 font & 0 Type 3 bitmap fonts", t4_pdf_02)
    runner.check("T4_PDF_03", "F19", "compiled_pdf", "LaTeX structure & zero clutter in MANIFEST", t4_pdf_03)

    # =========================================================================
    # Group 5: manifest_cryptographic_seal (3 Tests)
    # =========================================================================
    def t4_man_01() -> str:
        entries = _parse_manifest_entries(manifest_path)
        assert len(entries) >= 25, f"MANIFEST.sha256 lists only {len(entries)} files (expected >= 25)"
        assert "MANIFEST.sha256" not in entries, "MANIFEST.sha256 must not self-reference"
        r = C.run_cmd(["sha256sum", "-c", "MANIFEST.sha256"], cwd=vw_dir, prepend_elan=False)
        assert r.rc == 0, f"sha256sum -c MANIFEST.sha256 failed: {(r.stderr or r.stdout)[:200]}"
        assert "FAILED" not in r.stdout, f"FAILED entry in sha256sum output: {r.stdout[:200]}"
        ok_lines = [ln for ln in r.stdout.splitlines() if ln.strip().endswith(": OK")]
        assert len(ok_lines) == len(entries), f"OK count {len(ok_lines)} != manifest entries {len(entries)}"
        return f"sha256sum -c MANIFEST.sha256: {len(ok_lines)}/{len(entries)} OK"

    def t4_man_02() -> str:
        entries = _parse_manifest_entries(manifest_path)
        required_exact = [
            "include/vida_wave.h",
            "src/vida_wave.c",
            "src/vida_wave_avx2.c",
            "Makefile",
            "lean/lean-toolchain",
            "lean/VidaWave.lean",
            "lean/AXIOMAS_VERIFICADOS.txt",
            "scripts/build_and_verify.py",
            "scripts/generar_figuras.py",
            "scripts/auditar_cifras.py",
            "evidencia/informes/PREDICCIONES-SELLADAS.md",
            "evidencia/informes/PREDICCIONES-SELLADAS.sha256",
            "evidencia/informes/EVALUACION-PRERREGISTRO.md",
            "evidencia/informes/PREVIOS.md",
            "paper/bibliografia.bib",
            "paper/manuscrito_vida_wave.tex",
            "paper/manuscrito_vida_wave.pdf",
            "paper/MANUSCRITO-ZENODO.md",
            ".zenodo.json",
            "CITATION.cff",
            "LICENSE-CODE",
            "LICENSE-DOCS",
            "REPRODUCIR.md",
            "README.md",
        ]
        for csv_name in C.REQUIRED_CSVS:
            required_exact.append(f"evidencia/datos/{csv_name}")
        for fig_base in C.REQUIRED_FIGURES:
            required_exact.append(f"evidencia/figuras/{fig_base}.png")
            required_exact.append(f"evidencia/figuras/{fig_base}.pdf")

        missing = [rel for rel in required_exact if rel not in entries]
        assert not missing, f"MANIFEST.sha256 missing mandatory deliverables: {missing[:10]}"
        assert ("lean/lakefile.toml" in entries or "lean/lakefile.lean" in entries), (
            "MANIFEST.sha256 missing lean/lakefile.{toml,lean}"
        )
        for mod in ("CaracterizacionF", "LiftingExacto", "ZigZag"):
            p, _ = C.resolve_lean_module_file(lean_dir, mod)
            cand1 = f"lean/{mod}.lean"
            cand2 = f"lean/VidaWave/{mod}.lean"
            assert cand1 in entries or cand2 in entries, f"MANIFEST.sha256 missing {mod}.lean"
            if p is not None:
                rel_p = str(p.relative_to(vw_dir))
                assert rel_p in entries, f"MANIFEST.sha256 missing actual module path {rel_p}"
        return f"MANIFEST.sha256 covers 100% of mandatory Zenodo deliverables ({len(entries)} total)"

    def t4_man_03() -> str:
        entries = _parse_manifest_entries(manifest_path)
        key = "evidencia/informes/PREDICCIONES-SELLADAS.md"
        assert key in entries, f"MANIFEST.sha256 missing {key}"
        assert entries[key] == C.FROZEN_PREREG_SHA256, (
            f"MANIFEST.sha256 digest for {key} ({entries[key]}) != immutable M1 seal ({C.FROZEN_PREREG_SHA256})"
        )
        return f"MANIFEST.sha256 bound to immutable M1 seal ({C.FROZEN_PREREG_SHA256[:16]}...)"

    runner.check("T4_MAN_01", "F21", "manifest_seal", "sha256sum -c MANIFEST.sha256 100% OK", t4_man_01)
    runner.check("T4_MAN_02", "F21", "manifest_seal", "MANIFEST.sha256 covers all Zenodo deliverables", t4_man_02)
    runner.check("T4_MAN_03", "F04", "manifest_seal", "MANIFEST.sha256 matches immutable M1 seal", t4_man_03)

    return runner.finish(json_out=args.json_out, print_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
