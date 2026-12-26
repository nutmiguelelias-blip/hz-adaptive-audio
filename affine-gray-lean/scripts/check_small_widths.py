#!/usr/bin/env python3
"""Exhaustive small-width checks for the family

       F_{a,c,k}(h) = ((a*h + c) mod 2^k) XOR (h >> 1),   0 <= h < 2^k.

These checks are NOT proofs and are not part of the Lean development.  They
(1) re-test on small cases the statements proved in the article, including the
    ones that are not formalised, and
(2) produce the table of counts quoted in the article.

Standard library only.  Usage: python3 check_small_widths.py [KMAX]   (default 7;
the article uses 8, which takes a few seconds).
"""
import sys


def images(a, c, k):
    m = (1 << k) - 1
    return [((a * h + c) & m) ^ (h >> 1) for h in range(1 << k)]


def bijective(a, c, k):
    return len(set(images(a, c, k))) == 1 << k


def bit(x, i):
    return (x >> i) & 1


def v2(n):
    v = 0
    while n % 2 == 0:
        n //= 2
        v += 1
    return v


def partner(a, c, k, h):
    """The unique h* < 2^k with opposite bit 0 whose image agrees with that of h in bits 0..k-2."""
    p = (h & 1) ^ 1
    for i in range(k - 1):
        p |= (bit(a * h + c, i) ^ bit(h, i + 1) ^ bit(a * p + c, i)) << (i + 1)
    return p


def e_seq(a, c, k, h):
    """e_0..e_k for the pair (h, h*): e_i = h_i xor h*_i (i < k), e_k = top bits of the images."""
    p = partner(a, c, k, h)
    return [bit(h, i) ^ bit(p, i) for i in range(k)] + [bit(a * h + c, k - 1) ^ bit(a * p + c, k - 1)]


