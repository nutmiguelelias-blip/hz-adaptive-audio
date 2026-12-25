/-
  VIDA-Wave v1.0.0 — Exact Integer Lifting, Q15 LPC Reconstruction & Zero-Input Lyapunov Convergence
  Module: LiftingExacto.lean
  Lean 4 Toolchain: leanprover/lean4:v4.37.1 (zero Mathlib, pure Lean 4 Init)
-/

namespace VidaWave.Lifting

/-- Local bijectivity predicate (Lean 4 `Init` defines `Function.Injective` and
`Function.Surjective` and unfolds `Bijective` transparently to their conjunction). -/
abbrev Bijective.{u, v} {α : Sort u} {β : Sort v} (f : α → β) : Prop :=
  Function.Injective f ∧ Function.Surjective f

/-! ## Section 1: Exact Lean 4 `Int` Division Semantics vs C11 Two's-Complement Arithmetic -/

/-- For any strictly positive divisor `d > 0`, Lean's Euclidean division `/` (`Int.ediv`)
agrees identically with floor division `Int.fdiv`. -/
theorem ediv_eq_fdiv_of_pos (a d : Int) (hd : 0 < d) :
    a / d = Int.fdiv a d :=
  (Int.fdiv_eq_ediv_of_nonneg a (Int.le_of_lt hd)).symm

/-- Specialization to divisor `2`: matches C11 two's-complement arithmetic right shift `s >> 1`. -/
theorem div_two_eq_fdiv (s : Int) : s / 2 = Int.fdiv s 2 :=
  ediv_eq_fdiv_of_pos s 2 (by decide)

/-- Concrete witnesses matching C11 `_Static_assert((-1 >> 1) == -1 && (-3 >> 1) == -2)`. -/
theorem c11_asr_witnesses :
    ((-1 : Int) / 2 = -1 ∧ Int.fdiv (-1) 2 = -1) ∧
    ((-3 : Int) / 2 = -2 ∧ Int.fdiv (-3) 2 = -2) ∧
    ((1 : Int) / 2 = 0 ∧ (3 : Int) / 2 = 1 ∧ (-2 : Int) / 2 = -1 ∧ (-4 : Int) / 2 = -2) := by
  decide

/-- Negative witness: `Int.tdiv` truncates toward zero and does NOT match C11 `side >> 1`. -/
theorem tdiv_ne_asr_witnesses :
    (Int.tdiv (-1) 2 = 0 ∧ Int.tdiv (-1) 2 ≠ (-1 : Int) / 2) ∧
    (Int.tdiv (-3) 2 = -1 ∧ Int.tdiv (-3) 2 ≠ (-3 : Int) / 2) := by
  decide

/-- C11 branchless Q15 magnitude truncation:
`vida_q15_trunc_zero(acc) = (acc + ((acc >> 63) & 32767LL)) >> 15`. -/
def q15TruncZeroC11 (acc : Int) : Int :=
  (acc + if acc < 0 then 32767 else 0) / 32768

/-- Equivalent C11 expression written explicitly with floor division `Int.fdiv`. -/
def q15TruncZeroC11Fdiv (acc : Int) : Int :=
  Int.fdiv (acc + if acc < 0 then 32767 else 0) 32768

theorem q15TruncZeroC11_eq_fdiv (acc : Int) :
    q15TruncZeroC11 acc = q15TruncZeroC11Fdiv acc :=
  ediv_eq_fdiv_of_pos _ 32768 (by decide)

/-- General floor-bias-to-truncation-toward-zero bridge for any positive divisor `d > 0`. -/
theorem floor_bias_eq_tdiv (acc d : Int) (hd : 0 < d) :
    (acc + if acc < 0 then d - 1 else 0) / d = Int.tdiv acc d := by
  rw [Int.tdiv_eq_ediv]
  have hsign : d.sign = 1 := Int.sign_eq_one_of_pos hd
  have hdne : d ≠ 0 := by omega
  rw [hsign]
  split
  · rename_i hneg
    split
    · rename_i hor
      rcases hor with hge | hdvd
      · omega
      · rw [Int.dvd_iff_emod_eq_zero] at hdvd
        have hq : d * (acc / d) = acc := by
          have := Int.mul_ediv_add_emod acc d
          omega
        have hrem0 : (d - 1) / d = 0 := Int.ediv_eq_zero_of_lt (by omega) (by omega)
        calc (acc + (d - 1)) / d
            = (d * (acc / d) + (d - 1)) / d := by rw [hq]
          _ = acc / d + (d - 1) / d := Int.mul_add_ediv_left (acc / d) (d - 1) hdne
          _ = acc / d + 0 := by rw [hrem0]
    · rename_i hnot
      have hmod_ne : acc % d ≠ 0 := fun h => hnot (Or.inr (Int.dvd_iff_emod_eq_zero.mpr h))
      have hmod_nonneg : 0 ≤ acc % d := Int.emod_nonneg acc hdne
      have hmod_lt : acc % d < d := Int.emod_lt_of_pos acc hd
      have hq : d * (acc / d) + acc % d = acc := Int.mul_ediv_add_emod acc d
      have h1 : acc + (d - 1) = d * (acc / d + 1) + (acc % d - 1) := by
        rw [Int.mul_add, Int.mul_one]
        omega
      have hrem0 : (acc % d - 1) / d = 0 := Int.ediv_eq_zero_of_lt (by omega) (by omega)
      calc (acc + (d - 1)) / d
          = (d * (acc / d + 1) + (acc % d - 1)) / d := by rw [h1]
        _ = (acc / d + 1) + (acc % d - 1) / d := Int.mul_add_ediv_left (acc / d + 1) (acc % d - 1) hdne
        _ = (acc / d + 1) + 0 := by rw [hrem0]
        _ = acc / d + 1 := by omega
  · rename_i hnonneg
    split
    · simp
    · rename_i hnot
      exfalso
      exact hnot (Or.inl (by omega))

