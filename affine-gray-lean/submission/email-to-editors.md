# Pre-submission inquiry (to copy into an e-mail)

**To:** the Principal Contact of the journal (the Managing Editor), whose address is on the
page <https://adam-journal.eu/index.php/ADAM/about/contact>.

**Subject:** Pre-submission inquiry: short note with declared AI assistance

Dear Editors,

I am an independent researcher (affiliation: Instituto ODM, Aguascalientes, Mexico) and I would like
to ask whether the journal would consider a short note before I submit it.

The note (12 pages) studies the map F(h) = ((ah + c) mod 2^k) XOR floor(h/2) on k-bit words,
an affine variant of the binary reflected Gray code. The main result: for odd a, F is a
permutation if and only if a ≡ 2c + 1 (mod 2^k). The note also gives the reflection property,
a bit-serial inverse, the first width at which bijectivity fails, and the case a = 2^s, c = 0
(bijective iff s + 1 divides k); the general even case is left open. The main theorems are
formalised in Lean 4 (about 1,500 lines, core library only). The note and its sources are
posted as an unrefereed preprint at https://doi.org/10.5281/zenodo.25644905.

I want to be open about how the work was produced. The research question, the family, the
criterion a = 2c + 1 and the working method (every claim is re-checked by a party that did not
produce it: black-box tests, blind and negative controls) are mine, from my earlier work, and
I directed the sessions. The proof of the single-width theorem, the Lean proof scripts and
the first draft of the text were produced by AI systems (Anthropic's Claude and a coding
agent) working under my direction. The manuscript contains a detailed statement on this, and
no AI system is listed as an author. This message was also drafted with AI assistance.

Would the journal consider such a submission? If you have a policy on AI-assisted manuscripts
that I should follow, I would be grateful for a pointer to it.

Thank you for your time.

Yours sincerely,
Miguel Elías Flores
ORCID 0009-0006-6405-8422
nut.miguelelias@gmail.com
