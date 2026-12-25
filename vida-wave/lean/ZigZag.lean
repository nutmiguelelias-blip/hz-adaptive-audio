/-
  VIDA-Wave v1.0.0 — Formal Verification of Fixed-Width UB-Free ZigZag Encoding
  Module: ZigZag.lean
  Lean 4 Toolchain: leanprover/lean4:v4.37.1 (zero Mathlib, pure Lean 4 Init)
-/

namespace VidaWave.ZigZag

/-- Local bijectivity predicate (Lean 4 `Init` defines `Function.Injective` and
`Function.Surjective` and unfolds `Bijective` transparently to their conjunction). -/
abbrev Bijective.{u, v} {α : Sort u} {β : Sort v} (f : α → β) : Prop :=
  Function.Injective f ∧ Function.Surjective f

/-- UB-free fixed-width ZigZag encoder matching C11:
`((uintW_t)e << 1) ^ (0 - ((uintW_t)e >> (w - 1)))`. -/
def zigzagEnc {w : Nat} (e : BitVec w) : BitVec w :=
  (e <<< 1) ^^^ (0#w - (e >>> (w - 1)))

/-- UB-free fixed-width ZigZag decoder matching C11:
`(u >> 1) ^ (0 - (u & 1))`. -/
def zigzagDec {w : Nat} (u : BitVec w) : BitVec w :=
  (u >>> 1) ^^^ (0#w - (u &&& 1#w))

private theorem two_pow_pred_mul_two {w : Nat} (hw : w ≥ 1) :
    2 * 2 ^ (w - 1) = 2 ^ w := by
  have h : w = (w - 1) + 1 := by omega
  conv => rhs; rw [h, Nat.pow_succ]
  omega

private theorem ushiftRight_last_eq {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    e >>> (w - 1) = if e.msb then 1#w else 0#w := by
  apply BitVec.eq_of_toNat_eq
  rw [BitVec.toNat_ushiftRight, Nat.shiftRight_eq_div_pow]
  have hlt : e.toNat < 2 ^ w := e.isLt
  have hpow : 2 * 2 ^ (w - 1) = 2 ^ w := two_pow_pred_mul_two hw
  have hpos : 0 < 2 ^ (w - 1) := Nat.two_pow_pos (w - 1)
  cases hmsb : e.msb with
  | false =>
    simp only [Bool.false_eq_true, ↓reduceIte, BitVec.toNat_zero]
    rw [BitVec.msb_eq_decide] at hmsb
    have h1 : e.toNat < 2 ^ (w - 1) := by
      simpa [decide_eq_false_iff_not, Nat.not_le] using hmsb
    exact Nat.div_eq_of_lt h1
  | true =>
    simp only [↓reduceIte, BitVec.toNat_one (by omega : 0 < w)]
    rw [BitVec.msb_eq_decide] at hmsb
    have h1 : 2 ^ (w - 1) ≤ e.toNat := by
      simpa [decide_eq_true_iff] using hmsb
    have h2 : e.toNat - 2 ^ (w - 1) < 2 ^ (w - 1) := by omega
    rw [Nat.div_eq_sub_div hpos h1, Nat.div_eq_of_lt h2]

private theorem sub_one_eq_allOnes {w : Nat} (hw : w ≥ 1) :
    0#w - 1#w = BitVec.allOnes w := by
  apply BitVec.eq_of_toNat_eq
  rw [BitVec.toNat_sub, BitVec.toNat_zero, BitVec.toNat_one (by omega : 0 < w),
      BitVec.toNat_allOnes, Nat.add_zero]
  have hpos : 0 < 2 ^ w := Nat.two_pow_pos w
  exact Nat.mod_eq_of_lt (by omega)

private theorem signMask_eq {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    0#w - (e >>> (w - 1)) = if e.msb then BitVec.allOnes w else 0#w := by
  rw [ushiftRight_last_eq hw e]
  cases e.msb with
  | false => simp
  | true => simp [sub_one_eq_allOnes hw]

private theorem lsb_and_one_eq {w : Nat} (u : BitVec w) :
    u &&& 1#w = if u.getLsbD 0 then 1#w else 0#w := by
  apply BitVec.eq_of_getLsbD_eq
  intro i hi
  rw [BitVec.getLsbD_and, BitVec.getLsbD_one]
  cases h0 : u.getLsbD 0 with
  | false =>
    simp only [Bool.false_eq_true, ↓reduceIte, BitVec.getLsbD_zero]
    by_cases hi0 : i = 0
    · subst hi0; simp [h0]
    · simp [hi0]
  | true =>
    simp only [↓reduceIte, BitVec.getLsbD_one]
    by_cases hi0 : i = 0
    · subst hi0; simp [h0]
    · simp [hi0]

private theorem lsbMask_eq {w : Nat} (hw : w ≥ 1) (u : BitVec w) :
    0#w - (u &&& 1#w) = if u.getLsbD 0 then BitVec.allOnes w else 0#w := by
  rw [lsb_and_one_eq u]
  cases u.getLsbD 0 with
  | false => simp
  | true => simp [sub_one_eq_allOnes hw]

private theorem sshiftRight_last_eq {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    e.sshiftRight (w - 1) = if e.msb then BitVec.allOnes w else 0#w := by
  apply BitVec.eq_of_getLsbD_eq
  intro i hi
  rw [BitVec.getLsbD_sshiftRight]
  have hnotle : ¬(w ≤ i) := by omega
  simp only [hnotle, decide_false, Bool.not_false, Bool.true_and]
  split
  · next hlt =>
    have hi0 : i = 0 := by omega
    subst hi0
    simp only [Nat.add_zero, ← BitVec.msb_eq_getLsbD_last]
    cases e.msb <;> simp [hi]
  · cases e.msb <;> simp [hi]

/-- Equivalence between the C11 unsigned UB-free ZigZag formula and signed arithmetic right shift. -/
theorem zigzagEnc_eq_sshiftRight {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    zigzagEnc e = (e <<< 1) ^^^ e.sshiftRight (w - 1) := by
  unfold zigzagEnc
  rw [signMask_eq hw e, sshiftRight_last_eq hw e]

/-- Bitwise characterization of `zigzagEnc` for all `i < w`. -/
theorem zigzagEnc_getLsbD {w : Nat} (hw : w ≥ 1) (e : BitVec w) (i : Nat) (hi : i < w) :
    (zigzagEnc e).getLsbD i =
      ((if i = 0 then false else e.getLsbD (i - 1)) ^^ e.msb) := by
  unfold zigzagEnc
  rw [signMask_eq hw e, BitVec.getLsbD_xor, BitVec.getLsbD_shiftLeft]
  have hmask : (if e.msb then BitVec.allOnes w else 0#w).getLsbD i = e.msb := by
    cases e.msb <;> simp [hi]
  rw [hmask]
  by_cases hi0 : i = 0
  · subst hi0; simp
  · have hnotlt : ¬(i < 1) := by omega
    simp [hi, hi0, hnotlt]

/-- Bitwise characterization of `zigzagDec` for all `i < w`. -/
theorem zigzagDec_getLsbD {w : Nat} (hw : w ≥ 1) (u : BitVec w) (i : Nat) (hi : i < w) :
    (zigzagDec u).getLsbD i = (u.getLsbD (i + 1) ^^ u.getLsbD 0) := by
  unfold zigzagDec
  rw [lsbMask_eq hw u, BitVec.getLsbD_xor, BitVec.getLsbD_ushiftRight, Nat.add_comm]
  have hmask : (if u.getLsbD 0 then BitVec.allOnes w else 0#w).getLsbD i = u.getLsbD 0 := by
    cases u.getLsbD 0 <;> simp [hi]
  rw [hmask]

/-- Left inverse: decoding after encoding recovers the exact original word for all `w ≥ 1`. -/
theorem zigzag_dec_enc {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    zigzagDec (zigzagEnc e) = e := by
  apply BitVec.eq_of_getLsbD_eq
  intro i hi
  rw [zigzagDec_getLsbD hw (zigzagEnc e) i hi]
  have hbit0 : (zigzagEnc e).getLsbD 0 = e.msb := by
    rw [zigzagEnc_getLsbD hw e 0 (by omega)]
    simp
  rw [hbit0]
  by_cases hi1 : i + 1 < w
  · rw [zigzagEnc_getLsbD hw e (i + 1) hi1]
    have hne : i + 1 ≠ 0 := by omega
    simp only [hne, ↓reduceIte, Nat.add_sub_cancel]
    cases e.getLsbD i <;> cases e.msb <;> rfl
  · have hge : w ≤ i + 1 := by omega
    have hout : (zigzagEnc e).getLsbD (i + 1) = false :=
      BitVec.getLsbD_of_ge (zigzagEnc e) (i + 1) hge
    have hi_last : i = w - 1 := by omega
    rw [hout, hi_last, ← BitVec.msb_eq_getLsbD_last]
    cases e.msb <;> rfl

/-- Right inverse: encoding after decoding recovers the exact original word for all `w ≥ 1`. -/
theorem zigzag_enc_dec {w : Nat} (hw : w ≥ 1) (u : BitVec w) :
    zigzagEnc (zigzagDec u) = u := by
  apply BitVec.eq_of_getLsbD_eq
  intro i hi
  rw [zigzagEnc_getLsbD hw (zigzagDec u) i hi]
  have hmsb : (zigzagDec u).msb = u.getLsbD 0 := by
    rw [BitVec.msb_eq_getLsbD_last, zigzagDec_getLsbD hw u (w - 1) (by omega)]
    have hge : w ≤ w - 1 + 1 := by omega
    have hout : u.getLsbD (w - 1 + 1) = false := BitVec.getLsbD_of_ge u (w - 1 + 1) hge
    rw [hout]
    cases u.getLsbD 0 <;> rfl
  rw [hmsb]
  by_cases hi0 : i = 0
  · subst hi0; simp
  · simp only [hi0, ↓reduceIte]
    rw [zigzagDec_getLsbD hw u (i - 1) (by omega)]
    have hadd : i - 1 + 1 = i := by omega
    rw [hadd]
    cases u.getLsbD i <;> cases u.getLsbD 0 <;> rfl

/-- Parametric injectivity of `zigzagEnc` for all `w ≥ 1`. -/
theorem zigzag_injective {w : Nat} (hw : w ≥ 1) :
    Function.Injective (@zigzagEnc w) := by
  intro a b h
  have h' := congrArg zigzagDec h
  rw [zigzag_dec_enc hw a, zigzag_dec_enc hw b] at h'
  exact h'

/-- Parametric surjectivity of `zigzagEnc` for all `w ≥ 1`. -/
theorem zigzag_surjective {w : Nat} (hw : w ≥ 1) :
    Function.Surjective (@zigzagEnc w) := by
  intro u
  exact ⟨zigzagDec u, zigzag_enc_dec hw u⟩

/-- Parametric bijectivity of `zigzagEnc` for all `w ≥ 1`. -/
theorem zigzag_bijective {w : Nat} (hw : w ≥ 1) :
    Bijective (@zigzagEnc w) :=
  ⟨zigzag_injective hw, zigzag_surjective hw⟩

/-- Parametric bijectivity of `zigzagDec` for all `w ≥ 1`. -/
theorem zigzagDec_bijective {w : Nat} (hw : w ≥ 1) :
    Bijective (@zigzagDec w) :=
  ⟨fun a b h => by
    have h' := congrArg zigzagEnc h
    rw [zigzag_enc_dec hw a, zigzag_enc_dec hw b] at h'
    exact h',
   fun e => ⟨zigzagEnc e, zigzag_dec_enc hw e⟩⟩

/-- Signed-magnitude mapping theorem: non-negative values map to even naturals `2 * |e|`,
and negative values map to odd naturals `2 * |e| - 1`, for all `w ≥ 1`. -/
theorem zigzag_toNat_eq {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    (zigzagEnc e).toNat =
      if e.toInt ≥ 0 then 2 * e.toInt.natAbs else 2 * e.toInt.natAbs - 1 := by
  unfold zigzagEnc
  rw [signMask_eq hw e]
  have hlt : e.toNat < 2 ^ w := e.isLt
  have hpow : 2 * 2 ^ (w - 1) = 2 ^ w := two_pow_pred_mul_two hw
  cases hmsb : e.msb with
  | false =>
    simp only [Bool.false_eq_true, ↓reduceIte, BitVec.xor_zero]
    rw [BitVec.toInt_eq_msb_cond, hmsb]
    simp only [Bool.false_eq_true, ↓reduceIte]
    have hge : (e.toNat : Int) ≥ 0 := Int.natCast_nonneg e.toNat
    simp only [hge, ↓reduceIte, Int.natAbs_natCast]
    rw [BitVec.msb_eq_decide] at hmsb
    have hhalf : e.toNat < 2 ^ (w - 1) := by
      simpa [decide_eq_false_iff_not, Nat.not_le] using hmsb
    rw [BitVec.toNat_shiftLeft, Nat.shiftLeft_eq]
    have hmul : e.toNat * 2 ^ 1 < 2 ^ w := by omega
    rw [Nat.mod_eq_of_lt hmul]
    omega
  | true =>
    simp only [↓reduceIte, BitVec.xor_allOnes]
    rw [BitVec.toInt_eq_msb_cond, hmsb]
    simp only [↓reduceIte]
    have hneg : ¬((e.toNat : Int) - (2 ^ w : Nat) ≥ 0) := by omega
    simp only [hneg, ↓reduceIte]
    have hnatAbs : ((e.toNat : Int) - (2 ^ w : Nat)).natAbs = 2 ^ w - e.toNat := by omega
    rw [hnatAbs]
    rw [BitVec.msb_eq_decide] at hmsb
    have hhalf : 2 ^ (w - 1) ≤ e.toNat := by
      simpa [decide_eq_true_iff] using hmsb
    rw [BitVec.toNat_not, BitVec.toNat_shiftLeft, Nat.shiftLeft_eq]
    have hmod : (e.toNat * 2 ^ 1) % 2 ^ w = 2 * e.toNat - 2 ^ w := by
      have h1 : 2 ^ w ≤ e.toNat * 2 ^ 1 := by omega
      have h2 : e.toNat * 2 ^ 1 - 2 ^ w < 2 ^ w := by omega
      rw [Nat.mod_eq_sub_mod h1, Nat.mod_eq_of_lt h2]
      omega
    rw [hmod]
    omega

/-- Monotonicity by signed magnitude: strictly smaller `|e|` yields strictly smaller `zigzagEnc e`. -/
theorem zigzag_lt_of_natAbs_lt {w : Nat} (hw : w ≥ 1) {e₁ e₂ : BitVec w}
    (h : e₁.toInt.natAbs < e₂.toInt.natAbs) :
    (zigzagEnc e₁).toNat < (zigzagEnc e₂).toNat := by
  rw [zigzag_toNat_eq hw e₁, zigzag_toNat_eq hw e₂]
  split <;> split <;> omega

/-- Upper bound: `(zigzagEnc e).toNat ≤ 2 * |e|` for all `w ≥ 1`. -/
theorem zigzag_toNat_le_two_mul_natAbs {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    (zigzagEnc e).toNat ≤ 2 * e.toInt.natAbs := by
  rw [zigzag_toNat_eq hw e]
  split <;> omega

/-- Sign parity: `(zigzagEnc e).toNat` is even iff `e.toInt ≥ 0`. -/
theorem zigzag_toNat_mod_two {w : Nat} (hw : w ≥ 1) (e : BitVec w) :
    (zigzagEnc e).toNat % 2 = if e.toInt ≥ 0 then 0 else 1 := by
  rw [zigzag_toNat_eq hw e]
  split
  · omega
  · next hneg =>
    have hpos : e.toInt.natAbs ≥ 1 := by omega
    omega

/-! ### Explicit `w = 32` Instantiations (C11 `vida_zigzag32_enc` / `vida_zigzag32_dec`) -/

theorem zigzag32_eq_sshiftRight (e : BitVec 32) :
    zigzagEnc e = (e <<< 1) ^^^ e.sshiftRight 31 :=
  zigzagEnc_eq_sshiftRight (by decide) e

theorem zigzag32_dec_enc (e : BitVec 32) : zigzagDec (zigzagEnc e) = e :=
  zigzag_dec_enc (by decide) e

theorem zigzag32_enc_dec (u : BitVec 32) : zigzagEnc (zigzagDec u) = u :=
  zigzag_enc_dec (by decide) u

theorem zigzag32_bijective : Bijective (@zigzagEnc 32) :=
  zigzag_bijective (by decide)

theorem zigzag32_zero_enc : zigzagEnc (0#32) = 0#32 := rfl
theorem zigzag32_negOne_enc : zigzagEnc (-1#32) = 1#32 := rfl
theorem zigzag32_one_enc : zigzagEnc (1#32) = 2#32 := rfl
theorem zigzag32_intMax_enc : zigzagEnc (BitVec.intMax 32) = 0xFFFFFFFE#32 := rfl
theorem zigzag32_intMin_enc : zigzagEnc (BitVec.intMin 32) = 0xFFFFFFFF#32 := rfl
theorem zigzag32_intMin_roundtrip :
    zigzagDec (zigzagEnc (BitVec.intMin 32)) = BitVec.intMin 32 := rfl

/-! ### Explicit `w = 64` Instantiations (C11 `vida_zigzag64_enc` / `vida_zigzag64_dec`) -/

theorem zigzag64_eq_sshiftRight (e : BitVec 64) :
    zigzagEnc e = (e <<< 1) ^^^ e.sshiftRight 63 :=
  zigzagEnc_eq_sshiftRight (by decide) e

theorem zigzag64_dec_enc (e : BitVec 64) : zigzagDec (zigzagEnc e) = e :=
  zigzag_dec_enc (by decide) e

theorem zigzag64_enc_dec (u : BitVec 64) : zigzagEnc (zigzagDec u) = u :=
  zigzag_enc_dec (by decide) u

theorem zigzag64_bijective : Bijective (@zigzagEnc 64) :=
  zigzag_bijective (by decide)

theorem zigzag64_zero_enc : zigzagEnc (0#64) = 0#64 := rfl
theorem zigzag64_negOne_enc : zigzagEnc (-1#64) = 1#64 := rfl
theorem zigzag64_one_enc : zigzagEnc (1#64) = 2#64 := rfl
theorem zigzag64_intMax_enc : zigzagEnc (BitVec.intMax 64) = 0xFFFFFFFFFFFFFFFE#64 := rfl
theorem zigzag64_intMin_enc : zigzagEnc (BitVec.intMin 64) = 0xFFFFFFFFFFFFFFFF#64 := rfl
theorem zigzag64_intMin_roundtrip :
    zigzagDec (zigzagEnc (BitVec.intMin 64)) = BitVec.intMin 64 := rfl

end VidaWave.ZigZag