/-- Exact C11-to-Lean bridge for `vida_q15_trunc_zero`: for all `acc : Int`,
`(acc + (if acc < 0 then 32767 else 0)) / 32768 = Int.tdiv acc 32768`. -/
theorem q15TruncZeroC11_eq_tdiv (acc : Int) :
    q15TruncZeroC11 acc = Int.tdiv acc 32768 := by
  unfold q15TruncZeroC11
  rw [Int.tdiv_eq_ediv]
  simp only [Int.dvd_iff_emod_eq_zero]
  have hsign : (32768 : Int).sign = 1 := rfl
  rw [hsign]
  split <;> split <;> omega

theorem q15TruncZeroC11Fdiv_eq_tdiv (acc : Int) :
    q15TruncZeroC11Fdiv acc = Int.tdiv acc 32768 := by
  rw [← q15TruncZeroC11_eq_fdiv, q15TruncZeroC11_eq_tdiv]

theorem q15TruncZeroC11_boundary_witnesses :
    q15TruncZeroC11 0 = 0 ∧
    q15TruncZeroC11 32767 = 0 ∧
    q15TruncZeroC11 32768 = 1 ∧
    q15TruncZeroC11 (-1) = 0 ∧
    q15TruncZeroC11 (-32767) = 0 ∧
    q15TruncZeroC11 (-32768) = -1 ∧
    q15TruncZeroC11 (-32769) = -1 := by
  decide

/-! ## Section 2: Pairwise Reversible Lifting (`liftFwd`, `liftInv`, `lift_bounds`) -/

/-- Forward pairwise reversible lifting: `side = c0 - c1`, `mid = c1 + (side >> 1)`. -/
def liftFwd (c0 c1 : Int) : Int × Int :=
  (c1 + (c0 - c1) / 2, c0 - c1)

/-- Explicit `Int.fdiv` formulation of `liftFwd`. -/
def liftFwdFdiv (c0 c1 : Int) : Int × Int :=
  (c1 + Int.fdiv (c0 - c1) 2, c0 - c1)

/-- Inverse pairwise reversible lifting: `c1 = mid - (side >> 1)`, `c0 = c1 + side`. -/
def liftInv (m s : Int) : Int × Int :=
  (m - s / 2 + s, m - s / 2)

/-- Explicit `Int.fdiv` formulation of `liftInv`. -/
def liftInvFdiv (m s : Int) : Int × Int :=
  (m - Int.fdiv s 2 + s, m - Int.fdiv s 2)

theorem liftFwd_eq_fdiv (c0 c1 : Int) : liftFwd c0 c1 = liftFwdFdiv c0 c1 := by
  simp only [liftFwd, liftFwdFdiv, div_two_eq_fdiv]

theorem liftInv_eq_fdiv (m s : Int) : liftInv m s = liftInvFdiv m s := by
  simp only [liftInv, liftInvFdiv, div_two_eq_fdiv]

/-- Under floor division by 2, `mid` is identically the exact floor average `(c0 + c1) / 2`. -/
theorem liftFwd_mid_eq_avg (c0 c1 : Int) : (liftFwd c0 c1).1 = (c0 + c1) / 2 := by
  simp only [liftFwd]
  omega

theorem lift_inv_fwd (c0 c1 : Int) :
    liftInv (liftFwd c0 c1).1 (liftFwd c0 c1).2 = (c0, c1) := by
  simp only [liftFwd, liftInv]
  ext <;> omega

theorem lift_fwd_inv (m s : Int) :
    liftFwd (liftInv m s).1 (liftInv m s).2 = (m, s) := by
  simp only [liftFwd, liftInv]
  ext <;> omega

def liftFwdPair (p : Int × Int) : Int × Int := liftFwd p.1 p.2
def liftInvPair (p : Int × Int) : Int × Int := liftInv p.1 p.2

theorem lift_bijective : Bijective liftFwdPair := by
  refine ⟨?_, ?_⟩
  · intro ⟨a0, a1⟩ ⟨b0, b1⟩ h
    have h1 := congrArg liftInvPair h
    simpa [liftFwdPair, liftInvPair, lift_inv_fwd] using h1
  · intro ⟨m, s⟩
    exact ⟨liftInv m s, lift_fwd_inv m s⟩

/-- Exact range preservation for `mid` and +1-bit expansion bound for `side`. -/
theorem lift_bounds (B c0 c1 : Int) (hB : 1 ≤ B)
    (hc0_lo : -B ≤ c0) (hc0_hi : c0 ≤ B - 1)
    (hc1_lo : -B ≤ c1) (hc1_hi : c1 ≤ B - 1) :
    -B ≤ (liftFwd c0 c1).1 ∧ (liftFwd c0 c1).1 ≤ B - 1 ∧
    -(2 * B - 1) ≤ (liftFwd c0 c1).2 ∧ (liftFwd c0 c1).2 ≤ 2 * B - 1 := by
  have _ := hB
  simp only [liftFwd]
  omega

