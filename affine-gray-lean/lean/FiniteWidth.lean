import CaracterizacionF

/-!
# Finite-width refinement of the bijectivity characterization

`CaracterizacionF` proves that `F_{a,c,k}(h) = ((a * h + c) mod 2^k) ^^^ (h >>> 1)` is a
bijection of `Fin (2 ^ k)` for *every* width `k ≥ 1` if and only if `a = 2 * c + 1`.
This file makes the statement quantitative. With `d = |a - (2 * c + 1)|` and `v2` the 2-adic
valuation:

* `F_congr_of_mod_eq`: at width `k`, only the residue of `a` modulo `2 ^ k` matters;
* `F_bijective_of_mod_eq`: `a ≡ 2 * c + 1 (mod 2 ^ k)` suffices for bijectivity at width `k`;
* `F_first_failing_width`: if `a ≠ 2 * c + 1`, the first width at which bijectivity fails is
  exactly `v2 d + 1`, and there every mirror pair `(h, compl h)` collides;
* `F_bijective_upto_iff_mod`: bijectivity at all widths `1, …, k` is equivalent to
  `a ≡ 2 * c + 1 (mod 2 ^ k)`;
* `F_universal_bijective_iff_of_finite`: the all-widths theorem, recovered as a corollary.

`F_bijective_upto_iff_mod` quantifies over all widths up to `k`. Bijectivity at the single
width `k` does not force the congruence: `F_{2,0,2}` permutes `{0, 1, 2, 3}` as `0, 2, 1, 3`
although `2 ≢ 1 (mod 4)`; its failure is already visible at width `1`.
-/

namespace VidaWave.CaracterizacionF

/-! ## Congruence modulo `2 ^ k` and the distance `|a - b|` -/

/-- Two naturals are congruent modulo `m` iff `m` divides their distance `|a - b|`. -/
private theorem mod_eq_iff_dvd_natAbs (a b m : Nat) :
    a % m = b % m ↔ m ∣ Int.natAbs ((a : Int) - (b : Nat)) := by
  rw [← Int.ofNat_dvd_left, Int.dvd_iff_emod_eq_zero, ← Int.emod_eq_emod_iff_emod_sub_eq_zero]
  omega

/-- The distance `|a - b|` of two distinct naturals is nonzero. -/
private theorem natAbs_sub_ne_zero {a b : Nat} (hne : a ≠ b) :
    Int.natAbs ((a : Int) - (b : Nat)) ≠ 0 := by
  omega

/-! ## Sufficiency at a single width -/

