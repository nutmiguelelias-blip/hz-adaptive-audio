# When is ((a·h + c) mod 2^k) XOR ⌊h/2⌋ a permutation?

Supplementary material and source of the article
*When is ((ah+c) mod 2^k) ⊕ ⌊h/2⌋ a permutation? An affine variant of the binary reflected
Gray code, with a Lean 4 formalisation* (working draft, unrefereed).

> **Español.** Esta carpeta contiene el artículo corto en inglés (`paper/`), las pruebas en
> Lean 4 (`lean/`) y los programas que producen las tablas (`scripts/`). La familia y el
> criterio `a = 2c + 1` vienen de los Volúmenes 01 y 20 de la serie (`../vida-wave/`); aquí el
> teorema se separa del códec y se enuncia en su forma más fuerte: para `a` impar basta mirar
> un solo ancho `k`.

## The result

For natural numbers `a`, `c` and a width `k ≥ 1` let

    F(h) = ((a·h + c) mod 2^k) XOR (h >> 1),      0 ≤ h < 2^k.

With `a = 1`, `c = 0` this is the binary reflected Gray code.

- **Odd multipliers.** If `a` is odd, `F` is a bijection at the single width `k`
  **if and only if** `a ≡ 2c + 1 (mod 2^k)`.
- For arbitrary `a`: `F` is a bijection at widths `1` and `k` iff `a ≡ 2c + 1 (mod 2^k)`;
  at every width iff `a = 2c + 1`.
- If `a ≠ 2c + 1`, the first width at which it fails is `v2(a − 2c − 1) + 1`, and there every
  word collides with its complement.
- `F(2^k − 1 − h) = F(h) XOR 2^(k−1)` holds for all `h` (equivalently, for one `h`) iff
  `a ≡ 2c + 1 (mod 2^k)`; on that class there is a bit-serial inverse.
- **Even multipliers** are different: `a = 2^s`, `c = 0` gives a bijection iff `s + 1` divides
  `k` (proved in the text, not in Lean). The general even case is open.

## Contents

| Path | What it is |
|---|---|
| `paper/paper.tex`, `paper/refs.bib`, `paper/paper.pdf` | The article |
| `lean/CaracterizacionF.lean` | Byte-identical copy of `../vida-wave/lean/CaracterizacionF.lean`: reflection, sufficiency and inverse for `a = 2c + 1`, necessity for all widths |
| `lean/FiniteWidth.lean` | New: first failing width; all widths up to `k` |
| `lean/SingleWidth.lean` | New: the single-width theorem for odd multipliers; the reflection identity at one input |
| `scripts/check_small_widths.py` | Exhaustive checks at small widths and the table of counts (evidence, not proof) |
| `scripts/lean_stats.py` | Line and declaration counts quoted in the article |
| `scripts/check_listings.py` | Checks that the Lean listings printed in the article occur verbatim in `lean/` |
| `submission/` | Submission guide (in Spanish), draft inquiry to editors, draft cover letter. In the repository only; not part of the archived snapshot |
| `REFERENCES-AUDIT.md` | Which part of each reference was actually read |

SHA-256:

    8b2084e866b8f01b71d3b50821a5ad47dca2057bcb6569d66b2cba6190acb331  lean/CaracterizacionF.lean
    3df7362910d904d9deb414aefe89f3e5d82edfcab2edf09261487119c48dd0aa  lean/FiniteWidth.lean
    f7111abedd8ffb279f92a01c7badaccb7acd4af74a0795c4a984cbc735e5985c  lean/SingleWidth.lean

The first file is also archived at <https://doi.org/10.5281/zenodo.25641513>. A snapshot of
this whole folder has the reserved DOI `10.5281/zenodo.25644905`; the deposit is still a draft,
so that DOI resolves only once the author publishes it, which must happen before the article is
submitted.

## Reproducing

Lean 4.37.1 (fixed in `lean/lean-toolchain`), core library only: no Mathlib, no other
dependency.

    cd lean
    lake build                       # about three seconds
    lake env leanchecker CaracterizacionF FiniteWidth SingleWidth

To see the axioms behind a theorem, put this in a scratch file and run `lake env lean` on it:

    import SingleWidth
    open VidaWave.CaracterizacionF
    #print axioms F_bijective_iff_mod_of_odd
    -- [propext, Classical.choice, Quot.sound]