def main(kmax):
    ok = True

    # Table of counts over all residues, and the statements that hold at one width.
    print("k  bijective_pairs  odd_a  even_a  with_a=2c+1_mod_2^k  max_preimages")
    for k in range(1, kmax + 1):
        n = 1 << k
        odd = even = cong = worst = 0
        for a in range(n):
            for c in range(n):
                img = images(a, c, k)
                cnt = {}
                for y in img:
                    cnt[y] = cnt.get(y, 0) + 1
                worst = max(worst, max(cnt.values()))
                b = len(cnt) == n
                is_cong = (a - 2 * c - 1) % n == 0
                if a % 2:
                    odd += b
                    ok &= b == is_cong               # single-width theorem for odd a
                else:
                    even += b
                if is_cong:
                    cong += 1
                    half = n >> 1                    # reflection identity
                    ok &= all(img[n - 1 - h] == img[h] ^ half for h in range(n))
                # complement exchanges c and a-1-c
                img2 = images(a, (a - 1 - c) % n, k)
                ok &= all(img[n - 1 - h] == img2[h] ^ (n >> 1) for h in range(n))
        print(f"{k}  {odd + even:15d}  {odd:5d}  {even:6d}  {cong:19d}  {worst:13d}")
        ok &= worst <= 2                             # never more than two preimages
        ok &= odd == n

    # Finite-width statements and the first failing width, on a box of naturals.
    A, C, K = 96, 48, min(kmax, 8)
    for a in range(A):
        for c in range(C):
            d = a - (2 * c + 1)
            good = [bijective(a, c, j) for j in range(1, K + 1)]
            for k in range(1, K + 1):
                is_cong = d % (1 << k) == 0
                ok &= all(good[:k]) == is_cong                 # all widths up to k
                ok &= (good[0] and good[k - 1]) == is_cong     # widths 1 and k
            if d != 0 and v2(d) + 1 <= K:
                w = v2(d) + 1
                img = images(a, c, w)
                n = 1 << w
                ok &= all(good[: w - 1]) and not good[w - 1]
                ok &= all(img[n - 1 - h] == img[h] for h in range(n))
                ok &= len(set(img)) == n // 2                  # exactly two-to-one
                if a % 2:
                    ok &= not any(good[w - 1:])                # odd a: fails from w on

    # Pairs: the flip lemma (odd a) and the bijectivity criterion e_j = 1.
    for a in range(1, 32, 2):
        for c in range(12):
            for k in range(2, min(kmax, 7) + 1):
                es = [e_seq(a, c, k, h) for h in range(1 << k)]
                for j in range(1, k + 1):
                    ok &= bijective(a, c, j) == all(e[j] == 1 for e in es)
                for h in range(1 << k):
                    e = es[h]
                    for m in range(2, k + 1):
                        g = es[h ^ (1 << (m - 2))]
                        ok &= g[:m] == e[:m] and g[m] == e[m] ^ e[m - 1] ^ e[m - 2]

    # Statements that are not formalised in Lean, over all residues, for small widths.
    for k in range(1, min(kmax, 5) + 1):
        n = 1 << k
        m = n - 1
        half = n >> 1
        for a in range(n):
            for c in range(n):
                img = images(a, c, k)
                d = a - (2 * c + 1)
                is_cong = d % n == 0
                aff = [(a * h + c) & m for h in range(n)]
                # affine part and complement: general congruence, and part (iii)
                ok &= all((aff[m - h] - (m - aff[h]) + d) % n == 0 for h in range(n))
                ok &= any(aff[m - h] == m - aff[h] for h in range(n)) == is_cong
                # the reflection identity at one input already forces the congruence
                ok &= any(img[m - h] == img[h] ^ half for h in range(n)) == is_cong
                # forced bits: exactly one h for each bit 0 and each choice of bits 0..k-2 of the image
                ok &= len({(h & 1, img[h] & (half - 1)) for h in range(n)}) == n
                # partners: an involution without fixed points; all e_i = 1 iff the congruence holds
                ps = [partner(a, c, k, h) for h in range(n)]
                ok &= all(ps[ps[h]] == h and ps[h] != h for h in range(n))
                es = [e_seq(a, c, k, h) for h in range(n)]
                ok &= all(all(e) for e in es) == is_cong
                # bijectivity criterion e_j = 1, for arbitrary a
                for j in range(1, k + 1):
                    ok &= bijective(a, c, j) == all(e[j] == 1 for e in es)
                # truncated T-function: G is a bijection of W_{k+1} and F = floor(G/2) on W_k
                G = [h ^ ((2 * a * h + 2 * c) & (2 * n - 1)) for h in range(2 * n)]
                ok &= len(set(G)) == 2 * n and all(G[h] >> 1 == img[h] for h in range(n))
                # ... and F is bijective iff exactly one of G^-1(2y), G^-1(2y+1) lies in W_k for every y
                Ginv = {v: h for h, v in enumerate(G)}
                ok &= all((Ginv[2 * y] < n) != (Ginv[2 * y + 1] < n) for y in range(n)) == (len(set(img)) == n)
                # F depends on a and c only through their residues modulo 2^k
                ok &= img == images(a + n, c, k) == images(a, c + n, k)
                # bit-serial inverse on the whole congruence class
                if is_cong:
                    for y in range(n):
                        x = 0
                        for j in range(k - 1):
                            x += (bit(a * x + c, j) ^ bit(y, j)) << (j + 1)
                        ok &= img[x] == y or (img[x] ^ half == y and img[m - x] == y)

    # Even multipliers: a = 2^s, c = 0 is bijective exactly when (s+1) divides k.
    for s in range(0, 6):
        for k in range(1, 17):
            ok &= bijective(1 << s, 0, k) == (k % (s + 1) == 0)
    print("a=2, c=0 is bijective at widths:", [k for k in range(1, 17) if bijective(2, 0, k)])

    print("ALL CHECKS PASSED" if ok else "A CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 7))
