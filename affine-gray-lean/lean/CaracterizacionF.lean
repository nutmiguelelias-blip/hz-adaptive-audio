/-
  VIDA-Wave v1.0.0 — Formal Characterization of the 2-Adic Bijective Family F_{2c+1, c}
  Module: CaracterizacionF.lean
  Lean 4 Toolchain: leanprover/lean4:v4.37.1 (zero Mathlib, pure Lean 4 Init)
-/

namespace VidaWave.CaracterizacionF

/-- Local bijectivity predicate (Lean 4 `Init` defines `Function.Injective` and
`Function.Surjective` and unfolds `Bijective` transparently to their conjunction). -/
abbrev Bijective.{u, v} {α : Sort u} {β : Sort v} (f : α → β) : Prop :=
  Function.Injective f ∧ Function.Surjective f

/-! ## Section 1: Core Definitions (`affine`, `F`, `F_fin`, `compl`) & Mirror Symmetry -/

/-- Affine step modulo `2 ^ k`: `(a * h + c) % 2 ^ k`. -/
def affine (a c k h : Nat) : Nat :=
  (a * h + c) % 2 ^ k

private theorem affine_lt (a c k h : Nat) : affine a c k h < 2 ^ k :=
  Nat.mod_lt _ (Nat.two_pow_pos k)

/-- Post-entropy family `F_{a, c, k}(h) = ((a * h + c) mod 2^k) ^^^ (h >>> 1)`. -/
def F (a c k h : Nat) : Nat :=
  affine a c k h ^^^ (h >>> 1)

theorem F_lt (a c k h : Nat) (hh : h < 2 ^ k) : F a c k h < 2 ^ k := by
  unfold F affine
  apply Nat.xor_lt_two_pow
  · exact Nat.mod_lt _ (Nat.two_pow_pos k)
  · rw [Nat.shiftRight_eq_div_pow, Nat.pow_one]
    exact Nat.lt_of_le_of_lt (Nat.div_le_self h 2) hh

/-- Finite-domain restriction `F_fin a c k : Fin (2 ^ k) → Fin (2 ^ k)`. -/
def F_fin (a c k : Nat) (h : Fin (2 ^ k)) : Fin (2 ^ k) :=
  ⟨F a c k h.val, F_lt a c k h.val h.isLt⟩

/-- Bitwise complement on `k`-bit unsigned integers: `(2 ^ k - 1) - h`. -/
def compl (k h : Nat) : Nat :=
  (2 ^ k - 1) - h

theorem compl_lt (k h : Nat) (hh : h < 2 ^ k) : compl k h < 2 ^ k := by
  unfold compl
  have hpos : 0 < 2 ^ k := Nat.two_pow_pos k
  omega

theorem compl_involutive (k h : Nat) (hh : h < 2 ^ k) : compl k (compl k h) = h := by
  unfold compl
  omega

private theorem testBit_eq_false_of_ge {x k i : Nat} (hx : x < 2 ^ k) (hi : k ≤ i) :
    x.testBit i = false :=
  Nat.testBit_lt_two_pow (Nat.lt_of_lt_of_le hx (Nat.pow_le_pow_right (by decide) hi))

private theorem testBit_compl (k h i : Nat) (hh : h < 2 ^ k) :
    (compl k h).testBit i = (decide (i < k) && !h.testBit i) := by
  have heq : compl k h = 2 ^ k - (h + 1) := by
    unfold compl
    omega
  rw [heq, Nat.testBit_two_pow_sub_succ hh]

theorem compl_eq_xor (k h : Nat) (hh : h < 2 ^ k) :
    compl k h = h ^^^ (2 ^ k - 1) := by
  apply Nat.eq_of_testBit_eq
  intro i
  rw [testBit_compl k h i hh, Nat.testBit_xor, Nat.testBit_two_pow_sub_one]
  by_cases hi : i < k
  · simp [hi]
  · have hfalse : h.testBit i = false := testBit_eq_false_of_ge hh (by omega)
    simp [hi, hfalse]

private theorem shiftRight_one_compl (k h : Nat) (hk : k ≥ 1) (hh : h < 2 ^ k) :
    (compl k h) >>> 1 = (h >>> 1) ^^^ (2 ^ k - 1) ^^^ 2 ^ (k - 1) := by
  apply Nat.eq_of_testBit_eq
  intro i
  rw [Nat.testBit_shiftRight, testBit_compl k h (1 + i) hh,
      Nat.testBit_xor, Nat.testBit_xor, Nat.testBit_shiftRight,
      Nat.testBit_two_pow_sub_one, Nat.testBit_two_pow]
  by_cases hlt : i < k - 1
  · have h1 : 1 + i < k := by omega
    have h2 : i < k := by omega
    have h3 : k - 1 ≠ i := by omega
    simp [h1, h2, h3]
  · by_cases heq : i = k - 1
    · subst heq
      have h1 : ¬(1 + (k - 1) < k) := by omega
      have h2 : k - 1 < k := by omega
      have hfalse : h.testBit (1 + (k - 1)) = false :=
        testBit_eq_false_of_ge hh (by omega)
      simp [h1, h2, hfalse]
    · have h1 : ¬(1 + i < k) := by omega
      have h2 : ¬(i < k) := by omega
      have h3 : k - 1 ≠ i := by omega
      have hfalse : h.testBit (1 + i) = false :=
        testBit_eq_false_of_ge hh (by omega)
      simp [h1, h2, h3, hfalse]

private theorem xor_cancel_both (x y z w : Nat) :
    (x ^^^ z ^^^ w) ^^^ (y ^^^ z ^^^ w) = x ^^^ y := by
  apply Nat.eq_of_testBit_eq
  intro i
  simp only [Nat.testBit_xor]
  cases x.testBit i <;> cases y.testBit i <;> cases z.testBit i <;> cases w.testBit i <;> rfl

private theorem add_mod_eq_zero_of_lt (x y M : Nat) (hx : x < M) (hy : y < M)
    (hmod : (x + y + 1) % M = 0) : x = (M - 1) - y := by
  have hdiv : M * ((x + y + 1) / M) = x + y + 1 := by
    have h := Nat.div_add_mod (x + y + 1) M
    omega
  generalize (x + y + 1) / M = q at hdiv
  by_cases hq0 : q = 0
  · subst hq0
    simp only [Nat.mul_zero] at hdiv
    omega
  · by_cases hq1 : q = 1
    · subst hq1
      simp only [Nat.mul_one] at hdiv
      omega
    · have hge : M * 2 ≤ M * q := Nat.mul_le_mul_left M (by omega)
      rw [Nat.mul_two] at hge
      omega

private theorem mod_add_mod_add_right (u v w M : Nat) :
    (u % M + v % M + w) % M = (u + v + w) % M := by
  rw [Nat.add_mod (u % M + v % M) w M, ← Nat.add_mod u v M, ← Nat.add_mod (u + v) w M]

private theorem affine_compl_eq (c k h : Nat) (hh : h < 2 ^ k) :
    affine (2 * c + 1) c k (compl k h) = compl k (affine (2 * c + 1) c k h) := by
  have hsum : ((2 * c + 1) * compl k h + c) + ((2 * c + 1) * h + c) + 1 =
      (2 * c + 1) * 2 ^ k := by
    have hc : compl k h + h + 1 = 2 ^ k := by
      unfold compl
      omega
    have hmul : (2 * c + 1) * compl k h + (2 * c + 1) * h + (2 * c + 1) =
        (2 * c + 1) * (compl k h + h + 1) := by
      rw [Nat.mul_add, Nat.mul_add, Nat.mul_one]
    rw [hc] at hmul
    omega
  have hmod : (affine (2 * c + 1) c k (compl k h) + affine (2 * c + 1) c k h + 1) % 2 ^ k = 0 := by
    unfold affine
    rw [mod_add_mod_add_right, hsum, Nat.mul_mod_left]
  exact add_mod_eq_zero_of_lt _ _ (2 ^ k)
    (Nat.mod_lt _ (Nat.two_pow_pos k))
    (Nat.mod_lt _ (Nat.two_pow_pos k))
    hmod

