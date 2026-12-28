# Cover letter (for the submission form)

Dear Editors,

Please consider the enclosed manuscript, "When is ((ah+c) mod 2^k) ⊕ ⌊h/2⌋ a permutation? An
affine variant of the binary reflected Gray code, with a Lean 4 formalisation", for
publication as a short note.

**Content.** The binary reflected Gray code is h ↦ h ⊕ ⌊h/2⌋. Replacing the first operand by
an affine function gives the family F(h) = ((ah + c) mod 2^k) ⊕ ⌊h/2⌋. The note proves that,
for odd a, F is a permutation of the k-bit words if and only if a ≡ 2c + 1 (mod 2^k); that
this congruence is also equivalent to the reflection property F(2^k − 1 − h) = F(h) ⊕ 2^(k−1);
that for a ≠ 2c + 1 the first width at which bijectivity fails is ν₂(a − 2c − 1) + 1; and
that F with a = 2^s, c = 0 is a permutation if and only if s + 1 divides k. The general case
of even a is stated as an open question. The proofs are elementary and self-contained.

**Formal verification.** The main theorems are formalised in Lean 4 using the core library
only. The article states exactly which statements are machine-checked and which are not. The
sources and a script that re-checks every statement exhaustively at small widths are at
https://doi.org/10.5281/zenodo.25644905.

**Prior versions.** Parts of the material (the family, sufficiency of a = 2c + 1, the
reflection property, the inverse, and necessity for all widths) appeared in two unrefereed
deposits by the author on Zenodo (DOIs 10.5281/zenodo.25606148 and 10.5281/zenodo.25641513,
the latter in Spanish). The single-width theorem, the first failing width and the results on
even multipliers are new. This manuscript itself is posted as an unrefereed preprint,
together with its sources, at https://doi.org/10.5281/zenodo.25644905. It is not under
consideration elsewhere.

**Use of AI tools.** AI systems were used extensively, as described in Section 9 of the
manuscript: they produced the Lean proof scripts, the proof of the single-width theorem and
the first draft of the text, under my direction. The research question, the family, the
criterion and the working method (black-box tests, blind and negative controls) are mine.
[Add only when it is true: "I have read and checked the proofs myself."] No AI system is an
author, and I take responsibility for the content.

**Funding and competing interests.** [This research received no specific funding.] I declare
no competing interests.

Yours sincerely,
Miguel Elías Flores
Independent researcher, Aguascalientes, Mexico
ORCID 0009-0006-6405-8422
nut.miguelelias@gmail.com
