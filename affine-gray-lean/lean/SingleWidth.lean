import CaracterizacionF
import FiniteWidth

/-!
# Single-width characterization for odd multipliers

`FiniteWidth` characterizes bijectivity at *all* widths `1, …, k`. Here a single width suffices:
for odd `a`, `F_{a,c,k}` is injective on `Fin (2 ^ k)` only if `a ≡ 2 * c + 1 (mod 2 ^ k)`.
Oddness is needed (`F_{2,0,2}` is a bijection) and can be replaced by bijectivity at width `1`.
Independently, the reflection identity at one single input already forces the congruence.

Proof idea. Write `A u = a * u + c`, without reduction, and index the width as `n + 1`. A pair
`(u, u')` is *linked* at level `n` if `u`, `u'` differ in bit `0` and their `F`-values agree in all
bits below `n`. Pairs range over all naturals, so no bounds need tracking. Two properties are
compared:

* `TopDiffers n`: every pair linked at level `n` has `A u`, `A u'` different in bit `n`
  (for `n + 1 = k` this is what injectivity at width `k` provides);
* `TopTracks n`: for every such pair, `A u`, `A u'` differ in bit `n` iff `u`, `u'` do.

*Extension*: a pair linked at level `n` becomes linked at level `n + 1` by adjusting bit `n + 1` of
`u'`. *Flip*: adding `2 ^ n` to both members preserves linkage, and the resulting carries change
the relation between the bits `n + 1` exactly when the pair violates `TopTracks n`. Hence
either property at level `n + 1` implies `TopTracks n` for `n ≥ 1` (descent; level `0` is direct),
and climbing back up from level `0` gives `TopDiffers n` for all `n < k`.
The mirror pair `(0, 2 ^ w - 1)` at the first failing width `w` of `F_first_failing_width` violates
`TopDiffers (w - 1)`, so `w > k`, which is the congruence.
-/

namespace VidaWave.CaracterizacionF

/-! ## Bits of `F` and of sums -/

/-- Below the top bit, bit `i` of `F` is bit `i` of `a * h + c` xor bit `i + 1` of `h`. -/
theorem F_testBit_of_lt (a c k h i : Nat) (hi : i < k) :
    (F a c k h).testBit i = ((a * h + c).testBit i ^^ h.testBit (i + 1)) := by
  unfold F affine
  rw [Nat.testBit_xor, Nat.testBit_mod_two_pow, Nat.testBit_shiftRight, Nat.add_comm 1 i]
  simp only [hi, decide_true, Bool.true_and]

/-- The top bit of `F` at width `n + 1` is bit `n` of `a * h + c`. -/
theorem F_testBit_top (a c n h : Nat) (hh : h < 2 ^ (n + 1)) :
    (F a c (n + 1) h).testBit n = (a * h + c).testBit n := by
  rw [F_testBit_of_lt a c (n + 1) h n (Nat.lt_succ_self n), Nat.testBit_lt_two_pow hh,
    Bool.xor_false]

/-- Adding a multiple of `2 ^ n` leaves the bits below `n` unchanged. -/
private theorem testBit_add_mul_below (x m n i : Nat) (hi : i < n) :
    (x + m * 2 ^ n).testBit i = x.testBit i := by
  have h := congrArg (fun y : Nat => y.testBit i) (Nat.add_mul_mod_self_right x m (2 ^ n))
  simpa only [Nat.testBit_mod_two_pow, hi, decide_true, Bool.true_and] using h

/-- Adding an odd multiple of `2 ^ n` flips bit `n`. -/
private theorem testBit_add_mul_self (x m n : Nat) (hm : m % 2 = 1) :
    (x + m * 2 ^ n).testBit n = !x.testBit n := by
  rw [Nat.testBit_eq_decide_div_mod_eq, Nat.testBit_eq_decide_div_mod_eq,
    Nat.add_mul_div_right _ _ (Nat.two_pow_pos n), ← decide_not, decide_eq_decide]
  omega

/-- Adding an odd multiple `m * 2 ^ n` changes bit `n + 1` by the carry out of bit `n`,
up to a constant depending only on `m`. -/
private theorem testBit_add_mul_succ (x m n : Nat) (hm : m % 2 = 1) :
    (x + m * 2 ^ n).testBit (n + 1) =
      (x.testBit (n + 1) ^^ x.testBit n ^^ decide (m % 4 = 3)) := by
  simp only [Nat.testBit_eq_decide_div_mod_eq, Nat.pow_succ, ← Nat.div_div_eq_div_mul]
  rw [Nat.add_mul_div_right _ _ (Nat.two_pow_pos n)]
  generalize x / 2 ^ n = y
  grind