/-- Mirror symmetry of the bijective family `F_{2c+1, c, k}`:
for all `k ≥ 1`, `c`, and `h < 2 ^ k`, complementing the input flips exclusively bit `k - 1`
of the output. -/
theorem F_mirror_symmetry (c k h : Nat) (hk : k ≥ 1) (hh : h < 2 ^ k) :
    F (2 * c + 1) c k (compl k h) = F (2 * c + 1) c k h ^^^ 2 ^ (k - 1) := by
  unfold F
  rw [affine_compl_eq c k h hh,
      compl_eq_xor k _ (affine_lt (2 * c + 1) c k h),
      shiftRight_one_compl k h hk hh]
  apply Nat.eq_of_testBit_eq
  intro i
  simp only [Nat.testBit_xor]
  cases (affine (2 * c + 1) c k h).testBit i <;>
    cases (h >>> 1).testBit i <;>
    cases (2 ^ k - 1).testBit i <;>
    cases (2 ^ (k - 1)).testBit i <;> rfl

/-! ## Section 2: Single-Zipper Inverse & Branchless / `BitVec` C11 Correspondence -/

/-- `j`-step single-zipper recursion anchored at `x = 0` (bit 0 fixed to `0`).
At step `j`, recovers bit `j + 1` of the preimage from bit `j` of `((2*c+1)*x + c) ^^^ y`. -/
def zipperRec (c y : Nat) : Nat → Nat
  | 0 => 0
  | j + 1 =>
    let x := zipperRec c y j
    x ||| ((((((2 * c + 1) * x + c) ^^^ y) >>> j) &&& 1) <<< (j + 1))

theorem zipperRec_lt (c y j : Nat) : zipperRec c y j < 2 ^ (j + 1) := by
  induction j with
  | zero =>
    simp [zipperRec]
  | succ j ih =>
    dsimp only [zipperRec]
    apply Nat.or_lt_two_pow
    · exact Nat.lt_of_lt_of_le ih (Nat.pow_le_pow_right (by decide) (by omega))
    · rw [Nat.shiftLeft_eq, Nat.and_one_is_mod]
      have hmod : (((((2 * c + 1) * zipperRec c y j + c) ^^^ y) >>> j) % 2) ≤ 1 := by
        have hlt := Nat.mod_lt ((((2 * c + 1) * zipperRec c y j + c) ^^^ y) >>> j) (by decide : 0 < 2)
        omega
      have hmul : (((((2 * c + 1) * zipperRec c y j + c) ^^^ y) >>> j) % 2) * 2 ^ (j + 1) ≤
          1 * 2 ^ (j + 1) := Nat.mul_le_mul_right (2 ^ (j + 1)) hmod
      have hpow : 2 ^ (j + 1 + 1) = 2 ^ (j + 1) * 2 := Nat.pow_succ 2 (j + 1)
      have hpos : 0 < 2 ^ (j + 1) := Nat.two_pow_pos (j + 1)
      omega

theorem zipperRec_bit_zero (c y j : Nat) : (zipperRec c y j).testBit 0 = false := by
  induction j with
  | zero => simp [zipperRec]
  | succ j ih =>
    dsimp only [zipperRec]
    rw [Nat.testBit_or, ih, Nat.testBit_shiftLeft]
    simp

/-- Single-zipper mirror inverse: executes `k - 1` zipper steps anchored at `x = 0`,
then complements `x` iff bit `k - 1` of `F(x) ^^^ y` is `1`. -/
def zipperInv (c k y : Nat) : Nat :=
  let x := zipperRec c y (k - 1)
  let fx := F (2 * c + 1) c k x
  if (((fx ^^^ y) >>> (k - 1)) &&& 1) == 1 then compl k x else x

