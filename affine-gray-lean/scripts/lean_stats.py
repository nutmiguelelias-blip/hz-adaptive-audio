#!/usr/bin/env python3
"""Count lines, declarations and tactic uses in the Lean sources (comments stripped).
Usage: python3 lean_stats.py FILE.lean [FILE.lean ...]"""
import re
import sys


def strip_comments(src):
    out, i, depth = [], 0, 0
    while i < len(src):
        if src.startswith("/-", i):
            depth += 1
            i += 2
        elif depth and src.startswith("-/", i):
            depth -= 1
            i += 2
        elif depth:
            if src[i] == "\n":
                out.append("\n")
            i += 1
        elif src.startswith("--", i):
            while i < len(src) and src[i] != "\n":
                i += 1
        else:
            out.append(src[i])
            i += 1
    return "".join(out)


TACTICS = ["have", "omega", "rw", "rwa", "simp", "simp_all", "simpa", "exact", "intro", "decide",
           "unfold", "by_cases", "cases", "rcases", "rfl", "apply", "subst", "induction", "calc",
           "generalize", "refine", "constructor", "funext"]

for path in sys.argv[1:]:
    raw = open(path, encoding="utf-8").read()
    code = strip_comments(raw)
    lines = [l for l in code.split("\n") if l.strip()]
    decl = lambda kw: len(re.findall(r"^\s*(?:private\s+)?%s\s" % kw, code, re.M))
    priv = len(re.findall(r"^\s*private\s+theorem\s", code, re.M))
    print(f"== {path}")
    print(f"total lines {raw.count(chr(10))}, code lines {len(lines)}, theorem {decl('theorem')} "
          f"(private {priv}), def {decl('def')}, abbrev {decl('abbrev')}, lemma {decl('lemma')}")
    counts = {t: len(re.findall(r"(?<![\w.])%s(?![\w.'])" % re.escape(t), code)) for t in TACTICS}
    print("  " + ", ".join(f"{t} {n}" for t, n in sorted(counts.items(), key=lambda kv: -kv[1]) if n))
    for bad in ["sorry", "admit", "axiom", "native_decide", "bv_decide", "unsafe", "implemented_by"]:
        n = len(re.findall(r"(?<![\w.])%s(?![\w.])" % bad, code))
        if n:
            print(f"  WARNING: {bad} x{n}")