theorem lift_bounds_16 (c0 c1 : Int)
    (hc0_lo : -(2 ^ 15 : Int) ≤ c0) (hc0_hi : c0 ≤ 2 ^ 15 - 1)
    (hc1_lo : -(2 ^ 15 : Int) ≤ c1) (hc1_hi : c1 ≤ 2 ^ 15 - 1) :
    -(2 ^ 15 : Int) ≤ (liftFwd c0 c1).1 ∧ (liftFwd c0 c1).1 ≤ 2 ^ 15 - 1 ∧
    -(2 ^ 16 - 1 : Int) ≤ (liftFwd c0 c1).2 ∧ (liftFwd c0 c1).2 ≤ 2 ^ 16 - 1 :=
  lift_bounds (2 ^ 15) c0 c1 (by decide) hc0_lo hc0_hi hc1_lo hc1_hi

theorem lift_bounds_24 (c0 c1 : Int)
    (hc0_lo : -(2 ^ 23 : Int) ≤ c0) (hc0_hi : c0 ≤ 2 ^ 23 - 1)
    (hc1_lo : -(2 ^ 23 : Int) ≤ c1) (hc1_hi : c1 ≤ 2 ^ 23 - 1) :
    -(2 ^ 23 : Int) ≤ (liftFwd c0 c1).1 ∧ (liftFwd c0 c1).1 ≤ 2 ^ 23 - 1 ∧
    -(2 ^ 24 - 1 : Int) ≤ (liftFwd c0 c1).2 ∧ (liftFwd c0 c1).2 ≤ 2 ^ 24 - 1 :=
  lift_bounds (2 ^ 23) c0 c1 (by decide) hc0_lo hc0_hi hc1_lo hc1_hi

theorem lift_bounds_32 (c0 c1 : Int)
    (hc0_lo : -(2 ^ 31 : Int) ≤ c0) (hc0_hi : c0 ≤ 2 ^ 31 - 1)
    (hc1_lo : -(2 ^ 31 : Int) ≤ c1) (hc1_hi : c1 ≤ 2 ^ 31 - 1) :
    -(2 ^ 31 : Int) ≤ (liftFwd c0 c1).1 ∧ (liftFwd c0 c1).1 ≤ 2 ^ 31 - 1 ∧
    -(2 ^ 32 - 1 : Int) ≤ (liftFwd c0 c1).2 ∧ (liftFwd c0 c1).2 ≤ 2 ^ 32 - 1 :=
  lift_bounds (2 ^ 31) c0 c1 (by decide) hc0_lo hc0_hi hc1_lo hc1_hi

theorem lift_extreme_witnesses :
    (liftFwd 32767 (-32768) = (-1, 65535) ∧ liftInv (-1) 65535 = (32767, -32768)) ∧
    (liftFwd (2 ^ 23 - 1) (-(2 ^ 23)) = (-1, 2 ^ 24 - 1)) ∧
    (liftFwd (2 ^ 31 - 1) (-(2 ^ 31)) = (-1, 2 ^ 32 - 1)) := by
  decide

/-! ## Section 3: Multichannel Pairwise Lifting (`List Int`, Even & Odd Channel Counts) -/

def multichannelLiftFwd : List Int → List Int
  | [] => []
  | [c] => [c]
  | c0 :: c1 :: rest =>
    let p := liftFwd c0 c1
    p.1 :: p.2 :: multichannelLiftFwd rest

def multichannelLiftInv : List Int → List Int
  | [] => []
  | [c] => [c]
  | m :: s :: rest =>
    let p := liftInv m s
    p.1 :: p.2 :: multichannelLiftInv rest

theorem multichannel_lift_inv_fwd : ∀ cs : List Int,
    multichannelLiftInv (multichannelLiftFwd cs) = cs
  | [] => rfl
  | [_] => rfl
  | c0 :: c1 :: rest => by
    simp only [multichannelLiftFwd, multichannelLiftInv]
    have hpair := lift_inv_fwd c0 c1
    have h0 : (liftInv (liftFwd c0 c1).1 (liftFwd c0 c1).2).1 = c0 := congrArg Prod.fst hpair
    have h1 : (liftInv (liftFwd c0 c1).1 (liftFwd c0 c1).2).2 = c1 := congrArg Prod.snd hpair
    rw [h0, h1, multichannel_lift_inv_fwd rest]

theorem multichannel_lift_fwd_inv : ∀ cs : List Int,
    multichannelLiftFwd (multichannelLiftInv cs) = cs
  | [] => rfl
  | [_] => rfl
  | m :: s :: rest => by
    simp only [multichannelLiftInv, multichannelLiftFwd]
    have hpair := lift_fwd_inv m s
    have h0 : (liftFwd (liftInv m s).1 (liftInv m s).2).1 = m := congrArg Prod.fst hpair
    have h1 : (liftFwd (liftInv m s).1 (liftInv m s).2).2 = s := congrArg Prod.snd hpair
    rw [h0, h1, multichannel_lift_fwd_inv rest]

theorem multichannel_lift_length : ∀ cs : List Int,
    (multichannelLiftFwd cs).length = cs.length
  | [] => rfl
  | [_] => rfl
  | _ :: _ :: rest => by
    simp only [multichannelLiftFwd, List.length_cons, multichannel_lift_length rest]

theorem multichannel_lift_inv_length : ∀ cs : List Int,
    (multichannelLiftInv cs).length = cs.length
  | [] => rfl
  | [_] => rfl
  | _ :: _ :: rest => by
    simp only [multichannelLiftInv, List.length_cons, multichannel_lift_inv_length rest]

theorem multichannel_lift_bijective : Bijective multichannelLiftFwd := by
  refine ⟨?_, ?_⟩
  · intro xs ys h
    have h1 := congrArg multichannelLiftInv h
    simpa [multichannel_lift_inv_fwd] using h1
  · intro ys
    exact ⟨multichannelLiftInv ys, multichannel_lift_fwd_inv ys⟩