theorem zipperInv_lt (c k y : Nat) (hk : k ≥ 1) : zipperInv c k y < 2 ^ k := by
  dsimp only [zipperInv]
  have hx : zipperRec c y (k - 1) < 2 ^ k := by
    have h := zipperRec_lt c y (k - 1)
    have hk' : k - 1 + 1 = k := by omega
    rwa [hk'] at h
  split
  · exact compl_lt k _ hx
  · exact hx

/-- Branchless arithmetic-mask formulation of the single-zipper mirror inverse (no `if` branch). -/
def zipperInvBranchless (c k y : Nat) : Nat :=
  let x := zipperRec c y (k - 1)
  let fx := F (2 * c + 1) c k x
  let msb := ((fx ^^^ y) >>> (k - 1)) &&& 1
  let mask := (2 ^ k - msb) % 2 ^ k
  x ^^^ mask

theorem zipperInvBranchless_eq (c k y : Nat) (hk : k ≥ 1) :
    zipperInvBranchless c k y = zipperInv c k y := by
  dsimp only [zipperInvBranchless, zipperInv]
  have hx : zipperRec c y (k - 1) < 2 ^ k := by
    have h := zipperRec_lt c y (k - 1)
    have hk' : k - 1 + 1 = k := by omega
    rwa [hk'] at h
  have hpos : 2 ≤ 2 ^ k := by
    have h : 2 ^ 1 ≤ 2 ^ k := Nat.pow_le_pow_right (by decide) hk
    simpa using h
  have hlt : (((F (2 * c + 1) c k (zipperRec c y (k - 1)) ^^^ y) >>> (k - 1)) &&& 1) < 2 := by
    rw [Nat.and_one_is_mod]
    exact Nat.mod_lt _ (by decide)
  generalize (((F (2 * c + 1) c k (zipperRec c y (k - 1)) ^^^ y) >>> (k - 1)) &&& 1) = msb at hlt ⊢
  cases msb with
  | zero =>
    simp only [Nat.sub_zero, Nat.mod_self, Nat.xor_zero]
    rfl
  | succ m =>
    have hm : m = 0 := by omega
    subst hm
    have hmod : (2 ^ k - 1) % 2 ^ k = 2 ^ k - 1 := Nat.mod_eq_of_lt (by omega)
    rw [hmod, ← compl_eq_xor k _ hx]
    rfl

/-- Exact C11 `BitVec k` branchless mirror-mask inverse matching `vida_f16_inv` (`k = 16`)
and `vida_f32_inv` (`k = 32`):
`mask = 0#k - ((fx ^^^ y) >>> (k - 1)); return x ^^^ mask`. -/
def zipperInvBitVec (c k : Nat) (y : BitVec k) : BitVec k :=
  let x := zipperRec c y.toNat (k - 1)
  let xv : BitVec k := BitVec.ofNat k x
  let fxv : BitVec k := BitVec.ofNat k (F (2 * c + 1) c k x)
  let mask : BitVec k := 0#k - ((fxv ^^^ y) >>> (k - 1))
  xv ^^^ mask

theorem zipperInvBitVec_eq (c k : Nat) (hk : k ≥ 1) (y : BitVec k) :
    zipperInvBitVec c k y = BitVec.ofNat k (zipperInv c k y.toNat) := by
  rw [← zipperInvBranchless_eq c k y.toNat hk]
  apply BitVec.eq_of_toNat_eq
  dsimp only [zipperInvBitVec, zipperInvBranchless]
  have hx : zipperRec c y.toNat (k - 1) < 2 ^ k := by
    have h := zipperRec_lt c y.toNat (k - 1)
    have hk' : k - 1 + 1 = k := by omega
    rwa [hk'] at h
  have hfx : F (2 * c + 1) c k (zipperRec c y.toNat (k - 1)) < 2 ^ k :=
    F_lt (2 * c + 1) c k _ hx
  have hxor_lt : F (2 * c + 1) c k (zipperRec c y.toNat (k - 1)) ^^^ y.toNat < 2 ^ k :=
    Nat.xor_lt_two_pow hfx y.isLt
  have hpow : 2 ^ k = 2 ^ (k - 1) * 2 := by
    have h1 : k = (k - 1) + 1 := by omega
    conv => lhs; rw [h1, Nat.pow_succ]
  have hshift_lt : ((F (2 * c + 1) c k (zipperRec c y.toNat (k - 1)) ^^^ y.toNat) >>> (k - 1)) < 2 := by
    rw [Nat.shiftRight_eq_div_pow]
    rw [hpow] at hxor_lt
    exact Nat.div_lt_of_lt_mul hxor_lt
  have hshift_eq :
      (((F (2 * c + 1) c k (zipperRec c y.toNat (k - 1)) ^^^ y.toNat) >>> (k - 1)) &&& 1) =
      ((F (2 * c + 1) c k (zipperRec c y.toNat (k - 1)) ^^^ y.toNat) >>> (k - 1)) := by
    rw [Nat.and_one_is_mod]
    exact Nat.mod_eq_of_lt hshift_lt
  have hmask_lt :
      (2 ^ k - ((F (2 * c + 1) c k (zipperRec c y.toNat (k - 1)) ^^^ y.toNat) >>> (k - 1))) % 2 ^ k < 2 ^ k :=
    Nat.mod_lt _ (Nat.two_pow_pos k)
  have hrhs_lt :
      zipperRec c y.toNat (k - 1) ^^^
        ((2 ^ k - ((F (2 * c + 1) c k (zipperRec c y.toNat (k - 1)) ^^^ y.toNat) >>> (k - 1))) % 2 ^ k) < 2 ^ k :=
    Nat.xor_lt_two_pow hx hmask_lt
  simp only [BitVec.toNat_xor, BitVec.toNat_sub, BitVec.toNat_ofNat, BitVec.toNat_ushiftRight,
    Nat.mod_eq_of_lt hx, Nat.mod_eq_of_lt hfx, hshift_eq, Nat.zero_mod, Nat.add_zero]
  rw [Nat.mod_eq_of_lt hrhs_lt]

/-! ## Section 3: T-Function Locality, Inverse Correctness & Universal Bijectivity -/

private theorem mod_eq_of_testBit_lt {x y n : Nat}
    (h : ∀ i < n, x.testBit i = y.testBit i) : x % 2 ^ n = y % 2 ^ n := by
  apply Nat.eq_of_testBit_eq
  intro i
  rw [Nat.testBit_mod_two_pow, Nat.testBit_mod_two_pow]
  by_cases hi : i < n
  · simp [hi, h i hi]
  · simp [hi]

private theorem affine_testBit_eq_of_prefix_eq (a c x₁ x₂ i : Nat)
    (hpre : ∀ m ≤ i, x₁.testBit m = x₂.testBit m) :
    (a * x₁ + c).testBit i = (a * x₂ + c).testBit i := by
  have hmod : x₁ % 2 ^ (i + 1) = x₂ % 2 ^ (i + 1) :=
    mod_eq_of_testBit_lt (fun m hm => hpre m (by omega))
  have haff : (a * x₁ + c) % 2 ^ (i + 1) = (a * x₂ + c) % 2 ^ (i + 1) := by
    rw [Nat.add_mod, Nat.mul_mod a x₁, hmod, ← Nat.mul_mod a x₂, ← Nat.add_mod]
  have htb := congrArg (fun n : Nat => n.testBit i) haff
  rw [Nat.testBit_mod_two_pow, Nat.testBit_mod_two_pow] at htb
  simpa using htb

private theorem zipperRec_step_testBit (c y j m : Nat) :
    (zipperRec c y (j + 1)).testBit m =
      if m = j + 1 then (((2 * c + 1) * zipperRec c y j + c) ^^^ y).testBit j
      else (zipperRec c y j).testBit m := by
  dsimp only [zipperRec]
  rw [Nat.testBit_or, Nat.testBit_shiftLeft]
  by_cases hm : m = j + 1
  · subst hm
    have hfalse : (zipperRec c y j).testBit (j + 1) = false :=
      testBit_eq_false_of_ge (zipperRec_lt c y j) (Nat.le_refl _)
    have hge : j + 1 ≥ j + 1 := Nat.le_refl _
    rw [hfalse]
    simp only [hge, decide_true, Nat.sub_self, Bool.true_and,
      Bool.false_or, ↓reduceIte, Nat.testBit_and, Nat.testBit_shiftRight, Nat.testBit_one_zero,
      Nat.add_zero, Bool.and_true]
  · simp only [hm, ↓reduceIte]
    by_cases hge : m ≥ j + 1
    · have hgt : 1 ≤ m - (j + 1) := by omega
      have h1false : (1 : Nat).testBit (m - (j + 1)) = false :=
        testBit_eq_false_of_ge (by decide : (1 : Nat) < 2 ^ 1) hgt
      rw [Nat.testBit_and, h1false]
      simp [hge]
    · simp [hge]

private theorem zipperRec_prefix_match (c y j : Nat) :
    ∀ i < j, (((2 * c + 1) * zipperRec c y j + c).testBit i ^^
      (zipperRec c y j).testBit (i + 1)) = y.testBit i := by
  induction j with
  | zero =>
    intro i hi
    omega
  | succ j ih =>
    intro i hi
    have hpre : ∀ m ≤ j, (zipperRec c y (j + 1)).testBit m = (zipperRec c y j).testBit m := by
      intro m hm
      rw [zipperRec_step_testBit]
      have hne : m ≠ j + 1 := by omega
      simp [hne]
    have haff : ((2 * c + 1) * zipperRec c y (j + 1) + c).testBit i =
        ((2 * c + 1) * zipperRec c y j + c).testBit i :=
      affine_testBit_eq_of_prefix_eq (2 * c + 1) c _ _ i (fun m hm => hpre m (by omega))
    rw [haff]
    by_cases hij : i < j
    · rw [hpre (i + 1) (by omega)]
      exact ih i hij
    · have heq : i = j := by omega
      subst heq
      rw [zipperRec_step_testBit]
      simp only [↓reduceIte, Nat.testBit_xor]
      cases ((2 * c + 1) * zipperRec c y i + c).testBit i <;> cases y.testBit i <;> rfl

/-- Right-inverse theorem: for all `k ≥ 1`, `c`, and `y < 2 ^ k`, applying `F_{2c+1, c, k}`
to the single-zipper mirror inverse recovers `y` exactly. -/
theorem zipperInv_right_inv (c k y : Nat) (hk : k ≥ 1) (hy : y < 2 ^ k) :
    F (2 * c + 1) c k (zipperInv c k y) = y := by
  have hx : zipperRec c y (k - 1) < 2 ^ k := by
    have h := zipperRec_lt c y (k - 1)
    have hk' : k - 1 + 1 = k := by omega
    rwa [hk'] at h
  have hfx_lt : F (2 * c + 1) c k (zipperRec c y (k - 1)) < 2 ^ k :=
    F_lt (2 * c + 1) c k _ hx
  have hprefix : ∀ i < k - 1,
      (F (2 * c + 1) c k (zipperRec c y (k - 1))).testBit i = y.testBit i := by
    intro i hi
    unfold F affine
    rw [Nat.testBit_xor, Nat.testBit_mod_two_pow, Nat.testBit_shiftRight]
    have hik : i < k := by omega
    have hadd : 1 + i = i + 1 := by omega
    rw [hadd]
    simp only [hik, decide_true, Bool.true_and]
    exact zipperRec_prefix_match c y (k - 1) i hi
  have hmod_beq : ∀ n : Nat, ((n &&& 1) == 1) = n.testBit 0 := by
    intro n
    rw [Nat.and_one_is_mod, Nat.testBit_zero]
    have hlt : n % 2 < 2 := Nat.mod_lt n (by decide)
    cases h : n % 2 with
    | zero => rfl
    | succ m =>
      have hm : m = 0 := by omega
      subst hm
      rfl
  dsimp only [zipperInv]
  split
  · rename_i hbit
    rw [hmod_beq, Nat.testBit_shiftRight, Nat.testBit_xor] at hbit
    simp only [Nat.add_zero] at hbit
    rw [F_mirror_symmetry c k _ hk hx]
    apply Nat.eq_of_testBit_eq
    intro i
    rw [Nat.testBit_xor, Nat.testBit_two_pow]
    by_cases h1 : i < k - 1
    · have hne : k - 1 ≠ i := by omega
      simp [hne, hprefix i h1]
    · by_cases h2 : i = k - 1
      · subst h2
        simp only [decide_true]
        cases hfx : (F (2 * c + 1) c k (zipperRec c y (k - 1))).testBit (k - 1) <;>
          cases hyb : y.testBit (k - 1) <;> simp_all
      · have hge : k ≤ i := by omega
        have hne : k - 1 ≠ i := by omega
        have hf1 : (F (2 * c + 1) c k (zipperRec c y (k - 1))).testBit i = false :=
          testBit_eq_false_of_ge hfx_lt hge
        have hf2 : y.testBit i = false := testBit_eq_false_of_ge hy hge
        simp [hne, hf1, hf2]
  · rename_i hbit
    rw [hmod_beq, Nat.testBit_shiftRight, Nat.testBit_xor] at hbit
    simp only [Nat.add_zero] at hbit
    apply Nat.eq_of_testBit_eq
    intro i
    by_cases h1 : i < k - 1
    · exact hprefix i h1
    · by_cases h2 : i = k - 1
      · subst h2
        cases hfx : (F (2 * c + 1) c k (zipperRec c y (k - 1))).testBit (k - 1) <;>
          cases hyb : y.testBit (k - 1) <;> simp_all
      · have hge : k ≤ i := by omega
        rw [testBit_eq_false_of_ge hfx_lt hge, testBit_eq_false_of_ge hy hge]

private theorem eq_of_F_prefix_eq_of_lsb_eq (a c k h₁ h₂ : Nat) (hk : k ≥ 1)
    (hh₁ : h₁ < 2 ^ k) (hh₂ : h₂ < 2 ^ k)
    (hlsb : h₁.testBit 0 = h₂.testBit 0)
    (hf : ∀ i < k - 1, (F a c k h₁).testBit i = (F a c k h₂).testBit i) :
    h₁ = h₂ := by
  have _ := hk
  have hbits : ∀ m, ∀ j ≤ m, j < k → h₁.testBit j = h₂.testBit j := by
    intro m
    induction m with
    | zero =>
      intro j hj _
      have hj0 : j = 0 := by omega
      subst hj0
      exact hlsb
    | succ m ih =>
      intro j hj hjk
      by_cases hle : j ≤ m
      · exact ih j hle hjk
      · have hjeq : j = m + 1 := by omega
        subst hjeq
        have hmk : m < k - 1 := by omega
        have haff : (a * h₁ + c).testBit m = (a * h₂ + c).testBit m :=
          affine_testBit_eq_of_prefix_eq a c h₁ h₂ m (fun r hr => ih r hr (by omega))
        have hfm := hf m hmk
        unfold F affine at hfm
        rw [Nat.testBit_xor, Nat.testBit_xor,
            Nat.testBit_mod_two_pow, Nat.testBit_mod_two_pow,
            Nat.testBit_shiftRight, Nat.testBit_shiftRight] at hfm
        have hm_lt_k : m < k := by omega
        have hadd : 1 + m = m + 1 := by omega
        rw [hadd] at hfm
        simp only [hm_lt_k, decide_true, Bool.true_and, haff] at hfm
        cases h1b : h₁.testBit (m + 1) <;> cases h2b : h₂.testBit (m + 1) <;>
          cases hab : (a * h₂ + c).testBit m <;> simp_all
  apply Nat.eq_of_testBit_eq
  intro i
  by_cases hi : i < k
  · exact hbits i i (Nat.le_refl _) hi
  · rw [testBit_eq_false_of_ge hh₁ (by omega), testBit_eq_false_of_ge hh₂ (by omega)]

/-- Direct injectivity of `F_{2c+1, c, k}` on `[0, 2 ^ k)` without finite pigeonhole. -/
theorem F_injective_of_eq (c k h₁ h₂ : Nat) (hk : k ≥ 1)
    (hh₁ : h₁ < 2 ^ k) (hh₂ : h₂ < 2 ^ k)
    (heq : F (2 * c + 1) c k h₁ = F (2 * c + 1) c k h₂) : h₁ = h₂ := by
  by_cases hlsb : h₁.testBit 0 = h₂.testBit 0
  · exact eq_of_F_prefix_eq_of_lsb_eq (2 * c + 1) c k h₁ h₂ hk hh₁ hh₂ hlsb
      (fun i _ => by rw [heq])
  · exfalso
    have hcomp_lt : compl k h₂ < 2 ^ k := compl_lt k h₂ hh₂
    have hlsb' : h₁.testBit 0 = (compl k h₂).testBit 0 := by
      rw [testBit_compl k h₂ 0 hh₂]
      have hk0 : 0 < k := by omega
      simp only [hk0, decide_true, Bool.true_and]
      cases hb1 : h₁.testBit 0 <;> cases hb2 : h₂.testBit 0 <;> simp_all
    have hpref : ∀ i < k - 1,
        (F (2 * c + 1) c k h₁).testBit i = (F (2 * c + 1) c k (compl k h₂)).testBit i := by
      intro i hi
      rw [F_mirror_symmetry c k h₂ hk hh₂, Nat.testBit_xor, Nat.testBit_two_pow, ← heq]
      have hne : k - 1 ≠ i := by omega
      simp [hne]
    have h1eq : h₁ = compl k h₂ :=
      eq_of_F_prefix_eq_of_lsb_eq (2 * c + 1) c k h₁ (compl k h₂) hk hh₁ hcomp_lt hlsb' hpref
    have hcontra : F (2 * c + 1) c k h₁ = F (2 * c + 1) c k h₁ ^^^ 2 ^ (k - 1) := by
      calc F (2 * c + 1) c k h₁
          = F (2 * c + 1) c k (compl k h₂) := by rw [← h1eq]
        _ = F (2 * c + 1) c k h₂ ^^^ 2 ^ (k - 1) := F_mirror_symmetry c k h₂ hk hh₂
        _ = F (2 * c + 1) c k h₁ ^^^ 2 ^ (k - 1) := by rw [heq]
    have hbit := congrArg (fun n : Nat => n.testBit (k - 1)) hcontra
    rw [Nat.testBit_xor, Nat.testBit_two_pow] at hbit
    simp only [decide_true] at hbit
    cases hb : (F (2 * c + 1) c k h₁).testBit (k - 1) <;> simp [hb] at hbit

/-- Left-inverse theorem: for all `k ≥ 1`, `c`, and `h < 2 ^ k`, applying the single-zipper
mirror inverse to `F_{2c+1, c, k}(h)` recovers `h` exactly. -/
theorem zipperInv_left_inv (c k h : Nat) (hk : k ≥ 1) (hh : h < 2 ^ k) :
    zipperInv c k (F (2 * c + 1) c k h) = h := by
  apply F_injective_of_eq c k _ h hk (zipperInv_lt c k _ hk) hh
  exact zipperInv_right_inv c k (F (2 * c + 1) c k h) hk (F_lt (2 * c + 1) c k h hh)

/-- Universal bijectivity of `F_{2c+1, c, k}` on `Fin (2 ^ k)` for all `k ≥ 1` and `c : Nat`. -/
theorem F_bijective_of_eq (c k : Nat) (hk : k ≥ 1) :
    Bijective (F_fin (2 * c + 1) c k) := by
  refine ⟨?_, ?_⟩
  · intro h₁ h₂ heq
    apply Fin.ext
    exact F_injective_of_eq c k h₁.val h₂.val hk h₁.isLt h₂.isLt (congrArg Fin.val heq)
  · intro y
    exact ⟨⟨zipperInv c k y.val, zipperInv_lt c k y.val hk⟩,
      Fin.ext (zipperInv_right_inv c k y.val hk y.isLt)⟩

/-! ## Section 4: 2-Adic Valuation `v2` & Constructive Necessity Proofs -/

/-- Exact 2-adic valuation `v2 n`: largest `e` such that `2 ^ e ∣ n` (with `v2 0 = 0`). -/
def v2 (n : Nat) : Nat :=
  if h : n = 0 then 0
  else if n % 2 = 0 then 1 + v2 (n / 2)
  else 0
termination_by n
decreasing_by exact Nat.div_lt_self (Nat.pos_of_ne_zero h) (by decide)

theorem v2_odd_factor (n : Nat) (hn : n ≠ 0) :
    ∃ q, n = 2 ^ v2 n * (2 * q + 1) := by
  by_cases heven : n % 2 = 0
  · have hv : v2 n = 1 + v2 (n / 2) := by
      conv => lhs; unfold v2
      simp only [hn, ↓reduceDIte, heven, ↓reduceIte]
    have hhalf_ne : n / 2 ≠ 0 := by omega
    rcases v2_odd_factor (n / 2) hhalf_ne with ⟨q, hq⟩
    refine ⟨q, ?_⟩
    rw [hv]
    have hpow : 2 ^ (1 + v2 (n / 2)) = 2 * 2 ^ v2 (n / 2) := by
      rw [Nat.add_comm, Nat.pow_succ, Nat.mul_comm]
    rw [hpow, Nat.mul_assoc, ← hq]
    omega
  · have hv : v2 n = 0 := by
      conv => lhs; unfold v2
      simp only [hn, ↓reduceDIte, heven, ↓reduceIte]
    refine ⟨n / 2, ?_⟩
    rw [hv, Nat.pow_zero, Nat.one_mul]
    omega
termination_by n
decreasing_by exact Nat.div_lt_self (Nat.pos_of_ne_zero hn) (by decide)

theorem v2_dvd (n : Nat) (hn : n ≠ 0) : 2 ^ v2 n ∣ n := by
  rcases v2_odd_factor n hn with ⟨q, hq⟩
  exact ⟨2 * q + 1, hq⟩

theorem v2_not_dvd_succ (n : Nat) (hn : n ≠ 0) : ¬ 2 ^ (v2 n + 1) ∣ n := by
  intro ⟨t, ht⟩
  rcases v2_odd_factor n hn with ⟨q, hq⟩
  have hcomb : 2 ^ (v2 n + 1) * t = 2 ^ v2 n * (2 * q + 1) := ht.symm.trans hq
  rw [Nat.pow_succ, Nat.mul_assoc] at hcomb
  have hcancel : 2 * t = 2 * q + 1 :=
    Nat.eq_of_mul_eq_mul_left (Nat.two_pow_pos (v2 n)) hcomb
  omega

private theorem v2_pos_of_even (n : Nat) (hn : n ≠ 0) (heven : n % 2 = 0) : 1 ≤ v2 n := by
  unfold v2
  simp only [hn, ↓reduceDIte, heven, ↓reduceIte]
  omega

/-- Even-`a` collision at `k = 1`: `F a c 1 0 = F a c 1 1`. -/
theorem F_even_collision_k1 (a c : Nat) (heven : a % 2 = 0) :
    F a c 1 0 = F a c 1 1 := by
  unfold F affine
  have h0 : (0 : Nat) >>> 1 = 0 := rfl
  have h1 : (1 : Nat) >>> 1 = 0 := rfl
  rw [h0, h1, Nat.mul_zero, Nat.zero_add, Nat.mul_one, Nat.pow_one,
      Nat.add_mod a c 2, heven, Nat.zero_add, Nat.mod_mod]

/-- Necessity for even `a`: `F_fin a c 1` is never injective. -/
theorem F_not_injective_of_even (a c : Nat) (heven : a % 2 = 0) :
    ¬ Function.Injective (F_fin a c 1) := by
  intro hinj
  have heq : F_fin a c 1 ⟨0, by decide⟩ = F_fin a c 1 ⟨1, by decide⟩ :=
    Fin.ext (F_even_collision_k1 a c heven)
  have hval : (0 : Nat) = 1 := congrArg Fin.val (hinj heq)
  omega

private theorem add_two_pow_eq_xor (z m : Nat) (hz : z < 2 ^ m) :
    z + 2 ^ m = z ^^^ 2 ^ m := by
  apply Nat.eq_of_testBit_eq
  intro i
  rw [Nat.testBit_xor, Nat.testBit_two_pow]
  by_cases hlt : i < m
  · have hne : m ≠ i := by omega
    simp only [hne, decide_false, Bool.xor_false]
    rw [Nat.testBit_eq_decide_div_mod_eq, Nat.testBit_eq_decide_div_mod_eq]
    have hdvd : 2 ^ m = 2 ^ i * (2 * 2 ^ (m - i - 1)) := by
      have hm : m = i + ((m - i - 1) + 1) := by omega
      conv => lhs; rw [hm, Nat.pow_add, Nat.pow_succ, Nat.mul_comm (2 ^ (m - i - 1)) 2]
    have hdiv : (z + 2 ^ m) / 2 ^ i = z / 2 ^ i + 2 * 2 ^ (m - i - 1) := by
      rw [hdvd, Nat.add_mul_div_left z (2 * 2 ^ (m - i - 1)) (Nat.two_pow_pos i)]
    rw [hdiv]
    have hmod : (z / 2 ^ i + 2 * 2 ^ (m - i - 1)) % 2 = (z / 2 ^ i) % 2 := by
      omega
    rw [hmod]
  · by_cases heq : i = m
    · subst heq
      have hz0 : z.testBit i = false := Nat.testBit_lt_two_pow hz
      rw [hz0]
      simp only [decide_true, Bool.false_xor]
      rw [Nat.testBit_eq_decide_div_mod_eq]
      have hdiv : (z + 2 ^ i) / 2 ^ i = 1 := by
        rw [Nat.add_div_right z (Nat.two_pow_pos i), Nat.div_eq_of_lt hz]
      rw [hdiv]
      rfl
    · have hgt : m + 1 ≤ i := by omega
      have hne : m ≠ i := by omega
      have hlt2 : z + 2 ^ m < 2 ^ (m + 1) := by
        rw [Nat.pow_succ, Nat.mul_two]
        omega
      have hf1 : (z + 2 ^ m).testBit i = false := testBit_eq_false_of_ge hlt2 hgt
      have hf2 : z.testBit i = false := testBit_eq_false_of_ge hz (by omega)
      simp [hne, hf1, hf2]

private theorem add_mod_half_eq_zero_of_lt (x y H : Nat) (hH : 0 < H)
    (hx : x < 2 * H) (hy : y < 2 * H) (hmod : (x + y + 1 + H) % (2 * H) = 0) :
    x + y + 1 = H ∨ x + y + 1 = 3 * H := by
  have _ := hH
  have hdiv : (2 * H) * ((x + y + 1 + H) / (2 * H)) = x + y + 1 + H := by
    have h := Nat.div_add_mod (x + y + 1 + H) (2 * H)
    omega
  generalize (x + y + 1 + H) / (2 * H) = q at hdiv
  by_cases hq0 : q = 0
  · subst hq0
    simp only [Nat.mul_zero] at hdiv
    omega
  · by_cases hq1 : q = 1
    · subst hq1
      simp only [Nat.mul_one] at hdiv
      exact Or.inl (by omega)
    · by_cases hq2 : q = 2
      · subst hq2
        have hmul : (2 * H) * 2 = 4 * H := by omega
        rw [hmul] at hdiv
        exact Or.inr (by omega)
      · have hge : (2 * H) * 3 ≤ (2 * H) * q := Nat.mul_le_mul_left (2 * H) (by omega)
        have hmul : (2 * H) * 3 = 6 * H := by omega
        omega

private theorem compl_xor_half (x y k : Nat) (hk : k ≥ 1)
    (hx : x < 2 ^ k) (hy : y < 2 ^ k)
    (hmod : (x + y + 1 + 2 ^ (k - 1)) % 2 ^ k = 0) :
    x = compl k y ^^^ 2 ^ (k - 1) := by
  have hpow : 2 ^ k = 2 * 2 ^ (k - 1) := by
    have h1 : k = (k - 1) + 1 := by omega
    conv => lhs; rw [h1, Nat.pow_succ, Nat.mul_comm]
  have hH : 0 < 2 ^ (k - 1) := Nat.two_pow_pos (k - 1)
  have hx' : x < 2 * 2 ^ (k - 1) := by omega
  have hy' : y < 2 * 2 ^ (k - 1) := by omega
  have hmod' : (x + y + 1 + 2 ^ (k - 1)) % (2 * 2 ^ (k - 1)) = 0 := by rwa [← hpow]
  rcases add_mod_half_eq_zero_of_lt x y (2 ^ (k - 1)) hH hx' hy' hmod' with h1 | h3
  · have hx_half : x < 2 ^ (k - 1) := by omega
    have hcy : compl k y = x + 2 ^ (k - 1) := by
      unfold compl
      omega
    rw [hcy, add_two_pow_eq_xor x (k - 1) hx_half, Nat.xor_assoc, Nat.xor_self, Nat.xor_zero]
  · have hcy_lt : compl k y < 2 ^ (k - 1) := by
      unfold compl
      omega
    have hx_eq : x = compl k y + 2 ^ (k - 1) := by
      unfold compl
      omega
    rw [hx_eq, add_two_pow_eq_xor (compl k y) (k - 1) hcy_lt]

/-- Constructive odd-`a` mirror collision theorem at the 2-adic floor
`k = v2 (Int.natAbs ((a : Int) - (2 * c + 1))) + 1 ≥ 2`.
Handles BOTH `a > 2 * c + 1` and `a < 2 * c + 1` symmetrically: EVERY mirror pair
`(h, compl k h)` collides under `F a c k`, in particular `F a c k 0 = F a c k (2^k - 1)`. -/
theorem F_odd_ne_mirror_collision (a c : Nat) (hodd : a % 2 = 1) (hne : a ≠ 2 * c + 1) :
    let d := Int.natAbs ((a : Int) - (2 * c + 1 : Nat))
    let k := v2 d + 1
    k ≥ 2 ∧
    (∀ h < 2 ^ k, F a c k (compl k h) = F a c k h) ∧
    F a c k 0 = F a c k (2 ^ k - 1) ∧
    ¬ Function.Injective (F_fin a c k) := by
  intro d k
  have hd_ne : d ≠ 0 := by
    intro h0
    have hint : (a : Int) - (2 * c + 1 : Nat) = 0 := Int.natAbs_eq_zero.mp h0
    omega
  have hd_even : d % 2 = 0 := by
    have hcase : d = a - (2 * c + 1) ∨ d = (2 * c + 1) - a := by omega
    rcases hcase with h1 | h2 <;> omega
  have hv2_ge1 : 1 ≤ v2 d := v2_pos_of_even d hd_ne hd_even
  have hk_ge2 : k ≥ 2 := by omega
  have hk_ge1 : k ≥ 1 := by omega
  have hk_sub : k - 1 = v2 d := by omega
  have hpow : 2 ^ k = 2 * 2 ^ v2 d := by
    change 2 ^ (v2 d + 1) = 2 * 2 ^ v2 d
    rw [Nat.pow_succ, Nat.mul_comm]
  rcases v2_odd_factor d hd_ne with ⟨q, hq⟩
  have hd_decomp : d = 2 ^ k * q + 2 ^ v2 d := by
    have hmul : 2 ^ v2 d * (2 * q + 1) = (2 * 2 ^ v2 d) * q + 2 ^ v2 d := by
      rw [Nat.mul_add, Nat.mul_one, ← Nat.mul_assoc, Nat.mul_comm (2 ^ v2 d) 2]
    rw [← hpow] at hmul
    omega
  have hmirror : ∀ h < 2 ^ k, F a c k (compl k h) = F a c k h := by
    intro h hh
    have hcomp_sum : compl k h + h + 1 = 2 ^ k := by
      unfold compl
      omega
    have hxy_base : (a * compl k h + c) + (a * h + c) + a + 1 = a * 2 ^ k + (2 * c + 1) := by
      have hmul : a * compl k h + a * h + a = a * (compl k h + h + 1) := by
        rw [Nat.mul_add, Nat.mul_add, Nat.mul_one]
      rw [hcomp_sum] at hmul
      omega
    have hmod_raw : ((a * compl k h + c) + (a * h + c) + 1 + 2 ^ v2 d) % 2 ^ k = 0 := by
      rcases Nat.lt_or_gt_of_ne hne with hlt | hgt
      · have hd_eq : 2 * c + 1 = a + d := by omega
        have hstep : (a * compl k h + c) + (a * h + c) + 1 + 2 ^ v2 d =
            a * 2 ^ k + (2 ^ k * q + 2 ^ v2 d) + 2 ^ v2 d := by omega
        have hmul_sum : a * 2 ^ k + (2 ^ k * q + 2 ^ v2 d) + 2 ^ v2 d =
            (a + q + 1) * 2 ^ k := by
          have h1 : (a + q + 1) * 2 ^ k = a * 2 ^ k + q * 2 ^ k + 2 ^ k := by
            rw [Nat.add_mul, Nat.add_mul, Nat.one_mul]
          have h2 : q * 2 ^ k = 2 ^ k * q := Nat.mul_comm q (2 ^ k)
          omega
        rw [hstep, hmul_sum, Nat.mul_mod_left]
      · have hd_eq : a = (2 * c + 1) + d := by omega
        have hstep : ((a * compl k h + c) + (a * h + c) + 1 + 2 ^ v2 d) + 2 ^ k * q =
            a * 2 ^ k := by omega
        have hcancel : (((a * compl k h + c) + (a * h + c) + 1 + 2 ^ v2 d) + 2 ^ k * q) % 2 ^ k =
            ((a * compl k h + c) + (a * h + c) + 1 + 2 ^ v2 d) % 2 ^ k :=
          Nat.add_mul_mod_self_left _ (2 ^ k) q
        rw [← hcancel, hstep, Nat.mul_mod_left]
    have hmod_aff :
        (affine a c k (compl k h) + affine a c k h + 1 + 2 ^ (k - 1)) % 2 ^ k = 0 := by
      unfold affine
      rw [hk_sub, Nat.add_assoc ((((a * compl k h + c) % 2 ^ k) + ((a * h + c) % 2 ^ k))),
          mod_add_mod_add_right, ← Nat.add_assoc]
      exact hmod_raw
    have haff_eq : affine a c k (compl k h) = compl k (affine a c k h) ^^^ 2 ^ (k - 1) :=
      compl_xor_half _ _ k hk_ge1
        (Nat.mod_lt _ (Nat.two_pow_pos k))
        (Nat.mod_lt _ (Nat.two_pow_pos k))
        hmod_aff
    unfold F
    rw [haff_eq, compl_eq_xor k _ (affine_lt a c k h),
        shiftRight_one_compl k h hk_ge1 hh]
    exact xor_cancel_both _ _ (2 ^ k - 1) (2 ^ (k - 1))
  have h0_lt : 0 < 2 ^ k := Nat.two_pow_pos k
  have h0_col : F a c k 0 = F a c k (2 ^ k - 1) := by
    have h0m := hmirror 0 h0_lt
    have hc0 : compl k 0 = 2 ^ k - 1 := by
      unfold compl
      omega
    rw [hc0] at h0m
    exact h0m.symm
  have hnot_inj : ¬ Function.Injective (F_fin a c k) := by
    intro hinj
    have hmax_lt : 2 ^ k - 1 < 2 ^ k := by omega
    have h2k_ge4 : 4 ≤ 2 ^ k := by
      have h : 2 ^ 2 ≤ 2 ^ k := Nat.pow_le_pow_right (by decide) hk_ge2
      simpa using h
    have heq : F_fin a c k ⟨0, h0_lt⟩ = F_fin a c k ⟨2 ^ k - 1, hmax_lt⟩ :=
      Fin.ext h0_col
    have hval : (0 : Nat) = 2 ^ k - 1 := congrArg Fin.val (hinj heq)
    omega
  exact ⟨hk_ge2, hmirror, h0_col, hnot_inj⟩

/-- Existential necessity theorem for odd `a ≠ 2 * c + 1`. -/
theorem F_not_injective_of_odd_ne (a c : Nat) (hodd : a % 2 = 1) (hne : a ≠ 2 * c + 1) :
    ∃ k ≥ 2, ¬ Function.Injective (F_fin a c k) := by
  have h := F_odd_ne_mirror_collision a c hodd hne
  exact ⟨v2 (Int.natAbs ((a : Int) - (2 * c + 1 : Nat))) + 1, h.1, h.2.2.2⟩

/-! ## Section 5: Complete Necessary & Sufficient Characterization Theorems -/

/-- Universal Bijectivity Characterization Theorem:
`F_{a, c, k}` is bijective on `Fin (2 ^ k)` for every word width `k ≥ 1`
if and only if `a = 2 * c + 1`. -/
theorem F_universal_bijective_iff (a c : Nat) :
    (∀ k ≥ 1, Bijective (F_fin a c k)) ↔ a = 2 * c + 1 := by
  constructor
  · intro hall
    apply Classical.byContradiction
    intro hne
    have hmod2 : a % 2 = 0 ∨ a % 2 = 1 := by omega
    rcases hmod2 with heven | hodd
    · exact F_not_injective_of_even a c heven (hall 1 (by decide)).1
    · rcases F_not_injective_of_odd_ne a c hodd hne with ⟨k, hk, hni⟩
      exact hni (hall k (by omega)).1
  · intro heq k hk
    subst heq
    exact F_bijective_of_eq c k hk

/-- Fixed-`k` Mirror Characterization Theorem:
for any fixed word width `k ≥ 1`, `F_{a, c, k}` satisfies the mirror invariant
`F(compl k h) = F(h) ^^^ 2^(k-1)` for all `h < 2^k` if and only if
`a ≡ 2 * c + 1 (mod 2^k)`. -/
theorem F_mirror_iff_mod (a c k : Nat) (hk : k ≥ 1) :
    (∀ h < 2 ^ k, F a c k (compl k h) = F a c k h ^^^ 2 ^ (k - 1)) ↔
      a % 2 ^ k = (2 * c + 1) % 2 ^ k := by
  constructor
  · intro hmir
    have h0 := hmir 0 (Nat.two_pow_pos k)
    have hc0 : compl k 0 = 2 ^ k - 1 := by
      unfold compl
      omega
    have hpow : 2 ^ k = 2 * 2 ^ (k - 1) := by
      have h1 : k = (k - 1) + 1 := by omega
      conv => lhs; rw [h1, Nat.pow_succ, Nat.mul_comm]
    have hH : 0 < 2 ^ (k - 1) := Nat.two_pow_pos (k - 1)
    have hshift : (2 ^ k - 1) >>> 1 = 2 ^ (k - 1) - 1 := by
      rw [Nat.shiftRight_eq_div_pow, Nat.pow_one]
      omega
    have h0F : F a c k 0 = c % 2 ^ k := by
      unfold F affine
      have hs0 : (0 : Nat) >>> 1 = 0 := rfl
      rw [hs0, Nat.mul_zero, Nat.zero_add, Nat.xor_zero]
    rw [hc0, h0F] at h0
    unfold F at h0
    rw [hshift] at h0
    have hxor_half : (2 ^ (k - 1) - 1) ^^^ 2 ^ (k - 1) = 2 ^ k - 1 := by
      have hsum : (2 ^ (k - 1) - 1) + 2 ^ (k - 1) = 2 ^ k - 1 := by omega
      rw [← hsum]
      exact (add_two_pow_eq_xor (2 ^ (k - 1) - 1) (k - 1) (by omega)).symm
    have haff : affine a c k (2 ^ k - 1) = (c % 2 ^ k) ^^^ (2 ^ k - 1) := by
      have h1 := congrArg (fun n : Nat => n ^^^ (2 ^ (k - 1) - 1)) h0
      rw [Nat.xor_assoc, Nat.xor_self, Nat.xor_zero] at h1
      rw [h1, Nat.xor_assoc, Nat.xor_comm (2 ^ (k - 1)) (2 ^ (k - 1) - 1), hxor_half]
    rw [← compl_eq_xor k (c % 2 ^ k) (Nat.mod_lt c (Nat.two_pow_pos k))] at haff
    have hsum_k : affine a c k (2 ^ k - 1) + c % 2 ^ k + 1 = 2 ^ k := by
      rw [haff]
      unfold compl
      have hlt : c % 2 ^ k < 2 ^ k := Nat.mod_lt c (Nat.two_pow_pos k)
      omega
    have hzero : (a * (2 ^ k - 1) + (2 * c + 1)) % 2 ^ k = 0 := by
      have h1 : (affine a c k (2 ^ k - 1) + c % 2 ^ k + 1) % 2 ^ k = 0 := by
        rw [hsum_k, Nat.mod_self]
      unfold affine at h1
      rw [mod_add_mod_add_right] at h1
      have heq : (a * (2 ^ k - 1) + c) + c + 1 = a * (2 ^ k - 1) + (2 * c + 1) := by omega
      rwa [heq] at h1
    have hmul_add : a * (2 ^ k - 1) + a = a * 2 ^ k := by
      have h1 : (2 ^ k - 1) + 1 = 2 ^ k := by omega
      calc a * (2 ^ k - 1) + a
          = a * (2 ^ k - 1) + a * 1 := by rw [Nat.mul_one]
        _ = a * ((2 ^ k - 1) + 1) := (Nat.mul_add a (2 ^ k - 1) 1).symm
        _ = a * 2 ^ k := by rw [h1]
    calc a % 2 ^ k
        = ((a * (2 ^ k - 1) + (2 * c + 1)) % 2 ^ k + a % 2 ^ k) % 2 ^ k := by
          rw [hzero, Nat.zero_add, Nat.mod_mod]
      _ = ((a * (2 ^ k - 1) + (2 * c + 1)) + a) % 2 ^ k := (Nat.add_mod _ _ _).symm
      _ = ((a * (2 ^ k - 1) + a) + (2 * c + 1)) % 2 ^ k := by
          congr 1; omega
      _ = (a * 2 ^ k + (2 * c + 1)) % 2 ^ k := by rw [hmul_add]
      _ = (2 * c + 1) % 2 ^ k := by
          rw [Nat.mul_comm a (2 ^ k), Nat.mul_add_mod_self_left]
  · intro hmod h hh
    have haff_eq : ∀ x : Nat, affine a c k x = affine (2 * c + 1) c k x := by
      intro x
      unfold affine
      rw [Nat.add_mod, Nat.mul_mod a x, hmod, ← Nat.mul_mod (2 * c + 1) x, ← Nat.add_mod]
    have hF_eq : ∀ x : Nat, F a c k x = F (2 * c + 1) c k x := by
      intro x
      unfold F
      rw [haff_eq x]
    rw [hF_eq (compl k h), hF_eq h]
    exact F_mirror_symmetry c k h hk hh

/-! ## Section 6: Concrete Negative Control A & Positive Instantiation Witnesses -/

theorem F_5_0_3_collision : F 5 0 3 0 = F 5 0 3 7 := rfl
theorem F_5_0_3_zero_val : F 5 0 3 0 = 0 ∧ F 5 0 3 7 = 0 := ⟨rfl, rfl⟩
theorem F_5_0_16_collision_zero : F 5 0 16 0 = F 5 0 16 29127 := rfl
theorem F_5_0_16_collision_max : F 5 0 16 36408 = F 5 0 16 65535 := rfl
theorem F_5_0_16_zero_ne_max : F 5 0 16 0 ≠ F 5 0 16 65535 := by decide
theorem F_2_0_1_collision : F 2 0 1 0 = F 2 0 1 1 := rfl
theorem F_2_0_15_collision : F 2 0 15 5461 = F 2 0 15 16384 := rfl
theorem F_4_0_16_collision : F 4 0 16 4681 = F 4 0 16 32768 := rfl
theorem F_2_0_16_mirror_fails : F 2 0 16 (compl 16 0) ≠ F 2 0 16 0 ^^^ 2 ^ 15 := by decide
theorem F_1_1_2_collision : F 1 1 2 0 = F 1 1 2 3 := rfl

theorem F_5_0_not_universal : ¬ ∀ k ≥ 1, Bijective (F_fin 5 0 k) := by
  intro hall
  have h := (F_universal_bijective_iff 5 0).mp hall
  omega

theorem F_2_0_not_universal : ¬ ∀ k ≥ 1, Bijective (F_fin 2 0 k) := by
  intro hall
  have h := (F_universal_bijective_iff 2 0).mp hall
  omega

theorem F_1_1_not_universal : ¬ ∀ k ≥ 1, Bijective (F_fin 1 1 k) := by
  intro hall
  have h := (F_universal_bijective_iff 1 1).mp hall
  omega

theorem F_3_1_16_bijective : Bijective (F_fin 3 1 16) :=
  F_bijective_of_eq 1 16 (by decide)

theorem F_3_1_16_mirror (h : Nat) (hh : h < 2 ^ 16) :
    F 3 1 16 (compl 16 h) = F 3 1 16 h ^^^ 2 ^ 15 :=
  F_mirror_symmetry 1 16 h (by decide) hh

theorem F_73_36_16_bijective : Bijective (F_fin 73 36 16) :=
  F_bijective_of_eq 36 16 (by decide)

theorem F_73_36_16_mirror (h : Nat) (hh : h < 2 ^ 16) :
    F 73 36 16 (compl 16 h) = F 73 36 16 h ^^^ 2 ^ 15 :=
  F_mirror_symmetry 36 16 h (by decide) hh

theorem F_73_36_32_bijective : Bijective (F_fin 73 36 32) :=
  F_bijective_of_eq 36 32 (by decide)

theorem F_73_36_32_mirror (h : Nat) (hh : h < 2 ^ 32) :
    F 73 36 32 (compl 32 h) = F 73 36 32 h ^^^ 2 ^ 31 :=
  F_mirror_symmetry 36 32 h (by decide) hh

theorem F_73_36_16_zipperBitVec_right (y : BitVec 16) :
    BitVec.ofNat 16 (F 73 36 16 (zipperInvBitVec 36 16 y).toNat) = y := by
  apply BitVec.eq_of_toNat_eq
  rw [zipperInvBitVec_eq 36 16 (by decide) y]
  have hlt : zipperInv 36 16 y.toNat < 2 ^ 16 := zipperInv_lt 36 16 y.toNat (by decide)
  rw [BitVec.toNat_ofNat, BitVec.toNat_ofNat, Nat.mod_eq_of_lt hlt,
      zipperInv_right_inv 36 16 y.toNat (by decide) y.isLt, Nat.mod_eq_of_lt y.isLt]

theorem F_73_36_16_zipperBitVec_left (h : BitVec 16) :
    zipperInvBitVec 36 16 (BitVec.ofNat 16 (F 73 36 16 h.toNat)) = h := by
  apply BitVec.eq_of_toNat_eq
  rw [zipperInvBitVec_eq 36 16 (by decide)]
  have hlt : F 73 36 16 h.toNat < 2 ^ 16 := F_lt 73 36 16 h.toNat h.isLt
  rw [BitVec.toNat_ofNat, BitVec.toNat_ofNat, Nat.mod_eq_of_lt hlt,
      zipperInv_left_inv 36 16 h.toNat (by decide) h.isLt, Nat.mod_eq_of_lt h.isLt]

theorem F_73_36_32_zipperBitVec_right (y : BitVec 32) :
    BitVec.ofNat 32 (F 73 36 32 (zipperInvBitVec 36 32 y).toNat) = y := by
  apply BitVec.eq_of_toNat_eq
  rw [zipperInvBitVec_eq 36 32 (by decide) y]
  have hlt : zipperInv 36 32 y.toNat < 2 ^ 32 := zipperInv_lt 36 32 y.toNat (by decide)
  rw [BitVec.toNat_ofNat, BitVec.toNat_ofNat, Nat.mod_eq_of_lt hlt,
      zipperInv_right_inv 36 32 y.toNat (by decide) y.isLt, Nat.mod_eq_of_lt y.isLt]

theorem F_73_36_32_zipperBitVec_left (h : BitVec 32) :
    zipperInvBitVec 36 32 (BitVec.ofNat 32 (F 73 36 32 h.toNat)) = h := by
  apply BitVec.eq_of_toNat_eq
  rw [zipperInvBitVec_eq 36 32 (by decide)]
  have hlt : F 73 36 32 h.toNat < 2 ^ 32 := F_lt 73 36 32 h.toNat h.isLt
  rw [BitVec.toNat_ofNat, BitVec.toNat_ofNat, Nat.mod_eq_of_lt hlt,
      zipperInv_left_inv 36 32 h.toNat (by decide) h.isLt, Nat.mod_eq_of_lt h.isLt]

end VidaWave.CaracterizacionF