/-- At width `k`, `F` depends on the multiplier `a` only through `a mod 2 ^ k`. -/
theorem F_congr_of_mod_eq (a a' c k h : Nat) (hmod : a % 2 ^ k = a' % 2 ^ k) :
    F a c k h = F a' c k h := by
  have haff : (a * h + c) % 2 ^ k = (a' * h + c) % 2 ^ k := by
    rw [Nat.add_mod, Nat.mul_mod, hmod, ← Nat.mul_mod, ← Nat.add_mod]
  unfold F affine
  rw [haff]

/-- If `a ≡ 2 * c + 1 (mod 2 ^ k)`, then `F_{a,c,k}` is a bijection of `Fin (2 ^ k)`. -/
theorem F_bijective_of_mod_eq (a c k : Nat) (hk : k ≥ 1)
    (hmod : a % 2 ^ k = (2 * c + 1) % 2 ^ k) : Bijective (F_fin a c k) := by
  have hfun : F_fin a c k = F_fin (2 * c + 1) c k :=
    funext fun h => Fin.ext (F_congr_of_mod_eq a (2 * c + 1) c k h.val hmod)
  rw [hfun]
  exact F_bijective_of_eq c k hk

/-! ## The first failing width -/

/-- Exact failure width. If `a ≠ 2 * c + 1` and `d = |a - (2 * c + 1)|`, then `F_{a,c,j}` is
bijective for every `1 ≤ j ≤ v2 d`, whereas at width `v2 d + 1` every input `h` collides with
its complement, so `F` is not injective there. -/
theorem F_first_failing_width (a c : Nat) (hne : a ≠ 2 * c + 1) :
    let d := Int.natAbs ((a : Int) - (2 * c + 1 : Nat))
    (∀ j, 1 ≤ j → j ≤ v2 d → Bijective (F_fin a c j)) ∧
    (∀ h < 2 ^ (v2 d + 1), F a c (v2 d + 1) (compl (v2 d + 1) h) = F a c (v2 d + 1) h) ∧
    ¬ Function.Injective (F_fin a c (v2 d + 1)) := by
  intro d
  have hd : d ≠ 0 := natAbs_sub_ne_zero hne
  refine ⟨?_, ?_⟩
  · -- Below the threshold, `2 ^ j ∣ 2 ^ v2 d ∣ d`, i.e. `a ≡ 2 * c + 1 (mod 2 ^ j)`.
    intro j hj hjd
    have hdvd : 2 ^ j ∣ d := Nat.dvd_trans (Nat.pow_dvd_pow 2 hjd) (v2_dvd d hd)
    exact F_bijective_of_mod_eq a c j hj ((mod_eq_iff_dvd_natAbs a (2 * c + 1) (2 ^ j)).mpr hdvd)
  · rcases Nat.mod_two_eq_zero_or_one a with heven | hodd
    · -- Even `a`: `d` is odd, so the failing width is `1` and the only mirror pair is `(0, 1)`.
      have hv : v2 d = 0 := by
        have hdodd : ¬ 2 ∣ d := by omega
        apply Classical.byContradiction
        intro hpos
        have h2 : 2 ^ 1 ∣ 2 ^ v2 d := Nat.pow_dvd_pow 2 (by omega)
        exact hdodd (Nat.dvd_trans h2 (v2_dvd d hd))
      rw [hv]
      refine ⟨?_, F_not_injective_of_even a c heven⟩
      intro h hh
      have hcol : F a c 1 0 = F a c 1 1 := F_even_collision_k1 a c heven
      have h01 : h = 0 ∨ h = 1 := by omega
      rcases h01 with rfl | rfl
      · exact hcol.symm
      · exact hcol
    · -- Odd `a`: this is the mirror-collision theorem of `CaracterizacionF`.
      have hmirror := F_odd_ne_mirror_collision a c hodd hne
      exact ⟨hmirror.2.1, hmirror.2.2.2⟩

/-! ## Finite-width characterization -/

/-- `F_{a,c,j}` is bijective at every width `1 ≤ j ≤ k` iff `a ≡ 2 * c + 1 (mod 2 ^ k)`.
For `k = 0` both sides hold trivially. -/
theorem F_bijective_upto_iff_mod (a c k : Nat) :
    (∀ j, 1 ≤ j → j ≤ k → Bijective (F_fin a c j)) ↔ a % 2 ^ k = (2 * c + 1) % 2 ^ k := by
  constructor
  · intro hall
    apply Classical.byContradiction
    intro hmod
    have hne : a ≠ 2 * c + 1 := fun heq => hmod (by rw [heq])
    have hd := natAbs_sub_ne_zero hne
    have hndvd := mt (mod_eq_iff_dvd_natAbs a (2 * c + 1) (2 ^ k)).mpr hmod
    have hfail := (F_first_failing_width a c hne).2.2
    -- `2 ^ k` does not divide `d`, so the first failing width `v2 d + 1` is at most `k`.
    have hlt : v2 (Int.natAbs ((a : Int) - (2 * c + 1 : Nat))) < k := by
      apply Nat.lt_of_not_le
      intro hle
      exact hndvd (Nat.dvd_trans (Nat.pow_dvd_pow 2 hle) (v2_dvd _ hd))
    exact hfail (hall _ (Nat.succ_pos _) hlt).1
  · intro hmod j hj hjk
    -- A congruence modulo `2 ^ k` descends to every divisor `2 ^ j`.
    have hdvd := (mod_eq_iff_dvd_natAbs a (2 * c + 1) (2 ^ k)).mp hmod
    exact F_bijective_of_mod_eq a c j hj ((mod_eq_iff_dvd_natAbs a (2 * c + 1) (2 ^ j)).mpr
      (Nat.dvd_trans (Nat.pow_dvd_pow 2 hjk) hdvd))

/-- The all-widths characterization `F_universal_bijective_iff`, re-derived from the finite-width
one: at the width `k = a + (2 * c + 1)` both `a` and `2 * c + 1` are below `2 ^ k`, so their
congruence modulo `2 ^ k` is an equality. -/
theorem F_universal_bijective_iff_of_finite (a c : Nat) :
    (∀ k ≥ 1, Bijective (F_fin a c k)) ↔ a = 2 * c + 1 := by
  constructor
  · intro hall
    have hmod := (F_bijective_upto_iff_mod a c (a + (2 * c + 1))).mp fun j hj _ => hall j hj
    have hlt : a + (2 * c + 1) < 2 ^ (a + (2 * c + 1)) := Nat.lt_two_pow_self
    rwa [Nat.mod_eq_of_lt (by omega), Nat.mod_eq_of_lt (by omega)] at hmod
  · intro heq k hk
    exact F_bijective_of_mod_eq a c k hk (by rw [heq])

end VidaWave.CaracterizacionF
