import FirstVerdict.ExecProof.Search

/-!
# The never-wrong objective

`nwInst I` gives every wrong row the score `-penalty I` (`penalty = 1 + nK · Σ |score|`). Scores do not
affect which step decides a task (`runDec_congr`), so a schedule without wrong decisions has the same
value in every model (`valueN_nw_eq`), and a schedule with a wrong decision in some model has a
negative value there (`valueN_nw_neg`), below the empty schedule. Hence `solveBB` on `nwInst I`
returns a wrong-free schedule whose value is the never-wrong optimum (`solveNW_correct`).
-/

namespace FirstVerdict.Exec

variable (I : Inst)

/-- The step of `σ` that decides a task (from elapsed `el`, with the actions `f`), if any. -/
def runDec (B : ℕ) : ℕ → List EStep → (EStep → ActN) → Option EStep
  | _, [], _ => none
  | el, s :: σ, f => if el < B then
      (if (f s).ok = true ∧ el + (f s).cost ≤ B then some s else runDec B (el + (f s).cost) σ f)
    else none

theorem pts_runDec (B : ℕ) (f : EStep → ActN) : ∀ (el : ℕ) (σ : List EStep),
    (runN B el (σ.map f)).pts = (match runDec B el σ f with | some s => (f s).score | none => 0)
  | el, [] => by by_cases h : el < B <;> simp [runN, runDec, h, OutN.pts]
  | el, s :: σ => by
    by_cases h : el < B
    · by_cases h2 : (f s).ok = true ∧ el + (f s).cost ≤ B
      · simp [runN, runDec, h, h2, OutN.pts]
      · simp only [List.map_cons, runN, runDec, h, h2, ite_true, ite_false]; exact pts_runDec B f _ σ
    · simp [runN, runDec, h, OutN.pts]

theorem runDec_congr (B : ℕ) {f g : EStep → ActN} (hfg : ∀ s, (f s).ok = (g s).ok ∧ (f s).cost = (g s).cost) :
    ∀ (el : ℕ) (σ : List EStep), runDec B el σ f = runDec B el σ g
  | _, [] => rfl
  | el, s :: σ => by simp only [runDec, (hfg s).1, (hfg s).2]; rw [runDec_congr B hfg _ σ]

/-- No wrong decision in any model. -/
def WrongFree (σ : List EStep) : Prop :=
  ∀ m < I.nM, ∀ k < I.nK, ∀ s, runDec I.B 0 σ (actN I m k) = some s → I.ok s.tool k = true

theorem score_nw (t k : ℕ) :
    (nwInst I).score t k = if I.ok t k then I.score t k else -(penalty I) := by
  simp only [Inst.score, nwInst, Inst.ok, Array.getD_eq_getD_getElem?, Array.getElem?_map,
    List.getElem?_toArray, List.getElem?_range]
  split_ifs with h1 h2 <;> simp_all

theorem valueN_runDec (J : Inst) (m : ℕ) (σ : List EStep) :
    valueN J m σ = ((List.range J.nK).map fun k =>
      match runDec J.B 0 σ (actN J m k) with | some s => J.score s.tool k | none => 0).sum := by
  unfold valueN actsN
  congr 1
  apply List.map_congr_left
  intro k _
  rw [pts_runDec]
  cases runDec J.B 0 σ (actN J m k) <;> rfl

theorem runDec_nw (m k : ℕ) (σ : List EStep) :
    runDec (nwInst I).B 0 σ (actN (nwInst I) m k) = runDec I.B 0 σ (actN I m k) :=
  runDec_congr I.B (f := actN (nwInst I) m k) (g := actN I m k) (fun _ => ⟨rfl, rfl⟩) 0 σ

theorem valueN_nw_eq (σ : List EStep) (hw : WrongFree I σ) {m : ℕ} (hm : m < I.nM) :
    valueN (nwInst I) m σ = valueN I m σ := by
  rw [valueN_runDec, valueN_runDec]
  congr 1
  apply List.map_congr_left
  intro k hk
  rw [show (nwInst I).nK = I.nK from rfl] at hk
  rw [runDec_nw]
  cases h : runDec I.B 0 σ (actN I m k) with
  | none => rfl
  | some s =>
    simp only
    rw [score_nw, if_pos (hw m hm k (List.mem_range.1 hk) s h)]