/-- Explicit odd trailing channel passthrough: for any even-length prefix, the trailing
odd channel passes through unchanged. -/
theorem multichannel_lift_odd_passthrough : ∀ (pref : List Int) (c : Int),
    pref.length % 2 = 0 →
    multichannelLiftFwd (pref ++ [c]) = multichannelLiftFwd pref ++ [c]
  | [], _, _ => rfl
  | [_], _, heven => by simp at heven
  | c0 :: c1 :: rest, c, heven => by
    have hrest : rest.length % 2 = 0 := by
      simp only [List.length_cons] at heven
      omega
    simp only [List.cons_append, multichannelLiftFwd]
    rw [multichannel_lift_odd_passthrough rest c hrest]

theorem multichannel_lift_bounds (B : Int) (hB : 1 ≤ B) :
    ∀ cs : List Int, (∀ c ∈ cs, -B ≤ c ∧ c ≤ B - 1) →
    ∀ x ∈ multichannelLiftFwd cs, -(2 * B - 1) ≤ x ∧ x ≤ 2 * B - 1
  | [], _, _, hx => by simp [multichannelLiftFwd] at hx
  | [c], hcs, x, hx => by
    simp only [multichannelLiftFwd, List.mem_singleton] at hx
    subst hx
    have hx' := hcs x (by simp)
    omega
  | c0 :: c1 :: rest, hcs, x, hx => by
    simp only [multichannelLiftFwd, List.mem_cons] at hx
    have hc0 := hcs c0 (by simp)
    have hc1 := hcs c1 (by simp)
    have hpair := lift_bounds B c0 c1 hB hc0.1 hc0.2 hc1.1 hc1.2
    rcases hx with rfl | rfl | hrest
    · omega
    · exact ⟨hpair.2.2.1, hpair.2.2.2⟩
    · exact multichannel_lift_bounds B hB rest (fun c hc => hcs c (by simp [hc])) x hrest

/-! ## Section 4: Sequential Integer Q15 Predictor (`lpcEncode`, `lpcDecode`) -/

def dotQ15 : List Int → List Int → Int
  | a :: as, h :: hs => a * h + dotQ15 as hs
  | _, _ => 0

def q15Pred (coefs hist : List Int) : Int :=
  Int.tdiv (dotQ15 coefs hist) 32768

def q15PredC11 (coefs hist : List Int) : Int :=
  q15TruncZeroC11 (dotQ15 coefs hist)

theorem q15Pred_eq_c11 (coefs hist : List Int) :
    q15Pred coefs hist = q15PredC11 coefs hist :=
  (q15TruncZeroC11_eq_tdiv (dotQ15 coefs hist)).symm

def shiftHist (x : Int) (hist : List Int) : List Int :=
  (x :: hist).take hist.length

theorem shiftHist_length (x : Int) (hist : List Int) :
    (shiftHist x hist).length = hist.length := by
  simp only [shiftHist, List.length_take, List.length_cons]
  omega

def lpcEncode (coefs hist : List Int) : List Int → List Int
  | [] => []
  | x :: xs =>
    let p := q15Pred coefs hist
    (x - p) :: lpcEncode coefs (shiftHist x hist) xs

def lpcDecode (coefs hist : List Int) : List Int → List Int
  | [] => []
  | e :: es =>
    let p := q15Pred coefs hist
    let x := e + p
    x :: lpcDecode coefs (shiftHist x hist) es

theorem lpc_decode_encode (coefs hist xs : List Int) :
    lpcDecode coefs hist (lpcEncode coefs hist xs) = xs := by
  induction xs generalizing hist with
  | nil => rfl
  | cons x xs ih =>
    simp only [lpcEncode, lpcDecode]
    have hx : x - q15Pred coefs hist + q15Pred coefs hist = x := by omega
    rw [hx, ih (shiftHist x hist)]

theorem lpc_encode_decode (coefs hist es : List Int) :
    lpcEncode coefs hist (lpcDecode coefs hist es) = es := by
  induction es generalizing hist with
  | nil => rfl
  | cons e es ih =>
    simp only [lpcDecode, lpcEncode]
    have he : e + q15Pred coefs hist - q15Pred coefs hist = e := by omega
    rw [he, ih (shiftHist (e + q15Pred coefs hist) hist)]

theorem lpc_encode_length (coefs hist xs : List Int) :
    (lpcEncode coefs hist xs).length = xs.length := by
  induction xs generalizing hist with
  | nil => rfl
  | cons x xs ih => simp only [lpcEncode, List.length_cons, ih]

theorem lpc_decode_length (coefs hist es : List Int) :
    (lpcDecode coefs hist es).length = es.length := by
  induction es generalizing hist with
  | nil => rfl
  | cons e es ih => simp only [lpcDecode, List.length_cons, ih]

theorem lpc_bijective (coefs hist : List Int) : Bijective (lpcEncode coefs hist) := by
  refine ⟨?_, ?_⟩
  · intro xs ys h
    have h1 := congrArg (lpcDecode coefs hist) h
    simpa [lpc_decode_encode] using h1
  · intro es
    exact ⟨lpcDecode coefs hist es, lpc_encode_decode coefs hist es⟩

/-! ## Section 5: Zero-Input Lyapunov Convergence (`lpc_zero_input_lyapunov`) -/

def l1Norm : List Int → Nat
  | [] => 0
  | a :: as => a.natAbs + l1Norm as

