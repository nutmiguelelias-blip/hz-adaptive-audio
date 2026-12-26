# What was actually read of each reference

Checked on 26 December 2026. "Read" means that the passage relevant to the sentence that
cites the work was opened and read. Works marked "bibliographic data only" are cited as
pointers to a topic or for a term, never for a specific statement.

| Key | Consulted | Where it was verified |
|---|---|---|
| `gray1953` | Read in part: scan of the patent | Google Patents record |
| `knuth2011` | Relevant exercise read in the author's posted draft (pre-fascicle 2a, 10 Dec 2004). **The printed volume was not consulted**; the exercise number may differ there | Knuth's TAOCP page |
| `klimov2002` | **Bibliographic data only.** Cited for the concept of T-function, not for any statement | Crossref record |
| `anashin2006` | Section 2 read (arXiv version): the remark that shifts towards low-order bits are not T-functions, and that the term was suggested by Klimov and Shamir in 2002 while the maps go back to the 1960s | arXiv |
| `anashin2014` | Relevant parts read (arXiv version 1111.3093v2) | Crossref record |
| `rivest2001` | Read | Journal PDF on the author's page; Crossref |
| `rivest2011` | Abstract and Theorem 1.1 read (author's preprint). The abstract says the result is not new and names an earlier proof by Thomsen, so the article says "gives a proof" | Crossref record |
| `marsaglia2003` | Sections 1–2 read | Journal page |
| `demoura2021` | Abstract and start of the introduction read | Crossref record |
| `boving2025` | **Abstract only** | Crossref record |
| `bhat2025` | **Abstract only** | OpenAlex record |
| `spitz2023` | Abstract, contents and opening theory read | AFP entry page |
| `arndt2010` | Sections 1.16 and the opening of 1.19 read, in the author's electronic edition; the printed edition was not checked | Author's site |
| `reynolds2017` | Read | The page itself |
| `savage1997` | **Bibliographic data only.** Cited as a survey of Gray codes | OpenAlex record (exact match of title, journal, year, DOI) |
| `mutze2023` | **Bibliographic data only.** Cited as a survey of Gray codes | OpenAlex record (exact match) |
| `zhou2007` | **Bibliographic data only.** Cited for the term "mixed Boolean-arithmetic" | OpenAlex record (exact match) |
| `tyapaev2017` | **Abstract only** (it announces a criterion of measure preservation for n-unit delay mappings). What the article says about its relation to `F` is attributed to the discussion in `flores2026vol20`, which was not re-examined | OpenAlex record (exact match) |
| `flores2026vol01`, `flores2026vol20` | The author's own deposits. The relevant passages of the Volume 20 manuscript (`../vida-wave/paper/`) were re-read to separate what was already there from what is new | Zenodo records |

## Where we looked for an earlier statement of the criterion

- OEIS: the permutations of the article's example at widths 3 and 4, and the first seven
  totals 2, 8, 24, 64, 144, 336, 688 of the table of counts. No match. The eighth total (1584)
  and the row for even multipliers (0, 4, 16, 48, 112, 272, 560, 1328) were **not** searched.
- OpenAlex and arXiv, by keyword (affine, Gray code, XOR, shift, bijection, T-function).
- Archive of Formal Proofs and the Mathlib documentation index.

## Where we did not look

- The printed editions of Knuth's volume 4A and of Warren's *Hacker's Delight* (chapter 13 is
  on the Gray code; only its table of contents was seen, so it is not cited).
- The full text of Klimov and Shamir's papers.
- Question-and-answer sites and patents, except in passing.
- The cellular-automata literature. The case `a = 2`, `c = 0` is one step of rule 90 with null
  boundary, whose invertibility for even sizes is presumably known; no source is cited for it.

The results are elementary and parts of them may be folklore. The article says only that we
are not aware of an earlier statement.