theorem abs_score_le (t k : ℕ) :
    ((I.score t k).natAbs : ℤ) ≤ (I.scoreA.toList.map fun x => (x.natAbs : ℤ)).sum := by
  unfold Inst.score
  rw [Array.getD_eq_getD_getElem?]
  cases h : I.scoreA[t * I.nK + k]? with
  | none =>
    simp only [Option.getD_none, Int.natAbs_zero, Nat.cast_zero]
    exact List.sum_nonneg (fun _ hy => by obtain ⟨z, _, rfl⟩ := List.mem_map.1 hy; positivity)
  | some x =>
    simp only [Option.getD_some]
    have hx : x ∈ I.scoreA.toList := by
      rw [Array.mem_toList_iff]; exact Array.mem_of_getElem? h
    exact List.single_le_sum (fun _ hy => by obtain ⟨z, _, rfl⟩ := List.mem_map.1 hy; positivity)
      _ (List.mem_map_of_mem hx)

theorem valueN_nw_neg (σ : List EStep) {m k : ℕ} (hm : m < I.nM) (hk : k < I.nK) {s : EStep}
    (hs : runDec I.B 0 σ (actN I m k) = some s) (hw : I.ok s.tool k = false) :
    valueN (nwInst I) m σ < 0 := by
  set S := (I.scoreA.toList.map fun x => (x.natAbs : ℤ)).sum with hS
  have hS0 : 0 ≤ S := List.sum_nonneg (fun _ hy => by obtain ⟨z, _, rfl⟩ := List.mem_map.1 hy; positivity)
  rw [valueN_runDec]
  set f : ℕ → ℤ := fun k => match runDec (nwInst I).B 0 σ (actN (nwInst I) m k) with
    | some s => (nwInst I).score s.tool k | none => 0 with hf
  have hfk : f k = -(penalty I) := by
    simp only [hf, runDec_nw, hs, score_nw, hw]; rfl
  have hle : ∀ j, f j ≤ S := by
    intro j
    simp only [hf, runDec_nw]
    cases runDec I.B 0 σ (actN I m j) with
    | none => exact hS0
    | some s' =>
      simp only [score_nw]
      split_ifs
      · exact le_trans (Int.le_natAbs) (abs_score_le I _ _)
      · unfold penalty; nlinarith
  have hmem : k ∈ List.range (nwInst I).nK := List.mem_range.2 hk
  have hp := List.perm_cons_erase hmem
  have hsum : ((List.range (nwInst I).nK).map f).sum = f k + (((List.range (nwInst I).nK).erase k).map f).sum := by
    rw [(hp.map f).sum_eq]; simp
  have hrest : (((List.range (nwInst I).nK).erase k).map f).sum ≤ ((I.nK : ℤ) - 1) * S := by
    have := List.sum_le_length_nsmul (((List.range (nwInst I).nK).erase k).map f) S
      (fun x hx => by obtain ⟨j, _, rfl⟩ := List.mem_map.1 hx; exact hle j)
    rw [List.length_map, List.length_erase_of_mem hmem, List.length_range, nsmul_eq_mul] at this
    have h1 : ((((nwInst I).nK - 1 : ℕ)) : ℤ) = (I.nK : ℤ) - 1 := by
      rw [show (nwInst I).nK = I.nK from rfl]; omega
    rw [h1] at this; exact this
  rw [hsum, hfk]
  unfold penalty
  rw [← hS]
  nlinarith

theorem fN_nil_zero (J : Inst) (hM : 0 < J.nM) : fN J [] = 0 := by
  have h0 : ∀ m, valueN J m [] = 0 := by
    intro m; unfold valueN actsN
    apply List.sum_eq_zero; intro x hx
    obtain ⟨k, _, rfl⟩ := List.mem_map.1 hx
    simp only [List.map_nil, runN]; split_ifs <;> rfl
  unfold fN
  simp only [h0]
  have hne : (List.range J.nM).map (fun _ => (0 : ℤ)) ≠ [] := by simp; omega
  obtain ⟨y, _, hy⟩ := List.mem_map.1 (minL_mem hne)
  exact hy.symm