def lyapunovV : List Int → Nat
  | [] => 0
  | h :: hs => max h.natAbs (lyapunovV hs)

def zeroStep (coefs hist : List Int) : List Int :=
  shiftHist (q15Pred coefs hist) hist

def zeroStepN (coefs : List Int) : Nat → List Int → List Int
  | 0, hist => hist
  | n + 1, hist => zeroStep coefs (zeroStepN coefs n hist)

theorem lyapunovV_le_iff (l : List Int) (M : Nat) :
    lyapunovV l ≤ M ↔ ∀ x ∈ l, x.natAbs ≤ M := by
  induction l with
  | nil => simp [lyapunovV]
  | cons h hs ih =>
    simp only [lyapunovV, List.mem_cons, forall_eq_or_imp, Nat.max_le, ih]

theorem lyapunovV_lt_of_forall_lt (l : List Int) (M : Nat) (hM : 0 < M)
    (h : ∀ x ∈ l, x.natAbs < M) : lyapunovV l < M := by
  induction l with
  | nil => simpa [lyapunovV] using hM
  | cons a as ih =>
    simp only [lyapunovV]
    have ha : a.natAbs < M := h a (by simp)
    have has : lyapunovV as < M := ih (fun x hx => h x (by simp [hx]))
    omega

theorem lyapunovV_eq_zero_iff (l : List Int) :
    lyapunovV l = 0 ↔ ∀ x ∈ l, x = 0 := by
  constructor
  · intro h x hx
    have hle : x.natAbs ≤ 0 := (lyapunovV_le_iff l 0).mp (by omega) x hx
    exact Int.natAbs_eq_zero.mp (by omega)
  · intro h
    have hle : lyapunovV l ≤ 0 := (lyapunovV_le_iff l 0).mpr (fun x hx => by simp [h x hx])
    omega

theorem lyapunovV_take_le (n : Nat) (l : List Int) :
    lyapunovV (l.take n) ≤ lyapunovV l := by
  rw [lyapunovV_le_iff]
  intro x hx
  exact (lyapunovV_le_iff l (lyapunovV l)).mp (Nat.le_refl _) x (List.mem_of_mem_take hx)

theorem dotQ15_natAbs_le : ∀ (coefs hist : List Int),
    (dotQ15 coefs hist).natAbs ≤ l1Norm coefs * lyapunovV hist
  | [], _ => by simp [dotQ15]
  | _ :: _, [] => by simp [dotQ15]
  | a :: as, h :: hs => by
    simp only [dotQ15, l1Norm, lyapunovV]
    have htri : (a * h + dotQ15 as hs).natAbs ≤ (a * h).natAbs + (dotQ15 as hs).natAbs :=
      Int.natAbs_add_le (a * h) (dotQ15 as hs)
    have hmul : (a * h).natAbs = a.natAbs * h.natAbs := Int.natAbs_mul a h
    have hih : (dotQ15 as hs).natAbs ≤ l1Norm as * lyapunovV hs := dotQ15_natAbs_le as hs
    have h1 : a.natAbs * h.natAbs ≤ a.natAbs * max h.natAbs (lyapunovV hs) :=
      Nat.mul_le_mul_left a.natAbs (Nat.le_max_left _ _)
    have h2 : l1Norm as * lyapunovV hs ≤ l1Norm as * max h.natAbs (lyapunovV hs) :=
      Nat.mul_le_mul_left (l1Norm as) (Nat.le_max_right _ _)
    have hdist : (a.natAbs + l1Norm as) * max h.natAbs (lyapunovV hs) =
        a.natAbs * max h.natAbs (lyapunovV hs) + l1Norm as * max h.natAbs (lyapunovV hs) :=
      Nat.add_mul _ _ _
    omega

/-- Certifies zero signed `int64_t` overflow across all 8 presets (`l1Norm ≤ 491520 = l1Norm P3_diff4`)
and all 16/24/32-bit lifted mid/side samples (`|h| ≤ 2^32 - 1`). -/
theorem dotQ15_no_int64_overflow (coefs hist : List Int)
    (hl1 : l1Norm coefs ≤ 491520) (hV : lyapunovV hist ≤ 2 ^ 32 - 1) :
    (dotQ15 coefs hist).natAbs < 2 ^ 63 := by
  have hdot := dotQ15_natAbs_le coefs hist
  have h1 : l1Norm coefs * lyapunovV hist ≤ 491520 * (2 ^ 32 - 1) := Nat.mul_le_mul hl1 hV
  omega

theorem tdiv_natAbs_lt (acc : Int) (d M : Nat) (hd : 0 < d) (h : acc.natAbs < d * M) :
    (Int.tdiv acc (d : Int)).natAbs < M := by
  have _ := hd
  rw [Int.natAbs_tdiv]
  have hdabs : (d : Int).natAbs = d := Int.natAbs_natCast d
  rw [hdabs]
  exact Nat.div_lt_of_lt_mul h

theorem q15Pred_natAbs_lt_of_le (coefs hist : List Int) (M : Nat)
    (hl1 : l1Norm coefs < 32768) (hM : 0 < M) (hV : lyapunovV hist ≤ M) :
    (q15Pred coefs hist).natAbs < M := by
  unfold q15Pred
  apply tdiv_natAbs_lt (dotQ15 coefs hist) 32768 M (by decide)
  have hdot := dotQ15_natAbs_le coefs hist
  have h1 : l1Norm coefs * lyapunovV hist ≤ l1Norm coefs * M :=
    Nat.mul_le_mul_left (l1Norm coefs) hV
  have h2 : l1Norm coefs * M < 32768 * M :=
    Nat.mul_lt_mul_of_pos_right hl1 hM
  omega

