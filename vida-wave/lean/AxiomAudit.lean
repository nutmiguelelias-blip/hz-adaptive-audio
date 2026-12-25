/-
  VIDA-Wave v1.0.0 — Exhaustive Axiom Audit Driver (Kept Outside VidaWave Library Roots)
  Module: AxiomAudit.lean
  Invocation: lake env lean AxiomAudit.lean
-/

import Lean
import VidaWave

/-! ### Verbatim `#print axioms` — CaracterizacionF (46 exported theorems) -/
#print axioms VidaWave.CaracterizacionF.F_lt
#print axioms VidaWave.CaracterizacionF.compl_lt
#print axioms VidaWave.CaracterizacionF.compl_involutive
#print axioms VidaWave.CaracterizacionF.compl_eq_xor
#print axioms VidaWave.CaracterizacionF.F_mirror_symmetry
#print axioms VidaWave.CaracterizacionF.zipperRec_lt
#print axioms VidaWave.CaracterizacionF.zipperRec_bit_zero
#print axioms VidaWave.CaracterizacionF.zipperInv_lt
#print axioms VidaWave.CaracterizacionF.zipperInvBranchless_eq
#print axioms VidaWave.CaracterizacionF.zipperInvBitVec_eq
#print axioms VidaWave.CaracterizacionF.zipperInv_right_inv
#print axioms VidaWave.CaracterizacionF.F_injective_of_eq
#print axioms VidaWave.CaracterizacionF.zipperInv_left_inv
#print axioms VidaWave.CaracterizacionF.F_bijective_of_eq
#print axioms VidaWave.CaracterizacionF.v2_odd_factor
#print axioms VidaWave.CaracterizacionF.v2_dvd
#print axioms VidaWave.CaracterizacionF.v2_not_dvd_succ
#print axioms VidaWave.CaracterizacionF.F_even_collision_k1
#print axioms VidaWave.CaracterizacionF.F_not_injective_of_even
#print axioms VidaWave.CaracterizacionF.F_odd_ne_mirror_collision
#print axioms VidaWave.CaracterizacionF.F_not_injective_of_odd_ne
#print axioms VidaWave.CaracterizacionF.F_universal_bijective_iff
#print axioms VidaWave.CaracterizacionF.F_mirror_iff_mod
#print axioms VidaWave.CaracterizacionF.F_5_0_3_collision
#print axioms VidaWave.CaracterizacionF.F_5_0_3_zero_val
#print axioms VidaWave.CaracterizacionF.F_5_0_16_collision_zero
#print axioms VidaWave.CaracterizacionF.F_5_0_16_collision_max
#print axioms VidaWave.CaracterizacionF.F_5_0_16_zero_ne_max
#print axioms VidaWave.CaracterizacionF.F_2_0_1_collision
#print axioms VidaWave.CaracterizacionF.F_2_0_15_collision
#print axioms VidaWave.CaracterizacionF.F_4_0_16_collision
#print axioms VidaWave.CaracterizacionF.F_2_0_16_mirror_fails
#print axioms VidaWave.CaracterizacionF.F_1_1_2_collision
#print axioms VidaWave.CaracterizacionF.F_5_0_not_universal
#print axioms VidaWave.CaracterizacionF.F_2_0_not_universal
#print axioms VidaWave.CaracterizacionF.F_1_1_not_universal
#print axioms VidaWave.CaracterizacionF.F_3_1_16_bijective
#print axioms VidaWave.CaracterizacionF.F_3_1_16_mirror
#print axioms VidaWave.CaracterizacionF.F_73_36_16_bijective
#print axioms VidaWave.CaracterizacionF.F_73_36_16_mirror
#print axioms VidaWave.CaracterizacionF.F_73_36_32_bijective
#print axioms VidaWave.CaracterizacionF.F_73_36_32_mirror
#print axioms VidaWave.CaracterizacionF.F_73_36_16_zipperBitVec_right
#print axioms VidaWave.CaracterizacionF.F_73_36_16_zipperBitVec_left
#print axioms VidaWave.CaracterizacionF.F_73_36_32_zipperBitVec_right
#print axioms VidaWave.CaracterizacionF.F_73_36_32_zipperBitVec_left