theorem fN_nw_eq (σ : List EStep) (hw : WrongFree I σ) : fN (nwInst I) σ = fN I σ := by
  unfold fN
  congr 1
  apply List.map_congr_left
  intro m hm
  exact valueN_nw_eq I σ hw (List.mem_range.1 hm)

theorem fN_nw_neg (σ : List EStep) (hw : ¬ WrongFree I σ) : fN (nwInst I) σ < 0 := by
  simp only [WrongFree, not_forall, Bool.not_eq_true, exists_prop] at hw
  obtain ⟨m, hm, k, hk, s, hs, hok⟩ := hw
  refine lt_of_le_of_lt (minL_le (List.mem_map.2 ⟨m, List.mem_range.2 hm, rfl⟩)) ?_
  exact valueN_nw_neg I σ hm hk hs hok

/-- **The verified optimizer for the never-wrong objective**: `solveBB` on `nwInst I` returns a
schedule without wrong decisions whose value (in `I`) is the returned value; complete or not, no
wrong-free schedule beats `max (max value L) openB`; if complete, `max value L` (without `L`: the
value is the never-wrong optimum). -/
theorem solveNW_correct (hM : 0 < I.nM) (seeds : List (List EStep)) (L : Option ℤ) (maxNodes : ℕ)
    (useTT : Bool) (stop : ℕ → Bool) :
    let r := solveBB (nwInst I) seeds L maxNodes useTT stop
    WrongFree I r.sched ∧ fN I r.sched = r.v ∧ Comp I I.usable r.sched ∧
      (∀ σ, Comp I I.usable σ → WrongFree I σ → fN I σ ≤ max (max r.v (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ, Comp I I.usable σ → WrongFree I σ → fN I σ ≤ max r.v (L.getD r.v)) := by
  intro r
  obtain ⟨h1, h2, h0, h3, h4⟩ := solveBB_spec (nwInst I) hM seeds L maxNodes useTT stop
  rw [fN_nil_zero (nwInst I) hM] at h0
  have hwf : WrongFree I r.sched := by
    by_contra hw
    have := fN_nw_neg I r.sched hw
    rw [h1] at this; omega
  refine ⟨hwf, by rw [← fN_nw_eq I _ hwf]; exact h1, h2, fun σ hσ hw => ?_, fun hc σ hσ hw => ?_⟩
  · rw [← fN_nw_eq I _ hw]; exact h3 σ hσ
  · rw [← fN_nw_eq I _ hw]; exact h4 hc σ hσ

/-- The reference optimizer on `nwInst I` returns the never-wrong optimum and a wrong-free schedule
attaining it. -/
theorem refNW_correct (hM : 0 < I.nM) :
    WrongFree I (refOpt (nwInst I)).2 ∧ fN I (refOpt (nwInst I)).2 = (refOpt (nwInst I)).1 ∧
      ∀ σ, Comp I I.usable σ → WrongFree I σ → fN I σ ≤ (refOpt (nwInst I)).1 := by
  obtain ⟨h1, _, h3⟩ := refOpt_spec (nwInst I)
  have h0 : (0 : ℤ) ≤ (refOpt (nwInst I)).1 := by
    rw [← fN_nil_zero (nwInst I) hM]; exact h3 [] (fN_nil_comp _)
  have hwf : WrongFree I (refOpt (nwInst I)).2 := by
    by_contra hw
    have := fN_nw_neg I _ hw
    rw [h1] at this; omega
  exact ⟨hwf, by rw [← fN_nw_eq I _ hwf]; exact h1, fun σ hσ hw => by rw [← fN_nw_eq I _ hw]; exact h3 σ hσ⟩

/-- `serve` and `solve` run the same entry point: `solveBB` on the instance (restricted to the
request's tools, and with `nwInst` for the never-wrong flag), so `solveBB_correct` and
`solveNW_correct` cover both; `solveBB` computes the tables itself (`Prep (withTab I)`). -/
theorem serve_prep (ts : List ℕ) :
    Prep (withTab (restrictTo I ts)) ∧ Prep (withTab (nwInst (restrictTo I ts))) := ⟨rfl, rfl⟩

#print axioms solveNW_correct
#print axioms refNW_correct

end FirstVerdict.Exec