theorem q15Pred_natAbs_lt (coefs hist : List Int)
    (hl1 : l1Norm coefs < 32768) (hV : 0 < lyapunovV hist) :
    (q15Pred coefs hist).natAbs < lyapunovV hist :=
  q15Pred_natAbs_lt_of_le coefs hist (lyapunovV hist) hl1 hV (Nat.le_refl _)

theorem q15Pred_zero_of_lyapunov_zero (coefs hist : List Int) (hV : lyapunovV hist = 0) :
    q15Pred coefs hist = 0 := by
  unfold q15Pred
  have hdot := dotQ15_natAbs_le coefs hist
  rw [hV, Nat.mul_zero] at hdot
  have hzero : dotQ15 coefs hist = 0 := Int.natAbs_eq_zero.mp (by omega)
  rw [hzero, Int.zero_tdiv]

theorem q15Pred_natAbs_le (coefs hist : List Int) (hl1 : l1Norm coefs < 32768) :
    (q15Pred coefs hist).natAbs ≤ lyapunovV hist := by
  by_cases hV : lyapunovV hist = 0
  · rw [q15Pred_zero_of_lyapunov_zero coefs hist hV]; simp
  · exact Nat.le_of_lt (q15Pred_natAbs_lt coefs hist hl1 (by omega))

theorem lyapunov_step_le (coefs hist : List Int) (hl1 : l1Norm coefs < 32768) :
    lyapunovV (zeroStep coefs hist) ≤ lyapunovV hist := by
  unfold zeroStep shiftHist
  have htake := lyapunovV_take_le hist.length (q15Pred coefs hist :: hist)
  have hpred := q15Pred_natAbs_le coefs hist hl1
  simp only [lyapunovV] at htake
  omega

theorem zeroStep_length (coefs hist : List Int) :
    (zeroStep coefs hist).length = hist.length :=
  shiftHist_length _ _

theorem zeroStepN_length (coefs : List Int) (n : Nat) (hist : List Int) :
    (zeroStepN coefs n hist).length = hist.length := by
  induction n with
  | zero => rfl
  | succ n ih => simp only [zeroStepN, zeroStep_length, ih]

theorem zeroStepN_add (coefs : List Int) (m n : Nat) (hist : List Int) :
    zeroStepN coefs (m + n) hist = zeroStepN coefs n (zeroStepN coefs m hist) := by
  induction n with
  | zero => rfl
  | succ n ih =>
    rw [Nat.add_succ]
    simp only [zeroStepN, ih]

theorem lyapunov_stepN_le (coefs : List Int) (n : Nat) (hist : List Int)
    (hl1 : l1Norm coefs < 32768) :
    lyapunovV (zeroStepN coefs n hist) ≤ lyapunovV hist := by
  induction n with
  | zero => exact Nat.le_refl _
  | succ n ih =>
    simp only [zeroStepN]
    exact Nat.le_trans (lyapunov_step_le coefs (zeroStepN coefs n hist) hl1) ih

/-- Prefix invariant: after `t` zero-input steps, every entry at index `i < t`
in `zeroStepN coefs t hist` has strictly smaller magnitude than `lyapunovV hist`. -/
theorem zeroStepN_prefix_lt (coefs hist : List Int)
    (hl1 : l1Norm coefs < 32768) (hV : 0 < lyapunovV hist) :
    ∀ t i (hi : i < (zeroStepN coefs t hist).length), i < t →
      ((zeroStepN coefs t hist)[i]).natAbs < lyapunovV hist := by
  intro t
  induction t with
  | zero =>
    intro i _ hlt
    omega
  | succ t ih =>
    intro i hi hlt
    have hi_prev : i < (zeroStepN coefs t hist).length := by
      simpa only [zeroStepN, zeroStep_length] using hi
    have hget : (zeroStepN coefs (t + 1) hist)[i] =
        (q15Pred coefs (zeroStepN coefs t hist) :: zeroStepN coefs t hist)[i]'(by simp; omega) := by
      simp only [zeroStepN, zeroStep, shiftHist, List.getElem_take]
    rw [hget]
    cases i with
    | zero =>
      simp only [List.getElem_cons_zero]
      have hVs : lyapunovV (zeroStepN coefs t hist) ≤ lyapunovV hist :=
        lyapunov_stepN_le coefs t hist hl1
      exact q15Pred_natAbs_lt_of_le coefs (zeroStepN coefs t hist) (lyapunovV hist) hl1 hV hVs
    | succ j =>
      simp only [List.getElem_cons_succ]
      have hj_len : j < (zeroStepN coefs t hist).length := by omega
      exact ih j hj_len (by omega)

/-- Strict Lyapunov decrease after `P = hist.length` zero-input steps. -/
theorem lyapunov_strict_drop_after_P (coefs hist : List Int) (P : Nat)
    (hlen : hist.length = P) (hP : 1 ≤ P)
    (hl1 : l1Norm coefs < 32768) (hV : 0 < lyapunovV hist) :
    lyapunovV (zeroStepN coefs P hist) < lyapunovV hist := by
  have _ := hP
  apply lyapunovV_lt_of_forall_lt _ _ hV
  intro x hx
  rcases List.mem_iff_getElem.mp hx with ⟨i, hi, rfl⟩
  have hlenP : (zeroStepN coefs P hist).length = P := by
    rw [zeroStepN_length, hlen]
  exact zeroStepN_prefix_lt coefs hist hl1 hV P i hi (by omega)