Tables (Python 3, standard library only):

    python3 scripts/check_small_widths.py 8      # about 5 s; ends with ALL CHECKS PASSED
    python3 scripts/lean_stats.py lean/*.lean
    python3 scripts/check_listings.py            # listings of the article vs. the Lean files

Article (TeX Live with `latexmk`):

    cd paper && latexmk -pdf paper.tex

## What is and is not machine-checked

Checked by Lean's kernel (main declarations):

| Statement | Declaration |
|---|---|
| Odd `a`: bijective at width `k` iff `a ≡ 2c + 1 (mod 2^k)` | `F_bijective_iff_mod_of_odd`, `F_injective_imp_mod_of_odd` |
| Bijective at widths `1` and `k` iff the congruence | `F_bijective_one_and_width_iff_mod` |
| Bijective at all widths `1..k` iff the congruence | `F_bijective_upto_iff_mod` |
| Bijective at all widths iff `a = 2c + 1` | `F_universal_bijective_iff` |
| First failing width and the collision there | `F_first_failing_width` |
| Reflection identity for all `h` iff the congruence; one `h` suffices | `F_mirror_iff_mod`, `F_mirror_at_imp_mod` |
| Bit-serial inverse, for `a = 2c + 1` | `zipperInv_right_inv`, `zipperInv_left_inv` |

**Not** formalised (proved in the text and tested at small widths by
`check_small_widths.py`, except the 2-adic remark, which is not a finite statement): the
general form of the lemma on the affine part and the complement; "at most two preimages" and
"exactly two-to-one"; the calculus of partners as stated in the text (the partner map and its
involution property, "all `e_i = 1` iff the congruence", the "if" part of the bijectivity
criterion, and the flip lemma; Lean proves the single-width theorem through a reformulation
with linked pairs); that `F` depends on `c` only modulo `2^k`; the inverse for `a ≡ 2c + 1`
with `a ≠ 2c + 1`; "odd `a` fails at every width after the first failing one" (immediate from
the single-width theorem); the proposition on `a = 2^s`; the remarks; the table of counts. The
C code of `../vida-wave/` is not verified by this development.

Tactics used are those of the core distribution (`omega`, `simp`, `decide`, and `grind` in
`SingleWidth.lean`). No `sorry`, `admit`, `axiom`, `native_decide` or `bv_decide`. Proof by
contradiction (`Classical.byContradiction`) is used in five places.

## Comments in `CaracterizacionF.lean` that say more than is proved

The file is kept byte-identical to the archived one, so its comments were not edited. Read
them with these corrections:

- Docstring of `Bijective` (lines 9–10): Lean's core library has no `Function.Bijective`; the
  file defines its own abbreviation as the conjunction of injectivity and surjectivity.
- "Constructive" (section heading at line 526, docstring at line 682): the proofs depend on
  `Classical.choice`, and line 793 uses proof by contradiction. They are explicit (a witness
  width and a colliding pair are exhibited) but not constructive in the axiomatic sense.
- "Exact C11" (line 250): `zipperInvBitVec` is written to mirror the C routine, but no
  semantics of C is modelled, so nothing is proved about the C code.
- "T-Function Locality" (section heading at line 296): what is proved is that bit `i` of
  `a·h + c` depends only on bits `0..i` of `h`. `F` itself is not a T-function for `k ≥ 2`.
- In `../vida-wave/lean/AXIOMAS_VERIFICADOS.txt`, "independent kernel check (leanchecker)":
  `leanchecker` replays the compiled declarations through Lean's kernel. It is a second pass,
  not a second, independently written kernel.

## Use of AI tools

`CaracterizacionF.lean` was written by an AI coding agent (it appears in the git history as
"Antigravity") at the author's request. `FiniteWidth.lean` and `SingleWidth.lean`, the
single-width theorem for odd multipliers with its proof, the other results that the article
lists as new, the comparison of the Lean statements with the text, the statistics, the literature search and the
first draft of the article were produced with Anthropic's Claude in sessions directed by the
author. Apart from Lean's kernel and `leanchecker`, nothing independent of that system has
audited the two new Lean files. No AI system is an author; the author is responsible for the
content. The builds and scripts described above were run in those sessions. The article
carries a fuller statement (Section 9), which also says that, at the date of the draft, the
author is still reading the proofs.

## Licence

Proposed, to be confirmed by the author before the snapshot is published: the same terms as
`../vida-wave/`, that is, code (Lean, Python) under Apache-2.0 (`LICENSE-CODE`) and text under
CC BY 4.0 (`LICENSE-DOCS`). Copies of both licence texts are in this folder so that an archive
of it is self-contained.

## Author

Miguel Elías Flores, Instituto ODM, Aguascalientes, Mexico — ORCID
[0009-0006-6405-8422](https://orcid.org/0009-0006-6405-8422)