/-! ### Verbatim `#print axioms` — LiftingExacto (68 exported theorems) -/
#print axioms VidaWave.Lifting.ediv_eq_fdiv_of_pos
#print axioms VidaWave.Lifting.div_two_eq_fdiv
#print axioms VidaWave.Lifting.c11_asr_witnesses
#print axioms VidaWave.Lifting.tdiv_ne_asr_witnesses
#print axioms VidaWave.Lifting.q15TruncZeroC11_eq_fdiv
#print axioms VidaWave.Lifting.floor_bias_eq_tdiv
#print axioms VidaWave.Lifting.q15TruncZeroC11_eq_tdiv
#print axioms VidaWave.Lifting.q15TruncZeroC11Fdiv_eq_tdiv
#print axioms VidaWave.Lifting.q15TruncZeroC11_boundary_witnesses
#print axioms VidaWave.Lifting.liftFwd_eq_fdiv
#print axioms VidaWave.Lifting.liftInv_eq_fdiv
#print axioms VidaWave.Lifting.liftFwd_mid_eq_avg
#print axioms VidaWave.Lifting.lift_inv_fwd
#print axioms VidaWave.Lifting.lift_fwd_inv
#print axioms VidaWave.Lifting.lift_bijective
#print axioms VidaWave.Lifting.lift_bounds
#print axioms VidaWave.Lifting.lift_bounds_16
#print axioms VidaWave.Lifting.lift_bounds_24
#print axioms VidaWave.Lifting.lift_bounds_32
#print axioms VidaWave.Lifting.lift_extreme_witnesses
#print axioms VidaWave.Lifting.multichannel_lift_inv_fwd
#print axioms VidaWave.Lifting.multichannel_lift_fwd_inv
#print axioms VidaWave.Lifting.multichannel_lift_length
#print axioms VidaWave.Lifting.multichannel_lift_inv_length
#print axioms VidaWave.Lifting.multichannel_lift_bijective
#print axioms VidaWave.Lifting.multichannel_lift_odd_passthrough
#print axioms VidaWave.Lifting.multichannel_lift_bounds
#print axioms VidaWave.Lifting.q15Pred_eq_c11
#print axioms VidaWave.Lifting.shiftHist_length
#print axioms VidaWave.Lifting.lpc_decode_encode
#print axioms VidaWave.Lifting.lpc_encode_decode
#print axioms VidaWave.Lifting.lpc_encode_length
#print axioms VidaWave.Lifting.lpc_decode_length
#print axioms VidaWave.Lifting.lpc_bijective
#print axioms VidaWave.Lifting.lyapunovV_le_iff
#print axioms VidaWave.Lifting.lyapunovV_lt_of_forall_lt
#print axioms VidaWave.Lifting.lyapunovV_eq_zero_iff
#print axioms VidaWave.Lifting.lyapunovV_take_le
#print axioms VidaWave.Lifting.dotQ15_natAbs_le
#print axioms VidaWave.Lifting.dotQ15_no_int64_overflow
#print axioms VidaWave.Lifting.tdiv_natAbs_lt
#print axioms VidaWave.Lifting.q15Pred_natAbs_lt_of_le
#print axioms VidaWave.Lifting.q15Pred_natAbs_lt
#print axioms VidaWave.Lifting.q15Pred_zero_of_lyapunov_zero
#print axioms VidaWave.Lifting.q15Pred_natAbs_le
#print axioms VidaWave.Lifting.lyapunov_step_le
#print axioms VidaWave.Lifting.zeroStep_length
#print axioms VidaWave.Lifting.zeroStepN_length
#print axioms VidaWave.Lifting.zeroStepN_add
#print axioms VidaWave.Lifting.lyapunov_stepN_le
#print axioms VidaWave.Lifting.zeroStepN_prefix_lt
#print axioms VidaWave.Lifting.lyapunov_strict_drop_after_P
#print axioms VidaWave.Lifting.lyapunov_zero_of_le
#print axioms VidaWave.Lifting.lpc_zero_input_lyapunov
#print axioms VidaWave.Lifting.lpc_no_nonzero_limit_cycle
#print axioms VidaWave.Lifting.lpcDecode_replicate_zero_getElem
#print axioms VidaWave.Lifting.lpcDecode_zero_after_convergence
#print axioms VidaWave.Lifting.P3_diff4_l1
#print axioms VidaWave.Lifting.P4_leaky1_l1_lt
#print axioms VidaWave.Lifting.P4_leaky1_pad4_l1_lt
#print axioms VidaWave.Lifting.P5_l1_ar4_l1_lt
#print axioms VidaWave.Lifting.dotQ15_P4_pad4_eq
#print axioms VidaWave.Lifting.P4_leaky1_zero_input_converges
#print axioms VidaWave.Lifting.P4_leaky1_pad4_zero_input_converges
#print axioms VidaWave.Lifting.P4_leaky1_no_nonzero_limit_cycle
#print axioms VidaWave.Lifting.P5_l1_ar4_zero_input_converges
#print axioms VidaWave.Lifting.P5_l1_ar4_no_nonzero_limit_cycle
#print axioms VidaWave.Lifting.roundNearest_P4_leaky1_nonzero_fixed_point