/-- Auxiliary induction: after `P * k` steps, any state with `lyapunovV hist ≤ k` reaches `0`. -/
theorem lyapunov_zero_of_le (coefs : List Int) (P : Nat) (hP : 1 ≤ P)
    (hl1 : l1Norm coefs < 32768) :
    ∀ k hist, hist.length = P → lyapunovV hist ≤ k →
      lyapunovV (zeroStepN coefs (P * k) hist) = 0 := by
  intro k
  induction k with
  | zero =>
    intro hist _ hle
    simp only [Nat.mul_zero, zeroStepN]
    omega
  | succ k ih =>
    intro hist hlen hle
    have hmul : P * (k + 1) = P + P * k := by
      rw [Nat.mul_succ, Nat.add_comm]
    rw [hmul, zeroStepN_add]
    have hlen' : (zeroStepN coefs P hist).length = P := by
      rw [zeroStepN_length, hlen]
    apply ih (zeroStepN coefs P hist) hlen'
    by_cases hV0 : lyapunovV hist = 0
    · have := lyapunov_stepN_le coefs P hist hl1
      omega
    · have hdrop := lyapunov_strict_drop_after_P coefs hist P hlen hP hl1 (by omega)
      omega

/-- Global Zero-Input Lyapunov Convergence Theorem:
For any Q15 filter with `l1Norm coefs < 32768` and any initial history of length `P ≥ 1`,
`zeroStepN` hits the all-zero state in at most `P * lyapunovV hist` steps and stays identically
`0` for all `m ≥ P * lyapunovV hist` (zero non-zero limit cycles from any state in `ℤ^P`). -/
theorem lpc_zero_input_lyapunov (coefs hist : List Int) (P : Nat)
    (hlen : hist.length = P) (hP : 1 ≤ P)
    (hl1 : l1Norm coefs < 32768) :
    lyapunovV (zeroStepN coefs (P * lyapunovV hist) hist) = 0 ∧
    ∀ m ≥ P * lyapunovV hist, ∀ x ∈ zeroStepN coefs m hist, x = 0 := by
  have hzero : lyapunovV (zeroStepN coefs (P * lyapunovV hist) hist) = 0 :=
    lyapunov_zero_of_le coefs P hP hl1 (lyapunovV hist) hist hlen (Nat.le_refl _)
  refine ⟨hzero, ?_⟩
  intro m hm
  have hsplit : m = P * lyapunovV hist + (m - P * lyapunovV hist) := by omega
  rw [hsplit, zeroStepN_add]
  have hle : lyapunovV (zeroStepN coefs (m - P * lyapunovV hist)
      (zeroStepN coefs (P * lyapunovV hist) hist)) ≤
      lyapunovV (zeroStepN coefs (P * lyapunovV hist) hist) :=
    lyapunov_stepN_le coefs _ _ hl1
  exact (lyapunovV_eq_zero_iff _).mp (by omega)

/-- Periodic-orbit corollary: no non-zero periodic cycle of any period `T ≥ 1` exists. -/
theorem lpc_no_nonzero_limit_cycle (coefs hist : List Int) (P T : Nat)
    (hlen : hist.length = P) (hP : 1 ≤ P) (hT : 1 ≤ T)
    (hl1 : l1Norm coefs < 32768)
    (hcyc : zeroStepN coefs T hist = hist) :
    ∀ x ∈ hist, x = 0 := by
  have hmul : ∀ k : Nat, zeroStepN coefs (T * k) hist = hist := by
    intro k
    induction k with
    | zero => rfl
    | succ k ih =>
      rw [Nat.mul_succ, zeroStepN_add, ih, hcyc]
  let N := P * lyapunovV hist
  have hge : T * N ≥ N := by
    calc T * N ≥ 1 * N := Nat.mul_le_mul_right N hT
      _ = N := Nat.one_mul N
  have hconv := (lpc_zero_input_lyapunov coefs hist P hlen hP hl1).2 (T * N) hge
  rw [hmul N] at hconv
  exact hconv

/-- Direct bridge connecting `lpcDecode` on all-zero residuals (`List.replicate n 0`)
to the zero-input dynamical system `zeroStepN`. -/
theorem lpcDecode_replicate_zero_getElem (coefs hist : List Int) (n : Nat) :
    ∀ i (hi : i < (lpcDecode coefs hist (List.replicate n 0)).length),
      (lpcDecode coefs hist (List.replicate n 0))[i] =
        q15Pred coefs (zeroStepN coefs i hist) := by
  induction n generalizing hist with
  | zero =>
    intro i hi
    simp [lpcDecode] at hi
  | succ n ih =>
    intro i hi
    have hi_n : i < n + 1 := by
      rw [lpc_decode_length, List.length_replicate] at hi
      exact hi
    simp only [List.replicate_succ, lpcDecode, Int.zero_add]
    cases i with
    | zero =>
      simp only [List.getElem_cons_zero, zeroStepN]
    | succ j =>
      simp only [List.getElem_cons_succ]
      have hj : j < (lpcDecode coefs (zeroStep coefs hist) (List.replicate n 0)).length := by
        rw [lpc_decode_length, List.length_replicate]
        omega
      have hstep : zeroStepN coefs (j + 1) hist = zeroStepN coefs j (zeroStep coefs hist) := by
        have h1 : j + 1 = 1 + j := by omega
        rw [h1, zeroStepN_add]
        rfl
      rw [hstep]
      exact ih (zeroStep coefs hist) j hj