private theorem mul_add_two_pow (a c u n : Nat) :
    a * (u + 2 ^ n) + c = (a * u + c) + a * 2 ^ n := by
  rw [Nat.mul_add]
  omega

/-! ## Linked pairs -/

/-- `u` and `u'` differ in bit `0`, and their `F`-values agree in all bits below `n`. -/
private def Linked (a c n u u' : Nat) : Prop :=
  u.testBit 0 = !u'.testBit 0 ∧ ∀ i < n,
    ((a * u + c).testBit i ^^ u.testBit (i + 1)) =
      ((a * u' + c).testBit i ^^ u'.testBit (i + 1))

/-- For every pair linked at level `n`, bit `n` of `a * u + c` and `a * u' + c` differ. -/
private def TopDiffers (a c n : Nat) : Prop :=
  ∀ u u', Linked a c n u u' → ((a * u + c).testBit n ^^ (a * u' + c).testBit n) = true

/-- For every pair linked at level `n`, bit `n` of `a * u + c` and `a * u' + c` differ iff
bit `n` of `u` and `u'` differ. -/
private def TopTracks (a c n : Nat) : Prop :=
  ∀ u u', Linked a c n u u' →
    ((a * u + c).testBit n ^^ (a * u' + c).testBit n) = (u.testBit n ^^ u'.testBit n)

/-- Flip: adding `2 ^ n` to both members of a pair preserves linkage at level `n ≥ 1`. -/
private theorem Linked.flip {a c n u u' : Nat} (hn : n ≥ 1) (h : Linked a c n u u') :
    Linked a c n (u + 2 ^ n) (u' + 2 ^ n) := by
  have low : ∀ x i, i < n → (x + 2 ^ n).testBit i = x.testBit i := fun x i hi => by
    simpa only [Nat.one_mul] using testBit_add_mul_below x 1 n i hi
  have top : ∀ x, (x + 2 ^ n).testBit n = !x.testBit n := fun x => by
    simpa only [Nat.one_mul] using testBit_add_mul_self x 1 n rfl
  refine ⟨by rw [low u 0 hn, low u' 0 hn]; exact h.1, fun i hi => ?_⟩
  have hl := h.2 i hi
  rw [mul_add_two_pow, mul_add_two_pow, testBit_add_mul_below _ _ _ _ hi,
    testBit_add_mul_below _ _ _ _ hi]
  by_cases hin : i + 1 < n
  · rw [low u _ hin, low u' _ hin]
    exact hl
  · have heq : i + 1 = n := by omega
    rw [heq] at hl ⊢
    rw [top u, top u', Bool.xor_not, Bool.xor_not, hl]

/-- Extension: adjusting bit `n + 1` of `u'` turns a pair linked at level `n` into one linked at
level `n + 1`; bit `n + 1` of `a * u' + c` changes together with bit `n + 1` of `u'`. -/
private theorem Linked.extend {a c n u u' : Nat} (hodd : a % 2 = 1) (h : Linked a c n u u') :
    ∃ v, Linked a c (n + 1) u v ∧ (a * v + c).testBit n = (a * u' + c).testBit n ∧
      ((a * v + c).testBit (n + 1) ^^ v.testBit (n + 1)) =
        ((a * u' + c).testBit (n + 1) ^^ u'.testBit (n + 1)) := by
  by_cases hc : ((a * u + c).testBit n ^^ u.testBit (n + 1)) =
      ((a * u' + c).testBit n ^^ u'.testBit (n + 1))
  · refine ⟨u', ⟨h.1, fun i hi => ?_⟩, rfl, rfl⟩
    by_cases hin : i < n
    · exact h.2 i hin
    · have heq : i = n := by omega
      rw [heq]
      exact hc
  · have low : ∀ i, i < n + 1 → (u' + 2 ^ (n + 1)).testBit i = u'.testBit i := fun i hi => by
      simpa only [Nat.one_mul] using testBit_add_mul_below u' 1 (n + 1) i hi
    have top : (u' + 2 ^ (n + 1)).testBit (n + 1) = !u'.testBit (n + 1) := by
      simpa only [Nat.one_mul] using testBit_add_mul_self u' 1 (n + 1) rfl
    have alow : ∀ i, i < n + 1 →
        (a * (u' + 2 ^ (n + 1)) + c).testBit i = (a * u' + c).testBit i := fun i hi => by
      rw [mul_add_two_pow, testBit_add_mul_below _ _ _ _ hi]
    refine ⟨u' + 2 ^ (n + 1), ⟨?_, fun i hi => ?_⟩, alow n (Nat.lt_succ_self n), ?_⟩
    · rw [low 0 (Nat.succ_pos n)]
      exact h.1
    · rw [alow i hi]
      by_cases hin : i < n
      · rw [low (i + 1) (by omega)]
        exact h.2 i hin
      · have heq : i = n := by omega
        rw [heq, top, Bool.xor_not]
        exact Bool.eq_not_of_ne hc
    · rw [mul_add_two_pow, testBit_add_mul_self _ _ _ hodd, top, Bool.not_xor_not]

/-! ## Descent and ascent -/

/-- Suppose that, for every pair linked at level `n`, the parity of the differences in bit `n + 1`
is a function `s` of the difference of `a * u + c` and `a * u' + c` in bit `n`. The flip preserves
the latter, so comparing the pair with its flip gives `TopTracks n`. -/
private theorem topTracks_of_flip {a c n : Nat} (hodd : a % 2 = 1) (hn : n ≥ 1) (s : Bool → Bool)
    (h : ∀ u u', Linked a c n u u' →
      (((a * u + c).testBit (n + 1) ^^ u.testBit (n + 1)) ^^
        ((a * u' + c).testBit (n + 1) ^^ u'.testBit (n + 1))) =
      s ((a * u + c).testBit n ^^ (a * u' + c).testBit n)) : TopTracks a c n := by
  intro u u' hl
  have h1 := h u u' hl
  have h2 := h _ _ (hl.flip hn)
  have succ : ∀ x, (x + 2 ^ n).testBit (n + 1) = (x.testBit (n + 1) ^^ x.testBit n) := fun x => by
    simpa using testBit_add_mul_succ x 1 n rfl
  simp only [mul_add_two_pow, testBit_add_mul_succ _ a n hodd, testBit_add_mul_self _ a n hodd,
    succ, Bool.not_xor_not] at h2
  rw [← h1] at h2
  revert h2
  generalize (a * u + c).testBit (n + 1) = x1
  generalize (a * u' + c).testBit (n + 1) = x2
  generalize (a * u + c).testBit n = x3
  generalize (a * u' + c).testBit n = x4
  generalize u.testBit (n + 1) = x5
  generalize u'.testBit (n + 1) = x6
  generalize u.testBit n = x7
  generalize u'.testBit n = x8
  generalize decide (a % 4 = 3) = x9
  revert x1 x2 x3 x4 x5 x6 x7 x8 x9
  decide

private theorem topTracks_zero {a c : Nat} (hodd : a % 2 = 1) : TopTracks a c 0 := by
  have key : ∀ u, (a * u + c).testBit 0 = (u.testBit 0 ^^ c.testBit 0) := fun u => by
    have hmul : (a * u) % 2 = u % 2 := by
      rw [Nat.mul_mod, hodd, Nat.one_mul, Nat.mod_mod]
    simp only [Nat.testBit_zero]
    grind
  intro u u' _
  rw [key u, key u']
  cases u.testBit 0 <;> cases u'.testBit 0 <;> cases c.testBit 0 <;> rfl

private theorem topTracks_of_topDiffers_succ {a c n : Nat} (hodd : a % 2 = 1) (hn : n ≥ 1)
    (h : TopDiffers a c (n + 1)) : TopTracks a c n := by
  refine topTracks_of_flip hodd hn (fun q => !q) fun u u' hl => ?_
  obtain ⟨v, hv, hbit, hdef⟩ := hl.extend hodd
  have h1 := h u v hv
  have h2 := hv.2 n (Nat.lt_succ_self n)
  rw [← hdef, ← hbit]
  grind

private theorem topTracks_of_topTracks_succ {a c n : Nat} (hodd : a % 2 = 1) (hn : n ≥ 1)
    (h : TopTracks a c (n + 1)) : TopTracks a c n := by
  refine topTracks_of_flip hodd hn (fun _ => false) fun u u' hl => ?_
  obtain ⟨v, hv, _, hdef⟩ := hl.extend hodd
  have h1 := h u v hv
  rw [← hdef]
  grind

/-- Descent: `TopDiffers` at level `m` gives `TopTracks` at every lower level. -/
private theorem topTracks_of_lt {a c m : Nat} (hodd : a % 2 = 1) (h : TopDiffers a c m) :
    ∀ n < m, TopTracks a c n := by
  suffices hs : ∀ t n, n + t + 1 = m → TopTracks a c n from
    fun n hn => hs (m - n - 1) n (by omega)
  intro t
  induction t with
  | zero =>
    intro n hnm
    rcases Nat.eq_zero_or_pos n with rfl | hn
    · exact topTracks_zero hodd
    · exact topTracks_of_topDiffers_succ hodd hn (by rw [← hnm] at h; exact h)
  | succ t ih =>
    intro n hnm
    rcases Nat.eq_zero_or_pos n with rfl | hn
    · exact topTracks_zero hodd
    · exact topTracks_of_topTracks_succ hodd hn (ih (n + 1) (by omega))

/-- Ascent: `TopDiffers` at level `m` gives `TopDiffers` at every lower level. -/
private theorem topDiffers_of_le {a c m : Nat} (hodd : a % 2 = 1) (h : TopDiffers a c m) :
    ∀ n ≤ m, TopDiffers a c n := by
  intro n
  induction n with
  | zero =>
    intro _ u u' hl
    rw [topTracks_zero hodd u u' hl, hl.1, Bool.not_xor_self]
  | succ n ih =>
    intro hnm u u' hl
    by_cases heq : n + 1 = m
    · rw [heq] at hl ⊢
      exact h u u' hl
    · have h1 := topTracks_of_lt hodd h (n + 1) (by omega) u u' hl
      have h2 := ih (by omega) u u' ⟨hl.1, fun i hi => hl.2 i (by omega)⟩
      have h3 := hl.2 n (Nat.lt_succ_self n)
      grind

/-- Injectivity at width `n + 1` gives `TopDiffers n`. -/
private theorem topDiffers_of_injective {a c n : Nat}
    (hinj : Function.Injective (F_fin a c (n + 1))) : TopDiffers a c n := by
  intro u u' hl
  apply Classical.byContradiction
  intro hq
  have hq' : (a * u + c).testBit n = (a * u' + c).testBit n := by grind
  have hlt : ∀ x, x % 2 ^ (n + 1) < 2 ^ (n + 1) := fun x => Nat.mod_lt _ (Nat.two_pow_pos _)
  -- Reducing the input modulo `2 ^ (n + 1)` does not change the bits of `a * x + c` up to `n`.
  have hbit : ∀ x i, i < n + 1 →
      (a * (x % 2 ^ (n + 1)) + c).testBit i = (a * x + c).testBit i := fun x i hi => by
    have hmod : (a * (x % 2 ^ (n + 1)) + c) % 2 ^ (n + 1) = (a * x + c) % 2 ^ (n + 1) := by
      rw [Nat.add_mod, Nat.mul_mod_mod, ← Nat.add_mod]
    have ht := congrArg (fun y : Nat => y.testBit i) hmod
    simpa only [Nat.testBit_mod_two_pow, hi, decide_true, Bool.true_and] using ht
  have hF : F a c (n + 1) (u % 2 ^ (n + 1)) = F a c (n + 1) (u' % 2 ^ (n + 1)) := by
    apply Nat.eq_of_testBit_eq
    intro i
    rcases Nat.lt_trichotomy i n with hi | rfl | hi
    · have hi1 : i < n + 1 := by omega
      have hi2 : i + 1 < n + 1 := by omega
      rw [F_testBit_of_lt _ _ _ _ _ hi1, F_testBit_of_lt _ _ _ _ _ hi1, hbit u i hi1,
        hbit u' i hi1]
      simp only [Nat.testBit_mod_two_pow, hi2, decide_true, Bool.true_and]
      exact hl.2 i hi
    · rw [F_testBit_top _ _ _ _ (hlt u), F_testBit_top _ _ _ _ (hlt u'),
        hbit u i (Nat.lt_succ_self i), hbit u' i (Nat.lt_succ_self i), hq']
    · have hpow : 2 ^ (n + 1) ≤ 2 ^ i := Nat.pow_le_pow_right (by decide) hi
      rw [Nat.testBit_lt_two_pow (Nat.lt_of_lt_of_le (F_lt a c _ _ (hlt u)) hpow),
        Nat.testBit_lt_two_pow (Nat.lt_of_lt_of_le (F_lt a c _ _ (hlt u')) hpow)]
  have hu : u % 2 ^ (n + 1) = u' % 2 ^ (n + 1) :=
    congrArg Fin.val (@hinj ⟨_, hlt u⟩ ⟨_, hlt u'⟩ (Fin.ext hF))
  have h0 := congrArg (fun y : Nat => y.testBit 0) hu
  simp only [Nat.testBit_mod_two_pow, Nat.succ_pos, decide_true, Bool.true_and, hl.1] at h0
  exact (Bool.not_eq_self _).mp h0

/-- A mirror collision `F 0 = F (2 ^ (n + 1) - 1)` at width `n + 1` refutes `TopDiffers n`. -/
private theorem not_topDiffers_of_collision {a c n : Nat}
    (hcol : F a c (n + 1) (compl (n + 1) 0) = F a c (n + 1) 0) : ¬ TopDiffers a c n := by
  intro hE
  have hpos : 0 < 2 ^ (n + 1) := Nat.two_pow_pos _
  have hl : Linked a c n (compl (n + 1) 0) 0 := by
    refine ⟨?_, fun i hi => ?_⟩
    · rw [compl, Nat.sub_zero, Nat.testBit_two_pow_sub_one, Nat.zero_testBit]
      simp only [Nat.succ_pos, decide_true, Bool.not_false]
    · have hi1 : i < n + 1 := by omega
      rw [← F_testBit_of_lt _ _ _ _ _ hi1, ← F_testBit_of_lt _ _ _ _ _ hi1, hcol]
  have hq := hE _ _ hl
  rw [← F_testBit_top _ _ _ _ (compl_lt _ 0 hpos), ← F_testBit_top _ _ _ _ hpos, hcol,
    Bool.xor_self] at hq
  exact Bool.false_ne_true hq

/-! ## Single-width characterization -/

private theorem mod_eq_iff_dvd_dist (a b m : Nat) :
    a % m = b % m ↔ m ∣ Int.natAbs ((a : Int) - (b : Nat)) := by
  rw [← Int.ofNat_dvd_left, Int.dvd_iff_emod_eq_zero, ← Int.emod_eq_emod_iff_emod_sub_eq_zero]
  omega

/-- Single-width characterisation for odd multipliers: injectivity at the one width `k` forces
`a ≡ 2 * c + 1 (mod 2 ^ k)`. -/
theorem F_injective_imp_mod_of_odd (a c k : Nat) (hk : k ≥ 1) (hodd : a % 2 = 1)
    (hinj : Function.Injective (F_fin a c k)) : a % 2 ^ k = (2 * c + 1) % 2 ^ k := by
  apply Classical.byContradiction
  intro hmod
  have hne : a ≠ 2 * c + 1 := fun heq => hmod (by rw [heq])
  have hcol := (F_first_failing_width a c hne).2.1 0 (Nat.two_pow_pos _)
  -- `2 ^ k` does not divide `d`, so the first failing width `v2 d + 1` is at most `k`.
  have hlt : v2 (Int.natAbs ((a : Int) - (2 * c + 1 : Nat))) < k := by
    apply Nat.lt_of_not_le
    intro hle
    exact hmod ((mod_eq_iff_dvd_dist a (2 * c + 1) (2 ^ k)).mpr
      (Nat.dvd_trans (Nat.pow_dvd_pow 2 hle) (v2_dvd _ (by omega))))
  obtain ⟨m, rfl⟩ : ∃ m, k = m + 1 := ⟨k - 1, by omega⟩
  exact not_topDiffers_of_collision hcol
    (topDiffers_of_le hodd (topDiffers_of_injective hinj) _ (by omega))

/-- For odd `a`, bijectivity at the single width `k` is equivalent to
`a ≡ 2 * c + 1 (mod 2 ^ k)`. -/
theorem F_bijective_iff_mod_of_odd (a c k : Nat) (hk : k ≥ 1) (hodd : a % 2 = 1) :
    Bijective (F_fin a c k) ↔ a % 2 ^ k = (2 * c + 1) % 2 ^ k :=
  ⟨fun h => F_injective_imp_mod_of_odd a c k hk hodd h.1, F_bijective_of_mod_eq a c k hk⟩

/-- For arbitrary `a`: bijectivity at widths `1` and `k` together is equivalent to
`a ≡ 2 * c + 1 (mod 2 ^ k)`. -/
theorem F_bijective_one_and_width_iff_mod (a c k : Nat) (hk : k ≥ 1) :
    (Bijective (F_fin a c 1) ∧ Bijective (F_fin a c k)) ↔ a % 2 ^ k = (2 * c + 1) % 2 ^ k := by
  constructor
  · intro ⟨h1, hbij⟩
    rcases Nat.mod_two_eq_zero_or_one a with heven | hodd
    · exact absurd h1.1 (F_not_injective_of_even a c heven)
    · exact F_injective_imp_mod_of_odd a c k hk hodd hbij.1
  · intro hmod
    have hall := (F_bijective_upto_iff_mod a c k).mpr hmod
    exact ⟨hall 1 (Nat.le_refl 1) hk, hall k hk (Nat.le_refl k)⟩

/-! ## The reflection identity at a single input -/

/-- The reflection identity at a single input already forces `a ≡ 2 * c + 1 (mod 2 ^ k)`. -/
theorem F_mirror_at_imp_mod (a c k h : Nat) (hk : k ≥ 1) (hh : h < 2 ^ k)
    (hm : F a c k (compl k h) = F a c k h ^^^ 2 ^ (k - 1)) :
    a % 2 ^ k = (2 * c + 1) % 2 ^ k := by
  have hlt : ∀ x, affine a c k x < 2 ^ k := fun x => Nat.mod_lt _ (Nat.two_pow_pos k)
  -- The identity forces the affine parts to be complementary.
  have hA : affine a c k (compl k h) = compl k (affine a c k h) := by
    rw [compl_eq_xor k _ (hlt h)]
    apply Nat.eq_of_testBit_eq
    intro i
    have hb := congrArg (fun y : Nat => y.testBit i) hm
    simp only [F, compl_eq_xor k h hh, Nat.testBit_xor, Nat.testBit_shiftRight,
      Nat.testBit_two_pow_sub_one, Nat.testBit_two_pow] at hb
    rw [Nat.testBit_xor, Nat.testBit_two_pow_sub_one, compl_eq_xor k h hh]
    by_cases h1 : i < k
    · by_cases h2 : k - 1 = i
      · have h3 : ¬ 1 + i < k := by omega
        simp only [h1, h2, h3, decide_true, decide_false] at hb ⊢
        grind
      · have h3 : 1 + i < k := by omega
        simp only [h1, h2, h3, decide_true, decide_false] at hb ⊢
        grind
    · have h2 : ¬ k - 1 = i := by omega
      have h3 : ¬ 1 + i < k := by omega
      simp only [h1, h2, h3, decide_false] at hb ⊢
      grind
  have hsum : affine a c k (compl k h) + affine a c k h + 1 = 2 ^ k := by
    have := hlt h
    rw [hA, compl]
    omega
  have hc : compl k h + h + 1 = 2 ^ k := by
    unfold compl
    omega
  -- Hence `2 ^ k` divides `(a * compl k h + c) + (a * h + c) + 1 = a * 2 ^ k - a + (2 * c + 1)`.
  have hdvd : (a * compl k h + c + (a * h + c) + 1) % 2 ^ k = 0 := by
    have hmod : (affine a c k (compl k h) + affine a c k h + 1) % 2 ^ k = 0 := by
      rw [hsum, Nat.mod_self]
    unfold affine at hmod
    rwa [Nat.add_mod, ← Nat.add_mod (a * compl k h + c), ← Nat.add_mod] at hmod
  have hmul : a * compl k h + a * h + a = a * 2 ^ k := by
    rw [← hc, Nat.mul_add, Nat.mul_add, Nat.mul_one]
  have htot : (a * compl k h + c + (a * h + c) + 1) + a = (2 * c + 1) + a * 2 ^ k := by omega
  have := congrArg (· % 2 ^ k) htot
  simp only [Nat.add_mul_mod_self_right] at this
  rwa [Nat.add_mod, hdvd, Nat.zero_add, Nat.mod_mod] at this

end VidaWave.CaracterizacionF
