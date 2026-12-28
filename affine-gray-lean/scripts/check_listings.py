#!/usr/bin/env python3
"""Compare the Lean listings printed in the article with the Lean source files.

Every non-blank line of every `leancode` environment of paper/paper.tex must occur in one of
the files lean/*.lean, either verbatim or followed by the token that opens a proof
(`:= by`, `:=` or `by`).  Standard library only.  Usage: python3 scripts/check_listings.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEX = (ROOT / "paper" / "paper.tex").read_text(encoding="utf8")
SOURCES = sorted((ROOT / "lean").glob("*.lean"))
LINES = {line.rstrip() for f in SOURCES for line in f.read_text(encoding="utf8").split("\n")}


def found(line):
    line = line.rstrip()
    return not line.strip() or any(line + tail in LINES for tail in ("", " := by", " :=", " by"))


def main():
    blocks = re.findall(r"\\begin\{leancode\}\n(.*?)\\end\{leancode\}", TEX, flags=re.S)
    missing = [(i + 1, line) for i, b in enumerate(blocks) for line in b.split("\n") if not found(line)]
    total = sum(1 for b in blocks for line in b.split("\n") if line.strip())
    print(f"{len(blocks)} listings, {total} lines, {len(missing)} not found in {len(SOURCES)} Lean files")
    for i, line in missing:
        print(f"  listing {i}: {line}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