/-- Once `i ≥ P * lyapunovV hist`, every sample emitted by `lpcDecode` under zero residuals is `0`. -/
theorem lpcDecode_zero_after_convergence (coefs hist : List Int) (P n : Nat)
    (hlen : hist.length = P) (hP : 1 ≤ P) (hl1 : l1Norm coefs < 32768)
    (i : Nat) (hi : i < (lpcDecode coefs hist (List.replicate n 0)).length)
    (hge : i ≥ P * lyapunovV hist) :
    (lpcDecode coefs hist (List.replicate n 0))[i] = 0 := by
  rw [lpcDecode_replicate_zero_getElem coefs hist n i hi]
  apply q15Pred_zero_of_lyapunov_zero
  exact (lyapunovV_eq_zero_iff _).mpr ((lpc_zero_input_lyapunov coefs hist P hlen hP hl1).2 i hge)

/-! ## Section 6: Concrete VIDA-Wave Q15 Preset Corollaries (`P3_diff4`, `P4_leaky1`, `P5_l1_ar4`) & Negative Control -/

def P3_diff4 : List Int := [131072, -196608, 131072, -32768]
def P4_leaky1 : List Int := [31744]
def P4_leaky1_pad4 : List Int := [31744, 0, 0, 0]
def P5_l1_ar4 : List Int := [16384, 8192, 4096, 2048]

theorem P3_diff4_l1 : l1Norm P3_diff4 = 491520 := by decide
theorem P4_leaky1_l1_lt : l1Norm P4_leaky1 < 32768 := by decide
theorem P4_leaky1_pad4_l1_lt : l1Norm P4_leaky1_pad4 < 32768 := by decide
theorem P5_l1_ar4_l1_lt : l1Norm P5_l1_ar4 < 32768 := by decide

theorem dotQ15_P4_pad4_eq (h0 h1 h2 h3 : Int) :
    dotQ15 P4_leaky1_pad4 [h0, h1, h2, h3] = dotQ15 P4_leaky1 [h0] := by
  simp [P4_leaky1_pad4, P4_leaky1, dotQ15]

theorem P4_leaky1_zero_input_converges (h0 : Int) :
    lyapunovV (zeroStepN P4_leaky1 (lyapunovV [h0]) [h0]) = 0 ∧
    ∀ m ≥ lyapunovV [h0], ∀ x ∈ zeroStepN P4_leaky1 m [h0], x = 0 := by
  have h := lpc_zero_input_lyapunov P4_leaky1 [h0] 1 rfl (by decide) P4_leaky1_l1_lt
  simpa only [Nat.one_mul] using h

theorem P4_leaky1_pad4_zero_input_converges (h0 h1 h2 h3 : Int) :
    lyapunovV (zeroStepN P4_leaky1_pad4 (4 * lyapunovV [h0, h1, h2, h3]) [h0, h1, h2, h3]) = 0 ∧
    ∀ m ≥ 4 * lyapunovV [h0, h1, h2, h3], ∀ x ∈ zeroStepN P4_leaky1_pad4 m [h0, h1, h2, h3], x = 0 :=
  lpc_zero_input_lyapunov P4_leaky1_pad4 [h0, h1, h2, h3] 4 rfl (by decide) P4_leaky1_pad4_l1_lt

theorem P4_leaky1_no_nonzero_limit_cycle (h0 : Int) (T : Nat) (hT : 1 ≤ T)
    (hcyc : zeroStepN P4_leaky1 T [h0] = [h0]) : h0 = 0 :=
  lpc_no_nonzero_limit_cycle P4_leaky1 [h0] 1 T rfl (by decide) hT P4_leaky1_l1_lt hcyc h0 (by simp)

theorem P5_l1_ar4_zero_input_converges (h0 h1 h2 h3 : Int) :
    lyapunovV (zeroStepN P5_l1_ar4 (4 * lyapunovV [h0, h1, h2, h3]) [h0, h1, h2, h3]) = 0 ∧
    ∀ m ≥ 4 * lyapunovV [h0, h1, h2, h3], ∀ x ∈ zeroStepN P5_l1_ar4 m [h0, h1, h2, h3], x = 0 :=
  lpc_zero_input_lyapunov P5_l1_ar4 [h0, h1, h2, h3] 4 rfl (by decide) P5_l1_ar4_l1_lt

theorem P5_l1_ar4_no_nonzero_limit_cycle (h0 h1 h2 h3 : Int) (T : Nat) (hT : 1 ≤ T)
    (hcyc : zeroStepN P5_l1_ar4 T [h0, h1, h2, h3] = [h0, h1, h2, h3]) :
    h0 = 0 ∧ h1 = 0 ∧ h2 = 0 ∧ h3 = 0 := by
  have hall := lpc_no_nonzero_limit_cycle P5_l1_ar4 [h0, h1, h2, h3] 4 T rfl (by decide) hT P5_l1_ar4_l1_lt hcyc
  exact ⟨hall h0 (by simp), hall h1 (by simp), hall h2 (by simp), hall h3 (by simp)⟩

/-- Negative Control C1 witness: standard round-to-nearest `(acc + 16384) / 32768` traps
`P4_leaky1` at the non-zero fixed point `16 ≠ 0`, explaining why `vida_q15_trunc_zero` is required. -/
def q15RoundNearest (acc : Int) : Int := (acc + 16384) / 32768

theorem roundNearest_P4_leaky1_nonzero_fixed_point :
    q15RoundNearest (dotQ15 P4_leaky1 [16]) = 16 ∧ (16 : Int) ≠ 0 := by
  decide

end VidaWave.Lifting