/-! ### Verbatim `#print axioms` — ZigZag (33 exported theorems) -/
#print axioms VidaWave.ZigZag.zigzagEnc_eq_sshiftRight
#print axioms VidaWave.ZigZag.zigzagEnc_getLsbD
#print axioms VidaWave.ZigZag.zigzagDec_getLsbD
#print axioms VidaWave.ZigZag.zigzag_dec_enc
#print axioms VidaWave.ZigZag.zigzag_enc_dec
#print axioms VidaWave.ZigZag.zigzag_injective
#print axioms VidaWave.ZigZag.zigzag_surjective
#print axioms VidaWave.ZigZag.zigzag_bijective
#print axioms VidaWave.ZigZag.zigzagDec_bijective
#print axioms VidaWave.ZigZag.zigzag_toNat_eq
#print axioms VidaWave.ZigZag.zigzag_lt_of_natAbs_lt
#print axioms VidaWave.ZigZag.zigzag_toNat_le_two_mul_natAbs
#print axioms VidaWave.ZigZag.zigzag_toNat_mod_two
#print axioms VidaWave.ZigZag.zigzag32_eq_sshiftRight
#print axioms VidaWave.ZigZag.zigzag32_dec_enc
#print axioms VidaWave.ZigZag.zigzag32_enc_dec
#print axioms VidaWave.ZigZag.zigzag32_bijective
#print axioms VidaWave.ZigZag.zigzag32_zero_enc
#print axioms VidaWave.ZigZag.zigzag32_negOne_enc
#print axioms VidaWave.ZigZag.zigzag32_one_enc
#print axioms VidaWave.ZigZag.zigzag32_intMax_enc
#print axioms VidaWave.ZigZag.zigzag32_intMin_enc
#print axioms VidaWave.ZigZag.zigzag32_intMin_roundtrip
#print axioms VidaWave.ZigZag.zigzag64_eq_sshiftRight
#print axioms VidaWave.ZigZag.zigzag64_dec_enc
#print axioms VidaWave.ZigZag.zigzag64_enc_dec
#print axioms VidaWave.ZigZag.zigzag64_bijective
#print axioms VidaWave.ZigZag.zigzag64_zero_enc
#print axioms VidaWave.ZigZag.zigzag64_negOne_enc
#print axioms VidaWave.ZigZag.zigzag64_one_enc
#print axioms VidaWave.ZigZag.zigzag64_intMax_enc
#print axioms VidaWave.ZigZag.zigzag64_intMin_enc
#print axioms VidaWave.ZigZag.zigzag64_intMin_roundtrip

/-! ### Automated Exhaustive Environment Axiom Guard (Fail-Closed) -/
open Lean in
#eval show MetaM Unit from do
  let allowed : List Name := [`propext, `Classical.choice, `Quot.sound]
  let targetMods : List Name := [`CaracterizacionF, `LiftingExacto, `ZigZag, `VidaWave]
  let env ← getEnv
  let mut thmCount : Nat := 0
  let mut defCount : Nat := 0
  let mut failed : Nat := 0
  for modName in targetMods do
    let some modIdx := env.getModuleIdx? modName
      | throwError "AUDIT ERROR: module {modName} not loaded!"
    let modData := env.header.moduleData[modIdx]!
    for cinfo in modData.constants do
      let n := cinfo.name
      if cinfo.isUnsafe then
        IO.println s!"FAIL: unsafe declaration in {modName}: {n}"
        failed := failed + 1
      match cinfo with
      | .thmInfo _ =>
        let axs ← collectAxioms n
        let bad := axs.toList.filter (fun a => !(allowed.contains a))
        if !bad.isEmpty then
          IO.println s!"FAIL: theorem {n} (in {modName}) uses forbidden axioms {bad}"
          failed := failed + 1
        thmCount := thmCount + 1
      | .defnInfo _ =>
        let axs ← collectAxioms n
        let bad := axs.toList.filter (fun a => !(allowed.contains a))
        if !bad.isEmpty then
          IO.println s!"FAIL: def {n} (in {modName}) uses forbidden axioms {bad}"
          failed := failed + 1
        defCount := defCount + 1
      | .axiomInfo _ =>
        IO.println s!"FAIL: custom axiom declared in {modName}: {n}"
        failed := failed + 1
      | .opaqueInfo _ =>
        IO.println s!"FAIL: opaque declaration in {modName}: {n}"
        failed := failed + 1
      | _ => pure ()
  if thmCount == 0 then
    throwError "AUDIT ERROR: 0 theorems found in {targetMods}!"
  if failed > 0 then
    throwError "AUDIT FAILED: {failed} declaration(s) failed standard-axiom audit!"
  IO.println s!"AXIOM_AUDIT_PASS: {thmCount} theorems and {defCount} defs across {targetMods} verified; all axioms subset of {allowed}; 0 custom axioms; 0 unsafe/opaque decls."
